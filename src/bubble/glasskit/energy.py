"""Standard <-> energy-saving mode switching for glass windows.

The controller owns:

* explicit energy-saving state and optional automatic switching on focus loss
* a forced energy-saving state for hard system constraints (Windows
  *Transparency effects* off, where glass must never be painted)
* a 0.25s cross-fade between the standard and energy backgrounds
* the paint hook for that transition

The host supplies a ``render_background(energy: bool) -> QPixmap`` callback and
reacts to ``energyChanged`` / ``transitionFinished`` to pause its desktop
source, hide/show a GPU surface, or update its controls.
"""

from __future__ import annotations

from typing import Callable

from PySide6.QtCore import (
    QEasingCurve,
    QEvent,
    QObject,
    QTimer,
    Qt,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import QPainter, QPixmap
from PySide6.QtWidgets import QWidget


class EnergyModeController(QObject):
    """Drive standard/energy mode with an animated cross-fade."""

    energyChanged = Signal(bool)
    transitionFinished = Signal(bool)

    def __init__(self, window: QWidget,
                 render_background: Callable[[bool], QPixmap],
                 *, duration_ms: int = 250,
                 auto_on_focus_loss: bool = True,
                 parent: QObject | None = None):
        super().__init__(parent if parent is not None else window)
        self._window = window
        self._render_background = render_background
        self._duration_ms = max(0, int(duration_ms))
        self._auto = bool(auto_on_focus_loss)
        self._explicit = False
        self._forced = False
        self._energy_active = False
        self._transition_active = False
        self._transition_t = 0.0
        self._transition_from: QPixmap | None = None
        self._transition_to: QPixmap | None = None
        #: ``detach()`` 之后不再响应宿主窗口事件（背板已被停用 / 销毁）。
        self._detached = False

        self._anim = QVariantAnimation(self)
        self._anim.setDuration(self._duration_ms)
        self._anim.setEasingCurve(QEasingCurve.Type.InOutCubic)
        self._anim.valueChanged.connect(self._on_anim_value)
        self._anim.finished.connect(self._on_anim_finished)

        self._window.installEventFilter(self)

    # -- public state ------------------------------------------------------
    @property
    def active(self) -> bool:
        """Whether the energy configuration is the current target."""
        return self._energy_active

    @property
    def transitioning(self) -> bool:
        return self._transition_active

    @property
    def progress(self) -> float:
        return self._transition_t

    @property
    def explicit(self) -> bool:
        return self._explicit

    @property
    def forced(self) -> bool:
        """Whether a hard constraint currently forces energy-saving mode."""
        return self._forced

    @property
    def auto_on_focus_loss(self) -> bool:
        return self._auto

    @property
    def duration_ms(self) -> int:
        return self._duration_ms

    def set_explicit(self, enabled: bool) -> None:
        self._explicit = bool(enabled)
        self._refresh()

    def set_forced(self, enabled: bool) -> None:
        """Force energy-saving mode regardless of explicit/focus state.

        This is the hard constraint used when Windows *Transparency effects*
        are off: glass must not be shown even if the host requested the
        standard configuration.  Enabling the constraint is immediate (so no
        glass frame is ever exposed); disabling it resumes the normal target
        with the usual transition.
        """
        enabled = bool(enabled)
        if enabled == self._forced:
            return
        self._forced = enabled
        immediate = enabled or not self._window.isVisible()
        self._refresh(immediate=immediate)

    def set_auto_on_focus_loss(self, enabled: bool) -> None:
        self._auto = bool(enabled)
        self._refresh()

    def set_duration(self, duration_ms: int) -> None:
        self._duration_ms = max(0, int(duration_ms))
        self._anim.setDuration(self._duration_ms)

    def detach(self) -> None:
        """Stop reacting to the host window.

        Used when the owning :class:`GlassBackdrop` is retired while its host
        (which owns this controller) stays alive — for example a
        ``NavigationView`` switching from its built-in backdrop to a
        window-level one.  After this call the controller no longer calls the
        backdrop's ``render_background`` callback, so the backdrop may be
        destroyed safely.
        """
        if self._detached:
            return
        self._detached = True
        try:
            self._anim.stop()
        except RuntimeError:
            pass
        window = self._window
        if window is not None:
            try:
                window.removeEventFilter(self)
            except (RuntimeError, TypeError):
                pass

    # -- painting ----------------------------------------------------------
    def paint(self, painter: QPainter) -> bool:
        """Draw the cross-fade.  Returns True while a transition is active."""
        if not self._transition_active:
            return False
        if self._transition_from is not None:
            painter.drawPixmap(0, 0, self._transition_from)
        if self._transition_to is not None:
            painter.setOpacity(self._transition_t)
            painter.drawPixmap(0, 0, self._transition_to)
        return True

    # -- internal state ----------------------------------------------------
    def _refresh(self, *, immediate: bool = False) -> None:
        if self._detached:
            return
        # Hiding on focus loss is intentionally deferred until the window is
        # visible again: a hidden window should not switch modes on its own.
        # A forced constraint is different: applying it while hidden makes the
        # very first frame opaque instead of flashing glass for one transition.
        target = bool(
            self._forced
            or self._explicit
            or (self._auto and not self._window.isActiveWindow())
        )
        if not self._window.isVisible():
            if immediate:
                self._apply_immediate(target)
            return
        if target == self._energy_active:
            if immediate and self._transition_active:
                # A transition to the same target may still be running (for
                # example: transparency re-enabled, then disabled again before
                # the fade to glass finished).  Snap it back immediately.
                self._apply_immediate(target)
            return
        if immediate:
            self._apply_immediate(target)
        else:
            self._start_transition(target)

    def _apply_immediate(self, target: bool) -> None:
        """Switch to ``target`` without animation, cancelling any fade."""
        self._anim.stop()
        self._transition_active = False
        self._transition_from = None
        self._transition_to = None
        self._transition_t = 1.0
        changed = bool(target) != self._energy_active
        self._energy_active = bool(target)
        if changed:
            self.energyChanged.emit(self._energy_active)
        self.transitionFinished.emit(self._energy_active)
        self._window.update()

    def _start_transition(self, target: bool) -> None:
        if self._transition_active:
            from_pixmap = self._render_transition_frame()
            self._transition_active = False
            self._anim.stop()
        else:
            from_pixmap = self._render_background(self._energy_active)

        self._energy_active = bool(target)
        self.energyChanged.emit(self._energy_active)

        if self._duration_ms <= 0:
            self._transition_active = False
            self.transitionFinished.emit(self._energy_active)
            self._window.update()
            return

        to_pixmap = self._render_background(self._energy_active)
        self._transition_from = from_pixmap
        self._transition_to = to_pixmap
        self._transition_t = 0.0
        self._transition_active = True
        self._anim.stop()
        self._anim.setStartValue(0.0)
        self._anim.setEndValue(1.0)
        self._anim.start()
        self._window.update()

    def _on_anim_value(self, value) -> None:
        if not self._transition_active:
            return
        self._transition_t = float(value)
        self._window.update()

    def _on_anim_finished(self) -> None:
        if not self._transition_active:
            return
        self._transition_active = False
        self._transition_from = None
        self._transition_to = None
        self._transition_t = 1.0
        self.transitionFinished.emit(self._energy_active)
        self._window.update()

    def _render_transition_frame(self) -> QPixmap:
        pixmap = QPixmap(self._window.size())
        pixmap.fill(Qt.GlobalColor.transparent)
        painter = QPainter(pixmap)
        if self._transition_from is not None:
            painter.drawPixmap(0, 0, self._transition_from)
        if self._transition_to is not None:
            painter.setOpacity(self._transition_t)
            painter.drawPixmap(0, 0, self._transition_to)
        painter.end()
        return pixmap

    def _scale_snapshots(self) -> None:
        size = self._window.size()
        if self._transition_from is not None:
            self._transition_from = self._transition_from.scaled(
                size, Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )
        if self._transition_to is not None:
            self._transition_to = self._transition_to.scaled(
                size, Qt.AspectRatioMode.IgnoreAspectRatio,
                Qt.TransformationMode.SmoothTransformation,
            )

    # -- focus / resize ----------------------------------------------------
    def eventFilter(self, obj, event) -> bool:  # noqa: N802
        # PySide 可能为此 C++ 对象重建 Python 包装（宿主窗口比包装活得久），
        # 重建出来的对象没有 __init__ 里的属性；按已 detach 处理，避免事件
        # 分发里抛异常污染解释器状态。
        if getattr(self, '_detached', True):
            return super().eventFilter(obj, event)
        if obj is self._window:
            event_type = event.type()
            if event_type == QEvent.Type.Show:
                QTimer.singleShot(0, self._refresh)
            elif event_type in (QEvent.Type.WindowActivate,
                                QEvent.Type.WindowDeactivate,
                                QEvent.Type.ActivationChange):
                self._refresh()
            elif event_type == QEvent.Type.Resize and self._transition_active:
                self._scale_snapshots()
        return super().eventFilter(obj, event)
