"""FontIcon 半透明配色回归测试。

背景：导航行按下时会把图标颜色切成主题的 ``pressedText``（可能是半透明
颜色，如 ``rgba(255, 255, 255, 0x99)``）。此前 ``QColor.name()`` 会把 alpha
丢掉，导致「未旋转」的 FontIcon（QLabel 默认绘制）按下不变淡，而旋转绘制
的图标（设置齿轮、展开箭头）却会变淡。这里用离屏渲染断言两条绘制路径的
透明度都与传入颜色一致。

使用 offscreen 平台，避免依赖显示器。
"""

import os

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor, QPixmap, QRegion
from PySide6.QtWidgets import QApplication, QWidget

from bubble.icon import FontIcon

_APP = None
_GLYPH = "\uE80F"          # Segoe Fluent Icons：Home
_ALPHA = 153               # 60% 不透明度，与 demo/navigate.py 的 pressedText 一致


@pytest.fixture(scope='module')
def app():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    return _APP


def _max_alpha(widget: QWidget) -> int:
    """把控件离屏渲染到透明底图上，取不透明度的最大值。"""
    pixmap = QPixmap(widget.size())
    pixmap.fill(Qt.transparent)
    widget.render(pixmap, QPoint(0, 0), QRegion(),
                  QWidget.RenderFlag.DrawChildren)
    image = pixmap.toImage()
    return max(
        image.pixelColor(x, y).alpha()
        for y in range(image.height())
        for x in range(image.width())
    )


def _icon(color: QColor) -> FontIcon:
    icon = FontIcon(_GLYPH, size=16, color=color.name(QColor.HexArgb))
    icon.resize(20, 20)
    icon.show()
    QApplication.processEvents()
    return icon


def test_opaque_color_stays_opaque(app):
    icon = _icon(QColor(255, 255, 255))
    assert _max_alpha(icon) == 255


def test_translucent_icon_color_keeps_alpha(app):
    """未旋转（QLabel 默认绘制）也要保留颜色 alpha。"""
    icon = _icon(QColor(255, 255, 255))
    icon.set_icon_color(QColor(255, 255, 255, _ALPHA))
    assert _max_alpha(icon) == _ALPHA


def test_translucent_icon_restores_after_release(app):
    icon = _icon(QColor(255, 255, 255))
    icon.set_icon_color(QColor(255, 255, 255, _ALPHA))
    icon.set_icon_color(QColor(255, 255, 255))
    assert _max_alpha(icon) == 255


def test_rotated_and_unrotated_alpha_match(app):
    """旋转绘制与 QLabel 默认绘制的透明度表现必须一致。"""
    icon = _icon(QColor(255, 255, 255, _ALPHA))
    flat = _max_alpha(icon)
    icon.set_angle(30.0)
    QApplication.processEvents()
    rotated = _max_alpha(icon)
    assert flat == _ALPHA
    assert rotated == _ALPHA
