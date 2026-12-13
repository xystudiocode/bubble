"""Named glass configurations: the data behind every glass material.

This module holds **only data**: named configurations (:class:`BackdropConfig`)
made of named items, plus the current light/dark mode.  Painting stays in
:mod:`bubble.glasskit.glass` (the ``GlassBackdrop`` *widget* and friends); a
configuration is not a widget.

A configuration item stores a :class:`~.settings.FrostStyle`.  Item names are
free (``addItem`` accepts any name), but two suffixes carry meaning for the
built-in ones:

* ``bg_*`` / ``sidebar_*`` -- the whole-window content material and the
  sidebar / titlebar material;
* ``_dark`` / ``_light`` -- the variant used in that theme.

:meth:`BackdropConfig.getItem` resolves a *base* name (``"bg"``) for the
current mode, falling back to the other mode and then to the ``normal``
configuration.  An explicit variant name (``"bg_dark"``) is looked up as-is.
The fallback chain never crosses kinds: a missing ``bg`` item never borrows a
``sidebar`` material.

The library ships one registry, ``bubble.glasskit.config.backdrop``.  Create a
nested one only for tests or for a completely separate glass theme::

    from bubble.glasskit import backdrop

    backdrop.normal.getItem("bg")          # 当前模式的背景玻璃
    backdrop.thin.setItem("bg_light", ...)  # 内置配置可读写
    backdrop.copyConfig("normal", "acrylic")
    backdrop.useConfig("thin")             # 全局切换，已打开窗口立即刷新
    backdrop.useConfig(None)               # 不用玻璃材质（窗口级玻璃关闭）
"""

from __future__ import annotations

import traceback
from typing import Callable, Iterator

from .settings import FrostStyle

DARK = "dark"
LIGHT = "light"

_SUFFIXES = (("_dark", DARK), ("_light", LIGHT))

#: Name of the configuration whose items back every fallback.
_FALLBACK_NAME = "normal"


def _other(mode: str) -> str:
    return LIGHT if mode == DARK else DARK


def split_variant(item_name: str) -> tuple[str, str] | None:
    """Split ``"bg_dark"`` into ``("bg", "dark")``; plain names return ``None``."""
    for suffix, mode in _SUFFIXES:
        if item_name.endswith(suffix) and len(item_name) > len(suffix):
            return item_name[: -len(suffix)], mode
    return None


def _check_name(value, what: str) -> str:
    if not isinstance(value, str):
        raise TypeError(f"Name {what} must str, got {type(value).__name__}/")
    name = value.strip()
    if not name:
        raise ValueError(f"Name is None.")
    return name


def _check_style(config_name: str, item_name: str, value) -> FrostStyle:
    if not isinstance(value, FrostStyle):
        raise TypeError(
            f"Config item {config_name!r}/{item_name!r} must be FrostStyle，"
            f"Got {type(value).__name__}")
    return value


class BackdropConfig:
    """One named glass configuration: a set of ``item name -> FrostStyle``.

    Instances belong to a :class:`Backdrop` (``config.owner``), which owns the
    current mode and the ``normal`` fallback configuration.  Built-in
    ``normal`` / ``thin`` configurations are read-write: tune them in place or
    build independent copies with :meth:`Backdrop.copyConfig`.
    """

    def __init__(self, owner: "Backdrop", name: str,
                 items: dict[str, FrostStyle] | None = None) -> None:
        self._owner = owner
        self._name = name
        self._items: dict[str, FrostStyle] = {}
        for item_name, value in (items or {}).items():
            key = _check_name(item_name, "item")
            self._items[key] = _check_style(name, key, value)

    # -- identity ---------------------------------------------------------
    @property
    def name(self) -> str:
        """Configuration name (``"normal"`` / ``"thin"`` / a custom one)."""
        return self._name

    @property
    def owner(self) -> "Backdrop":
        """The registry this configuration belongs to."""
        return self._owner

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        return (f"<BackdropConfig {self._name!r} "
                f"items={list(self._items)!r}>")

    # -- items ------------------------------------------------------------
    def getItem(self, item_name: str) -> FrostStyle:
        """Return the material for ``item_name`` under the current mode.

        Resolution order (first hit wins):

        1. ``"<name>_<current mode>"`` in this configuration;
        2. ``"<name>_<other mode>"`` in this configuration;
        3. ``"<name>"`` (mode-independent item) in this configuration;
        4. the same three steps in the ``normal`` configuration.

        A name that already carries ``_dark`` / ``_light`` is looked up
        verbatim (step 1 and 4 only), so it never switches modes.
        """
        name = _check_name(item_name, "item")
        variant = split_variant(name)
        if variant is None:
            mode = self._owner.mode
            other = _other(mode)
            keys = (f"{name}_{mode}", f"{name}_{other}", name)
        else:
            keys = (name,)
        for config in self._chain():
            for key in keys:
                style = config._items.get(key)
                if style is not None:
                    return style
        available = ", ".join(self._items) or "（空）"
        raise KeyError(
 f"Configuration {self._name!r} has no item {item_name!r} (currently available: {available})")

    def addItem(self, item_name: str, value: FrostStyle) -> FrostStyle:
        """Register a new item.  Raises ``ValueError`` if the name exists."""
        name = _check_name(item_name, "item")
        style = _check_style(self._name, name, value)
        if name in self._items:
            raise ValueError(
    f"Configuration {self._name!r} already has item {name!r}; use setItem() to overwrite")
        self._items[name] = style
        self._owner._notify("item")
        return style

    def setItem(self, item_name: str, value: FrostStyle) -> FrostStyle:
        """Add or overwrite an item (upsert), notifying live surfaces."""
        name = _check_name(item_name, "item")
        style = _check_style(self._name, name, value)
        self._items[name] = style
        self._owner._notify("item")
        return style

    def removeItem(self, item_name: str) -> None:
        """Delete an item.  Raises ``KeyError`` when it does not exist."""
        name = _check_name(item_name, "item")
        if name not in self._items:
            raise KeyError(f"Configuration {self._name!r} has no item {name!r}")
        del self._items[name]
        self._owner._notify("item")

    def items(self) -> dict[str, FrostStyle]:
        """Raw item mapping (exact names, shallow copy)."""
        return dict(self._items)

    def itemNames(self) -> tuple[str, ...]:
        """Raw item names in insertion order."""
        return tuple(self._items)

    def hasItem(self, item_name: str) -> bool:
        """Whether the *exact* item name exists (no mode / fallback lookup)."""
        if not isinstance(item_name, str):
            return False
        return item_name.strip() in self._items

    def copy(self, name: str) -> "BackdropConfig":
        """Deep-copy this configuration under ``name`` (not registered)."""
        return BackdropConfig(
            self._owner, _check_name(name, "配置"),
            {item_name: style.copy() for item_name, style in self._items.items()})

    def __contains__(self, item_name) -> bool:
        return self.hasItem(item_name)

    def __len__(self) -> int:
        return len(self._items)

    def __iter__(self) -> Iterator[str]:
        return iter(self._items)

    # -- helpers ----------------------------------------------------------
    def _chain(self) -> tuple["BackdropConfig", ...]:
        """This configuration followed by the ``normal`` fallback."""
        fallback = self._owner.normalConfig
        return (self,) if self is fallback else (self, fallback)


class Backdrop:
    """Registry of named glass configurations plus the current mode.

    ``normal`` always exists and doubles as the fallback for every other
    configuration.  ``useConfig()`` selects the default configuration used by
    surfaces that do not pin one (navigation views, content cards, flyouts).
    """

    def __init__(self, *, dark: bool = True) -> None:
        self._dark = bool(dark)
        self._configs: dict[str, BackdropConfig] = {}
        self._listeners: list[Callable[[str], None]] = []
        self._default: BackdropConfig = self.addConfig(_FALLBACK_NAME)

    # -- mode -------------------------------------------------------------
    @property
    def mode(self) -> str:
        """Current glass mode: ``"dark"`` or ``"light"``."""
        return DARK if self._dark else LIGHT

    def isDark(self) -> bool:
        """Whether the current glass mode is dark."""
        return self._dark

    def setDark(self, dark: bool) -> bool:
        """Switch the glass mode; returns whether it actually changed."""
        dark = bool(dark)
        if dark == self._dark:
            return False
        self._dark = dark
        self._notify("theme")
        return True

    # -- configurations ---------------------------------------------------
    def getConfig(self, name: str) -> BackdropConfig:
        """Return the named configuration.  Unknown names raise ``KeyError``."""
        key = _check_name(name, "配置")
        try:
            return self._configs[key]
        except KeyError:
            available = ", ".join(self._configs) or "（空）"
            raise KeyError(f"Unknown glass configuration {key!r} (available: {available})") from None

    def addConfig(self, name: str) -> BackdropConfig:
        """Create an empty configuration.  Duplicate names raise ``ValueError``."""
        key = _check_name(name, "Config")
        if key in self._configs:
            raise ValueError(f"Glass configuration {key!r} already exists")
        config = BackdropConfig(self, key)
        self._configs[key] = config
        self._notify("registry")
        return config

    def copyConfig(self, old_name, new_name: str) -> BackdropConfig:
        """Register ``new_name`` as an independent deep copy of ``old_name``.

        The copy owns copies of every :class:`FrostStyle`, so editing or
        removing items on it never changes the source configuration.  Its
        fallback chain still points at the real ``normal`` configuration.
        """
        source = self._resolve(old_name)
        key = _check_name(new_name, "Config")
        if key in self._configs:
            raise ValueError(f"Glass configuration {key!r} already exists")
        config = source.copy(key)
        self._configs[key] = config
        self._notify("registry")
        return config

    def configs(self) -> tuple[str, ...]:
        """Registered configuration names in insertion order."""
        return tuple(self._configs)

    @property
    def defaultConfig(self) -> "BackdropConfig | None":
        """Configuration currently used as the global default.

        ``None`` means "no glass material": :meth:`useConfig` was called with
        ``None``, so surfaces that follow the default switch window-level glass
        off.  Use :attr:`materialConfig` when a widget still needs a material.
        """
        return self._default

    @property
    def normalConfig(self) -> BackdropConfig:
        """The ``normal`` configuration (fallback base for every lookup)."""
        return self._configs[_FALLBACK_NAME]

    @property
    def materialConfig(self) -> BackdropConfig:
        """Configuration used to resolve a material while glass is off.

        With ``useConfig(None)`` the default is ``None`` (window-level glass is
        off), but glass widgets still have to paint *something*; they resolve
        their items against ``normal`` instead of failing.
        """
        return self._default if self._default is not None else self.normalConfig

    def useConfig(self, config) -> "BackdropConfig | None":
        """Make ``config`` (name or object) the global default configuration.

        ``useConfig(None)`` means "no glass material": the default becomes
        ``None`` and windows / navigation views that follow it switch their
        window-level glass off (they reopen when a real configuration is used
        again).  Pass a name / :class:`BackdropConfig` to select a glass
        configuration.  All live glass surfaces are refreshed; use
        ``TitleBarWindow.setGlassBackdrop()`` afterwards to pin a window.
        """
        resolved = None if config is None else self._resolve(config)
        if self._default is resolved:
            return resolved
        self._default = resolved
        self._notify("config")
        return resolved

    def __getattr__(self, name: str) -> BackdropConfig:
        # ``backdrop.normal`` / ``backdrop.thin`` style access.
        if name.startswith("_"):
            raise AttributeError(name)
        try:
            return self._configs[name]
        except KeyError:
            available = ", ".join(self._configs) or "（空）"
            raise AttributeError(
                f"{type(self).__name__} has no glass config {name!r}"
                f" (available: {available})") from None

    def __repr__(self) -> str:  # pragma: no cover - debugging aid
        default = None if self._default is None else self._default.name
        return (f"<Backdrop mode={self.mode!r} "
                f"default={default!r} configs={list(self._configs)!r}>")

    # -- observation ------------------------------------------------------
    def addListener(self, callback: Callable[[str], None]):
        """Subscribe to configuration changes; returns an unsubscribe callable.

        ``callback`` receives one of ``"theme"`` (mode switch), ``"config"``
        (``useConfig``), ``"item"`` (item added / changed / removed) or
        ``"registry"`` (configuration added).  Listeners are plain Python
        callables so this module never depends on a Qt application instance.
        """
        if not callable(callback):
            raise TypeError("listener 必须是可调用对象")
        self._listeners.append(callback)

        def unsubscribe() -> None:
            try:
                self._listeners.remove(callback)
            except ValueError:
                pass

        return unsubscribe

    def _resolve(self, value) -> BackdropConfig:
        if isinstance(value, BackdropConfig):
            if value.owner is not self:
                raise ValueError('This glass configuration belongs to another Backdrop and cannot be used here')
            return value
        return self.getConfig(value)

    def _notify(self, reason: str) -> None:
        for callback in tuple(self._listeners):
            try:
                callback(reason)
            except RuntimeError:
                # Qt object 已销毁：刷新失败不影响配置本身。
                continue
            except Exception:  # pragma: no cover - 监听器里的意外错误
                traceback.print_exc()


__all__ = ["DARK", "LIGHT", "Backdrop", "BackdropConfig", "split_variant"]
