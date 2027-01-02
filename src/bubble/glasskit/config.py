"""Built-in glass configuration registry: ``backdrop = Backdrop()``.

Each named configuration holds items whose values are
:class:`~.settings.FrostStyle` instances:

* ``normal`` -- the default configuration and the fallback base for all others;
* ``thin``   -- a lighter configuration that overrides background / sidebar
  items only; flyouts fall back to ``normal``;
* ``aero``   -- a more frosted variant with stronger haze and vignette.

Item names (``bg`` is the whole-window content material, ``sidebar`` is the
sidebar / title-bar material):

* ``bg_dark`` / ``bg_light``             -- content glass for dark / light mode;
* ``sidebar_dark`` / ``sidebar_light``   -- sidebar glass for dark / light mode;
* ``flyout_dark`` / ``flyout_light``     -- flyout glass (defined in ``normal``);
* ``flyout_fold_dark`` / ``flyout_fold_light`` -- submenu flyout glass.

Resolution order (see :meth:`glasskit.registry.BackdropConfig.getItem`): try the
current mode variant, then the other mode variant, then a mode-independent name,
then fall back to the same kind in ``normal`` (for example ``bg`` never borrows
a ``sidebar`` material).

Usage::

    from glasskit import backdrop

    backdrop.normal.getItem("sidebar")      # current theme's sidebar material
    backdrop.thin.setItem("bg_dark", ...)   # built-in configs are read-write
    backdrop.copyConfig("normal", "acrylic")
    backdrop.useConfig("thin")              # global switch for live windows
    backdrop.useConfig(None)                # no default glass material
    backdrop.setDark(True)                  # switch dark / light variants
"""

from .registry import Backdrop, BackdropConfig
from .settings import (
    BACKGROUND_WALLPAPER,
    FrostStyle,
    GlassRuntimeSettings,
)

RUNTIME = GlassRuntimeSettings(
    background_mode=BACKGROUND_WALLPAPER,
    fps=15,
    gpu=False,
    energy_saving=False,
)
CAPTURE_SCALE = 0.5         # region capture scale; 1.0 = sharper, more CPU

# ---------------------------------------------------------------------------
# Glass configuration registry
# ---------------------------------------------------------------------------
#: Process-wide configuration registry.  The built-in ``normal`` / ``thin`` /
#: ``aero`` configurations are read-write; theme light/dark variants are
#: maintained by :meth:`Backdrop.setDark` (dark by default).
backdrop = Backdrop(dark=True)

# -- normal: default configuration (also the fallback base) -----------------
_normal = backdrop.normalConfig

#: Whole-window content glass (dark / light).
_normal.addItem("bg_dark", FrostStyle(
    tint="#272727",
    opacity=95,
    blur=96,
    frost=0,
    noise=0,
    sheen=0,
    saturation=50,
    brightness=95,
))
_normal.addItem("bg_light", FrostStyle(
    tint="#ffffff",
    opacity=98,
    blur=96,
    frost=0,
    noise=0,
    sheen=0,
    saturation=100,
    brightness=100,
))

#: Sidebar / title-bar glass (dark / light).
_normal.addItem("sidebar_dark", FrostStyle(
    tint="#202020",
    opacity=80,
    blur=96,
    frost=0,
    noise=0,
    sheen=0,
    saturation=95,
    brightness=50,
))
_normal.addItem("sidebar_light", FrostStyle(
    tint="#f3f3f3",
    opacity=95,
    blur=96,
    frost=0,
    noise=0,
    sheen=0,
    saturation=100,
    brightness=100,
))

# -- thin: lighter configuration --------------------------------------------
# Flyouts are not defined here: ``thin.getItem("flyout")`` falls back to the
# ``flyout_dark`` / ``flyout_light`` materials in ``normal``.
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
    opacity=90,
    blur=90,
    frost=0,
    noise=0,
    sheen=0,
    saturation=75,
    brightness=80,
))

_thin.addItem("sidebar_dark", FrostStyle(
    tint="#101010",
    energy_tint="#202020",
    opacity=70,
    blur=96,
    frost=0,
    noise=0,
    sheen=0,
    saturation=70,
    brightness=55,
))
_thin.addItem("sidebar_light", FrostStyle(
    tint="#e8e8e8",
    opacity=70,
    blur=96,
    frost=0,
    noise=0,
    sheen=00,
    saturation=60,
    brightness=100,
))

# -- aero: stronger frosted variant -----------------------------------------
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
    opacity=90,
    blur=16,
    frost=64,
    noise=0,
    sheen=55,
    saturation=80,
    brightness=100,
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
    saturation=80,
    brightness=100,
    vignette=80
))

__all__ = [
    "RUNTIME",
    "CAPTURE_SCALE",
    "Backdrop",
    "BackdropConfig",
    "backdrop",
]
