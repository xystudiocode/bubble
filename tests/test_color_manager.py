"""ColorModeManager 单元测试。

使用 offscreen 平台，避免依赖显示器；demo 见 ``demo/color_manager.py``。
"""

import os

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import re

import pytest
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

from bubble.color_manager import (
    BLACK_TEXT,
    DEFAULT_ACCENT,
    WHITE_TEXT,
    ColorModeManager,
    change_color_light,
)

_APP = None


@pytest.fixture(scope='module')
def manager():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    return ColorModeManager(accent_color=DEFAULT_ACCENT)


def test_change_color_light_values():
    assert change_color_light(DEFAULT_ACCENT, 0).name(QColor.HexRgb) == '#7046dc'
    assert change_color_light(DEFAULT_ACCENT, 0.2).name(QColor.HexRgb) == '#8d6be3'
    assert change_color_light(DEFAULT_ACCENT, -0.1).name(QColor.HexRgb) == '#653fc6'
    assert change_color_light(DEFAULT_ACCENT, -0.15).name(QColor.HexRgb) == '#5f3cbb'
    assert change_color_light(DEFAULT_ACCENT, 2).name(QColor.HexRgb) == '#ffffff'
    assert change_color_light(DEFAULT_ACCENT, -2).name(QColor.HexRgb) == '#000000'


def test_change_color_light_preserves_alpha():
    color = change_color_light(QColor(112, 70, 220, 128), 0.2)
    assert color.alpha() == 128


def test_change_color_light_rejects_invalid_input():
    with pytest.raises(ValueError):
        change_color_light('not-a-color', 0.1)
    with pytest.raises(TypeError):
        change_color_light(DEFAULT_ACCENT, 'not-a-number')


def test_manager_is_singleton(manager):
    assert ColorModeManager() is manager


def test_light_palette(manager):
    manager.set_accent(DEFAULT_ACCENT)
    manager.set_dark(False)

    palette = manager.palette()
    assert palette.accent_base.name() == '#7046dc'
    assert palette.accent_hover.name() == '#7e59e0'
    assert palette.accent_pressed.name() == '#8d6be3'
    assert palette.accent_disabled.name() == '#9b7ee7'
    assert palette.accent_foreground.name() == BLACK_TEXT.lower()
    assert palette.accent_inverse_foreground.name() == WHITE_TEXT.lower()


def test_dark_palette(manager):
    manager.set_accent(DEFAULT_ACCENT)
    manager.set_dark(True)

    palette = manager.palette()
    assert palette.accent_base.name() == '#9778e5'
    assert palette.accent_hover.name() == '#9577e3'
    assert palette.accent_pressed.name() == '#8f72da'
    assert palette.accent_disabled.name() == '#b6a1ed'
    assert palette.accent_foreground.name() == WHITE_TEXT.lower()
    assert palette.accent_inverse_foreground.name() == BLACK_TEXT.lower()


def test_application_palette_follows_dark_mode(manager):
    app = QApplication.instance()

    manager.set_dark(False)
    palette = app.palette()
    assert palette.color(QPalette.Window).name() == '#f3f3f3'
    assert palette.color(QPalette.WindowText).name() == BLACK_TEXT.lower()
    assert palette.color(QPalette.ButtonText).name() == BLACK_TEXT.lower()

    manager.set_dark(True)
    palette = app.palette()
    assert palette.color(QPalette.Window).name() == '#202020'
    assert palette.color(QPalette.WindowText).name() == WHITE_TEXT.lower()
    assert palette.color(QPalette.ButtonText).name() == WHITE_TEXT.lower()


def test_stylesheet_contains_required_selectors(manager):
    manager.set_accent(DEFAULT_ACCENT)
    manager.set_dark(False)
    qss = manager.stylesheet()

    for selector in (
        'QPushButton.accent {',
        'QPushButton.accent:hover',
        'QPushButton.accent:pressed',
        'QPushButton.accent:disabled',
        'QPushButton.noBg',
        'QPushButton.no_bg',
        'QPushButton.accent-fore',
        'ToggleSwitch[visualState="off"]',
        'ToggleSwitch[visualState="off-hover"]',
        'ToggleSwitch[visualState="off-pressed"]',
        'ToggleSwitch[visualState="disabled-off"]',
        'ToggleSwitch[visualState="on"]',
        'ToggleSwitch[visualState="on-hover"]',
        'ToggleSwitch[visualState="on-pressed"]',
        'ToggleSwitch[visualState="disabled-on"]',
    ):
        assert selector in qss

    # 浅色禁用主题色当前为不透明的 #9b7ee7。
    assert 'rgba(155, 126, 231, 255)' in qss

    # accent-fore 只提供文字颜色，背景 / 边框交给 noBg。
    accent_fore = re.search(
        r'QPushButton\.accent-fore \{(.*?)\}', qss, re.DOTALL
    ).group(1)
    assert 'color:' in accent_fore
    assert 'background' not in accent_fore
    assert 'border' not in accent_fore
    assert qss.index('QPushButton.noBg') < qss.index('QPushButton.accent-fore')


def test_refresh_is_idempotent(manager):
    manager.set_dark(False)
    manager.refresh()
    manager.refresh()

    qss = QApplication.instance().styleSheet()
    assert qss.count('ColorModeManager begin') == 1


def test_refresh_preserves_user_stylesheet(manager):
    app = QApplication.instance()
    app.setStyleSheet('QLabel#Mine { color: #123456; }')

    manager.refresh()
    qss = app.styleSheet()
    assert 'QLabel#Mine' in qss
    assert 'ColorModeManager begin' in qss


def test_set_accent_accepts_hex_without_hash(manager):
    manager.set_accent('0F9D58')
    assert manager.light_accent.name() == '#0f9d58'


def test_reset_accent(manager):
    manager.set_accent('#123456')
    restored = manager.reset_accent()
    assert restored == DEFAULT_ACCENT.lower()
    assert manager.light_accent.name() == DEFAULT_ACCENT.lower()


def test_system_theme_changed_only_for_system_updates(manager):
    emitted = []
    manager.system_theme_changed.connect(emitted.append)

    manager.set_dark(False)
    manager.set_dark(True)
    assert emitted == []

    current = manager.system_is_dark()
    manager._on_color_scheme_changed(
        Qt.ColorScheme.Light if current else Qt.ColorScheme.Dark
    )
    assert emitted == [not current]
    assert manager.system_is_dark() is (not current)

    manager.follow_system()


def test_set_accent_rejects_invalid_colour(manager):
    with pytest.raises(ValueError):
        manager.set_accent('not-a-color')


def test_use_windows_accent_returns_valid_color(manager):
    color = manager.use_windows_accent()
    assert color.isValid()
    assert manager.light_accent.isValid()
