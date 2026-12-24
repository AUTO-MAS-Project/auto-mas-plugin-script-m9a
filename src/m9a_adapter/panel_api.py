"""M9A 编辑面板的作用域端点。"""

import asyncio
import json
from pathlib import Path
from typing import Annotated, Any, Literal
from uuid import UUID

from auto_mas_core import Config, Plugin
from fastapi import APIRouter, Depends, HTTPException, Request
from maafw_interface.host.device_state import prefers_adb
from maafw_interface.host.owner_entry import record_payload
from maafw_interface.host.services import (
    PROJECT_CONTEXT,
    PROJECT_VIEW_ENSURE,
    Reply,
    project_context_request,
    view_ensure_request,
)
from maafw_interface.host.snapshot_privacy import public_queue_snapshot
from maafw_interface.interface.loader import (
    MaaFWInterfaceLoadError,
    load_interface_model_cached,
)
from maafw_interface.interface.models import password_input_names
from maafw_interface.interface.preview import (
    apply_preview_plan_rules,
    build_interface_preview_data,
)
from maafw_interface.runner.game_package import resolve_game_package, resource_paths_for
from pydantic import BaseModel, Field, JsonValue, StringConstraints

from . import shell_api
from .config import M9AConfig
from .managed import (
    LOGIN_MODE_MAS,
    MANAGED_ENTRIES,
    OFFICIAL_RESOURCE_NAME,
    SWITCH_ACCOUNT_ENTRY,
)
from .rules import M9A_PLAN_RULES
from .services import (
    ENV_PREPARE,
    PLUGIN_ID,
    PROJECT_IMPORT,
    PROJECT_STATUS,
    UPDATE_CDK,
    UPDATE_JOB,
    UPDATE_MANUAL,
    client,
)

router = APIRouter()


def _authorize(request: Request, entry, page: str) -> None:
    activation = request.headers.get("x-plugin-ui-activation", "")
    if (
        request.headers.get("x-plugin-ui-provider") != PLUGIN_ID
        or request.headers.get("x-plugin-ui-page") != page
    ):
        raise HTTPException(403, "面板与配置类型不匹配")
    mount = Plugin.resolve_frontend_surfaces(entry).get(page)
    if mount is None or mount.activationId != activation:
        raise HTTPException(409, "插件界面已失效，请重新打开")


def _script(script_id: UUID) -> M9AConfig:
    try:
        script = Config.ScriptConfig[script_id]
    except KeyError as exc:
        raise HTTPException(404, "找不到 M9A 托管") from exc
    if type(script) is not M9AConfig:
        raise HTTPException(404, "找不到 M9A 托管")
    return script


async def _script_panel(request: Request, script_id: UUID) -> M9AConfig:
    script = _script(script_id)
    _authorize(request, script, "script")
    return script


async def _user_panel(request: Request, script_id: UUID, user_id: UUID) -> M9AConfig:
    script = _script(script_id)
    try:
        user = script.users[user_id]
    except KeyError as exc:
        raise HTTPException(404, "找不到 M9A 账号") from exc
    _authorize(request, user, "user")
    return script


ScriptPanel = Annotated[M9AConfig, Depends(_script_panel)]
UserPanel = Annotated[M9AConfig, Depends(_user_panel)]


def _writable(script: M9AConfig) -> None:
    if script.is_locked:
        raise HTTPException(409, "托管正忙，稍后重试")


def _checked(reply: Reply) -> Reply:
    if reply.failed or reply.skipped:
        raise HTTPException(503 if reply.lost else 409, reply.message)
    return reply


async def _root(script: M9AConfig) -> Path:
    service = client("编辑面板项目视图")
    if script.is_locked:
        # 只读面板也可查看任务，但不在锁定时重建视图。
        record = record_payload(str(script.uid), script)
        reply = await service.call(PROJECT_CONTEXT, project_context_request(record))
        return Path(_checked(reply)["view_dir"])
    reply = await service.run(
        PROJECT_VIEW_ENSURE, view_ensure_request(str(script.uid), "")
    )
    return Path(_checked(reply)["root"])


def _read_preview(root: Path):
    preview = build_interface_preview_data(
        root, load_interface_model_cached(root)
    ).model_dump()
    apply_preview_plan_rules(preview, M9A_PLAN_RULES)
    return preview


def _has_project(script: M9AConfig) -> bool:
    return script.Info.Path is not None or script.Embedded.ImportedAt is not None


async def _preview(script: M9AConfig):
    if not _has_project(script):
        return None
    root = await _root(script)
    try:
        return await asyncio.to_thread(_read_preview, root)
    except MaaFWInterfaceLoadError as exc:
        raise HTTPException(422, str(exc)) from exc


def _emulator_type(script: M9AConfig) -> str | None:
    """绑定的模拟器类型，键与预览的 ``controlCapabilities.emulatorExtras`` 一致。"""
    if not prefers_adb(script):
        return None
    key = Plugin.game_type_key(Config.GameConfig[script.game.game_id])
    return "general" if key == "general_emulator" else key


@router.get("/editor/script/{script_id}")
async def script_context(script: ScriptPanel):
    preview = None
    preview_error = ""
    try:
        preview = await _preview(script)
    except HTTPException as exc:
        # 读不出项目时页面照常打开，给出原因和「重试」
        preview_error = str(exc.detail)
    embedded = None
    if _has_project(script):
        # 老托管第一次打开时，读预览才会补建项目副本，状态要在它之后取
        request = {"script_id": str(script.uid)}
        reply = await client("编辑面板").call(PROJECT_STATUS, request)
        embedded = _checked(reply)["data"]
    return {
        "embedded": embedded,
        "preferAdb": prefers_adb(script),
        "emulatorType": _emulator_type(script),
        "preview": preview,
        "previewError": preview_error,
    }


@router.get("/editor/user/{script_id}/{user_id}")
async def user_context(script: UserPanel, user_id: UUID):
    return {
        "controller": script.Info.Controller,
        "resource": script.Info.Resource,
        "preferAdb": prefers_adb(script, script.users[user_id]),
        "templates": script.Task.Templates,
        "managedEntries": sorted(MANAGED_ENTRIES),
        "accountSwitchResource": (
            None if script.Run.LoginMode == LOGIN_MODE_MAS else OFFICIAL_RESOURCE_NAME
        ),
        "accountSwitchEntry": SWITCH_ACCOUNT_ENTRY,
        "preview": await _preview(script),
    }


# 以下几个端点只做鉴权加转发：路径与项目类型校验、写回配置、占用判断都在项目服务里，
# 失败时原话交给面板。


async def _start_job(service: str, request: dict[str, Any]) -> dict[str, str]:
    reply = _checked(await client("编辑面板").call(service, request))
    return {"job_id": reply["job_id"]}


class ImportProjectIn(BaseModel):
    path: str = Field(min_length=1)


@router.post("/editor/script/{script_id}/project")
async def import_project(script: ScriptPanel, payload: ImportProjectIn):
    return await _start_job(
        PROJECT_IMPORT, {"script_id": str(script.uid), "source_path": payload.path}
    )


@router.post("/editor/script/{script_id}/sync")
async def sync_project(script: ScriptPanel):
    return await _start_job(
        PROJECT_IMPORT, {"script_id": str(script.uid), "source_path": None}
    )


class EnvironmentIn(BaseModel):
    force: bool = False


@router.post("/editor/script/{script_id}/environment")
async def prepare_environment(script: ScriptPanel, payload: EnvironmentIn):
    return await _start_job(
        ENV_PREPARE, {"script_id": str(script.uid), "force": payload.force}
    )


@router.get("/editor/script/{script_id}/job/{job_id}")
async def poll_job(script: ScriptPanel, job_id: str, cursor: int = 0):
    """取导入 / 准备环境作业的新进度；做完的那次连同结果一起交回，并把作业关掉。"""
    service = client("编辑面板")
    page = _checked(
        await service.call(
            "maafw.job.v2.poll", {"job_id": job_id, "cursor": cursor, "wait": 1}
        )
    )
    if page["done"]:
        await service.call("maafw.job.v2.close", {"job_id": job_id})
    return {key: page[key] for key in ("events", "cursor", "done", "result")}


class UpdateProjectIn(BaseModel):
    action: Literal["check", "apply"]


@router.post("/editor/script/{script_id}/update")
async def update_project(script: ScriptPanel, payload: UpdateProjectIn):
    reply = await client("编辑面板").call(
        UPDATE_MANUAL, {"script_id": str(script.uid), "action": payload.action}
    )
    if reply.lost:
        raise HTTPException(503, reply.message)
    # 更新失败也照常交回：面板要用过程和作业 ID 收尾
    return {
        "ok": reply.ok,
        "message": reply.message,
        "job_id": reply.get("job_id"),
        "data": reply.get("data"),
        "events": reply.get("events", []),
    }


@router.get("/editor/script/{script_id}/update/job")
async def update_job(script: ScriptPanel):
    request = {"script_id": str(script.uid)}
    return _checked(await client("编辑面板").call(UPDATE_JOB, request))["data"]


class MirrorCdkIn(BaseModel):
    cdk: str = Field(repr=False)


@router.post("/editor/script/{script_id}/mirror-cdk")
async def mirror_cdk(script: ScriptPanel, payload: MirrorCdkIn):
    request = {"script_id": str(script.uid), "cdk": payload.cdk}
    return _checked(await client("编辑面板").call(UPDATE_CDK, request))["data"]


@router.get("/editor/script/{script_id}/global-cdk")
async def global_cdk(script: ScriptPanel):
    """MAS 更新设置里的 CDK，托管没填过时用来预填。"""
    return {"cdk": Config.setting.Update.MirrorChyanCDK}


class PackageIn(BaseModel):
    resource: str


@router.post("/editor/script/{script_id}/game-package")
async def game_package(script: ScriptPanel, payload: PackageIn):
    root = await _root(script)

    def resolve():
        try:
            interface = load_interface_model_cached(root)
        except MaaFWInterfaceLoadError as exc:
            raise HTTPException(422, str(exc)) from exc
        return resolve_game_package(
            resource_paths_for(root, interface, payload.resource)
        )

    result = await asyncio.to_thread(resolve)
    return {"package": result.package, "candidates": result.candidates}


@router.get("/editor/user/{script_id}/{user_id}/queues")
async def other_queues(script: UserPanel, user_id: UUID):
    root = await _root(script)
    interface = await asyncio.to_thread(load_interface_model_cached, root)
    fields = password_input_names(interface)
    await Config.get_user(str(script.uid), None)
    queues = []
    for uid, user in script.users.items():
        if uid == user_id:
            continue
        snapshot = public_queue_snapshot(json.loads(user.Task.TaskSnapshot), fields)
        queues.append({"id": uid, "name": user.Info.Name, "snapshot": snapshot})
    return queues


class QueueTemplate(BaseModel):
    name: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    snapshot: dict[str, JsonValue]


class SaveTemplatesIn(BaseModel):
    before: str
    templates: list[QueueTemplate]


@router.put("/editor/user/{script_id}/{user_id}/templates")
async def save_templates(script: UserPanel, payload: SaveTemplatesIn):
    _writable(script)
    if len({item.name for item in payload.templates}) != len(payload.templates):
        raise HTTPException(422, "模板名称不能重复")
    templates = []
    if payload.templates:
        root = await _root(script)
        interface = await asyncio.to_thread(load_interface_model_cached, root)
        fields = password_input_names(interface)
        for template in payload.templates:
            snapshot = public_queue_snapshot(template.snapshot, fields)
            templates.append({"name": template.name, "snapshot": snapshot})
    # 在准备数据后核对现值并提交，避免覆盖另一个账号刚改的模板。
    ticket = await script.try_lock_x(cascade=False)
    if ticket is None:
        raise HTTPException(409, "托管正忙，稍后重试")
    try:
        if script.Task.Templates != payload.before:
            raise HTTPException(409, "模板已在别处修改，请重新加载")
        await script.update(
            M9AConfig.model_validate(
                {"Task": {"Templates": json.dumps(templates, ensure_ascii=False)}}
            )
        )
    finally:
        await script.unlock(ticket)
    return {"templates": script.Task.Templates}


class ShellPathIn(BaseModel):
    path: str | None = None


@router.post("/editor/script/{script_id}/shell")
async def script_shell_instances(script: ScriptPanel, payload: ShellPathIn):
    return {"data": await shell_api.list_shell_instances(script, payload.path)}


class ShellImportIn(BaseModel):
    instances: list[str] = Field(min_length=1)


@router.post("/editor/script/{script_id}/shell/import")
async def import_shell_users(script: ScriptPanel, payload: ShellImportIn):
    _writable(script)
    return {"data": await shell_api.import_shell_instances(script, payload.instances)}


@router.post("/editor/user/{script_id}/{user_id}/shell")
async def user_shell_instances(script: UserPanel, payload: ShellPathIn):
    return {"data": await shell_api.list_shell_instances(script, payload.path)}


class ShellApplyIn(ShellPathIn):
    instance: str = Field(min_length=1)


@router.post("/editor/user/{script_id}/{user_id}/shell/apply")
async def apply_shell_queue(script: UserPanel, user_id: UUID, payload: ShellApplyIn):
    _writable(script)
    return {
        "data": await shell_api.apply_shell_instance_to_user(
            script, user_id=user_id, instance_id=payload.instance, path=payload.path
        )
    }
