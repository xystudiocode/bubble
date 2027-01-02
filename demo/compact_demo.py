# ==== DEMO ====
"""只使用 ``TitleBarWindow`` 窗口级玻璃的精简示例（不需要 NavigationView）。

运行::

    python demo/compact_demo.py

透明效果完全由 ``TitleBarWindow.setGlassBackdrop("thin")`` 提供：整窗背板铺
配置里的 ``sidebar`` item 材质，标题栏透出同一块玻璃；没有添加侧边栏组件时，
内容区也直接画在窗口背板上（见 ``TitleBarWindow.contentGlassStyle()``）。
内容控件放进 ``self.body_layout``（``self.body`` 是窗口的内容区容器），
**不要**再对窗口本身调用 ``setLayout()``。
"""

import sys

from PySide6.QtWidgets import (
    QApplication
)

from bubble.color_manager import ColorModeManager
from bubble.navigate import (
    apply_glass_theme,
    TitleBarWindow,
)

class DemoWindow(TitleBarWindow):
    """自定义标题栏 + 窗口级玻璃：整窗接入 ColorModeManager。"""

    def __init__(self, manager: ColorModeManager):
        super().__init__()
        self._manager = manager

        manager.theme_changed.connect(self._on_theme_changed)
        self._apply_color_theme()

    def _on_theme_changed(self, dark: bool) -> None:
        self._apply_color_theme()

    def _apply_color_theme(self) -> None:
        """重建 QSS / 玻璃 / 标题栏配色。"""
        # 按当前主题切换玻璃的 _dark / _light 变体，并刷新窗口玻璃。
        apply_glass_theme(self._manager.is_dark())
        self._apply_glass()
        self.update()

    def _apply_glass(self) -> None:
        """应用整窗玻璃（无侧边栏时内容区与标题栏是同一块玻璃）。"""
        self.setGlassBackdrop("thin")


def main() -> int:
    app = QApplication(sys.argv)

    manager = ColorModeManager()
    window = DemoWindow(manager)
    window.show()
    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
