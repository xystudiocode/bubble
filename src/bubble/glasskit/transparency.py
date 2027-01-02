"""Windows transparency and Energy Saver integration for glasskit.

Glass must not be painted while either system constraint is active:

* Windows *Transparency effects* are off.  Windows exposes this switch as the
  DWORD value ``EnableTransparency`` under::

      HKEY_CURRENT_USER\\Software\\Microsoft\\Windows\\CurrentVersion\\Themes\\Personalize

* Windows Energy Saver is active.  On Windows 11 24H2 (build 26100) and later
  this is reported by the undocumented ``PowerGetEffectiveOverlayScheme``
  API: the active overlay GUID is the Better Battery / Energy Saver overlay
  (``{961CC777-2547-4F9D-8174-7D86181B8A7A}``).

The transparency preference has no usable Qt/Windows broadcast message, so the
watcher listens to the registry key directly.  ``RegNotifyChangeKeyValue``
signals a Win32 event which a small worker thread waits on; changes therefore
arrive immediately instead of on a polling tick.  A slow periodic re-read runs
as a safety net (and also refreshes the Energy Saver state), and becomes the
only mechanism when the native path is unavailable (other platforms, a missing
key or a locked-down registry).

The module never writes to the registry; it only reads values and waits for
change notifications.
"""

from __future__ import annotations

import atexit
import ctypes
import platform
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

#: Effective overlay GUID used by Windows Energy Saver (Better Battery).
ENERGY_SAVER_OVERLAY_GUID = "{961CC777-2547-4F9D-8174-7D86181B8A7A}"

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


def _windows_24h2_or_later() -> bool:
    """Whether the running Windows build is 24H2 (26100) or later.

    Returns ``False`` on non-Windows platforms.
    """
    if sys.platform != "win32":
        return False
    try:
        return sys.getwindowsversion().build >= 26100
    except AttributeError:
        try:
            return int(platform.version().split(".")[-1]) >= 26100
        except (ValueError, IndexError):
            return False


class EnergySaverStatusGUID(ctypes.Structure):
    """Win32 GUID layout used by ``PowerGetEffectiveOverlayScheme``."""

    _fields_ = [
        ("Data1", ctypes.c_uint32),
        ("Data2", ctypes.c_uint16),
        ("Data3", ctypes.c_uint16),
        ("Data4", ctypes.c_ubyte * 8),
    ]


def EnergySaverStatus2() -> bool:
    """Return whether Windows Energy Saver is currently active.

    Uses the undocumented ``PowerGetEffectiveOverlayScheme`` API available on
    Windows 11 24H2 and later.  The function returns ``False`` on older Windows
    versions, on other platforms, and when the API call fails.  Because the
    API is undocumented, it may stop working in a future Windows release.
    """
    if not _windows_24h2_or_later():
        return False

    try:
        powrprof = ctypes.WinDLL("powrprof")
        get_overlay = powrprof.PowerGetEffectiveOverlayScheme
        get_overlay.argtypes = [ctypes.POINTER(EnergySaverStatusGUID)]
        get_overlay.restype = ctypes.c_uint32

        effective_guid = EnergySaverStatusGUID()
        result = get_overlay(ctypes.byref(effective_guid))
        if result != 0:
            return False

        guid_str = (
            f"{{{effective_guid.Data1:08X}-{effective_guid.Data2:04X}-"
            f"{effective_guid.Data3:04X}-"
            f"{''.join(f'{b:02X}' for b in effective_guid.Data4[:2])}-"
            f"{''.join(f'{b:02X}' for b in effective_guid.Data4[2:])}}}"
        )
        return guid_str.upper() == ENERGY_SAVER_OVERLAY_GUID.upper()
    except Exception:
        return False


def energy_saver_active() -> bool:
    """Return whether Windows Energy Saver is active (alias of the API probe)."""
    return EnergySaverStatus2()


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
        """Native Win32 event handle, if the thread has created one."""
        return self._event

    @property
    def armed(self) -> bool:
        """Whether the change notification is currently armed."""
        return self._armed

    def wait_ready(self, timeout: float = 2.0) -> bool:
        """Block until the thread armed the first notification (or failed)."""
        return self._ready.wait(timeout)

    def run(self) -> None:  # noqa: D401 - QThread entry point
        try:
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
                raise OSError(result, "RegOpenKeyExW failed")

            event = kernel32.CreateEventW(None, False, False, None)
            if not event:
                advapi32.RegCloseKey(hkey)
                raise OSError(ctypes.get_last_error(), "CreateEventW failed")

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
                        raise OSError(result, "RegNotifyChangeKeyValue failed")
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
                            raise OSError(wait, "WaitForSingleObject failed")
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
        """Whether the notification worker is running and armed."""
        return bool(
            self._thread is not None
            and self._thread.isRunning()
            and self._thread.armed
        )

    @property
    def event_handle(self) -> int | None:
        """Win32 event handle (used by diagnostics and the test suite)."""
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
        """Stop the notification worker and release its native handles."""
        thread, self._thread = self._thread, None
        if thread is None:
            return
        thread.requestInterruption()
        if thread.wait(1500):
            thread.deleteLater()
            return
        # Never destroy a QThread while it is still running.  Detach it from
        # this monitor and let it delete itself once the loop has exited.
        thread.setParent(None)
        thread.finished.connect(thread.deleteLater)


class TransparencyEffectsWatcher(QObject):
    """Watch the Windows transparency preference and Energy Saver state.

    ``transparencyChanged`` carries the effective glass state: ``True`` only
    when Windows transparency is on and Energy Saver is not active.  The
    watcher reads both sources once on construction, so :attr:`enabled` is
    always a usable value even before the first signal.

    ``reader`` and ``energy_saver_reader`` exist for tests and for embedding.
    A custom ``reader`` implies polling unless ``native=True`` is passed
    explicitly.  Energy Saver is always checked by polling because it is
    reported by a power API rather than a registry notification.
    """

    transparencyChanged = Signal(bool)
    errorOccurred = Signal(str)

    def __init__(
        self,
        parent: QObject | None = None,
        *,
        reader: Callable[[], bool] | None = None,
        energy_saver_reader: Callable[[], bool] | None = None,
        poll_interval_ms: int = DEFAULT_POLL_INTERVAL_MS,
        safety_poll_interval_ms: int = DEFAULT_SAFETY_POLL_INTERVAL_MS,
        native: bool | None = None,
        autostart: bool = True,
    ) -> None:
        super().__init__(parent)
        self._reader = reader if reader is not None else read_windows_transparency
        self._energy_reader = (
            energy_saver_reader if energy_saver_reader is not None
            else EnergySaverStatus2
        )
        self._transparency = True
        initial = self._read_transparency()
        if initial is not None:
            self._transparency = initial
        initial_energy = self._read_energy_saver()
        if initial_energy is not None:
            self._energy_saver = initial_energy
        else:
            self._energy_saver = False
        self._enabled = self._transparency and not self._energy_saver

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

    @property
    def enabled(self) -> bool:
        """Whether glass is allowed: transparency on and Energy Saver off."""
        return self._enabled

    @property
    def transparency_enabled(self) -> bool:
        """Raw Windows *Transparency effects* state."""
        return self._transparency

    @property
    def energy_saver_active(self) -> bool:
        """Raw Windows Energy Saver state."""
        return self._energy_saver

    @property
    def native_active(self) -> bool:
        """Whether registry notifications (not just polling) are active."""
        return self._native is not None and self._native.active

    @property
    def native_event_handle(self) -> int | None:
        """Win32 event handle backing native notifications, for diagnostics."""
        return self._native.event_handle if self._native is not None else None

    def start(self) -> None:
        """Start watching.  Idempotent."""
        if self._started:
            return
        self._started = True
        self.refresh()

        # On non-Windows with both default readers the values are constants;
        # there is nothing to watch.
        if (
            sys.platform != "win32"
            and self._reader is read_windows_transparency
            and self._energy_reader is EnergySaverStatus2
        ):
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
        """Stop watching and release the registry and event handles.

        Idempotent.
        """
        self._started = False
        self._timer.stop()
        if self._native is not None:
            self._native.stop()

    def refresh(self) -> bool:
        """Re-read both sources and emit only when the effective state changed."""
        transparency = self._read_transparency()
        if transparency is not None:
            self._transparency = transparency
        energy = self._read_energy_saver()
        if energy is not None:
            self._energy_saver = energy
        effective = self._transparency and not self._energy_saver
        if effective == self._enabled:
            return False
        self._enabled = effective
        self.transparencyChanged.emit(effective)
        return True

    def _read_transparency(self) -> bool | None:
        """Read the transparency switch, keeping the last value on failure."""
        try:
            value = self._reader()
            if value is None:
                return None
            return bool(value)
        except Exception:
            return None

    def _read_energy_saver(self) -> bool | None:
        """Read Energy Saver, keeping the last value on failure."""
        try:
            value = self._energy_reader()
            if value is None:
                return None
            return bool(value)
        except Exception:
            return None

    def _on_native_failed(self, message: str) -> None:
        """Report a native failure and fall back to polling."""
        self.errorOccurred.emit(message)
        if self._native is not None:
            self._native.stop()
        self._timer.setInterval(self._poll_interval_ms)
        if self._started:
            self._timer.start()


_SHARED_WATCHER: TransparencyEffectsWatcher | None = None


def shared_transparency_watcher() -> TransparencyEffectsWatcher:
    """Return the process-wide watcher.

    The system preference is per user, not per window, so every glass surface
    shares one monitor.  The watcher lives until the application quits.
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


def _stop_shared_watcher() -> None:
    """Stop the process-wide watcher during interpreter shutdown."""
    watcher = _SHARED_WATCHER
    if watcher is None:
        return
    try:
        import shiboken6

        if not shiboken6.isValid(watcher):
            return
    except Exception:
        pass
    try:
        watcher.stop()
    except RuntimeError:
        pass


atexit.register(_stop_shared_watcher)


def system_transparency_enabled() -> bool:
    """Return the shared watcher's effective glass permission."""
    return shared_transparency_watcher().enabled


__all__ = [
    "WINDOWS_TRANSPARENCY_KEY",
    "WINDOWS_TRANSPARENCY_VALUE",
    "ENERGY_SAVER_OVERLAY_GUID",
    "DEFAULT_POLL_INTERVAL_MS",
    "DEFAULT_SAFETY_POLL_INTERVAL_MS",
    "read_windows_transparency",
    "EnergySaverStatusGUID",
    "EnergySaverStatus2",
    "energy_saver_active",
    "TransparencyEffectsWatcher",
    "shared_transparency_watcher",
    "system_transparency_enabled",
]
