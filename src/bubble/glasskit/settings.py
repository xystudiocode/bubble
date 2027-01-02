"""Reusable runtime settings and material model for desktop-glass surfaces.

Material values live in :class:`FrostStyle`.  This module only holds the
non-visual/runtime switches shared by desktop-glass windows:

* background source: static system wallpaper or live screen tracking
* screen-tracking frame rate
* optional GPU composition
* explicit energy saving

``background_mode`` defaults to ``"wallpaper"``.  That is the Mica-like path:
the wallpaper (or the solid desktop colour) is sampled once, blurred by
glasskit, and only reloaded when Windows reports a wallpaper change.
``"screen"`` keeps the original live desktop tracking, which needs Windows'
capture exclusion while it is active.

Glass surfaces always follow system constraints: Windows' *Transparency
effects* switch and the Energy Saver overlay can force the opaque
energy-saving configuration.  Those behaviours are not runtime options.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

BACKGROUND_WALLPAPER = "wallpaper"
BACKGROUND_SCREEN = "screen"

# Valid ranges for the numeric material fields.  They are enforced by
# ``FrostStyle.__post_init__`` so programmatic construction and registry
# updates behave the same as tuples loaded from configuration files.
FROST_RANGES: dict[str, tuple[int, int]] = {
    "opacity": (0, 100),
    "blur": (0, 200),
    "frost": (0, 100),
    "noise": (0, 100),
    "sheen": (0, 100),
    "saturation": (0, 300),
    "brightness": (0, 300),
    "border": (0, 100),
    "radius": (0, 100),
    "vignette": (0, 100),
}


def _clamp_int(value, low: int, high: int) -> int:
    """Return ``value`` as an integer clamped to ``[low, high]``."""
    return max(low, min(high, int(value)))


@dataclass
class GlassRuntimeSettings:
    """Runtime switches shared by glass surfaces.

    The removed policy options are intentionally fixed:

    * energy-saving transition duration: 250 ms
    * automatic energy saving on focus loss: enabled
    * capture compatibility override for the window: disabled
    * following system transparency / energy-saver constraints: always on
    """

    background_mode: str = BACKGROUND_WALLPAPER
    fps: int = 15
    gpu: bool = False
    energy_saving: bool = False

    def __post_init__(self) -> None:
        if self.background_mode not in (BACKGROUND_WALLPAPER, BACKGROUND_SCREEN):
            self.background_mode = BACKGROUND_WALLPAPER
        self.fps = _clamp_int(self.fps, 1, 30)
        self.gpu = bool(self.gpu)
        self.energy_saving = bool(self.energy_saving)

    @property
    def wallpaper(self) -> bool:
        """Whether the source is the static wallpaper."""
        return self.background_mode == BACKGROUND_WALLPAPER

    @property
    def screen_tracking(self) -> bool:
        """Whether the source is live desktop tracking."""
        return self.background_mode == BACKGROUND_SCREEN

    def copy(self) -> "GlassRuntimeSettings":
        """Return an independent copy of these settings."""
        return replace(self)


@dataclass
class FrostStyle:
    """All user-tunable properties of a frosted surface.

    Two colours are kept apart:

    * ``tint`` -- the colour of the glass itself (transparency mode);
    * ``energy_tint`` -- the flat, fully opaque colour painted while the
      surface is in energy-saving mode (focus loss, Windows *Transparency
      effects* off, Energy Saver active, ...).  It is ``None`` by default,
      meaning "reuse ``tint``", so existing styles keep their previous look.

    Numeric fields are clamped to their documented ranges when the instance is
    created.  ``energy_tint`` is the last field on purpose: inserting it
    earlier would shift the positional order of the historical fields.
    """

    tint: str = "#272727"
    opacity: int = 74
    blur: int = 32
    frost: int = 16
    noise: int = 9
    sheen: int = 34
    saturation: int = 102
    brightness: int = 94
    border: int = 24
    radius: int = 18
    vignette: int = 0
    #: Opaque colour used only by energy-saving mode; ``None`` = follow ``tint``.
    energy_tint: str | None = None

    def __post_init__(self) -> None:
        for field, (low, high) in FROST_RANGES.items():
            setattr(self, field, _clamp_int(getattr(self, field), low, high))

    @property
    def energy_color(self):
        """Colour of the opaque energy-saving fallback.

        ``energy_tint`` wins when it holds an actual value; an empty string,
        ``"none"`` or ``"transparent"`` count as "not set" and fall back to
        :attr:`tint`, so resetting the field is always possible.  Non-string
        values (a ``QColor``) are passed through unchanged for
        :func:`glasskit.glass.qcolor`.
        """
        value = self.energy_tint
        if value is None:
            return self.tint
        if isinstance(value, str):
            text = value.strip()
            if not text or text.lower() in ("none", "transparent"):
                return self.tint
            return text
        return value

    def copy(self) -> "FrostStyle":
        """Return an independent copy of this style."""
        return replace(self)

    def snapshot(self) -> tuple:
        """Return the style values as an immutable tuple."""
        return (self.tint, self.opacity, self.blur, self.frost, self.noise,
                self.sheen, self.saturation, self.brightness, self.border,
                self.radius, self.vignette, self.energy_tint)
