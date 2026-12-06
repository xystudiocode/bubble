"""IconInput 交互 / 尺寸回归测试。

覆盖：
* 右侧图标是 30×20 的可点击按钮，图标与占位文字统一 14px；
* 点击图标 / 回车触发操作，回车触发可关闭；
* 聚焦且有内容时显示清除按钮，与图标按钮同尺寸（30×20）且边缘间隔 4px，
  点击后清空并保留焦点；
* uiml 的 ``FixedWidth`` / ``Width`` 设定能够生效。

使用 offscreen 平台，避免依赖显示器。
"""

import os

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import pytest
import uiml
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from bubble.uiml import register_parser
from bubble.widgets import IconInput

_APP = None
_GLYPH = '\uE721'


@pytest.fixture(scope='module')
def app():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    return _APP


@pytest.fixture
def box(app):
    outer = QWidget()
    layout = QVBoxLayout(outer)
    widget = IconInput(left_placeholder='Search files',
                       right_placeholder=_GLYPH)
    layout.addWidget(widget)
    outer.resize(340, 80)
    outer.show()
    widget.resize(300, 30)
    app.processEvents()
    yield widget
    outer.close()


def test_icon_button_and_font_sizes(box):
    assert box.action_button().size().toTuple() == (30, 20)
    assert box.placeholder_icon().icon_size == 14
    assert box._placeholder_font().pixelSize() == 14
    assert box.clear_button().size().toTuple() == (30, 20)


def test_clear_button_requires_focus_and_text(box):
    box.setFocus()
    QApplication.processEvents()
    assert box.clear_button().isHidden()

    box.setText('a')
    QApplication.processEvents()
    assert not box.clear_button().isHidden()

    box.clearFocus()
    QApplication.processEvents()
    assert box.clear_button().isHidden()


def test_clear_button_gap_and_clear_behavior(box):
    box.setFocus()
    box.setText('abc')
    QApplication.processEvents()

    action_button = box.action_button()
    clear_button = box.clear_button()
    assert not clear_button.isHidden()
    assert clear_button.size() == action_button.size()
    # 两个按钮边缘间隔 4px，且不重叠。
    gap = action_button.x() - (clear_button.x() + clear_button.width())
    assert gap == 4
    assert clear_button.y() == action_button.y()

    box.clear_button().click()
    QApplication.processEvents()
    assert box.text() == ''
    assert box.hasFocus()
    assert box.clear_button().isHidden()


def test_text_area_reserves_space_for_right_buttons(box):
    box.setFocus()
    box.setText('x' * 200)
    QApplication.processEvents()

    assert box.textMargins().right() > 0
    assert box._text_rect().right() < box.clear_button().x()


def test_action_triggered_by_click_and_enter(box):
    calls = []
    box.set_action(lambda: calls.append('action'))

    QTest.mouseClick(box.action_button(), Qt.LeftButton)
    assert calls == ['action']

    box.setText('query')
    QTest.keyClick(box, Qt.Key_Return)
    assert calls == ['action', 'action']

    box.set_enter_trigger(False)
    QTest.keyClick(box, Qt.Key_Return)
    assert calls == ['action', 'action']


def test_uiml_width_is_applied(app):
    register_parser(reset=True)

    data = uiml.xml_parse(
        '<bubble::IconInput FixedWidth=300 leftPlaceholder="Search" />'
    )
    widget = uiml.compile_ui(data)['content']
    assert (widget.width(), widget.minimumWidth(), widget.maximumWidth()) == (
        300, 300, 300
    )

    data = uiml.xml_parse(
        '<bubble::IconInput Width=220 leftPlaceholder="Search" />'
    )
    widget = uiml.compile_ui(data)['content']
    assert (widget.width(), widget.minimumWidth(), widget.maximumWidth()) == (
        220, 220, 220
    )
