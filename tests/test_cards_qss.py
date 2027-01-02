"""TextLabel / ContentCard / Expander 的文字颜色应由应用级 QSS 决定。"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtGui import QColor, QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from bubble.cards import ContentCard, Expander, TextLabel, _Divider
from bubble.color_manager import ColorModeManager, DEFAULT_ACCENT

_APP = None


@pytest.fixture(scope="module")
def app():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    return _APP


@pytest.fixture
def themed_app(app):
    """安装主题 QSS，测试结束后恢复原有样式表与主题。"""
    manager = ColorModeManager(accent_color=DEFAULT_ACCENT)
    old_qss = app.styleSheet()
    old_dark = manager.is_dark()
    manager.set_dark(True)
    manager.refresh()
    try:
        yield manager
    finally:
        manager.set_dark(old_dark)
        app.setStyleSheet(old_qss)
        app.processEvents()


def _color(label):
    return label.palette().color(QPalette.WindowText)


def test_text_label_default_color_survives_without_qss_color(app):
    label = TextLabel("文字", color="#FFB020", size=12)
    assert _color(label) == QColor("#FFB020")
    assert "color:" not in label.styleSheet()
    assert "font-size: 12px" in label.styleSheet()


def test_content_card_labels_follow_qss_classes(themed_app, app):
    card = ContentCard(title=None, subtitle="标题", description="描述")
    # .CardSubtitle / .CardDescription 必须生效，而不是被控件自身样式表固定住。
    assert _color(card._subtitle_label) == QColor(
        themed_app.palette().accent_foreground)
    # .CardDescription 跟随主题色，而不是被控件自身样式表固定住。
    assert _color(card._desc_label) == QColor(themed_app.palette().description_text_color)
    app.processEvents()


def test_expander_labels_follow_qss_classes(themed_app, app):
    expander = Expander(title=None, subtitle="标题", description="描述")
    assert _color(expander._subtitle_label) == QColor(
        themed_app.palette().accent_foreground)
    assert _color(expander._desc_label) == QColor(
        themed_app.palette().description_text_color)

    app.setStyleSheet(
        app.styleSheet()
        + "\n.ExpanderSubtitle { color: #123456; }\n"
        + ".ExpanderDescription { color: #654321; }\n"
    )
    app.processEvents()
    assert _color(expander._subtitle_label) == QColor("#123456")
    assert _color(expander._desc_label) == QColor("#654321")


def test_set_text_color_updates_palette_then_qss_wins_after_repolish(themed_app, app):
    label = TextLabel("文字", color="#FFB020", size=12)
    label.setProperty("class", "CardSubtitle")
    label.style().unpolish(label)
    label.style().polish(label)
    qss_color = QColor(themed_app.palette().accent_foreground)
    assert _color(label) == qss_color

    label.set_text_color("#336699")
    assert _color(label) == QColor("#336699")
    label.style().unpolish(label)
    label.style().polish(label)
    assert _color(label) == qss_color


def test_expander_divider_follows_qss_color(themed_app, app):
    divider = _Divider()
    divider.resize(100, 1)
    divider.show()
    app.processEvents()
    # 不能用控件自身样式表固定背景，否则应用级 qss 无法覆盖。
    assert divider.styleSheet() == ""
    expected = QColor(themed_app.palette().description_text_color)
    assert divider.color == expected
    assert divider.grab().toImage().pixelColor(50, 0) == expected

    themed_app.set_dark(not themed_app.is_dark())
    QTest.qWait(30)
    expected = QColor(themed_app.palette().description_text_color)
    assert divider.color == expected
    assert divider.grab().toImage().pixelColor(50, 0) == expected


def test_expander_divider_qss_background_and_property_override(themed_app, app):
    app.setStyleSheet(
        app.styleSheet()
        + "\n.ExpanderDivider { background-color: #ff0000; }\n"
    )
    divider = _Divider()
    divider.resize(100, 1)
    divider.show()
    app.processEvents()
    assert divider.grab().toImage().pixelColor(50, 0) == QColor("#ff0000")

    app.setStyleSheet(
        app.styleSheet()
        + "\n.ExpanderDivider { qproperty-color: #00ff00; }\n"
    )
    app.processEvents()
    assert divider.color == QColor("#00ff00")
    # 后追加的 background-color 仍优先于 qproperty 设置的 palette。
    assert divider.grab().toImage().pixelColor(50, 0) == QColor("#ff0000")
