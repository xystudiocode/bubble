"""ColorModeManager Demo：颜色托管最小示例。

运行::

    python demo/color_manager.py

用户端接入只需要::

    manager = ColorModeManager()
    uiml.set_style(button, 'accent')             # 主题色按钮
    uiml.set_style(button, 'noBg')               # 无背景 / 无边框按钮
    uiml.set_style(button, 'noBg accent-fore')   # 无背景 + 主题色文字
    ToggleSwitch(checked=True)                   # 打开态自动使用主题色
"""

from PySide6.QtWidgets import (
    QApplication,QLabel,QVBoxLayout,
    QWidget,QHBoxLayout,QLineEdit,
    QPushButton
)

import sys
import uiml

from bubble.color_manager import ColorModeManager
from bubble.widgets import ToggleSwitch


class DemoWindow(QWidget):
    """展示主题色、明暗切换、palette 与三种 QPushButton 样式的效果。"""

    def __init__(self, manager: ColorModeManager):
        super().__init__()
        self._manager = manager
        self.setWindowTitle("ColorModeManager Demo")
        self.resize(420, 420)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(24, 24, 24, 24)
        layout.setSpacing(10)

        layout.addWidget(QLabel("ToggleSwitch"))
        layout.addWidget(ToggleSwitch(checked=True))
        layout.addWidget(ToggleSwitch(checked=False))

        widget = ToggleSwitch(checked=True)
        widget.setEnabled(False)
        layout.addWidget(widget)

        widget2 = ToggleSwitch(checked=False)
        widget2.setEnabled(False)
        layout.addWidget(widget2)

        layout.addSpacing(8)
        layout.addWidget(QLabel("QPushButton "))
        for text, style in (
            ("Default accent button", "accent"),
            ("accent disabled", "accent"),
            ("noBg", "noBg"),
            ("noBg + accent-fore", "noBg accent-fore"),
            ("Default", ""),
            ("Default disabled", "")
        ):
            hlayout = QHBoxLayout()
            button = QPushButton(text)
            uiml.set_style(button, style)

            if 'disabled' in text:
                button.setEnabled(False)

            hlayout.addWidget(button, 0)
            hlayout.addStretch()
            layout.addLayout(hlayout)

        layout.addSpacing(8)
        controls = QHBoxLayout()
        for text, handler in (
            ("Light", lambda: manager.set_dark(False)),
            ("Dark", lambda: manager.set_dark(True)),
            ("Using System", lambda: manager.follow_system()),
            ("Windows Accent", lambda: manager.use_windows_accent()),
        ):
            button = QPushButton(text)
            uiml.set_style(button, "noBg")
            button.clicked.connect(handler)
            controls.addWidget(button)
        layout.addLayout(controls)

        layout.addWidget(QLabel("Accent (RGB hex)"))
        accent_row = QHBoxLayout()
        self._hex_input = QLineEdit(manager.light_accent.name())
        self._hex_input.setPlaceholderText("#7046DC")
        self._hex_input.editingFinished.connect(self._apply_hex)
        accent_row.addWidget(self._hex_input, 1)

        apply_button = QPushButton("Apply")
        uiml.set_style(apply_button, "accent")
        apply_button.clicked.connect(self._apply_hex)
        accent_row.addWidget(apply_button)

        reset_button = QPushButton("Reset")
        uiml.set_style(reset_button, "noBg")
        reset_button.clicked.connect(self._reset_accent)
        accent_row.addWidget(reset_button)
        layout.addLayout(accent_row)

        self._status = QLabel()
        layout.addWidget(self._status)
        layout.addStretch(1)

        manager.theme_changed.connect(self._sync_status)
        manager.accent_changed.connect(self._sync_accent_input)
        manager.accent_changed.connect(self._sync_status)
        manager.system_theme_changed.connect(self._sync_status)
        self._sync_status()

    def _apply_hex(self) -> None:
        try:
            self._manager.set_accent(self._hex_input.text())
        except ValueError:
            self._hex_input.setText(self._manager.light_accent.name())
            self._hex_input.selectAll()

    def _reset_accent(self) -> None:
        self._manager.reset_accent()

    def _sync_accent_input(self, *_args) -> None:
        self._hex_input.setText(self._manager.light_accent.name())

    def _sync_status(self, *_args) -> None:
        mode = "Dark" if self._manager.is_dark() else "Light"
        system = "Dark" if self._manager.system_is_dark() else "Light"
        self._status.setText(
            f"Now: {mode} · System: {system} · accent {self._manager.accent.name()}"
        )


def main() -> int:
    app = QApplication(sys.argv)
    manager = ColorModeManager()  # 自动安装主题 qss / palette
    window = DemoWindow(manager)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
