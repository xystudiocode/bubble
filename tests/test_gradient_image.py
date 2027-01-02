"""``GradientImage``：图层结构、图片缩放 / 裁切、图片渐变线。

Gallery 首页的 Hero 由三个图层组成：渐变层、图片层、内容层。图片层和
内容层都是铺满整块的子控件（100% 面积）；图片按宽度等比缩放、底部超出
的部分裁掉，并按渐变线逐行降低不透明度。
"""

import importlib.util
import os
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from PySide6.QtGui import QColor, QPainter, QPixmap
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QVBoxLayout

_APP = None
_GALLERY = None


@pytest.fixture(scope="module")
def app():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    return _APP


@pytest.fixture(scope="module")
def gallery(app):
    """按文件加载 gallery/main.py（和真实 Gallery 入口一致）。"""
    global _GALLERY
    if _GALLERY is None:
        path = Path(__file__).resolve().parents[1] / "gallery" / "gallery.py"
        spec = importlib.util.spec_from_file_location(
            "bubble_gallery_main_hero_test", path
        )
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _GALLERY = module
    return _GALLERY


@pytest.fixture(scope="module", autouse=True)
def _stop_watcher(app):
    yield
    try:
        from bubble.glasskit import shared_transparency_watcher

        shared_transparency_watcher().stop()
    except RuntimeError:
        pass
    QTest.qWait(0)


def _pixmap(width=100, height=400, color="#ff0000") -> QPixmap:
    """纯色测试图（默认 100x400，方便检查按宽度等比缩放）。"""
    pixmap = QPixmap(width, height)
    pixmap.fill(QColor(color))
    return pixmap


def _split_pixmap() -> QPixmap:
    """上 3/4 红、下 1/4 蓝：按宽度放大后蓝色部分应落在控件外。"""
    pixmap = _pixmap()
    painter = QPainter(pixmap)
    painter.fillRect(0, 300, 100, 100, QColor("#0000ff"))
    painter.end()
    return pixmap


def _device_pixel(image, x, y):
    """按逻辑坐标取像素（``QImage`` 里存的是设备像素）。"""
    dpr = float(image.devicePixelRatio() or 1.0)
    return image.pixelColor(int(round(x * dpr)), int(round(y * dpr)))


@pytest.fixture
def hero(gallery):
    widget = gallery.GradientImage(image=_split_pixmap())
    widget.resize(300, widget.height())
    widget.show()
    QTest.qWait(10)
    try:
        yield widget
    finally:
        widget.close()
        widget.deleteLater()
        QTest.qWait(0)


def test_layout_and_image_layers_each_fill_the_widget(gallery, app):
    layout = QVBoxLayout()
    layout.setContentsMargins(36, 50, 0, 0)
    hero = gallery.GradientImage(layout=layout, image=_pixmap())
    hero.resize(300, hero.height())
    hero.show()
    try:
        QTest.qWait(10)
        # 内容层、图片层都是 100% 面积的子控件。
        assert hero.content_layout() is layout
        assert hero.content_widget().layout() is layout
        assert hero.content_widget().geometry() == hero.rect()
        assert hero.image_layer().parent() is hero
        assert hero.image_layer().geometry() == hero.rect()
    finally:
        hero.close()


def test_image_scales_by_width_and_clips_the_bottom(hero):
    # 原图 100x400，宽度拉到 300 后高 1200，控件只有 340：只保留顶部一段。
    assert hero.image_rect().width() == pytest.approx(hero.width())
    assert hero.image_rect().height() == pytest.approx(hero.height())

    image = hero._scaled_image()
    assert image is not None
    dpr = float(image.devicePixelRatio() or 1.0)
    assert image.width() == round(hero.width() * dpr)
    # 可见的是原图顶部红色，蓝色下半部分在控件外被裁掉。
    assert _device_pixel(image, 150, 100).red() >= 250
    assert _device_pixel(image, 150, 100).blue() == 0
    assert _device_pixel(image, 150, 330).blue() == 0


def test_image_fade_follows_the_background_line_by_default(gallery, app):
    # 新版亮 / 暗背景共用一个 stop；图片初始渐变线与构造时的 stop 一致。
    hero = gallery.GradientImage(stop=80)
    try:
        assert hero.image_fade(False) == (80.0, 100.0)
        assert hero.image_fade(True) == (80.0, 100.0)
    finally:
        hero.deleteLater()


def test_image_fade_rows_drop_alpha_linearly(hero):
    hero.set_image_fade(50, 100)
    image = hero._scaled_image()
    assert image is not None

    # 渐变线以上完全不透明。
    assert _device_pixel(image, 150, 100).alpha() == 255
    # 50% → 100% 之间逐行衰减：75% 高度处约 50% alpha。
    middle = _device_pixel(image, 150, int(hero.height() * 0.75)).alpha()
    assert 100 <= middle <= 155
    assert _device_pixel(image, 150, int(hero.height() * 0.9)).alpha() < middle
    # 控件底边已完全透明。
    assert _device_pixel(image, 150, hero.height() - 1).alpha() <= 8


def test_image_fade_is_correct_on_hidpi(hero):
    """渐变线按控件高度的百分比算，不能在 HiDPI 下被 DPR 再缩放一次。"""
    image = hero._build_scaled_image(hero.image(), 300, 340, 2.0, 50.0, 100.0)
    assert image.devicePixelRatio() == 2.0

    # 50% → 100% 落在设备像素 340 → 680。
    assert image.pixelColor(300, 200).alpha() == 255
    middle = image.pixelColor(300, 510).alpha()
    assert 100 <= middle <= 155
    assert image.pixelColor(300, 679).alpha() <= 8
    assert image.pixelColor(300, 683).alpha() == 0


def test_image_fade_can_be_overridden_and_reset(hero):
    hero.set_image_fade(40, 80)
    assert hero.image_fade(False) == (40.0, 80.0)
    # 80% 以下不再绘制。
    image = hero._scaled_image()
    assert _device_pixel(image, 150, 300).alpha() == 0

    hero.set_image_fade(None, None)
    assert hero.image_fade(False) == (90.0, 100.0)


def test_removing_the_image_hides_the_layer_but_keeps_the_gradient(gallery, app):
    # 这个用例用亮色渐变（#336699）验证“只剩渐变”；系统深色时要显式切回亮色。
    old_dark = gallery.color_manager.is_dark()
    gallery.color_manager.set_dark(False)
    hero = gallery.GradientImage(
        image=_pixmap(), light_start_color='#336699', stop=100
    )
    hero.resize(200, hero.height())
    hero.show()
    try:
        QTest.qWait(10)
        assert hero.image_layer().isVisible()

        hero.set_image(None)
        QTest.qWait(10)
        assert hero.image().isNull()
        assert not hero.image_layer().isVisible()
        # 渐变层仍然铺满：整块都是 light_start 的颜色。
        rendered = hero.grab().toImage()
        color = rendered.pixelColor(100, 100)
        assert color.blue() > 120
        assert color.red() < 90
    finally:
        hero.close()
        gallery.color_manager.set_dark(old_dark)


def test_gallery_hero_uses_the_full_bleed_image(gallery, app):
    banner = gallery._HomeBanner(gallery._home_cards())
    banner.resize(900, banner.height())
    try:
        hero = banner.hero()
        assert not hero.image().isNull()
        assert hero.image_layer().geometry() == hero.rect()
        assert hero.image_rect().height() == pytest.approx(hero.height())
    finally:
        banner.deleteLater()
        QTest.qWait(0)
