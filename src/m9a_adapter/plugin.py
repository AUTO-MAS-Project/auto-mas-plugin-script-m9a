#   AUTO-MAS: A Multi-Script, Multi-Config Management and Automation Software
#   Copyright © 2025-2026 AUTO-MAS Team
#   SPDX-License-Identifier: AGPL-3.0-or-later

"""M9A 专项插件：登记 M9A 托管与账号类型，经项目服务登记托管属主 ``m9a_adapter``。

插件启用时绑定配置集合信号，由宿主随插件启停装卸属主服务。
``lifecycle`` 判定游戏类型与桌面分身能力。有运行任务时 ``teardown_blockers`` 拒绝停用。

规则 L：本包任何位置（含函数体内）都不导入别的插件包（三块服务插件、通用 MFW、MSS）；要它们做的事一律经
服务调（``services.client``）。两块库（``maafw_interface``、``maafw_interface.native``）与专项共用库
（``maafw_interface.host``）不是插件。
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from auto_mas_core import Config, ScriptAdapterPlugin, ScriptTypeDecl, TaskMode
from auto_mas_core.host.utils import get_logger
from fastapi import APIRouter
from maafw_interface.host.config_signals import (
    bind_config_signals,
    require_config_signals,
)
from maafw_interface.host.owner_entry import (
    ConfigOwner,
    OwnerServiceMixin,
    owner_service_prefix,
)

from . import lifecycle
from .config import M9AConfig, M9AUserConfig
from .expander import M9AExpander, _prefetch_check, active_runs
from .panel_api import router as panel_router
from .restore import RESTORE_POOLS
from .rules import M9A_PLAN_RULES
from .services import PLUGIN_ID, SLOT, client

# 同一个开发版 SDK 号码同时出现在让位前后的宿主：宿主仍内置 M9A 时拒绝加载，避免同名类型冲突。
_builtin = (
    getattr(getattr(Config, "ScriptConfig", None), "entry_types", None) or {}
).get("M9AConfig")
if _builtin is not None and _builtin.__module__.startswith("app."):
    raise ImportError("当前 AUTO-MAS 仍内置 MFW / M9A / MSS，请换到让位分支")
require_config_signals()

logger = get_logger("M9A 专项插件")

# 属主名沿用内置时的 ``m9a_adapter``：视图目录、导入报告里记的属主不变
M9A_OWNER = PLUGIN_ID
#: 属主服务名前缀（``maafw.owner.m9a_adapter.v1``），8 个操作挂在它下面
OWNER_SERVICE = owner_service_prefix(M9A_OWNER)


def _project_mismatch(interface: Any) -> str | None:
    """M9A 托管要换进来的项目不是 M9A 项目时给用户看的拒收原因；能收或识别出错时返回 None。"""

    from .rules import TYPE_KEY, is_m9a_project

    try:
        if is_m9a_project(interface):
            return None
    except Exception as exc:  # noqa: BLE001 - 识别出错不该挡住导入
        logger.warning(f"MaaFW 特调 {TYPE_KEY} 识别项目失败，不拦截：{exc}")
        return None
    return f"这不是 {TYPE_KEY} 项目。要用别的项目，请新建通用 MFW 托管。"


#: 本插件名下托管的属主：项目服务经属主服务现取，按确切类型认领 ``M9AConfig``；带 M9A 的建计划规则表与
#: 「不是 M9A 项目」的拒收原因。管理器本地读写本托管的项目记录也经它（``manager._owner_entry``）
OWNER = ConfigOwner(
    M9A_OWNER,
    lambda: M9AConfig,
    plan_rules=M9A_PLAN_RULES,
    project_mismatch=_project_mismatch,
)

router = APIRouter()
router.include_router(
    panel_router, prefix=f"/api/plugin/{PLUGIN_ID}", include_in_schema=False
)


class Plugin(OwnerServiceMixin, ScriptAdapterPlugin):
    script_type_key = "M9A"
    wants = ("obs.save_replay",)
    requires = (
        "maafw.project.v2.peek",
        "maafw.project.v2.context",
        "maafw.project.v2.open",
        "maafw.project.v2.reserve",
        "maafw.project.v2.release",
        "maafw.project.v2.ensure_view",
        "maafw.project.v2.cloned",
        "maafw.project.v2.removed",
        "maafw.project.v2.confirm",
        "maafw.project.v2.repair",
        "maafw.project.v2.finish",
        "maafw.project.v2.status",
        "maafw.project.v2.import",
        "maafw.update.v2.discover",
        "maafw.update.v2.apply",
        "maafw.update.v2.manual",
        "maafw.update.v2.manual_job",
        "maafw.update.v2.mirror_cdk",
        "maafw.runtime.v2.check",
        "maafw.runtime.v2.prepare",
        "maafw.run.v2.pretask",
        "maafw.run.v2.plan",
        "maafw.run.v2.finish",
        "maafw.job.v2.poll",
        "maafw.job.v2.stop",
        "maafw.job.v2.close",
    )
    provides_services = {
        "maafw.owner.m9a_adapter.v1.list": "owner_list",
        "maafw.owner.m9a_adapter.v1.read": "owner_read",
        "maafw.owner.m9a_adapter.v1.check_source_path": "owner_check_source_path",
        "maafw.owner.m9a_adapter.v1.plan_rules": "owner_plan_rules",
        "maafw.owner.m9a_adapter.v1.project_mismatch": "owner_project_mismatch",
        "maafw.owner.m9a_adapter.v1.lock": "owner_lock",
        "maafw.owner.m9a_adapter.v1.unlock": "owner_unlock",
        "maafw.owner.m9a_adapter.v1.write": "owner_write",
        "maafw.owner.m9a_adapter.v1.project_ready": "owner_project_ready",
    }
    owner_entry = OWNER
    api_router = router
    decl = ScriptTypeDecl(
        script_type=M9AConfig,
        user_type=M9AUserConfig,
        expander_class=M9AExpander,
        plan_type=None,
        supported_modes=(TaskMode.AUTO_PROXY,),
        prefetch_check=_prefetch_check,
        supports_mod_avd=True,
        activity_game="reverse1999",
        execution_session_check=lifecycle.execution_session_check,
        restore_pools=RESTORE_POOLS,
        first_account_mode="wizard",
    )

    # 契约生成器只解析当前包的签名，实际处理统一由公共库负责。
    def owner_list(self, request: Mapping[str, Any] | None = None) -> dict[str, Any]:
        return super().owner_list(request)

    def owner_read(self, request: Mapping[str, Any]) -> dict[str, Any]:
        return super().owner_read(request)

    def owner_check_source_path(self, request: Mapping[str, Any]) -> dict[str, Any]:
        return super().owner_check_source_path(request)

    def owner_plan_rules(
        self, request: Mapping[str, Any] | None = None
    ) -> dict[str, Any]:
        return super().owner_plan_rules(request)

    def owner_project_mismatch(self, request: Mapping[str, Any]) -> dict[str, Any]:
        return super().owner_project_mismatch(request)

    async def owner_lock(self, request: Mapping[str, Any]) -> dict[str, Any]:
        return await super().owner_lock(request)

    async def owner_unlock(self, request: Mapping[str, Any]) -> dict[str, Any]:
        return await super().owner_unlock(request)

    async def owner_write(self, request: Mapping[str, Any]) -> dict[str, Any]:
        return await super().owner_write(request)

    async def owner_project_ready(self, request: Mapping[str, Any]) -> dict[str, Any]:
        return await super().owner_project_ready(request)

    async def pre_enable(self) -> None:
        refs = {
            "PlanConfig": Config.PlanConfig,
            "games": Config.GameConfig,
            "ScriptConfig": Config.ScriptConfig,
        }
        M9AConfig.related_config = refs
        M9AUserConfig.related_config = refs

    async def on_enable(self) -> None:
        # 只有启用成功后宿主才会发布 provides_services，失败时不会留下属主登记。
        SLOT.bind(self.services)
        try:
            self._disconnect_config_signals = bind_config_signals(
                Config.ScriptConfig,
                M9AConfig,
                M9AUserConfig,
                owner=M9A_OWNER,
                client=client,
            )
        except BaseException:
            await self._release_bindings()
            raise

    async def on_disable(self) -> None:
        await self._release_bindings()

    async def on_fail_cleanup(self, during, lifecycle_context, exc) -> None:
        # on_enable 成功后，宿主仍可能在登记类型或挂载路由时失败。
        await self._release_bindings()

    async def on_teardown(self) -> None:
        # 退出时宿主不再调用 on_disable，仍须解绑本实例的信号和服务槽。
        await self._release_bindings()

    async def _release_bindings(self) -> None:
        if not SLOT.bound or SLOT.resolver() is not self.services:
            return
        try:
            if disconnect := getattr(self, "_disconnect_config_signals", None):
                disconnect()
                self._disconnect_config_signals = None
        finally:
            SLOT.unbind()

    async def teardown_blockers(self) -> list[str]:
        """有 M9A 运行没结束时拒绝停用、重载、卸载（宿主还会另查托管锁）。"""

        count = active_runs()
        return [f"有 {count} 个 M9A 托管的运行还没结束"] if count else []


__all__ = ["M9A_OWNER", "OWNER_SERVICE", "Plugin"]
