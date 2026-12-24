"""验证M9A 的编辑块、原生前端产物挂载和 wheel 分发。"""

import json
import os
from email.parser import BytesParser
from pathlib import Path
from shutil import copy2, copytree
from urllib.parse import urlsplit
from zipfile import ZipFile

import pytest
from app.api import plugin_router, scripts_router
from app.api._config_editors import config_editor_context
from app.config import ConfigCollection, config_manager
from app.core import Config, Plugin
from app.core.i18n import I18nManager
from app.models.config import PluginRecord, PluginRegistryCollection
from app.plugin.calls import CallGate
from app.plugin.frontend import MountedFrontend
from app.plugin.http import HttpRegistry
from app.plugin.types import PluginState
from fastapi import FastAPI
from httpx import ASGITransport, AsyncClient
from maafw_interface.host.services import PROJECT_VIEW_ENSURE, Reply
from maafw_interface.native.layout import view_dir

import m9a_adapter
from m9a_adapter import panel_api, services, shell_api
from m9a_adapter.config import M9AConfig, M9AUserConfig
from m9a_adapter.plugin import OWNER
from m9a_adapter.plugin import Plugin as Adapter

NAME = "m9a_adapter"
SOURCE = Path(__file__).resolve().parents[1]
PACKAGE = Path(m9a_adapter.__file__).resolve().parent
LOCALES = ("zh-CN", "en-US", "ja-JP")


@pytest.mark.asyncio
async def test_script_list_metadata():
    script = M9AConfig.build(Info={"ProjectLabel": "M9A test"})
    assert script.model_dump()["info"]["project_label"] == "M9A test"

    user = M9AUserConfig.build()
    await user.activate()
    await user.update(
        M9AUserConfig.build(
            Info={"Id": "target", "Password": "example", "Notes": "test"}
        )
    )
    data = user.model_dump()
    info = data["info"]
    assert (info["id"], info["password"]) == ("target", "example")
    assert info["tags"] == json.loads(data["Info"]["Tag"])
    assert [tag["text"] for tag in info["tags"]] == [
        "上次：未运行",
        "任务：未代理",
        "剩余天数：无期限",
        "备注：test",
    ]
    saved = user.model_dump(context={"audience": "persist"})
    assert {"id", "password", "tags"}.isdisjoint(saved["info"])


def test_script_list_tag_error(monkeypatch):
    def fail(self):
        raise ValueError("tag error")

    monkeypatch.setattr(M9AUserConfig, "getTags", fail)
    data = M9AUserConfig.build().model_dump()
    assert data["info"]["tags"] == [{"text": "tag error", "color": "red"}]
    assert data["Info"]["Tag"] == "tag error"


async def mount_frontend(monkeypatch, *, script_payload=None):
    scripts = ConfigCollection.build([M9AConfig], payload=script_payload)
    registry = PluginRegistryCollection.build()
    if script_payload is None:
        await scripts.activate()
    await registry.activate()
    record_id = registry.add(
        PluginRecord,
        payload={"info": {"plugin_name": NAME, "state": PluginState.ENABLED}},
    )
    await registry.commit()
    adapter = Adapter()
    record = registry[record_id]
    record._plugin_cls = Adapter
    record._plugin = adapter
    monkeypatch.setattr(Config, "ScriptConfig", scripts)
    monkeypatch.setitem(config_manager._collections, "ScriptConfig", scripts)
    monkeypatch.setattr(Config, "plugin_registry", registry)
    monkeypatch.setattr(Plugin, "script_types", {record.uid: Adapter.decl})
    await adapter.pre_enable()

    gate = CallGate()
    monkeypatch.setitem(Plugin._calls, record.uid, gate)
    frontend = MountedFrontend.load(PACKAGE, NAME, "M9A", None, gate)
    assert frontend is not None
    assert frontend.diagnostics == []
    assert frontend.block_pages == frozenset()
    assert [
        (item.surface, item.scriptType, item.page) for item in frontend.bindings
    ] == [
        ("script", "M9A", "script"),
        ("setup", "M9A", "script"),
        ("user", "M9A", "user"),
    ]

    app = FastAPI()
    app.include_router(plugin_router)
    app.include_router(scripts_router)
    http = HttpRegistry()
    monkeypatch.setattr(Plugin, "http", http)
    http.bind_app(app)
    http.mount(NAME, [], router=Adapter.api_router, frontend=frontend, gate=gate)
    return app, frontend


@pytest.mark.asyncio
async def test_built_panels_served_for_native_mount(monkeypatch):
    app, frontend = await mount_frontend(monkeypatch)
    root = f"/api/plugin/{NAME}/ui/{frontend.revision}"
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        for page in ("script", "user"):
            page_info = frontend.pages[page]["web"]
            assert page_info.panelApi == 2
            assert page_info.entry == f"{page}.js"
            assert page_info.styles == [f"{page}.css"]

            js_resp = await client.get(f"{root}/{page}.js")
            assert js_resp.status_code == 200
            assert js_resp.headers["Content-Type"].startswith("text/javascript")
            assert js_resp.headers["X-Content-Type-Options"] == "nosniff"
            assert "__AUTO_MAS_PLUGIN_MODULE__" in js_resp.text
            assert "__AUTO_MAS_HOST__" in js_resp.text

            css_resp = await client.get(f"{root}/{page}.css")
            assert css_resp.status_code == 200
            assert css_resp.headers["Content-Type"].startswith("text/css")
            assert css_resp.headers["X-Content-Type-Options"] == "nosniff"

    manager = I18nManager(Config.resource_path / "i18n")
    manager.set_package_roots({NAME: PACKAGE})
    for locale in LOCALES:
        messages, _ = await manager.get_messages(locale)
        panel = messages["plugins"][NAME]["panel"]
        assert all(
            panel[key]
            for key in (
                "project",
                "queue",
                "sourceHint",
                "LoginMode",
                "GameUpdateMode",
                "accountRecordHint",
                "accountRecordPlaceholder",
                "managedTaskWarning",
            )
        )
        assert (
            messages["plugins"][NAME]["user"]["config"]["Info"]["Id"]["tip"]
            == panel["accountRecordHint"]
        )


@pytest.mark.asyncio
async def test_editor_blocks_and_scoped_routes(monkeypatch, tmp_path):
    app, frontend = await mount_frontend(monkeypatch)
    assert Adapter.decl.first_account_mode == "wizard"
    script_uid, script = await Config.add_script("M9A")
    script_id = str(script_uid)
    user_uid, user = await Config.add_user(script_id)
    user_id = str(user_uid)

    script_ui = config_editor_context(script)
    assert script_ui.blocks is None
    assert script_ui.frontendSurfaces["script"] == frontend.surface_mount(
        name=NAME, page="script"
    )
    ui = config_editor_context(user)
    assert ui.i18nNamespace == f"plugins.{NAME}.config"
    assert ui.blocks is None
    assert ui.frontendSurfaces["user"] == frontend.surface_mount(name=NAME, page="user")
    assert [(pool.key, pool.kind) for pool in ui.backupTargets] == [
        ("mas", "user"),
        ("native", "script"),
    ]

    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        editor = f"/api/plugin/{NAME}/editor"
        headers = {
            "X-Plugin-Ui-Provider": NAME,
            "X-Plugin-Ui-Activation": frontend.activation_id,
            "X-Plugin-Ui-Page": "script",
        }
        script_url = f"{editor}/script/{script_id}"
        user_url = f"{editor}/user/{script_id}/{user_id}"
        assert (await client.get(script_url, headers=headers)).json() == {
            "embedded": None,
            "preferAdb": False,
            "emulatorType": None,
            "preview": None,
            "previewError": "",
        }
        assert (await client.get(user_url, headers=headers)).status_code == 403
        saved = await client.post(
            "/api/scripts/update",
            headers=headers,
            json={
                "scriptId": script_id,
                "data": {"Run": {"LoginMode": "Mas", "GameUpdateMode": "Check"}},
            },
        )
        assert saved.status_code == saved.json()["code"] == 200, saved.text
        assert script.Run.GameUpdateMode == "Check"
        headers["X-Plugin-Ui-Page"] = "user"
        response = await client.get(user_url, headers=headers)
        assert response.status_code == 200, response.text
        context = response.json()
        assert context["managedEntries"] == ["Close1999", "StartUp", "SwitchAccount"]
        assert context["accountSwitchResource"] is None

        shell_dir = tmp_path / "config"
        shell_dir.mkdir()
        (shell_dir / "mxu-test.json").write_text(
            json.dumps(
                {
                    "lastActiveInstanceId": "local",
                    "instances": [{"id": "local", "name": "Test account"}],
                }
            ),
            encoding="utf-8",
        )
        response = await client.post(
            f"{user_url}/shell", headers=headers, json={"path": str(tmp_path)}
        )
        assert response.status_code == 200, response.text
        (instance,) = response.json()["data"]
        assert instance["name"] == "Test account" and instance["active"]

        templates = context["templates"]
        response = await client.put(
            f"{user_url}/templates",
            headers=headers,
            json={"before": templates, "templates": []},
        )
        assert response.status_code == 200, response.text
        assert response.json()["templates"] == script.Task.Templates
        response = await client.post(
            "/api/scripts/user/update",
            headers=headers,
            json={
                "scriptId": script_id,
                "userId": user_id,
                "data": {"Device": {"AdbAddress": "127.0.0.1:5555"}},
            },
        )
        assert response.status_code == response.json()["code"] == 200, response.text
        assert user.Device.AdbAddress == "127.0.0.1:5555"
        headers["X-Plugin-Ui-Activation"] = "stale"
        assert (await client.get(user_url, headers=headers)).status_code == 409
        assert not any(path.startswith(editor) for path in app.openapi()["paths"])


@pytest.mark.asyncio
async def test_script_panel_forwards_project_services(monkeypatch, tmp_path):
    app, frontend = await mount_frontend(monkeypatch)
    script_uid, _ = await Config.add_script(
        "M9A", payload={"Info": {"Path": str(tmp_path)}}
    )
    script_id = str(script_uid)
    setup = config_editor_context(Config.ScriptConfig[script_uid]).frontendSurfaces
    assert setup["setup"].pageId == "script"

    calls = []
    replies = {
        services.PROJECT_STATUS: Reply(ok=True, data={"data": {"copyHealthy": True}}),
        services.PROJECT_IMPORT: Reply(ok=True, data={"job_id": "import"}),
        services.ENV_PREPARE: Reply(ok=False, code="request_failed", message="正忙"),
        "maafw.job.v2.poll": Reply(
            ok=True, data={"events": [], "cursor": 3, "done": True, "result": {}}
        ),
        "maafw.job.v2.close": Reply(ok=True),
        services.UPDATE_MANUAL: Reply(
            ok=False,
            code="request_failed",
            message="下载失败",
            data={"job_id": "update", "data": None, "events": []},
        ),
        services.UPDATE_JOB: Reply(ok=True, data={"data": {"state": "idle"}}),
        services.UPDATE_CDK: Reply(ok=True, data={"data": {"status": "ok"}}),
    }

    class ProjectService:
        async def call(self, operation, request):
            calls.append((operation, request))
            return replies[operation]

        async def run(self, operation, request):
            assert operation == PROJECT_VIEW_ENSURE
            return Reply(ok=False, message="项目副本已损坏")

    monkeypatch.setattr(panel_api, "client", lambda _: ProjectService())
    editor = f"http://test/api/plugin/{NAME}/editor/script/{script_id}"
    async with AsyncClient(
        transport=ASGITransport(app=app),
        base_url=editor,
        headers={
            "X-Plugin-Ui-Provider": NAME,
            "X-Plugin-Ui-Activation": frontend.activation_id,
            "X-Plugin-Ui-Page": "script",
        },
    ) as client:
        # 读不出项目时页面照常打开，带上原因
        context = (await client.get(editor)).json()
        assert context["preview"] is None
        assert context["previewError"] == "项目副本已损坏"
        assert context["embedded"] == {"copyHealthy": True}

        response = await client.post("/project", json={"path": "D:/project"})
        assert response.json() == {"job_id": "import"}
        assert (await client.post("/sync")).json() == {"job_id": "import"}
        response = await client.post("/environment", json={"force": True})
        assert (response.status_code, response.json()["detail"]) == (409, "正忙")
        assert (await client.get("/job/import?cursor=2")).json()["cursor"] == 3

        # 更新失败不是接口失败，面板要拿作业 ID 收尾
        response = await client.post("/update", json={"action": "apply"})
        assert response.status_code == 200
        assert response.json() == {
            "ok": False,
            "message": "下载失败",
            "job_id": "update",
            "data": None,
            "events": [],
        }
        replies[services.UPDATE_MANUAL] = Reply(ok=False, code="service_unavailable")
        response = await client.post("/update", json={"action": "check"})
        assert response.status_code == 503
        assert (await client.get("/update/job")).json() == {"state": "idle"}
        response = await client.post("/mirror-cdk", json={"cdk": "key"})
        assert response.json() == {"status": "ok"}
        assert (await client.get("/global-cdk")).json() == {
            "cdk": Config.setting.Update.MirrorChyanCDK
        }

    script = {"script_id": script_id}
    assert calls == [
        (services.PROJECT_STATUS, script),
        (services.PROJECT_IMPORT, script | {"source_path": "D:/project"}),
        (services.PROJECT_IMPORT, script | {"source_path": None}),
        (services.ENV_PREPARE, script | {"force": True}),
        ("maafw.job.v2.poll", {"job_id": "import", "cursor": 2, "wait": 1}),
        ("maafw.job.v2.close", {"job_id": "import"}),
        (services.UPDATE_MANUAL, script | {"action": "apply"}),
        (services.UPDATE_MANUAL, script | {"action": "check"}),
        (services.UPDATE_JOB, script),
        (services.UPDATE_CDK, script | {"cdk": "key"}),
    ]
    assert set(replies) <= set(Adapter.requires)


def test_other_projects_are_refused(tmp_path):
    """面板不再自己核对项目，导入时由项目服务拿这句原话拒收。"""
    path = tmp_path / "interface.json"
    for name, refused in (("M9A", False), ("MaaEnd", True)):
        path.write_text(
            json.dumps({"interface_version": 2, "name": name}), encoding="utf-8"
        )
        message = OWNER.project_mismatch_message({"project_root": str(tmp_path)})
        assert ("这不是 M9A 项目" in json.dumps(message, ensure_ascii=False)) is refused


def _check_market_metadata(archive):
    [path] = [p for p in archive.namelist() if p.endswith(".dist-info/METADATA")]
    info = BytesParser().parsebytes(archive.read(path))
    for item in info.get_all("Project-URL", []):
        _, url = item.split(",", 1)
        parsed = urlsplit(url.strip())
        assert parsed.scheme in {"https", "http"} and parsed.netloc


def test_wheel_contains_ui_and_locales(monkeypatch, tmp_path):
    if os.environ.get("GITHUB_ACTIONS") == "true":
        [wheel] = (SOURCE / "dist").glob("*.whl")
        assert not PACKAGE.is_relative_to(SOURCE / "src")
    else:
        from setuptools.build_meta import build_wheel

        root = tmp_path
        sources = root / "sources"
        sources.mkdir()
        for filename in (
            "pyproject.toml",
            "README.md",
            "LICENSE",
            "MANIFEST.in",
            "CHANGELOG.md",
        ):
            copy2(SOURCE / filename, sources)
        copytree(SOURCE / "src" / NAME, sources / "src" / NAME)
        with monkeypatch.context() as patch:
            patch.chdir(sources)
            wheel = root / build_wheel(str(root))
    with ZipFile(wheel) as archive:
        _check_market_metadata(archive)
        required = {
            *(
                f"{NAME}/ui/{entry}"
                for entry in (
                    "manifest.json",
                    "script.js",
                    "script.css",
                    "user.js",
                    "user.css",
                )
            ),
            *(f"{NAME}/i18n/{locale}.json" for locale in LOCALES),
        }
        assets = {
            path.relative_to(PACKAGE.parent).as_posix()
            for folder in ("ui", "i18n")
            for path in (PACKAGE / folder).rglob("*")
            if path.is_file()
        }
        assert required <= assets <= set(archive.namelist())
        for path in assets:
            assert archive.read(path) == (PACKAGE.parent / path).read_bytes()


@pytest.mark.asyncio
async def test_shell_apply_returns_committed_queue_without_secrets(
    monkeypatch, tmp_path
):
    """账号保存时双写全局选项，响应跟随实际快照，但不带账号密码及残留密文。"""
    monkeypatch.chdir(tmp_path)
    app, frontend = await mount_frontend(monkeypatch)
    script_uid, _ = await Config.add_script("M9A")
    script_id = str(script_uid)
    root = view_dir(script_id)
    instances = root / "config" / "instances"
    instances.mkdir(parents=True)
    (root / "interface.json").write_text(
        json.dumps(
            {
                "interface_version": 2,
                "name": "M9A",
                "task": [{"name": "Daily", "entry": "Daily"}],
                "global_option": ["Login"],
                "option": {
                    "Login": {
                        "type": "input",
                        "inputs": [
                            {"name": "server"},
                            {"name": "password", "password": True},
                            {"name": "legacy"},
                        ],
                    }
                },
            }
        ),
        encoding="utf-8",
    )
    (instances / "daily.json").write_text(
        json.dumps(
            {
                "InstanceName": "Morning",
                "TaskItems": [{"name": "Daily", "default_check": True}],
            }
        ),
        encoding="utf-8",
    )
    login = {
        "server": "A",
        "password": "mas-dpapi:test-secret",
        "legacy": "mas-dpapi:old-secret",
    }
    original = json.dumps({"globalOptions": {"Login": login}})
    user_uid, user = await Config.add_user(
        script_id, payload={"Task": {"TaskSnapshot": original}}
    )

    class ProjectService:
        async def run(self, operation, request):
            assert operation == PROJECT_VIEW_ENSURE
            return Reply(ok=True, data={"root": str(root)})

    monkeypatch.setattr(shell_api, "client", lambda _: ProjectService())
    async with AsyncClient(
        transport=ASGITransport(app=app), base_url="http://test"
    ) as client:
        response = await client.post(
            f"/api/plugin/{NAME}/editor/user/{script_id}/{user_uid}/shell/apply",
            headers={
                "X-Plugin-Ui-Provider": NAME,
                "X-Plugin-Ui-Activation": frontend.activation_id,
                "X-Plugin-Ui-Page": "user",
            },
            json={"instance": "mfaa:daily", "path": str(root)},
        )
    assert response.status_code == 200, response.text
    data = response.json()["data"]
    assert data["result"]["success"]
    stored = json.loads(user.Task.TaskSnapshot)
    assert data["result"]["importedTaskCount"] == len(stored["taskOrder"]) == 1
    assert (
        stored["globalOptions"]["Login"]
        == stored["taskOptions"]["Daily"]["Login"]
        == login
    )
    public = {"server": "A", "password": "", "legacy": ""}
    assert data["snapshot"]["taskOptions"]["Daily"]["Login"] == public
    assert data["snapshot"]["globalOptions"]["Login"] == public
    assert "mas-dpapi:" not in response.text
    assert sorted(data["maskedGlobalInputs"]["Login"]) == ["legacy", "password"]
