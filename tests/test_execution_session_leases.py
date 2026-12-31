from contextlib import asynccontextmanager
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from auto_mas_core import __version__ as sdk_version
from packaging.version import Version
from test_account_handoff import accounts, prepare


@pytest.mark.parametrize("mounted", [False, True])
def test_child_import_without_global_script_registry(tmp_path, mounted):
    import os
    import subprocess
    import sys

    code = "from types import SimpleNamespace; from auto_mas_core.host.core import Config; "
    code += (
        "Config.ScriptConfig = SimpleNamespace(); "
        if mounted
        else "del Config.ScriptConfig; "
    )
    code += "import m9a_adapter.plugin"
    result = subprocess.run(
        [sys.executable, "-c", code],
        cwd=tmp_path,
        env={**os.environ, "PYTHONDONTWRITEBYTECODE": "1"},
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stderr


@pytest.mark.asyncio
@pytest.mark.parametrize("fail", [False, True])
async def test_account_lease_reaches_worker_and_history(monkeypatch, fail):
    users = await accounts()
    parents = {entry.info.name: entry for entry in (await accounts()).values()}
    # b6.dev2 holds the live account lease on the host without re-locking the child snapshot.
    child_snapshot = Version(sdk_version) >= Version("5.10.0b6.dev2")
    run, acquire, observed = await prepare(
        monkeypatch, users, child_snapshot=child_snapshot
    )
    run.script_config.users = run.script_config.UserData = {}
    active = []

    @asynccontextmanager
    async def lease(item):
        assert not active
        snapshot = users.get(item.user_id)
        parent = parents[snapshot.info.name]
        assert parent is not snapshot
        ticket = await parent.try_lock_x(cascade=True)
        assert ticket is not None and parent.is_locked
        assert await parent.try_lock_x(cascade=True) is None
        active.append(item)
        try:
            yield snapshot
        finally:
            assert not snapshot.is_locked
            active.clear()
            await parent.unlock(ticket)
            assert not parent.is_locked

    run.account_scope = lease
    spawn = run.spawn

    async def scoped_spawn(worker):
        assert active == [worker.user_info]
        assert run._account_snapshot is worker.user_config
        assert parents[worker.user_config.info.name].is_locked
        await spawn(worker)

    run.spawn = scoped_spawn

    async def saved(records, **kwargs):
        assert active == [kwargs["user"]]
        assert parents[users.get(kwargs["user"].user_id).info.name].is_locked
        assert kwargs["script"] is run.script_info
        assert (
            records[0].status == "error"
            and "resource unavailable" in records[0].message
        )

    run.history = SimpleNamespace(save_user_history=AsyncMock(side_effect=saved))
    if fail:
        acquire.side_effect = RuntimeError("resource unavailable")
    await run.main_task()
    assert observed == ([] if fail else ["A", "B", "C"])
    assert not active and run._account_snapshot is None
    assert not any(entry.is_locked for entry in parents.values())
    assert not any(entry.is_locked for entry in users.values())
    assert run.history.save_user_history.await_count == (3 if fail else 0)
    assert [u.status for u in run.script_info.user_list] == (
        ["异常"] * 3 if fail else ["完成"] * 3
    )
