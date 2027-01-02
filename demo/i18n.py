"""i18nManager Demo：不重启切换语言。

运行::

    python demo/i18n.py

窗口内所有文本（标题、导航项、内置设置项、标题栏系统菜单）都通过
``i18n.bind`` 或内置语言库获取。切换下拉框时只改一行
``i18n.select_section``，文本自动刷新。
"""

from PySide6.QtWidgets import (
    QApplication,QLabel,QVBoxLayout,
    QComboBox
)
import sys

import uiml
from bubble.uiml import register_parser
from bubble.navigate import *
from bubble.i18n import i18nManager

i18n = i18nManager()
register_parser(i18n)

# 用户自定义语言数据：向内置 cn / en 分区追加 demo.* 键。
i18n.add_from_json(
    """
    {
      "cn": {
        "lang": "zh_CN",
        "translations": {
          "demo.title": "i18n 示例",
          "demo.subtitle": "无需重启切换语言",
          "demo.heading": "运行时切换语言",
          "demo.description": "切换下拉框后，标题、导航项和内置菜单会立即更新。",
          "demo.home": "主页",
          "demo.about": "关于",
          "demo.follow_system": "跟随系统",
          "demo.english": "English",
          "demo.chinese": "中文",
          "demo.status": "当前分区：{section}（from_system={from_system}）"
        }
      },
      "en": {
        "lang": "en_US",
        "translations": {
          "demo.title": "i18n Demo",
          "demo.subtitle": "Switch language without restarting",
          "demo.heading": "Runtime language switching",
          "demo.description": "Change the combo box and titles, navigation items and built-in menus update immediately.",
          "demo.home": "Home",
          "demo.about": "About",
          "demo.follow_system": "Follow system",
          "demo.english": "English",
          "demo.chinese": "中文",
          "demo.status": "Current section: {section} (from_system={from_system})"
        }
      }
    }
    """
)

DEMO_QSS = """
QLabel#DemoHeading {
    color: #f5f5f5;
    font-size: 26px;
    font-weight: 600;
}
QLabel#DemoText {
    color: #bdbdbd;
    font-size: 14px;
}
QComboBox {
    color: #f5f5f5;
    background: #2d2d2d;
    border: 1px solid #3a3a3a;
    border-radius: 6px;
    padding: 6px 10px;
}
QComboBox QAbstractItemView {
    color: #f5f5f5;
    background: #2d2d2d;
    selection-background-color: #3a3a3a;
}
"""

class DemoWindow(TitleBarWindow):
    """最小示例：用 bind 绑定文本，用 select_section 切换语言。"""

    def __init__(self):
        super().__init__(title=i18n.get("demo.title"), dark=True, auto_theme=False)
        self.setMinimumSize(760, 520)
        self.resize(980, 640)

        self._title_bar = self.title_bar
        i18n.bind(self, "demo.title", "setWindowTitle")
        i18n.bind(self._title_bar, "demo.title", "set_title")
        i18n.bind(self._title_bar, "demo.subtitle", "setSubTitle")

        self._nav = NavigationView()
        self._title_bar.initNavigationView(self._nav, move_animate_button=True)
        self._nav.setAutoHideBack(True)

        home_item = self._nav.addNavItem("\uE80F", "", self._home_layout())
        i18n.bind(home_item, "demo.home", "setName")
        about_item = self._nav.addNavItem(
            "\uE946", "", self._simple_page("demo.about"))
        i18n.bind(about_item, "demo.about", "setName")
        self._nav.setSelectedNavItem(0)

        i18n.section_changed.connect(self._on_section_changed)
        self._sync_language_box()
        self._update_status(False)

    # ------------------------------------------------------------------ 页面
    def _home_layout(self) -> QVBoxLayout:
        page = QVBoxLayout()
        page.setContentsMargins(28, 24, 28, 24)
        page.setSpacing(12)

        self._heading = QLabel()
        self._heading.setObjectName("DemoHeading")
        i18n.bind(self._heading, "demo.heading")
        page.addWidget(self._heading)

        self._description = QLabel()
        self._description.setObjectName("DemoText")
        self._description.setWordWrap(True)
        i18n.bind(self._description, "demo.description")
        page.addWidget(self._description)

        self._language_box = QComboBox()
        for section, text_id in (
            ("system", "demo.follow_system"),
            ("cn", "demo.chinese"),
            ("en", "demo.english"),
        ):
            self._language_box.addItem(i18n.get(text_id), section)
        self._language_box.currentIndexChanged.connect(self._switch_language)
        page.addWidget(self._language_box)

        self._status = QLabel()
        self._status.setObjectName("DemoText")
        page.addWidget(self._status)
        page.addStretch(1)
        return page

    def _simple_page(self, text_id: str) -> QVBoxLayout:
        uiml_code = f"""
        <layout direction='v' init_steps=[{{'name': 'setContentsMargins', 'args': (28, 24, 28, 24)}}]>
            <QLabel lang_binds={{'{text_id}': None}} init_steps=[{{'name': 'setObjectName', 'args': ("DemoText",)}},{{'name': 'setWordWrap', 'args': (True,)}}] />
        </layout>
        """
        page = uiml.UIMLLayout(uiml.compile_ui(uiml.xml_parse(uiml_code))).show()
        return page

    # ------------------------------------------------------------------ 切换
    def _switch_language(self, index: int) -> None:
        if index < 0:
            return
        i18n.select_section = self._language_box.itemData(index)

    def _sync_language_box(self) -> None:
        if not hasattr(self, "_language_box"):
            return
        current = i18n.select_section
        for index in range(self._language_box.count()):
            if self._language_box.itemData(index) == current:
                self._language_box.blockSignals(True)
                self._language_box.setCurrentIndex(index)
                self._language_box.blockSignals(False)
                return

    def _on_section_changed(self, from_system: bool) -> None:
        self._sync_language_box()
        self._update_status(from_system)

    def _update_status(self, from_system: bool) -> None:
        if not hasattr(self, "_status"):
            return
        # 演示 section_changed(from_system) 参数；文本本身也可以用 bind。
        template = i18n.get("demo.status")
        self._status.setText(template.format(
            section=i18n.current_section or "-",
            from_system=from_system,
        ))


def main() -> int:
    app = QApplication(sys.argv)
    app.setStyleSheet(DEMO_QSS)
    window = DemoWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
