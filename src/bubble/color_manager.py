"""颜色托管：主题色、深浅色变化与内置组件样式。

用户端最小用法::

    from bubble.color_manager import ColorModeManager

    manager = ColorModeManager()          # 自动把主题色 qss / palette 装到 QApplication
    uiml.set_style(button, 'accent')      # 主题色按钮
    uiml.set_style(button, 'noBg')        # 无背景 / 无边框按钮
    uiml.set_style(button, 'noBg accent-fore')  # 无背景 + 主题色文字

    ToggleSwitch(checked=True)            # 打开状态自动使用主题色

`ColorModeManager` 不会引入 GlassKit，也不依赖其他 bubble 子模块。
"""

from __future__ import annotations

from PySide6.QtCore import (
    QObject,Signal,Qt,QEvent
)
from PySide6.QtGui import (
    QColor, QGuiApplication,
    QPalette
)
from PySide6.QtWidgets import (
    QApplication
)

import re
from dataclasses import dataclass
from enum import Enum
from deprecated import deprecated

__all__ = [
    'DEFAULT_ACCENT', 'WHITE_TEXT', 'BLACK_TEXT', 'DISABLED_ALPHA',
    'change_color_light', 'color_to_hex', 'color_to_rgba', 'ColorModeManager',
    'windows_is_dark', 'windows_accent_color', 'ColorOutputTypeEnum', 'merge_alpha',
    'color_convert'
]

DEFAULT_ACCENT = '#7046DC' #: 浅色模式主题色；深色模式由它提亮 20% 得到。
WHITE_TEXT = '#f0f0f0' #: 字色。
BLACK_TEXT = '#1a1a1a' #: 字色。
DISABLED_ALPHA = 0x99 #: 禁用态的透明度（0x99，即 60%）。

# 主题 qss 在 app 样式表中的标记，refresh() 用它做替换。
_QSS_BEGIN = '/* bubble ColorModeManager begin */'
_QSS_END = '/* bubble ColorModeManager end */'
_QSS_BLOCK_RE = re.compile(
    re.escape(_QSS_BEGIN) + r'.*?' + re.escape(_QSS_END), re.DOTALL
)

_MANAGER_ATTR = '_bubble_color_mode_manager'

# 应用 palette 使用的中性底色；主题色仍由 accent 系列控制。
_LIGHT_WINDOW = '#F3F3F3'
_LIGHT_BASE = '#FFFFFF'
_LIGHT_ALTERNATE_BASE = '#F7F7F7'
_LIGHT_BUTTON = '#FFFFFF'
_DARK_WINDOW = '#202020'
_DARK_BASE = '#272727'
_DARK_ALTERNATE_BASE = '#2D2D2D'
_DARK_BUTTON = '#333333'

def change_color_light(color: str | QColor, lighter: float) -> QColor:
    """调亮 / 调暗颜色。

    Args:
        color: 任意 Qt 可识别的颜色（``#RRGGBB``、颜色名、``QColor`` 等）。
        lighter: ``-1`` 到 ``1``。正数向白色混合（提亮），负数向黑色混合
            （压暗）；超出范围会被截断。``0`` 原样返回。

    Returns:
        新的 :class:`QColor`，保留输入颜色的 alpha。

    Raises:
        ValueError: 颜色非法。
        TypeError: ``lighter`` 不是数字。
    """
    source = QColor(color)
    if not source.isValid():
        raise ValueError(f'Invalid color: {color!r}')

    try:
        amount = float(lighter)
    except (TypeError, ValueError):
        raise TypeError('lighter must be a number between -1 and 1') from None

    amount = max(-1.0, min(1.0, amount))
    if amount >= 0:
        red = source.redF() + (1.0 - source.redF()) * amount
        green = source.greenF() + (1.0 - source.greenF()) * amount
        blue = source.blueF() + (1.0 - source.blueF()) * amount
    else:
        factor = 1.0 + amount
        red = source.redF() * factor
        green = source.greenF() * factor
        blue = source.blueF() * factor

    return QColor.fromRgbF(red, green, blue, source.alphaF())

class ColorOutputTypeEnum(Enum):
    QColorMode=0
    HEXColorMode=1
    RGBAColorMode=2

def rgb_to_hex(r: int, g: int, b: int) -> str:
    """
    将 RGB 三个 0-255 的整数转换为 HEX 颜色字符串。

    :param r: 红色通道 (0-255)
    :param g: 绿色通道 (0-255)
    :param b: 蓝色通道 (0-255)
    :return: HEX 字符串, 例如 '#FFA500'
    """
    # 参数校验
    for name, val in (('r', r), ('g', g), ('b', b)):
        if not isinstance(val, int) or not 0 <= val <= 255:
            raise ValueError(f"{name} must between 0-255, got{val!r}")

    return f"#{r:02X}{g:02X}{b:02X}"

def color_convert(color: QColor, output_type: ColorOutputTypeEnum=ColorOutputTypeEnum.RGBAColorMode) -> str:
    match output_type:
        case ColorOutputTypeEnum.RGBAColorMode:
            return f'rgba({color.red()}, {color.green()}, {color.blue()}, {color.alpha()})'
        case ColorOutputTypeEnum.HEXColorMode:
            return color.name(QColor.HexRgb).lower()
        case ColorOutputTypeEnum.QColorMode:
            raise ValueError('QColor mode is not supported in this function.')
        case _:
            raise ValueError('Invalid color mode (choose from ColorOutputTypeEnum.RGBAColormode, ColorOutputTypeEnum.HexColormode)')

def color_to_hex(color: QColor):
    return color_convert(color, output_type=ColorOutputTypeEnum.HEXColorMode)

def color_to_rgba(color):
    return color_convert(color, output_type=ColorOutputTypeEnum.RGBAColorMode)

def merge_alpha(color: QColor, alpha: int = DISABLED_ALPHA, output_type: ColorOutputTypeEnum=ColorOutputTypeEnum.RGBAColorMode) -> str:
    match output_type:
        case ColorOutputTypeEnum.RGBAColorMode:
            return f'rgba({color.red()}, {color.green()}, {color.blue()}, {int(alpha)})'
        case ColorOutputTypeEnum.HEXColorMode:
            raise ValueError('Hex color mode is not supported in this function.')
        case ColorOutputTypeEnum.QColorMode:
            return QColor(color.red(), color.green(), color.blue(), int(alpha))
        case _:
            raise ValueError('Invalid color mode (choose from ColorOutputTypeEnum.RGBAColormode, ColorOutputTypeEnum.QColorMode)')

def _normalize_accent(color: str | QColor) -> str:
    text = color if isinstance(color, QColor) else str(color).strip()
    if (
        isinstance(text, str)
        and not text.startswith('#')
        and len(text) in (6, 8)
        and all(char in '0123456789abcdefABCDEF' for char in text)
    ):
        text = '#' + text

    value = QColor(text)
    if not value.isValid():
        raise ValueError(f'Invalid theme color: {color!r}')
    return color_to_hex(value)

def windows_is_dark() -> bool | None:
    """读取 Windows 应用模式；非 Windows 或读取失败返回 ``None``。"""
    try:
        import winreg
    except ImportError:
        return None

    try:
        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize',
        ) as key:
            value, _ = winreg.QueryValueEx(key, 'AppsUseLightTheme')
    except OSError:
        return None
    return int(value) == 0

def windows_accent_color() -> QColor | None:
    """读取 Windows 主题色；非 Windows 或读取失败返回 ``None``。

    ``AccentColor`` 使用 ``0xAABBGGRR`` 字节序，``ColorizationColor``
    使用 ``0xAARRGGBB`` 字节序；两者都转换为不透明 ``QColor``。
    """
    try:
        import winreg
    except ImportError:
        return None

    def read(key_path: str, value_name: str) -> int | None:
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key_path) as key:
                value, _ = winreg.QueryValueEx(key, value_name)
        except OSError:
            return None
        return int(value) & 0xFFFFFFFF

    value = read(
        r'Software\Microsoft\Windows\CurrentVersion\Explorer\Accent',
        'AccentColor',
    )
    if value is not None:
        red = value & 0xFF
        green = (value >> 8) & 0xFF
        blue = (value >> 16) & 0xFF
        if (red, green, blue) != (0, 0, 0):
            color = QColor(red, green, blue)
            color.setAlpha(255)
            return color

    value = read(r'Software\Microsoft\Windows\DWM', 'ColorizationColor')
    if value is not None:
        color = QColor.fromRgba(value)
        if color.isValid():
            color.setAlpha(255)
            return color
    return None

@dataclass(frozen=True)
class ColorPalette:
    """当前明暗模式下的一套主题色。"""

    accent_base: QColor
    accent_hover: QColor
    accent_pressed: QColor
    accent_disabled: QColor
    accent_foreground: QColor
    accent_inverse_foreground: QColor

    accent_bg: QColor
    accent_border: QColor
    accent_darker_border: QColor

    base_window: QColor
    base_bg: QColor
    base_bg_hover: QColor
    base_bg_pressed: QColor
    base_bg_disabled: QColor
    base_bg_border: QColor
    base_bg_lighter_border: QColor
    base_bg_darker_border: QColor

    select_bg: QColor
    select_bg_hover: QColor
    select_bg_pressed: QColor

    no_bg_hover: QColor
    no_bg_pressed: QColor

    divider_color: QColor

    toggle_off_track: QColor
    toggle_off_border: QColor
    toggle_off_thumb: QColor
    toggle_off_hover: QColor
    toggle_off_pressed: QColor

    description_text_color: QColor

class ColorModeManager(QObject):
    """应用级颜色托管服务。

    同一 ``QApplication`` 只存在一个实例，``ColorModeManager()`` 始终返回
    同一个 manager。构造时会自动把主题 qss 与中性色 palette 装到应用，
    因此普通 QLabel、窗口背景、输入框等也会跟随明暗切换。
    """

    #: 深色 / 浅色变化；``True`` 表示深色。
    theme_changed = Signal(bool)
    #: 主题色基色变化（浅色模式的颜色）。
    accent_changed = Signal(str)
    #: 仅系统主题更新；手动 ``set_dark()`` 不会触发。参数为系统是否深色。
    system_theme_changed = Signal(bool)

    def __new__(cls, *args, **kwargs):
        app = QApplication.instance()
        if app is None:
            raise RuntimeError("Please create QApplication first.")

        manager = getattr(app, _MANAGER_ATTR, None)
        if manager is None:
            manager = super().__new__(cls)
            setattr(app, _MANAGER_ATTR, manager)
        return manager

    def __init__(
        self,
        accent_color: str | QColor | None = None,
        app: QApplication | None = None,
    ) -> None:
        if getattr(self, '_initialized', False):
            if accent_color is not None:
                self.set_accent(accent_color)
            return

        app = app or QApplication.instance()
        if app is None:
            raise RuntimeError("Please create QApplication first.")

        base = _normalize_accent(accent_color or DEFAULT_ACCENT)

        super().__init__()

        self._app: QApplication = app
        self._follow_system = True
        self._initialized = False
        self._applying_palette = False

        self._light_accent = base
        self._dark_accent = color_to_hex(change_color_light(base, 0.27))
        self._system_dark = self._query_dark()
        self._dark = self._system_dark

        self._initialized = True

        hints = QGuiApplication.styleHints()
        if hasattr(hints, 'colorSchemeChanged'):
            hints.colorSchemeChanged.connect(self._on_color_scheme_changed)
        self._app.paletteChanged.connect(self._on_palette_changed)
        self._app.installEventFilter(self)

        self.refresh()

    # ------------------------------------------------------------------ 明暗
    @staticmethod
    def _style_hint_dark() -> bool | None:
        scheme = QGuiApplication.styleHints().colorScheme()
        if scheme == Qt.ColorScheme.Dark:
            return True
        if scheme == Qt.ColorScheme.Light:
            return False
        return None

    @classmethod
    def _query_dark(cls) -> bool:
        # Windows 的“应用模式”以注册表为准；其他平台再看 Qt 的 colorScheme。
        registry = windows_is_dark()
        if registry is not None:
            return registry

        hint = cls._style_hint_dark()
        return bool(hint) if hint is not None else False

    def is_dark(self) -> bool:
        """当前生效的是否深色模式（手动覆盖时以覆盖值为准）。"""
        return self._dark

    def system_is_dark(self) -> bool:
        """系统当前是否深色模式（不受手动 ``set_dark()`` 影响）。"""
        return self._system_dark

    def set_dark(self, dark: bool) -> None:
        """手动切换明暗，并停止自动跟随系统。

        手动切换不会触发 :attr:`system_theme_changed`。
        """
        self._follow_system = False
        self._set_dark(bool(dark), force_refresh=True)

    def follow_system(self) -> None:
        """恢复自动跟随系统的深色 / 浅色设置。"""
        self._follow_system = True
        self._sync_system()

    def _set_dark(self, dark: bool, *, force_refresh: bool = False) -> bool:
        dark = bool(dark)
        changed = dark != self._dark
        if not changed and not force_refresh:
            return False

        self._dark = dark
        self.refresh()
        if changed:
            self.theme_changed.emit(dark)
        return changed

    def _handle_system_dark(self, system_dark: bool) -> None:
        """处理一次系统主题检测结果。"""
        system_dark = bool(system_dark)
        system_changed = system_dark != self._system_dark
        if system_changed:
            self._system_dark = system_dark

        if self._follow_system and self._dark != system_dark:
            self._set_dark(system_dark)

        if system_changed:
            self.system_theme_changed.emit(system_dark)

    def _sync_system(self) -> None:
        self._handle_system_dark(self._query_dark())

    def _on_color_scheme_changed(self, scheme) -> None:
        if scheme == Qt.ColorScheme.Dark:
            self._handle_system_dark(True)
        elif scheme == Qt.ColorScheme.Light:
            self._handle_system_dark(False)
        else:
            self._sync_system()

    def _on_palette_changed(self, _palette) -> None:
        if not self._applying_palette:
            self._sync_system()

    def eventFilter(self, watched, event) -> bool:
        if (
            watched is self._app
            and event.type() == QEvent.Type.ThemeChange
            and not self._applying_palette
        ):
            self._sync_system()
        return False

    # ------------------------------------------------------------------ 主题色
    @property
    def light_accent(self) -> QColor:
        """浅色模式主题色。"""
        return QColor(self._light_accent)

    @property
    def dark_accent(self) -> QColor:
        """深色模式主题色（浅色主题色提亮 20%）。"""
        return QColor(self._dark_accent)

    @property
    def accent(self) -> str:
        """当前明暗模式下生效的主题色。"""
        return self._dark_accent if self._dark else self._light_accent

    @property
    def foreground(self) -> QColor:
        """当前模式的正文 / 字色。"""
        return QColor(WHITE_TEXT if self._dark else BLACK_TEXT)

    @property
    def inverse_foreground(self) -> QColor:
        """当前模式的反前景色（用于 accent 按钮文字）。"""
        return QColor(BLACK_TEXT if self._dark else WHITE_TEXT)

    def set_accent(self, accent_color: str) -> None:
        """设置主题色基色，并同步更新它的明暗两套颜色。

        Args:
            accent_color: 浅色模式主题色；深色模式由它提亮 20% 得到。
        """
        base = _normalize_accent(accent_color)
        self._light_accent = base
        self._dark_accent = color_to_hex(change_color_light(base, 0.27))
        self.refresh()
        self.accent_changed.emit(base)

    def use_windows_accent(self) -> QColor:
        """把主题色设置为 Windows 主题色。

        Windows 主题色读取失败（非 Windows、注册表不可用等）时回退到
        :data:`DEFAULT_ACCENT`。返回实际使用的颜色。
        """
        color = windows_accent_color()
        if color is None:
            color = QColor(DEFAULT_ACCENT)
        self.set_accent(color.name(QColor.HexRgb))
        return color

    def reset_accent(self) -> QColor:
        """还原为默认主题色 :data:`DEFAULT_ACCENT`。"""
        self.set_accent(DEFAULT_ACCENT)
        return self._light_accent

    def _hover_color(self, accent: QColor) -> QColor:
        # 浅色模式悬浮变亮 10%；深色模式变亮 5%。
        return change_color_light(accent, -0.01 if self._dark else 0.1)

    def _pressed_color(self, accent: QColor) -> QColor:
        # 浅色模式悬浮提亮 20%；深色模式变暗 1%。
        return change_color_light(accent, -0.05 if self._dark else 0.2)

    def palette(self) -> ColorPalette:
        """当前明暗模式下的一套完整主题色。"""
        accent = self.accent
        if self._dark:
            no_bg_hover   = QColor(0, 0, 0, 16)
            no_bg_pressed = QColor(0, 0, 0, 32)
            off_track         = QColor('#1d1d1d')
            off_border        = QColor('#9b9b9b')
            off_thumb         = QColor('#cfcfcf')
            off_hover_track   = QColor('#2a2a2a')
            off_pressed_track = QColor('#303030')

            # change_color_light 本就返回 QColor，无需再 color_to_hex
            accent_bg            = change_color_light(accent, 0.05)
            accent_border        = change_color_light(accent, 0.15)
            accent_darker_border = change_color_light(accent, 0.07)

            base_color            = QColor('#272727')
            default               = QColor('#2d2d2d')
            default_hover         = QColor('#323232')
            default_pressed       = QColor('#1f1f1f')
            default_disabled      = QColor('#2a2a2a')
            default_border        = QColor('#303030')
            default_lighter_border = QColor('#9a9a9a')
            default_darker_border  = QColor('#303030')

            selected         = QColor('#2d2d2d')
            selected_hover   = QColor('#292929')
            selected_pressed = QColor('#2d2d2d')

            divider_color = QColor('#232323')

            description = QColor('#cccccc')
        else:
            no_bg_hover   = QColor(0, 0, 0, 16)
            no_bg_pressed = QColor(0, 0, 0, 32)
            off_track         = QColor('#ededed')
            off_border        = QColor('#828282')
            off_thumb         = QColor('#575757')
            off_hover_track   = QColor('#e5e5e5')
            off_pressed_track = QColor('#dcdcdc')

            accent_bg            = change_color_light(accent, -0.1)
            accent_border        = change_color_light(accent, 0.1)
            accent_darker_border = change_color_light(accent, -0.5)

            base_color            = QColor('#f9f9f9')
            default               = QColor('#fbfbfb')
            default_hover         = QColor('#f6f6f6')
            default_pressed       = QColor('#ffffff')
            default_disabled      = QColor('#f5f5f5')
            default_border        = QColor('#e5e5e5')
            default_lighter_border = QColor('#888889')
            default_darker_border  = QColor('#cccccc')

            selected         = QColor('#eaeaea')
            selected_hover   = QColor('#ededed')
            selected_pressed = QColor('#eaeaea')

            divider_color = QColor('#eaeaea')

            description = QColor('#5c5c5c')

        return ColorPalette(
            accent_base=QColor(accent),
            accent_hover=self._hover_color(accent),
            accent_pressed=self._pressed_color(accent),
            accent_disabled=change_color_light(accent, 0.3),
            accent_foreground=self.foreground,
            accent_inverse_foreground=self.inverse_foreground,

            accent_bg=accent_bg,
            accent_border=accent_border,
            accent_darker_border=accent_darker_border,

            base_window=base_color,
            base_bg=default,
            base_bg_hover=default_hover,
            base_bg_pressed=default_pressed,
            base_bg_disabled=default_disabled,
            base_bg_border=default_border,
            base_bg_darker_border=default_darker_border,
            base_bg_lighter_border=default_lighter_border,

            select_bg=selected,
            select_bg_hover=selected_hover,
            select_bg_pressed=selected_pressed,

            no_bg_hover=no_bg_hover,
            no_bg_pressed=no_bg_pressed,

            toggle_off_track=off_track,
            toggle_off_border=off_border,
            toggle_off_thumb=off_thumb,
            toggle_off_hover=off_hover_track,
            toggle_off_pressed=off_pressed_track,

            divider_color = divider_color,

            description_text_color=description
        )

    def _build_palette(self) -> QPalette:
        """当前明暗模式下用于应用级 palette 的中性色。"""
        colors = self.palette()
        foreground = colors.accent_foreground
        accent = colors.accent_base
        inverse = colors.accent_inverse_foreground

        if self._dark:
            window = QColor(_DARK_WINDOW)
            base = QColor(_DARK_BASE)
            alternate = QColor(_DARK_ALTERNATE_BASE)
            button = QColor(_DARK_BUTTON)
        else:
            window = QColor(_LIGHT_WINDOW)
            base = QColor(_LIGHT_BASE)
            alternate = QColor(_LIGHT_ALTERNATE_BASE)
            button = QColor(_LIGHT_BUTTON)

        disabled_foreground = QColor(foreground)
        disabled_foreground.setAlpha(DISABLED_ALPHA)
        disabled_accent = QColor(accent)
        disabled_accent.setAlpha(DISABLED_ALPHA)
        placeholder = QColor(foreground)
        placeholder.setAlpha(0x80)

        palette = QPalette()
        palette.setColor(QPalette.Window, window)
        palette.setColor(QPalette.WindowText, foreground)
        palette.setColor(QPalette.Base, base)
        palette.setColor(QPalette.AlternateBase, alternate)
        palette.setColor(QPalette.Text, foreground)
        palette.setColor(QPalette.Button, button)
        palette.setColor(QPalette.ButtonText, foreground)
        palette.setColor(QPalette.BrightText, QColor(WHITE_TEXT))
        palette.setColor(QPalette.ToolTipBase, base)
        palette.setColor(QPalette.ToolTipText, foreground)
        palette.setColor(QPalette.Highlight, accent)
        palette.setColor(QPalette.HighlightedText, inverse)
        palette.setColor(QPalette.Link, accent)
        palette.setColor(QPalette.LinkVisited, accent)
        palette.setColor(QPalette.PlaceholderText, placeholder)

        for role in (
            QPalette.WindowText,
            QPalette.Text,
            QPalette.ButtonText,
        ):
            palette.setColor(QPalette.Disabled, role, disabled_foreground)
        palette.setColor(QPalette.Disabled, QPalette.Highlight, disabled_accent)
        palette.setColor(QPalette.Disabled, QPalette.HighlightedText,
                         disabled_foreground)

        # 窗口失焦时保持同样的字色，避免文字突然变灰。
        for role in (
            QPalette.Window,
            QPalette.WindowText,
            QPalette.Base,
            QPalette.AlternateBase,
            QPalette.Text,
            QPalette.Button,
            QPalette.ButtonText,
            QPalette.BrightText,
            QPalette.ToolTipBase,
            QPalette.ToolTipText,
            QPalette.Highlight,
            QPalette.HighlightedText,
            QPalette.Link,
            QPalette.LinkVisited,
            QPalette.PlaceholderText,
        ):
            palette.setColor(
                QPalette.Inactive, role, palette.color(QPalette.Active, role)
            )

        return palette

    def _apply_palette(self) -> None:
        """把当前主题的中性色应用到 QApplication palette。"""
        palette = self._build_palette()
        if palette == self._app.palette():
            return

        self._applying_palette = True
        try:
            self._app.setPalette(palette)
        finally:
            self._applying_palette = False

    # ------------------------------------------------------------------ 样式
    def stylesheet(self) -> str:
        """返回当前主题对应的 qss 片段（带起止标记）。"""
        palette = self.palette()
        accent = color_to_hex(palette.accent_base)
        accent_hover = color_to_hex(palette.accent_hover)
        accent_pressed = color_to_hex(palette.accent_pressed)
        accent_foreground = color_to_hex(palette.accent_foreground)
        accent_inverse = color_to_hex(palette.accent_inverse_foreground)
        accent_disabled = color_to_rgba(palette.accent_disabled)
        accent_disabled_foreground = merge_alpha(palette.accent_foreground)
        accent_disabled_inverse = merge_alpha(palette.accent_inverse_foreground)

        # hex 类
        accent_bg             = color_to_hex(palette.accent_bg)
        accent_border         = color_to_hex(palette.accent_border)
        accent_darker_border  = color_to_hex(palette.accent_darker_border)   # 注意: palette 里叫 darker

        base_color            = color_to_hex(palette.base_window)            # base_color ← base_window
        default               = color_to_hex(palette.base_bg)
        default_hover         = color_to_hex(palette.base_bg_hover)
        default_pressed       = color_to_hex(palette.base_bg_pressed)
        default_disabled      = color_to_hex(palette.base_bg_disabled)
        default_border        = color_to_hex(palette.base_bg_border)
        default_darker_border = color_to_hex(palette.base_bg_darker_border)
        default_lighter_border= color_to_hex(palette.base_bg_lighter_border)

        selected              = color_to_hex(palette.select_bg)
        selected_hover        = color_to_hex(palette.select_bg_hover)
        selected_pressed      = color_to_hex(palette.select_bg_pressed)

        off_track             = color_to_hex(palette.toggle_off_track)
        off_border            = color_to_hex(palette.toggle_off_border)
        off_thumb             = color_to_hex(palette.toggle_off_thumb)
        off_hover_track       = color_to_hex(palette.toggle_off_hover)
        off_pressed_track     = color_to_hex(palette.toggle_off_pressed)

        # rgba 类（这两个原本就是 rgba() 字符串，带 alpha）
        no_bg_hover           = color_to_rgba(palette.no_bg_hover)
        no_bg_pressed         = color_to_rgba(palette.no_bg_pressed)

        divider_color         = color_to_rgba(palette.divider_color)

        description = color_to_hex(palette.description_text_color)

        off_disabled_track = color_to_rgba(QColor(off_track))
        off_disabled_border = color_to_rgba(QColor(off_border))
        off_disabled_thumb = color_to_rgba(QColor(off_thumb))

        mode = 'dark' if self._dark else 'light'

        return f'''{_QSS_BEGIN}
* {{
    font-size: 14px;
}}

QPushButton {{
    border-radius: 4px;
    padding: 6px 12px;

    border: 1px solid {default_border};
    border-bottom-color: {default_darker_border};
    background-color: {default};
}}

QPushButton:hover {{
    background-color: {default_hover};
}}

QPushButton:pressed {{
    background-color: {default_pressed};
    color: {accent_disabled_foreground};
}}

QPushButton:disabled {{
    background-color: {default_disabled};
    color: {accent_disabled_foreground};
}}

/* {mode} accent={accent} */
QPushButton.accent {{
    color: {accent_inverse};
    background-color: {accent_bg};

    border: 1px solid {accent_border};
    border-bottom-color: {accent_darker_border};
}}

QPushButton.accent:hover {{
    background-color: {accent_hover};
}}

QPushButton.accent:pressed {{
    background-color: {accent_pressed};
    border-color: {accent_pressed};
    color: {accent_disabled_inverse};
}}

QPushButton.accent:disabled {{
    background-color: {accent_disabled};
    border-color: {accent_disabled};
    color: {accent_disabled_inverse};
}}

QPushButton.noBg, QPushButton.no_bg {{
    background-color: transparent;
    border: none;
    color: {accent_foreground};
}}

QPushButton.noBg:hover, QPushButton.no_bg:hover {{
    background-color: {no_bg_hover};
}}

QPushButton.noBg:pressed, QPushButton.no_bg:pressed {{
    background-color: {no_bg_pressed};
}}

QPushButton.noBg:disabled, QPushButton.no_bg:disabled {{
    background-color: transparent;
    color: {accent_disabled_foreground};
}}

QPushButton.accent-fore {{
    color: {accent_bg};
}}

QPushButton.accent-fore:hover {{
    color: {accent_hover};
}}

QPushButton.accent-fore:pressed {{
    color: {accent_pressed};
}}

QPushButton.accent-fore:disabled {{
    color: {accent_disabled};
}}

ToggleSwitch {{
    qproperty-labelColor: {accent_foreground};
}}

ToggleSwitch[visualState="off"] {{
    qproperty-trackColor: {off_track};
    qproperty-borderColor: {off_border};
    qproperty-thumbColor: {off_thumb};
    qproperty-labelColor: {accent_foreground};
}}

ToggleSwitch[visualState="off-hover"] {{
    qproperty-trackColor: {off_hover_track};
    qproperty-borderColor: {off_border};
    qproperty-thumbColor: {off_thumb};
    qproperty-labelColor: {accent_foreground};
}}

ToggleSwitch[visualState="off-pressed"] {{
    qproperty-trackColor: {off_pressed_track};
    qproperty-borderColor: {off_border};
    qproperty-thumbColor: {off_thumb};
    qproperty-labelColor: {accent_foreground};
}}

ToggleSwitch[visualState="disabled-off"] {{
    qproperty-trackColor: {off_disabled_track};
    qproperty-borderColor: {off_disabled_border};
    qproperty-thumbColor: {off_disabled_thumb};
    qproperty-labelColor: {accent_disabled_foreground};
}}

ToggleSwitch[visualState="on"] {{
    qproperty-trackColor: {accent_bg};
    qproperty-borderColor: {accent};
    qproperty-thumbColor: {accent_inverse};
    qproperty-labelColor: {accent_foreground};
}}

ToggleSwitch[visualState="on-hover"] {{
    qproperty-trackColor: {accent_hover};
    qproperty-borderColor: {accent_hover};
    qproperty-thumbColor: {accent_inverse};
    qproperty-labelColor: {accent_foreground};
}}

ToggleSwitch[visualState="on-pressed"] {{
    qproperty-trackColor: {accent_pressed};
    qproperty-borderColor: {accent_pressed};
    qproperty-thumbColor: {accent_inverse};
    qproperty-labelColor: {accent_foreground};
}}

ToggleSwitch[visualState="disabled-on"] {{
    qproperty-trackColor: {accent_disabled};
    qproperty-borderColor: {accent_disabled};
    qproperty-thumbColor: {accent_disabled_inverse};
    qproperty-labelColor: {accent_disabled_foreground};
}}

NavigationView {{
    qproperty-selectedBg: {selected};
    qproperty-selectedHoverBg: {selected_hover};
    qproperty-selectedPressedBg: {selected_pressed};
    qproperty-hoverBg: {default};
    qproperty-pressedBg: {selected_hover};
    qproperty-textColor: {accent_foreground};
    qproperty-pressedText: {accent_disabled_foreground};
    qproperty-separatorColor: {merge_alpha(QColor(accent_foreground), 0x66)};
    qproperty-dividerColor: {merge_alpha(QColor(accent_foreground), 0x33)};
    qproperty-indicatorColor: {accent};
    qproperty-indicatorWidth: 2;
    qproperty-indicatorHeight: 16;
    qproperty-navItemRadius: 4;
    qproperty-flyoutRadius: 8;
    qproperty-flyoutItemRadius: 4;
}}

HighLightPanel {{
    /* 内容区只用玻璃，不再叠不透明背板。 */
    qproperty-bg_color: transparent;
    qproperty-cornerRadius: 8;
}}

HoverToolTip {{
    qproperty-tipBgColor: {base_color};
    qproperty-tipTextColor: {accent_foreground};
    qproperty-tipRadius: 8;
    qproperty-tipPaddingX: 6;
    qproperty-tipPaddingY: 6;
    qproperty-tipFontSize: 14;
    qproperty-tipDelayMs: 1000;
    qproperty-tipFadeMs: 250;
    qproperty-tipOffsetX: 0;
    qproperty-tipOffsetY: -36;
}}

_CapsuleScrollBar {{
    qproperty-barColor: {merge_alpha(QColor(accent_foreground), 0x66)};
}}

QLineEdit {{
    font-size: 14px;
    height: 30px;
    padding: 0 0 0 12px;

    background-color: {default};
    border: 1px solid {default_border};
    color: {accent_foreground};

    border-radius: 4px;
    border-bottom: 1px solid {default_lighter_border};
}}

QLineEdit:hover {{
    background-color: {default_hover};
}}

QLineEdit:focus {{
    background-color: {default_pressed};
    border-bottom: 2px solid {accent};
}}

QLineEdit:diabled {{
    background-color: {default_disabled};
}}

/* ---------- PressableRow（独立挂载）：无边框 / 透明背景，悬浮与按下只改背景 ---------- */
.PressableRowHover {{
    qproperty-bg_color: {default_hover};
}}

.PressableRowPressed {{
    qproperty-bg_color: {default_pressed};
}}

.ExpanderRowHover {{
    qproperty-bg_color: {default_hover};
    qproperty-border_bottom_color: {default_darker_border};
}}

.ExpanderRowPressed {{
    qproperty-bg_color: {base_color};
    qproperty-border_bottom_color: {default_border};
}}

.ExpanderDivider {{
    qproperty-color: {divider_color};
}}

Card {{
    qproperty-bg_color: {default};
    qproperty-border_color: {default_border}
}}

.CardSubtitle, .ExpanderSubtitle {{
    color: {accent_foreground};
}}

.CardDescription, .ExpanderDescription {{
    color: {description};
}}

.DescriptionText {{
    font-size: 12px;
    font-family: "Segoe UI", "Microsoft Yahei UI";
    color: {description} 
}}

.CaptionText {{
    font-size: 12px;
    font-family: "Segoe UI", "Microsoft Yahei UI"; 
}}

.BodyText {{
    font-size: 14px;
    font-family: "Segoe UI", "Microsoft Yahei UI";
}}

.BodyStrongText {{
    font-size: 14px;
    font-family: "Segoe UI", "Microsoft Yahei UI"; 
    font-weight: 600;
}}

.BodyLargeText {{
    font-family: "Segoe UI", "Microsoft Yahei UI"; 
    font-size: 18px; 
}}

.BodyLargeStrongText {{
    font-family: "Segoe UI", "Microsoft Yahei UI"; 
    font-size: 18px; 
    font-weight: 600;
}}

.SubtitleText {{
    font-family: "Segoe UI", "Microsoft Yahei UI"; 
    font-size: 20px; 
    font-weight: 600;
}}

.TitleText {{
    font-family: "Segoe UI", "Microsoft Yahei UI"; 
    font-size: 28px; 
    font-weight: 600;
}}

.TitleLargeText {{
    font-family: "Segoe UI", "Microsoft Yahei UI"; 
    font-size: 40px; 
    font-weight: 600;
}}

.DisplayText {{
    font-family: "Segoe UI", "Microsoft Yahei UI"; 
    font-size: 68px; 
    font-weight: 600;
}}

.CodeText {{
    font-family: "Consolas", "Courier New", Courier, monospace, sans-serif;
}}
{_QSS_END}'''

    def refresh(self) -> None:
        """把当前主题 qss 重新追加到应用样式表。

        会先移除上一次由本管理器追加的标记块，因此不会重复堆积；
        如果外部重新设置了 ``app.setStyleSheet(...)``，调用本方法即可恢复。
        """
        if not getattr(self, '_initialized', False):
            return

        self._apply_palette()

        current = self._app.styleSheet()
        base = _QSS_BLOCK_RE.sub('', current).strip()
        block = self.stylesheet()

        combined = f'{base}\n\n{block}' if base else block
        if combined != current:
            self._app.setStyleSheet(combined)

    def install(self) -> 'ColorModeManager':
        """确保主题 qss 已安装；构造函数会自动调用，通常无需手动调用。"""
        self.refresh()
        return self
