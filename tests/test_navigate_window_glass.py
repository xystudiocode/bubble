"""TitleBarWindow 窗口级玻璃（``setGlassBackdrop``）回归测试。

背景 / 约定：

* 玻璃材质来自 ``bubble.glasskit.config.backdrop`` 的具名配置：
  ``setGlassBackdrop("thin")`` 使用 ``backdrop.thin``，``"normal"`` 使用
  ``backdrop.normal``，也可以直接传 ``BackdropConfig``；
* 每个配置用 ``sidebar`` item 作为整窗背板（标题栏一同作为玻璃），用 ``bg``
  item 作为内容区材质；``getItem`` 会按当前亮暗选 ``_dark`` / ``_light``；
* ``apply_glass_theme(dark)`` 切换亮暗并刷新已创建的窗口 / 导航视图；
* ``backdrop.useConfig(...)`` 全局切换默认配置，已开启玻璃的窗口跟着换；
* 没有侧边栏组件时内容区与整窗一致，同样使用 ``sidebar`` item；
* 内建 ``GlassBackdrop`` 停用，避免同一扇窗采样两次玻璃。

使用 offscreen 平台，避免依赖显示器。
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from bubble.glasskit import (
    FrostStyle,
    GlassBackdrop,
    backdrop,
    shared_transparency_watcher,
)
from bubble.navigate import (
    NavigationView,
    TitleBarWindow,
    _TITLEBAR_DARK,
    _titlebar_stylesheet,
    apply_glass_theme,
)

_APP = None


@pytest.fixture(scope="module")
def app():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    return _APP


@pytest.fixture(scope="module", autouse=True)
def _stop_glass_workers(app):
    """本模块会创建真实玻璃窗口：结束后停掉共享的注册表监听线程。"""
    yield
    try:
        shared_transparency_watcher().stop()
    except RuntimeError:
        pass
    app.processEvents()


@pytest.fixture(autouse=True)
def _glass_state(app):
    """每个用例前后恢复全局 Glass 配置（默认配置 + 亮暗）。"""
    default = backdrop.defaultConfig
    dark = backdrop.isDark()
    try:
        yield
    finally:
        backdrop.useConfig(default)
        backdrop.setDark(dark)
        QApplication.processEvents()


class _Harness:
    """窗口 + NavigationView；可选在集成前 / 集成后开启窗口级玻璃。"""

    def __init__(self, *, glass=None, integrate: bool = True):
        self.window = TitleBarWindow(title="t", dark=True, height=48)
        self.window.resize(900, 560)
        if glass is not None:
            self.window.setGlassBackdrop(glass)
        self.nav = NavigationView()
        if integrate:
            self.window.title_bar.initNavigationView(
                self.nav, move_animate_button=True)
        self.nav.addNavItem("\uE80F", "主页", None)
        self.nav.addNavItem("\uE774", "网络", None)
        self.nav.setSelectedNavItem(0)
        self.window.show()
        QApplication.processEvents()
        self.bar = self.window.title_bar

    def close(self):
        try:
            backdrop_ = self.nav.backdrop
            if backdrop_ is not None:
                backdrop_.shutdown()
        except RuntimeError:
            pass
        self.window.close()
        for _ in range(5):
            QApplication.processEvents()


@pytest.fixture()
def harness(app):
    created = []

    def factory(**kwargs):
        h = _Harness(**kwargs)
        created.append(h)
        return h

    try:
        yield factory
    finally:
        for h in created:
            h.close()


def test_set_glass_backdrop_accepts_config_and_name(app):
    window = TitleBarWindow(title="t", height=40)
    try:
        assert window.glassBackdropConfig() is None
        # 配置名（大小写不敏感）
        window.setGlassBackdrop("THIN")
        assert window.glassBackdropConfig() is backdrop.thin
        # 配置对象
        window.setGlassBackdrop(backdrop.normal)
        assert window.glassBackdropConfig() is backdrop.normal
        # 关闭
        window.setGlassBackdrop(None)
        assert window.glassBackdropConfig() is None
    finally:
        window.close()
        QApplication.processEvents()

    with pytest.raises(ValueError):
        window.setGlassBackdrop("ultra")
    with pytest.raises(TypeError):
        window.setGlassBackdrop(42)


def test_titlebar_stylesheet_transparent_over_window_glass(app):
    glass_qss = _titlebar_stylesheet(True, glass=True)
    assert "background-color: transparent;" in glass_qss
    assert _TITLEBAR_DARK['bar'] not in glass_qss.split("QLabel")[0]

    solid_qss = _titlebar_stylesheet(True)
    assert f"background-color: {_TITLEBAR_DARK['bar']};" in solid_qss


def test_window_provides_translucent_glass_backdrop(harness):
    h = harness(glass="normal")
    backdrop_widget = h.window.glassBackdrop()

    assert isinstance(backdrop_widget, GlassBackdrop)
    assert h.window.glassBackdropConfig() is backdrop.normal
    assert h.window.glassBackdropStyles() == (
        backdrop.normal.getItem("sidebar"), backdrop.normal.getItem("bg"))
    # 整窗背板用 sidebar item 的材质（标题栏一同作为玻璃）。
    assert backdrop_widget.background_style is backdrop.normal.getItem("sidebar")
    assert h.window.testAttribute(Qt.WA_TranslucentBackground)
    assert backdrop_widget.geometry() == h.window.rect()
    # body 不再让应用 QSS 的通用背景盖住玻璃。
    assert "background: transparent" in h.window.body.styleSheet()


def test_content_uses_background_glass_with_sidebar(harness):
    h = harness(glass="normal")
    assert h.window.hasSidebar() is True
    assert h.window.contentGlassStyle() is backdrop.normal.getItem("bg")
    assert h.nav._content_card._glass_style is backdrop.normal.getItem("bg")


def test_content_uses_sidebar_glass_without_sidebar(app):
    window = TitleBarWindow(title="t", height=40, glass_backdrop="normal")
    try:
        assert window.hasSidebar() is False
        # 没有侧边栏组件：内容区与整窗一致，使用 sidebar item。
        assert window.contentGlassStyle() is backdrop.normal.getItem("sidebar")
        assert (window.glassBackdrop().background_style
                is backdrop.normal.getItem("sidebar"))
        # body 透明：内容区直接透出同一块整窗玻璃。
        assert "background: transparent" in window.body.styleSheet()
    finally:
        window.close()
        QApplication.processEvents()


def test_content_style_follows_glass_config(harness):
    h = harness(glass="thin")
    assert h.window.contentGlassStyle() is backdrop.thin.getItem("bg")
    assert h.nav._content_card._glass_style is backdrop.thin.getItem("bg")


def test_window_without_sidebar_paints_content_with_sidebar_material(app):
    window = TitleBarWindow(title="t", height=40, glass_backdrop="normal")
    window.resize(640, 420)
    window.show()
    QApplication.processEvents()
    backdrop_widget = window.glassBackdrop()
    expected = backdrop.normal.getItem("sidebar")
    # 测试里显式关闭节能回退，并等节能 -> 玻璃的淡入结束：过渡中的帧由
    # transition pixmap 直接绘制，不会调用 paint_material。
    backdrop_widget.energy.set_auto_on_focus_loss(False)
    backdrop_widget.energy.set_explicit(False)
    QTest.qWait(350)
    styles = []
    backdrop_widget.paint_material = lambda *args, **kwargs: styles.append(
        args[3] if len(args) > 3 else kwargs.get("style"))
    try:
        window.grab()
        assert styles
        assert all(style is expected for style in styles)
    finally:
        del backdrop_widget.paint_material
        window.close()
        QApplication.processEvents()


def test_titlebar_is_transparent_over_window_glass(harness):
    h = harness(glass="thin")
    bar = h.bar

    assert bar._glass_transparent is True
    assert bar._glass_style is None
    assert bar.glass_backdrop() is h.window.glassBackdrop()
    assert "background-color: transparent;" in bar.styleSheet()


def test_nav_switches_to_window_glass_after_integration(harness):
    h = harness()
    nav = h.nav
    assert nav.window_glass() is None
    assert nav._own_backdrop is not None
    assert nav.backdrop is nav._own_backdrop
    assert nav._pane.is_transparent() is False

    h.window.setGlassBackdrop("thin")
    QApplication.processEvents()
    backdrop_widget = h.window.glassBackdrop()

    assert nav.backdrop is backdrop_widget
    assert nav.window_glass() is backdrop_widget
    # 内建背板停用，避免重复采样。
    assert nav._own_backdrop is None
    # 侧边栏只保持透明；内容卡片使用 bg item 的材质。
    assert nav._pane.is_transparent() is True
    card = nav._content_card
    assert card._glass_style is backdrop.thin.getItem("bg")
    assert card.corner_patch() is False
    # 按钮 / 菜单行的玻璃来源与节能信号都换绑到窗口背板。
    for button in (nav._hamburger, nav._back):
        if button is not None:
            assert button._glass_backdrop is backdrop_widget
    row = nav._nav_items[0]._row
    assert row._glass_energy_bound is backdrop_widget.energy


def test_nav_integration_after_glass_is_enabled(harness):
    h = harness(glass="normal")
    nav = h.nav
    backdrop_widget = h.window.glassBackdrop()

    assert nav.backdrop is backdrop_widget
    assert nav._own_backdrop is None
    assert nav._pane.is_transparent() is True
    assert nav._content_card._glass_style is backdrop.normal.getItem("bg")
    assert h.bar._glass_backdrop is backdrop_widget
    assert h.bar._glass_transparent is True


def test_switching_config_reuses_same_backdrop(harness):
    h = harness(glass="thin")
    backdrop_widget = h.window.glassBackdrop()
    assert backdrop_widget.background_style is backdrop.thin.getItem("sidebar")

    h.window.setGlassBackdrop("normal")
    QApplication.processEvents()

    assert h.window.glassBackdrop() is backdrop_widget
    assert h.window.glassBackdropConfig() is backdrop.normal
    assert backdrop_widget.background_style is backdrop.normal.getItem("sidebar")
    assert h.nav._content_card._glass_style is backdrop.normal.getItem("bg")
    assert h.nav.backdrop is backdrop_widget


def test_pane_paints_no_material_but_content_card_does(harness):
    h = harness(glass="normal")
    backdrop_widget = h.window.glassBackdrop()
    calls = []
    backdrop_widget.paint_material = lambda *args, **kwargs: calls.append(args)
    try:
        # 侧边栏区域透明：不再自绘 sidebar 材质（窗口背板已经铺好）。
        h.nav._pane.grab()
        assert calls == []
        # 内容卡片仍然叠加 bg 材质。
        h.nav._content_card.grab()
        assert calls
    finally:
        del backdrop_widget.paint_material


def test_clear_glass_restores_builtin_backdrop(harness):
    h = harness(glass="normal")
    h.window.setGlassBackdrop(None)
    QApplication.processEvents()

    assert h.window.glassBackdrop() is None
    assert h.window.glassBackdropConfig() is None
    assert not h.window.testAttribute(Qt.WA_TranslucentBackground)
    assert h.window.body.styleSheet() == ""
    assert h.bar._glass_transparent is False
    assert h.bar.glass_backdrop() is None

    own = h.nav._own_backdrop
    assert isinstance(own, GlassBackdrop)
    assert h.nav.backdrop is own
    assert h.nav.window_glass() is None
    assert h.nav._pane.is_transparent() is False
    assert h.nav._content_card.corner_patch() is True
    assert h.nav._content_card._glass_style is backdrop.normal.getItem("bg")


def test_energy_mode_comes_from_window_backdrop(harness):
    h = harness(glass="normal")
    backdrop_widget = h.window.glassBackdrop()
    backdrop_widget.energy.set_auto_on_focus_loss(False)
    row = h.nav._nav_items[0]._row

    backdrop_widget.energy.set_explicit(True)
    QApplication.processEvents()
    assert row._background_color().alphaF() == pytest.approx(1.0)

    backdrop_widget.energy.set_explicit(False)
    QApplication.processEvents()
    assert row._background_color().alphaF() == pytest.approx(0.6)


def test_resize_keeps_backdrop_geometry(harness):
    h = harness(glass="normal")
    h.window.resize(1000, 620)
    QApplication.processEvents()
    assert h.window.glassBackdrop().geometry() == h.window.rect()


def test_constructor_glass_backdrop_argument(app):
    window = TitleBarWindow(title="t", height=40, glass_backdrop="thin")
    try:
        assert window.glassBackdropConfig() is backdrop.thin
        assert window.testAttribute(Qt.WA_TranslucentBackground)
        assert (window.glassBackdrop().background_style
                is backdrop.thin.getItem("sidebar"))
    finally:
        window.close()
        QApplication.processEvents()


def test_glass_config_has_light_and_dark_variants(app):
    for config, kinds in ((backdrop.normal, ("bg", "sidebar")),
                          (backdrop.thin, ("bg", "sidebar"))):
        for kind in kinds:
            dark_style = config.getItem(f"{kind}_dark")
            light_style = config.getItem(f"{kind}_light")
            assert isinstance(dark_style, FrostStyle)
            assert dark_style is not light_style
            assert dark_style.tint != light_style.tint


def test_apply_glass_theme_switches_variants(app):
    assert backdrop.isDark() is True
    assert backdrop.normal.getItem("bg") is backdrop.normal.getItem("bg_dark")

    assert apply_glass_theme(False) is True
    assert backdrop.isDark() is False
    assert backdrop.normal.getItem("bg") is backdrop.normal.getItem("bg_light")
    assert apply_glass_theme(False) is False

    assert apply_glass_theme(True) is True
    assert backdrop.normal.getItem("bg") is backdrop.normal.getItem("bg_dark")


def test_titlebar_backdrop_follows_glass_theme(harness):
    h = harness(glass="normal")
    assert h.window.glassBackdrop().background_style is backdrop.normal.getItem("sidebar")

    apply_glass_theme(False)
    QApplication.processEvents()

    backdrop_widget = h.window.glassBackdrop()
    assert backdrop_widget.background_style is backdrop.normal.getItem("sidebar")
    assert h.nav.backdrop is backdrop_widget
    assert h.nav._content_card._glass_style is backdrop.normal.getItem("bg")
    assert h.bar._glass_transparent is True
    # 只换亮暗变体，窗口玻璃结构 / 配置保持不变。
    assert h.window.glassBackdropConfig() is backdrop.normal


def test_apply_glass_theme_refreshes_standalone_navigation(app):
    nav = NavigationView()
    nav.resize(860, 560)
    nav.addNavItem("\uE80F", "主页", None)
    nav.show()
    QApplication.processEvents()
    try:
        assert nav.backdrop.background_style is backdrop.normal.getItem("bg")
        apply_glass_theme(False)
        QApplication.processEvents()
        assert nav.backdrop.background_style is backdrop.normal.getItem("bg_light")
        assert nav._content_card._glass_style is backdrop.normal.getItem("bg_light")
    finally:
        try:
            nav.backdrop.shutdown()
        except RuntimeError:
            pass
        nav.close()
        QApplication.processEvents()


def test_nav_glass_config_follows_window(harness):
    h = harness(glass="thin")
    # flyout 等材质按窗口选中的配置解析，而不是全局默认配置。
    assert h.nav.glassConfig() is backdrop.thin


def test_nav_glass_config_falls_back_to_default(app):
    nav = NavigationView()
    nav.resize(860, 560)
    nav.show()
    QApplication.processEvents()
    try:
        assert nav.glassConfig() is backdrop.materialConfig
        # useConfig(None) 关闭窗口级玻璃后，独立控件仍要用 normal 材质解析。
        backdrop.useConfig(None)
        assert nav.glassConfig() is backdrop.normalConfig
    finally:
        try:
            nav.backdrop.shutdown()
        except RuntimeError:
            pass
        nav.close()
        QApplication.processEvents()


def test_use_config_switches_open_window(harness):
    h = harness(glass="normal")
    assert h.window.glassBackdropConfig() is backdrop.normal

    backdrop.useConfig("thin")
    QApplication.processEvents()

    assert h.window.glassBackdropConfig() is backdrop.thin
    assert h.window.glassBackdrop().background_style is backdrop.thin.getItem("sidebar")
    assert h.nav._content_card._glass_style is backdrop.thin.getItem("bg")


def test_use_config_none_turns_glass_off_and_reopens(harness):
    """``useConfig(None)`` = 不用玻璃材质；换回真实配置时自动重新开启。"""
    h = harness(glass="normal")
    assert h.window.glassBackdrop() is not None

    backdrop.useConfig(None)
    QApplication.processEvents()

    assert h.window.glassBackdrop() is None
    assert h.window.glassBackdropConfig() is None
    assert not h.window.testAttribute(Qt.WA_TranslucentBackground)
    assert h.window.body.styleSheet() == ""

    backdrop.useConfig("thin")
    QApplication.processEvents()

    assert h.window.glassBackdropConfig() is backdrop.thin
    assert (h.window.glassBackdrop().background_style
            is backdrop.thin.getItem("sidebar"))
    assert h.nav._content_card._glass_style is backdrop.thin.getItem("bg")


def test_use_config_does_not_reopen_explicitly_closed_window(harness):
    h = harness(glass="normal")
    h.window.setGlassBackdrop(None)

    backdrop.useConfig("thin")
    QApplication.processEvents()

    # 用户主动关闭的窗口，不会因为全局换配置被重新打开。
    assert h.window.glassBackdrop() is None
    assert h.window.glassBackdropConfig() is None


def test_use_config_refreshes_standalone_navigation(app):
    nav = NavigationView()
    nav.resize(860, 560)
    nav.addNavItem("\uE80F", "主页", None)
    nav.show()
    QApplication.processEvents()
    try:
        assert nav.backdrop.background_style is backdrop.normal.getItem("bg")
        assert nav._content_card._glass_style is backdrop.normal.getItem("bg")

        backdrop.useConfig("thin")
        QApplication.processEvents()

        assert nav.backdrop.background_style is backdrop.thin.getItem("bg")
        assert nav._content_card._glass_style is backdrop.thin.getItem("bg")
        assert nav._content_card.corner_glass_style() is backdrop.thin.getItem("sidebar")
    finally:
        try:
            nav.backdrop.shutdown()
        except RuntimeError:
            pass
        nav.close()
        QApplication.processEvents()
