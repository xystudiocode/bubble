"""``TitleBar.removeControls()``：移除最小化/最大化/关闭按钮。

背景：
* ``removeControls()`` 只移除标题栏上的三个按钮（外观 + 命中测试），
  **不修改窗口的原生样式**，所以窗口仍然可以用 ``Alt+F4``、右键标题栏的
  系统菜单、任务栏（缩略图 / 任务栏右键“关闭窗口”）或 ``window.close()``
  关闭。
* 按钮原来占的位置必须变成普通标题栏（``caption``）：可以拖动窗口、
  双击最大化 / 还原，而不是留下三个点不动的“幽灵按钮”。
* ``showControls()`` 必须原样恢复：显示、顺序（最小化 → 最大化 → 关闭）
  都回到右边缘。

使用 offscreen 平台，避免依赖显示器。
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QPoint, QPointF
from PySide6.QtWidgets import QApplication

from bubble import navigate as nav
from bubble.navigate import TitleBar, TitleBarWindow

_APP = None


@pytest.fixture(scope="module")
def app():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    return _APP


def _center(bar: TitleBar, role: str) -> QPointF:
    """某个控制按钮在标题栏坐标里的中心点。"""
    button = bar._buttons[role]
    top_left = button.mapTo(bar, QPoint(0, 0))
    return QPointF(top_left.x() + button.width() / 2.0,
                   top_left.y() + button.height() / 2.0)


def _make_bar(app, width: int = 720) -> TitleBar:
    bar = TitleBar(title="Title", dark=True)
    bar.resize(width, bar.title_bar_height())
    bar.show()
    app.processEvents()
    return bar


def test_remove_controls_hides_buttons_and_frees_caption(app):
    bar = _make_bar(app)
    try:
        close_pos = _center(bar, "close")
        assert bar.hit_test(close_pos) == "close"
        custom_width = bar._custom_area.width()

        bar.removeControls()
        app.processEvents()

        assert bar.controlsRemoved() is True
        for button in bar._buttons.values():
            assert button.isHidden()
        # 控制区前的 48px GAP 也跟着收起，自定义区占满到右边缘。
        assert bar._controls_gap.isHidden()
        assert bar._custom_area.width() > custom_width
        # 原来的按钮位置变成普通标题栏：拖动 / 双击最大化。
        assert bar.hit_test(close_pos) == "caption"
    finally:
        bar.close()


def test_remove_controls_is_idempotent(app):
    bar = _make_bar(app)
    try:
        bar.removeControls()
        bar.removeControls()
        assert bar.controlsRemoved() is True
        assert all(button.isHidden() for button in bar._buttons.values())
    finally:
        bar.close()


def test_show_controls_restores_buttons_in_order(app):
    bar = _make_bar(app)
    try:
        close_pos = _center(bar, "close")
        bar.removeControls()
        app.processEvents()

        bar.showControls()
        app.processEvents()

        assert bar.controlsRemoved() is False
        for button in bar._buttons.values():
            assert not button.isHidden()
        assert not bar._controls_gap.isHidden()
        assert bar.hit_test(close_pos) == "close"

        # 顺序与贴边：最小化 → 最大化 → 关闭，关闭按钮贴右边缘。
        xs = [bar._buttons[role].mapTo(bar, QPoint(0, 0)).x()
              for role in ("minimize", "maximize", "close")]
        assert xs == sorted(xs)
        close_button = bar._buttons["close"]
        assert close_button.mapTo(bar, QPoint(close_button.width() - 1, 0)).x() \
            == bar.width() - 1

        # 恢复后再点一次 removeControls 仍然有效（状态可以来回切换）。
        bar.removeControls()
        assert bar.controlsRemoved() is True
    finally:
        bar.close()


def test_window_still_closes_after_controls_removed(app):
    window = TitleBarWindow(title="T")
    window.title_bar.removeControls()
    window.resize(640, 480)
    window.show()
    app.processEvents()
    try:
        assert window.title_bar.controlsRemoved() is True
        # Alt+F4 / 任务栏“关闭窗口”最终都落到 WM_CLOSE -> QWidget.close()。
        window.close()
        app.processEvents()
        assert window.isVisible() is False
    finally:
        window.close()


def test_system_menu_close_action_still_works(app):
    """右键标题栏 / Alt+Space 的系统菜单“关闭”不受影响。"""
    window = TitleBarWindow(title="T")
    window.title_bar.removeControls()
    window.show()
    app.processEvents()
    try:
        window.title_bar._on_system_menu_action("close")
        app.processEvents()
        assert window.isVisible() is False
    finally:
        window.close()


def test_windows_close_styles_are_not_touched(app):
    """任务栏关闭 / Alt+F4 依赖这些原生样式位，移除按钮不能把它们去掉。"""
    if not nav._IS_WINDOWS:
        pytest.skip("仅在 Windows 上检查原生窗口样式")
    if QApplication.platformName() == "offscreen":
        pytest.skip("offscreen 平台没有真实 HWND，无法检查原生窗口样式")
    window = TitleBarWindow(title="T")
    try:
        hwnd = nav.wt.HWND(int(window.winId()))
        before = nav._user32.GetWindowLongPtrW(hwnd, nav.GWL_STYLE)
        if not before:
            pytest.skip("无法读取原生窗口样式")
        window.title_bar.removeControls()
        after = nav._user32.GetWindowLongPtrW(hwnd, nav.GWL_STYLE)
        assert after == before
        for bit in (nav.WS_SYSMENU, nav.WS_MINIMIZEBOX, nav.WS_MAXIMIZEBOX):
            assert after & bit
    finally:
        window.close()
