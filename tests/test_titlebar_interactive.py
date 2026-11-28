"""标题栏自定义区（``custom_layout``）控件的命中测试。

背景：``TitleBar`` 走 Windows 原生非客户区命中测试，标题栏在
``WM_NCHITTEST`` 里默认返回 ``HTCAPTION`` —— 系统会把按下当成“拖动窗口”，
Qt 里的按钮根本收不到点击。修复前只有显式设置
``widget.setProperty("titlebarInteractive", True)`` 的控件才能点，
``custom_layout`` 里直接放进去的按钮全部“按不动”。

现在的约定：

* 按钮 / 输入框 / 下拉框 / 数字框 / 滑块 / 标签页 / 滚动区等交互控件
  自动返回 ``client``（交回 Qt），不需要再手动设属性；
* 纯展示控件（``QLabel``、GAP 占位、布局容器）与空白区域仍然返回
  ``caption``，保证标题栏可以拖动 / 双击最大化；
* ``titlebarInteractive`` 仍可显式覆盖：``True`` 强制交互，``False``
  强制当作拖动区。

使用 offscreen 平台，只验证命中测试结果（不依赖真实 HWND）。
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtWidgets import (
    QApplication,
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from bubble.navigate import TitleBar, TitleBarWindow

_APP = None


@pytest.fixture(scope="module")
def app():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    return _APP


def _make_bar(app, width: int = 720) -> TitleBar:
    bar = TitleBar(title="Title", dark=True)
    bar.resize(width, bar.title_bar_height())
    return bar


def _center(bar: TitleBar, widget: QWidget) -> QPointF:
    """widget 中心点在标题栏本地坐标里的位置。"""
    top_left = widget.mapTo(bar, QPoint(0, 0))
    return QPointF(top_left.x() + widget.width() / 2.0,
                   top_left.y() + widget.height() / 2.0)


def _show(app, bar):
    bar.show()
    app.processEvents()


def test_button_in_custom_layout_is_client(app):
    """custom_layout 里直接添加的按钮：点击应交给 Qt，而不是拖动窗口。"""
    bar = _make_bar(app)
    try:
        button = QPushButton("OK")
        bar.custom_layout.addWidget(button)
        _show(app, bar)

        assert button.width() > 0
        assert bar.hit_test(_center(bar, button)) == "client"
    finally:
        bar.close()


def test_button_added_through_set_layout_is_client(app):
    """通过公共 API ``setLayout(QHBoxLayout)`` 放进去的按钮同样可以点击。"""
    bar = _make_bar(app)
    try:
        layout = QHBoxLayout()
        button = QPushButton("OK")
        layout.addWidget(button)
        bar.setLayout(layout)
        _show(app, bar)

        assert bar.customLayout() is not None
        assert bar.hit_test(_center(bar, button)) == "client"
    finally:
        bar.close()


def test_nested_button_inside_container_is_client(app):
    """按钮外面再包一层布局容器：命中最深子控件后向上找到按钮。"""
    bar = _make_bar(app)
    try:
        container = QWidget()
        QHBoxLayout(container).addWidget(QPushButton("OK"))
        bar.custom_layout.addWidget(container)
        _show(app, bar)

        button = container.findChild(QPushButton)
        assert button is not None
        assert bar.hit_test(_center(bar, button)) == "client"
    finally:
        bar.close()


@pytest.mark.parametrize("factory", [
    lambda: QPushButton("OK"),
    lambda: QLineEdit(),
    lambda: QComboBox(),
    lambda: QSpinBox(),
])
def test_interactive_controls_are_client(app, factory):
    bar = _make_bar(app)
    try:
        widget = factory()
        widget.setFixedWidth(80)
        bar.custom_layout.addWidget(widget)
        _show(app, bar)

        assert bar.hit_test(_center(bar, widget)) == "client"
    finally:
        bar.close()


def test_passive_label_and_container_stay_caption(app):
    """纯展示控件不算交互区：标题栏仍然可以拖动。"""
    bar = _make_bar(app)
    try:
        label = QLabel("Title area")
        container = QWidget()
        QVBoxLayout(container).addWidget(QLabel("nested"))
        bar.custom_layout.addWidget(label)
        bar.custom_layout.addWidget(container)
        _show(app, bar)

        assert label.focusPolicy() == Qt.NoFocus
        assert bar.hit_test(_center(bar, label)) == "caption"
        # 容器本身（不是里面的 label）也是拖动区。
        assert bar.hit_test(_center(bar, container)) == "caption"
    finally:
        bar.close()


def test_empty_custom_area_is_caption(app):
    """自定义区空白处仍然是拖动 / 双击最大化区域。"""
    bar = _make_bar(app)
    try:
        button = QPushButton("OK")
        bar.custom_layout.addWidget(button)
        bar.custom_layout.addStretch(1)
        _show(app, bar)

        area = bar._custom_area
        empty = area.mapTo(bar, QPoint(area.width() - 4, area.height() // 2))
        assert bar.hit_test(QPointF(empty)) == "caption"
    finally:
        bar.close()


def test_property_false_opts_out_of_interaction(app):
    """显式 ``titlebarInteractive=False``：按钮也被当作拖动区。"""
    bar = _make_bar(app)
    try:
        button = QPushButton("Drag me")
        button.setProperty("titlebarInteractive", False)
        bar.custom_layout.addWidget(button)
        _show(app, bar)

        assert bar.hit_test(_center(bar, button)) == "caption"
    finally:
        bar.close()


def test_property_true_enables_custom_widget(app):
    """没有焦点策略的自绘控件用属性强制交互。"""
    bar = _make_bar(app)
    try:
        widget = QWidget()
        widget.setFixedSize(60, 24)
        widget.setProperty("titlebarInteractive", True)
        bar.custom_layout.addWidget(widget)
        _show(app, bar)

        assert bar.hit_test(_center(bar, widget)) == "client"
    finally:
        bar.close()


def test_window_custom_layout_button_is_client(app):
    """窗口集成路径（uiml 的 titlebar_content 就是这样加的）同样生效。"""
    window = TitleBarWindow(title="T")
    window.resize(800, 480)
    try:
        button = QPushButton("OK")
        window.title_bar.custom_layout.addWidget(button)
        window.show()
        app.processEvents()

        assert window.title_bar.hit_test(
            _center(window.title_bar, button)) == "client"
    finally:
        window.close()
