"""Windows "Transparency effects" integration tests.

The real transparency registry value is never written.  The tests either read
it, inject a reader, or wake the watcher's own Win32 event handle to exercise
the native notification path end to end.
"""

import ctypes
import os
import sys
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QEventLoop, QObject, Qt, Signal
from PySide6.QtGui import QColor, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QWidget

from bubble.glasskit import glass as glass_module
from bubble.glasskit.energy import EnergyModeController
from bubble.glasskit.transparency import (
    WINDOWS_TRANSPARENCY_KEY,
    WINDOWS_TRANSPARENCY_VALUE,
    TransparencyEffectsWatcher,
    read_windows_transparency,
)

_APP = None


@pytest.fixture(scope="module")
def app():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    return _APP


def _wait_until(predicate, timeout_ms=2000) -> bool:
    deadline = time.monotonic() + timeout_ms / 1000.0
    while time.monotonic() < deadline:
        if predicate():
            return True
        QApplication.processEvents(QEventLoop.ProcessEventsFlag.AllEvents, 20)
        time.sleep(0.01)
    return predicate()


class _FakeWatcher(QObject):
    transparencyChanged = Signal(bool)

    def __init__(self, enabled: bool) -> None:
        super().__init__()
        self._enabled = bool(enabled)

    @property
    def enabled(self) -> bool:
        return self._enabled

    def set_enabled(self, enabled: bool) -> None:
        enabled = bool(enabled)
        if enabled == self._enabled:
            return
        self._enabled = enabled
        self.transparencyChanged.emit(enabled)


class _FakeHost(QWidget):
    """Host window with a render callback suitable for EnergyModeController."""

    def __init__(self) -> None:
        super().__init__()
        self.renders: list[bool] = []

    def render_background(self, energy: bool) -> QPixmap:
        self.renders.append(energy)
        pixmap = QPixmap(80, 60)
        pixmap.fill(QColor("#ff0000") if energy else QColor(0, 0, 0, 0))
        return pixmap


# ---------------------------------------------------------------------------
# Registry read
# ---------------------------------------------------------------------------


def test_read_matches_windows_registry(app):
    if sys.platform != "win32":
        pytest.skip("Windows-only preference")
    import winreg

    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WINDOWS_TRANSPARENCY_KEY) as key:
        expected = bool(winreg.QueryValueEx(key, WINDOWS_TRANSPARENCY_VALUE)[0])
    assert read_windows_transparency() is expected


# ---------------------------------------------------------------------------
# Polling fallback
# ---------------------------------------------------------------------------


def test_polling_watcher_reports_changes(app):
    state = {"enabled": True}
    watcher = TransparencyEffectsWatcher(
        reader=lambda: state["enabled"],
        native=False,
        poll_interval_ms=20,
        safety_poll_interval_ms=20,
    )
    seen: list[bool] = []
    watcher.transparencyChanged.connect(seen.append)
    try:
        assert watcher.enabled is True

        state["enabled"] = False
        assert _wait_until(lambda: seen == [False])
        assert watcher.enabled is False

        state["enabled"] = True
        assert _wait_until(lambda: seen == [False, True])
    finally:
        watcher.stop()


# ---------------------------------------------------------------------------
# Native event path
# ---------------------------------------------------------------------------


def test_native_notification_round_trip(app):
    if sys.platform != "win32":
        pytest.skip("native registry notifications are Windows-only")

    state = {"enabled": True}
    watcher = TransparencyEffectsWatcher(
        reader=lambda: state["enabled"],
        native=True,
        poll_interval_ms=10000,
        safety_poll_interval_ms=10000,
    )
    seen: list[bool] = []
    errors: list[str] = []
    watcher.transparencyChanged.connect(seen.append)
    watcher.errorOccurred.connect(errors.append)
    try:
        assert watcher.native_active is True
        handle = watcher.native_event_handle
        assert handle

        # Wake the watcher's own event handle: this is exactly the path a real
        # registry write takes, without changing any registry value.
        state["enabled"] = False
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.SetEvent.argtypes = [ctypes.c_void_p]
        kernel32.SetEvent.restype = ctypes.c_int
        assert kernel32.SetEvent(ctypes.c_void_p(handle)) != 0

        assert _wait_until(lambda: seen == [False])
        assert watcher.enabled is False
        # The one-shot notification must have been re-armed.
        assert _wait_until(lambda: watcher.native_active)
        assert errors == []
    finally:
        watcher.stop()
    assert watcher.native_active is False


# ---------------------------------------------------------------------------
# EnergyModeController
# ---------------------------------------------------------------------------


def test_forced_energy_overrides_explicit_and_focus(app):
    host = _FakeHost()
    host.resize(80, 60)
    host.show()
    controller = EnergyModeController(
        host,
        host.render_background,
        duration_ms=0,
        auto_on_focus_loss=False,
    )
    try:
        assert controller.active is False
        controller.set_forced(True)
        assert controller.active is True
        assert controller.forced is True

        # Application settings must not be able to bring glass back while the
        # system constraint is active.
        controller.set_explicit(False)
        controller.set_auto_on_focus_loss(False)
        assert controller.active is True

        controller.set_forced(False)
        assert controller.active is False
        controller.set_explicit(True)
        assert controller.active is True
    finally:
        host.close()


def test_forced_energy_while_hidden_is_never_glass(app):
    host = _FakeHost()
    host.resize(80, 60)
    controller = EnergyModeController(
        host,
        host.render_background,
        duration_ms=500,
        auto_on_focus_loss=True,
    )
    finished: list[bool] = []
    controller.transitionFinished.connect(finished.append)
    try:
        controller.set_forced(True)
        assert controller.active is True
        assert controller.transitioning is False
        assert finished == [True]
    finally:
        host.close()


# ---------------------------------------------------------------------------
# GlassBackdrop integration
# ---------------------------------------------------------------------------


def _render(widget: QWidget) -> QPixmap:
    pixmap = QPixmap(widget.size())
    pixmap.fill(Qt.GlobalColor.transparent)
    widget.render(pixmap)
    return pixmap


def test_backdrop_is_opaque_and_follows_transparency(app, monkeypatch):
    fake = _FakeWatcher(False)
    monkeypatch.setattr(
        glass_module, "shared_transparency_watcher", lambda: fake
    )
    host = QWidget()
    host.resize(320, 200)
    backdrop = glass_module.GlassBackdrop(host)
    try:
        backdrop.setGeometry(0, 0, 320, 200)
        backdrop.setConfig(transition_ms=0)

        # Hidden windows must already be in the opaque mode, so the first frame
        # never exposes glass.
        assert backdrop.energy.active is True
        assert backdrop.energy.transitioning is False

        host.show()
        QTest.qWait(50)
        image = _render(backdrop).toImage()
        center = image.pixelColor(image.width() // 2, image.height() // 2)
        assert center.alpha() == 255
        assert center.rgb() == QColor(backdrop.background_style.tint).rgb()

        # Turning the switch back on restores normal glass mode.
        fake.set_enabled(True)
        QTest.qWait(50)
        assert backdrop.energy.active is False

        # And turning it off again forces the opaque mode immediately.
        fake.set_enabled(False)
        QTest.qWait(50)
        assert backdrop.energy.active is True
        assert backdrop.energy.transitioning is False
    finally:
        backdrop.shutdown()
        host.close()
        host.deleteLater()
        QApplication.processEvents()


def test_panel_falls_back_to_opaque_material(app, monkeypatch):
    fake = _FakeWatcher(False)
    monkeypatch.setattr(
        glass_module, "shared_transparency_watcher", lambda: fake
    )
    host = QWidget()
    host.resize(240, 160)
    panel = glass_module.GlassPanel(glass_module.QVBoxLayout(), host)
    try:
        panel.setGeometry(20, 20, 200, 120)
        panel.show()
        QTest.qWait(30)
        image = _render(panel).toImage()
        center = image.pixelColor(image.width() // 2, image.height() // 2)
        assert center.alpha() == 255
        assert center.rgb() == QColor(panel.background_style.tint).rgb()
    finally:
        panel.deleteLater()
        host.close()
        host.deleteLater()
        QApplication.processEvents()


def test_backdrop_can_opt_out_of_the_system_switch(app, monkeypatch):
    fake = _FakeWatcher(False)
    monkeypatch.setattr(
        glass_module, "shared_transparency_watcher", lambda: fake
    )
    host = QWidget()
    host.resize(200, 120)
    backdrop = glass_module.GlassBackdrop(host)
    try:
        assert backdrop.energy.active is True
        backdrop.setConfig(
            auto_energy_on_focus_loss=False,
            respect_system_transparency=False,
        )
        assert backdrop.energy.forced is False
        assert backdrop.energy.active is False

        # The opt-out backdrop ignores later changes of the system switch.
        fake.set_enabled(True)
        fake.set_enabled(False)
        QTest.qWait(30)
        assert backdrop.energy.active is False
    finally:
        backdrop.shutdown()
        host.close()
        host.deleteLater()
        QApplication.processEvents()
