import asyncio
from types import SimpleNamespace
from uuid import uuid4

import pytest
from auto_mas_core.host.core import GameManager
from test_account_handoff import accounts, prepare


@pytest.mark.asyncio
@pytest.mark.parametrize("failure", ["error", "cancel", "cancel_during_release"])
async def test_release_failure_never_leaks_lock(monkeypatch, failure):
    users = await accounts()
    run, acquire, observed = await prepare(monkeypatch, users)
    a, b, c = users.keys()
    # 三个账号绑不同设备：宿主只对同一设备的连续账号合并订阅，换设备时逐个归还。
    acquire.side_effect = [
        (
            key,
            SimpleNamespace(
                _released=False,
                control=SimpleNamespace(config=SimpleNamespace(uid=uuid4())),
                device_uid=uuid4(),
            ),
        )
        for key in (a, b, c)
    ]
    released = []

    async def unsubscribe(ticket):
        released.append(ticket)
        if ticket == a:
            if failure == "cancel":
                raise asyncio.CancelledError
            if failure == "cancel_during_release":
                task.cancel()
                await asyncio.sleep(0)
                return
            raise RuntimeError("退订失败")

    monkeypatch.setattr(GameManager, "unsubscribe", unsubscribe)
    reported = []
    append = type(run.script_info).append_log

    async def log(item, text):
        reported.append(text)
        await append(item, text)

    monkeypatch.setattr(type(run.script_info), "append_log", log)
    task = asyncio.create_task(run.main_task())
    if failure == "error":
        await task
        await run.final_task()
        assert observed == ["A", "B", "C"] and released == [a, b, c]
        assert run.script_info.status == "异常"
        assert "退订失败" in "".join(reported)
    else:
        with pytest.raises(asyncio.CancelledError):
            await task
        assert observed == ["A"] and released == [a]
    assert not any(u.is_locked for u in users.values())
