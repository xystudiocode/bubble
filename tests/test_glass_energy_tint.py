"""``FrostStyle`` 的“玻璃颜色”与“节能颜色”分离。

约定（2026-11-28 local-ver8 新增）：

* ``tint``        —— 玻璃（透明模式）自身的颜色；
* ``energy_tint`` —— 节能模式 / 系统透明效果关闭时那块**不透明**纯色的颜色；
* ``energy_tint`` 未设置（``None`` / 空字符串 / ``transparent``）时回落到
  ``tint``，所以老代码（只写 ``tint``）的观感保持不变；
* ``energy_tint`` 未填的 item 回落到 ``tint``（部分内置 item 已单独设置
  ``energy_tint``，其余与玻璃色相同）。

使用 offscreen 平台，避免依赖显示器。
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QRectF
from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtWidgets import QApplication, QVBoxLayout

from bubble.glasskit import (
    FrostStyle,
    GlassPanel,
    backdrop,
    opaque_tint,
    paint_frost_overlay,
    shared_transparency_watcher,
)

_APP = None


@pytest.fixture(scope="module")
def app():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    return _APP


@pytest.fixture(scope="module", autouse=True)
def _stop_watcher(app):
    yield
    try:
        shared_transparency_watcher().stop()
    except RuntimeError:
        pass
    app.processEvents()


class _NoTransparency:
    """替身：模拟 Windows“透明效果”关闭（此时不画玻璃，只画节能色）。"""

    enabled = False


# ---------------------------------------------------------------------------
# 模型层
# ---------------------------------------------------------------------------

def test_default_energy_color_follows_tint():
    style = FrostStyle(tint="#272727", opacity=74)
    assert style.energy_tint is None
    assert style.energy_color == "#272727"

    color = opaque_tint(style)
    assert color.name() == "#272727"
    assert color.alpha() == 255  # 节能色永远不透明


def test_energy_tint_only_affects_energy_color():
    style = FrostStyle(tint="#272727", opacity=74, energy_tint="#101010")
    assert style.tint == "#272727"
    assert style.energy_color == "#101010"
    assert opaque_tint(style).name() == "#101010"
    assert opaque_tint(style).alpha() == 255


@pytest.mark.parametrize("value", [None, "", "   ", "none", "transparent"])
def test_empty_energy_tint_falls_back_to_tint(value):
    style = FrostStyle(tint="#f3f3f3", energy_tint=value)
    assert style.energy_color == "#f3f3f3"
    assert opaque_tint(style).name() == "#f3f3f3"


def test_energy_tint_accepts_qcolor():
    style = FrostStyle(tint="#272727", energy_tint=QColor("#101010"))
    color = opaque_tint(style)
    assert color.name() == "#101010"
    assert color.alpha() == 255


def test_builtin_configs_energy_colours_are_usable():
    """内置配置的每个 item 都能给出有效、不透明的节能色。

    ``energy_tint`` 可以单独设置（部分内置 item 已设置）；没设置的按
    ``FrostStyle`` 的规则回落到 ``tint``。
    """
    configs = [backdrop.normal, backdrop.thin]
    items = [style for config in configs for style in config.items().values()]
    assert items
    for style in items:
        assert isinstance(style, FrostStyle)
        assert QColor(style.energy_color).isValid()
        color = opaque_tint(style)
        assert color.isValid()
        assert color.alpha() == 255


def test_copy_and_snapshot_carry_energy_tint():
    style = FrostStyle(tint="#202020", energy_tint="#000000")
    assert style.copy().energy_tint == "#000000"
    assert "#000000" in style.snapshot()
    assert style.snapshot() != FrostStyle(tint="#202020").snapshot()


# ---------------------------------------------------------------------------
# QSS 桥：qproperty-frostEnergyTint
# ---------------------------------------------------------------------------

def test_qss_can_set_energy_tint(app):
    panel = GlassPanel(QVBoxLayout())
    panel.setStyleSheet("GlassPanel { qproperty-frostEnergyTint: #654321; }")
    app.processEvents()
    panel.style().unpolish(panel)
    panel.style().polish(panel)
    app.processEvents()

    assert panel.background_style.energy_tint == "#654321"
    assert panel.background_style.tint == backdrop.normal.getItem("bg").tint


def test_frost_energy_tint_property_is_readable_and_clearable(app):
    panel = GlassPanel(QVBoxLayout())
    # 未设置时读到的是“生效色”（即 tint），保证属性总是合法的 QColor。
    assert panel.frostEnergyTint.name() == panel.background_style.tint

    panel.set_frost_style(energy_tint="#123456")
    assert panel.frostEnergyTint.name() == "#123456"

    panel.set_frost_style(energy_tint="")
    assert panel.background_style.energy_tint is None
    assert panel.frostEnergyTint.name() == panel.background_style.tint


# ---------------------------------------------------------------------------
# 绘制层
# ---------------------------------------------------------------------------

def test_energy_fallback_paints_energy_tint(app):
    style = FrostStyle(tint="#272727", energy_tint="#ff0000", radius=0)
    panel = GlassPanel(QVBoxLayout(), style=style)
    panel._transparency = _NoTransparency()
    panel.resize(64, 48)

    pixmap = panel.grab()
    pixel = pixmap.toImage().pixelColor(32, 24)
    assert pixel.name() == "#ff0000"
    assert pixel.alpha() == 255


def test_glass_painting_still_uses_tint(app):
    """透明模式下画的是 tint，不会被 energy_tint 染色。"""
    style = FrostStyle(
        tint="#000000", energy_tint="#ff0000", opacity=100,
        frost=0, noise=0, sheen=0, border=0, vignette=0, radius=0,
    )
    pixmap = QPixmap(40, 40)
    pixmap.fill(QColor("#ffffff"))
    painter = QPainter(pixmap)
    paint_frost_overlay(painter, QRectF(0, 0, 40, 40), style, radius=0,
                        border=False, sheen=False)
    painter.end()

    pixel = pixmap.toImage().pixelColor(20, 20)
    # 100% 不透明的黑色 tint：结果必须是黑，而不是节能色红。
    assert pixel.red() < 16
    assert pixel.green() < 16
    assert pixel.blue() < 16
