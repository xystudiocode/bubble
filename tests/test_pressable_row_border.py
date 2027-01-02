"""PressableRow / ExpanderRow 的 border_bottom_color 属性。"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QPointF
from PySide6.QtGui import QColor, QEnterEvent
from PySide6.QtWidgets import QApplication

from bubble.cards import Expander, PressableRow
from bubble.color_manager import ColorModeManager, DEFAULT_ACCENT

_APP = None


@pytest.fixture(scope="module")
def app():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    return _APP


@pytest.fixture
def themed_app(app):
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


def _make_row(variant=PressableRow.VARIANT_MENU):
    row = PressableRow(variant=variant)
    row.resize(120, 40)
    row.show()
    QApplication.processEvents()
    # offscreen 的光标可能正好停在控件上，先清掉悬浮 / 按下态。
    row._hover = False
    row._pressed = False
    row._down = False
    row._sync_state_class()
    QApplication.processEvents()
    return row


def test_bottom_border_defaults_to_border_color(themed_app, app):
    row = PressableRow(variant=PressableRow.VARIANT_MENU)
    row.set_border_color("#123456")
    assert row.border_bottom_color == QColor("#123456")

    # 单独设置后不再跟随 border_color；传 None 恢复默认。
    row.set_border_bottom_color("#abcdef")
    row.set_border_color("#654321")
    assert row.border_bottom_color == QColor("#abcdef")
    row.set_border_bottom_color(None)
    assert row.border_bottom_color == QColor("#654321")


def test_paint_uses_bottom_border_color_only_on_bottom_edge(themed_app, app):
    row = _make_row()
    row.set_border_color("#0000ff")
    row.set_border_bottom_color("#ff0000")
    app.processEvents()
    image = row.grab().toImage()
    assert image.pixelColor(60, 0) == QColor("#0000ff")
    assert image.pixelColor(0, 20) == QColor("#0000ff")
    assert image.pixelColor(60, 39) == QColor("#ff0000")


def test_qss_states_override_and_restore_bottom_border_color(themed_app, app):
    app.setStyleSheet(
        app.styleSheet()
        + "\n.ExpanderRow { qproperty-border_color: #0000ff; }\n"
        + ".ExpanderRowHover { qproperty-border_bottom_color: #ff0000; }\n"
        + ".ExpanderRowPressed { qproperty-border_bottom_color: #00ff00; }\n"
    )
    row = _make_row()
    assert row.property("class") == "ExpanderRow"
    assert row.border_bottom_color == QColor("#0000ff")

    point = QPointF(60, 20)
    row.enterEvent(QEnterEvent(point, point, point))
    app.processEvents()
    assert row.property("class") == "ExpanderRowHover"
    assert row.border_bottom_color == QColor("#ff0000")
    assert row.grab().toImage().pixelColor(60, 39) == QColor("#ff0000")

    row._set_down(True)
    app.processEvents()
    assert row.property("class") == "ExpanderRowPressed"
    assert row.border_bottom_color == QColor("#00ff00")

    row._set_down(False)
    app.processEvents()
    assert row.border_bottom_color == QColor("#ff0000")

    row.leaveEvent(QEnterEvent(point, point, point))
    row._hover = False
    row._pressed = False
    app.processEvents()
    assert row.property("class") == "ExpanderRow"
    assert row.border_bottom_color == QColor("#0000ff")


def test_expander_header_is_an_expander_row(themed_app, app):
    expander = Expander(title=None, subtitle="标题", description="描述")
    header = expander.header()
    assert isinstance(header, PressableRow)
    assert header.variant() == PressableRow.VARIANT_MENU
    header.set_border_color("#123456")
    assert header.border_bottom_color == QColor("#123456")
