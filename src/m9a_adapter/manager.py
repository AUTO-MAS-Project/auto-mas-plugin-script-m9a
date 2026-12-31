#   AUTO-MAS: A Multi-Script, Multi-Config Management and Automation Software
#   Copyright © 2025-2026 AUTO-MAS Team
#   SPDX-License-Identifier: AGPL-3.0-or-later

"""M9A 托管的脚本级流程（管理器）。

写法照通用 MFW 的管理器逐段对应：运行前检查（打开项目、拿 X 锁、筛账号、运行池自检）→ 运行前更新与运行
环境确认 → 逐个账号建 ``account_run.M9AAccountRun`` 直接调 ``main_task`` → 收尾（保存账号配置并解锁、收尾
项目、信号通知、代理结果）。差别只在：只认确切类型 ``M9AConfig``；交给项目服务的托管记录经 M9A 自己的属主
（``plugin.OWNER``，属主名 ``m9a_adapter``）现读，读不到按托管已被删处理；遥测的上报名是 ``M9A``。

X 锁照旧直接 ``try_lock_x()``，不走 ``lock_script_config``；拿到锁、确认有可运行账号后照通用 MFW 调 L2 挂的
``after_config_lock``（选定游戏会话、复查预下载），账号循环里再按账号选定、跑完交回账号覆盖的目标。
打开项目、更新、环境确认、收尾项目、发现更新经 MFW 项目插件的服务，运行池路由与运行环境自检经 MFW agent
环境插件的服务（``services.client``）；归档、遥测、通知正文调专项共用库（``maafw_interface.host``）；不导入三块
服务插件。读写配置一律经 ``config_view``。账号流程模块只在账号开跑前延迟导入。
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import Mapping
from contextlib import suppress
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace
from typing import TYPE_CHECKING, Any, Literal, cast

from auto_mas_core.adapters.script import point
from auto_mas_core.execution_session import is_worker
from auto_mas_core.host.core import Notify
from auto_mas_core.host.core_notify_task_content import (
    NOTIFY_SCREENSHOT_LIMIT,
    prepare_screenshot_images,
    screenshot_entries,
)
from auto_mas_core.host.models_notification_report import (
    TaskResultData,
    TaskResultReport,
)
from auto_mas_core.host.models_task import UserItem
from auto_mas_core.host.utils import TASK_MODE_ZH, get_logger
from maafw_interface.host.backup_archive import (
    archive_mas_runtime_backup,
    archive_native_backup,
)
from maafw_interface.host.lifecycle import ProjectExpander
from maafw_interface.host.owner_entry import record_payload, write_or_raise
from maafw_interface.host.project_texts import (
    describe_open_failure,
)
from maafw_interface.host.proxy_quota import proxy_today
from maafw_interface.host.run_messages import update_log_lines
from maafw_interface.host.run_notices import (
    proxy_result_body,
    signal_summary_title,
    user_results_text,
)
from maafw_interface.host.services import (
    AGENT_ENV_RUNTIME_CHECK,
    PROJECT_CONFIRM,
    PROJECT_CONTEXT,
    PROJECT_FINISH,
    PROJECT_UPDATE_DISCOVER,
    PROJECT_UPDATE_UPDATE,
    ProjectOpener,
    ProjectOpenResult,
    Reply,
    confirm_request,
    event_dispatcher,
    finish_request,
    open_project,
    open_request,
    project_context_request,
    project_job_request,
    runtime_check_request,
    update_request,
)
from maafw_interface.host.signal_notice import MaaFWSignalTracker
from maafw_interface.host.telemetry_project import record_project_run
from maafw_interface.native.architecture import (
    describe_unsupported_architecture,
)
from maafw_interface.runner.models import SERVER_MAINTENANCE

from m9a_adapter import config_view
from m9a_adapter.services import PLUGIN_ID
from m9a_adapter.services import client as service_client

if TYPE_CHECKING:  # pragma: no cover - 仅供类型检查，运行期不导入 maa
    pass

# 与通用 MFW 的管理器同名：app.log 的检索习惯不变
logger = get_logger("MFW 内置运行")

#: 项目自动更新的时机（项目服务 ``project_context`` 回的 ``auto_update_mode``）。
AutoUpdateMode = Literal["Off", "BeforeRun", "AfterRun"]

# 遥测里的专项上报名（telemetry_project.record_project_run）
_TELEMETRY_SCRIPT_TYPE = "M9A"


def _owner_entry() -> Any:
    """M9A 自己的托管属主（插件模块级那一个 ``ConfigOwner``），本地读写记录用。"""

    from m9a_adapter.plugin import OWNER

    return OWNER


class _ManagedRecordMissing(RuntimeError):
    """M9A 属主读不到这个托管（多半是运行中被删了）。"""


def _managed_record(script_id: str) -> dict[str, Any]:
    """经 M9A 的属主读这个托管的记录（``record_payload`` 的字典形，配置原值转成 JSON 值），交给项目服务。
    读不到时抛 :class:`_ManagedRecordMissing`。"""

    found = _owner_entry().read({"script_id": str(script_id)})
    record = found.get("record")
    if record is None:
        raise _ManagedRecordMissing(
            f"M9A 属主读不到托管 {script_id}：{found.get('status')}"
        )
    return record


class M9AManager(ProjectExpander):
    """在已锁托管配置下打开项目，派发和设备生命周期由宿主负责。"""

    def __init__(self, script, config, *, device=None):
        super().__init__(script, config, device=device)
        self.check_result = "-"
        self._writes = []
        self._account_admitted = False
        self._report_finalized = False
        # 各账号跑完攒下的失败截图（带账号名称的标签, 内容），最后随「代理结果」发出。
        self._failure_screenshots: list[tuple[str, bytes]] = []
        # 各账号队列里的失效任务，随「代理结果」发出
        self._missing_task_notices: list[str] = []
        self._missing_task_user_ids: set[str] = set()
        # 各账号被原地打转检测 / 单任务时限停下过的任务（只在该账号最后没成功时列）
        self._run_incident_notices: list[str] = []
        # 各账号在「代理结果」里的那一行（账号 id → 结果）
        self._user_report_lines: dict[str, str] = {}
        # 本轮项目信号的账，各账号共用一份
        self.signal_tracker = MaaFWSignalTracker()
        # 项目更新的日志行（已带时间戳）；运行前更新的会并入第一位用户的日志。
        self.project_update_logs: list[str] = []
        self._auto_update_mode: AutoUpdateMode = "Off"
        # 项目服务（打开 / 更新 / 环境确认 / 收尾 / 发现更新）：过程输出经 _on_project_event 回来。
        # 打开项目成功时的租约（``view_path`` / ``interface_path`` / ``version``），运行前自检用。
        self._project_lease: Mapping[str, Any] | None = None
        # 只有 main_task 正常跑完全部用户才置位；取消/崩溃路径不跑运行后更新。
        self._users_completed = False
        # 运行前检查时视图标记显示还欠一次运行环境确认：main_task 据此在账号任务之前确认。
        self._env_confirm_needed = False
        # 本轮开始时刻：收尾时只清在它之前轮转出来的原生日志备份。
        self._round_started_at = time.time()
        self._view_maintained = False
        # 收尾组同步切了版本、还欠一次运行环境确认：放到代理结果推送之后再做。
        self._post_run_env_confirm = False

    # ------------------------------------------------------------------
    # 运行前检查
    # ------------------------------------------------------------------

    async def _check(self) -> str:
        if self.task_info.mode != "AutoProxy":
            return "MFW 内置运行当前仅支持自动代理模式"

        script_config = self.script_config

        # 只支持 x64：不是就在导入、更新、准备运行环境之前说一次，本轮整个脚本不跑。
        unsupported = await asyncio.to_thread(describe_unsupported_architecture)
        if unsupported:
            return unsupported

        script_id = str(self.script_info.script_id)

        async def prepare_before_lock(
            opener: ProjectOpener, opened: ProjectOpenResult
        ) -> str | None:
            if opened.record_update is not None:
                # 视图已变，取消时也先把导入报告写完，再交回项目预约。写回经 M9A 自己的属主。
                # 插件路径上 L2 已持托管 X 锁（票在本上下文里）：带 holds_lock 直接写节点，
                # 宿主 update_script 对锁着的托管一律拒绝。
                await write_or_raise(
                    _owner_entry(),
                    script_id,
                    opened.record_update,
                    holds_lock=True,
                )
            if opener.stopping:
                return None
            self._env_confirm_needed = opened.env_confirm_needed
            if opened.kind != "opened":
                return opened.reason
            self._project_lease = opened.lease
            # 新账号的默认队列也会在线程里读取视图，继续持预约直到取到 X。宿主已持锁时告诉
            # 共用库锁是替本轮持的，否则它见托管锁着就不写。
            await config_view.fill_default_snapshots(
                script_id,
                script_config,
                holds_lock=True,
            )
            return None

        try:
            record = _managed_record(script_id)
        except _ManagedRecordMissing as exc:
            return describe_open_failure(script_id, exc)
        problem = await open_project(
            service_client("打开项目"),
            open_request(
                script_id=script_id,
                owner=PLUGIN_ID,
                record=record,
                script_name=str(self.script_info.name or ""),
                round_started_at=self._round_started_at,
            ),
            inside=prepare_before_lock,
            on_event=self._on_project_event,
        )
        if problem is not None:
            return problem
        assert self._project_lease is not None
        return "Pass"

    def can_run_user(self, entry):
        return super().can_run_user(entry) and config_view.remained_day(entry) != 0

    def limit_reached(self, owner):
        return config_view.proxy_times_used_up(owner, self.script_config, proxy_today())

    async def before_run(self):
        project_root = Path(self._project_lease["view_path"])
        reply = await service_client("运行前检查").call(
            AGENT_ENV_RUNTIME_CHECK, runtime_check_request(project_root)
        )
        if reply.failed:
            # 拿不到服务（agent 环境插件已停用或重载）：原来这里的异常往上抛，文案换成那句固定话
            raise RuntimeError(reply.message)
        environment_problem = reply.get("problem")
        if environment_problem:
            raise RuntimeError(environment_problem)
        self._runtime = SimpleNamespace(
            root=Path(reply["root"]), pool_id=reply["pool_id"]
        )
        try:
            archive_native_backup(
                self.script_info.script_id,
                config_view.project_root(
                    str(self.script_info.script_id), self.script_config
                ),
            )
        except Exception:
            logger.opt(exception=True).warning(
                "MaaFW 运行前项目配置归档失败，已跳过（不阻断任务）"
            )

        # 运行前更新：整个脚本一次，在第一位用户的账号任务建起来之前；更新完接着确认运行环境。
        # 账号全都今日代理次数已满时这一轮谁也不会跑：两步都不做、不联网。
        self._auto_update_mode = await self._resolve_auto_update_mode()
        if self._auto_update_mode == "BeforeRun":
            await self._run_project_update("BeforeRun")
            await self._ensure_project_environment("BeforeRun")
        elif self._env_confirm_needed:
            await self._ensure_project_environment("BeforeRun")
        await self._record_project_run()

    async def _resolve_auto_update_mode(self) -> AutoUpdateMode:
        """这个托管的项目自动更新时机（项目服务 ``project_context``，与项目更新自己同一口径）。"""

        assert self.script_config is not None
        reply = await service_client("项目口径").call(
            PROJECT_CONTEXT,
            project_context_request(
                record_payload(str(self.script_info.script_id), self.script_config)
            ),
        )
        if reply.failed:
            raise RuntimeError(reply.message)
        return cast(AutoUpdateMode, reply["auto_update_mode"])

    def archive_user(self, config, user_id):
        try:
            archive_mas_runtime_backup(
                self.script_info.script_id,
                str(user_id),
                overlay=config_view.overlay_values(config),
            )
        except Exception:
            logger.opt(exception=True).warning("运行前配置归档失败，继续执行")

    def build_worker(self, user, config, *, device=None):
        from .account_run import M9AAccountRun

        self._account_admitted = True
        return M9AAccountRun(self, user, config, device=device)

    @staticmethod
    async def check_prefetch(config) -> list:
        """按项目更新模式和凭据发现可用更新，跳过跟随源码的项目并返回发行文件下载需求。

        项目更新服务的 ``discover_*`` 做（会联网）；它回的下载需求字典还原成宿主的
        ``DownloadRequest``。服务回失败时按 §2.2 抛同一句话的 ``RuntimeError``。
        """

        from auto_mas_core.host.models_schema import DownloadRequest

        script_id = str(config_view.script_uid(config))
        reply = await service_client("队列预下载").run(
            PROJECT_UPDATE_DISCOVER,
            project_job_request(
                script_id=script_id,
                owner=PLUGIN_ID,
                record=_managed_record(script_id),
            ),
        )
        if reply.failed:
            raise RuntimeError(reply.message)
        return [
            DownloadRequest.model_validate(item)
            for item in reply.get("downloads") or []
        ]

    def _take_project_update_logs(self) -> list[str]:
        logs, self.project_update_logs = self.project_update_logs, []
        return logs

    def _append_update_log(self, message: str, *, at: float | None = None) -> None:
        """记一行更新日志：后端日志 + 脚本实时日志 + 待并入账号日志的缓冲。``at`` 是项目服务发出
        这一行的时刻（事件的 ``at``），时间戳按它排，轮询晚到的那一点不改时间戳。"""

        logger.info(f"MFW 项目更新：{message}")
        when = (
            datetime.now().astimezone()
            if at is None
            else datetime.fromtimestamp(at).astimezone()
        )
        lines = update_log_lines(message, when)
        if lines is None:
            # 详情行只进后端日志，不上界面与账号日志。
            return
        self.project_update_logs.extend(lines)
        self.publish(self.script_info.set_log("".join(self.project_update_logs)))

    def _on_project_event(self, event: Mapping[str, Any]) -> None:
        """项目服务作业的事件出口：日志行进项目更新日志，进度点以管理器为 owner 上报，下载的
        字节进度转给下载观察者。在事件循环线程里同步调用。"""

        def log(
            message: str, *, warning: bool = False, at: float | None = None
        ) -> None:
            self._append_update_log(message, at=at)

        def progress_point(stage: Any, *, state: str, key: str) -> None:
            point(self, stage, state=state, key=key)

        def download(received: Any, total: Any) -> None:
            from auto_mas_core.host.core_downloads import download_observer

            observer = download_observer.get()
            if observer is not None:
                observer(Path("项目更新包"), received, total, 0.0)

        event_dispatcher(log=log, point=progress_point, download=download)(event)

    def _record(self) -> dict[str, Any]:
        """本托管此刻的托管记录：经 M9A 的属主现取（与原来每次组会话请求同一时机）；托管已被删时抛
        :class:`_ManagedRecordMissing`。"""

        return _managed_record(str(self.script_info.script_id))

    async def _project_operation(
        self, family: str, request: Mapping[str, Any]
    ) -> Reply:
        """项目操作自行响应取消，等服务确认停止并关闭作业后再传播取消。"""
        return await service_client("项目更新").run(
            family, request, on_event=self._on_project_event
        )

    async def _post_run_view_maintenance(self) -> None:
        """收尾项目：组同步（只在账号全部正常跑完时做）、写穿巡检、原生日志备份清理（项目服务
        ``finish_*``）。"""

        assert self.script_config is not None
        sync_group = (
            self._users_completed and not self.stopped_manually and not is_worker()
        )
        reply = await service_client("收尾项目").run(
            PROJECT_FINISH,
            finish_request(
                script_id=str(self.script_info.script_id),
                owner=PLUGIN_ID,
                script_name=str(self.script_info.name or ""),
                record=self._record(),
                sync_group=sync_group,
                round_started_at=self._round_started_at,
            ),
        )
        if reply.failed:
            # 原来收尾出错时异常往上抛，final_task 记「MFW 收尾维护失败」
            raise RuntimeError(reply.message)
        if sync_group:
            # 切了版本要确认一次运行环境，放到代理结果推送之后由 final_task 做。
            self._post_run_env_confirm = bool(reply.get("env_confirm_needed"))

    async def _run_project_update(self, phase: AutoUpdateMode) -> None:
        """按时机更新项目目录（项目更新服务 ``update_*``）。任何失败都只记日志 + 通知，不抛出。"""

        assert self.script_config is not None
        params = self.script_info.info.params or {}
        reply = await self._project_operation(
            PROJECT_UPDATE_UPDATE,
            update_request(
                script_id=str(self.script_info.script_id),
                owner=PLUGIN_ID,
                script_name=str(self.script_info.name or ""),
                record=self._record(),
                phase=phase,
                prefetch_paths=params.get("prefetch_paths", {}),
                round_started_at=self._round_started_at,
            ),
        )
        await self._send_project_notice(reply)

    async def _ensure_project_environment(self, phase: AutoUpdateMode) -> None:
        """更新之后确认一次运行环境（项目服务 ``confirm_*``）。任何失败都只记日志 + 通知，不抛出。"""

        assert self.script_config is not None
        reply = await self._project_operation(
            PROJECT_CONFIRM,
            confirm_request(
                script_id=str(self.script_info.script_id),
                owner=PLUGIN_ID,
                record=self._record(),
                phase=phase,
            ),
        )
        await self._send_project_notice(reply)

    async def _send_project_notice(self, reply: Reply) -> None:
        """更新 / 环境确认的终态里带的通知（``notice``）照原样发；拿不到服务时只记后端日志。"""

        if reply.failed:
            logger.warning(f"MFW 项目更新服务没有完成：{reply.message}")
            return
        notice = reply.get("notice")
        if isinstance(notice, Mapping):
            await self.send_notice(
                level=notice["level"], message=str(notice["message"])
            )

    # ------------------------------------------------------------------
    # 主流程
    # ------------------------------------------------------------------

    async def _record_project_run(self) -> None:
        """记一次项目运行（``telemetry_project.record_project_run``）；遥测失败不影响任务。"""

        assert self.script_config is not None
        project_path: Path | None
        try:
            project_path = config_view.project_root(
                str(self.script_info.script_id), self.script_config
            ).resolve()
        except Exception:  # noqa: BLE001 - 遥测失败不影响任务，项目记 other
            project_path = None
        await record_project_run(project_path, script_type=_TELEMETRY_SCRIPT_TYPE)

    def collect_account(self, worker):
        if not worker.cur_user_item.log_record and worker.project_update_logs:
            self.project_update_logs = (
                worker.project_update_logs + self.project_update_logs
            )
        with suppress(Exception):
            self._failure_screenshots.extend(worker.report_screenshots())
        with suppress(Exception):
            notice = worker.missing_task_notice()
            if notice:
                user_item = worker.cur_user_item
                self._missing_task_notices.append(f"{user_item.name}: {notice}")
                self._missing_task_user_ids.add(user_item.user_id)
        with suppress(Exception):
            line = worker.proxy_report_line()
            if line is not None:
                user_item = worker.cur_user_item
                self._user_report_lines[user_item.user_id] = line
        with suppress(Exception):
            incidents = worker.run_incident_notice()
            if incidents:
                user_item = worker.cur_user_item
                self._run_incident_notices.extend(
                    f"{user_item.name}: {line}" for line in incidents.splitlines()
                )

    async def _settle(self):
        if self._report_finalized or not self._prepared:
            return
        interrupted_users = [
            user
            for user in self.script_info.user_list
            if user.status in ("等待", "已取消")
        ]

        # 脚本终态必须在这里落定。
        error_users = [
            user for user in self.script_info.user_list if user.status == "异常"
        ]
        completed_users = [
            user for user in self.script_info.user_list if user.status == "完成"
        ]
        # 因停服维护跳过的账号：不算完成，也不算异常
        maintenance_ids = self.signal_tracker.user_ids(SERVER_MAINTENANCE)
        maintenance_users = [
            user
            for user in self.script_info.user_list
            if user.status == "跳过" and user.user_id in maintenance_ids
        ]
        if not self._account_admitted or (maintenance_users and not completed_users):
            self._skipped = "跳过"
        if not self._view_maintained:
            self._view_maintained = True
            try:
                await self._post_run_view_maintenance()
            except Exception as exc:  # noqa: BLE001
                logger.opt(exception=True).warning(f"MFW 收尾维护失败：{exc}")
        if self._report_finalized:
            return
        self._report_finalized = True

        await self._push_signal_notices()

        # 全员都因停服维护跳过：信号通知已经说清楚了，不再发「代理结果」汇总。
        if maintenance_users and len(maintenance_users) == len(
            self.script_info.user_list
        ):
            logger.info(
                f"MFW 本轮账号全部因停服维护跳过（{self.script_info.name}），"
                "只发信号通知，不发代理结果汇总"
            )
        else:
            await self._push_proxy_report(
                error_users=error_users,
                completed_users=completed_users,
                maintenance_users=maintenance_users,
                interrupted_users=interrupted_users,
            )

    async def _push_proxy_report(
        self,
        *,
        error_users: list[UserItem],
        completed_users: list[UserItem],
        maintenance_users: list[UserItem],
        interrupted_users: list[UserItem] | None = None,
    ) -> None:
        """推送本轮的「代理结果」汇总。``interrupted_users``：手动停止时被取消或还没轮到的用户。"""

        # 跑完了但队列里有失效任务的账号：汇总里算未完成
        attention_users = [
            user
            for user in completed_users
            if user.user_id in self._missing_task_user_ids
        ]
        completed_users = [
            user for user in completed_users if user not in attention_users
        ]
        mode_zh = TASK_MODE_ZH[self.task_info.mode]
        script_name = self.script_info.name or "空白"
        title = f"{datetime.now().strftime('%m-%d')} | {script_name}的{mode_zh}任务报告"
        end_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        results_text = user_results_text(
            [
                (user.user_id, user.name, user.result)
                for user in self.script_info.user_list
            ],
            self._user_report_lines,
            self.script_info.result,
        )
        result = cast(
            TaskResultData,
            proxy_result_body(
                mode_zh=mode_zh,
                script_name=script_name,
                begin_time=self.begin_time,
                end_time=end_time,
                completed=len(completed_users),
                uncompleted=(
                    len(error_users)
                    + len(maintenance_users)
                    + len(attention_users)
                    + len(interrupted_users or [])
                ),
                results_text=results_text,
                incident_lines=self._run_incident_notices,
                missing_lines=self._missing_task_notices,
                summary_title=signal_summary_title(
                    title,
                    {record.signal for record in self.signal_tracker.records()},
                    has_error=bool(error_users),
                    has_completed=bool(completed_users),
                ),
            ),
        )
        try:
            images = await prepare_screenshot_images(
                self._failure_screenshots[-NOTIFY_SCREENSHOT_LIMIT:],
                image_id_prefix="maafw",
            )
            result["screenshots"] = screenshot_entries(images)
            await Notify.push_proxy_result(
                title=title,
                report=TaskResultReport.from_message(result),
                task_info=self.task_info,
                images=[image for _, image in images],
                include_system=not self.signal_tracker.records(),
            )
        except Exception as exc:  # noqa: BLE001
            logger.opt(exception=True).warning(f"推送 MFW 代理结果时出现异常: {exc}")
            await self.send_notice(
                level="error", message=f"推送 MFW 代理结果时出现异常: {exc}"
            )
