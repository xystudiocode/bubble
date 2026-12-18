"""GalleryCard / LinkCard 两层卡片。

* GalleryCard 挂载任意 layout，默认没有玻璃：只有圆角底色 + 外阴影；
  主题用 GalleryCardTheme / dict 自定义（key 为 mode_part_status，如
  light_border_pressed，共 12 项）；addGlassBrush() 才叠玻璃材质。
* GalleryCard 默认不可点击（clickable=False）：不进入悬浮 / 按下态；
  LinkCard 只负责把链接卡片的 layout 应用到 GalleryCard，并默认打开
  clickable；关掉后不再发 clicked。
* 首页卡片的 blur_source 是 _HomeBanner 自己（Hero + Hero 下方页面玻璃的
  合成图），模糊底图覆盖卡片全高，不会再在 Hero 底边（卡片 80% 高度线）截断。
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from PySide6.QtCore import QPoint, QPointF, Qt
from PySide6.QtGui import QColor, QEnterEvent, QPainter
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QGraphicsDropShadowEffect,
    QLabel,
    QVBoxLayout,
    QWidget,
)

_APP = None


@pytest.fixture(scope="module")
def app():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    return _APP


@pytest.fixture(scope="module")
def gallery(app):
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "gallery" / "main.py"
    spec = importlib.util.spec_from_file_location(
        "bubble_gallery_main_card_test", path
    )
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module", autouse=True)
def _stop_watcher(app):
    yield
    try:
        from bubble.glasskit import shared_transparency_watcher

        shared_transparency_watcher().stop()
    except RuntimeError:
        pass
    app.processEvents()


class _HalfBlackWhite(QWidget):
    """左黑右白的源控件，用来观察模糊有没有真的发生。"""

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        half = self.width() // 2
        painter.fillRect(0, 0, half, self.height(), QColor("#000000"))
        painter.fillRect(half, 0, self.width() - half, self.height(),
                         QColor("#ffffff"))
        painter.end()


def _clear_glass(gallery, blur: int):
    return gallery.FrostStyle(
        tint="#000000", opacity=0, blur=blur, frost=0, noise=0, sheen=0,
        saturation=100, brightness=100, border=0, radius=0, vignette=0,
    )


def _gallery_window(gallery):
    """按真实 Gallery 入口建主窗口（UIML 里的表达式需要 gallery 的命名空间）。"""
    ns = globals()
    for name in dir(gallery):
        if not name.startswith("__"):
            ns.setdefault(name, getattr(gallery, name))
    window_layout = gallery.load_layout(gallery.assets("uis/mainWindow.uiml"))
    window = gallery.init_window(window_layout, gallery.color_manager)
    window.resize(1300, 800)
    window.show()
    QTest.qWait(300)
    return window


def test_gallery_card_mounts_any_layout_without_glass(app, gallery):
    layout = QVBoxLayout()
    layout.setContentsMargins(8, 8, 8, 8)
    label = QLabel("任意内容")
    layout.addWidget(label)
    card = gallery.GalleryCard(layout)
    try:
        assert card.layout() is layout
        assert card.content_layout is layout
        assert label.parentWidget() is card
        # 默认没有玻璃：既没有启用标记，也没有显式材质。
        assert card.glass_enabled() is False
        assert card._background_style is None
        assert card.default_item == "card"
    finally:
        card.deleteLater()
        app.processEvents()


def test_gallery_card_has_soft_outer_shadow(app, gallery):
    card = gallery.GalleryCard(QVBoxLayout())
    try:
        effect = card.graphicsEffect()
        assert isinstance(effect, QGraphicsDropShadowEffect)
        assert effect.blurRadius() == pytest.approx(8.0)
        assert effect.offset() == QPointF(0.0, 4.0)
        color = effect.color()
        assert (color.red(), color.green(), color.blue()) == (0, 0, 0)
        assert 0 < color.alpha() <= 32  # 极淡的黑色
        # 阴影需要父布局预留的空间：模糊 8 + 向下偏移 4。
        assert gallery.GalleryCard.SHADOW_MARGIN == 12
    finally:
        card.deleteLater()
        app.processEvents()


def test_gallery_card_theme_uses_mode_part_status_keys(app, gallery):
    import dataclasses

    names = [field.name for field in dataclasses.fields(gallery.GalleryCardTheme)]
    assert names == [
        "light_bg_default", "light_border_default",
        "light_bg_hover", "light_border_hover",
        "light_bg_pressed", "light_border_pressed",
        "dark_bg_default", "dark_border_default",
        "dark_bg_hover", "dark_border_hover",
        "dark_bg_pressed", "dark_border_pressed",
    ]

    old_dark = gallery.color_manager.is_dark()
    try:
        gallery.color_manager.set_dark(False)
        theme = {
            "light_bg_default": "#123456", "light_border_default": "#00ff00",
            "light_bg_hover": "#223344", "light_border_hover": "#00ff01",
            "light_bg_pressed": "#334455", "light_border_pressed": "#00ff02",
            "dark_bg_default": "#654321", "dark_border_default": "#0000ff",
            "dark_bg_hover": "#443322", "dark_border_hover": "#0000fe",
            "dark_bg_pressed": "#554433", "dark_border_pressed": "#0000fd",
        }
        card = gallery.GalleryCard(QVBoxLayout(), theme=theme)
        try:
            for name, value in theme.items():
                assert card.color(name) == QColor(value)
            assert card.theme() == gallery.GalleryCardTheme(**theme)

            card.resize(120, 60)
            card.show()
            QTest.qWait(20)
            # offscreen 的光标可能正好停在卡片上；先清掉悬浮态再看默认底色。
            card._hovered = False
            card.update()
            QTest.qWait(10)
            image = card.grab().toImage()
            assert image.pixelColor(60, 40) == QColor("#123456")
            assert image.pixelColor(60, 0) == QColor("#00ff00")

            # 切到暗色：自动改用 dark_* 字段（不用重新 set_theme）。
            gallery.color_manager.set_dark(True)
            QTest.qWait(20)
            image = card.grab().toImage()
            assert image.pixelColor(60, 40) == QColor("#654321")
            assert image.pixelColor(60, 0) == QColor("#0000ff")

            # 传 GalleryCardTheme 也可以；没指定的字段回落该模式的默认主题。
            card.set_theme(gallery.GalleryCardTheme(
                light_bg_default="#223344", dark_bg_default="#443322"))
            gallery.color_manager.set_dark(False)
            QTest.qWait(20)
            assert card.color("light_bg_default") == QColor("#223344")
            assert card.color("dark_bg_default") == QColor("#443322")
            assert card.color("dark_border_default") == QColor(255, 255, 255, 20)
            image = card.grab().toImage()
            assert image.pixelColor(60, 40) == QColor("#223344")
            gallery.color_manager.set_dark(True)
            QTest.qWait(20)
            image = card.grab().toImage()
            assert image.pixelColor(60, 40) == QColor("#443322")

            card.set_theme(None)
            gallery.color_manager.set_dark(False)
            QTest.qWait(20)
            assert card.color("light_bg_default") == QColor("#f5f5f5")
            assert card.color("dark_bg_default") == QColor("#2e2e2e")
            image = card.grab().toImage()
            assert image.pixelColor(60, 40) == QColor("#f5f5f5")
        finally:
            card.close()
            card.deleteLater()
            app.processEvents()
    finally:
        gallery.color_manager.set_dark(old_dark)


def test_gallery_card_theme_rejects_old_or_unknown_keys(app, gallery):
    with pytest.raises(TypeError):
        gallery.GalleryCard(QVBoxLayout(), theme={"bg": "#ffffff"})
    card = gallery.GalleryCard(QVBoxLayout())
    try:
        for key in ("bg", "hover_border", "light_bg"):
            with pytest.raises(KeyError):
                card.color(key)
    finally:
        card.deleteLater()
        app.processEvents()


def test_gallery_card_paints_hover_and_pressed_background_and_border(app, gallery):
    old_dark = gallery.color_manager.is_dark()
    try:
        gallery.color_manager.set_dark(False)
        theme = {
            "light_bg_default": "#101010", "light_border_default": "#202020",
            "light_bg_hover": "#303030", "light_border_hover": "#404040",
            "light_bg_pressed": "#505050", "light_border_pressed": "#606060",
        }
        card = gallery.GalleryCard(QVBoxLayout(), theme=theme, clickable=True)
        card.resize(120, 60)
        try:
            card.show()
            QTest.qWait(20)
            card._hovered = False
            card.update()
            QTest.qWait(10)
            image = card.grab().toImage()
            assert image.pixelColor(60, 40) == QColor("#101010")
            assert image.pixelColor(60, 0) == QColor("#202020")

            card._hovered = True
            card.update()
            QTest.qWait(20)
            image = card.grab().toImage()
            assert image.pixelColor(60, 40) == QColor("#303030")
            assert image.pixelColor(60, 0) == QColor("#404040")

            card._pressed = True
            card.update()
            QTest.qWait(20)
            image = card.grab().toImage()
            assert image.pixelColor(60, 40) == QColor("#505050")
            assert image.pixelColor(60, 0) == QColor("#606060")
        finally:
            card.close()
            card.deleteLater()
            app.processEvents()
    finally:
        gallery.color_manager.set_dark(old_dark)


def test_gallery_card_tracks_hover_and_pressed_state(app, gallery):
    card = gallery.GalleryCard(QVBoxLayout(), clickable=True)
    card.resize(120, 60)
    try:
        card.show()
        QTest.qWait(20)
        card._hovered = False
        card.update()
        QTest.qWait(10)
        assert card._state() == "default"

        # 直接派发 enter 事件，避免依赖 offscreen 的光标位置。
        card.enterEvent(QEnterEvent(QPointF(60, 30), QPointF(60, 30),
                                    QPointF(60, 30)))
        QTest.qWait(10)
        assert card._hovered
        assert card._state() == "hover"

        QTest.mousePress(card, Qt.MouseButton.LeftButton, pos=QPoint(60, 30))
        QTest.qWait(10)
        assert card._pressed
        assert card._state() == "pressed"

        QTest.mouseRelease(card, Qt.MouseButton.LeftButton, pos=QPoint(60, 30))
        QTest.qWait(10)
        assert not card._pressed
        assert card._state() == "hover"
    finally:
        card.close()
        card.deleteLater()
        app.processEvents()


def _enter(card):
    point = QPointF(card.width() / 2, card.height() / 2)
    card.enterEvent(QEnterEvent(point, point, point))


def test_gallery_card_is_not_clickable_by_default(app, gallery):
    card = gallery.GalleryCard(QVBoxLayout())
    card.resize(120, 60)
    try:
        assert card.is_clickable() is False
        assert card.cursor().shape() == Qt.CursorShape.ArrowCursor
        card.show()
        QTest.qWait(20)
        card._hovered = False
        card._pressed = False

        _enter(card)
        QTest.qWait(10)
        assert card._state() == "default"
        assert not card._hovered

        QTest.mousePress(card, Qt.MouseButton.LeftButton, pos=QPoint(60, 30))
        QTest.qWait(10)
        assert card._state() == "default"
        assert not card._pressed
        QTest.mouseRelease(card, Qt.MouseButton.LeftButton, pos=QPoint(60, 30))
        QTest.qWait(10)
        assert card._state() == "default"
        assert not card._pressed
    finally:
        card.close()
        card.deleteLater()
        app.processEvents()


def test_gallery_card_set_clickable_clears_and_restores_states(app, gallery):
    card = gallery.GalleryCard(QVBoxLayout(), clickable=True)
    card.resize(120, 60)
    try:
        assert card.is_clickable() is True
        assert card.cursor().shape() == Qt.CursorShape.PointingHandCursor
        card.show()
        QTest.qWait(20)
        card._hovered = False
        card._pressed = False

        _enter(card)
        QTest.qWait(10)
        assert card._state() == "hover"
        QTest.mousePress(card, Qt.MouseButton.LeftButton, pos=QPoint(60, 30))
        QTest.qWait(10)
        assert card._state() == "pressed"

        # 按下途中关掉开关：立刻清掉状态，并回到默认外观 / 箭头光标。
        card.set_clickable(False)
        assert card.is_clickable() is False
        assert not card._hovered and not card._pressed
        assert card._state() == "default"
        assert card.cursor().shape() == Qt.CursorShape.ArrowCursor
        QTest.qWait(10)
        image = card.grab().toImage()
        mode = "dark" if gallery.color_manager.is_dark() else "light"
        assert image.pixelColor(60, 40) == card.color(f"{mode}_bg_default")

        QTest.mouseRelease(card, Qt.MouseButton.LeftButton, pos=QPoint(60, 30))
        QTest.mousePress(card, Qt.MouseButton.LeftButton, pos=QPoint(60, 30))
        _enter(card)
        QTest.qWait(10)
        assert card._state() == "default"
        assert not card._hovered and not card._pressed
        QTest.mouseRelease(card, Qt.MouseButton.LeftButton, pos=QPoint(60, 30))

        # 重新打开后恢复手型光标和悬浮 / 按下状态。
        card.set_clickable(True)
        assert card.is_clickable() is True
        assert card.cursor().shape() == Qt.CursorShape.PointingHandCursor
        _enter(card)
        QTest.qWait(10)
        assert card._state() == "hover"
        QTest.mousePress(card, Qt.MouseButton.LeftButton, pos=QPoint(60, 30))
        QTest.qWait(10)
        assert card._state() == "pressed"
        QTest.mouseRelease(card, Qt.MouseButton.LeftButton, pos=QPoint(60, 30))
    finally:
        card.close()
        card.deleteLater()
        app.processEvents()


def test_add_glass_brush_adds_glass_and_blur_source(app, gallery):
    host = QWidget()
    host.resize(260, 180)
    source = _HalfBlackWhite(host)
    source.setGeometry(0, 0, 260, 180)
    card = gallery.GalleryCard(QVBoxLayout(), host)
    card.setGeometry(60, 50, 140, 80)
    try:
        host.show()
        QTest.qWait(20)
        # 加玻璃之前：卡片是不透明的纯色底，看不到背后源控件的黑白分界。
        plain = card.grab().toImage()
        assert plain.pixelColor(30, 40).red() == plain.pixelColor(110, 40).red()
        assert not card.glass_enabled()

        # 指定材质 + blur_source：中间出现模糊灰带。
        card.addGlassBrush(_clear_glass(gallery, blur=22), source)
        assert card.glass_enabled()
        assert card.blurSource() is source
        hint = card.background_style
        assert hint.blur == 22
        blurred = card.grab().toImage()
        transition = [blurred.pixelColor(x, 40).red() for x in range(55, 86)]
        assert min(transition) < 80
        assert max(transition) > 175
        middle = blurred.pixelColor(70, 40)
        assert 60 <= middle.red() <= 195

        # addGlassBrush() 无参数：动态取 backdrop 的 card item（随亮 / 暗）。
        plain_card = gallery.GalleryCard(QVBoxLayout())
        try:
            plain_card.addGlassBrush()
            assert plain_card.glass_enabled()
            assert plain_card.default_item == "card"
            assert plain_card.background_style.blur > 0
        finally:
            plain_card.deleteLater()
    finally:
        host.close()
        card.deleteLater()
        host.deleteLater()
        app.processEvents()


def test_link_card_applies_its_layout_to_gallery_card(app, gallery):
    card = gallery.LinkCard(None, "Title", "Content text", external=True)
    try:
        assert isinstance(card, gallery.LinkCard)
        assert isinstance(card, gallery.GalleryCard)
        assert card.layout() is card.content_layout
        assert card._title.parentWidget() is card
        assert card._content.parentWidget() is card
        assert card.title() == "Title"
        assert card.content() == "Content text"
        assert card.is_external() and card.external_icon() is not None
        # LinkCard 默认把 GalleryCard 的 clickable 打开。
        assert card.is_clickable() is True
        assert card.cursor().shape() == Qt.CursorShape.PointingHandCursor
        # LinkCard 默认加回 card 玻璃；外阴影仍来自 GalleryCard。
        assert card.glass_enabled()
        assert card.default_item == "card"
        assert card.background_style.blur > 0
        assert isinstance(card.graphicsEffect(), QGraphicsDropShadowEffect)
    finally:
        card.deleteLater()
        app.processEvents()


def test_link_card_clickable_switch_gates_clicked_signal(app, gallery):
    card = gallery.LinkCard(None, "标题", "内容")
    clicks = []
    card.clicked.connect(lambda: clicks.append(True))
    try:
        card.show()
        QTest.qWait(30)

        QTest.mouseClick(card, Qt.MouseButton.LeftButton, pos=QPoint(200, 30))
        QTest.qWait(10)
        assert clicks == [True]

        # 按下时还有效，松开前关掉开关：不发射 clicked，也不残留按下态。
        QTest.mousePress(card, Qt.MouseButton.LeftButton, pos=QPoint(200, 30))
        card.set_clickable(False)
        assert card._state() == "default"
        QTest.mouseRelease(card, Qt.MouseButton.LeftButton, pos=QPoint(200, 30))
        QTest.qWait(10)
        assert len(clicks) == 1

        # 关着时点击无效，也不进入悬浮 / 按下态。
        _enter(card)
        QTest.mouseClick(card, Qt.MouseButton.LeftButton, pos=QPoint(200, 30))
        QTest.qWait(10)
        assert len(clicks) == 1
        assert card._state() == "default"
        assert not card._hovered and not card._pressed
        assert card.cursor().shape() == Qt.CursorShape.ArrowCursor

        # 重新打开后点击恢复。
        card.set_clickable(True)
        QTest.mouseClick(card, Qt.MouseButton.LeftButton, pos=QPoint(200, 30))
        QTest.qWait(10)
        assert len(clicks) == 2
    finally:
        card.close()
        card.deleteLater()
        app.processEvents()


def test_link_card_uses_gallery_card_theme(app, gallery):
    old_dark = gallery.color_manager.is_dark()
    try:
        gallery.color_manager.set_dark(False)
        card = gallery.LinkCard(
            None, "标题", "内容",
            theme={
                "light_border_default": "#ff0000",
                "light_border_hover": "#00ff00",
                "dark_border_default": "#0000ff",
            },
        )
        try:
            assert card.color("light_border_default") == QColor("#ff0000")
            assert card.color("light_border_hover") == QColor("#00ff00")
            # 卡片主题 key 带模式前缀；正文仍按亮暗模式取固定色。
            assert "95, 95, 95" in card._content.styleSheet()
            gallery.color_manager.set_dark(True)
            QTest.qWait(20)
            assert "204, 204, 204" in card._content.styleSheet()
            # 主题按当前模式自动选择：亮色自定义不影响暗色。
            assert card.color("dark_border_default") == QColor("#0000ff")
            assert card.color("dark_border_hover") == QColor(255, 255, 255, 44)
            assert card.color("light_border_default") == QColor("#ff0000")
        finally:
            card.deleteLater()
            app.processEvents()
    finally:
        gallery.color_manager.set_dark(old_dark)


def test_alpha11_test_card_layout_margin_is_compact(app, gallery):
    layout = gallery._home_hero_layout()
    row = layout.itemAt(0).layout()
    card = row.itemAt(1).widget()
    try:
        assert isinstance(card, gallery.GalleryCard)
        margins = card.layout().contentsMargins()
        assert (margins.left(), margins.top(), margins.right(),
                margins.bottom()) == (8, 4, 8, 4)
    finally:
        card.deleteLater()
        app.processEvents()


def test_home_cards_blur_underlay_covers_bottom_below_hero(app, gallery):
    """修复：模糊底图铺满卡片全高，Hero 底边不再有硬台阶。"""
    old_dark = gallery.color_manager.is_dark()
    window = _gallery_window(gallery)
    try:
        gallery.color_manager.set_dark(False)
        QTest.qWait(300)
        for _ in range(3):
            app.processEvents()

        banner = window.findChild(gallery._HomeBanner)
        assert banner is not None
        card = banner.cards()[0]
        assert isinstance(card, gallery.LinkCard)
        assert card.blurSource() is banner

        # Hero 只到 y=340，卡片底边在 y=374：合成模糊源必须覆盖到卡片底边。
        source = banner.render_source_image()
        assert source.height() >= banner.card_top_y() + card.height()
        assert source.pixelColor(60, source.height() - 1).alpha() == 255

        # 模糊底层（underlay）必须画到卡片底边（局部 y=170），不再止于 136。
        underlay = card._underlay.image_for(card.background_style)
        assert underlay is not None
        image, position = underlay
        bottom = position.y() + image.height() / image.devicePixelRatio()
        assert bottom >= card.height() - 0.5

        # 暗色下模糊后的 Hero→页面过渡是平滑的，而不是 y=136 的硬跳变。
        gallery.color_manager.set_dark(True)
        QTest.qWait(300)
        for _ in range(3):
            app.processEvents()
        rendered = window.grab().toImage()
        origin = card.mapTo(window, QPoint(0, 0))
        # 选一条不压到标题 / 内容文字的竖线（右侧空白列）。
        x = origin.x() + 205
        values = [rendered.pixelColor(x, origin.y() + y).red()
                  for y in range(118, 168)]
        jumps = [abs(b - a) for a, b in zip(values, values[1:])]
        assert max(jumps) <= 8, jumps
    finally:
        gallery.color_manager.set_dark(old_dark)
        window.close()
        window.deleteLater()
        app.processEvents()
