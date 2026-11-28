"""Reusable runtime settings for desktop-glass surfaces.

Material values live in :class:`glasskit.glass.FrostStyle` (including the
vignette).  This module only holds the non-visual/runtime switches shared by
desktop-glass windows:

* background source: static system wallpaper or live screen tracking
* screen-tracking frame rate
* optional GPU composition
* explicit energy saving
* automatic energy saving when the window loses focus
* Windows' "Transparency effects" preference as a hard constraint
* transition duration between standard and energy configurations
* capture compatibility for screen tracking

``background_mode`` defaults to ``"wallpaper"``.  That is the Mica-like path:
the wallpaper is sampled once, blurred by glasskit, and only reloaded when
Windows reports a wallpaper change.  ``"screen"`` keeps the original live
desktop tracking, which needs Windows' capture exclusion while it is active.

``allow_capture`` only applies to ``"screen"`` mode.  It pauses live sampling
and reuses the last frame so the window itself becomes visible to OBS and
screenshot tools.

``respect_system_transparency`` follows Windows' *Transparency effects* switch.
When the user turns that switch off, glass cannot be shown at all: the host is
forced into the opaque energy-saving configuration even if it asks for the
standard one.  The switch is monitored live by
:mod:`glasskit.transparency`.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

BACKGROUND_WALLPAPER = "wallpaper"
BACKGROUND_SCREEN = "screen"


@dataclass
class GlassRuntimeSettings:
    background_mode: str = BACKGROUND_WALLPAPER
    fps: int = 15
    gpu: bool = False
    energy_saving: bool = False
    auto_energy_on_focus_loss: bool = True
    transition_ms: int = 250
    allow_capture: bool = False
    respect_system_transparency: bool = True

    def __post_init__(self) -> None:
        if self.background_mode not in (BACKGROUND_WALLPAPER, BACKGROUND_SCREEN):
            self.background_mode = BACKGROUND_WALLPAPER
        self.fps = max(1, min(30, int(self.fps)))
        self.transition_ms = max(0, int(self.transition_ms))

    @property
    def wallpaper(self) -> bool:
        return self.background_mode == BACKGROUND_WALLPAPER

    @property
    def screen_tracking(self) -> bool:
        return self.background_mode == BACKGROUND_SCREEN

    def copy(self) -> "GlassRuntimeSettings":
        return replace(self)

@dataclass
class FrostStyle:
    """All user-tunable properties of a frosted surface.

    Two colours are kept apart:

    * ``tint`` -- the colour of the glass itself (transparency mode);
    * ``energy_tint`` -- the flat, fully opaque colour painted while the
      surface is in energy-saving mode (focus loss, Windows *Transparency
      effects* off, ...).  It is ``None`` by default, meaning "reuse
      ``tint``", so existing styles keep their previous look.  Set it when
      the energy-saving fallback should be a different shade than the glass
      (for example a solid card colour over a translucent window tint).

    ``energy_tint`` is the last field on purpose: inserting it earlier would
    shift the positional order of the historical fields.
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
        return replace(self)

    def snapshot(self) -> tuple:
        return (self.tint, self.opacity, self.blur, self.frost, self.noise,
                self.sheen, self.saturation, self.brightness, self.border,
                self.radius, self.vignette, self.energy_tint)