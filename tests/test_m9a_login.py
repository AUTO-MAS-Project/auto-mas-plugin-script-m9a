#   AUTO-MAS: A Multi-Script, Multi-Config Management and Automation Software
#   Copyright © 2025-2026 AUTO-MAS Team
#   SPDX-License-Identifier: AGPL-3.0-or-later

"""B 服登录「正常进入」进入提示分支：隐私开关门禁、唯一按钮点击、不误认标题页 START。

用合成 OCR 帧覆盖标题页退出、SDK 插页、确认登出、目标昵称复核及 StartUp 交接。
"""

import ast
import asyncio
import sys
import tempfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock

import cv2
import numpy as np
import pytest

from m9a_adapter import account_run, login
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

    async def ocr(_device, *, timeout=20.0):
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


_WIDE_FRAME = np.zeros((90, 160, 3), dtype=np.uint8)
_WIDE_BOX = (75, 40, 10, 8)
_VERSION_TITLE = [("1.2.3.4", (8, 2, 9, 3)), ("CADPA", (4, 78, 8, 4))]
_WIDE_TITLES = [[("START", _WIDE_BOX)], [("ERSE", _WIDE_BOX)], _VERSION_TITLE]
_WIDE_RECORD = [("登录记录", _WIDE_BOX), ("测试玩家", _WIDE_BOX)]
_WIDE_CONFIRM = [("确认", _WIDE_BOX)]


def _setup_clock_env(monkeypatch):
    state = SimpleNamespace(now=0.0, logs=[], shots=[], taps=[])

    async def sleep(seconds):
        state.now += seconds

    async def tap_point(x, y):
        state.taps.append((state.now, int(x), int(y)))

    device = SimpleNamespace(
        foreground=AsyncMock(return_value=True),
        tap=AsyncMock(),
        tap_point=tap_point,
    )
    progress = AsyncMock(side_effect=state.logs.append)
    ocr = AsyncMock()
    logger_mock = Mock()

    monkeypatch.setattr(login, "time", SimpleNamespace(monotonic=lambda: state.now))
    monkeypatch.setattr(login.asyncio, "sleep", sleep)
    monkeypatch.setattr(login, "_homepage_visible", lambda _f: False)
    monkeypatch.setattr(login, "logger", logger_mock)
    monkeypatch.setattr(login, "_ocr", ocr)
    monkeypatch.setattr(login, "_Device", lambda *a, **k: device)

    def shot(label, frame):
        state.shots.append((label, frame))

    async def run_logout(*, initial_items=None):
        return await login._logout_to_login_panel(
            device,
            _WIDE_FRAME,
            progress=progress,
            on_failure_frame=shot,
            initial_items=initial_items,
        )

    async def run_login():
        return await login.ensure_logged_in(
            script_config=SimpleNamespace(
                Run=SimpleNamespace(LoginMode="Mas"),
                Game=SimpleNamespace(WaitTime=60),
            ),
            user_config=SimpleNamespace(Info=SimpleNamespace(Id="测试玩家")),
            resource_name="B 服",
            package_name=login.BILIBILI_PACKAGE,
            adb_path=None,
            adb_address="offline",
            progress=progress,
            on_failure_frame=shot,
        )

    return state, device, ocr, logger_mock, run_logout, run_login


def test_welcome_only_does_not_match_title_and_captures_unknown_frame(monkeypatch):
    state, _device, ocr, _logger, _logout, run_login = _setup_clock_env(monkeypatch)
    ocr.return_value = (_WIDE_FRAME, [("欢迎回来，访客", _WIDE_BOX)])
    with pytest.raises(M9ALoginRequired, match="已等待 60 秒"):
        asyncio.run(run_login())
    assert state.taps == []
    assert ocr.await_count == 61
    assert state.shots[0][0] == "unknown_screen"
    assert state.shots[0][1] is _WIDE_FRAME


def test_confirm_after_1_7_seconds_and_bare_login_text(monkeypatch):
    state, device, ocr, _logger, run_logout, _login = _setup_clock_env(monkeypatch)

    async def recognize(_device, *, timeout):
        if state.now == 1:
            state.now += 0.7
            return _WIDE_FRAME, [("登录", _WIDE_BOX), *_WIDE_CONFIRM]
        return _WIDE_FRAME, _WIDE_RECORD

    ocr.side_effect = recognize
    _, items = asyncio.run(run_logout())
    assert items == _WIDE_RECORD
    assert state.taps == [(0, 152, 81)]
    device.tap.assert_awaited_once_with(_WIDE_BOX)
    assert state.now == pytest.approx(2.7)


@pytest.mark.parametrize("title", _WIDE_TITLES)
def test_exit_retry_at_four_seconds_and_dynamic_resize(monkeypatch, title):
    state, _device, ocr, _logger, run_logout, _login = _setup_clock_env(monkeypatch)
    ocr.side_effect = [(_WIDE_FRAME, title)] * 4 + [
        (_WIDE_FRAME, _WIDE_CONFIRM),
        (_WIDE_FRAME, _WIDE_RECORD),
    ]
    _, items = asyncio.run(run_logout())
    assert items == _WIDE_RECORD
    assert state.taps == [(0, 152, 81), (4, 152, 81)]


def test_exit_retry_recomputes_coordinates_from_latest_frame(monkeypatch):
    state, _device, ocr, _logger, run_logout, _login = _setup_clock_env(monkeypatch)
    big = np.zeros((180, 320, 3), dtype=np.uint8)
    ocr.side_effect = [(_WIDE_FRAME, [])] * 3 + [
        (big, _WIDE_TITLES[0]),
        (big, _WIDE_RECORD),
    ]
    asyncio.run(run_logout())
    assert state.taps == [(0, 152, 81), (4, 305, 163)]


def test_logout_timeout_bounded_retry_and_redacted_summary(monkeypatch):
    state, _device, ocr, _logger, run_logout, _login = _setup_clock_env(monkeypatch)
    last = _WIDE_FRAME.copy()
    items = [*_WIDE_TITLES[1], ("欢迎回来用户隐私", _WIDE_BOX)] + [
        (str(i) + "文" * 32, _WIDE_BOX) for i in range(20)
    ]
    ocr.side_effect = [(_WIDE_FRAME, _WIDE_TITLES[1])] * 13 + [(last, items)]
    with pytest.raises(M9ALoginRequired, match="15 秒内未识别到唯一登出确认按钮.*3 次"):
        asyncio.run(run_logout())
    assert state.now == 15
    assert [t for t, _, _ in state.taps] == [0, 4, 8]
    assert ocr.await_count == 14
    assert [c.kwargs["timeout"] for c in ocr.await_args_list] == list(range(14, 0, -1))
    summaries = [m for m in state.logs if "phase=" in m]
    assert len(summaries) == 1
    summary = summaries[0]
    for field in (
        "phase=logout_confirm",
        "elapsed=15.0s",
        "exit_taps=3",
        "size=160x90",
        "xy=152,81",
        "frames=14",
    ):
        assert field in summary
    assert "用户隐私" not in summary
    texts = ast.literal_eval(summary.split("ocr=")[1])
    assert len(texts) == 15
    assert max(map(len, texts)) == 24
    assert len(state.shots) == 1
    assert state.shots[0][0] == "logout_confirm"
    assert state.shots[0][1] is last


@pytest.mark.parametrize(
    "mark",
    [
        "取消",
        "确定",
        "切换其他账号",
        "请在游戏前阅读",
        "正常进入",
        "哔哩哔哩隐私政策提示",
    ],
)
def test_popups_never_trigger_exit_retry(monkeypatch, mark):
    state, _device, ocr, _logger, run_logout, _login = _setup_clock_env(monkeypatch)
    monkeypatch.setattr(login, "_if_agree_bilibili", lambda: False)
    ocr.return_value = (_WIDE_FRAME, [*_WIDE_TITLES[0], (mark, _WIDE_BOX)])
    with pytest.raises(M9ALoginRequired):
        asyncio.run(run_logout())
    assert len(state.taps) == 1


@pytest.mark.parametrize("marker", ["登录记录", "切换其他账号"])
def test_account_panel_and_merged_lines_suppress_diagnostics(monkeypatch, marker):
    state, _device, ocr, logger_mock, run_logout, run_login = _setup_clock_env(
        monkeypatch
    )
    ocr.return_value = (_WIDE_FRAME, [(f"{marker}：个人昵称", _WIDE_BOX)])
    with pytest.raises(M9ALoginRequired):
        asyncio.run(run_logout())
    with pytest.raises(M9ALoginRequired):
        asyncio.run(run_login())
    assert state.shots == []
    assert "个人昵称" not in str(state.logs)
    assert "ocr=" not in str(state.logs)
    assert "个人昵称" not in str(logger_mock.info.call_args_list)


def test_confirmed_waits_forty_seconds_without_exit_taps(monkeypatch):
    state, _device, ocr, logger_mock, run_logout, _login = _setup_clock_env(monkeypatch)
    ocr.side_effect = [(_WIDE_FRAME, _WIDE_CONFIRM)] + [
        (_WIDE_FRAME, _WIDE_TITLES[0])
    ] * 39
    with pytest.raises(M9ALoginRequired, match="登出后没有出现"):
        asyncio.run(run_logout())
    assert state.now == 41
    assert len(state.taps) == 1
    assert state.shots[0][0] == "login_panel"
    assert ocr.await_args_list[1].kwargs["timeout"] == 20.0
    assert ocr.await_args_list[-1].kwargs["timeout"] == 1.0
    trace_logs = [
        c.args[0]
        for c in logger_mock.info.call_args_list
        if "B 服登出轨迹(超时)" in c.args[0]
    ]
    assert len(trace_logs) == 1
    assert "confirm_wait=40.0s" in trace_logs[0]
    assert "login_panel:title_hint" in trace_logs[0]


def test_late_panel_at_25s_succeeds_and_redacts_trace(monkeypatch):
    state, _device, ocr, logger_mock, run_logout, _login = _setup_clock_env(monkeypatch)
    ocr.side_effect = (
        [(_WIDE_FRAME, _WIDE_CONFIRM)]
        + [(_WIDE_FRAME, _VERSION_TITLE)] * 24
        + [(_WIDE_FRAME, [("登录记录", _WIDE_BOX), ("个人敏感昵称", _WIDE_BOX)])]
    )
    _, items = asyncio.run(run_logout(initial_items=_VERSION_TITLE))
    assert items[0][0] == "登录记录"
    assert state.now == 26
    assert state.shots == []
    trace_logs = [
        c.args[0]
        for c in logger_mock.info.call_args_list
        if "B 服登出轨迹(成功)" in c.args[0]
    ]
    assert len(trace_logs) == 1
    assert "confirm_to_panel=25.0s" in trace_logs[0]
    assert "init:ver_rating" in trace_logs[0]
    assert "login_panel:ver_rating" in trace_logs[0]
    assert "login_panel:record" in trace_logs[0]
    assert "个人敏感昵称" not in trace_logs[0]


def test_panel_closed_clips_screencap_timeout(monkeypatch):
    state, device, ocr, _logger, _logout, _login = _setup_clock_env(monkeypatch)
    ocr.return_value = (_WIDE_FRAME, _WIDE_RECORD)
    with pytest.raises(M9ALoginRequired, match="点击登录后等待超时"):
        asyncio.run(login._wait_panel_closed(device, progress=None, deadline=2.25))
    assert [c.kwargs["timeout"] for c in ocr.await_args_list] == [2.25, 1.25, 1.0]


@pytest.mark.parametrize("hosted", [True, False])
def test_device_screencap_timeout_and_cancel(hosted):
    call = AsyncMock(side_effect=TimeoutError())
    dev = login._Device(
        None, "offline", SimpleNamespace(screencap_png=call) if hosted else None
    )
    if not hosted:
        dev._exec = call
    with pytest.raises(M9ALoginRequired, match="B 服登录失败：ADB 截图超时"):
        asyncio.run(dev.screencap(timeout=1.75))
    assert call.await_args.kwargs["timeout"] == 1.75
    call.side_effect = asyncio.CancelledError()
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(dev.screencap())
    assert call.await_args.kwargs["timeout"] == 20.0


def test_ocr_forwards_timeout(monkeypatch):
    device = SimpleNamespace(screencap=AsyncMock(return_value=_WIDE_FRAME))
    ocr_mod = SimpleNamespace(ocr_image=Mock(return_value=_WIDE_RECORD))
    monkeypatch.setitem(sys.modules, "auto_mas_core.host.tools_common_ocr", ocr_mod)
    frame, items = asyncio.run(login._ocr(device, timeout=1.5))
    device.screencap.assert_awaited_once_with(timeout=1.5)
    assert frame is _WIDE_FRAME
    assert items == _WIDE_RECORD


def test_device_start_truncates_multiline_stderr():
    dev = login._Device(None, "offline")
    dev._run = AsyncMock(
        side_effect=[
            SimpleNamespace(stdout=b""),
            SimpleNamespace(returncode=1, stderr=b"error\n" + b"x" * 200),
        ]
    )
    with pytest.raises(M9ALoginRequired, match="ADB 无法拉起客户端（error x") as caught:
        asyncio.run(dev.start(login.BILIBILI_PACKAGE))
    assert "\n" not in str(caught.value)
    assert len(str(caught.value)) < 150


def test_account_run_failure_screenshot_and_blank_exception(monkeypatch, tmp_path):
    monkeypatch.setattr(account_run, "device_adb", AsyncMock(return_value=None))
    warn_logger = Mock()
    monkeypatch.setattr(account_run, "logger", warn_logger)
    history_temp = tempfile.TemporaryDirectory(dir=tmp_path)
    try:
        account = SimpleNamespace(
            _login_checked=False,
            run_plan=SimpleNamespace(resourceName="B 服"),
            script_config=SimpleNamespace(
                Run=SimpleNamespace(LoginMode="Mas"),
                Game=SimpleNamespace(WaitTime=60),
            ),
            cur_user_config=SimpleNamespace(Info=SimpleNamespace(Id="测试玩家")),
            _launched_package_name=login.BILIBILI_PACKAGE,
            device=None,
            cur_user_log=object(),
            _append_log=Mock(),
            _ledger=Mock(),
            _history_temp=history_temp,
        )

        # 空消息异常回退为异常类名，不吞 CancelledError
        monkeypatch.setattr(
            login, "ensure_logged_in", AsyncMock(side_effect=TimeoutError())
        )
        with pytest.raises(M9ALoginRequired, match="运行前登录出错：TimeoutError"):
            asyncio.run(
                account_run.M9AAccountRun._ensure_logged_in(account, "offline", None)
            )
        monkeypatch.setattr(
            login, "ensure_logged_in", AsyncMock(side_effect=asyncio.CancelledError())
        )
        with pytest.raises(asyncio.CancelledError):
            asyncio.run(
                account_run.M9AAccountRun._ensure_logged_in(account, "offline", None)
            )
        assert account._login_checked is False

        # 失败帧保存为 PNG 并登记 failure_screenshot 附件
        frame = _WIDE_FRAME.copy()
        frame[:, :, 1] = 123

        async def fail_with_frame(*, on_failure_frame, **_kwargs):
            on_failure_frame("logout_confirm", frame)
            raise M9ALoginRequired("原始失败")

        monkeypatch.setattr(login, "ensure_logged_in", fail_with_frame)
        with pytest.raises(M9ALoginRequired, match="原始失败"):
            asyncio.run(
                account_run.M9AAccountRun._ensure_logged_in(account, "offline", None)
            )
        key, attachments = account._ledger.add_attachments.call_args.args
        assert key == id(account.cur_user_log)
        assert len(attachments) == 1
        shot = Path(attachments[0]["path"])
        assert shot.parent == Path(history_temp.name)
        assert attachments[0]["role"] == "failure_screenshot"
        decoded = cv2.imdecode(
            np.frombuffer(shot.read_bytes(), np.uint8), cv2.IMREAD_COLOR
        )
        np.testing.assert_array_equal(decoded, frame)

        # PNG 编码异常不得掩盖原始 M9ALoginRequired
        account._ledger.add_attachments.reset_mock()
        monkeypatch.setattr(cv2, "imencode", lambda *_a, **_k: (False, None))
        with pytest.raises(M9ALoginRequired, match="原始失败"):
            asyncio.run(
                account_run.M9AAccountRun._ensure_logged_in(account, "offline", None)
            )
        account._ledger.add_attachments.assert_not_called()
        assert warn_logger.warning.call_count >= 1
    finally:
        history_temp.cleanup()
