from unittest.mock import AsyncMock, Mock

import pytest
from auto_mas_core.adapters.script import observe_run
from maafw_interface.runner.models import MaaFWRunPlan, MaaFWRunResult
from test_account_handoff import accounts, prepare

from m9a_adapter import account_run


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("order", "expected"),
    [
        (("resource", "failed", "success"), [1, 1, 2]),
        (("failed", "resource", "success"), [1, 2, 2]),
    ],
)
async def test_resource_repair_rerun_does_not_consume_attempt(
    monkeypatch, tmp_path, order, expected
):
    users = await accounts()
    run, _, _ = await prepare(monkeypatch, users)
    await run.prepare()
    run.script_config.Run.RunTimesLimit = 3
    run.script_config.Run.RunTimeLimit = 30
    worker = run.build_worker(run.script_info.user_list[0], next(iter(users.values())))
    worker.run_plan = MaaFWRunPlan(
        path=str(tmp_path),
        projectName="test",
        controllerName="test",
        controllerType="Adb",
        resourceName="test",
        resource={"name": "test"},
        tasks=[{"name": "test", "entry": "test"}],
    )
    worker.interface_model = object()
    worker._append_log = Mock()
    worker._ensure_display_hold = Mock()
    worker._ensure_workstation_unlocked = AsyncMock()
    worker._run_pretasks = AsyncMock()
    worker._pretasks_need_rerun = AsyncMock(return_value=False)
    worker._prepare_device = AsyncMock()
    worker._refresh_plan = AsyncMock()
    worker._recover_resource_failure = AsyncMock(
        return_value=("已清理资源，重新加载", "重新加载")
    )
    worker._reset_client_for_retry = AsyncMock(return_value=(True, True))
    worker._secret_log_variants = Mock(return_value=[])
    monkeypatch.setattr(
        account_run,
        "describe_resource_failure",
        lambda *_args, **_kwargs: "资源加载失败",
    )
    worker._run_maafw = AsyncMock(
        side_effect=[
            MaaFWRunResult(
                success=kind == "success",
                projectName="test",
                controllerName="test",
                resourceName="test",
                resourceFailure={"kind": "load_failed", "path": str(tmp_path)}
                if kind == "resource"
                else None,
                errorMessage="任务失败" if kind == "failed" else None,
            )
            for kind in order
        ]
    )
    attempts = []

    def observe(owner, event):
        if owner is worker and event.stage == "attempt":
            attempts.append(event.attempt)

    try:
        await worker.prepare_account()
        with observe_run(observe):
            await worker.run_account()
        assert worker.run_complete
        assert worker._run_maafw.await_count == len(order)
        assert [record.attempt for record in worker._ledger.recorder.attempts()] == [
            1,
            2,
            3,
        ]
        assert attempts == expected
    finally:
        worker._history_temp.cleanup()
