import asyncio
import time
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest
from app.config import ConfigCollection
from auto_mas_core.host.core import Notify, Publisher
from auto_mas_core.host.utils import UTC4
from maafw_interface.host.service_calls import HandleTable
from maafw_interface.host.services import (
    PROJECT_RUN_RELEASE,
    RUNNER_FINISH,
    RUNNER_PLAN,
    Reply,
    ServiceClient,
)
from maafw_interface.interface.models import MaaFWInterface
from maafw_interface.runner.models import MaaFWRunPlan
from maafw_interface.runner.run_events import MaaFWTaskEndEvent, MaaFWTaskStartEvent
from test_account_handoff import prepare

from m9a_adapter import account_run
from m9a_adapter.config import M9AUserConfig
from m9a_adapter.manager import M9AManager
from m9a_adapter.startup import M9AStartupTask

CANCELLED = "\u5df2\u53d6\u6d88"
WAITING = "\u7b49\u5f85"
COMPLETED = "\u5b8c\u6210"
SKIPPED = "\u8df3\u8fc7"


class NativeLeaf:
    """Use the actual provider HandleTable, poll, stop and close protocol."""

    def __init__(self, *, blocked, startup=False):
        self.table = HandleTable(unknown_handle_message="fixture unknown job")
        self.ready = asyncio.Event()
        self.stop_requested = asyncio.Event()
        self.blocked = blocked
        self.startup = startup
        self.calls = []
        self.requests = []

    def require(self, name):
        return {
            RUNNER_PLAN: self.start,
            "maafw.job.v2.poll": self.poll,
            "maafw.job.v2.stop": self.stop,
            "maafw.job.v2.close": self.close,
            RUNNER_FINISH: self.finish,
            PROJECT_RUN_RELEASE: self.release,
        }[name]

    def start(self, request):
        self.requests.append(request)
        self.calls.append("start")
        plan = MaaFWRunPlan.model_validate(request["plan"])
        assert [t.entry for t in plan.tasks] == ["StartUp", "Daily"]
        if self.startup:
            assert (
                plan.tasks[0].abortRoundMessage
                == "\u542f\u52a8\u6e38\u620f\u5931\u8d25"
            )
            assert request["task_deadlines"]["Start"]
        else:
            assert not request["task_deadlines"]

        async def body(job):
            job.on_stop(lambda _: self.stop_requested.set())
            job.emit(
                "record",
                data=MaaFWTaskStartEvent(
                    index=0, total=2, name="Start", at=time.time()
                ).model_dump(),
            )
            if self.blocked:
                self.ready.set()
                await self.stop_requested.wait()
                self.calls.append("terminal-cancel")
                return {"ok": False, "code": "cancelled", "message": "fixture stopped"}
            job.emit(
                "record",
                data=MaaFWTaskEndEvent(
                    index=0, name="Start", outcome="succeeded", at=time.time()
                ).model_dump(),
            )
            job.emit(
                "record",
                data=MaaFWTaskStartEvent(
                    index=1, total=2, name="Daily", at=time.time()
                ).model_dump(),
            )
            job.emit(
                "record",
                data=MaaFWTaskEndEvent(
                    index=1, name="Daily", outcome="succeeded", at=time.time()
                ).model_dump(),
            )
            self.ready.set()
            self.calls.append("terminal-success")
            return {
                "ok": True,
                "result": {
                    "success": True,
                    "projectName": "fixture",
                    "controllerName": "test",
                    "resourceName": "test",
                    "completedTasks": ["Start", "Daily"],
                },
            }

        result = self.table.start(RUNNER_PLAN, body)
        return {"ok": True, "job_id": result["handle"], "can_stop": True}

    async def poll(self, request):
        return await self.table.poll(
            RUNNER_PLAN, {**request, "handle": request["job_id"]}
        )

    def stop(self, request):
        self.calls.append("stop")
        return self.table.stop(RUNNER_PLAN, {**request, "handle": request["job_id"]})

    def close(self, request):
        self.calls.append("close")
        return self.table.close(RUNNER_PLAN, {**request, "handle": request["job_id"]})

    def finish(self, request):
        self.calls.append("finish")
        assert request["reservation_id"] == "fixture-reservation"
        return {"ok": True}

    def release(self, request):
        self.calls.append("release")
        assert request["reservation_id"] == "fixture-reservation"
        return {"ok": True}


@pytest.mark.asyncio
@pytest.mark.parametrize(
    "scenario", ["startup_stop", "mixed_stop", "normal", "all_quota"]
)
async def test_m9a_proxy_report_counts_real_host_l3_l4(monkeypatch, tmp_path, scenario):
    users = ConfigCollection.build(M9AUserConfig, file=tmp_path / "accounts.yaml")
    await users.activate()
    for n in "ABC":
        users.add(
            M9AUserConfig,
            payload={"info": {"name": n, "enabled": True, "remained_day": 4}},
        )
    await users.commit()
    run, _, _ = await prepare(monkeypatch, users)
    cfg = run.script_config
    cfg.Run.ProxyTimesLimit = 1
    cfg.Run.RunTimesLimit = 1
    cfg.Run.RunTimeLimit = 30
    cfg.Run.TaskTimeLimit = 0
    cfg.Run.TaskTimeLimitOverrides = "{}"
    cfg.Run.DailyOnceTasks = "[]"
    cfg.Run.WeeklyOnceTasks = "[]"
    cfg.Run.MonthlyOnceTasks = "[]"
    cfg.Game = SimpleNamespace(WaitTime=0)
    for entry in users.values():
        entry.Data.LastProxyDate = datetime.now(tz=UTC4)
        entry.Data.ProxyTimes = (
            1
            if scenario == "all_quota"
            or (scenario == "mixed_stop" and entry.info.name == "A")
            else 0
        )
        await entry.commit()

    run.limit_reached = type(run).limit_reached.__get__(run, type(run))
    run.spawn = type(run).spawn.__get__(run, type(run))
    run._settle = type(run)._settle.__get__(run, type(run))
    run._post_run_view_maintenance = AsyncMock()
    run._push_signal_notices = AsyncMock()
    run._runtime.root = tmp_path
    monkeypatch.setattr(Publisher, "send", AsyncMock())
    monkeypatch.setattr(Notify, "push_proxy_result", AsyncMock())
    saved = AsyncMock()
    monkeypatch.setattr(account_run, "save_history", saved)
    providers = {}
    workers = {}
    # Keep actual M9A startup special task and operation; mock only the native
    # game/ADB/project boundaries. All users, quota, dispatch and settlement stay real.
    blocked = (
        "A" if scenario == "startup_stop" else "C" if scenario == "mixed_stop" else None
    )
    terminal = asyncio.Event()
    original_build = run.build_worker

    def build(user, entry, *, device=None):
        assert entry.is_locked
        worker = original_build(user, entry, device=device)
        name = user.name
        workers[name] = worker
        if run.limit_reached(entry):
            # Genuinely exhausted quota reaches the existing check_account.
            return worker
        native = NativeLeaf(blocked=name == blocked, startup=scenario == "startup_stop")
        providers[name] = native
        if name == blocked:
            native.ready = terminal
        monkeypatch.setattr(
            account_run, "service_client", lambda *_: ServiceClient(native)
        )
        worker.project_path = tmp_path
        worker.project_lock_key = "fixture-reservation"
        worker.run_plan = MaaFWRunPlan(
            path=str(tmp_path),
            projectName="fixture",
            controllerName="test",
            controllerType="Adb",
            resourceName="test",
            resource={"name": "test"},
            tasks=[
                {"name": "Start", "entry": "StartUp"},
                {"name": "Daily", "entry": "Daily"},
            ],
        )
        worker.base_run_plan = worker.run_plan
        worker.interface_model = MaaFWInterface(interface_version=2, name="fixture")
        if native.startup:
            worker._startup = M9AStartupTask(time.monotonic() + 30, "StartUp")
        worker.check_account = AsyncMock(return_value="Pass")
        worker._project_context = AsyncMock(
            return_value=Reply.from_result({"ok": True, "proxy_url": None})
        )
        worker._script_adb_env = AsyncMock(return_value={})
        worker._append_log = Mock()
        worker._ensure_display_hold = Mock()
        worker._ensure_workstation_unlocked = AsyncMock()
        worker._run_pretasks = AsyncMock()
        worker._pretasks_need_rerun = AsyncMock(return_value=False)
        worker._prepare_device = AsyncMock(return_value={})
        worker._secret_log_variants = Mock(return_value=[])
        worker._push_user_statistics = AsyncMock()
        worker._send_success_notify = AsyncMock()
        worker.send_notice = AsyncMock()
        return worker

    run.build_worker = build
    task = asyncio.create_task(run.run())
    try:
        if blocked:
            await asyncio.wait_for(terminal.wait(), timeout=8)
            task.cancel()
            with pytest.raises(asyncio.CancelledError):
                await asyncio.wait_for(task, timeout=8)
            w = workers[blocked]
            provider = providers[blocked]
            assert (
                run.cancelled and w.cancelled and run.error is None and w.error is None
            )
            assert w.cur_user_item.status == CANCELLED and not w.run_complete
            assert provider.calls == [
                "start",
                "stop",
                "terminal-cancel",
                "close",
                "finish",
                "release",
            ]
            assert not provider.table.jobs()
            assert not w.cur_user_config.is_locked
            assert (
                w.cur_user_config.Data.ProxyTimes == 0
                and w.cur_user_config.info.remained_day == 4
            )
            assert [r.status for r in saved.await_args_list[-1].args[0]] == [
                "cancelled"
            ]
            w._send_success_notify.assert_not_awaited()
            if scenario == "startup_stop":
                assert not w._login_checked and w._startup is not None
        else:
            await asyncio.wait_for(task, timeout=8)
        assert all(not entry.is_locked for entry in users.values())
        assert all(not provider.table.jobs() for provider in providers.values())
        states = [u.status for u in run.script_info.user_list]
        if scenario == "all_quota":
            assert states == [SKIPPED] * 3
            assert not providers
            Notify.push_proxy_result.assert_not_awaited()
            return
        Notify.push_proxy_result.assert_awaited_once()
        report = Notify.push_proxy_result.await_args.kwargs["report"]
        expected = {
            "startup_stop": ([CANCELLED, WAITING, WAITING], 0, 3),
            "mixed_stop": ([SKIPPED, COMPLETED, CANCELLED], 1, 1),
            "normal": ([COMPLETED] * 3, 3, 0),
        }
        expected_states, completed, uncompleted = expected[scenario]
        print(
            "ACTUAL M9A",
            scenario,
            [ascii(x) for x in states],
            "counts",
            report.completed_count,
            report.uncompleted_count,
            "rows",
            ascii(report.result),
            flush=True,
        )
        assert states == expected_states
        assert report.completed_count == completed
        assert report.uncompleted_count == uncompleted
        assert all(f"{name}:" in report.result for name in "ABC")
        if scenario == "mixed_stop":
            assert list(users.values())[0].Data.ProxyTimes == 1
            assert list(users.values())[0].info.remained_day == 4
            assert list(users.values())[1].Data.ProxyTimes == 1
            assert list(users.values())[1].info.remained_day == 3
        await M9AManager._settle(run)
        Notify.push_proxy_result.assert_awaited_once()
    finally:
        if not task.done():
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)
        for w in workers.values():
            w._history_temp.cleanup()
