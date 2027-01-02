"""Core frosted-glass toolkit for PySide6.

The package contains reusable building blocks only:

* :class:`FrostStyle` / :func:`paint_frost_overlay` -- material model and paint
  helper.  All material controls, including the vignette, live here.
* :class:`Backdrop` / :class:`BackdropConfig` -- named glass configurations
  behind those materials (``backdrop.normal.getItem("bg")``).
  :data:`backdrop` is the library-wide registry; ``Backdrop.setDark()`` switches
  the light/dark variants and ``Backdrop.useConfig()`` switches the default
  configuration.
* :class:`BlurredGlassPanel` -- blur the content underneath one widget.
* :class:`GlassPanel` -- in-app frost card; pass ``blur_source`` to blur the
  application content painted behind it (window-level glass uses
  :class:`GlassBackdrop` instead).
* :class:`GlassBackdrop` -- whole-window frosted glass backed by the system
  wallpaper (including solid-colour desktops) or live screen tracking.
* :class:`DesktopSource` -- capture the screen and supply blurred regions for
  live window-level glass.
* :class:`WallpaperSource` -- static system-wallpaper or solid-colour backdrop
  that reloads only when the wallpaper changes (Mica-like idle behaviour).
* :class:`GlassRuntimeSettings` -- background source, FPS, optional GPU
  composition and explicit energy saving.
* :class:`GpuSurface` -- optional QOpenGLWidget painting surface.
* :class:`EnergyModeController` -- standard/energy switching with an animated
  cross-fade, including automatic switching on focus loss and a forced opaque
  mode for hard system constraints.
* :class:`TransparencyEffectsWatcher` -- live monitor of Windows'
  *Transparency effects* switch and Energy Saver state.  While either
  constraint is active, glass surfaces fall back to the opaque energy-saving
  mode and never paint glass.

Window chrome, parameter panels and demo styling belong to the application,
not to this library.
"""

from .energy import EnergyModeController
from .glass import (
    BlurSource,
    BlurredGlassPanel,
    FrostStyle,
    GlassBackdrop,
    GlassMainWindow,
    GlassPanel,
    mix,
    opaque_tint,
    paint_frost_overlay,
    qcolor,
    rounded_path,
)
from .gpu import GpuBackdrop, GpuSurface
from .imaging import (
    COLORS_KEY,
    WALLPAPERS_KEY,
    WALLPAPER_BACKGROUND_TYPE_VALUE,
    WALLPAPER_COLOR_VALUE,
    DesktopSource,
    WallpaperSource,
    blur_qimage,
    clear_texture_cache,
    exclude_window_from_capture,
    is_solid_wallpaper,
    noise_texture,
    pil_to_qimage,
    qimage_to_pil,
    system_wallpaper_color,
    system_wallpaper_path,
    wallpaper_background_type,
)
from .registry import Backdrop, BackdropConfig
from .settings import (
    BACKGROUND_SCREEN,
    BACKGROUND_WALLPAPER,
    GlassRuntimeSettings,
)
from .transparency import (
    DEFAULT_POLL_INTERVAL_MS,
    DEFAULT_SAFETY_POLL_INTERVAL_MS,
    ENERGY_SAVER_OVERLAY_GUID,
    WINDOWS_TRANSPARENCY_KEY,
    WINDOWS_TRANSPARENCY_VALUE,
    EnergySaverStatus2,
    EnergySaverStatusGUID,
    TransparencyEffectsWatcher,
    energy_saver_active,
    read_windows_transparency,
    shared_transparency_watcher,
    system_transparency_enabled,
)
from .config import CAPTURE_SCALE, RUNTIME, backdrop

__all__ = [
    "BACKGROUND_SCREEN",
    "BACKGROUND_WALLPAPER",
    "DEFAULT_POLL_INTERVAL_MS",
    "DEFAULT_SAFETY_POLL_INTERVAL_MS",
    "ENERGY_SAVER_OVERLAY_GUID",
    "EnergySaverStatus2",
    "EnergySaverStatusGUID",
    "TransparencyEffectsWatcher",
    "WINDOWS_TRANSPARENCY_KEY",
    "WINDOWS_TRANSPARENCY_VALUE",
    "energy_saver_active",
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
    "is_solid_wallpaper",
    "mix",
    "noise_texture",
    "opaque_tint",
    "paint_frost_overlay",
    "pil_to_qimage",
    "qcolor",
    "qimage_to_pil",
    "rounded_path",
    "system_wallpaper_color",
    "system_wallpaper_path",
    "wallpaper_background_type",
    "COLORS_KEY",
    "WALLPAPERS_KEY",
    "WALLPAPER_BACKGROUND_TYPE_VALUE",
    "WALLPAPER_COLOR_VALUE",
    "Backdrop",
    "BackdropConfig",
    "CAPTURE_SCALE",
    "RUNTIME",
    "backdrop",
    "GlassMainWindow",
    "GlassPanel",
    "GlassBackdrop",
]
