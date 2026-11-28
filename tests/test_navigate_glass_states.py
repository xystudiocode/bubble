"""玻璃交互状态透明度回归测试。

规则：glasskit 处于“非节能模式”（真实玻璃）时——

* 悬浮：只让状态底色带 0.6 透明度，文字 / 图标保持清晰；
* 选中（侧边栏）：与悬浮相同，只透底色；
* 按下：整个组件（底色 + 文字 / 图标）降到 0.6 不透明度；
* 关闭按钮不参与以上状态透明度；
* 节能（不透明回退）模式下所有状态保持完全不透明。

使用 offscreen 平台，避免依赖显示器。
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QEvent, QPointF, Qt
from PySide6.QtGui import QEnterEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from bubble.glasskit import shared_transparency_watcher
from bubble.navigate import (
    GLASS_STATE_OPACITY,
    NavigationView,
    TitleBarWindow,
)

_APP = None

_CAPTION_HOVER_RGBA = "rgba(53, 53, 53, 153)"   # 深色主题 #353535 × 0.6


@pytest.fixture(scope="module")
def app():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    return _APP


@pytest.fixture(scope="module", autouse=True)
def _stop_glass_workers(app):
    """本模块会创建真实玻璃窗口：结束后停掉共享的注册表监听线程。"""
    yield
    try:
        shared_transparency_watcher().stop()
    except RuntimeError:
        pass
    app.processEvents()


def _opacity(widget) -> float:
    effect = widget.graphicsEffect()
    return 1.0 if effect is None else float(effect.opacity())


def _enter(widget) -> None:
    pos = QPointF(1.0, 1.0)
    QApplication.sendEvent(widget, QEnterEvent(pos, pos, pos))


def _leave(widget) -> None:
    QApplication.sendEvent(widget, QEvent(QEvent.Type.Leave))


class _Harness:
    def __init__(self):
        self.window = TitleBarWindow(title="t", dark=True, height=48)
        self.window.resize(900, 560)
        self.nav = NavigationView()
        self.window.title_bar.initNavigationView(self.nav, move_animate_button=True)
        self.nav.addNavItem("\uE80F", "主页", None)
        self.nav.addNavItem("\uE774", "网络", None)
        self.nav.setSelectedNavItem(0)
        # 测试里显式控制节能模式，避免窗口焦点自动切换干扰断言。
        self.nav.backdrop.energy.set_auto_on_focus_loss(False)
        self.window.show()
        QApplication.processEvents()
        self.bar = self.window.title_bar
        self.energy = self.nav.backdrop.energy

    def row(self, index: int = 1):
        return self.nav._nav_items[index]._row

    def set_energy(self, active: bool) -> None:
        """显式切换节能 / 非节能模式（不受窗口焦点影响）。"""
        self.energy.set_explicit(bool(active))
        QApplication.processEvents()

    def close(self):
        # NavigationView 嵌在窗口 body 里，外层关闭不会触发它的 closeEvent；
        # 这里显式 shutdown，停掉 glasskit 的后台线程。
        try:
            self.nav.backdrop.shutdown()
        except RuntimeError:
            pass
        self.window.close()
        for _ in range(5):
            QApplication.processEvents()


@pytest.fixture()
def glass(app):
    harness = _Harness()
    try:
        yield harness
    finally:
        harness.close()


# ---------------------------------------------------------------- 侧边栏
def test_row_hover_only_fill_is_translucent(glass):
    row = glass.row(1)
    _enter(row)
    try:
        assert row.graphicsEffect() is None
        assert row._background_color().alphaF() == pytest.approx(
            GLASS_STATE_OPACITY)
        # 文字 / 图标保持不透明
        assert row._text_color().alphaF() == pytest.approx(1.0)
    finally:
        _leave(row)
    assert row._background_color() is None


def test_row_selected_fill_is_translucent(glass):
    row = glass.row(1)
    row.set_selected(True)
    try:
        assert row.graphicsEffect() is None
        assert row._background_color().alphaF() == pytest.approx(
            GLASS_STATE_OPACITY)
        assert row._text_color().alphaF() == pytest.approx(1.0)
    finally:
        row.set_selected(False)


def test_row_pressed_fades_whole_component(glass):
    row = glass.row(1)
    QTest.mousePress(row, Qt.LeftButton)
    try:
        assert _opacity(row) == pytest.approx(GLASS_STATE_OPACITY)
        # 整行已经变淡，底色本身保持原样（避免二次叠加）
        assert row._background_color().alphaF() == pytest.approx(1.0)
    finally:
        QTest.mouseRelease(row, Qt.LeftButton)
    assert row.graphicsEffect() is None


def test_row_states_stay_opaque_in_energy_mode(glass):
    glass.set_energy(True)
    row = glass.row(1)
    _enter(row)
    try:
        assert row.graphicsEffect() is None
        assert row._background_color().alphaF() == pytest.approx(1.0)
        QTest.mousePress(row, Qt.LeftButton)
        try:
            assert row.graphicsEffect() is None
        finally:
            QTest.mouseRelease(row, Qt.LeftButton)
    finally:
        _leave(row)
    row.set_selected(True)
    try:
        assert row._background_color().alphaF() == pytest.approx(1.0)
    finally:
        row.set_selected(False)


# -------------------------------------------------------- 汉堡 / 返回按钮
def test_header_button_hover_only_fill_is_translucent(glass):
    button = glass.nav._hamburger
    assert button is not None
    _enter(button)
    try:
        assert button.graphicsEffect() is None
        fill = button._state_fill_color()
        assert fill is not None
        assert fill.alphaF() == pytest.approx(GLASS_STATE_OPACITY)
        # 图标颜色不受影响
        assert button._icon_color.alphaF() == pytest.approx(1.0)
    finally:
        _leave(button)
    assert button._state_fill_color() is None


def test_header_button_pressed_fades_whole_component(glass):
    button = glass.nav._hamburger
    QTest.mousePress(button, Qt.LeftButton)
    try:
        assert _opacity(button) == pytest.approx(GLASS_STATE_OPACITY)
        fill = button._state_fill_color()
        assert fill is not None and fill.alphaF() == pytest.approx(1.0)
    finally:
        QTest.mouseRelease(button, Qt.LeftButton)
    assert button.graphicsEffect() is None


def test_header_button_states_stay_opaque_in_energy_mode(glass):
    glass.set_energy(True)
    button = glass.nav._hamburger
    _enter(button)
    try:
        assert button.graphicsEffect() is None
        fill = button._state_fill_color()
        assert fill is not None and fill.alphaF() == pytest.approx(1.0)
    finally:
        _leave(button)


# ------------------------------------------------------- 最小化 / 最大化
def test_caption_hover_uses_translucent_fill(glass):
    glass.bar._set_hover_role("maximize")
    try:
        assert glass.bar._buttons["maximize"].graphicsEffect() is None
        assert _CAPTION_HOVER_RGBA in glass.bar.styleSheet()
        # 关闭按钮的红色悬停保持不透明
        glass.bar._set_hover_role("close")
        assert glass.bar._buttons["close"].graphicsEffect() is None
        assert "#e81123" in glass.bar.styleSheet()
    finally:
        glass.bar._set_hover_role(None)


def test_caption_hover_fill_is_opaque_in_energy_mode(glass):
    glass.set_energy(True)
    assert _CAPTION_HOVER_RGBA not in glass.bar.styleSheet()
    assert "#353535" in glass.bar.styleSheet()


def test_caption_pressed_fades_but_close_is_excluded(glass):
    glass.bar._set_pressed_role("maximize")
    try:
        assert _opacity(glass.bar._buttons["maximize"]) == pytest.approx(
            GLASS_STATE_OPACITY)
    finally:
        glass.bar._set_pressed_role(None)

    glass.bar._set_pressed_role("close")
    try:
        assert glass.bar._buttons["close"].graphicsEffect() is None
    finally:
        glass.bar._set_pressed_role(None)


def test_pressed_opacity_composes_with_deactivation_mask(glass):
    glass.bar._set_pressed_role("maximize")
    glass.bar.set_active(False)
    try:
        expected = GLASS_STATE_OPACITY * glass.bar.maskOpacity()
        assert _opacity(glass.bar._buttons["maximize"]) == pytest.approx(
            expected)
        # 关闭按钮只有脱焦蒙版，没有按下透明度。
        assert _opacity(glass.bar._buttons["close"]) == pytest.approx(
            glass.bar.maskOpacity())
    finally:
        glass.bar.set_active(True)
        glass.bar._set_pressed_role(None)


# ------------------------------------------------------------ 模式切换
def test_fill_opacity_follows_energy_switch(glass):
    row = glass.row(1)
    _enter(row)
    try:
        assert row._background_color().alphaF() == pytest.approx(
            GLASS_STATE_OPACITY)
        glass.set_energy(True)
        assert row._background_color().alphaF() == pytest.approx(1.0)
        glass.set_energy(False)
        assert row._background_color().alphaF() == pytest.approx(
            GLASS_STATE_OPACITY)
    finally:
        _leave(row)
