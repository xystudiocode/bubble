"""NavigationView 按 ESC 不应隐藏自身的回归测试。

背景：``NavigationView`` 继承 ``GlassWindowBase``，基类把 ESC 当作“关闭
窗口”（``_GlassHostMixin.keyPressEvent``）。但侧边栏通常被内嵌到标题栏
窗口里（demo / Gallery 都是这种用法），焦点在侧边栏行或内容页子控件上
按 ESC 时，按键冒泡到 ``NavigationView``，``close()`` 对子控件只是隐藏，
标题栏里的汉堡按钮仍然指向这个隐藏实例，用户只能重启应用才能恢复。

约定：
* 内嵌使用时 ESC 不关闭 ``NavigationView``，只收起已打开的浮层；
* 作为顶层窗口独立运行时保留 ESC 关闭窗口的 glasskit 约定。

使用 offscreen 平台，避免依赖显示器。
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QLineEdit,
    QMainWindow,
    QVBoxLayout,
    QWidget,
)

from bubble.glasskit import shared_transparency_watcher
from bubble.navigate import NavigationView, TitleBarWindow

_APP = None


@pytest.fixture(scope="module")
def app():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    return _APP


@pytest.fixture(scope="module", autouse=True)
def _stop_glass_workers(app):
    """本模块会创建玻璃视图：结束后停掉共享的注册表监听线程。"""
    yield
    try:
        shared_transparency_watcher().stop()
    except RuntimeError:
        pass
    app.processEvents()


def _make_page() -> tuple[QWidget, QLineEdit]:
    page = QWidget()
    layout = QVBoxLayout(page)
    edit = QLineEdit()
    layout.addWidget(edit)
    return page, edit


def test_embedded_nav_stays_visible_on_escape(app):
    """内嵌在普通窗口里，焦点在导航视图上按 ESC 不会隐藏它。"""
    window = QMainWindow()
    central = QWidget()
    layout = QVBoxLayout(central)
    layout.setContentsMargins(0, 0, 0, 0)
    window.setCentralWidget(central)

    nav = NavigationView()
    layout.addWidget(nav)
    page, _edit = _make_page()
    nav.addNavItem("\uE80F", "Home", page)
    nav.setSelectedNavItem(0)
    window.resize(1200, 800)
    window.show()
    app.processEvents()

    try:
        assert nav.isVisible()
        nav.setFocus()
        app.processEvents()
        QTest.keyClick(nav, Qt.Key_Escape)
        app.processEvents()
        assert nav.isVisible()
        assert not nav.isHidden()
    finally:
        window.close()
        app.processEvents()


def test_embedded_nav_stays_visible_when_child_handles_escape(app):
    """焦点在内容页子控件上，ESC 冒泡到 NavigationView 也不会隐藏它。"""
    window = QMainWindow()
    central = QWidget()
    layout = QVBoxLayout(central)
    layout.setContentsMargins(0, 0, 0, 0)
    window.setCentralWidget(central)

    nav = NavigationView()
    layout.addWidget(nav)
    page, edit = _make_page()
    nav.addNavItem("\uE80F", "Home", page)
    nav.setSelectedNavItem(0)
    window.resize(1200, 800)
    window.show()
    app.processEvents()

    try:
        edit.setFocus()
        app.processEvents()
        QTest.keyClick(edit, Qt.Key_Escape)
        app.processEvents()
        assert nav.isVisible()
        assert not nav.isHidden()
    finally:
        window.close()
        app.processEvents()


def test_nav_embedded_in_titlebar_window_stays_visible_on_escape(app):
    """demo / Gallery 的用法：NavigationView 集成进 TitleBarWindow。"""
    window = TitleBarWindow(title="esc test", dark=True)
    window.resize(1180, 760)
    nav = NavigationView()
    window.title_bar.initNavigationView(nav)
    page, edit = _make_page()
    nav.addNavItem("\uE80F", "Home", page)
    nav.setSelectedNavItem(0)
    window.show()
    app.processEvents()

    try:
        assert not nav.isWindow()
        assert window.isAncestorOf(nav)
        edit.setFocus()
        app.processEvents()
        QTest.keyClick(edit, Qt.Key_Escape)
        app.processEvents()
        assert nav.isVisible()
        assert not nav.isHidden()
    finally:
        window.close()
        app.processEvents()


def test_standalone_nav_still_closes_on_escape(app):
    """独立顶层运行时保留 ESC 关闭窗口的约定。"""
    nav = NavigationView()
    page, _edit = _make_page()
    nav.addNavItem("\uE80F", "Home", page)
    nav.setSelectedNavItem(0)
    nav.show()
    app.processEvents()

    try:
        assert nav.isWindow()
        QTest.keyClick(nav, Qt.Key_Escape)
        app.processEvents()
        assert not nav.isVisible()
    finally:
        nav.close()
        app.processEvents()
