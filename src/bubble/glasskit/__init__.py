"""Core frosted-glass toolkit for PySide6.

The package contains the reusable pieces only:

* :class:`FrostStyle` / :func:`paint_frost_overlay` -- material model and paint
  helper.  All material controls, including the vignette, live here.  Every
  field is also exposed as a QSS ``qproperty-frost*`` on the painting widgets
  (:class:`GlassBackdrop`, :class:`GlassMenuBar`, :class:`GlassPanel`), so the
  materials can be tuned from the theme style sheet; see
  :func:`apply_glass_style` for the ``"thin"`` variants.
* :class:`Backdrop` / :class:`BackdropConfig` -- the named glass
  configurations behind those materials (``backdrop.normal.getItem("bg")``).
  :data:`backdrop` is the library-wide registry; ``Backdrop.setDark()``
  switches the light/dark variants and ``Backdrop.useConfig()`` switches the
  default configuration.  ``bubble.navigate.apply_glass_theme`` calls
  ``backdrop.setDark()`` and refreshes the live windows / navigation views.
* :class:`BlurredGlassPanel` -- blur the content underneath one widget.
* :class:`GlassPanel` -- in-app frost card; pass ``blur_source`` to blur the
  application content painted behind it (window-level glass uses
  :class:`GlassBackdrop` instead).
* :class:`DesktopSource` -- capture the screen and supply blurred regions for
  live window-level glass.
* :class:`WallpaperSource` -- static system-wallpaper backdrop that reloads
  only when the wallpaper changes (Mica-like idle behaviour).
* :class:`GlassRuntimeSettings` -- background source, FPS, GPU, energy saving
  and focus-loss behaviour.
* :class:`GpuSurface` -- optional QOpenGLWidget painting surface.
* :class:`EnergyModeController` -- standard/energy switching with an animated
  cross-fade, including automatic switching on focus loss and a forced opaque
  mode for hard system constraints.
* :class:`TransparencyEffectsWatcher` -- live monitor of Windows'
  *Transparency effects* switch.  While that switch is off, glass surfaces
  fall back to the opaque energy-saving mode and never paint glass.

Window chrome, parameter panels and demo styling belong to the application,
not to this library.
"""

from .energy import EnergyModeController
from .glass import (
    BlurSource,
    BlurredGlassPanel,
    FrostStyle,
    apply_glass_style,
    mix,
    opaque_tint,
    paint_frost_overlay,
    qcolor,
    rounded_path,
    GlassMainWindow,
    GlassPanel,
    GlassBackdrop,
    GlassDialog,
    GlassMenuBar,
)
from .gpu import GpuBackdrop, GpuSurface
from .imaging import (
    DesktopSource,
    WallpaperSource,
    blur_qimage,
    clear_texture_cache,
    exclude_window_from_capture,
    noise_texture,
    pil_to_qimage,
    qimage_to_pil,
    system_wallpaper_path,
)
from .settings import (
    BACKGROUND_SCREEN,
    BACKGROUND_WALLPAPER,
    GlassRuntimeSettings,
)
from .transparency import (
    DEFAULT_POLL_INTERVAL_MS,
    DEFAULT_SAFETY_POLL_INTERVAL_MS,
    TransparencyEffectsWatcher,
    WINDOWS_TRANSPARENCY_KEY,
    WINDOWS_TRANSPARENCY_VALUE,
    read_windows_transparency,
    shared_transparency_watcher,
    system_transparency_enabled,
)
from .config import CAPTURE_SCALE, RUNTIME, backdrop
from .backdrop import Backdrop, BackdropConfig

__all__ = [
    "BACKGROUND_SCREEN",
    "BACKGROUND_WALLPAPER",
    "DEFAULT_POLL_INTERVAL_MS",
    "DEFAULT_SAFETY_POLL_INTERVAL_MS",
    "TransparencyEffectsWatcher",
    "WINDOWS_TRANSPARENCY_KEY",
    "WINDOWS_TRANSPARENCY_VALUE",
    "read_windows_transparency",
    "shared_transparency_watcher",
    "system_transparency_enabled",
    "BlurSource",
    "BlurredGlassPanel",
    "DesktopSource",
    "EnergyModeController",
    "FrostStyle",
    "GlassRuntimeSettings",
    "GpuBackdrop",
    "GpuSurface",
    "WallpaperSource",
    "blur_qimage",
    "clear_texture_cache",
    "exclude_window_from_capture",
    "mix",
    "noise_texture",
    "opaque_tint",
    "paint_frost_overlay",
    "pil_to_qimage",
    "qcolor",
    "qimage_to_pil",
    "rounded_path",
    "system_wallpaper_path",
    "Backdrop",
    "BackdropConfig",
    "CAPTURE_SCALE",
    "RUNTIME",
    "backdrop",
    "GlassMainWindow",
    "GlassPanel",
    "GlassBackdrop",
    "apply_glass_style",
    "GlassDialog",
    "GlassMenuBar",
]
