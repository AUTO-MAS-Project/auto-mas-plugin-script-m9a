#   AUTO-MAS: A Multi-Script, Multi-Config Management and Automation Software
#   Copyright © 2025-2026 AUTO-MAS Team
#   SPDX-License-Identifier: AGPL-3.0-or-later

"""B 服登录「正常进入」进入提示分支：隐私开关门禁、唯一按钮点击、不误认标题页 START。

用合成 OCR 帧覆盖标题页退出、SDK 插页、确认登出、目标昵称复核及 StartUp 交接。
"""

import asyncio
from types import SimpleNamespace

import numpy as np
import pytest

from m9a_adapter import login
from m9a_adapter.startup import M9ALoginRequired


def _frame() -> np.ndarray:
    return np.zeros((100, 100, 3), dtype=np.uint8)


_BUTTON = (45, 60, 10, 4)
_TITLE = [("START", (45, 70, 10, 4))]
_PROMPT = [("进入提示", (45, 25, 10, 4)), ("正常进入", _BUTTON)]
_CONFIRM = (55, 62, 10, 4)
_RECORD = ("登录记录", (45, 25, 10, 4))
_TARGET = (45, 42, 10, 4)
_LOGIN = (45, 78, 10, 4)
_SWITCH = ("切换其他账号", (45, 56, 10, 4))
_SELECTED = [_RECORD, ("豆芽01", _TARGET), _SWITCH, ("登录", _LOGIN)]


class _Device:
    def __init__(self) -> None:
        self.taps: list = []

    async def tap(self, box) -> None:
        self.taps.append(box)

    async def tap_point(self, x, y) -> None:
        self.taps.append((round(x), round(y)))

    async def foreground(self, package) -> bool:
        return package == login.BILIBILI_PACKAGE


@pytest.fixture(autouse=True)
def _no_sleep(monkeypatch):
    async def sleep(_seconds):
        pass

    monkeypatch.setattr(login.asyncio, "sleep", sleep)


def test_normal_entry_helper_matches_only_exact_text_in_roi():
    frame = _frame()
    inside = (45, 60, 10, 4)  # 中心 (50,62) → rel(0.50,0.62)，落在中部 ROI
    # 标题页的 START 不是「正常进入」，不得命中
    assert login._normal_entry_buttons([("START", (45, 70, 10, 4))], frame) == []
    # 文字完整匹配，近似词不得命中
    assert login._normal_entry_buttons([("正常进入游戏", inside)], frame) == []
    # ROI 之外的「正常进入」不得命中（中心 x≈0.95 超出右界）
    assert login._normal_entry_buttons([("正常进入", (90, 60, 8, 4))], frame) == []
    # 唯一命中
    assert login._normal_entry_buttons([("正常进入", inside)], frame) == [inside]


def test_normal_entry_gate_off_stops_without_tap(monkeypatch):
    monkeypatch.setattr(login, "_if_agree_bilibili", lambda: False)
    device = _Device()
    with pytest.raises(M9ALoginRequired, match="正常进入"):
        asyncio.run(login._click_normal_entry(device, _frame(), _PROMPT, progress=None))
    assert device.taps == []


def test_normal_entry_gate_on_clicks_unique_button(monkeypatch):
    monkeypatch.setattr(login, "_if_agree_bilibili", lambda: True)
    device = _Device()
    asyncio.run(login._click_normal_entry(device, _frame(), _PROMPT, progress=None))
    assert device.taps == [_BUTTON]


def test_normal_entry_multiple_buttons_stops(monkeypatch):
    monkeypatch.setattr(login, "_if_agree_bilibili", lambda: True)
    device = _Device()
    items = [("正常进入", (40, 60, 8, 4)), ("正常进入", (55, 60, 8, 4))]
    with pytest.raises(M9ALoginRequired, match="唯一"):
        asyncio.run(login._click_normal_entry(device, _frame(), items, progress=None))
    assert device.taps == []


def _login_frames(monkeypatch, device, frames, *, enabled=True):
    """仅替换外设、OCR 与开关，保留真实轮询、确认、选号和复核。"""
    pending = iter(frames)

    async def ocr(_device):
        items = next(pending, None)
        assert items is not None, "流程多读了一帧"
        return _frame(), items

    monkeypatch.setattr(login, "_if_agree_bilibili", lambda: enabled)
    monkeypatch.setattr(login, "_ocr", ocr)
    monkeypatch.setattr(login, "_Device", lambda *a, **k: device)
    monkeypatch.setattr(login, "_homepage_visible", lambda _f: False)
    result = asyncio.run(
        login.ensure_logged_in(
            script_config=SimpleNamespace(
                Run=SimpleNamespace(LoginMode="Mas"),
                Game=SimpleNamespace(WaitTime=60),
            ),
            user_config=SimpleNamespace(info=SimpleNamespace(id="豆芽01")),
            resource_name="B 服",
            package_name=login.BILIBILI_PACKAGE,
            adb_path="adb",
            adb_address="127.0.0.1:5555",
            progress=None,
        )
    )
    assert next(pending, None) is None, "未完成指定帧序列"
    return result


@pytest.mark.parametrize(
    ("before_title", "after_exit", "expected"),
    [
        ([], [_PROMPT, [("确认", _CONFIRM)]], [(96, 91), _BUTTON, _CONFIRM]),
        # 没有标题时，仅在刚点完退出且唯一文字位于昵称区下方才处理。
        ([], [[("正常进入", (45, 75, 10, 4))]], [(96, 91), (45, 75, 10, 4)]),
        ([_PROMPT], [[("确认", _CONFIRM)]], [_BUTTON, (96, 91), _CONFIRM]),
        ([], [[("确认", _CONFIRM)], _PROMPT], [(96, 91), _CONFIRM, _BUTTON]),
    ],
)
def test_sdk_prompt_keeps_logout_and_verified_account_selection(
    monkeypatch, before_title, after_exit, expected
):
    device = _Device()
    frames = [
        *before_title,
        *([_TITLE] * login._TITLE_SETTLE_POLLS),
        *after_exit,
        [_RECORD, _SWITCH, ("正常进入", _BUTTON)],
        [_RECORD, ("正常进入", _BUTTON), ("豆芽01", _TARGET)],
        _SELECTED,
        *([_TITLE] * (login._PANEL_CLOSED_FRAMES + 1)),
    ]
    result = _login_frames(monkeypatch, device, frames)
    assert result.entry == "StartUp"
    assert device.taps == [*expected, (61, 43), _TARGET, _LOGIN]


def test_nickname_alone_or_in_records_is_not_an_sdk_prompt(monkeypatch):
    device = _Device()
    nickname = ("正常进入", _BUTTON)
    frames = [
        [nickname],
        *([_TITLE] * login._TITLE_SETTLE_POLLS),
        [nickname],
        [_RECORD, nickname, ("豆芽01", _TARGET)],
        _SELECTED,
        *([_TITLE] * (login._PANEL_CLOSED_FRAMES + 1)),
    ]
    assert _login_frames(monkeypatch, device, frames, enabled=False).entry == "StartUp"
    assert device.taps == [(96, 91), _TARGET, _LOGIN]


@pytest.mark.parametrize(
    ("enabled", "dialog", "error"),
    [
        (False, _PROMPT, "未开启"),
        (True, [*_PROMPT, ("正常进入", (56, 56, 10, 4))], "唯一"),
        (True, [*_PROMPT, ("确认", _CONFIRM)], "唯一"),
        (True, [("确认", _CONFIRM), ("确认", (47, 57, 8, 4))], "唯一"),
    ],
)
def test_exit_dialog_requires_consent_and_a_unique_target(
    monkeypatch, enabled, dialog, error
):
    device = _Device()
    frames = [_TITLE] * login._TITLE_SETTLE_POLLS + [dialog]
    with pytest.raises(M9ALoginRequired, match=error):
        _login_frames(monkeypatch, device, frames, enabled=enabled)
    assert device.taps == [(96, 91)]


def test_sdk_prompt_does_not_skip_account_recheck(monkeypatch):
    device = _Device()
    wrong_user = [_RECORD, ("豆芽02", _TARGET), _SWITCH, ("登录", _LOGIN)]
    frames = [
        *([_TITLE] * login._TITLE_SETTLE_POLLS),
        _PROMPT,
        [("确认", _CONFIRM)],
        [_RECORD, ("豆芽01", _TARGET)],
        wrong_user,
        wrong_user,
        wrong_user,
    ]
    with pytest.raises(M9ALoginRequired, match="无法确认所选账号"):
        _login_frames(monkeypatch, device, frames)
    assert device.taps == [(96, 91), _BUTTON, _CONFIRM, _TARGET]
