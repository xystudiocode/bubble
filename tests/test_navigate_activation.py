"""TitleBar 脱焦蒙版 / 关闭按钮按下图标配色回归测试。

背景：
* 窗口脱焦时，标题栏里的所有组件（注册到标题栏的侧边栏按钮、标题文字、
  挂载的自定义 layout 及其按钮、右侧最小化/最大化/关闭按钮）统一设置
  透明度 0.6；窗口重新激活后恢复。
* 原先“脱焦变色”的专用颜色（``title_inactive`` / ``caption_inactive``）
  已被移除，改由透明度实现。
* 关闭按钮按下时的图标颜色可单独配置，两个主题都设为 ``#1e0e0f``。

使用 offscreen 平台，避免依赖显示器。
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

from bubble.navigate import (
    TITLEBAR_MASK_OPACITY,
    TitleBar,
    _TITLEBAR_DARK,
    _TITLEBAR_LIGHT,
    _titlebar_stylesheet,
)

_APP = None


@pytest.fixture(scope="module")
def app():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    return _APP


def _opacity(widget: QWidget) -> float:
    effect = widget.graphicsEffect()
    return 1.0 if effect is None else float(effect.opacity())


def _masked_components(bar: TitleBar) -> list[QWidget]:
    """标题栏内置的蒙版组件：侧边栏按钮簇、标题区、自定义区、右侧按钮。"""
    return [bar._nav_cluster, bar._title_area, bar._custom_area,
            *bar._buttons.values()]


def test_inactive_masks_all_titlebar_components(app):
    bar = TitleBar(title="Hello", dark=True)
    bar.resize(760, 48)
    bar.show()
    QApplication.processEvents()
    try:
        bar.set_active(False)
        assert bar.is_active() is False
        for widget in _masked_components(bar):
            assert _opacity(widget) == pytest.approx(TITLEBAR_MASK_OPACITY)

        bar.set_active(True)
        assert bar.is_active() is True
        for widget in _masked_components(bar):
            assert _opacity(widget) == pytest.approx(1.0)
    finally:
        bar.close()


def test_mounted_layout_is_covered_by_mask(app):
    bar = TitleBar(title="T", dark=True)
    bar.resize(760, 48)
    content = QWidget()
    QVBoxLayout(content).addWidget(QLabel("custom"))
    bar.setLayout(content)
    host = bar.customLayout()
    assert host is content
    assert bar._custom_area.isAncestorOf(host)

    bar.set_active(False)
    try:
        assert _opacity(bar._custom_area) == pytest.approx(TITLEBAR_MASK_OPACITY)
    finally:
        bar.set_active(True)
        bar.close()


def test_register_mask_widget_while_inactive(app):
    bar = TitleBar(title="T", dark=True)
    extra = QLabel("extra", bar)
    bar.set_active(False)
    try:
        bar.registerMaskWidget(extra)
        assert _opacity(extra) == pytest.approx(TITLEBAR_MASK_OPACITY)

        bar.set_active(True)
        assert _opacity(extra) == pytest.approx(1.0)

        bar.set_active(False)
        bar.unregisterMaskWidget(extra)
        assert _opacity(extra) == pytest.approx(1.0)
    finally:
        bar.set_active(True)
        bar.close()


def test_mask_opacity_is_configurable(app):
    bar = TitleBar(title="T", dark=True)
    bar.set_active(False)
    try:
        bar.setMaskOpacity(0.4)
        assert bar.maskOpacity() == pytest.approx(0.4)
        assert _opacity(bar._title_area) == pytest.approx(0.4)
    finally:
        bar.set_active(True)
        bar.close()


def test_close_pressed_icon_color_configured_in_both_themes(app):
    assert _TITLEBAR_LIGHT["close_pressed_icon"] == "#1e0e0f"
    assert _TITLEBAR_DARK["close_pressed_icon"] == "#1e0e0f"
    for dark in (True, False):
        css = _titlebar_stylesheet(dark)
        assert "#1e0e0f" in css
        # 按下规则使用主题里的图标颜色，而不是固定白色
        assert 'captionRole="close"][captionState="pressed"' in css


def test_inactive_color_special_values_removed(app):
    for theme in (_TITLEBAR_LIGHT, _TITLEBAR_DARK):
        assert "title_inactive" not in theme
        assert "caption_inactive" not in theme
    for dark in (True, False):
        css = _titlebar_stylesheet(dark)
        assert 'active="false"' not in css
        assert 'windowActive="false"' not in css
