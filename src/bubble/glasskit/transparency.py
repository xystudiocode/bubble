"""Windows "Transparency effects" integration for glasskit.

Windows exposes the user's *Transparency effects* switch as the DWORD value
``EnableTransparency`` under::

    HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize

``glasskit`` treats that switch as a hard constraint: while it is off, no glass
material may be painted and hosts switch to the opaque energy-saving
configuration instead.

The setting has no usable Qt/Windows broadcast message, so the watcher listens
to the registry key directly.  ``RegNotifyChangeKeyValue`` signals a Win32 event
which a small worker thread waits on; changes therefore arrive immediately
instead of on a polling tick.  A slow periodic re-read runs as a safety net,
and becomes the only mechanism when the native path is unavailable (other
platforms, a missing key or a locked-down registry).

The module never writes to the registry; it only reads the value and waits for
change notifications.
"""

from __future__ import annotations

import sys
import threading
from typing import Callable

from PySide6.QtCore import QCoreApplication, QObject, QThread, QTimer, Signal

#: Registry location of the Windows transparency preference.
WINDOWS_TRANSPARENCY_KEY = (
    r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize"
)
#: Registry value name of the Windows transparency preference.
WINDOWS_TRANSPARENCY_VALUE = "EnableTransparency"

#: Polling cadence used when native notifications are unavailable.
DEFAULT_POLL_INTERVAL_MS = 250
#: Safety re-read cadence while native notifications are active.
DEFAULT_SAFETY_POLL_INTERVAL_MS = 1500

# Win32 constants (avoid importing ctypes.wintypes on non-Windows).
_HKEY_CURRENT_USER = 0x80000001
_KEY_READ = 0x20019
_KEY_NOTIFY = 0x0010
_REG_NOTIFY_CHANGE_LAST_SET = 0x00000004
_WAIT_OBJECT_0 = 0x00000000
_WAIT_TIMEOUT = 0x00000102


def read_windows_transparency() -> bool:
    """Return the current Windows *Transparency effects* state.

    A missing value, a missing key or a non-Windows platform means ``True``:
    that is Windows' default and keeps glass visible when the preference cannot
    be read.  This function never modifies the registry.
    """
    if sys.platform != "win32":
        return True
    try:
        import winreg

        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, WINDOWS_TRANSPARENCY_KEY) as key:
            value, _value_type = winreg.QueryValueEx(
                key, WINDOWS_TRANSPARENCY_VALUE
            )
        return bool(int(value))
    except (OSError, ValueError, TypeError):
        return True


class _RegistryNotifyThread(QThread):
    """Wait for ``RegNotifyChangeKeyValue`` on the transparency key.

    The thread owns the registry and event handles, re-arms the (one-shot)
    notification after every signal and exits when interrupted.  ``event_handle``
    is exposed so tests can wake the waiter without touching the registry.
    """

    notification = Signal()
    failed = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._event: int | None = None
        self._armed = False
        self._ready = threading.Event()

    @property
    def event_handle(self) -> int | None:
        return self._event

    @property
    def armed(self) -> bool:
        return self._armed

    def wait_ready(self, timeout: float = 2.0) -> bool:
        """Block until the thread armed the first notification (or failed)."""
        return self._ready.wait(timeout)

    def run(self) -> None:  # noqa: D401 - QThread entry point
        try:
            import ctypes
            import ctypes.wintypes as wt

            advapi32 = ctypes.WinDLL("advapi32", use_last_error=True)
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

            advapi32.RegOpenKeyExW.argtypes = [
                wt.HKEY, wt.LPCWSTR, wt.DWORD, wt.DWORD, ctypes.POINTER(wt.HKEY),
            ]
            advapi32.RegOpenKeyExW.restype = wt.LONG
            advapi32.RegNotifyChangeKeyValue.argtypes = [
                wt.HKEY, wt.BOOL, wt.DWORD, wt.HANDLE, wt.BOOL,
            ]
            advapi32.RegNotifyChangeKeyValue.restype = wt.LONG
            advapi32.RegCloseKey.argtypes = [wt.HKEY]
            advapi32.RegCloseKey.restype = wt.LONG
            kernel32.CreateEventW.argtypes = [
                ctypes.c_void_p, wt.BOOL, wt.BOOL, wt.LPCWSTR,
            ]
            kernel32.CreateEventW.restype = wt.HANDLE
            kernel32.WaitForSingleObject.argtypes = [wt.HANDLE, wt.DWORD]
            kernel32.WaitForSingleObject.restype = wt.DWORD
            kernel32.CloseHandle.argtypes = [wt.HANDLE]
            kernel32.CloseHandle.restype = wt.BOOL

            hkey = wt.HKEY()
            result = advapi32.RegOpenKeyExW(
                _HKEY_CURRENT_USER,
                WINDOWS_TRANSPARENCY_KEY,
                0,
                _KEY_READ | _KEY_NOTIFY,
                ctypes.byref(hkey),
            )
            if result != 0:
                raise OSError(result, "RegOpenKeyExW Failed.")

            event = kernel32.CreateEventW(None, False, False, None)
            if not event:
                advapi32.RegCloseKey(hkey)
                raise OSError(ctypes.get_last_error(), "CreateEventW Failed.")

            self._event = int(event)
            try:
                while not self.isInterruptionRequested():
                    result = advapi32.RegNotifyChangeKeyValue(
                        hkey,
                        False,
                        _REG_NOTIFY_CHANGE_LAST_SET,
                        event,
                        True,
                    )
                    if result != 0:
                        raise OSError(result, "RegNotifyChangeKeyValue Failed.")
                    self._armed = True
                    self._ready.set()

                    # Wait in slices so stop() stays responsive even when the
                    # value never changes.
                    while not self.isInterruptionRequested():
                        wait = kernel32.WaitForSingleObject(event, 100)
                        if wait == _WAIT_OBJECT_0:
                            self._armed = False
                            self.notification.emit()
                            break
                        if wait != _WAIT_TIMEOUT:
                            raise OSError(wait, "WaitForSingleObject Failed.")
            finally:
                self._armed = False
                self._ready.set()
                kernel32.CloseHandle(event)
                advapi32.RegCloseKey(hkey)
        except Exception as exc:  # noqa: BLE001 - reported through the signal
            self._ready.set()
            self.failed.emit(str(exc))


class _RegistryChangeMonitor(QObject):
    """Own the native registry notification worker for a watcher."""

    changed = Signal()
    failed = Signal(str)

    def __init__(self, parent: QObject | None = None) -> None:
        super().__init__(parent)
        self._thread: _RegistryNotifyThread | None = None

    @property
    def active(self) -> bool:
        return bool(
            self._thread is not None
            and self._thread.isRunning()
            and self._thread.armed
        )

    @property
    def event_handle(self) -> int | None:
        """Win32 event handle (used by diagnostics and the test-suite)."""
        thread = self._thread
        return thread.event_handle if thread is not None else None

    def _on_thread_notification(self) -> None:
        self.changed.emit()

    def _on_thread_failed(self, message: str) -> None:
        self.failed.emit(message)

    def start(self) -> bool:
        """Start native notifications.  False when unavailable or failed."""
        if sys.platform != "win32":
            return False
        self.stop()
        thread = _RegistryNotifyThread(self)
        thread.notification.connect(self._on_thread_notification)
        thread.failed.connect(self._on_thread_failed)
        self._thread = thread
        thread.start()
        # Wait briefly for the first arm so native_active is truthful and a
        # broken key can fall back to polling before the caller returns.
        thread.wait_ready(2.0)
        if not thread.isRunning() or not thread.armed:
            self.stop()
            return False
        return True

    def stop(self) -> None:
        thread, self._thread = self._thread, None
        if thread is not None:
            thread.requestInterruption()
            thread.wait(1500)
            thread.deleteLater()


class TransparencyEffectsWatcher(QObject):
    """Watch the Windows *Transparency effects* preference in real time.

    ``transparencyChanged`` carries the new boolean state (``True`` means
    transparency is on).  The watcher reads the registry once on construction,
    so :attr:`enabled` is always a usable value even before the first signal.

    ``reader`` and ``native`` exist for tests and for embedding: a custom
    reader implies polling unless ``native=True`` is passed explicitly.
    """

    transparencyChanged = Signal(bool)
    errorOccurred = Signal(str)

    def __init__(
        self,
        parent: QObject | None = None,
        *,
        reader: Callable[[], bool] | None = None,
        poll_interval_ms: int = DEFAULT_POLL_INTERVAL_MS,
        safety_poll_interval_ms: int = DEFAULT_SAFETY_POLL_INTERVAL_MS,
        native: bool | None = None,
        autostart: bool = True,
    ) -> None:
        super().__init__(parent)
        self._reader = reader if reader is not None else read_windows_transparency
        initial = self._read()
        self._enabled = True if initial is None else initial
        self._poll_interval_ms = max(1, int(poll_interval_ms))
        self._safety_poll_interval_ms = max(
            self._poll_interval_ms, int(safety_poll_interval_ms)
        )
        if native is None:
            native = (
                sys.platform == "win32"
                and self._reader is read_windows_transparency
            )
        self._native_requested = bool(native)
        self._native: _RegistryChangeMonitor | None = None
        if self._native_requested:
            self._native = _RegistryChangeMonitor(self)
            self._native.changed.connect(self.refresh)
            self._native.failed.connect(self._on_native_failed)
            # Never leave the worker thread running when the application is
            # torn down, even if the owner forgot to call stop().
            app = QCoreApplication.instance()
            if app is not None:
                app.aboutToQuit.connect(self.stop)

        self._timer = QTimer(self)
        self._timer.timeout.connect(self.refresh)
        self._started = False
        if autostart:
            self.start()

    # -- public state ------------------------------------------------------
    @property
    def enabled(self) -> bool:
        """Whether Windows transparency effects are currently on."""
        return self._enabled

    @property
    def native_active(self) -> bool:
        """Whether registry notifications (not just polling) are active."""
        return self._native is not None and self._native.active

    @property
    def native_event_handle(self) -> int | None:
        """Win32 event handle backing native notifications, for diagnostics."""
        return self._native.event_handle if self._native is not None else None

    # -- lifecycle ---------------------------------------------------------
    def start(self) -> None:
        """Start watching.  Idempotent."""
        if self._started:
            return
        self._started = True
        self.refresh()

        # On non-Windows the default reader is a constant; nothing to watch.
        if sys.platform != "win32" and self._reader is read_windows_transparency:
            return

        native_ready = False
        if self._native is not None:
            native_ready = self._native.start()
        if native_ready:
            self._timer.setInterval(self._safety_poll_interval_ms)
        else:
            self._timer.setInterval(self._poll_interval_ms)
        self._timer.start()

    def stop(self) -> None:
        """Stop watching and release the registry + event handles.  Idempotent."""
        self._started = False
        self._timer.stop()
        if self._native is not None:
            self._native.stop()

    def refresh(self) -> bool:
        """Re-read the preference and emit only when it actually changed."""
        value = self._read()
        if value is None or value == self._enabled:
            return False
        self._enabled = value
        self.transparencyChanged.emit(value)
        return True

    # -- internals ---------------------------------------------------------
    def _read(self) -> bool | None:
        try:
            return bool(self._reader())
        except Exception:
            # A transient read failure must not flip the mode; keep the last
            # known value and try again on the next poll/notification.
            return None

    def _on_native_failed(self, message: str) -> None:
        self.errorOccurred.emit(message)
        if self._native is not None:
            self._native.stop()
        # Fall back to polling so the preference is still followed.
        self._timer.setInterval(self._poll_interval_ms)
        if self._started:
            self._timer.start()


_SHARED_WATCHER: TransparencyEffectsWatcher | None = None


def shared_transparency_watcher() -> TransparencyEffectsWatcher:
    """Return the process-wide watcher.

    The transparency preference is per user, not per window, so every glass
    surface shares one registry monitor.  The watcher lives until the
    application quits.
    """
    global _SHARED_WATCHER
    watcher = _SHARED_WATCHER
    if watcher is not None:
        try:
            import shiboken6

            if shiboken6.isValid(watcher):
                return watcher
        except Exception:
            return watcher

    watcher = TransparencyEffectsWatcher()
    _SHARED_WATCHER = watcher
    return watcher


def system_transparency_enabled() -> bool:
    """Return the shared watcher's current state (Windows transparency on/off)."""
    return shared_transparency_watcher().enabled
