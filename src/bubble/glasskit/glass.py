"""Core frosted-glass painting primitives.

The module is deliberately free of application chrome and demo state.  It
provides the material model (:class:`FrostStyle`), a painter for laying the
material over an existing backdrop, and a pane that blurs the widget content
underneath it.
"""

from __future__ import annotations

from dataclasses import fields, replace
from typing import Protocol

import shiboken6

from PySide6.QtCore import (
    QEvent,
    QPoint,
    QPointF,
    QRect,
    QRectF,
    QSizeF,
    Qt,
    QTimer,
)
from PySide6.QtGui import (
    QBrush,
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PySide6.QtWidgets import (
    QMainWindow,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from .config import CAPTURE_SCALE, RUNTIME, backdrop
from .energy import EnergyModeController
from .gpu import GpuSurface
from .imaging import (
    DesktopSource,
    WallpaperSource,
    blur_qimage,
    exclude_window_from_capture,
    noise_texture,
)
from .settings import FrostStyle, GlassRuntimeSettings
from .transparency import (
    TransparencyEffectsWatcher,
    shared_transparency_watcher,
)

_CONFIG_FIELDS = tuple(field.name for field in fields(GlassRuntimeSettings))


class _FrostStyleMixin:
    """Shared material state for widgets that paint a :class:`FrostStyle`.

    Without an explicit :meth:`setBrush`, the material is resolved from
    ``backdrop.materialConfig`` (the default configuration, or ``normal`` while
    ``useConfig(None)`` turned window-level glass off) on every access, so the
    widget follows the current theme / default configuration without being
    re-created.
    """

    #: ``BackdropConfig`` item used while no explicit brush was set.
    default_item: str = "bg"

    _background_style: "FrostStyle | None" = None

    @property
    def background_style(self) -> "FrostStyle":
        """Material painted by this widget (explicit brush or default item)."""
        style = self._background_style
        if style is None:
            style = backdrop.materialConfig.getItem(self.default_item)
        return style

    @background_style.setter
    def background_style(self, style: "FrostStyle | None") -> None:
        self._background_style = style

def qcolor(value: str | QColor, alpha: int | None = None) -> QColor:
    """Return a QColor from a CSS string or another QColor."""
    color = QColor(value) if not isinstance(value, QColor) else QColor(value)
    if alpha is not None:
        color.setAlpha(max(0, min(255, int(alpha))))
    return color


def opaque_tint(style: FrostStyle) -> QColor:
    """Return the flat colour painted while glass must not be shown.

    Energy-saving mode replaces the glass (focus loss, Windows *Transparency
    effects* off), so it can never inherit a translucent tint from the
    material.  It prefers the style's dedicated ``energy_tint`` and falls back
    to ``tint`` when that field is unset (see :attr:`FrostStyle.energy_color`).
    """
    color = qcolor(style.energy_color)
    if not color.isValid():
        color = qcolor(style.tint)
    color.setAlpha(255)
    return color


def mix(a: str | QColor, b: str | QColor, t: float) -> QColor:
    """Linear colour interpolation; ``t`` is clamped to 0..1."""
    t = max(0.0, min(1.0, float(t)))
    ca, cb = qcolor(a), qcolor(b)
    return QColor(
        int(round(ca.red() * (1 - t) + cb.red() * t)),
        int(round(ca.green() * (1 - t) + cb.green() * t)),
        int(round(ca.blue() * (1 - t) + cb.blue() * t)),
        int(round(ca.alpha() * (1 - t) + cb.alpha() * t)),
    )

def rounded_path(rect: QRectF, radius: float) -> QPainterPath:
    path = QPainterPath()
    radius = max(0.0, min(float(radius), min(rect.width(), rect.height()) / 2.0))
    path.addRoundedRect(rect, radius, radius)
    return path


def paint_frost_overlay(
    painter: QPainter,
    rect: QRectF,
    style: FrostStyle,
    *,
    radius: float | None = None,
    border: bool = True,
    vignette: int | None = None,
    sheen: bool = True,
    lip: bool = True,
    clip: bool = True,
    texture_offset: QPoint = QPoint(0, 0),
) -> None:
    """Paint tint, haze, grain, sheen and an optional border over a backdrop.

    The caller is responsible for drawing the blurred backdrop first.  This
    function only beautifies the *background*; widgets drawn later remain
    perfectly sharp.

    ``lip=False`` drops the 1px bright line on the top edge: it fakes a real
    glass-panel edge, so a surface that visually continues into another glass
    surface (an embedded sidebar, a pane that is covered by a neighbouring
    panel) should leave it out.
    """
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
    radius = style.radius if radius is None else radius
    vignette = style.vignette if vignette is None else int(vignette)
    path = rounded_path(rect, radius)
    if clip:
        painter.setClipPath(path)

    # Tint.  Saturation and brightness belong to the source image; opacity is
    # the strength of the coloured glass layer.
    tint = qcolor(style.tint)
    tint_alpha = int(round(255 * (style.opacity / 100.0)))
    tint.setAlpha(tint_alpha)
    painter.fillRect(rect, tint)

    # Frost is a soft, slightly milky veil which lowers backdrop contrast.
    if style.frost > 0:
        haze_color = mix(style.tint, "#F7F4EC", 0.24)
        haze = QLinearGradient(rect.topLeft(), rect.bottomRight())
        haze.setColorAt(0.0, qcolor(haze_color, int(style.frost * 0.90)))
        haze.setColorAt(0.55, qcolor(haze_color, int(style.frost * 0.48)))
        haze.setColorAt(1.0, qcolor(haze_color, int(style.frost * 0.22)))
        painter.fillRect(rect, haze)

    # Tileable procedural textures add the "frosted" tactile quality.
    if style.frost > 0:
        painter.save()
        painter.translate(texture_offset)
        painter.setOpacity(min(0.7, style.frost / 100.0 * 0.38))
        painter.fillRect(rect.translated(-texture_offset), QBrush(noise_texture("cloud")))
        painter.restore()
    if style.noise > 0:
        painter.save()
        painter.translate(texture_offset + QPoint(73, 41))
        painter.setOpacity(min(0.8, style.noise / 100.0 * 0.55))
        painter.fillRect(rect.translated(-texture_offset - QPoint(73, 41)),
                         QBrush(noise_texture("grain")))
        painter.restore()

    if sheen and style.sheen > 0:
        top = QLinearGradient(rect.topLeft(), QPointF(rect.left(), rect.top() + rect.height() * 0.48))
        top.setColorAt(0.0, QColor(255, 255, 255, int(style.sheen * 0.34)))
        top.setColorAt(0.5, QColor(255, 255, 255, int(style.sheen * 0.10)))
        top.setColorAt(1.0, QColor(255, 255, 255, 0))
        painter.fillRect(rect, top)
        if lip:
            # A brighter line on the top lip catches the eye like real glass.
            lip_gradient = QLinearGradient(rect.left(), 0, rect.right(), 0)
            lip_gradient.setColorAt(0.0, QColor(255, 255, 255, 0))
            lip_gradient.setColorAt(0.22, QColor(255, 255, 255, int(style.sheen * 0.7)))
            lip_gradient.setColorAt(0.78, QColor(255, 255, 255, int(style.sheen * 0.45)))
            lip_gradient.setColorAt(1.0, QColor(255, 255, 255, 0))
            painter.setPen(QPen(QBrush(lip_gradient), 1.0))
            painter.drawLine(QPointF(rect.left() + radius * 0.4, rect.top() + 0.5),
                             QPointF(rect.right() - radius * 0.4, rect.top() + 0.5))

    if vignette:
        painter.setClipPath(path)
        radial = QRadialGradient(rect.center(), max(rect.width(), rect.height()) * 0.72)
        radial.setColorAt(0.35, QColor(0, 0, 0, 0))
        radial.setColorAt(0.78, QColor(0, 0, 0, int(vignette * 0.55)))
        radial.setColorAt(1.0, QColor(0, 0, 0, int(vignette * 1.25)))
        painter.fillRect(rect, radial)

    if border and style.border > 0:
        painter.setClipping(False)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        edge = QLinearGradient(rect.topLeft(), rect.bottomRight())
        edge.setColorAt(0.0, QColor(255, 255, 255, int(style.border * 1.55)))
        edge.setColorAt(0.45, QColor(255, 255, 255, int(style.border * 0.55)))
        edge.setColorAt(1.0, QColor(255, 255, 255, int(style.border * 0.95)))
        painter.setPen(QPen(QBrush(edge), 1.0))
        painter.drawPath(rounded_path(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius))

    painter.restore()


class BlurSource(Protocol):
    def render_source_image(self) -> QImage: ...
    def source_revision(self) -> int: ...


class _BlurredUnderlay:
    """Render and blur the widget content behind one glass surface.

    The helper is shared by the in-app glass widgets.  It maps the surface's
    rectangle into a *source* widget, renders that source (`QWidget.grab`, or
    ``render_source_image`` when the source implements :class:`BlurSource`) and
    returns the blurred crop plus its paint position.

    Results are cached by source revision, surface geometry and the source-image
    controls (``blur`` / ``brightness`` / ``saturation``), so ordinary repaints
    (hover, animation, focus change) do not re-grab or re-blur anything.  A
    plain ``QWidget`` source has no revision; call :meth:`invalidate` (exposed as
    ``invalidateBlur()`` on the widgets) when its content changes, or implement
    ``source_revision()`` to let the cache invalidate itself.
    """

    def __init__(self, owner: QWidget) -> None:
        self._owner = owner
        self._source: QWidget | None = None
        self._key: tuple | None = None
        self._image: QImage | None = None
        self._position = QPointF(0.0, 0.0)
        self._manual_revision = 0

    # -- source ------------------------------------------------------------
    def source(self) -> "QWidget | None":
        return self._source

    def set_source(self, source: "QWidget | None") -> None:
        if source is self._source:
            return
        if source is not None and not isinstance(source, QWidget):
            raise TypeError("blur source must be QWidget")
        if (source is not None
                and not callable(getattr(source, "render_source_image", None))
                and (source is self._owner or source.isAncestorOf(self._owner))):
                raise ValueError(
                    "The blur source cannot be the glass panel itself or one of its ancestor controls:"
                    "Grabbing an ancestor will also draw the glass panel itself into the background, please use a sibling control behind it instead, or have the source implement render_source_image()"
                )
        self._source = source
        self.invalidate()

    def invalidate(self) -> None:
        self._key = None
        self._image = None
        self._position = QPointF(0.0, 0.0)
        self._manual_revision += 1

    # -- rendering ---------------------------------------------------------
    def image_for(self, style: FrostStyle) -> "tuple[QImage, QPointF] | None":
        """Return ``(blurred_image, top_left)`` in the owner's coordinates."""
        source = self._source
        owner = self._owner
        if source is None or not shiboken6.isValid(source):
            return None

        try:
            offset = source.mapFromGlobal(owner.mapToGlobal(QPoint(0, 0)))
            source_dpr = max(1.0, float(source.devicePixelRatioF()))
        except RuntimeError:
            return None

        revision_fn = getattr(source, "source_revision", None)
        revision = (int(revision_fn()) if callable(revision_fn)
                    else self._manual_revision)
        blur = int(style.blur)
        brightness = int(style.brightness)
        saturation = int(style.saturation)
        key = (
            id(source), revision,
            offset.x(), offset.y(), owner.width(), owner.height(), source_dpr,
            blur, brightness, saturation, source.width(), source.height(),
        )
        if key == self._key:
            if self._image is None:
                return None
            return self._image, QPointF(self._position)
        self._key = key
        self._image = None

        render = getattr(source, "render_source_image", None)
        if callable(render):
            image = render()
        else:
            if source is owner or source.isAncestorOf(owner):
                raise ValueError(
                    "The blur source cannot be the glass panel itself or one of its ancestor controls:"
                    "Grabbing an ancestor will also draw the glass panel itself into the background, please use a sibling control behind it instead, or have the source implement render_source_image()"
                )
            image = source.grab().toImage()
        if image is None or image.isNull():
            return None

        image_dpr = float(image.devicePixelRatio() or 0.0)
        if image_dpr <= 0.0:
            image_dpr = source_dpr
        logical_size = QSizeF(image.width() / image_dpr,
                              image.height() / image_dpr)

        # Padding lets the blur kernel see real pixels across the surface edge.
        pad = max(10, blur * 2 + 10)
        region = QRectF(
            offset.x() - pad, offset.y() - pad,
            owner.width() + pad * 2, owner.height() + pad * 2,
        ).intersected(QRectF(0.0, 0.0, logical_size.width(),
                             logical_size.height()))
        if region.isEmpty():
            return None

        pixel_rect = QRect(
            int(round(region.x() * image_dpr)),
            int(round(region.y() * image_dpr)),
            max(1, int(round(region.width() * image_dpr))),
            max(1, int(round(region.height() * image_dpr))),
        ).intersected(image.rect())
        if pixel_rect.isEmpty():
            return None

        blurred = blur_qimage(
            image.copy(pixel_rect),
            max(0.0, float(blur) * image_dpr),
            brightness,
            saturation,
        )
        blurred.setDevicePixelRatio(image_dpr)
        self._image = blurred
        self._position = QPointF(
            pixel_rect.x() / image_dpr - offset.x(),
            pixel_rect.y() / image_dpr - offset.y(),
        )
        return blurred, QPointF(self._position)


class BlurredGlassPanel(QWidget):
    """A glass pane that blurs the content of a sibling/parent source widget.

    The source widget implements ``render_source_image()`` and
    ``source_revision()``.  Everything painted on the pane (labels, buttons,
    etc.) stays crisp; only the captured scene underneath is blurred.
    """

    def __init__(self, source_widget: BlurSource, style: FrostStyle,
                 parent: QWidget | None = None):
        super().__init__(parent or source_widget)  # type: ignore[arg-type]
        self.source_widget = source_widget
        self.style = style
        self._revision = -1
        self._blurred: QImage | None = None
        self._blurred_pos = QPointF(0, 0)
        self._build_key: tuple | None = None
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAutoFillBackground(False)
        self.setMouseTracking(False)
        self._transparency = shared_transparency_watcher()
        self._transparency.transparencyChanged.connect(self._on_transparency_changed)

    # -- public ------------------------------------------------------------
    def set_style(self, style: FrostStyle) -> None:
        self.style = style
        self.update()

    def refresh_style(self) -> None:
        self.update()

    def invalidate(self) -> None:
        self._build_key = None
        self.update()

    def _on_transparency_changed(self, _enabled: bool) -> None:
        self.update()

    # -- backdrop ----------------------------------------------------------
    def _source_dpr(self) -> float:
        try:
            return max(1.0, float(self.source_widget.devicePixelRatioF()))
        except Exception:
            return 1.0

    def _build_backdrop(self) -> None:
        source_image = self.source_widget.render_source_image()
        revision = self.source_widget.source_revision()
        dpr = max(1.0, float(source_image.devicePixelRatio() or self._source_dpr()))
        style = self.style

        # Include the pane's position: moving it over a different part of the
        # source must sample different pixels.
        offset = self.mapTo(self.source_widget, QPoint(0, 0))
        key = (revision, offset.x(), offset.y(), self.width(), self.height(), dpr,
               style.blur, style.saturation, style.brightness)
        if key == self._build_key and self._blurred is not None:
            return
        self._build_key = key

        if source_image.isNull():
            self._blurred = None
            return

        # Include padding so the blur kernel sees real neighbouring pixels.
        pad = int(max(10, style.blur * 2 + 10))
        logical = QRect(offset.x() - pad, offset.y() - pad,
                        self.width() + pad * 2, self.height() + pad * 2)
        source_logical = self.source_widget.rect()
        clipped = logical.intersected(source_logical)
        if clipped.isEmpty():
            self._blurred = None
            return

        pixel_rect = QRect(
            int(round(clipped.x() * dpr)),
            int(round(clipped.y() * dpr)),
            max(1, int(round(clipped.width() * dpr))),
            max(1, int(round(clipped.height() * dpr))),
        )
        pixel_rect = pixel_rect.intersected(source_image.rect())
        if pixel_rect.isEmpty():
            self._blurred = None
            return

        cropped = source_image.copy(pixel_rect)
        physical_radius = style.blur * dpr
        blurred = blur_qimage(cropped, physical_radius, style.brightness, style.saturation)
        blurred.setDevicePixelRatio(dpr)
        self._blurred = blurred
        self._blurred_pos = QPointF(
            pixel_rect.x() / dpr - offset.x(),
            pixel_rect.y() / dpr - offset.y(),
        )

    # -- painting ----------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802 (Qt naming)
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing |
                               QPainter.RenderHint.SmoothPixmapTransform)
        radius = self.style.radius
        rect = QRectF(self.rect())
        path = rounded_path(rect, radius)
        if not self._transparency.enabled:
            # System glass is disabled (transparency effects off or Energy
            # Saver active): no glass, no blur.  Keep the pane opaque with the
            # material's energy colour so it still reads as a panel.
            painter.setClipPath(path)
            painter.fillRect(rect, opaque_tint(self.style))
            painter.end()
            return

        self._build_backdrop()

        painter.save()
        painter.setClipPath(path)
        if self._blurred is not None:
            painter.drawImage(self._blurred_pos, self._blurred)
        painter.restore()

        paint_frost_overlay(painter, rect, self.style, radius=radius, vignette=6)
        painter.end()

class GlassBackdrop(_FrostStyleMixin, QWidget):
    """Frosted glass layer that can sit inside any host window.

    The backdrop is a plain child widget: it paints the blurred wallpaper /
    live desktop and hosts the energy-saving cross-fade.  Put it at the bottom
    of a window (QMainWindow's central widget, a dialog's only child, ...) and
    add the real content to :attr:`content_layout`, which is painted on top of
    the glass.

    ``host`` is the top-level window that owns everything window-level: drag
    and double-click gestures are forwarded to it, capture exclusion applies to
    its native handle, and activation events drive the automatic focus-loss
    energy saving.  Keep the backdrop at the same client-area geometry as the
    host (as all hosts below do) so the transition snapshots stay aligned.

    Windows' *Transparency effects* switch and Energy Saver state are followed
    live.  While either constraint is active, the backdrop is forced into the
    opaque energy-saving configuration no matter what :attr:`energy` or
    ``GlassRuntimeSettings.energy_saving`` say.

    Background sources are created lazily: wallpaper mode never captures the
    screen, and screen mode never loads the wallpaper.
    """

    #: ``BackdropConfig`` item painted as the whole-window backdrop.
    default_item: str = "bg"

    def __init__(self, host: QWidget, parent: QWidget | None = None) -> None:
        super().__init__(parent if parent is not None else host)
        self._host = host
        self.config = RUNTIME.copy()
        self._drag_offset = None
        self._capture_excluded = False
        self._live_capture_active = False
        self._shutdown_done = False
        self._watched_window: QWidget | None = None
        self._transparency_watcher: TransparencyEffectsWatcher | None = None
        self.desktop: DesktopSource | None = None
        self.wallpaper: WallpaperSource | None = None
        self.source: DesktopSource | WallpaperSource | None = None
        self._gpu_surface: GpuSurface | None = None

        # The real UI of the host window is mounted here, on top of the glass.
        self.content_layout = QVBoxLayout(self)
        self.content_layout.setContentsMargins(0, 0, 0, 0)
        self.content_layout.setSpacing(0)

        # The backdrop paints the glass itself; the host window stays empty.
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAutoFillBackground(False)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)

        # The removed runtime knobs are fixed to their documented defaults:
        # 250 ms transitions and automatic energy saving on focus loss.
        self.energy = EnergyModeController(
            self._host,
            self._render_background,
            duration_ms=250,
            auto_on_focus_loss=True,
        )
        self.energy.energyChanged.connect(self._on_energy_changed)
        self.energy.transitionFinished.connect(self._on_energy_finished)
        self.energy.set_explicit(self.config.energy_saving)

        # System constraints outrank every application setting: while Windows
        # transparency is off or Energy Saver is active, only the opaque energy
        # mode may be painted.
        self._sync_system_transparency()

        # A child never receives its host's move/hide events, so watch them.
        self._host.installEventFilter(self)
        self._sync_window_watch()
        self._sync_gpu_surface()
        self._sync_background_source()

    # -- public API -------------------------------------------------------
    def setBrush(self, style: FrostStyle) -> None:
        """Set the frosted material used by this backdrop.

        The style carries both colours: ``tint`` for the glass and
        ``energy_tint`` for the opaque energy-saving fallback (unset =
        follow ``tint``), so both backgrounds follow the brush.
        """
        if not isinstance(style, FrostStyle):
            raise TypeError("setBrush needs FrostStyle instance")
        self.background_style = style
        self.update()

    @property
    def system_transparency_enabled(self) -> bool:
        """Whether Windows currently allows glass.

        ``True`` only when transparency effects are on and Energy Saver is not
        active.  The property is always ``True`` on non-Windows platforms.
        """
        watcher = self._transparency_watcher
        return True if watcher is None else watcher.enabled

    def setConfig(self, *args, **kwargs) -> None:
        """Update this backdrop's runtime settings.

        Keyword names match :class:`GlassRuntimeSettings`; omitted fields keep
        their current values.  Positional arguments may be either one
        ``GlassRuntimeSettings`` instance or values in field order::

            backdrop.setConfig(fps=30, background_mode="screen")
            backdrop.setConfig(GlassRuntimeSettings(energy_saving=True))
            backdrop.setConfig("screen", 30)     # background_mode, fps
        """
        unknown = set(kwargs) - set(_CONFIG_FIELDS)
        if unknown:
            raise TypeError("Unknown config " + ", ".join(sorted(unknown)))

        if len(args) == 1 and isinstance(args[0], GlassRuntimeSettings):
            config = args[0].copy()
        else:
            if len(args) > len(_CONFIG_FIELDS):
                raise TypeError(f"setConfig accepts up to {len(_CONFIG_FIELDS)} positional arguments")
            config = replace(self.config, **dict(zip(_CONFIG_FIELDS, args)))
        config = replace(config, **kwargs)
        self._apply_config(config)

    def shutdown(self) -> None:
        """Stop background work and release the capture exclusion.

        Idempotent, and safe to call on a wrapper whose C++ object has already
        been destroyed (for example when the host window was torn down by Qt
        before the Python attribute was released).
        """
        if self._shutdown_done or not shiboken6.isValid(self):
            return
        self._shutdown_done = True
        watcher = self._transparency_watcher
        self._transparency_watcher = None
        if watcher is not None:
            try:
                watcher.transparencyChanged.disconnect(
                    self._on_system_transparency_changed
                )
            except (RuntimeError, TypeError):
                pass
        try:
            self._set_capture_excluded(False)
            self._live_capture_active = False
            if self.desktop is not None:
                self.desktop.set_dynamic(False)
                self.desktop.set_paused(True)
            if self.wallpaper is not None:
                self.wallpaper.stop()
        except RuntimeError:
            # Some child object was already deleted; nothing left to release.
            pass
        try:
            if shiboken6.isValid(self._host):
                self._host.removeEventFilter(self)
        except RuntimeError:
            pass
        watched = self._watched_window
        self._watched_window = None
        try:
            if (watched is not None and watched is not self._host
                    and shiboken6.isValid(watched)):
                watched.removeEventFilter(self)
        except RuntimeError:
            pass

    # -- host plumbing -----------------------------------------------------
    def _global_rect(self) -> QRect:
        """Backdrop rect in global (screen) coordinates."""
        return QRect(self.mapToGlobal(QPoint(0, 0)), self.size())

    def _sync_window_watch(self) -> None:
        """Also watch the real top-level window when the host is embedded.

        Glass sampling depends on the window's global position.  When the host
        is a child widget it never receives its top-level window's Move events,
        so the event filter is attached to ``host.window()`` as well.
        """
        try:
            window = self._host.window()
        except RuntimeError:
            return
        if window is self._watched_window:
            return
        if self._watched_window is not None:
            try:
                self._watched_window.removeEventFilter(self)
            except RuntimeError:
                pass
        self._watched_window = window
        if window is not None and window is not self._host:
            window.installEventFilter(self)

    def _sync_system_transparency(self) -> None:
        """Bind the system glass constraint watcher for this backdrop."""
        if self._transparency_watcher is None:
            watcher = shared_transparency_watcher()
            self._transparency_watcher = watcher
            watcher.transparencyChanged.connect(
                self._on_system_transparency_changed
            )
        self._on_system_transparency_changed(self._transparency_watcher.enabled)

    def _on_system_transparency_changed(self, enabled: bool) -> None:
        # System state is authoritative: when glass is not allowed no glass may
        # be painted, regardless of explicit or focus-driven energy settings.
        self.energy.set_forced(not enabled)

    def _apply_config(self, config: GlassRuntimeSettings) -> None:
        previous = self.config
        self.config = config

        if config.background_mode != previous.background_mode:
            # Re-select wallpaper/desktop and redo capture region + policy.
            self._sync_background_source()
        elif config.fps != previous.fps and self.desktop is not None:
            self.desktop.set_fps(config.fps)

        if config.energy_saving != previous.energy_saving:
            self.energy.set_explicit(config.energy_saving)
        if config.gpu != previous.gpu:
            self._sync_gpu_surface()

        self._update_capture_policy()
        self.update()

    # -- background source -----------------------------------------------
    def _on_source_updated(self) -> None:
        """Repaint when the active background source produced a new frame."""
        self.update()

    def _release_desktop(self) -> None:
        """Stop and discard the live desktop source, if one exists."""
        desktop, self.desktop = self.desktop, None
        if desktop is None:
            return
        try:
            desktop.set_dynamic(False)
            desktop.set_paused(True)
            desktop.updated.disconnect(self._on_source_updated)
        except (RuntimeError, TypeError):
            pass
        try:
            self._set_capture_excluded(False)
        except RuntimeError:
            self._capture_excluded = False
        self._live_capture_active = False
        desktop.deleteLater()

    def _release_wallpaper(self) -> None:
        """Stop and discard the static wallpaper source, if one exists."""
        wallpaper, self.wallpaper = self.wallpaper, None
        if wallpaper is None:
            return
        try:
            wallpaper.stop()
            wallpaper.updated.disconnect(self._on_source_updated)
        except (RuntimeError, TypeError):
            pass
        wallpaper.deleteLater()

    def _sync_background_source(self) -> None:
        if self.config.wallpaper:
            self._release_desktop()
            if self.wallpaper is None:
                # The watcher is started by showEvent once the host is visible.
                self.wallpaper = WallpaperSource(watch=False)
                self.wallpaper.updated.connect(self._on_source_updated)
            self.source = self.wallpaper
            self.wallpaper.reload()
            if self._host.isVisible():
                self.wallpaper.start_watch()
        else:
            self._release_wallpaper()
            if self.desktop is None:
                # Exclude the window before the first capture so the initial
                # frame cannot contain the glass itself.
                if self._host.isVisible():
                    self._set_capture_excluded(True)
                self.desktop = DesktopSource.capture(
                    dynamic=True, fps=self.config.fps
                )
                self.desktop.updated.connect(self._on_source_updated)
            self.source = self.desktop
            self.desktop.set_dynamic(True)
            self.desktop.set_fps(self.config.fps)
            self._sync_capture_region()
        self._update_capture_policy()
        self.update()

    def _sync_capture_region(self) -> None:
        if self.config.screen_tracking and self.desktop is not None:
            self.desktop.set_capture_region(self._capture_global_rect(), CAPTURE_SCALE)

    def _capture_global_rect(self) -> QRect:
        """Screen region sampled by the glass.

        Normally this is the backdrop rectangle.  When the host is embedded in
        another window, title bars and similar chrome above the backdrop sample
        the same material, so the region is expanded to cover the whole
        top-level window; otherwise those pixels cannot be captured.
        """
        rect = self._global_rect()
        try:
            window = self._host.window()
        except RuntimeError:
            return rect
        if window is None or window is self._host:
            return rect
        try:
            window_rect = QRect(window.mapToGlobal(QPoint(0, 0)), window.size())
        except RuntimeError:
            return rect
        return rect.united(window_rect)

    # -- GPU surface ------------------------------------------------------
    def _sync_gpu_surface(self) -> None:
        """Create or remove the optional GPU paint surface."""
        surface = self._gpu_surface
        if self.config.gpu:
            if surface is None or not shiboken6.isValid(surface):
                try:
                    surface = GpuSurface(self, self._paint_gpu)
                    surface.setGeometry(self.rect())
                    surface.lower()
                    if self.isVisible():
                        surface.show()
                    self._gpu_surface = surface
                except Exception:
                    # OpenGL may be unavailable; the CPU paint path remains.
                    self._gpu_surface = None
                    surface = None
            else:
                surface.setGeometry(self.rect())
                surface.lower()
                if self.isVisible():
                    surface.show()
        elif surface is not None:
            self._gpu_surface = None
            try:
                surface.hide()
                surface.deleteLater()
            except RuntimeError:
                pass
        self.update()

    def _sync_gpu_geometry(self) -> None:
        """Keep the GPU surface aligned with the backdrop rectangle."""
        surface = self._gpu_surface
        if surface is not None and shiboken6.isValid(surface):
            surface.setGeometry(self.rect())
            surface.lower()

    def update(self, *args):
        """Repaint the backdrop and the optional GPU surface."""
        surface = getattr(self, "_gpu_surface", None)
        if surface is not None:
            try:
                if shiboken6.isValid(surface):
                    surface.update()
            except RuntimeError:
                pass
        if args:
            return super().update(*args)
        return super().update()

    def _paint_gpu(self, painter: QPainter) -> None:
        """Render the same glass scene through the GPU paint engine."""
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        if self.energy.paint(painter):
            return
        self._paint_glass(painter)

    # -- energy mode -----------------------------------------------------
    def _on_energy_changed(self, _active: bool) -> None:
        self._update_capture_policy()
        self.update()

    def _on_energy_finished(self, _active: bool) -> None:
        self._update_capture_policy()
        self.update()

    def _update_capture_policy(self) -> None:
        if self.desktop is None or not self._host.isVisible():
            return
        # Capture compatibility is intentionally fixed to the default: the
        # window is excluded from capture whenever live sampling is active.
        live = bool(self.config.screen_tracking and not self.energy.active)
        was_live = self._live_capture_active
        if live and not self._set_capture_excluded(True):
            live = False
        if (was_live and not live and not self.energy.active
                and not self.config.wallpaper):
            self.desktop.refresh_full()
        if not live:
            self._set_capture_excluded(False)
        self._live_capture_active = live
        self.desktop.set_paused(not live)

    def _set_capture_excluded(self, enabled: bool) -> bool:
        enabled = bool(enabled)
        if enabled == self._capture_excluded:
            return True
        # Capture exclusion applies to the native top-level window only.
        hwnd = int(self._host.winId())
        if enabled:
            self._capture_excluded = exclude_window_from_capture(hwnd, True)
        else:
            if self._capture_excluded:
                exclude_window_from_capture(hwnd, False)
            self._capture_excluded = False
        return True if not enabled else self._capture_excluded

    def _release_capture(self) -> None:
        self._set_capture_excluded(False)
        self._live_capture_active = False
        if self.desktop is not None:
            self.desktop.set_paused(True)

    # -- host events -------------------------------------------------------
    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        event_type = event.type()
        if obj is self._host:
            if event_type in (QEvent.Type.Move, QEvent.Type.Resize):
                self._sync_capture_region()
                self.update()
            elif event_type == QEvent.Type.ParentChange:
                self._sync_window_watch()
            elif event_type == QEvent.Type.Hide:
                self._release_capture()
            elif event_type == QEvent.Type.Close:
                # Pause immediately, but defer the full teardown: it removes
                # this very event filter, which is not safe to do while Qt is
                # iterating its filter list for the event being dispatched.
                # Host closeEvent() normally performs the shutdown first, in
                # which case the deferred call is a no-op.
                self._release_capture()
                QTimer.singleShot(0, self._deferred_shutdown)
        elif obj is self._watched_window:
            # Embedded host: top-level moves/resizes also invalidate sampling.
            if event_type in (QEvent.Type.Move, QEvent.Type.Resize):
                self._sync_capture_region()
                self.update()
        return super().eventFilter(obj, event)

    def _deferred_shutdown(self) -> None:
        if not shiboken6.isValid(self):
            return
        # close() followed by show() before the timer fires: keep the glass
        # alive for the re-shown window.
        if shiboken6.isValid(self._host) and self._host.isVisible():
            return
        self.shutdown()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        # close() only hides a window; re-arm so the next close tears down
        # again and restart the wallpaper watcher stopped by shutdown().
        self._shutdown_done = False
        self._sync_window_watch()
        self._sync_system_transparency()
        self._sync_background_source()
        if self.config.wallpaper and self.wallpaper is not None:
            self.wallpaper.start_watch()
        self._sync_gpu_surface()
        self._update_capture_policy()

    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        self._sync_capture_region()
        self._sync_gpu_geometry()
        self.update()

    # -- painting --------------------------------------------------------
    def _render_background(self, energy: bool) -> QPixmap:
        pixmap = QPixmap(self.size())
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if energy:
            self._paint_energy(painter)
        else:
            self._paint_normal(painter)
        painter.end()
        return pixmap

    def _paint_energy(self, painter: QPainter) -> None:
        # Energy-saving mode is a flat, fully opaque fill; the colour is the
        # brush's energy tint (``tint`` when ``energy_tint`` is unset).  It
        # must stay opaque even for a translucent glass tint: this mode
        # replaces glass whenever glass may not be shown.
        painter.fillRect(self.rect(), opaque_tint(self.background_style))
        painter.setPen(QPen(QColor(255, 255, 255, 26), 1))
        painter.drawRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5))

    def paint_material(self, painter: QPainter, target_rect: QRectF,
                       global_rect: QRect, style: FrostStyle | None = None,
                       *, clip: bool = True, lip: bool = True) -> None:
        """Paint the frosted material for ``global_rect`` into ``target_rect``.

        ``target_rect`` is in the painter's coordinate system while
        ``global_rect`` is the matching screen rectangle used to sample the
        source image.  Sibling widgets that need their own brush (for example
        a custom title bar) call this to stay pixel-continuous with the backdrop
        behind them.

        ``clip=False`` keeps the painter's current clip path instead of
        replacing it with ``target_rect``: widgets that draw a material inside
        an already clipped shape (rounded corners, holes) need this, otherwise
        the frost overlay would repaint the clipped-away area.

        ``lip=False`` skips the 1px top-edge highlight, for surfaces whose top
        edge is not a real panel edge (see :func:`paint_frost_overlay`).
        """
        style = self.background_style if style is None else style
        if self.energy.active:
            # A surface that ignores the energy flag still must not leak glass
            # while energy-saving mode (or a disabled system transparency
            # switch) is in effect.
            painter.fillRect(target_rect, opaque_tint(style))
            return
        image, target = self.source.processed_region(
            global_rect,
            style.blur,
            style.brightness,
            style.saturation,
        )
        if image is None or image.isNull():
            # The sample region is outside the captured image (window dragged
            # off-screen): fall back to the source's average colour so the tint
            # still matches the wallpaper.
            painter.fillRect(target_rect, self.source.average_color())
        else:
            offset = target.topLeft() - QPointF(global_rect.topLeft())
            painter.drawImage(
                QRectF(target_rect.x() + offset.x(), target_rect.y() + offset.y(),
                       target.width(), target.height()),
                image,
            )

        paint_frost_overlay(
            painter,
            target_rect,
            style,
            radius=0,
            border=False,
            clip=clip,
            lip=lip,
        )

    def _paint_normal(self, painter: QPainter) -> None:
        self.paint_material(painter, QRectF(self.rect()), self._global_rect(),
                            self.background_style)
        painter.setPen(QPen(QColor(255, 255, 255, 26), 1))
        painter.drawRect(QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5))

    def _paint_glass(self, painter: QPainter) -> None:
        if self.energy.active:
            self._paint_energy(painter)
        else:
            self._paint_normal(painter)

    def paintEvent(self, event) -> None:  # noqa: N802
        surface = self._gpu_surface
        if surface is not None and shiboken6.isValid(surface):
            # The GPU surface paints the glass background above this widget.
            return
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        # Start from a clean translucent canvas so semi-transparent overlay
        # frames do not accumulate.
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
        painter.fillRect(self.rect(), Qt.GlobalColor.transparent)
        painter.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        if self.energy.paint(painter):
            painter.end()
            return
        self._paint_glass(painter)
        painter.end()

    # -- window gestures (forwarded to the host) ---------------------------
    def _host_is_window(self) -> bool:
        """Only a top-level host window responds to window-level gestures.

        When the backdrop is embedded in another window (the host is a
        reparented child widget), dragging would move the host widget out of
        its layout and double-clicking would close that child instead of the
        outer window, so these gestures must be disabled.
        """
        host = self._host
        return host is not None and host.isWindow()

    def mousePressEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._host_is_window():
            self._drag_offset = (
                event.globalPosition().toPoint() - self._host.frameGeometry().topLeft()
            )
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        if (self._drag_offset is not None and self._host_is_window()
                and event.buttons() & Qt.MouseButton.LeftButton):
            self._host.move(event.globalPosition().toPoint() - self._drag_offset)
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: N802
        self._drag_offset = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton and self._host_is_window():
            self._host.close()
            return
        super().mouseDoubleClickEvent(event)


# ===========================================================================
# Glass panel (frost card inside a glass window)
# ===========================================================================


class GlassPanel(_FrostStyleMixin, QWidget):
    """Rounded frost card painted on top of a glass window.

    Unlike :class:`GlassBackdrop` it captures nothing by default: it simply
    layers a :class:`FrostStyle` material over whatever is already behind it,
    so it can be used as a header bar, sidebar card or floating badge.  Put the
    panel's widgets into :attr:`content_layout`; they stay sharp on top of the
    frost.

    In-app glass blur needs the content underneath, so pass ``blur_source`` (or
    call :meth:`setBlurSource`) with the widget that paints the background
    behind the panel.  The panel renders that source, blurs it with the
    material's ``blur`` / ``brightness`` / ``saturation`` and paints it under
    the frost.  Without a source those three fields are inert (there is nothing
    to sample), which also keeps the panel cheap for plain tinted cards.

    The source may implement :class:`BlurSource` (``render_source_image`` /
    ``source_revision``); a plain ``QWidget`` is grabbed instead.  A plain
    source must not be the panel itself or one of its ancestors (the grab would
    contain the panel, producing a recursive paint); call :meth:`invalidateBlur`
    when its content changes, since it has no revision to invalidate the cache.
    """

    #: ``BackdropConfig`` item painted by the panel.
    default_item: str = "bg"

    def __init__(self, layout, parent: QWidget | None = None, *,
                 style: FrostStyle | None = None,
                 blur_source: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setLayout(layout)
        self.setAutoFillBackground(False)
        # Keep the panel compact in a vertical layout: height follows content.
        self.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.content_layout = layout
        self._underlay = _BlurredUnderlay(self)
        self._transparency = shared_transparency_watcher()
        self._transparency.transparencyChanged.connect(self._on_transparency_changed)
        if style is not None:
            self.setBrush(style)
        if blur_source is not None:
            self.setBlurSource(blur_source)

    def _on_transparency_changed(self, _enabled: bool) -> None:
        self.update()

    def setBrush(self, style: FrostStyle) -> None:
        """Set the material painted by this panel."""
        if not isinstance(style, FrostStyle):
            raise TypeError("setBrush needs FrostStyle instance")
        self.background_style = style
        self.update()

    # -- in-app blur ------------------------------------------------------
    def setBlurSource(self, source: "QWidget | None") -> None:
        """Blur the content rendered by ``source`` behind this panel.

        ``None`` removes the underlay and returns to a plain painted material
        (``blur`` / ``brightness`` / ``saturation`` then have no effect).
        """
        self._underlay.set_source(source)
        self.update()

    def blurSource(self) -> "QWidget | None":
        """Widget whose rendered content is blurred behind the panel."""
        return self._underlay.source()

    def invalidateBlur(self) -> None:
        """Drop the cached blurred underlay (e.g. its source just repainted)."""
        self._underlay.invalidate()
        self.update()

    # -- painting ---------------------------------------------------------
    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        style = self.background_style
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = rounded_path(rect, style.radius)
        if not self._transparency.enabled:
            # No glass while system transparency is disabled or Energy Saver
            # is active.
            painter.setClipPath(path)
            painter.fillRect(rect, opaque_tint(style))
            painter.end()
            return

        # The source-image controls only mean something when we have content
        # to sample; otherwise keep the plain material path (no grab, no blur).
        if (self._underlay.source() is not None
                and (style.blur > 0 or style.brightness != 100
                     or style.saturation != 100)):
            underlay = self._underlay.image_for(style)
            if underlay is not None:
                image, position = underlay
                painter.save()
                painter.setClipPath(path)
                painter.drawImage(position, image)
                painter.restore()

        paint_frost_overlay(
            painter,
            rect,
            style,
            radius=style.radius,
            border=True,
        )
        painter.end()


# ===========================================================================
# Host windows
# ===========================================================================


class _GlassHostMixin:
    """Window-level plumbing shared by all glass host classes."""

    backdrop: GlassBackdrop

    def _attach_backdrop(self) -> GlassBackdrop:
        # The window itself must be translucent; otherwise the glass would be
        # composited over an opaque client area instead of over the desktop.
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_NoSystemBackground, True)
        self.setAutoFillBackground(False)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.backdrop = GlassBackdrop(self)
        return self.backdrop

    # -- public API -------------------------------------------------------
    @property
    def content_layout(self) -> QVBoxLayout:
        """Layout of the backdrop; add application widgets here."""
        return self.backdrop.content_layout

    def setBrush(self, style: FrostStyle) -> None:
        """Forward to :meth:`GlassBackdrop.setBrush`."""
        self.backdrop.setBrush(style)

    def setConfig(self, *args, **kwargs) -> None:
        """Forward to :meth:`GlassBackdrop.setConfig`."""
        self.backdrop.setConfig(*args, **kwargs)

    # -- events -----------------------------------------------------------
    def keyPressEvent(self, event) -> None:  # noqa: N802
        # Only close on ESC when this is a top-level window.  When the host is
        # embedded as a child widget, key presses bubble here from the focused
        # control; closing a child merely hides it with no way to restore it.
        if event.key() == Qt.Key.Key_Escape and self.isWindow():
            self.close()
            return
        super().keyPressEvent(event)

    def closeEvent(self, event) -> None:  # noqa: N802
        backdrop = getattr(self, 'backdrop', None)
        if backdrop is not None and shiboken6.isValid(backdrop):
            backdrop.shutdown()
        super().closeEvent(event)


class GlassWindowBase(_GlassHostMixin, QWidget):
    """Plain top-level QWidget whose client area is the glass backdrop."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._attach_backdrop())

    def setLayout(self, layout) -> None:  # noqa: N802
        """Mount an application layout on the glass content area.

        The host window already owns the backdrop layout, so Qt would reject a
        second ``setLayout()``.  Forward the layout to the backdrop instead.
        """
        if layout is None or layout is QWidget.layout(self):
            return
        self.content_layout.addLayout(layout)


class GlassMainWindow(_GlassHostMixin, QMainWindow):
    """QMainWindow whose whole client area is covered by the glass backdrop.

    The backdrop is a plain child widget that fills the client area and is
    stacked below the menu bar, status bar and central widget, so all of them
    can be transparent and share the same glass material.  (QMainWindow's own
    central widget cannot be used for the backdrop: it would exclude the menu
    bar and status bar from the glass area.)  Application content stays a
    normal central widget; ``setCentralWidget()`` keeps standard behaviour.
    """

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        backdrop = self._attach_backdrop()
        backdrop.setGeometry(self.rect())
        backdrop.lower()

    # -- layout -----------------------------------------------------------
    def resizeEvent(self, event) -> None:  # noqa: N802
        super().resizeEvent(event)
        backdrop = getattr(self, 'backdrop', None)
        if backdrop is not None and shiboken6.isValid(backdrop):
            backdrop.setGeometry(self.rect())
