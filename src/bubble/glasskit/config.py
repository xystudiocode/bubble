"""内置玻璃配置仓库：``backdrop = Backdrop()``。

每个具名配置由若干 item 组成，item 的值是 :class:`~.settings.FrostStyle`：

* ``normal`` —— 默认配置，也是所有配置的**兜底基准**；
* ``thin``   —— 轻薄配置，只覆盖背景 / 侧边栏，flyout 回退到 ``normal``。

item 名字含义（``bg`` = 内容区整窗玻璃，``sidebar`` = 侧边栏 / 标题栏玻璃）：

* ``bg_dark`` / ``bg_light``             —— 暗色 / 亮色模式的内容区玻璃；
* ``sidebar_dark`` / ``sidebar_light``   —— 暗色 / 亮色模式的侧边栏玻璃；
* ``flyout_dark`` / ``flyout_light``     —— 导航 flyout 玻璃（只有 ``normal`` 定义）；
* ``flyout_fold_dark`` / ``flyout_fold_light`` —— 折叠子菜单 flyout 玻璃。

取值规则见 :meth:`bubble.glasskit.backdrop.BackdropConfig.getItem`：先找当前
模式的变体，再找另一模式的变体，再找无后缀 item，最后回退到 ``normal`` 的
同名 kind（``bg`` 不会拿到 ``sidebar`` 的材质）。

用法::

    from bubble.glasskit import backdrop

    backdrop.normal.getItem("sidebar")        # 当前主题的侧边栏玻璃
    backdrop.thin.setItem("bg_dark", ...)     # 内置配置可读写
    backdrop.copyConfig("normal", "acrylic")  # 独立副本
    backdrop.useConfig("thin")                # 全局切换（已打开窗口立即刷新）
    backdrop.useConfig(None)                  # 不用玻璃材质（关闭窗口级玻璃）
    backdrop.setDark(True)                    # 切换亮暗（apply_glass_theme 内部调用）
"""

from .backdrop import Backdrop, BackdropConfig
from .settings import (
    BACKGROUND_WALLPAPER,
    FrostStyle,
    GlassRuntimeSettings,
)

RUNTIME = GlassRuntimeSettings(
    background_mode=BACKGROUND_WALLPAPER,
    fps=0,
    gpu=False,
    auto_energy_on_focus_loss=True,
    transition_ms=250,
    respect_system_transparency=True,
)
CAPTURE_SCALE = 0.5         # region capture scale; 1.0 = sharper, more CPU

# ---------------------------------------------------------------------------
# 玻璃配置仓库
# ---------------------------------------------------------------------------
#: 全局配置仓库。内置 ``normal`` / ``thin`` 可读写；主题亮暗由
#: :meth:`Backdrop.setDark` 维护（``bubble.navigate.apply_glass_theme`` 会调用），
#: 默认与 ``ColorModeManager`` 的初始暗色一致。
backdrop = Backdrop(dark=True)

# -- normal：默认配置（同时是兜底基准）-------------------------------------
_normal = backdrop.normalConfig

#: 内容区整窗玻璃（暗 / 亮）。
_normal.addItem("bg_dark", FrostStyle(
    tint="#272727",
    opacity=90,
    blur=96,
    frost=0,
    noise=0,
    sheen=0,
    saturation=50,
    brightness=95,
))
_normal.addItem("bg_light", FrostStyle(
    tint="#f9f9f9",
    opacity=95,
    blur=128,
    frost=0,
    noise=0,
    sheen=0,
    saturation=80,
    brightness=100,
))

#: 侧边栏 / 标题栏玻璃（暗 / 亮）。
_normal.addItem("sidebar_dark", FrostStyle(
    tint="#202020",
    opacity=80,
    blur=108,
    frost=0,
    noise=0,
    sheen=0,
    saturation=85,
    brightness=60,
))
_normal.addItem("sidebar_light", FrostStyle(
    tint="#f3f3f3",
    opacity=85,
    blur=96,
    frost=0,
    noise=0,
    sheen=0,
    saturation=100,
    brightness=140,
))

#: 导航 flyout 玻璃（圆角 4px）。
_normal.addItem("flyout_dark", FrostStyle(
    tint="#2e2e2e",
    opacity=58,
    blur=40,
    frost=18,
    noise=6,
    sheen=14,
    saturation=95,
    brightness=105,
    border=24,
    radius=4,
    vignette=6,
))
_normal.addItem("flyout_light", FrostStyle(
    tint="#f3f3f3",
    opacity=58,
    blur=40,
    frost=18,
    noise=6,
    sheen=14,
    saturation=95,
    brightness=105,
    border=24,
    radius=4,
    vignette=6,
))

#: 折叠项子菜单 flyout 专用玻璃。
_normal.addItem("flyout_fold_dark", FrostStyle(
    tint="#202020",
    opacity=65,
    blur=30,
    frost=4,
    noise=2,
    sheen=3,
    saturation=95,
    brightness=105,
    border=24,
    radius=4,
    vignette=6,
))
_normal.addItem("flyout_fold_light", FrostStyle(
    tint="#f3f3f3",
    opacity=65,
    blur=30,
    frost=4,
    noise=2,
    sheen=3,
    saturation=95,
    brightness=105,
    border=24,
    radius=4,
    vignette=6,
))

# -- thin：轻薄配置 --------------------------------------------------------
# flyout 不在这里定义：``thin.getItem("flyout")`` 会回退到 ``normal`` 的
# ``flyout_dark`` / ``flyout_light``。
_thin = backdrop.addConfig("thin")

_thin.addItem("bg_dark", FrostStyle(
    tint="#202020",
    energy_tint="#272727",
    opacity=90,
    blur=96,
    frost=0,
    noise=0,
    sheen=0,
    saturation=50,
    brightness=95,
))
_thin.addItem("bg_light", FrostStyle(
    tint="#f3f3f3",
    opacity=80,
    blur=128,
    frost=0,
    noise=0,
    sheen=0,
    saturation=70,
    brightness=75,
))

_thin.addItem("sidebar_dark", FrostStyle(
    tint="#101010",
    energy_tint="#202020",
    opacity=60,
    blur=128,
    frost=0,
    noise=0,
    sheen=0,
    saturation=70,
    brightness=55,
))
_thin.addItem("sidebar_light", FrostStyle(
    tint="#e8e8e8",
    opacity=70,
    blur=128,
    frost=0,
    noise=0,
    sheen=00,
    saturation=60,
    brightness=100,
))

_aero = backdrop.addConfig('aero')
_aero.addItem("bg_dark", FrostStyle(
    tint="#202020",
    energy_tint="#272727",
    opacity=90,
    blur=96,
    frost=0,
    noise=0,
    sheen=0,
    saturation=50,
    brightness=95,
))
_aero.addItem("bg_light", FrostStyle(
    tint="#f3f3f3",
    opacity=60,
    blur=16,
    frost=64,
    noise=0,
    sheen=55,
    saturation=70,
    brightness=75,
    vignette=80
))

_aero.addItem("sidebar_dark", FrostStyle(
    tint="#101010",
    energy_tint="#202020",
    opacity=60,
    blur=128,
    frost=0,
    noise=0,
    sheen=0,
    saturation=70,
    brightness=55,
))
_aero.addItem("sidebar_light", FrostStyle(
    tint="#f3f3f3",
    opacity=30,
    blur=8,
    frost=32,
    noise=0,
    sheen=55,
    saturation=70,
    brightness=75,
    vignette=80
))

__all__ = [
    "RUNTIME",
    "CAPTURE_SCALE",
    "Backdrop",
    "BackdropConfig",
    "backdrop",
]
