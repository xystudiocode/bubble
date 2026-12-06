"""``_TitleLabel`` 标题省略（…）回归测试。

背景：
* 标题标签用 ``setText()`` 显示省略后的文本，省略结果取决于标签当前宽度，
  ``resizeEvent()`` / 字体变化时都要重新计算。
* Windows 下字体宽度几乎都是小数（例如 ``Bubble UI Window`` 在
  Microsoft YaHei UI 12px 下是 107.3125px）。``QFontMetrics`` 的整数宽度会
  把小数舍入掉，而 ``elidedText()`` 按精确宽度判断：如果 ``sizeHint()`` 用
  整数宽度，标签就比完整文本窄零点几像素，初始化后一直停在省略号上。
* 更糟的是，初始化时窗口按 ``sizeHint()`` 显示，标题区已经“刚好够宽”；
  之后放大窗口时标签宽度不再变化、收不到 ``resizeEvent()``，省略号就永久
  留在标题末尾（``demo/compact_demo.py`` 可以复现）。
* 因此 ``sizeHint()`` 必须用 ``QFontMetricsF`` 向上取整，保证标签在自然
  宽度下一定能放下完整文本。

使用 offscreen 平台，避免依赖显示器；offscreen 的字体宽度是整数，所以用
字距（letter spacing）制造带小数的文本宽度来覆盖上面“差一点点”的场景。
"""

import math
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtGui import QFont, QFontMetricsF
from PySide6.QtWidgets import QApplication

from bubble.navigate import TitleBarWindow, _TitleLabel

_APP = None

_TITLE = "Bubble UI Window"
#: 字距 0.03 让 ``_TITLE`` 的完整宽度变成 192.25px（整数宽度会舍入成 192）。
_LETTER_SPACING = 0.03


@pytest.fixture(scope="module")
def app():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    return _APP


def _fractional_font() -> QFont:
    font = QFont("Arial")
    font.setPixelSize(12)
    font.setLetterSpacing(QFont.AbsoluteSpacing, _LETTER_SPACING)
    return font


def _window_with_fractional_title(app) -> TitleBarWindow:
    window = TitleBarWindow(title=_TITLE)
    window.title_bar._title_label.setFont(_fractional_font())
    window.show()
    app.processEvents()
    return window


def test_size_hint_is_wide_enough_for_fractional_text(app):
    label = _TitleLabel(_TITLE)
    label.setFont(_fractional_font())
    advance = QFontMetricsF(label.font()).horizontalAdvance(label.full_text())
    # 用例前提：完整文本宽度确实带小数，整数度量会把它舍入掉。
    assert advance != math.ceil(advance)

    label.show()
    app.processEvents()
    label.resize(label.sizeHint())
    app.processEvents()
    try:
        assert label.sizeHint().width() >= math.ceil(advance)
        assert label.width() >= advance
        assert label.text() == label.full_text()
        assert label.toolTip() == ""
    finally:
        label.close()


def test_compact_window_keeps_full_title_when_growing(app):
    window = _window_with_fractional_title(app)
    label = window.title_bar._title_label
    try:
        metrics = QFontMetricsF(label.font())
        advance = metrics.horizontalAdvance(label.full_text())
        assert advance != math.ceil(advance)

        # 初始化（窗口按 sizeHint 走“小窗口”显示）时不能残留省略号。
        assert label.text() == label.full_text()

        # 缩窄 → 出现省略号；再放大 → 重新自适应，点不能保留。
        window.resize(280, 400)
        app.processEvents()
        assert label.text() != label.full_text()
        assert label.text().endswith("\u2026")

        window.resize(900, 500)
        app.processEvents()
        assert label.text() == label.full_text()
    finally:
        window.close()
