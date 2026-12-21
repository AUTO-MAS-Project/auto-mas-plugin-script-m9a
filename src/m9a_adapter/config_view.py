#   AUTO-MAS: A Multi-Script, Multi-Config Management and Automation Software
#   Copyright © 2025-2026 AUTO-MAS Team
#   SPDX-License-Identifier: AGPL-3.0-or-later

"""M9A 流程读写配置的唯一入口：只给函数，返回普通值。

``account_run``（账号级）、``manager``（脚本级）与 ``config_hooks``（配置回调、恢复池）不直接读脚本配置、
账号配置的属性，一律经这里：
任务通过设备句柄管理模拟器。配置读写集中在这里。

以后配置类不再继承 ``MaaFWConfig``、换基类（``UserData`` → ``users``、``Info.Status`` → ``info.enabled``）时，
只改这一个模块。

读的时机与通用 MFW 流程（``runner_task`` / ``embedded_manager``）完全相同：每个函数都在调用那一刻现读，
不冻结——账号的 ``Data.*`` 由流程自己写、代理地址与静默模式受全局设置影响，托管级字段虽然在 X 锁里，
运行中的资源包修复仍可能改写导入报告。写字段一律「改一项、提交一次」，次数与先后照旧。
吃配置对象的现成宿主函数（``proxy_times_used_up``、
``fill_default_task_snapshots`` ……）也只在这里调。项目自动更新时机、更新代理、资源包修复的口径归项目服务
（``project_context``），流程经服务取，不在这里算。
"""

from __future__ import annotations

import inspect
import uuid
from collections.abc import Mapping
from pathlib import Path
from typing import Any

from auto_mas_core.host.core import Config
from maafw_interface.host.backup_archive import read_overlay_values
from maafw_interface.host.default_snapshot import fill_default_task_snapshots
from maafw_interface.host.desktop import (
    game_close_mode,
    game_launch_mode,
    game_resolution,
)
from maafw_interface.host.device_state import prefers_adb
from maafw_interface.host.option_secrets import (
    prepare_user_task_snapshot,
    script_task_snapshots,
    user_task_snapshot,
)
from maafw_interface.host.proxy_quota import (
    proxy_times_used_up as _proxy_times_used_up,
)
from maafw_interface.host.run_settings import period_limits as _period_limits
from maafw_interface.interface.models import MaaFWInterface
from maafw_interface.native.layout import view_dir
from maafw_interface.runner.plan_transforms import MaaFWPeriodLimits
from maafw_interface.runner.run_plan import resolve_run_selection

from m9a_adapter.config import M9AConfig

# ---------------------------------------------------------------------------
# 托管（脚本级）
# ---------------------------------------------------------------------------


def lookup_script(script_uid: uuid.UUID) -> Any:
    """宿主托管表里的这个托管；不存在时照原样抛 ``KeyError`` / ``ValueError``。"""

    return Config.ScriptConfig[script_uid]


def is_m9a_script(script: Any) -> bool:
    """按确切类型认 M9A 托管（不靠继承）。"""

    return type(script) is M9AConfig


def script_uid(script: Any) -> Any:
    """托管的 uid（``config_locks`` 的键）。"""

    return script.uid


def script_name(script: Any) -> Any:
    """托管名 ``Info.Name``。"""

    return script.Info.Name


def user_collection(script: Any) -> Any:
    """托管的账号集合（插件配置类里是 ``users``，原 ``UserData``）：按 uid 下标取账号配置，不存在时照原样抛 ``KeyError``。"""

    return script.users


def user_items(users: Any) -> list[tuple[uuid.UUID, Any]]:
    """账号集合里的全部账号：``[(账号 uid, 账号配置), ...]``，按配置里的顺序。"""

    return list(user_entries(users).items())


def user_entries(users: Any) -> Any:
    """账号集合底下的 uid → 账号配置映射（交给账号流程按 uid 取自己的账号）。"""

    return users if isinstance(users, Mapping) else users.data


def project_root(script_id: str, script: Any) -> Path:
    """有效项目根（视图），未 ``resolve()``；与配置无关，只由托管 ID 推出。"""

    del script  # 有效根不取决于配置，参数只为调用点不变
    return view_dir(script_id)


async def fill_default_snapshots(
    script_id: str,
    script: Any,
    *,
    user_ids: list[str] | None = None,
    holds_lock: bool = False,
) -> None:
    """新账号的默认任务队列（经 ``Config.update_user`` 走 M9A 的保存前钩子）；``user_ids`` 为
    ``None`` 时看托管下全部账号。

    ``holds_lock``：宿主 L2 替这一轮持着托管的 X 锁（管理器的 ``_host_locked_config`` 不为 None）。
    共用库带这个参数时照常写；0.3.0 的共用库没有它，就不传（托管锁着时跳过，与原来相同）。按函数
    签名认，不看版本号。
    """

    if (
        holds_lock
        and "holds_lock" in inspect.signature(fill_default_task_snapshots).parameters
    ):
        await fill_default_task_snapshots(script_id, script, user_ids, holds_lock=True)
    else:
        await fill_default_task_snapshots(script_id, script, user_ids)


def controller_name(script: Any) -> str:
    """托管显式选的 controller ``Info.Controller``；读不到按空串。"""

    return str(_value(script, "Info", "Controller") or "")


def update_channel(script: Any) -> str:
    """项目更新渠道 ``Update.Channel``；空按 ``stable``（复制托管时目标挂这个渠道组）。"""

    return str(_value(script, "Update", "Channel") or "stable")


async def clear_follow_source(script: Any) -> None:
    """复制托管时关掉目标的「跟随来源目录（开发者模式）」，不经可见性检查（改一项、提交一次）。"""

    await script.update(
        type(script).model_validate({"Embedded": {"FollowSource": False}}),
        check_visibility=False,
    )


def source_path(script: Any) -> str:
    """导入来源 ``Info.Path``，去掉首尾空白。"""

    return str(script.Info.Path or "").strip()


def run_selection(
    script: Any, interface_model: MaaFWInterface, *, device=None
) -> tuple[str | None, str | None]:
    """``(交给建计划的 controller 名, 实际生效的 resource 名)``，口径见 ``resolve_run_selection``。

    用户在托管页显式选的 controller 优先（为什么不按「配了模拟器」优先，见通用流程
    ``runner_task._select_run_selection`` 的说明）。
    """

    return resolve_run_selection(
        interface_model,
        configured_controller=str(script.Info.Controller or ""),
        emulator_selected=device is not None
        and device.control.config.info.type == "emulator",
        configured_resource=str(script.Info.Resource or ""),
    )


def settle_selection(
    script: Any, interface_model: MaaFWInterface
) -> tuple[str | None, str | None]:
    """保存前整理（``config_hooks``）用的 ``(controller 名, 生效的 resource 名)``。

    口径同 :func:`run_selection`，只是 ``Info.Controller`` / ``Info.Resource`` 读不到时按空串（照旧风味路径
    ``sanitize_user_task_update`` 的读法）。
    """

    return resolve_run_selection(
        interface_model,
        configured_controller=str(_value(script, "Info", "Controller") or ""),
        emulator_selected=prefers_adb(script),
        configured_resource=str(_value(script, "Info", "Resource") or ""),
    )


def login_mode(script: Any) -> str:
    """``Run.LoginMode`` 去掉首尾空白；读不到按空串（项目自登录）。"""

    return str(_value(script, "Run", "LoginMode") or "").strip()


def hotkeys_raw(script: Any) -> Any:
    return script.Game.Hotkeys


def run_times_limit(script: Any) -> Any:
    """``Run.RunTimesLimit`` 原值（日志里的分母照原值写）。"""

    return script.Run.RunTimesLimit


def run_time_limit(script: Any) -> Any:
    return script.Run.RunTimeLimit


def task_time_limit_raw(script: Any) -> tuple[Any, Any]:
    """``(Run.TaskTimeLimit, Run.TaskTimeLimitOverrides)`` 原值。"""

    run = script.Run
    return run.TaskTimeLimit, run.TaskTimeLimitOverrides


def loop_guard_raw(script: Any) -> Any:
    """``Run.LoopGuard`` 的原值（原地打转检测，配置默认开）；读不到按关。"""

    try:
        return script.Run.LoopGuard
    except Exception:
        return None


def period_limits(script: Any) -> MaaFWPeriodLimits:
    run = script.Run
    return _period_limits(run.DailyOnceTasks, run.WeeklyOnceTasks, run.MonthlyOnceTasks)


def game_update_mode(script: Any) -> str:
    return str(script.Run.GameUpdateMode or "Off")


def game_wait_time(script: Any) -> Any:
    return script.Game.WaitTime


def game_package_name(script: Any) -> Any:
    return script.Game.PackageName


def configured_hwnd(script: Any) -> Any:
    return script.Device.HWnd


def adb_path_raw(script: Any) -> Any:
    return script.Device.AdbPath


def adb_methods_raw(script: Any) -> tuple[Any, Any]:
    """``(Device.AdbScreencapMethods, Device.AdbInputMethods)`` 原值。"""

    device = script.Device
    return device.AdbScreencapMethods, device.AdbInputMethods


def win32_methods_raw(script: Any) -> tuple[Any, Any, Any]:
    """``(Win32ScreencapMethod, Win32MouseMethod, Win32KeyboardMethod)`` 原值。"""

    device = script.Device
    return (
        device.Win32ScreencapMethod,
        device.Win32MouseMethod,
        device.Win32KeyboardMethod,
    )


def all_task_snapshots(script: Any) -> list[Any]:
    """托管下全部账号 ``Task.TaskSnapshot`` 的原值（``.project.log`` 打码用）。"""

    return script_task_snapshots(script)


# ---------------------------------------------------------------------------
# 全局设置
# ---------------------------------------------------------------------------


def silent_mode() -> bool:
    """全局「静默模式」（``Function.IfSilence``）；调用那一刻现读。"""

    return bool(Config.setting.Function.IfSilence)


def client_version() -> str:
    """建计划时写进 ``PI_CLIENT_VERSION`` 的宿主版本号（解析库改由调用方传）；读不到给空串。"""

    try:
        return str(Config.VERSION or "")
    except Exception:  # noqa: BLE001 - 读不到版本号不该挡住建计划
        return ""


# ---------------------------------------------------------------------------
# 账号
# ---------------------------------------------------------------------------


def user_uid(user: Any) -> Any:
    """账号的 uid。"""

    return user.uid


def user_name(user: Any) -> Any:
    return user.Info.Name


def runnable(user: Any) -> bool:
    """账号已启用、剩余天数没耗尽（管理器筛账号）。"""

    return bool(user.Info.Status and user.Info.RemainedDay != 0)


def proxy_times_used_up(user: Any, script: Any, today: str) -> bool:
    """今日代理次数是否已达上限（``proxy_quota``，与通用 MFW 同一判据）。"""

    return _proxy_times_used_up(user, script, today)


def overlay_values(user: Any) -> dict:
    """账号 MAS 字段侧车的值（运行前归档用）。"""

    return read_overlay_values(user)


def account_id(user: Any) -> str:
    """``Info.Id`` 去掉首尾空白（切号目标 / MAS 登录要选中的昵称）；读不到按空串。"""

    return str(_value(user, "Info", "Id") or "").strip()


def settle_user_info(user: Any, incoming_info: dict[str, Any]) -> dict[str, Any]:
    """这次写入之后该账号 ``Info`` 的样子：``{"Id": ..., "Notes": ...}``，本次写入带了就取写入值，
    没带就取账号现值（读不到按 None）。"""

    return {
        name: incoming_info[name]
        if name in incoming_info
        else _value(user, "Info", name)
        for name in ("Id", "Notes")
    }


def seal_task_snapshot(script_id: str, script: Any, snapshot: Any) -> Any:
    """保存前加密快照里的密码（``option_secrets.prepare_user_task_snapshot``）。"""

    return prepare_user_task_snapshot(
        script_id=script_id, script_config=script, snapshot=snapshot
    )


async def replace_user_fields(user: Any, overlay: dict[str, dict]) -> None:
    """配置恢复：按分组字段整体回填账号（``user.update(账号类.model_validate(overlay))``）。"""

    await user.update(type(user).model_validate(overlay))


def task_snapshot_raw(user: Any) -> Any:
    return user.Task.TaskSnapshot


def task_snapshot_secret_raw(user: Any | None) -> Any | None:
    """打码用的快照原值（``option_secrets.user_task_snapshot``：没有账号、读不出来都是 None）。"""

    return user_task_snapshot(user)


def selected_preset(user: Any) -> str:
    return str(user.Task.SelectedPreset or "").strip()


def script_before_task(user: Any) -> tuple[bool, Any]:
    """``(Info.IfScriptBeforeTask, Info.ScriptBeforeTask)``；开关关着时不读路径。"""

    info = user.Info
    if not info.IfScriptBeforeTask:
        return False, None
    return True, info.ScriptBeforeTask


def script_after_task(user: Any) -> tuple[bool, Any]:
    """``(Info.IfScriptAfterTask, Info.ScriptAfterTask)``；开关关着时不读路径。"""

    info = user.Info
    if not info.IfScriptAfterTask:
        return False, None
    return True, info.ScriptAfterTask


def proxy_times(user: Any) -> Any:
    return user.Data.ProxyTimes


def remained_day(user: Any) -> Any:
    return user.Info.RemainedDay


def last_proxy_date(user: Any) -> Any:
    return user.Data.LastProxyDate


def period_records_raw(user: Any) -> Any:
    return user.Data.PeriodTaskRecords


async def set_last_proxy_date(user: Any, value: Any) -> None:
    user.Data.LastProxyDate = value
    await user.commit()


async def set_proxy_times(user: Any, value: int) -> None:
    user.Data.ProxyTimes = value
    await user.commit()


async def set_remained_day(user: Any, value: int) -> None:
    user.Info.RemainedDay = value
    await user.commit()


async def set_last_proxy_status(user: Any, value: str) -> None:
    user.Data.LastProxyStatus = value
    await user.commit()


async def set_period_records(user: Any, value: str) -> None:
    user.Data.PeriodTaskRecords = value
    await user.commit()


def _value(config: Any, group: str, name: str) -> Any:
    """``config.<group>.<name>``；缺分组或缺字段时返回 None（假配置对象缺项时按空处理）。"""

    try:
        return getattr(getattr(config, group), name)
    except Exception:  # noqa: BLE001
        return None


__all__ = [
    "account_id",
    "adb_methods_raw",
    "adb_path_raw",
    "all_task_snapshots",
    "clear_follow_source",
    "client_version",
    "configured_hwnd",
    "controller_name",
    "fill_default_snapshots",
    "game_close_mode",
    "game_launch_mode",
    "game_package_name",
    "game_resolution",
    "game_update_mode",
    "game_wait_time",
    "hotkeys_raw",
    "is_m9a_script",
    "last_proxy_date",
    "login_mode",
    "lookup_script",
    "loop_guard_raw",
    "overlay_values",
    "period_limits",
    "period_records_raw",
    "project_root",
    "proxy_times",
    "proxy_times_used_up",
    "remained_day",
    "replace_user_fields",
    "run_selection",
    "run_time_limit",
    "run_times_limit",
    "runnable",
    "script_after_task",
    "script_before_task",
    "script_name",
    "script_uid",
    "seal_task_snapshot",
    "selected_preset",
    "set_last_proxy_date",
    "set_last_proxy_status",
    "set_period_records",
    "set_proxy_times",
    "set_remained_day",
    "settle_selection",
    "settle_user_info",
    "silent_mode",
    "source_path",
    "task_snapshot_raw",
    "task_snapshot_secret_raw",
    "task_time_limit_raw",
    "update_channel",
    "user_collection",
    "user_entries",
    "user_items",
    "user_name",
    "user_uid",
    "win32_methods_raw",
]
