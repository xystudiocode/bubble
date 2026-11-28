# ==== DEMO ====
"""NavigationView + ColorModeManager 示例。

运行::

    python demo/navigate.py

侧边栏（玻璃、菜单行、指示器、滚动条）、标题栏导航按钮和内容区
（卡片、标题、正文、输入框、按钮）都从 :class:`ColorModeManager`
取色；系统明暗或手动切换时整窗一起更新。
"""

import sys

import uiml

import bubble.navigate as navmod
from bubble.QUI import *
from bubble.color_manager import ColorModeManager
from bubble.navigate import (
    NavigationView,
    TitleBarWindow,
)

#: 玻璃材质不在这里写死：``bubble.glasskit.config.backdrop`` 里的 ``normal`` /
#: ``thin`` 配置各带 ``_dark`` / ``_light`` 两套 item，
#: ``navmod.apply_glass_theme()`` 按 ColorModeManager 的主题切换变体，窗口 /
#: 侧边栏 / 内容卡片都跟着变。


def _rgba(color, alpha: int) -> str:
    """把颜色转成带透明度的 QSS rgba()。"""
    value = QColor(color)
    value.setAlpha(max(0, min(255, int(alpha))))
    return (f"rgba({value.red()}, {value.green()}, "
            f"{value.blue()}, {value.alpha()})")


def _demo_qss(manager: ColorModeManager) -> str:
    """由颜色托管服务生成整窗 QSS。"""
    colors = manager.palette()
    accent = colors.accent
    foreground = colors.foreground
    dark = manager.is_dark()

    if dark:
        hover_bg = "#2D2D2D"
        pressed_bg = "#292929"
        selected_bg = "#2D2D2D"
        selected_hover_bg = "#292929"
        selected_pressed_bg = "#2D2D2D"
    else:
        hover_bg = "#EAEAEA"
        pressed_bg = "#EDEDED"
        selected_bg = "#EDEDED"
        selected_hover_bg = "#EDEDED"
        selected_pressed_bg = "#EAEAEA"

    pressed_text = _rgba(foreground, 0x99)

    app_palette: QPalette = QApplication.instance().palette()
    base = app_palette.color(QPalette.Base)

    return f"""
NavigationView {{
    qproperty-selectedBg: {selected_bg};
    qproperty-selectedHoverBg: {selected_hover_bg};
    qproperty-selectedPressedBg: {selected_pressed_bg};
    qproperty-hoverBg: {hover_bg};
    qproperty-pressedBg: {pressed_bg};
    qproperty-textColor: {foreground.name()};
    qproperty-pressedText: {pressed_text};
    qproperty-separatorColor: {_rgba(foreground, 0x66)};
    qproperty-dividerColor: {_rgba(foreground, 0x33)};
    qproperty-indicatorColor: {accent.name()};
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
    qproperty-tipBgColor: {base.name()};
    qproperty-tipTextColor: {foreground.name()};
    qproperty-tipRadius: 8;
    qproperty-tipPaddingX: 6;
    qproperty-tipPaddingY: 6;
    qproperty-tipFontSize: 14;
    qproperty-tipDelayMs: 1000;
    qproperty-tipFadeMs: 250;
    qproperty-tipOffsetX: 0;
    qproperty-tipOffsetY: -36;
}}

QToolTip {{
    background-color: {base.name()};
    color: {foreground.name()};
    border: 1px solid {_rgba(foreground, 0x33)};
    padding: 4px 8px;
}}

_CapsuleScrollBar {{
    qproperty-barColor: {_rgba(foreground, 0x66)};
}}

QLabel#DemoHeading {{
    color: {foreground.name()};
    font-size: 26px;
    font-family: "Segoe UI Variable Display", "Segoe UI";
}}

QLabel#DemoText {{
    color: {_rgba(foreground, 0xB0)};
    font-size: 13px;
    font-family: "Segoe UI Variable Text", "Segoe UI";
}}

QTextEdit#DemoTextEdit {{
    background-color: {base.name()};
    color: {foreground.name()};
    border: 1px solid {_rgba(foreground, 0x33)};
    border-radius: 8px;
    padding: 8px;
    font-size: 13px;
    font-family: "Segoe UI Variable Text", "Segoe UI";
}}

QWidget#DemoBody {{
    background: transparent;
}}
"""


def _page(title: str, text: str) -> QVBoxLayout:
    """Demo 用的简单页面布局；文字颜色交给应用 QSS。"""
    box = QVBoxLayout()
    head = QLabel(title)
    head.setObjectName("DemoHeading")
    body = QLabel(text)
    body.setObjectName("DemoText")
    body.setWordWrap(True)
    box.addWidget(head)
    box.addWidget(body)
    box.addStretch(1)
    return box


def _demo_icon() -> QIcon:
    """画一个简单的 16x16 应用图标（蓝色圆角方块 + 白色窗口图案）。"""
    pixmap = QPixmap(64, 64)
    pixmap.fill(Qt.transparent)
    painter = QPainter(pixmap)
    try:
        painter.setRenderHint(QPainter.Antialiasing, True)
        gradient = QLinearGradient(0, 0, 64, 64)
        gradient.setColorAt(0.0, QColor("#4CC2FF"))
        gradient.setColorAt(1.0, QColor("#0067C0"))
        painter.setPen(Qt.NoPen)
        painter.setBrush(QBrush(gradient))
        painter.drawRoundedRect(QRectF(2, 2, 60, 60), 14, 14)

        painter.setBrush(QColor(255, 255, 255, 235))
        painter.drawRoundedRect(QRectF(16, 16, 32, 32), 5, 5)
        painter.setBrush(QColor("#0067C0"))
        painter.drawRoundedRect(QRectF(21, 21, 22, 7), 2, 2)
    finally:
        painter.end()
    return QIcon(pixmap)


class DemoWindow(TitleBarWindow):
    """自定义标题栏 + 内容区侧边栏：整窗接入 ColorModeManager。"""

    #: 演示里循环切换的标题栏高度（逻辑像素）
    _DEMO_HEIGHTS = (32, 40, 48, 56)

    def __init__(self, manager: ColorModeManager):
        super().__init__(title="自定义标题栏 · NavigationView 示例",
                         icon=_demo_icon(), dark=manager.is_dark(),
                         auto_theme=False)
        self._manager = manager
        #: 当前窗口玻璃配置名；None = 关闭（整窗切到节能模式，不透明）。
        self._glass_config: str | None = "normal"
        self.setMinimumSize(900, 600)
        self.resize(1180, 760)
        self._init_navigation()

        manager.theme_changed.connect(self._on_theme_changed)
        manager.accent_changed.connect(self._on_accent_changed)
        self._sync_theme_button()
        self._apply_color_theme()

    # ------------------------------------------------------------------
    # 导航（内容区侧边栏）
    # ------------------------------------------------------------------
    def _init_navigation(self) -> None:
        self._nav = NavigationView()
        # initNavigationView 会自动把 nav 加入 body_layout，并把返回/汉堡
        # 按钮迁移到 TitleBar；同时启用内容卡片玻璃与左上圆角。
        self.title_bar.initNavigationView(self._nav, move_animate_button=True)
        self.title_bar.setSubTitle(self._subtitle_text())
        self._nav.setAutoHideBack(True)

        self._nav.addNavItem("\uE80F", "主页", self._home_layout())
        self._nav.addNavItem("", "文档", _page("文档", "这里是文档内容。"))
        self._nav.addSeparator("资源")

        dev = self._nav.addNavFoldItem("\uE713", "开发")
        dev.addNavItem("\uE774", "网络", _page("网络", "网络相关设置。"))
        dev.addNavItem("\uE703", "蓝牙", _page("蓝牙", "蓝牙相关设置。"))

        self._nav.addSeparateLine()

        help_item = self._nav.addNavFoldItem(
            "\uE897", "帮助", _page("帮助", "帮助与反馈。"))
        help_item.addNavItem("\uE939", "反馈", _page("反馈", "反馈与建议。"))
        help_item.addNavItem("\uE946", "关于", _page("关于", "NavigationView 示例。"))
        self._nav.setSettingLayout(_page("设置", "应用设置。"))
        self._nav.setSelectedNavItem(0)

    # ------------------------------------------------------------------
    # 颜色托管
    # ------------------------------------------------------------------
    def _subtitle_text(self) -> str:
        mode = "深色" if self._manager.is_dark() else "浅色"
        return f"Dev · {mode}"

    def _on_theme_changed(self, dark: bool) -> None:
        self.set_dark(bool(dark))
        self._apply_color_theme()
        self._sync_theme_button()
        self._update_status()

    def _on_accent_changed(self, _accent: str) -> None:
        self._apply_color_theme()
        self._update_status()

    def _sync_theme_button(self) -> None:
        if not hasattr(self, "_theme_btn"):
            return
        self._theme_btn.setText(
            "切换为浅色" if self._manager.is_dark() else "切换为深色")

    def _toggle_theme(self) -> None:
        self._manager.set_dark(not self._manager.is_dark())

    def _sync_glass_button(self) -> None:
        if not hasattr(self, "_glass_btn"):
            return
        name = self._glass_config
        label = "关闭" if name is None else name.upper()
        self._glass_btn.setText(f"窗口玻璃：{label}")

    def _cycle_glass(self) -> None:
        """在 thin / normal / 关闭 之间循环切换窗口玻璃配置。"""
        modes = ("thin", "normal", None)
        try:
            index = modes.index(self._glass_config)
        except ValueError:
            index = -1
        self._glass_config = modes[(index + 1) % len(modes)]
        self._apply_glass()
        self._sync_glass_button()
        self._update_status()

    def _apply_color_theme(self) -> None:
        """重建 QSS、玻璃与标题栏配色。"""
        app = QApplication.instance()
        app.setStyleSheet(_demo_qss(self._manager))
        self._manager.refresh()  # 重新追加 ColorModeManager 的按钮 / Toggle 样式
        # 按当前主题把玻璃切到 _dark / _light 变体，并刷新窗口玻璃。
        navmod.apply_glass_theme(self._manager.is_dark())
        self._apply_glass()
        self._sync_glass_button()
        self._nav.refresh_theme()
        self.title_bar.setSubTitle(self._subtitle_text())
        self.title_bar.set_subtitle_color(
            "#5f5f5f" if not self._manager.is_dark() else "#cccccc")
        self.update()

    def _apply_glass(self) -> None:
        """按当前窗口玻璃配置应用整窗玻璃。

        材质来自 ``bubble.glasskit.config.backdrop`` 的 ``normal`` / ``thin``
        配置（已由 :func:`bubble.navigate.apply_glass_theme` 按主题切到
        ``_dark`` / ``_light`` 变体）：

        * 透明效果由 ``TitleBarWindow`` 自己提供，整窗背板铺 ``sidebar`` item
          的材质（标题栏一同作为玻璃），侧边栏区域直接透明；
        * 有侧边栏时内容卡片叠加 ``bg`` item 的材质；
        * “关闭”不会退回内建背板（那样侧边栏还有玻璃），而是保留窗口级玻璃
          结构并打开 glasskit 的 **节能模式**：整窗（含侧边栏）退化成不透明
          材质色。
        """
        name = self._glass_config or "normal"
        self.setGlassBackdrop(name)
        backdrop = self.glassBackdrop()
        if backdrop is not None:
            backdrop.energy.set_explicit(self._glass_config is None)
        self.title_bar.update()

    # ------------------------------------------------------------------
    # 主页：标题栏示例内容
    # ------------------------------------------------------------------
    def _home_layout(self) -> QVBoxLayout:
        page = QVBoxLayout()
        page.setContentsMargins(0, 0, 0, 0)

        body = QWidget()
        body.setObjectName("DemoBody")
        layout = QVBoxLayout(body)
        layout.setContentsMargins(28, 24, 28, 24)
        layout.setSpacing(14)

        heading = QLabel("PySide6 自定义标题栏")
        heading.setObjectName("DemoHeading")
        layout.addWidget(heading)

        description = QLabel(
            "原生窗口效果全部保留：\n"
            "· 窗口阴影 / Windows 11 圆角\n"
            "· 最小化、最大化、还原的 DWM 动画\n"
            "· 拖动标题栏移动窗口，双击最大化/还原\n"
            "· 左键图标 / 右键标题栏 / Alt+Space 弹出系统菜单\n"
            "· 双击应用图标可直接关闭窗口\n"
            "· Aero Snap / Win+方向键贴靠\n"
            "· 鼠标悬停最大化按钮出现 Windows 11 贴靠布局\n"
            "· 标题栏高度可配置（height=…，按钮命中区域同步）\n"
            "· 窗口玻璃可切换（THIN / NORMAL / 关闭）")
        description.setObjectName("DemoText")
        description.setWordWrap(True)
        layout.addWidget(description)

        self._text_edit = QTextEdit(body)
        self._text_edit.setObjectName("DemoTextEdit")
        self._text_edit.setReadOnly(True)
        self._text_edit.setPlainText(
            "标题栏的按钮走 Windows 原生非客户区命中测试：\n"
            "    WM_NCHITTEST -> HTMINBUTTON / HTMAXBUTTON / HTCLOSE\n"
            "悬停时系统会自动提供 Windows 11 贴靠布局；\n"
            "点击由组件自己 SetCapture + WM_SYSCOMMAND 触发，\n"
            "既保证最小化/最大化可靠，也避免 DefWindowProc 把标准\n"
            "标题栏按钮画进客户区（按下时按钮旁边出现白底按钮）。\n\n"
            "窗口本身保留了 WS_OVERLAPPEDWINDOW 样式，DWM 因此会提供\n"
            "阴影、圆角、最小化/最大化动画、任务栏预览与 Aero Snap。\n\n"
            "标题栏高度在构造时用 height=40 指定；运行时调用\n"
            "set_title_bar_height() 也会同步按钮尺寸与命中测试区域。\n\n"
            "系统菜单由 Qt 自绘（圆角/阴影/渐显），支持还原、移动、大小、\n"
            "最小化、最大化、关闭；移动/大小会进入对应的光标提示模式。")
        layout.addWidget(self._text_edit, 1)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        minimize_btn = QPushButton("最小化")
        minimize_btn.clicked.connect(self.showMinimized)
        maximize_btn = QPushButton("最大化 / 还原")
        maximize_btn.clicked.connect(
            lambda: self.showNormal() if self.isMaximized() else self.showMaximized())
        close_btn = QPushButton("关闭")
        close_btn.clicked.connect(self.close)
        self._height_btn = QPushButton(f"标题栏高度：{self.title_bar_height()}")
        self._height_btn.clicked.connect(self._cycle_title_bar_height)
        self._theme_btn = QPushButton()
        self._theme_btn.clicked.connect(self._toggle_theme)
        uiml.set_style(self._theme_btn, "accent")
        # 窗口玻璃：THIN / NORMAL / 关闭 循环切换（TitleBarWindow.setGlassBackdrop）。
        self._glass_btn = QPushButton()
        self._glass_btn.clicked.connect(self._cycle_glass)
        uiml.set_style(self._glass_btn, "noBg")

        for button in (minimize_btn, maximize_btn, close_btn,
                       self._height_btn, self._glass_btn):
            uiml.set_style(button, "noBg")
            buttons.addWidget(button)
        buttons.addWidget(self._theme_btn)
        buttons.addStretch(1)
        layout.addLayout(buttons)

        self._status = QLabel("")
        self._status.setObjectName("DemoText")
        layout.addWidget(self._status)
        self._update_status()

        page.addWidget(body, 1)
        return page

    # ------------------------------------------------------------------
    # 标题栏高度 / 状态
    # ------------------------------------------------------------------
    def _cycle_title_bar_height(self):
        """演示运行时改高度：按钮/命中区域会一起变。"""
        heights = self._DEMO_HEIGHTS
        try:
            index = heights.index(self.title_bar_height())
        except ValueError:
            index = 0
        height = heights[(index + 1) % len(heights)]
        self.set_title_bar_height(height)
        if hasattr(self, "_height_btn"):
            self._height_btn.setText(f"标题栏高度：{height}")

    def _update_status(self):
        if not hasattr(self, "_status"):
            return
        state = "最大化" if self.isMaximized() else "窗口化"
        mode = "深色" if self._manager.is_dark() else "浅色"
        glass = "关闭（节能模式）" if self._glass_config is None \
            else self._glass_config.upper()
        self._status.setText(
            f"窗口状态：{state}　标题栏高度：{self.title_bar_height()}　"
            f"当前：{mode} · 玻璃：{glass} · accent {self._manager.accent.name()}　"
            "（拖动标题栏 / 双击标题栏试试）")

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.WindowStateChange:
            self._update_status()


def main() -> int:
    app = QApplication(sys.argv)
    app.setApplicationName("Custom Titlebar + NavigationView")
    manager = ColorModeManager()
    window = DemoWindow(manager)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
