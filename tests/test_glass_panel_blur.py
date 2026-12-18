"""``GlassPanel`` 的应用内玻璃模糊。

``FrostStyle`` 的 ``blur`` / ``brightness`` / ``saturation`` 描述的是“被玻璃
覆盖的那层内容”的调色与模糊。窗口级 :class:`GlassBackdrop` 会自动采样桌面 /
壁纸；应用内的 :class:`GlassPanel` 则需要一个 ``blur_source`` 告诉它“背后
是谁”，否则这三个字段没有可采样的对象。

这些用例用 offscreen 平台，只检查绘制结果与缓存行为，不依赖真实屏幕。
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PIL")

from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtWidgets import QApplication, QVBoxLayout, QWidget

from PySide6.QtTest import QTest

from bubble.glasskit import FrostStyle, GlassPanel

_APP = None


@pytest.fixture(scope="module")
def app():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    return _APP


@pytest.fixture(scope="module", autouse=True)
def _stop_watcher(app):
    yield
    try:
        from bubble.glasskit import shared_transparency_watcher
        shared_transparency_watcher().stop()
    except RuntimeError:
        pass
    app.processEvents()


def _style(blur: int) -> FrostStyle:
    """Only the source-image controls are active: the panel itself is clear."""
    return FrostStyle(
        tint="#000000",
        opacity=0,
        blur=blur,
        frost=0,
        noise=0,
        sheen=0,
        saturation=100,
        brightness=100,
        border=0,
        radius=0,
        vignette=0,
    )


class _HalfBlackWhite(QWidget):
    """Sharp black | white split used to measure the blur kernel."""

    def paintEvent(self, event) -> None:  # noqa: N802
        painter = QPainter(self)
        half = self.width() // 2
        painter.fillRect(0, 0, half, self.height(), QColor("#000000"))
        painter.fillRect(half, 0, self.width() - half, self.height(),
                         QColor("#ffffff"))
        painter.end()


def _render(widget: QWidget) -> QImage:
    QTest.qWait(20)
    return widget.grab().toImage()


def test_glass_panel_blurs_its_blur_source(app):
    host = QWidget()
    host.resize(260, 180)
    source = _HalfBlackWhite(host)
    source.setGeometry(0, 0, 260, 180)

    panel = GlassPanel(
        QVBoxLayout(), host, style=_style(blur=22), blur_source=source
    )
    panel.setGeometry(60, 50, 140, 80)
    try:
        host.show()
        image = _render(panel)
        # source 的黑色 / 白色分界在 source x=130，也就是 panel 局部 x=70。
        # 22px 高斯模糊会把分界摊成一条灰带，而不是黑白两段。
        transition = [
            image.pixelColor(x, 40).red()
            for x in range(55, 86)
        ]
        assert min(transition) < 80
        assert max(transition) > 175
        middle = image.pixelColor(70, 40)
        assert 60 <= middle.red() <= 195
        assert abs(middle.red() - middle.green()) <= 2
        assert abs(middle.green() - middle.blue()) <= 2
    finally:
        panel.deleteLater()
        host.close()
        host.deleteLater()
        app.processEvents()


def test_blur_cache_is_reused_until_source_revision_changes(app):
    class RenderSource(QWidget):
        def __init__(self) -> None:
            super().__init__()
            self.revision = 0
            self.render_count = 0
            self.setFixedSize(200, 120)

        def render_source_image(self) -> QImage:
            self.render_count += 1
            image = QImage(self.size(), QImage.Format.Format_RGBA8888)
            image.fill(QColor("#336699"))
            return image

        def source_revision(self) -> int:
            return self.revision

    source = RenderSource()
    panel = GlassPanel(
        QVBoxLayout(), source, style=_style(blur=8), blur_source=source
    )
    panel.setGeometry(10, 10, 120, 60)
    try:
        source.show()
        _render(panel)
        _render(panel)
        assert source.render_count == 1

        source.revision += 1
        _render(panel)
        assert source.render_count == 2

        panel.invalidateBlur()
        _render(panel)
        assert source.render_count == 3
    finally:
        panel.deleteLater()
        source.close()
        source.deleteLater()
        app.processEvents()


def test_plain_ancestor_source_is_rejected(app):
    host = QWidget()
    panel = GlassPanel(QVBoxLayout(), host, style=_style(blur=8))
    try:
        with pytest.raises(ValueError):
            panel.setBlurSource(host)
    finally:
        panel.deleteLater()
        host.deleteLater()
        app.processEvents()


def test_without_source_blur_is_inert(app):
    """没有背景来源时 blur 字段只是不生效，而不是报错或额外抓图。"""
    panel = GlassPanel(QVBoxLayout(), style=_style(blur=40))
    panel.resize(120, 60)
    try:
        assert panel.blurSource() is None
        image = _render(panel)
        assert not image.isNull()
    finally:
        panel.deleteLater()
        app.processEvents()


def test_gallery_cards_blur_the_hero(app):
    """Gallery 首页卡片用 banner（Hero + 页面玻璃）做应用内模糊源。"""
    import importlib.util
    from pathlib import Path

    gallery_main = Path(__file__).resolve().parents[1] / "gallery" / "main.py"
    spec = importlib.util.spec_from_file_location(
        "bubble_gallery_main_for_test", gallery_main
    )
    assert spec is not None and spec.loader is not None
    gallery = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(gallery)

    banner = gallery._HomeBanner(gallery._home_cards())
    try:
        assert banner.cards()
        for card in banner.cards():
            assert isinstance(card, gallery.LinkCard)
            assert isinstance(card, gallery.GalleryCard)
            assert isinstance(card, gallery.GlassPanel)
            assert card.default_item == "card"
            assert card.glass_enabled()
            assert card.blurSource() is banner
            assert card.background_style.blur > 0
        # 模糊源合成图比 Hero 高：必须铺到卡片底边（Hero 只到 340px）。
        source = banner.render_source_image()
        assert source.height() >= banner.card_top_y() + banner.cards()[0].height()
    finally:
        banner.deleteLater()
        app.processEvents()
