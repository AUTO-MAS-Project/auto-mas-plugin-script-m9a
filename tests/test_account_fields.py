import inspect
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from app.api._config_editors import config_editor_context
from app.core import Config
from app.core.notify.bootstrap import TargetConfigView
from auto_mas_core import TagItem
from auto_mas_core.host.config import UiVisibility
from maafw_interface.host.backup_archive import archive_mas_backup
from maafw_interface.native.layout import view_dir
from test_ui import mount_frontend

import m9a_adapter
from m9a_adapter import config_view
from m9a_adapter.config import M9AUserConfig
from m9a_adapter.managed import OFFICIAL_RESOURCE_NAME, replaced_account_note
from m9a_adapter.restore import _files, _restore

# 正式版存盘的账号：大写分组，账号还叫更早的 Account
WEBHOOK_ID = "0d1a2b3c-0000-4000-8000-000000000001"
RELEASED = {
    "Info": {
        "Name": "主号",
        "Status": False,
        "RemainedDay": 5,
        "Notes": "周末跑",
        "Account": "login",
        "Password": "secret",
        "IfScriptBeforeTask": True,
        "IfScriptAfterTask": True,
    },
    "Notify": {
        "Enabled": True,
        "IfSendMail": True,
        "ToAddress": "a@b.c",
        "IfServerChan": True,
        "ServerChanKey": "key",
        "IfSendStatistic": True,
    },
    "Notify_CustomWebhooks": {
        "order": [{"uid": WEBHOOK_ID, "type": "Webhook"}],
        "data": {WEBHOOK_ID: {"Info": {"Name": "钩子"}}},
    },
    "Data": {"ProxyTimes": 2},
    "Task": {"SelectedPreset": "日常"},
}


async def _released_account(monkeypatch, tmp_path):
    await mount_frontend(monkeypatch)
    before, after = tmp_path / "before.bat", tmp_path / "after.bat"
    before.touch()
    after.touch()
    scripts = {"ScriptBeforeTask": str(before), "ScriptAfterTask": str(after)}
    payload = RELEASED | {"Info": RELEASED["Info"] | scripts}
    uid, script = await Config.add_script(
        "M9A", payload={"Info": {"ProjectLabel": "Demo"}}
    )
    user_uid, user = await Config.add_user(str(uid), payload=payload)
    return str(uid), script, str(user_uid), user, (before, after)


@pytest.mark.asyncio
async def test_released_account_moves_to_lowercase(monkeypatch, tmp_path):
    _, _, _, user, (before, after) = await _released_account(monkeypatch, tmp_path)
    info, notify = user.info, user.notify
    assert (info.name, info.enabled, info.remained_day, info.notes) == (
        "主号",
        False,
        5,
        "周末跑",
    )
    assert (info.id, info.password) == ("login", "secret")
    assert info.if_script_before_task and info.if_script_after_task
    assert (info.script_before_task, info.script_after_task) == (before, after)
    assert (notify.enabled, notify.if_send_mail, notify.to_address) == (
        True,
        True,
        "a@b.c",
    )
    assert (notify.if_server_chan, notify.server_chan_key) == (True, "key")
    assert notify.if_send_statistic
    assert [hook.Info.Name for hook in user.custom_webhooks.values()] == ["钩子"]
    assert TargetConfigView(user).get("Notify", "IfSendStatistic") is True

    stored = await user.to_dict()
    assert {"Info", "Notify", "Notify_CustomWebhooks"}.isdisjoint(stored)
    assert {"tags", "mode", "plan_id"}.isdisjoint(stored["info"])
    assert stored["info"]["id"] not in ("", "login")
    assert stored["info"]["password"] not in ("", "secret")
    assert stored["Data"]["ProxyTimes"] == 2
    assert stored["Task"]["SelectedPreset"] == "日常"

    reloaded = M9AUserConfig.build(payload=json.loads(json.dumps(stored)))
    await reloaded.activate()
    assert (reloaded.info.name, reloaded.info.id) == ("主号", "login")
    assert await reloaded.to_dict() == stored

    # Id 是后来的名字，两个都在时以它为准
    renamed = M9AUserConfig.build(payload={"Info": {"Id": "new", "Account": "old"}})
    await renamed.activate()
    assert renamed.info.id == "new"


@pytest.mark.asyncio
async def test_partial_update_changes_one_field(monkeypatch, tmp_path):
    script_id, _, user_id, user, _ = await _released_account(monkeypatch, tmp_path)
    before = await user.to_dict()
    await Config.update_user(script_id, user_id, {"info": {"notes": "改过"}})
    after = await user.to_dict()
    assert after["info"].pop("notes") == "改过"
    assert before["info"].pop("notes") == "周末跑"
    assert after == before

    # 关掉通知总开关后，下面的渠道和统计信息都置灰
    await Config.update_user(script_id, user_id, {"notify": {"enabled": False}})
    for field in ("if_send_mail", "if_send_statistic"):
        assert user._ui_visibility("notify", field) == UiVisibility.DISABLE
    assert user.notify.if_send_statistic


@pytest.mark.asyncio
async def test_run_can_deduct_remaining_days(monkeypatch, tmp_path):
    # SDK dev6 之后的宿主才限制任务能写哪些账号字段
    task_fields = pytest.importorskip("app.config.task_fields")
    _, script, _, user, _ = await _released_account(monkeypatch, tmp_path)
    writes = task_fields._task_writes
    # The b6.dev2 SDK removed the accounts argument; the write scope is still required.
    scoped = "accounts" in inspect.signature(writes).parameters
    with writes(script, **({"accounts": script.users} if scoped else {})):
        user.info.remained_day = 4
        await user.commit()
    assert user.info.remained_day == 4


@pytest.mark.asyncio
async def test_list_and_editor_projection(monkeypatch, tmp_path):
    _, script, _, user, _ = await _released_account(monkeypatch, tmp_path)
    assert script.model_dump(mode="json")["info"]["project_label"] == "Demo"

    info = user.model_dump(mode="json", context={"audience": "api"})["info"]
    assert [tag["text"].split("：")[0] for tag in info["tags"]] == [
        "上次",
        "任务",
        "剩余天数",
        "备注",
    ]
    assert (info["id"], info["password"]) == ("login", "secret")
    # 没有配置来源和计划表：列表不显示「共享配置 · 覆写」，账号页也没有对应的字段
    unused = {"config_path", "mode", "if_quick_config", "plan_id"}
    assert not any(info.get(field) for field in unused)
    hints = {hint["field"]: hint for hint in user.ui.hints["info"]}
    assert unused.isdisjoint(hints)
    # 说明会显示成问号，只有这三项有
    shown = {"name", "enabled", "notes", "id", "password"}
    explained = {"remained_day", "if_script_before_task", "if_script_after_task"}
    assert not any(hints[field].get("description") for field in shown)
    assert all(hints[field].get("description") for field in explained)
    # 宿主的通知字段自带说明，用空的 tip 词条盖掉；词表按插件、宿主、说明的顺序取
    notify = {h["field"] for h in user.ui.hints["notify"] if h.get("description")}
    for path in (Path(m9a_adapter.__file__).parent / "i18n").glob("*.json"):
        texts = json.loads(path.read_text(encoding="utf-8"))
        for field in notify:
            key = f"plugins.m9a_adapter.user.config.notify.{field}.tip"
            assert texts[key] == "", (path.name, field)
    assert config_editor_context(user).blocks is None


@pytest.mark.asyncio
async def test_released_backup_restores_account(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    script_id, script, user_id, user, _ = await _released_account(monkeypatch, tmp_path)
    ctx = SimpleNamespace(
        script_id=script_id, user_id=user_id, script_config=script, config=Config
    )
    files = await _files(ctx)
    assert json.loads(files["_mas_overlay.json"])["Id"] == "login"
    saved = archive_mas_backup(script_id, user_id, {"Id": "old", "Notes": "旧备注"})
    await _restore(ctx, saved.name)
    assert (user.info.id, user.info.notes, user.info.name) == ("old", "旧备注", "主号")


@pytest.mark.asyncio
async def test_switch_task_moves_into_account(monkeypatch, tmp_path):
    """队列里唯一的切号收进「账号」，原账号记进备注；宿主页面读的就是这两个字段。"""
    monkeypatch.chdir(tmp_path)
    script_id, script, user_id, user, _ = await _released_account(monkeypatch, tmp_path)
    root = view_dir(script_id)
    root.mkdir(parents=True)
    (root / "interface.json").write_text(
        json.dumps(
            {
                "interface_version": 2,
                "name": "M9A",
                "controller": [{"name": "ADB", "type": "Adb"}],
                "resource": [{"name": OFFICIAL_RESOURCE_NAME, "path": ["resource"]}],
                "task": [
                    {"name": "切换账号", "entry": "SwitchAccount", "option": ["目标"]},
                    {"name": "日常", "entry": "Daily"},
                ],
                "option": {"目标": {"type": "input", "inputs": [{"name": "账号"}]}},
            }
        ),
        encoding="utf-8",
    )
    snapshot = {
        "taskOrder": ["切换账号", "日常"],
        "taskChecked": {"切换账号": True, "日常": True},
        "taskOptions": {"切换账号": {"目标": {"账号": "queued"}}},
    }
    await Config.update_user(
        script_id, user_id, {"Task": {"TaskSnapshot": json.dumps(snapshot)}}
    )
    assert json.loads(user.Task.TaskSnapshot)["taskOrder"] == ["日常"]
    assert user.info.id == "queued"
    assert user.info.notes == f"周末跑 {replaced_account_note('login', 'queued')}"
    assert config_view.account_id(user) == "queued"

    # 同一次保存里带了账号和备注时，以这次的为准再合并
    await Config.update_user(
        script_id,
        user_id,
        {
            "info": {"id": "typed", "notes": "新备注"},
            "Task": {"TaskSnapshot": json.dumps(snapshot)},
        },
    )
    assert user.info.id == "queued"
    assert user.info.notes == f"新备注 {replaced_account_note('typed', 'queued')}"


def test_list_tag_error_is_shown(monkeypatch):
    def fail(self):
        raise ValueError("标签生成失败")

    monkeypatch.setattr(M9AUserConfig, "getTags", fail)
    assert M9AUserConfig().info.tags == [TagItem(text="标签生成失败", color="red")]
