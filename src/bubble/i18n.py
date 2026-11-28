"""bubble 的国际化（i18n）支持。

核心概念
========
- **section（语言分区）**：一次语言包的命名空间，例如 ``cn``、``en``、``fr``。
  每个分区通过 ``lang`` 字段声明 Windows 语言名（如 ``zh_CN``、``en_US``），
  只有声明了它，系统语言切换时才能自动匹配到该分区。
- **select_section**：默认 ``"system"``，表示跟随系统；也可以强制指定分区。
- **default_section**：取文本失败时的回退分区，默认英文 ``"en"``。

基本用法
========
::

    from bubble.i18n import i18nManager

    i18n = i18nManager()
    i18n.get("system_menu.close")       # 当前语言
    i18n.get("system_menu.close", section="en")
    i18n.langs.cn["system_menu.close"]  # 中文语言包

    i18n.set("cn", "app.title", "我的应用")
    i18n.select_section = "cn"          # 强制中文
    i18n.select_section = "system"      # 跟随系统

    i18n.section_changed.connect(lambda from_system: print(from_system))

批量导入请见 :meth:`i18nManager.add_from_json` 的 docstring。

保护与重置
==========
内置分区中的键值默认不可修改，任何写入都会抛出 ``PermissionError``。
:meth:`i18nManager.add_protect` 可以把用户键名加入保护；受保护的键在
:meth:`i18nManager.reset` 时不会被清除，也无法再被 ``set`` / ``add_from_json``
修改。

线程与 Qt
=========
``section_changed`` 是 Qt 信号。管理器可以早于 ``QApplication`` 创建；当应用
存在时会启动一个 1 秒定时器轮询系统语言。UI 的自动刷新通过 :meth:`bind`
完成，绑定与刷新都应在 Qt 主线程进行。
"""

from __future__ import annotations

import json
import locale
import os
import re
import sys
import weakref
from collections.abc import Iterator, Mapping
from pathlib import Path
from typing import Any

from PySide6.QtCore import QCoreApplication, QLocale, QObject, QTimer, Signal

__all__ = [
    "i18nManager",
    "LanguagePack",
    "get_lang",
    "get_system_language",
    "normalize_language",
]

#: 默认回退分区（英文）
DEFAULT_SECTION = "en"

#: 保留分区名：表示“跟随系统”
SYSTEM_SECTION = "system"

#: 系统语言轮询间隔（毫秒）
SYSTEM_POLL_MS = 1000

#: 旧版兼容变量（已废弃，仅为外部 import 保留）
DEFAULT_SOURCE = None
DEFAULT_LANG = None

#: 短语言名 -> Windows 语言名。用于 ``langs.cn``、``set("fr", ...)`` 等场景。
_LANGUAGE_ALIASES = {
    "cn": "zh_CN",
    "tw": "zh_TW",
    "hk": "zh_HK",
    "jp": "ja_JP",
    "ja": "ja_JP",
    "kr": "ko_KR",
    "ko": "ko_KR",
    "en": "en_US",
    "us": "en_US",
    "gb": "en_GB",
    "de": "de_DE",
    "fr": "fr_FR",
    "es": "es_ES",
    "ru": "ru_RU",
    "it": "it_IT",
    "pt": "pt_PT",
}

#: 一些常见中文地区的推荐回退，避免 zh_HK 被随机匹配到简体分区。
_LOCALE_ALIASES = {
    "zh_hk": "zh_TW",
    "zh_mo": "zh_TW",
    "zh_sg": "zh_CN",
}

#: 内置语言库。键为 section；``lang`` 为 Windows 语言名；``translations`` 为 id -> 文本。
_BUILTIN_LANGUAGES: dict[str, dict[str, Any]] = {
    "en": {
        "lang": "en_US",
        "translations": {
            "system_menu.restore": "Restore(R)",
            "system_menu.move": "Move(M)",
            "system_menu.size": "Size(S)",
            "system_menu.minimize": "Minimize(N)",
            "system_menu.maximize": "Maximize(X)",
            "system_menu.close": "Close(C)",
            "nav.menu": "Menu",
            "nav.open_menu": "Open menu",
            "nav.back": "Back",
            "nav.settings": "Settings",
            "toggle.off": "Off",
            "toggle.on": "On",
            "toggle.accessible": "Toggle switch",
            "ui.previous": "Previous",
            "ui.next": "Next",
            "ui.cancel": "Cancel",
            "ui.finish": "Finish",
        },
    },
    "cn": {
        "lang": "zh_CN",
        "translations": {
            "system_menu.restore": "还原(R)",
            "system_menu.move": "移动(M)",
            "system_menu.size": "大小(S)",
            "system_menu.minimize": "最小化(N)",
            "system_menu.maximize": "最大化(X)",
            "system_menu.close": "关闭(C)",
            "nav.menu": "菜单",
            "nav.open_menu": "展开菜单",
            "nav.back": "返回",
            "nav.settings": "设置",
            "toggle.off": "关",
            "toggle.on": "开",
            "toggle.accessible": "开关",
            "ui.previous": "上一步",
            "ui.next": "下一步",
            "ui.cancel": "取消",
            "ui.finish": "完成",
        },
    },
}

#: Windows 语言名允许的形态：语言 + 可选 region/script，最多三段。
_LOCALE_RE = re.compile(r"^[A-Za-z]{2,3}(?:[_-][A-Za-z]{2,4}){0,2}$")


def _warn(message: str) -> None:
    """向终端输出 i18n 警告（不依赖 logging 配置）。"""
    print(f"[i18n] Warning: {message}", file=sys.stderr)


def normalize_language(name: Any) -> str | None:
    """把语言名规范化为 ``zh_CN`` / ``en_US`` 形式。

    支持 ``zh-cn``、``ZH_CN``、``en_US.UTF-8`` 等写法；``C``、``POSIX``、
    ``Unknown (ID: ...)`` 以及无法识别的字符串返回 ``None``。
    """
    if not name or not isinstance(name, str):
        return None
    text = name.strip()
    if not text:
        return None
    # 去掉编码/修饰后缀，如 en_US.UTF-8、zh_CN@variant
    text = text.split(".", 1)[0].split("@", 1)[0].strip()
    if not text:
        return None
    if text.upper() in {"C", "POSIX"} or text.lower().startswith("unknown"):
        return None
    if not _LOCALE_RE.match(text):
        return None
    parts = [part for part in text.replace("-", "_").split("_") if part]
    if not parts:
        return None
    normalized = [parts[0].lower()]
    for part in parts[1:]:
        # 两个字母按地区处理（大写），四个字母按脚本处理（首字母大写）
        normalized.append(part.upper() if len(part) == 2 else part.title())
    return "_".join(normalized)


def get_system_language() -> str | None:
    """返回当前系统 UI 语言（规范化后的 Windows 语言名）。

    Windows 优先调用 ``GetUserDefaultUILanguage``；失败或非 Windows 时依次
    退回 ``QLocale.system()`` 与 ``locale.getlocale()``。
    """
    if sys.platform == "win32":
        try:
            import ctypes

            lang_id = ctypes.windll.kernel32.GetUserDefaultUILanguage()
            windows_locale = getattr(locale, "windows_locale", None) or {}
            normalized = normalize_language(windows_locale.get(lang_id))
            if normalized:
                return normalized
        except Exception:
            pass

    try:
        normalized = normalize_language(QLocale.system().name())
        if normalized:
            return normalized
    except Exception:
        pass

    try:
        normalized = normalize_language(locale.getlocale()[0])
        if normalized:
            return normalized
    except Exception:
        pass
    return None


class LanguagePack:
    """一个语言分区的只读视图。

    ``data`` 返回副本，避免外部直接修改绕过 ``set`` / ``add_from_json`` 的
    保护规则。读取文本推荐使用 ``pack["id"]`` 或 ``pack.get("id")``。
    """

    __slots__ = ("_manager", "_section", "_lang", "_data", "builtin")

    def __init__(self, manager: "i18nManager", section: str, lang: str | None,
                 data: Mapping[str, str], *, builtin: bool) -> None:
        self._manager = manager
        self._section = section
        self._lang = lang
        self._data = dict(data)
        self.builtin = bool(builtin)

    # ---------------------------------------------------------------- 元数据
    @property
    def section(self) -> str:
        """分区名。"""
        return self._section

    @property
    def key(self) -> str:
        """``section`` 的别名。"""
        return self._section

    @property
    def lang(self) -> str | None:
        """Windows 语言名（如 ``zh_CN``）。"""
        return self._lang

    @property
    def name(self) -> str | None:
        """``lang`` 的别名（语言名，不是分区名）。"""
        return self._lang

    @property
    def data(self) -> dict[str, str]:
        """当前分区数据的副本。"""
        return dict(self._data)

    @property
    def _lang_norm(self) -> str | None:
        return normalize_language(self._lang) if self._lang else None

    # ---------------------------------------------------------------- 读取
    def __getitem__(self, text_id: str) -> str:
        return self._data[text_id]

    def get(self, text_id: str, default: Any = None) -> Any:
        return self._data.get(text_id, default)

    def keys(self):
        return self._data.keys()

    def values(self):
        return self._data.values()

    def items(self):
        return self._data.items()

    def __contains__(self, text_id: object) -> bool:
        return text_id in self._data

    def __iter__(self) -> Iterator[str]:
        return iter(self._data)

    def __len__(self) -> int:
        return len(self._data)

    def __getattr__(self, name: str):
        # 仅在普通属性查找失败后调用；允许 pack.app_title 读取文本。
        if name.startswith("_"):
            raise AttributeError(name)
        try:
            return self._data[name]
        except KeyError as exc:
            raise AttributeError(
                f"{self._section!r} has no translation id {name!r}"
            ) from exc

    def __repr__(self) -> str:
        return (
            f"LanguagePack(section={self._section!r}, lang={self._lang!r}, "
            f"keys={len(self._data)}, builtin={self.builtin})"
        )


class _LangsProxy:
    """``i18n.langs`` 的属性/键访问代理。"""

    __slots__ = ("_manager",)

    def __init__(self, manager: "i18nManager") -> None:
        self._manager = manager

    def __getattr__(self, name: str) -> LanguagePack:
        if name.startswith("_"):
            raise AttributeError(name)
        pack = self._manager._lookup_pack(name)
        if pack is None:
            raise AttributeError(self._manager._missing_pack_message(name))
        return pack

    def __getitem__(self, name: str) -> LanguagePack:
        pack = self._manager._lookup_pack(name)
        if pack is None:
            raise KeyError(self._manager._missing_pack_message(name))
        return pack

    def get(self, name: str, default: Any = None) -> Any:
        pack = self._manager._lookup_pack(name)
        return default if pack is None else pack

    def __iter__(self) -> Iterator[LanguagePack]:
        return iter(self._manager.sections)

    def __len__(self) -> int:
        return len(self._manager._sections)

    def __dir__(self):
        return sorted(set(super().__dir__()) | set(self._manager._sections))

    def __repr__(self) -> str:
        return f"langs({', '.join(self._manager._sections)})"


class _Binding:
    """``bind`` 的内部记录。"""

    __slots__ = ("ref", "id", "setter", "section", "default_section")

    def __init__(self, ref, text_id: str, setter, section: str | None,
                 default_section: str) -> None:
        self.ref = ref
        self.id = text_id
        self.setter = setter
        self.section = section
        self.default_section = default_section


class i18nManager(QObject):
    """bubble 的国际化管理器（进程级单例）。

    通过 ``i18nManager()`` 取得实例。管理器维护所有语言分区、当前选择、
    系统语言轮询、受保护键和 UI 绑定。
    """

    #: 语言分区切换时发出；``from_system=True`` 表示由系统语言变化触发。
    section_changed = Signal(bool)

    _instance: "i18nManager | None" = None
    SYSTEM_POLL_MS = SYSTEM_POLL_MS

    # ------------------------------------------------------------------ 单例
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self) -> None:
        if getattr(self, "_i18n_initialized", False):
            return
        super().__init__()

        self._sections: dict[str, LanguagePack] = {}
        self._builtin_keys: dict[str, frozenset[str]] = {}
        self._builtin_langs: dict[str, str] = {}
        self._protected_ids: set[str] = set()
        self._protected_pairs: set[tuple[str, str]] = set()
        self._select_section: str = SYSTEM_SECTION
        self._current_section: str | None = None
        self._system_language: str | None = get_system_language()
        self._warned: set[tuple] = set()
        self._bindings: list[_Binding] = []
        self._applying_bindings = False
        self._timer: QTimer | None = None
        self._langs = _LangsProxy(self)

        # 语言切换后自动刷新所有 bind() 目标。
        self.section_changed.connect(self._apply_bindings)

        self._load_builtins()
        self._current_section = self._resolve_current_section()
        self._i18n_initialized = True
        self._ensure_watcher()

    # ---------------------------------------------------------------- 初始化
    def _load_builtins(self) -> None:
        for section, payload in _BUILTIN_LANGUAGES.items():
            lang = normalize_language(payload.get("lang"))
            data = dict(payload.get("translations", {}))
            self._sections[section] = LanguagePack(
                self, section, lang, data, builtin=True
            )
            self._builtin_keys[section] = frozenset(data)
            if lang:
                self._builtin_langs[section] = lang

    # ---------------------------------------------------------------- 属性
    @property
    def langs(self) -> _LangsProxy:
        return self._langs

    @property
    def sections(self) -> tuple[LanguagePack, ...]:
        return tuple(self._sections.values())

    @property
    def current_section(self) -> str | None:
        self._ensure_watcher()
        return self._current_section

    @property
    def system_language(self) -> str | None:
        return self._system_language

    @property
    def select_section(self) -> str:
        return self._select_section

    @select_section.setter
    def select_section(self, value) -> None:
        self._ensure_watcher()
        if value is None:
            canonical = SYSTEM_SECTION
        else:
            text = str(value).strip()
            if not text:
                raise ValueError("select_section must not be empty")
            if text.lower() == SYSTEM_SECTION:
                canonical = SYSTEM_SECTION
            else:
                canonical = self._find_section_key(text)
                if canonical is None:
                    self._warn_once(
                        ("select", text),
                        f"Unknown section {text!r}; falling back to "
                        f"{SYSTEM_SECTION!r}.",
                    )
                    canonical = SYSTEM_SECTION
        self._select_section = canonical
        self._refresh_current_section(emit=True, from_system=False)

    # ---------------------------------------------------------------- 分区查找
    def _find_section_key(self, name: Any) -> str | None:
        if not isinstance(name, str):
            return None
        text = name.strip()
        if not text:
            return None
        if text in self._sections:
            return text

        normalized = normalize_language(text)
        alias = _LANGUAGE_ALIASES.get(text.lower())
        targets: list[str] = []
        if normalized and normalized not in targets:
            targets.append(normalized)
        if alias and alias not in targets:
            targets.append(alias)
        # 常见地区回退（如 zh_HK -> zh_TW）
        if normalized:
            extra = _LOCALE_ALIASES.get(normalized.lower())
            if extra and extra not in targets:
                targets.append(extra)

        for target in targets:
            for key, pack in self._sections.items():
                if pack._lang_norm == target:
                    return key

        # 同语言前缀匹配：en_GB -> en，zh_HK -> 第一个 zh 分区
        for target in targets:
            language = target.split("_", 1)[0]
            for key, pack in self._sections.items():
                lang_norm = pack._lang_norm
                if lang_norm and lang_norm.split("_", 1)[0] == language:
                    return key

        if alias and alias in self._sections:
            return alias
        return None

    def _lookup_pack(self, name: Any) -> LanguagePack | None:
        key = self._find_section_key(name)
        return self._sections.get(key) if key is not None else None

    def _missing_pack_message(self, name: Any) -> str:
        available = ", ".join(self._sections) or "<none>"
        return f"No language section {name!r}; available: {available}"

    def _resolve_current_section(self) -> str | None:
        if self._select_section != SYSTEM_SECTION:
            key = self._find_section_key(self._select_section)
            if key is not None:
                return key
        if self._system_language:
            key = self._find_section_key(self._system_language)
            if key is not None:
                return key
        return self._find_section_key(DEFAULT_SECTION)

    def _refresh_current_section(self, *, emit: bool,
                                 from_system: bool) -> bool:
        new_section = self._resolve_current_section()
        if new_section == self._current_section:
            return False
        self._current_section = new_section
        if emit:
            self.section_changed.emit(bool(from_system))
        return True

    def refresh_system_language(self) -> bool:
        """重新读取系统语言。

        强制语言模式下只更新系统语言缓存，不改变当前分区。返回是否因系统
        语言变化而切换了当前分区。
        """
        self._ensure_watcher()
        new_language = get_system_language()
        if new_language == self._system_language:
            return False
        self._system_language = new_language
        if self._select_section != SYSTEM_SECTION:
            return False
        return self._refresh_current_section(emit=True, from_system=True)

    def _ensure_watcher(self) -> None:
        if self._timer is not None:
            return
        if QCoreApplication.instance() is None:
            return
        timer = QTimer(self)
        timer.setInterval(self.SYSTEM_POLL_MS)
        timer.timeout.connect(self.refresh_system_language)
        timer.start()
        self._timer = timer
        # 应用可能在管理器创建之后才出现；启动轮询时补一次同步。
        self.refresh_system_language()

    # ---------------------------------------------------------------- 读取
    def get(self, id: str, section: str | None = None,
            default_section: str = DEFAULT_SECTION,
            default: Any = None) -> Any:
        """获取翻译文本。

        参数:
            id: 文本 id。
            section: 临时指定分区；``None`` 或 ``"system"`` 使用当前分区。
            default_section: 当前分区缺失时的回退分区，默认 ``"en"``。
            default: 两处都缺失时的返回值；``None`` 表示返回空字符串。

        当前分区和回退分区都没有该 id 时，向终端输出一次警告并返回
        ``default``（未显式指定则为 ``""``）。
        """
        if not isinstance(id, str) or not id:
            raise ValueError("translation id must be a non-empty str")
        self._ensure_watcher()
        if default_section is None:
            default_section = DEFAULT_SECTION
        if not isinstance(default_section, str) or not default_section:
            raise ValueError("default_section must be a non-empty str")

        if section is None or str(section).strip().lower() == SYSTEM_SECTION:
            query_key = self._current_section
        else:
            query_key = self._find_section_key(str(section))
            if query_key is None:
                self._warn_once(
                    ("get-section", str(section)),
                    f"Unknown section {section!r}; using fallback "
                    f"{default_section!r}.",
                )

        if query_key is not None:
            pack = self._sections.get(query_key)
            if pack is not None and id in pack._data:
                return pack._data[id]

        fallback_key = self._find_section_key(default_section)
        if fallback_key is None:
            self._warn_once(
                ("default-section", default_section),
                f"Default section {default_section!r} does not exist.",
            )
        elif fallback_key != query_key:
            pack = self._sections.get(fallback_key)
            if pack is not None and id in pack._data:
                return pack._data[id]

        locations = []
        if query_key is not None:
            locations.append(f"section {query_key!r}")
        if fallback_key is not None and fallback_key != query_key:
            locations.append(f"fallback {fallback_key!r}")
        where = " or ".join(locations) if locations else "any language section"
        self._warn_once(
            ("missing", query_key, fallback_key, id),
            f"Missing translation {id!r} in {where}.",
        )
        return default if default is not None else ""

    # ---------------------------------------------------------------- 写入
    def set(self, section: str, id: str, value: str) -> None:
        """设置某个分区的文本；分区不存在时自动创建。

        内置键值与受保护键会抛出 ``PermissionError``。新 id 可以写入内置
        分区（``en``/``cn``），但 ``reset()`` 会删除它们，除非先
        :meth:`add_protect`。
        """
        if not isinstance(section, str) or not section.strip():
            raise ValueError("section must be a non-empty str")
        if not isinstance(id, str) or not id:
            raise ValueError("translation id must be a non-empty str")
        if not isinstance(value, str):
            raise TypeError("translation value must be a str")
        text_section = section.strip()
        if text_section.lower() == SYSTEM_SECTION:
            raise ValueError(f"{SYSTEM_SECTION!r} is a reserved section name")

        key = self._find_section_key(text_section)
        if key is None:
            # 先检查保护，再创建分区，避免报错后留下空分区。
            self._assert_writable(text_section, id)
            key = self._create_section(text_section)
        else:
            self._assert_writable(key, id)
        self._sections[key]._data[id] = value

        self._refresh_current_section(emit=True, from_system=False)
        self._apply_bindings()

    def _create_section(self, name: str) -> str:
        text = name.strip()
        if not text:
            raise ValueError("section must not be empty")
        if text.lower() == SYSTEM_SECTION:
            raise ValueError(f"{SYSTEM_SECTION!r} is a reserved section name")
        lang = self._infer_language(text)
        self._sections[text] = LanguagePack(
            self, text, lang, {}, builtin=False
        )
        if lang is None:
            self._warn_once(
                ("section-lang", text),
                f"Section {text!r} has no Windows language name; it will not "
                "be selected automatically.",
            )
        return text

    @staticmethod
    def _infer_language(name: str) -> str | None:
        alias = _LANGUAGE_ALIASES.get(name.lower())
        if alias:
            return alias
        return normalize_language(name)

    # ---------------------------------------------------------------- 保护
    def _is_protected(self, section: str, id: str) -> bool:
        return (
            id in self._builtin_keys.get(section, ())
            or id in self._protected_ids
            or (section, id) in self._protected_pairs
        )

    def _assert_writable(self, section: str, id: str) -> None:
        if self._is_protected(section, id):
            raise PermissionError(
                f"Translation {id!r} in section {section!r} is protected and "
                "cannot be modified."
            )

    def add_protect(self, id: str, *, section: str | None = None) -> None:
        """把键名加入保护列表。

        - 不传 ``section``：全局保护该 id；所有分区（包括未来新增的分区）
          都不能再写入它。
        - 传 ``section``：只保护该分区中的该 id。

        id 在目标范围不存在时抛出 ``KeyError``。受保护的键无法被 ``set`` /
        ``add_from_json`` 修改，``reset()`` 也不会清除它们。
        """
        if not isinstance(id, str) or not id:
            raise ValueError("translation id must be a non-empty str")
        if section is None:
            exists = any(id in pack._data for pack in self._sections.values())
            if not exists:
                raise KeyError(f"Translation id {id!r} does not exist")
            self._protected_ids.add(id)
            return

        if not isinstance(section, str) or not section.strip():
            raise ValueError("section must be a non-empty str")
        key = self._find_section_key(section)
        if key is None:
            raise KeyError(f"Section {section!r} does not exist")
        if id not in self._sections[key]._data:
            raise KeyError(
                f"Translation id {id!r} does not exist in section {key!r}"
            )
        self._protected_pairs.add((key, id))

    # ---------------------------------------------------------------- 重置
    def reset(self) -> None:
        """恢复到内置键值状态。

        保护规则不会被清除；受保护的用户键会保留：

        - 内置分区恢复内置 id/文本/``lang``；用户追加的 id 未受保护则删除。
        - 用户自建分区只保留受保护的键；没有受保护键的分区整体删除。
        - 不重置 ``select_section``；若强制分区被删除则回退 ``"system"``。
        - 重新应用所有 ``bind()`` 绑定；当前分区变化时发出
          ``section_changed(False)``。
        """
        for section, builtin_payload in _BUILTIN_LANGUAGES.items():
            data = dict(builtin_payload.get("translations", {}))
            pack = self._sections.get(section)
            if pack is not None:
                for text_id, value in pack._data.items():
                    if text_id in self._builtin_keys.get(section, ()):
                        continue
                    if self._is_protected(section, text_id):
                        data[text_id] = value
            lang = normalize_language(builtin_payload.get("lang"))
            if pack is None:
                self._sections[section] = LanguagePack(
                    self, section, lang, data, builtin=True
                )
            else:
                pack._data = data
                pack._lang = lang

        for section in list(self._sections):
            if section in self._builtin_keys:
                continue
            pack = self._sections[section]
            kept = {
                text_id: value
                for text_id, value in pack._data.items()
                if self._is_protected(section, text_id)
            }
            if kept:
                pack._data = kept
            else:
                del self._sections[section]

        if self._select_section != SYSTEM_SECTION:
            key = self._find_section_key(self._select_section)
            if key is None:
                self._warn_once(
                    ("reset-select", self._select_section),
                    f"Section {self._select_section!r} was removed by reset; "
                    f"falling back to {SYSTEM_SECTION!r}.",
                )
                self._select_section = SYSTEM_SECTION
            else:
                self._select_section = key

        self._refresh_current_section(emit=True, from_system=False)
        self._apply_bindings()

    # ---------------------------------------------------------------- JSON 导入
    def add_from_json(self, source: Any, *, merge: bool = True) -> "i18nManager":
        """从 JSON 批量导入/更新语言分区。

        支持的 ``source``
        -----------------
        - JSON 字符串或 ``bytes``；
        - ``.json`` 文件路径（``str`` / ``os.PathLike``）；
        - 已解析的 ``dict``；
        - 带 ``read()`` 的文件对象。

        JSON 结构
        ---------
        ::

            {
              "cn": {
                "lang": "zh_CN",
                "translations": {
                  "app.title": "我的应用"
                }
              },
              "en": {
                "lang": "en_US",
                "translations": {
                  "app.title": "My App"
                }
              }
            }

        规则：

        - 顶层键就是 section 名；``system`` 为保留名。
        - ``lang``（同义字段 ``name``）必须是 Windows 语言格式（``zh_CN``、
          ``en_US``、``ja_JP``）；省略时若 section 名本身是语言格式则直接
          采用。
        - ``translations`` 可省略；此时除 ``lang`` / ``name`` /
          ``translations`` 外的顶层键直接作为 id。两种写法可混用，重复 id
          以 ``translations`` 为准。
        - ``merge=True``（默认）合并/覆盖已有文本；``merge=False`` 用本次
          内容替换该分区的非保护文本。内置分区不允许 ``merge=False``。
        - 写内置键、受保护键会抛出 ``PermissionError``；整份数据先校验再
          应用，失败不会留下部分修改。

        示例::

            i18n.add_from_json("langs.json")
            i18n.add_from_json({
                "fr": {"lang": "fr_FR", "app.title": "Mon application"}
            })
            i18n.add_from_json('{"ja_JP": {"app.title": "マイアプリ"}}')
        """
        data = self._read_json_source(source)
        if not isinstance(data, Mapping):
            raise ValueError(
                "i18n JSON root must be an object mapping section names to "
                "language data"
            )

        # 先完整校验并构造最终数据，再统一应用，保证原子性。
        prepared: list[dict[str, Any]] = []
        for raw_section, raw_payload in data.items():
            if not isinstance(raw_section, str) or not raw_section.strip():
                raise ValueError("section name must be a non-empty str")
            section = raw_section.strip()
            if section.lower() == SYSTEM_SECTION:
                raise ValueError(
                    f"{SYSTEM_SECTION!r} is a reserved section name"
                )
            if not isinstance(raw_payload, Mapping):
                raise ValueError(
                    f"Section {section!r} must be an object, got "
                    f"{type(raw_payload).__name__}"
                )

            raw_lang = (
                raw_payload.get("lang")
                if "lang" in raw_payload
                else raw_payload.get("name")
            )
            if raw_lang is None:
                requested_lang = None
            else:
                if not isinstance(raw_lang, str) or not raw_lang.strip():
                    raise ValueError(
                        f"Section {section!r}: lang/name must be a non-empty str"
                    )
                requested_lang = (
                    _LANGUAGE_ALIASES.get(raw_lang.strip().lower())
                    or normalize_language(raw_lang)
                )
                if requested_lang is None:
                    raise ValueError(
                        f"Section {section!r}: invalid Windows language name "
                        f"{raw_lang!r}"
                    )

            merged: dict[str, str] = {}
            for text_id, value in raw_payload.items():
                if text_id in ("lang", "name", "translations"):
                    continue
                if not isinstance(text_id, str) or not text_id:
                    raise ValueError(
                        f"Section {section!r}: translation id must be a "
                        "non-empty str"
                    )
                if not isinstance(value, str):
                    raise TypeError(
                        f"Section {section!r}, id {text_id!r}: value must be "
                        "a str"
                    )
                merged[text_id] = value

            raw_translations = raw_payload.get("translations")
            if raw_translations is not None:
                if not isinstance(raw_translations, Mapping):
                    raise ValueError(
                        f"Section {section!r}: translations must be an object"
                    )
                for text_id, value in raw_translations.items():
                    if not isinstance(text_id, str) or not text_id:
                        raise ValueError(
                            f"Section {section!r}: translation id must be a "
                            "non-empty str"
                        )
                    if not isinstance(value, str):
                        raise TypeError(
                            f"Section {section!r}, id {text_id!r}: value must "
                            "be a str"
                        )
                    merged[text_id] = value

            existing_key = section if section in self._sections else None
            if existing_key is not None:
                pack = self._sections[existing_key]
                key_for_protection = existing_key
                if existing_key in self._builtin_langs:
                    if not merge:
                        raise PermissionError(
                            f"Built-in section {existing_key!r} cannot be "
                            "replaced with merge=False."
                        )
                    if requested_lang is not None:
                        builtin_lang = self._builtin_langs[existing_key]
                        if requested_lang != builtin_lang:
                            raise PermissionError(
                                f"Built-in section {existing_key!r} language "
                                f"{builtin_lang!r} cannot be changed to "
                                f"{requested_lang!r}."
                            )
                new_lang = (
                    requested_lang
                    if requested_lang is not None
                    else pack._lang
                )
            else:
                key_for_protection = section
                new_lang = requested_lang or self._infer_language(section)

            for text_id in merged:
                if self._is_protected(key_for_protection, text_id):
                    raise PermissionError(
                        f"Translation {text_id!r} in section "
                        f"{key_for_protection!r} is protected and cannot be "
                        "modified."
                    )

            if existing_key is None:
                final_data = dict(merged)
            elif merge:
                final_data = dict(self._sections[existing_key]._data)
                final_data.update(merged)
            else:
                final_data = {
                    text_id: value
                    for text_id, value in self._sections[existing_key]._data.items()
                    if self._is_protected(existing_key, text_id)
                }
                final_data.update(merged)

            prepared.append({
                "section": section,
                "existing": existing_key is not None,
                "lang": new_lang,
                "data": final_data,
            })

        for update in prepared:
            section = update["section"]
            if update["existing"]:
                pack = self._sections[section]
                pack._data = update["data"]
                pack._lang = update["lang"]
            else:
                self._sections[section] = LanguagePack(
                    self, section, update["lang"], update["data"],
                    builtin=False,
                )
                if update["lang"] is None:
                    self._warn_once(
                        ("section-lang", section),
                        f"Section {section!r} has no Windows language name; "
                        "it will not be selected automatically.",
                    )

        self._refresh_current_section(emit=True, from_system=False)
        self._apply_bindings()
        return self

    @staticmethod
    def _read_json_source(source: Any) -> Any:
        if isinstance(source, Mapping):
            return dict(source)
        if hasattr(source, "read"):
            content = source.read()
            if isinstance(content, bytes):
                content = content.decode("utf-8-sig")
            elif isinstance(content, str):
                content = content.lstrip("\ufeff")
            return json.loads(content)
        if isinstance(source, bytes):
            return json.loads(source.decode("utf-8-sig"))
        if isinstance(source, os.PathLike):
            return json.loads(
                Path(source).read_text(encoding="utf-8-sig")
            )
        if not isinstance(source, str):
            raise TypeError(
                "add_from_json expects a JSON string, path, dict or file "
                f"object, got {type(source).__name__}"
            )

        text = source.lstrip("\ufeff")
        try:
            return json.loads(text)
        except json.JSONDecodeError as exc:
            path = Path(source)
            if path.is_file():
                return json.loads(path.read_text(encoding="utf-8-sig"))
            raise ValueError(f"Invalid i18n JSON: {exc}") from exc

    # ---------------------------------------------------------------- 绑定
    def bind(self, target: Any, id: str, setter: Any = None, *,
             section: str | None = None,
             default_section: str = DEFAULT_SECTION) -> None:
        """把文本 id 绑定到控件属性/方法，并在语言变化时自动刷新。

        ``setter`` 可以是方法名字符串或可调用对象；省略时默认使用
        ``target.setText``。例如::

            i18n.bind(label, "app.title")
            i18n.bind(button, "nav.back", "setAccessibleName")
            i18n.bind(window, "app.title", "setWindowTitle")

        目标使用弱引用保存；控件销毁后绑定会自动失效。
        """
        if not isinstance(id, str) or not id:
            raise ValueError("translation id must be a non-empty str")
        if setter is None:
            setter = "setText"
        if isinstance(setter, str):
            if not callable(getattr(target, setter, None)):
                raise TypeError(
                    f"Binding target {type(target).__name__} has no callable "
                    f"{setter!r}"
                )
        elif not callable(setter):
            raise TypeError("setter must be a method name or callable")

        try:
            ref = weakref.ref(target)
        except TypeError:
            # 极少数 __slots__ 对象不支持弱引用；退化为强引用。
            def ref(target=target):
                return target

        binding = _Binding(
            ref, id, setter, section, default_section
        )
        self._bindings.append(binding)
        if not self._apply_binding(binding):
            self._bindings.pop()
        self._ensure_watcher()

    def unbind(self, target: Any, setter: Any = None) -> None:
        """移除目标的绑定；指定 ``setter`` 时只移除对应 setter。"""
        kept: list[_Binding] = []
        for binding in self._bindings:
            bound = binding.ref()
            if bound is None:
                continue
            if bound is target and (
                setter is None or binding.setter == setter
            ):
                continue
            kept.append(binding)
        self._bindings = kept

    def _apply_binding(self, binding: _Binding) -> bool:
        target = binding.ref()
        if target is None:
            return False
        try:
            value = self.get(
                binding.id,
                section=binding.section,
                default_section=binding.default_section,
            )
            if isinstance(binding.setter, str):
                getattr(target, binding.setter)(value)
            else:
                binding.setter(value)
        except (ReferenceError, RuntimeError):
            return False
        return True

    def _apply_bindings(self) -> None:
        if self._applying_bindings:
            return
        self._applying_bindings = True
        try:
            self._bindings = [
                binding for binding in self._bindings
                if self._apply_binding(binding)
            ]
        finally:
            self._applying_bindings = False

    # ---------------------------------------------------------------- 告警
    def _warn_once(self, key: tuple, message: str) -> None:
        if key in self._warned:
            return
        self._warned.add(key)
        _warn(message)


# ---------------------------------------------------------------------------
# 旧版 API 兼容
# ---------------------------------------------------------------------------

def get_lang(id, source=None, lang=None, default=""):
    """兼容旧版 ``get_lang``。

    新代码请使用 ``i18nManager().get(...)``。``source`` 仍支持旧版
    ``[{"lang_id": 0, "lang_package": {...}}, ...]`` 格式；``lang`` 在
    新模式下作为 section 名使用。
    """
    source = source or DEFAULT_SOURCE
    lang = lang or DEFAULT_LANG

    if source:
        try:
            lang_package = {}
            default_package = {}
            for item in source:
                if item.get("lang_id") == 0:
                    default_package = item.get("lang_package", {})
                if item.get("lang_id") == lang:
                    lang_package = item.get("lang_package", {})
            if id in lang_package:
                return lang_package[id]
            if id in default_package:
                return default_package[id]
        except (AttributeError, TypeError):
            pass
        _warn(f"Legacy i18n source lookup failed for {id!r}; returning default.")
        return default

    return i18nManager().get(
        id,
        section=lang,
        default=default if default != "" else None,
    )
