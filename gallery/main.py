# ==== DEMO ====
from bubble.QUI import *
from bubble.navigate import *
from bubble.uiml import load_layout, register_parser, init_window
from bubble.i18n import i18nManager
from bubble.color_manager import ColorModeManager
from bubble.widgets import IconInput
from bubble.icon import FontIcon, IconImage
from bubble.glasskit import (
    FrostStyle,
    GlassPanel,
    rounded_path,
)
from bubble.glasskit.config import backdrop
import bubble

from PySide6.QtSvgWidgets import QSvgWidget
import uiml

from pathlib import Path
from dataclasses import dataclass, fields
import os
import sys
import json

# gallery 不是包：脚本直接运行或经 importlib 加载时，把自身目录放进
# sys.path，保证 `import search` 总能找到同目录的 search.py。
_GALLERY_DIR = str(Path(__file__).resolve().parent)
if _GALLERY_DIR not in sys.path:
    sys.path.insert(0, _GALLERY_DIR)

__version__ = '0.2.0'

import search

backdrop_config = backdrop.normalConfig

backdrop_config.setItem("card_dark", FrostStyle(
    tint="#2e2e2e",
    opacity=20,
    blur=40,
    frost=18,
    noise=0,
    sheen=30,
    saturation=95,
    brightness=105,
    border=24,
    radius=8,
    vignette=10,
))

backdrop_config.setItem("card_light", FrostStyle(
    tint="#f5f5f5",
    opacity=50,
    blur=16,
    frost=5,
    noise=15,
    sheen=0,
    saturation=95,
    brightness=105,
    border=2,
    radius=9,
    vignette=9,
))

class _GradientImageLayer(QWidget):
    """``GradientImage`` 的图片层：铺满整块的子控件，压在渐变层之上。

    只负责画图片；图片自身的透明像素、以及渐变线以下的逐行衰减，都会让
    下面的渐变层透出来。鼠标事件全部穿透，交给上层的内容容器。
    """

    def __init__(self, owner: 'GradientImage') -> None:
        super().__init__(owner)
        self._owner = owner
        self.setObjectName('GradientImageLayer')
        self.setAutoFillBackground(False)
        self.setAttribute(Qt.WA_StyledBackground, False)
        self.setAttribute(Qt.WA_OpaquePaintEvent, False)
        self.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        self.setFocusPolicy(Qt.NoFocus)

    def paintEvent(self, event: QPaintEvent) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setClipPath(self._owner._shape_path(self.rect()))
        image = self._owner._scaled_image()
        if image is None:
            return
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        painter.drawImage(QPointF(0.0, 0.0), image)


class GradientImage(QWidget):
    """铺满父组件宽度的 Hero 背景：渐变 + 图片 + 内容三层。

    控件宽度 ``Expanding``、高度固定 ``HEIGHT``；自身 0 margin / 0 padding，
    左上角 ``TOP_LEFT_RADIUS`` 圆角，其余三个角保持直角。圆角外的像素不
    绘制，露出父级背景。

    图层（从下到上）::

        1. 渐变层：``paintEvent`` 里直接铺满整块；
        2. 图片层：:class:`_GradientImageLayer` 子控件，几何 = 整块（100%）；
        3. 内容层：``layout`` 挂载的透明容器，几何 = 整块（100%）。

    渐变规则：``stop`` 百分比高度线以上铺纯 ``start`` 色；从这条线向下颜色
    不再变化，只让不透明度线性衰减，到 ``fade_end`` 百分比高度线（默认
    100%，即控件底部）衰减为 0；``fade_end`` 以下保持完全透明，所以不需要
    终点颜色，图片会自然溶进父级背景。

    图片规则：

    * 宽度铺满控件（100%），高度按原图宽高比等比算出；
    * 比控件高的部分在底部裁掉（顶端对齐），所以图片层始终是“满幅”的；
    * 图片也有渐变线：线以上的行完全不透明，线到 ``image_fade_end`` 的行
      alpha 逐行线性降到 0，``image_fade_end`` 以下不绘制。两条线的百分比
      默认跟随背景渐变（亮 / 暗各一套），也可以用 ``image_stop`` /
      ``image_fade_end`` 单独覆盖。

    参数（浅色 / 深色各一套，跟随 :class:`ColorModeManager` 自动切换）::

        *_start: 渐变起点色，也是上方纯色区域的颜色；
        *_stop : 开始衰减的百分比位置（0~100），0 = 整块都在衰减；
        *_fade_end: 衰减结束（完全透明）的百分比位置（0~100），
                    默认 100 = 控件底部。80 表示底部 20% 完全不绘制；
        image: 图片（路径 / QPixmap / QIcon / None），None = 不显示；
        image_stop: 图片渐变线的百分比；None = 跟随背景的 ``*_stop``；
        image_fade_end: 图片完全透明的百分比；None = 跟随 ``*_fade_end``。

    ``layout`` 不为 ``None`` 时挂载到图片上方（``None`` 表示不挂载），
    内容与控件边缘的距离由这个 layout 自己的 margin 决定。

    例::

        hero = GradientImage(
            layout=content_layout,
            light_start='#ffffff', light_stop=35,
            dark_start='#020b20',  dark_stop=35,
            image='assets/hero.png',
        )
        hero.set_layout(None)          # 卸载布局，只剩渐变 + 图片
        hero.set_image(None)           # 去掉图片，只剩渐变
        hero.set_light_gradient('#ffffff', 20)
        hero.set_light_gradient('#ffffff', 35, 60)   # 可选：60% 处收尾
        hero.set_image_fade(40, 90)    # 图片 40% 处开始变淡，90% 全透明
    """

    #: 固定高度（px）。
    HEIGHT = 350

    #: 左上角圆角半径（px）；其余三个角保持直角。
    TOP_LEFT_RADIUS = 8

    def __init__(
        self,
        layout=None,
        parent=None,
        *,
        light_start='#ffffff',
        light_stop=90,
        light_fade_end=100.0,
        dark_start='#020b20',
        dark_stop=95,
        dark_fade_end=100.0,
        image=None,
        image_stop=None,
        image_fade_end=None,
    ) -> None:
        super().__init__(parent)
        self.setObjectName('GradientImage')
        self.setFixedHeight(self.HEIGHT)
        # 宽度跟随父组件，高度固定，不会被父布局压缩 / 拉伸。
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAutoFillBackground(False)
        self.setAttribute(Qt.WA_StyledBackground, False)
        # 左上角是圆角、底部可能整体透明：这些像素不绘制，必须让父级背景
        # 透出来，所以不能声明成 opaque（否则会残留上一次的内容）。
        self.setAttribute(Qt.WA_OpaquePaintEvent, False)

        self._light = self._make_gradient(light_start, light_stop, light_fade_end)
        self._dark = self._make_gradient(dark_start, dark_stop, dark_fade_end)
        self._image_stop = None
        self._image_end = None
        self._content_layout = None
        self._image_source = QPixmap()
        self._image_cache = None
        #: 供 ``_BlurredUnderlay`` 判断背景是否变化；见 ``source_revision()``。
        self._revision = 0
        self._render_cache_key = None
        self._render_cache = QImage()

        # 图片层：和内容层一样铺满整块，但压在渐变层之上、内容层之下。
        self._image_layer = _GradientImageLayer(self)
        self._image_layer.setGeometry(self.rect())
        self._image_layer.hide()

        # 内容层：容器铺满整个控件，只用来挂载 layout。
        self._outer = QVBoxLayout(self)
        self._outer.setContentsMargins(0, 0, 0, 0)
        self._outer.setSpacing(0)
        self._content = self._make_content_host()
        self._outer.addWidget(self._content)
        self._content.raise_()

        manager = ColorModeManager()
        self._dark_mode = manager.is_dark()
        manager.theme_changed.connect(self._on_theme_changed)

        self.set_image(image)
        self.set_image_fade(image_stop, image_fade_end)
        self.set_layout(layout)

    # ------------------------------------------------------------------ 颜色
    @staticmethod
    def _coerce_percent(value, name: str) -> float:
        """把 ``0~100`` 的百分比参数转成 ``float``，越界直接截断。"""
        try:
            pct = float(value)
        except (TypeError, ValueError):
            raise TypeError(f'{name} must be int, got {value!r}') from None
        return max(0.0, min(100.0, pct))

    @staticmethod
    def _make_gradient(start, stop, fade_end) -> tuple[QColor, float, float]:
        color = QColor(start)
        if not color.isValid():
            raise ValueError(f'Invalid gradient color: {start!r}')
        start_pct = GradientImage._coerce_percent(stop, 'stop')
        end_pct = GradientImage._coerce_percent(fade_end, 'fade_end')
        # 结束点不能早于起始点。
        return color, start_pct, max(start_pct, end_pct)

    def set_light_gradient(self, start, stop=None, fade_end=None) -> None:
        """设置浅色模式；``stop`` / ``fade_end`` 为 ``None`` 时沿用当前值。"""
        _, cur_stop, cur_end = self._light
        self._light = self._make_gradient(
            start,
            cur_stop if stop is None else stop,
            cur_end if fade_end is None else fade_end,
        )
        self._sync_theme()

    def set_dark_gradient(self, start, stop=None, fade_end=None) -> None:
        """设置深色模式；``stop`` / ``fade_end`` 为 ``None`` 时沿用当前值。"""
        _, cur_stop, cur_end = self._dark
        self._dark = self._make_gradient(
            start,
            cur_stop if stop is None else stop,
            cur_end if fade_end is None else fade_end,
        )
        self._sync_theme()

    def gradient(self, dark: bool | None = None) -> tuple[QColor, float, float]:
        """返回 ``(起点色, 起始百分比, 结束百分比)``；``dark=None`` 取当前模式。"""
        if dark is None:
            dark = self._dark_mode
        color, start_pct, end_pct = self._dark if dark else self._light
        return QColor(color), start_pct, end_pct

    def is_dark(self) -> bool:
        """当前绘制的是否深色渐变。"""
        return self._dark_mode

    # ------------------------------------------------------------------ 布局
    def set_layout(self, layout) -> None:
        """挂载 / 替换上方布局；``None`` 表示不挂载（清空）。

        挂载的布局会被装进图片上方铺满整块的容器里；重复挂载会销毁上一个
        容器（连同它里面的布局与控件），所以请传新建的布局。
        """
        if layout is self._content_layout:
            return
        if layout is not None and not isinstance(layout, QLayout):
            raise TypeError(
                f'layout must be a QLayout or None, got {type(layout).__name__}'
            )

        old = self._content
        self._outer.removeWidget(old)
        old.setParent(None)
        old.deleteLater()

        host = self._make_content_host()
        if layout is not None:
            host.setLayout(layout)
        self._outer.addWidget(host)
        self._content = host
        self._content_layout = layout
        # 内容层永远压在图片层上面。
        host.raise_()

    def content_layout(self):
        """当前挂载的布局；没有挂载时为 ``None``。"""
        return self._content_layout

    def content_widget(self) -> QWidget:
        """承载挂载布局的透明容器（铺满整块渐变）。"""
        return self._content

    def _make_content_host(self) -> QWidget:
        host = QWidget(self)
        host.setObjectName('GradientImageContent')
        host.setAutoFillBackground(False)
        return host

    # -------------------------------------------------------------- 状态 / 绘制
    def _touch_source(self) -> None:
        """记录背景内容变化：卡片据此丢弃旧的模糊快照。"""
        self._revision += 1
        self._render_cache_key = None
        self._render_cache = QImage()

    def source_revision(self) -> int:
        """Background revision for ``GlassPanel``'s blurred underlay cache."""
        return self._revision

    def render_source_image(self) -> QImage:
        """Render this background once per revision for the glass cards.

        ``QWidget.grab()`` is relatively expensive, so several cards blurring
        the same Hero share this image instead of grabbing it once per card.
        """
        key = (
            self.width(), self.height(),
            float(self.devicePixelRatioF() or 1.0),
            self._revision,
        )
        if key != self._render_cache_key or self._render_cache.isNull():
            self._render_cache = self.grab().toImage()
            self._render_cache_key = key
        return self._render_cache

    def _on_theme_changed(self, dark: bool) -> None:
        dark = bool(dark)
        if dark != self._dark_mode:
            self._dark_mode = dark
            self._touch_source()
            self.update()
            self._image_layer.update()

    def _sync_theme(self) -> None:
        """跟随 ``ColorModeManager`` 的当前明暗重新取色并重绘。"""
        self._dark_mode = ColorModeManager().is_dark()
        self._touch_source()
        self.update()
        self._image_layer.update()

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        # 图片层跟内容层一样铺满整块。
        self._image_layer.setGeometry(self.rect())
        self._touch_source()

    def _shape_path(self, rect: QRect) -> QPainterPath:
        """整块矩形 + 左上角圆角的裁剪路径（其余三个角保持直角）。"""
        radius = max(
            0, min(self.TOP_LEFT_RADIUS, rect.width() // 2, rect.height() // 2)
        )
        left, top = rect.left(), rect.top()
        right, bottom = rect.right() + 1, rect.bottom() + 1

        path = QPainterPath()
        path.moveTo(left + radius, top)
        path.lineTo(right, top)
        path.lineTo(right, bottom)
        path.lineTo(left, bottom)
        path.lineTo(left, top + radius)
        if radius > 0:
            path.quadTo(left, top, left + radius, top)
        path.closeSubpath()
        return path

    def paintEvent(self, event: QPaintEvent) -> None:
        rect = self.rect()
        if rect.width() <= 0 or rect.height() <= 0:
            return

        painter = QPainter(self)
        # 圆角边缘要抗锯齿；裁剪后圆角外不绘制，露出父级背景。
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setClipPath(self._shape_path(rect))

        self._paint_gradient(painter, rect)

    def _paint_gradient(self, painter: QPainter, rect: QRect) -> None:
        color, start_pct, end_pct = self.gradient()
        start_frac = start_pct / 100.0
        end_frac = end_pct / 100.0
        if end_frac <= 0.0:
            return

        top = rect.top()
        fade_height = rect.height() * end_frac
        region = QRectF(rect.left(), top, rect.width(), fade_height)
        # 起点落在终点线上（或之后）：整段纯色，没有可衰减的区间。
        if start_frac >= end_frac:
            painter.fillRect(region, QBrush(color))
            return

        # 同一种颜色从起点开始把 alpha 线性降到 0：终点线以下不绘制，
        # 底部完全透明，直接透出父级背景。
        faded = QColor(color)
        faded.setAlpha(0)
        gradient = QLinearGradient(
            QPointF(rect.left(), top),
            QPointF(rect.left(), top + fade_height),
        )
        gradient.setColorAt(0.0, color)
        gradient.setColorAt(start_frac / end_frac, color)
        gradient.setColorAt(1.0, faded)
        painter.fillRect(region, QBrush(gradient))

    # --------------------------------------------------------------- 图片层
    @staticmethod
    def _coerce_pixmap(image) -> QPixmap:
        """``str`` 路径 / ``QPixmap`` / ``QIcon`` / ``None`` → ``QPixmap``。"""
        if image is None:
            return QPixmap()
        if isinstance(image, QPixmap):
            return QPixmap(image)
        if isinstance(image, QIcon):
            return image.pixmap(QSize(1024, 1024))
        if isinstance(image, str):
            pixmap = QPixmap(image)
            if pixmap.isNull():
                raise ValueError(f'Cannot load image: {image!r}')
            return pixmap
        raise TypeError(
            f'image must be path, QPixmap, QIcon or None, got {type(image).__name__}'
        )

    def set_image(self, image) -> None:
        """设置图片层的图片；``None`` 表示不显示（图片层随之隐藏）。

        图片宽度铺满控件，高度按原图比例等比算出，底部超出部分裁掉；透明度
        按图片渐变线逐行衰减。见类文档。
        """
        self._image_source = self._coerce_pixmap(image)
        self._image_cache = None
        self._sync_image_layer()
        self._image_layer.update()
        self._touch_source()

    def image(self) -> QPixmap:
        """图片层当前的原始图片（没有图片时为空 ``QPixmap``）。"""
        return QPixmap(self._image_source)

    def image_layer(self) -> QWidget:
        """图片层控件（几何铺满整块，位于渐变层之上、内容层之下）。"""
        return self._image_layer

    def image_rect(self) -> QRectF:
        """图片在图层里实际绘制的矩形（逻辑像素）；没有图片时为空。"""
        source = self._image_source
        if source is None or source.isNull():
            return QRectF()
        width = self.width()
        height = self.height()
        if width <= 0 or height <= 0:
            return QRectF()
        scaled_height = source.height() * width / max(1, source.width())
        visible_height = min(float(scaled_height), float(height))
        return QRectF(0.0, 0.0, float(width), visible_height)

    def _sync_image_layer(self) -> None:
        source = self._image_source
        visible = source is not None and not source.isNull()
        self._image_layer.setVisible(visible)
        if visible:
            self._image_layer.setGeometry(self.rect())
            # 内容层永远压在图片层上面。
            self._image_layer.lower()

    # ----------------------------------------------------- 图片渐变线 / 缓存
    def set_image_fade(self, stop=None, fade_end=None) -> None:
        """设置图片的渐变线；传 ``None`` 表示跟随背景渐变的对应值。

        Args:
            stop: 图片开始衰减的百分比（0~100）；``None`` = 跟随 ``*_stop``。
            fade_end: 图片完全透明的百分比（0~100）；``None`` = 跟随
                ``*_fade_end``。
        """
        self._image_stop = (
            None if stop is None else self._coerce_percent(stop, 'image_stop')
        )
        self._image_end = (
            None
            if fade_end is None
            else self._coerce_percent(fade_end, 'image_fade_end')
        )
        self._image_cache = None
        self._touch_source()
        self._image_layer.update()

    def image_fade(self, dark: bool | None = None) -> tuple[float, float]:
        """图片渐变线 ``(开始百分比, 全透明百分比)``；``dark=None`` 取当前模式。"""
        if dark is None:
            dark = self._dark_mode
        _, stop, end = self._dark if dark else self._light
        if self._image_stop is not None:
            stop = self._image_stop
        if self._image_end is not None:
            end = self._image_end
        return stop, max(stop, end)

    def _scaled_image(self):
        """按当前尺寸缓存“缩放 + 裁切 + 逐行降透明”后的图片（``QImage``）。"""
        source = self._image_source
        if source is None or source.isNull():
            return None
        width = self._image_layer.width()
        height = self._image_layer.height()
        if width <= 0 or height <= 0:
            return None

        dpr = float(self.devicePixelRatioF() or 1.0)
        stop_pct, end_pct = self.image_fade()
        key = (width, height, round(dpr, 4), source.cacheKey(), stop_pct, end_pct)
        cached = self._image_cache
        if cached is not None and cached[0] == key:
            return cached[1]

        image = self._build_scaled_image(
            source, width, height, dpr, stop_pct, end_pct
        )
        self._image_cache = (key, image)
        return image

    def _build_scaled_image(self, source, width, height, dpr, stop_pct, end_pct):
        """宽度拉满、只缩放可见高度，然后在画布上按行衰减 alpha。"""
        end_frac = end_pct / 100.0
        if end_frac <= 0.0:
            # 渐变线落在控件顶部之前：整张图都不可见。
            return None

        target_w = max(1, int(round(width * dpr)))
        src_w = max(1, source.width())
        src_h = max(1, source.height())
        scale = target_w / src_w
        # 宽度拉满后的设备像素高度；只保留控件内看得见的那一段（顶端对齐）。
        visible_h = min(src_h * scale, height * dpr)
        src_visible_h = min(src_h, max(1, int(round(visible_h / scale)) + 1))
        target_h = max(1, int(round(src_visible_h * scale)))

        scaled = source.copy(0, 0, src_w, src_visible_h).scaled(
            target_w, target_h, Qt.IgnoreAspectRatio, Qt.SmoothTransformation
        )
        # QPainter 会按 QImage 的 DPR 缩放坐标；先在设备像素 1:1 的画布上
        # 画图和渐变线，画完再把 DPR 标回去，让 drawImage 按逻辑尺寸显示。
        scaled.setDevicePixelRatio(1.0)
        canvas = QImage(scaled.size(), QImage.Format_ARGB32_Premultiplied)
        canvas.fill(Qt.transparent)
        painter = QPainter(canvas)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)
        painter.drawPixmap(0, 0, scaled)
        self._apply_image_fade(
            painter, canvas, height, dpr, stop_pct / 100.0, end_frac
        )
        painter.end()
        canvas.setDevicePixelRatio(dpr)
        return canvas

    @staticmethod
    def _apply_image_fade(
        painter: QPainter,
        canvas: QImage,
        height: int,
        dpr: float,
        stop_frac: float,
        end_frac: float,
    ) -> None:
        """逐行把 alpha 线性降到 0：渐变线之前不变，终点线及以下为 0。"""
        canvas_h = canvas.height()
        if canvas_h <= 0:
            return

        opaque = QColor(0, 0, 0, 255)
        clear = QColor(0, 0, 0, 0)
        painter.setCompositionMode(QPainter.CompositionMode_DestinationIn)

        stop_y = stop_frac * height * dpr
        end_y = end_frac * height * dpr
        if end_y <= 0.0:
            painter.fillRect(canvas.rect(), clear)
            return
        if stop_y >= canvas_h:
            # 渐变线在整张图下面：整段都保持不透明。
            painter.fillRect(canvas.rect(), opaque)
            return

        gradient = QLinearGradient(0.0, 0.0, 0.0, float(canvas_h))
        if stop_frac >= end_frac:
            # 起点线压到终点线：终点线以上不透明，以下直接消失。
            cut = min(1.0, end_y / canvas_h)
            gradient.setColorAt(0.0, opaque)
            gradient.setColorAt(cut, opaque)
            gradient.setColorAt(min(1.0, cut + 1.0 / canvas_h), clear)
        else:
            start = max(0.0, min(1.0, stop_y / canvas_h))
            end = max(0.0, min(1.0, end_y / canvas_h))
            gradient.setColorAt(0.0, opaque)
            if start > 0.0:
                gradient.setColorAt(start, opaque)
            gradient.setColorAt(end, clear)
        painter.fillRect(canvas.rect(), QBrush(gradient))


@dataclass(frozen=True)
class GalleryCardTheme:
    """``GalleryCard`` 的主题自定义：亮 / 暗两种模式下三态的背景和边框。

    共 12 项，key 的格式是 ``mode_part_status``：

    - ``mode``：``light`` / ``dark``（亮 / 暗主题）；
    - ``part``：``bg``（背景）/ ``border``（边框）；
    - ``status``：``default``（默认）/ ``hover``（悬浮）/ ``pressed``（按下）。

    例如 ``light_border_pressed`` 是亮色主题下按下态的边框。字段为
    ``None`` 表示用该模式的默认值；可以是 ``QColor`` 或任何
    ``QColor(...)`` 能解析的颜色值。``set_theme`` 按当前亮 / 暗模式
    自动取对应字段，切换亮 / 暗时随之刷新。

    ``status`` 为 ``hover`` / ``pressed`` 的背景和边框是叠在默认外观
    （纯色底或玻璃）上的状态层：带 alpha 就是叠加蒙层，不透明则整体覆盖。
    """

    light_bg_default: object = None
    light_border_default: object = None
    light_bg_hover: object = None
    light_border_hover: object = None
    light_bg_pressed: object = None
    light_border_pressed: object = None
    dark_bg_default: object = None
    dark_border_default: object = None
    dark_bg_hover: object = None
    dark_border_hover: object = None
    dark_bg_pressed: object = None
    dark_border_pressed: object = None


#: 没有自定义主题时 GalleryCard 的默认主题（12 项，key = mode_part_status）。
_GALLERY_CARD_THEME = GalleryCardTheme(
    light_bg_default='#fbfbfb',
    light_border_default='#e5e5e5',
    light_bg_hover='#f2f2f2',
    light_border_hover='#e2e2e2',
    light_bg_pressed='#f2f2f2',
    light_border_pressed='#e2e2e2',
    dark_bg_default='#2e2e2e',
    dark_border_default=QColor(255, 255, 255, 20),
    dark_bg_hover=QColor(255, 255, 255, 20),
    dark_border_hover=QColor(255, 255, 255, 44),
    dark_bg_pressed=QColor(255, 255, 255, 36),
    dark_border_pressed=QColor(255, 255, 255, 64),
)


def _css_color(color: QColor) -> str:
    """``QColor`` → Qt 样式表可用的 ``rgba(...)``（保留 alpha）。"""
    return (f'rgba({color.red()}, {color.green()}, {color.blue()}, '
            f'{color.alpha()})')


class GalleryCard(GlassPanel):
    """Gallery 的通用卡片：挂载任意 layout，默认没有玻璃效果。

    默认外观是一张带圆角和柔和外阴影的纯色卡片。主题用 ``theme``
    （:class:`GalleryCardTheme` 或同名字段的 dict）按卡片自定义，key 的
    格式是 ``mode_part_status``（如 ``light_border_pressed``）：亮 / 暗 ×
    bg / border × default / hover / pressed 共 12 项；没指定的字段跟随
    当前模式的默认主题，切换亮 / 暗时自动取对应模式的字段。

    想给卡片加玻璃时调用 :meth:`addGlassBrush`：之后绘制交给
    :class:`GlassPanel` 的玻璃材质（``blur`` / ``brightness`` /
    ``saturation`` 需要 ``blur_source`` 才有可采样的背景）。

    外阴影用 ``QGraphicsDropShadowEffect``：水平偏移 0、向下 4px、模糊 8px、
    极淡的黑色。效果会画到卡片矩形之外，父布局需预留 ``SHADOW_MARGIN`` 的
    透明空间（``_HomeBanner`` 已经留好）。

    是否可点击由 ``clickable`` 控制，默认 ``False``（不可点击）：不响应
    悬浮 / 按下，也始终显示默认外观。传 ``clickable=True`` 或调用
    :meth:`set_clickable` 打开后才会进入 hover / pressed 状态。
    """

    #: 无玻璃时的圆角半径。
    RADIUS = 4

    #: 外阴影：水平 0 / 向下 4px / 模糊 8px / 极淡的黑色。
    SHADOW_BLUR = 6
    SHADOW_OFFSET_Y = 4
    SHADOW_COLOR = QColor(0, 0, 0, 10)
    #: 父布局至少要给外阴影预留的透明空间（模糊 8 + 向下偏移 4）。
    SHADOW_MARGIN = SHADOW_BLUR + SHADOW_OFFSET_Y

    #: 未显式指定材质时，``addGlassBrush()`` 使用的 backdrop item。
    default_item = 'card'

    #: 主题合法 key：``mode_part_status`` 共 12 个。
    _THEME_KEYS = frozenset(field.name for field in fields(GalleryCardTheme))

    def __init__(self, layout=None, parent=None, *, theme=None,
                 clickable: bool = False):
        if layout is None:
            layout = QVBoxLayout()
        super().__init__(layout, parent)
        self.setObjectName('GalleryCard')
        self.setLayout(layout)
        self._glass_enabled = False
        self._custom_theme = self._coerce_theme(theme)
        self._clickable = bool(clickable)
        self._hovered = False
        self._pressed = False
        if self._clickable:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAttribute(Qt.WA_Hover, True)

        # 外阴影（QGraphicsDropShadowEffect 会渲染到控件矩形之外）。
        self._shadow = QGraphicsDropShadowEffect(self)
        self._shadow.setBlurRadius(self.SHADOW_BLUR)
        self._shadow.setOffset(0, self.SHADOW_OFFSET_Y)
        self._shadow.setColor(self.SHADOW_COLOR)
        self.setGraphicsEffect(self._shadow)

        ColorModeManager().theme_changed.connect(self._on_theme_changed)

    # ------------------------------------------------------------------ 主题
    @staticmethod
    def _coerce_theme(theme) -> GalleryCardTheme:
        if theme is None:
            return GalleryCardTheme()
        if isinstance(theme, GalleryCardTheme):
            return theme
        try:
            return GalleryCardTheme(**dict(theme))
        except (TypeError, ValueError) as exc:
            raise TypeError(
                'theme must be GalleryCardTheme, a mapping of its '
                'mode_part_status fields or None'
            ) from exc

    def theme(self) -> GalleryCardTheme:
        """当前自定义主题（没设置的字段为 ``None``）。"""
        return self._custom_theme

    def set_theme(self, theme=None) -> None:
        """自定义主题；传 ``None`` 恢复跟随亮 / 暗主题的默认值。

        ``theme`` 的 key 是 ``mode_part_status``（如
        ``light_border_pressed``）；当前用哪组字段由 ``ColorModeManager``
        的亮 / 暗模式自动决定，切换模式时自动重绘。
        """
        self._custom_theme = self._coerce_theme(theme)
        self._apply_theme()
        self.update()

    def _is_dark(self) -> bool:
        return bool(ColorModeManager().is_dark())

    def color(self, key: str) -> QColor:
        """取某个主题 key 的生效颜色，如 ``light_border_pressed``。

        key 的格式是 ``mode_part_status``；自定义值优先，否则用该模式的
        默认主题值。未知 key 抛 ``KeyError``。
        """
        if key not in self._THEME_KEYS:
            raise KeyError(
                f'unknown GalleryCard theme key {key!r}; expected '
                'mode_part_status, e.g. light_border_pressed'
            )
        value = getattr(self._custom_theme, key)
        if value is None:
            value = getattr(_GALLERY_CARD_THEME, key)
        return QColor(value)

    def _current_color(self, part: str, state: str) -> QColor:
        """按当前亮 / 暗模式取 ``<mode>_<part>_<state>`` 的生效颜色。"""
        mode = 'dark' if self._is_dark() else 'light'
        return self.color(f'{mode}_{part}_{state}')

    def _apply_theme(self) -> None:
        """主题（或亮 / 暗）变化后的钩子（``LinkCard`` 在这里刷新文字颜色）。"""

    # ------------------------------------------------------------------ 可点击开关
    def is_clickable(self) -> bool:
        """当前是否可点击（默认 ``False``：不响应悬浮 / 按下）。"""
        return self._clickable

    def set_clickable(self, clickable: bool) -> None:
        """打开 / 关闭可点击。

        关闭时立刻清掉悬浮 / 按下状态（不残留 hover / pressed 外观），
        并换回箭头光标；打开后恢复手型光标，下一次鼠标事件即可进入
        悬浮 / 按下状态。
        """
        clickable = bool(clickable)
        if clickable == self._clickable:
            return
        self._clickable = clickable
        if not clickable:
            self._hovered = False
            self._pressed = False
        self.setCursor(
            Qt.CursorShape.PointingHandCursor if clickable
            else Qt.CursorShape.ArrowCursor
        )
        self.update()

    # ------------------------------------------------------------------ 玻璃
    def glass_enabled(self) -> bool:
        """是否已经调用过 :meth:`addGlassBrush`。"""
        return self._glass_enabled

    def addGlassBrush(self, style=None, blur_source=None):
        """给卡片叠上玻璃效果（默认不加）。

        Args:
            style: ``None`` = 使用当前 backdrop 配置的 ``card`` item（随亮 / 暗
                主题）；字符串 = backdrop item 名；``FrostStyle`` = 显式材质。
            blur_source: 可选，背后内容的渲染源，等价于 ``setBlurSource()``。
        """
        if style is None:
            self.background_style = None  # 动态解析当前 default_item
        elif isinstance(style, str):
            self.default_item = style
            self.background_style = None
        elif isinstance(style, FrostStyle):
            self.background_style = style
        else:
            raise TypeError('style must be None, an item name or FrostStyle')
        self._glass_enabled = True
        if blur_source is not None:
            self.setBlurSource(blur_source)
        self.update()
        return self

    # ------------------------------------------------------------------ 绘制
    def corner_radius(self) -> float:
        """当前圆角：玻璃用材质的 ``radius``，否则用 :attr:`RADIUS`。"""
        if self._glass_enabled:
            return float(self.background_style.radius)
        return float(self.RADIUS)

    def _state(self) -> str:
        """当前交互态：``'pressed'`` / ``'hover'`` / ``'default'``。

        不可点击时恒为 ``'default'``。
        """
        if not self._clickable:
            return 'default'
        if self._pressed:
            return 'pressed'
        if self._hovered:
            return 'hover'
        return 'default'

    def _paint_state_layer(self, painter: QPainter, path, state: str) -> None:
        """在已有外观上叠状态层：``<mode>_bg_<state>`` 填色 + 边框描边。"""
        bg = self._current_color('bg', state)
        if bg.alpha() > 0:
            painter.fillPath(path, bg)
        border = self._current_color('border', state)
        if border.alpha() > 0:
            painter.setPen(QPen(border, 1.0))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(path)

    def paintEvent(self, event) -> None:
        state = self._state()
        if self._glass_enabled:
            super().paintEvent(event)
            if state != 'default':
                painter = QPainter(self)
                painter.setRenderHint(QPainter.Antialiasing, True)
                rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
                path = rounded_path(rect, self.corner_radius())
                self._paint_state_layer(painter, path, state)
                painter.end()
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        rect = QRectF(self.rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        path = rounded_path(rect, self.RADIUS)
        # 默认背景先画；悬浮 / 按下时再叠状态层（不透明即整体覆盖）。
        painter.fillPath(path, self._current_color('bg', 'default'))
        if state == 'default':
            border = self._current_color('border', 'default')
            if border.alpha() > 0:
                painter.setPen(QPen(border, 1.0))
                painter.setBrush(Qt.BrushStyle.NoBrush)
                painter.drawPath(path)
        else:
            self._paint_state_layer(painter, path, state)
        painter.end()

    def _on_theme_changed(self, _dark: bool) -> None:
        self.invalidateBlur()
        self._apply_theme()
        self.update()

    # ------------------------------------------------------------------ 交互状态
    def enterEvent(self, event: QEnterEvent) -> None:
        if self._clickable:
            self._hovered = True
            self.update()
        super().enterEvent(event)

    def leaveEvent(self, event: QEvent) -> None:
        if self._hovered or self._pressed:
            self._hovered = False
            self._pressed = False
            self.update()
        super().leaveEvent(event)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._clickable and event.button() == Qt.LeftButton:
            self._pressed = True
            self.update()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if event.button() == Qt.LeftButton and self._pressed:
            self._pressed = False
            self.update()
        super().mouseReleaseEvent(event)

    def RemoveShadow(self) -> None:
        """移除外阴影（``QGraphicsDropShadowEffect``）。

        移除后卡片不再绘制柔和外阴影；父布局为 :attr:`SHADOW_MARGIN`
        预留的透明空间不会自动回收。可重复调用；如需恢复，可重新构造
        ``QGraphicsDropShadowEffect`` 并调用 ``setGraphicsEffect()``。
        """
        if self._shadow is None:
            return
        # setGraphicsEffect(None) 会删除当前 effect（Qt 文档行为），
        # 必须先断开引用，避免 Python 侧拿到已销毁对象。
        self.setGraphicsEffect(None)
        self._shadow = None
        self.update()

class LinkCard(GalleryCard):
    """230×170 的链接卡片：把它排好的 layout 应用到 :class:`GalleryCard`。

    LinkCard 只负责排版（图标 + 标题 + 内容 + 可选外部链接角标）：建好一个
    ``QVBoxLayout`` 后交给 GalleryCard 挂载；外阴影、圆角、主题、玻璃材质
    全部由 GalleryCard 提供，并默认调用 ``addGlassBrush()`` 用上 ``card``
    玻璃（``card_light`` / ``card_dark`` 的 ``blur`` 会把卡片背后的内容模糊掉，
    模糊源由所在容器 ``setBlurSource()`` 指定）。

    参数：
        icon_path: 图标（文件路径 / ``QPixmap`` / ``QIcon``），36×36，
            距左、上各 ``ICON_MARGIN``；``None`` 表示不放图标。
        title: 标题，14px 加粗。
        content: 内容，12px 常规（浅色 ``#5f5f5f`` / 深色 ``#cccccc``）。
        external: 是否外部链接；``True`` 时右下角出现 ``\\uE8A7`` 角标
            （距右、下各 12px），并在文本右侧真实占一列宽度。
        parent: 父控件。
        theme: 可选，自定义 GalleryCard 主题（:class:`GalleryCardTheme`）。

    文本块贴底排布：左 ``TEXT_LEFT``、下 ``TEXT_BOTTOM``，标题在上、内容
    在其下 ``TITLE_CONTENT_GAP``。松开鼠标左键（且仍在卡片内）发出
    ``clicked``。LinkCard 默认把 GalleryCard 的 ``clickable`` 打开；
    用 ``set_clickable(False)`` 关掉后不再进入悬浮 / 按下态，也不发
    ``clicked``。
    """

    clicked = Signal()

    WIDTH = 230
    HEIGHT = 170

    #: 图标尺寸与距右、上的距离。
    ICON_SIZE = 36
    ICON_MARGIN = 24

    #: 文本块距左、下的距离。
    TEXT_LEFT = 24
    TEXT_BOTTOM = 40

    #: 标题 / 内容字号与两者的间距。
    TITLE_SIZE = 14
    CONTENT_SIZE = 12
    TITLE_CONTENT_GAP = 12

    #: 外部链接角标：字形、字号、距右 / 下的距离，以及右侧列的占位宽度。
    EXTERNAL_GLYPH = '\uE8A7'
    EXTERNAL_SIZE = 14
    EXTERNAL_MARGIN = 12
    EXTERNAL_COLUMN = 16

    #: 内容 / 角标的浅色与深色配色（不属于 GalleryCardTheme 的 12 项）。
    CONTENT_LIGHT = '#5f5f5f'
    CONTENT_DARK = '#cccccc'

    def __init__(
        self,
        icon_path=None,
        title: str = '',
        content: str = '',
        external: bool = False,
        parent: QWidget | None = None,
        *,
        theme=None,
    ) -> None:
        self._layout = QVBoxLayout()
        super().__init__(self._layout, parent, theme=theme, clickable=True)
        self.setObjectName('LinkCard')
        self.setFixedSize(self.WIDTH, self.HEIGHT)
        self.setAttribute(Qt.WA_Hover, True)
        self.setAttribute(Qt.WA_StyledBackground, False)
        self.setAttribute(Qt.WA_OpaquePaintEvent, False)

        self.set_theme(
            {
                'light_border_default': '#eaeaea',
                'light_bg_hover': '#ededed',
                'light_border_hover': '#e6e6e6',
                'light_bg_pressed': '#e7ebef',
                'light_border_pressed': '#e2e4e8'
            }
        )
        self._external = bool(external)

        # 图标：贴左边、上边各 ICON_MARGIN。
        self._icon = None
        if icon_path is not None:
            self._icon = IconImage(icon_path, size=self.ICON_SIZE, parent=self)
            self._icon.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            self._icon.move(self.ICON_MARGIN, self.ICON_MARGIN)

        # 文本块：左列自由拉伸，贴底排布（右侧给外链列留出真实宽度）。
        self._title = QLabel(title, self)
        title_font = QFont(self._title.font())
        title_font.setPixelSize(self.TITLE_SIZE)
        title_font.setBold(True)
        self._title.setFont(title_font)
        self._title.setWordWrap(True)

        self._content = QLabel(content, self)
        content_font = QFont(self._content.font())
        content_font.setPixelSize(self.CONTENT_SIZE)
        content_font.setBold(False)
        self._content.setFont(content_font)
        self._content.setWordWrap(True)
        self._content.setAlignment(Qt.AlignLeft | Qt.AlignTop)

        for label in (self._title, self._content):
            label.setAttribute(Qt.WA_TransparentForMouseEvents, True)

        self._layout.setContentsMargins(
            self.TEXT_LEFT,
            self.ICON_MARGIN,
            self.TEXT_LEFT + (self.EXTERNAL_COLUMN if self._external else 0),
            self.TEXT_BOTTOM,
        )
        self._layout.setSpacing(0)
        self._layout.addStretch(1)
        self._layout.addWidget(self._title)
        self._layout.addSpacing(self.TITLE_CONTENT_GAP)
        self._layout.addWidget(self._content)

        # 外部链接角标：右下角，独立定位于右侧那一列。
        self._external_icon = None
        if self._external:
            self._external_icon = FontIcon(
                self.EXTERNAL_GLYPH, size=self.EXTERNAL_SIZE, parent=self
            )
            self._external_icon.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            self._external_icon.setFocusPolicy(Qt.NoFocus)
            size = self.EXTERNAL_SIZE
            self._external_icon.setFixedSize(size, size)
            self._external_icon.move(
                self.WIDTH - self.EXTERNAL_MARGIN - size,
                self.HEIGHT - self.EXTERNAL_MARGIN - size,
            )

        # LinkCard 默认加回 Gallery 的 card 玻璃；外阴影 / 圆角 / 主题仍由
        # GalleryCard 提供。
        self.addGlassBrush()
        self._apply_theme()

    # ------------------------------------------------------------------ API
    def title(self) -> str:
        return self._title.text()

    def set_title(self, text: str) -> None:
        self._title.setText(str(text))

    def content(self) -> str:
        return self._content.text()

    def set_content(self, text: str) -> None:
        self._content.setText(str(text))

    def icon(self):
        """卡片右上角的 :class:`IconImage`；没有图标时为 ``None``。"""
        return self._icon

    def external_icon(self):
        """右下角的外部链接 :class:`FontIcon`；``external=False`` 时为 ``None``。"""
        return self._external_icon

    def is_external(self) -> bool:
        return self._external

    def frosted_style(self):
        """卡片当前使用的玻璃材质（``card`` item，跟随亮 / 暗模式）。"""
        return self.background_style

    # -------------------------------------------------------------- 绘制 / 交互
    def _apply_theme(self) -> None:
        """亮 / 暗变化时同步文字与角标颜色（卡片主题只含背景和边框）。"""
        if not hasattr(self, '_content'):
            return
        secondary = QColor(self.CONTENT_DARK if self._is_dark()
                           else self.CONTENT_LIGHT)
        self._content.setStyleSheet(f'color: {_css_color(secondary)};')
        if self._external_icon is not None:
            self._external_icon.set_icon_color(secondary)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._clickable and event.button() == Qt.LeftButton:
            super().mousePressEvent(event)  # GalleryCard 记录 pressed 状态
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._clickable and event.button() == Qt.LeftButton:
            was_pressed = self._pressed
            super().mouseReleaseEvent(event)  # GalleryCard 清掉 pressed 状态
            inside = self.rect().contains(event.position().toPoint())
            if was_pressed and inside:
                self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)


#: 首页卡片之间的间距。
CARD_SPACING = 12

#: 卡片行距内容页左边的距离（0 = 贴左边缘）。
CARD_ROW_LEFT = 0

#: 卡片自身的哪条线对准 Hero 渐变结束点：0.8 = 卡片 80% 高度线。
CARD_ANCHOR = 0.8


class _HomeBanner(QWidget):
    """首页顶部：Hero 渐变图 + 压在上面的卡片行（形成两个图层）。

    Hero 按自己的 ``fade_end`` 衰减成透明（当前用默认值 100%，即渐变一路
    衰减到控件底部）；卡片自身 ``CARD_ANCHOR``（80%）高度线正对这条
    结束线：卡片上面 80% 压在有颜色的 Hero 上，下面 20% 探出 Hero、落在
    内容页的玻璃上。

    卡片的 ``blur_source`` 是 banner 自己（:meth:`render_source_image`）：
    模糊源由「Hero + Hero 下方的内容页玻璃」合成，铺满卡片全高；只拿 Hero
    当源的话，切片会被裁在 Hero 底边，卡片底部 34px 就没有模糊底。
    """

    def __init__(self, cards, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._cards = list(cards)
        self._source_cache_key: tuple | None = None
        self._source_cache = QImage()

        # 渐变结束点用 GradientImage 自己的 fade_end（默认 100%）。
        self._hero = GradientImage(
            _home_hero_layout(),
            light_start='#d0d9e4',
            light_stop=90,
            dark_start='#020b20',
            dark_stop=90,
            image=assets('PagesData', 'home', 'HeaderImage.png'),
        )
        self._hero.setParent(self)

        self._row = QWidget(self)
        row = QHBoxLayout(self._row)
        # 外阴影会画到卡片矩形之外：四周（尤其下方 4px 偏移 + 8px 模糊）要
        # 在布局里预留空间，否则阴影会被行 / banner 的边界裁掉。
        shadow = GalleryCard.SHADOW_MARGIN
        row.setContentsMargins(CARD_ROW_LEFT + shadow, shadow, shadow, shadow)
        row.setSpacing(CARD_SPACING)
        for card in self._cards:
            row.addWidget(card)
        row.addStretch(1)
        self._row.raise_()

        # 卡片的“应用玻璃”：banner 自己作为模糊源（Hero + 下方页面玻璃）。
        for card in self._cards:
            set_blur_source = getattr(card, 'setBlurSource', None)
            if callable(set_blur_source):
                set_blur_source(self)

        self.setFixedHeight(
            max(GradientImage.HEIGHT,
                self.card_top_y() + LinkCard.HEIGHT + shadow)
        )

    def fade_end_y(self) -> int:
        """Hero 渐变结束点的 y，直接取 Hero 当前设置里的结束百分比。"""
        _, _, end_pct = self._hero.gradient()
        return int(round(GradientImage.HEIGHT * end_pct / 100.0))

    def card_top_y(self) -> int:
        """卡片顶边的 y：让卡片 80% 线正好落在渐变结束点上。"""
        return int(round(self.fade_end_y() - LinkCard.HEIGHT * CARD_ANCHOR))

    def cards(self) -> list:
        return list(self._cards)

    def hero(self) -> GradientImage:
        return self._hero

    def _page_glass(self):
        """向上找内容页的玻璃卡片（HighLightPanel）；没有则返回 None。"""
        widget = self.parentWidget()
        while widget is not None:
            if isinstance(widget, HighLightPanel):
                return widget
            widget = widget.parentWidget()
        return None

    def _source_token(self):
        origin = self.mapToGlobal(QPoint(0, 0))
        return (self._hero.source_revision(), origin.x(), origin.y())

    def source_revision(self) -> int:
        """模糊源版本号（给 ``GlassPanel`` 的模糊缓存用）。"""
        return hash(self._source_token())

    def render_source_image(self) -> QImage:
        """卡片模糊源：Hero + Hero 下方的内容页玻璃，合成图铺满 banner。

        Hero 只到 y=340，卡片底边在 y=374。原先直接拿 Hero 的 grab 当模糊
        源，采样被裁在 Hero 矩形内，卡片底部 34px 没有模糊底。这里先让内容页
        的 HighLightPanel 把自己绘制的玻璃背景画出来（不带子控件），再把
        Hero 带真实 alpha 的渲染叠上去，得到覆盖卡片全高的模糊源。
        """
        dpr = float(self.devicePixelRatioF() or 1.0)
        key = (self.width(), self.height(), dpr, self._source_token())
        if self._source_cache_key == key and not self._source_cache.isNull():
            return self._source_cache

        image = QImage(max(1, round(self.width() * dpr)),
                       max(1, round(self.height() * dpr)),
                       QImage.Format.Format_ARGB32_Premultiplied)
        image.setDevicePixelRatio(dpr)
        image.fill(Qt.GlobalColor.transparent)

        page = self._page_glass()
        if page is not None:
            offset = self.mapTo(page, QPoint(0, 0))
            region = QRegion(offset.x(), offset.y(),
                             self.width(), self.height())
            # flags=0：只要 HighLightPanel 自己绘制的页面玻璃，不要把它的
            # 子控件（其中就包括这些卡片）画进去。
            page.render(image, QPoint(-offset.x(), -offset.y()), region,
                        QWidget.RenderFlag(0))

        # 用 render(flags=DrawChildren) 而不是 grab()：grab() 会先用不透明的
        # 调色板窗口色铺底，Hero 底部真正的 alpha 渐隐会被吃掉。
        self._hero.render(image, QPoint(0, 0), QRegion(self._hero.rect()),
                          QWidget.RenderFlag.DrawChildren)

        self._source_cache = image
        self._source_cache_key = key
        return image

    def resizeEvent(self, event: QResizeEvent) -> None:
        super().resizeEvent(event)
        self._hero.setGeometry(0, 0, self.width(), GradientImage.HEIGHT)
        shadow = GalleryCard.SHADOW_MARGIN
        self._row.setGeometry(
            0,
            self.card_top_y() - shadow,
            self.width(),
            LinkCard.HEIGHT + 2 * shadow,
        )

class FlowGrid(QWidget):
    """宽度变化时自动重算列数的网格容器（手动定位格子，不依赖 QGridLayout）。

    两种用法：

    * 普通模式：``add_widgets()`` / ``set_visible_count()`` 管理实际存在
      的控件；隐藏的尾部格子不占高度，宽度变化时只重算位置。
    * 虚拟模式：``set_virtual_count(n)`` 设置逻辑格子总数，由调用方用
      ``place_widget()`` / ``release_widget()`` 只挂载可视区域的少量
      控件；高度仍按 ``n`` 个格子计算，滚动范围正确。

    手动 ``setGeometry`` 比 QGridLayout 逐项重排 1500+ 子控件便宜得多，
    也是虚拟模式能把任意槽位直接定位到网格坐标的前提。
    """

    columnsChanged = Signal(int)
    viewportChanged = Signal()
    SIZE = 96
    GAP = 8

    def __init__(self, parent=None):
        super().__init__(parent)
        self._columns = 0
        self._visible_count = 0
        self._logical_count = 0
        self._virtual = False
        self._items: list[QWidget] = []
        self._slot_widgets: dict[int, QWidget] = {}

    # ---------- 普通模式 ----------
    def add_widget(self, widget: QWidget) -> None:
        """加入单个格子（兼容旧调用；批量加入请用 :meth:`add_widgets`）。"""
        self.add_widgets([widget])

    def add_widgets(self, widgets) -> None:
        """一次加入多个格子：只做一次几何更新 / 信号发射。"""
        widgets = list(widgets)
        if not widgets:
            return
        cols = self._columns or self._columns_for(self.width())
        self._columns = cols
        old_count = len(self._items)
        old_visible = self._visible_count
        self.setUpdatesEnabled(False)
        try:
            for widget in widgets:
                widget.setParent(self)
                widget.setFixedSize(self.SIZE, self.SIZE)
                self._items.append(widget)
                self._place(widget, len(self._items) - 1)
            # 之前被 set_visible_count 隐藏的旧格子重新显示，保持「前 N 个
            # 可见」的不变量。
            for widget in self._items[old_visible:old_count]:
                widget.show()
            for widget in widgets:
                widget.show()
            self._visible_count = len(self._items)
            self._logical_count = len(self._items)
        finally:
            self.setUpdatesEnabled(True)
        self.updateGeometry()          # 通知 QScrollArea 更新滚动范围
        self.columnsChanged.emit(cols)

    def set_visible_count(self, count: int) -> None:
        """只显示前 ``count`` 个格子（其余隐藏，数据与控件保留复用）。"""
        count = max(0, min(int(count), len(self._items)))
        if count == self._visible_count:
            return
        old = self._visible_count
        self._visible_count = count
        self.setUpdatesEnabled(False)
        try:
            # 只有可见边界之间的格子换了状态，不必碰其余卡片。
            for index in range(min(old, count), max(old, count)):
                self._items[index].setVisible(index < count)
        finally:
            self.setUpdatesEnabled(True)
        self.updateGeometry()

    def item_count(self) -> int:
        """逻辑格子总数（虚拟模式 = 结果总数）。"""
        return self._logical_count if self._virtual else len(self._items)

    def visible_count(self) -> int:
        """当前实际挂载 / 可见的控件数。"""
        return len(self._slot_widgets) if self._virtual else self._visible_count

    def mounted_count(self) -> int:
        return len(self._slot_widgets) if self._virtual else self._visible_count

    def items(self) -> list[QWidget]:
        if self._virtual:
            return [self._slot_widgets[i] for i in sorted(self._slot_widgets)]
        return list(self._items)

    # ---------- 虚拟模式 ----------
    def set_virtual_count(self, count: int) -> None:
        """设置逻辑格子总数（虚拟模式）；不创建任何控件。"""
        count = max(0, int(count))
        self._virtual = True
        if count == self._logical_count:
            return
        self._logical_count = count
        self.updateGeometry()

    def place_widget(self, widget: QWidget, index: int) -> None:
        """把控件挂到第 ``index`` 个逻辑槽位（虚拟模式）。"""
        self._virtual = True
        old_slot = None
        for slot, placed in self._slot_widgets.items():
            if placed is widget:
                old_slot = slot
                break
        if old_slot is not None and old_slot != index:
            del self._slot_widgets[old_slot]
        self._slot_widgets[index] = widget
        if widget.parentWidget() is not self:
            widget.setParent(self)
        widget.setFixedSize(self.SIZE, self.SIZE)
        cols = self._columns or self._columns_for(self.width())
        self._columns = cols
        widget.setGeometry(*self._slot_geometry(index, cols))
        if not widget.isVisible():
            widget.show()

    def release_widget(self, widget: QWidget) -> None:
        """把控件从槽位摘下并隐藏（保留 parent，供后续复用）。"""
        for slot, placed in list(self._slot_widgets.items()):
            if placed is widget:
                del self._slot_widgets[slot]
                break
        # 即使父控件当前不可见也要显式 hide：否则它会保持“待显示”状态，
        # 父控件稍后 show 时又重新冒出来。
        widget.hide()

    # ---------- 几何 ----------
    def _columns_for(self, width: int) -> int:
        # n 列需要 n*96 + (n-1)*8 <= width  =>  n <= (width + 8) / 104
        return max(1, (width + self.GAP) // (self.SIZE + self.GAP))

    def columns(self) -> int:
        return self._columns or self._columns_for(self.width())

    def _slot_geometry(self, index: int, cols: int) -> tuple[int, int, int, int]:
        step = self.SIZE + self.GAP
        return ((index % cols) * step, (index // cols) * step,
                self.SIZE, self.SIZE)

    def _place(self, widget: QWidget, index: int) -> None:
        x, y, w, h = self._slot_geometry(index, self._columns or 1)
        widget.setGeometry(x, y, w, h)

    def _height_count(self) -> int:
        return self._logical_count if self._virtual else self._visible_count

    def _content_height(self, count: int) -> int:
        if count <= 0:
            return 0
        cols = self.columns()
        rows = (count + cols - 1) // cols
        return rows * self.SIZE + (rows - 1) * self.GAP

    def minimumSizeHint(self) -> QSize:
        # 宽度不设下限，让 QScrollArea 能随视口缩窄并触发重新排布；
        # 高度按（逻辑 / 可见）格子数计算，滚动范围始终正确。
        return QSize(0, self._content_height(self._height_count()))

    def sizeHint(self) -> QSize:
        cols = self.columns()
        return QSize(cols * self.SIZE + (cols - 1) * self.GAP,
                     self._content_height(self._height_count()))

    def resizeEvent(self, event):
        super().resizeEvent(event)
        cols = self._columns_for(self.width())
        changed = cols != self._columns
        self._columns = cols
        if changed:
            self._reposition_all()
            self.columnsChanged.emit(cols)
        self.updateGeometry()
        self.viewportChanged.emit()

    def showEvent(self, event):
        super().showEvent(event)
        self.viewportChanged.emit()

    def _reposition_all(self) -> None:
        if self._virtual:
            for index, widget in self._slot_widgets.items():
                widget.setGeometry(*self._slot_geometry(index, self._columns))
        else:
            for index, widget in enumerate(self._items[:self._visible_count]):
                widget.setGeometry(*self._slot_geometry(index, self._columns))

    def clear(self) -> None:
        """移除并销毁所有格子（普通模式与虚拟模式都适用）。"""
        widgets = (list(self._slot_widgets.values()) if self._virtual
                   else list(self._items))
        for widget in widgets:
            widget.hide()
            widget.setParent(None)
            widget.deleteLater()
        self._slot_widgets.clear()
        self._items.clear()
        self._columns = 0           # 复位，后续 resize/add 会重新计算
        self._visible_count = 0
        self._logical_count = 0
        self._virtual = False
        self.updateGeometry()       # 通知 QScrollArea 收缩滚动范围

class EllipsisLabel(QLabel):
    def __init__(self, text="", parent=None):
        super().__init__(parent)
        self._text = text
        self.setText(text)

    def setText(self, text):
        self._text = text
        self._update_text()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_text()

    def _update_text(self):
        metrics = QFontMetrics(self.font())
        # 根据当前宽度计算省略后的文本，ElideRight 表示在右侧加 "..."
        elided = metrics.elidedText(self._text, Qt.ElideRight, self.width())
        super().setText(elided)


class IconCard(GalleryCard):
    """图标网格卡片：上方字体图标、下方名称。

    搜索时复用同一批控件，只调用 :meth:`set_icon_data` 更新内容；相同
    图标 / 名称不会被重复设置，避免无谓的文本布局与重绘。
    """

    GLYPH_SIZE = 28

    def __init__(self, data=None, parent=None) -> None:
        card_layout = QVBoxLayout()
        card_layout.setContentsMargins(10, 25, 10, 10)

        fonticon_layout = QHBoxLayout()
        self._glyph = FontIcon('', size=self.GLYPH_SIZE)
        self._name = EllipsisLabel('')
        # 只设置 class 属性：控件首次显示时 Qt 会自己 polish 应用
        # DescriptionText，比建卡时逐个 unpolish/polish 省一次样式计算。
        self._name.setProperty('class', 'DescriptionText')
        self._glyph.setAlignment(Qt.AlignCenter)
        self._name.setAlignment(Qt.AlignCenter)
        fonticon_layout.addWidget(self._glyph)

        card_layout.addLayout(fonticon_layout)
        card_layout.addStretch()
        card_layout.addWidget(self._name)

        super().__init__(card_layout, parent, clickable=True)
        self._item = None
        if data is not None:
            self.set_icon_data(data)

    def set_icon_data(self, item) -> None:
        """绑定一个图标条目（``Code`` / ``Name``）；内容未变时直接跳过。"""
        if not isinstance(item, dict):
            item = {}
        code = item.get('Code', '')
        try:
            glyph = chr(int(code, 16)) if isinstance(code, str) and code else ''
        except ValueError:
            glyph = ''
        name = item.get('Name', '')
        name = name if isinstance(name, str) else ''
        if self._glyph.text() != glyph:
            self._glyph.setText(glyph)
        if getattr(self, '_name_text', None) != name:
            self._name_text = name
            self._name.setText(name)
        self._item = item

    def icon_data(self):
        """当前绑定的图标条目。"""
        return self._item

    def fonticon(self) -> FontIcon:
        return self._glyph

    def name_label(self) -> EllipsisLabel:
        return self._name


class _IconCardLoader(QObject):
    """图标卡片虚拟化控制器：只为滚动视口附近创建 / 更新 IconCard。

    逻辑结果列表可以有 1500+ 项，但实际挂载的控件只有视口内的格子加上
    上下各 ``OVERSCAN_ROWS`` 行预取。滚动时把离开视口的卡片放回池子、
    给新进入视口的槽位复用；搜索时重置滚动到顶部并按新结果重绑。
    因为每次只触碰几十张卡片，加载与搜索都不再受结果总数影响。

    页面不可见（例如测试里尚未 show）时退化为全部挂载，保持同步语义。
    """

    OVERSCAN_ROWS = 2

    def __init__(self, flow: 'FlowGrid', parent=None) -> None:
        super().__init__(parent if parent is not None else flow)
        self._flow = flow
        self._items: list = []
        self._active: dict[int, IconCard] = {}
        self._pool: list[IconCard] = []
        self._range = (-1, -1)
        self._scroll = None
        self._bar = None
        self._syncing = False
        self._pending_sync = False
        flow.viewportChanged.connect(self._on_viewport_changed)

    def cards(self) -> list[IconCard]:
        """当前已挂载的卡片（按槽位顺序）。"""
        return [self._active[slot] for slot in sorted(self._active)]

    def active_slots(self) -> tuple[int, ...]:
        return tuple(sorted(self._active))

    def widget_count(self) -> int:
        """已创建的卡片总数（挂载中 + 池子里复用）。"""
        return len(self._active) + len(self._pool)

    def is_loading(self) -> bool:
        return False

    def cancel(self) -> None:
        """清空待处理的同步请求（兼容旧调用）。"""
        self._pending_sync = False
        self._range = (-1, -1)

    # ------------------------------------------------------------------ 对外
    def show_items(self, data) -> None:
        """显示 ``data`` 对应的图标卡片：重置到顶部并只挂载视口附近。"""
        self._items = list(data)
        self._range = (-1, -1)
        self._flow.set_virtual_count(len(self._items))
        self._hook_scroll()
        if self._bar is not None and self._bar.value() != 0:
            self._syncing = True
            try:
                self._bar.setValue(0)
            finally:
                self._syncing = False
        self._sync_visible(force=True)

    # ------------------------------------------------------------ 滚动容器接线
    def _hook_scroll(self) -> None:
        widget = self._flow.parentWidget()
        area = None
        while widget is not None:
            if isinstance(widget, QScrollArea):
                area = widget
                break
            widget = widget.parentWidget()
        if area is self._scroll:
            return
        if self._bar is not None:
            try:
                self._bar.valueChanged.disconnect(self._on_scroll)
                self._bar.rangeChanged.disconnect(self._on_scroll)
            except (RuntimeError, TypeError):
                pass
        self._scroll = area
        self._bar = area.verticalScrollBar() if area is not None else None
        if self._bar is not None:
            self._bar.valueChanged.connect(self._on_scroll)
            self._bar.rangeChanged.connect(self._on_scroll)

    def _on_viewport_changed(self) -> None:
        self._hook_scroll()
        self._sync_visible()

    def _on_scroll(self, *_args) -> None:
        self._sync_visible()

    # ------------------------------------------------------------------ 内部
    def _visible_range(self, count: int, cols: int) -> tuple[int, int]:
        if count <= 0:
            return 0, 0
        if not self._flow.isVisible():
            # 不可见：全部挂载，调用方立刻能拿到所有卡片。
            return 0, count
        if self._scroll is None:
            flow_top = 0
            view_top = 0
            view_height = self._flow.height()
        else:
            flow_top = self._flow.mapTo(
                self._scroll.widget(), QPoint(0, 0)).y()
            view_top = self._bar.value()
            view_height = self._scroll.viewport().height()
        if view_height <= 0:
            view_height = self._flow.height()
        if view_height <= 0:
            return 0, count
        step = self._flow.SIZE + self._flow.GAP
        rows = (count + cols - 1) // cols
        first_row = (view_top - flow_top) // step
        last_row = (view_top - flow_top + view_height - 1) // step
        first_row = max(0, min(rows - 1, first_row))
        last_row = max(first_row, min(rows - 1, last_row))
        lo = max(0, (first_row - self.OVERSCAN_ROWS) * cols)
        hi = min(count, (last_row + 1 + self.OVERSCAN_ROWS) * cols)
        return lo, hi

    def _sync_visible(self, force: bool = False) -> None:
        if self._syncing:
            self._pending_sync = True
            return
        self._syncing = True
        try:
            count = len(self._items)
            lo, hi = self._visible_range(count, self._flow.columns())
            if not force and (lo, hi) == self._range:
                return
            # 回收离开视口的卡片到池子（隐藏，保留控件）。
            for slot in list(self._active):
                if slot < lo or slot >= hi:
                    card = self._active.pop(slot)
                    self._flow.release_widget(card)
                    self._pool.append(card)
            # 挂载新进入视口的槽位；已有槽位在 force 时只更新数据。
            for slot in range(lo, hi):
                card = self._active.get(slot)
                if card is None:
                    card = self._pool.pop() if self._pool else IconCard()
                    card.set_icon_data(self._items[slot])
                    self._active[slot] = card
                    self._flow.place_widget(card, slot)
                elif force:
                    card.set_icon_data(self._items[slot])
            self._range = (lo, hi)
        finally:
            self._syncing = False
        if self._pending_sync:
            self._pending_sync = False
            self._sync_visible()

def assets(*path):
    path = os.path.join(CWD, 'assets', *path)

    if not os.path.exists(path):
        raise FileNotFoundError(f'Path {path} is not exist.')
    return path

def create_version_card(version):
    bubble_card_layout = QVBoxLayout()
    # 默认 QVBoxLayout 的四边 contentsMargins 是 9px，和 10px 的字差不多大；
    # 压成紧凑的胶囊：左右 4、上下 0。
    # 下2：对齐原有字体，视觉统一。
    bubble_card_layout.setContentsMargins(4, 0, 4, 2)
    bubble_card_layout.setSpacing(0)
    bubble_text = QLabel(version)
    uiml.set_style(bubble_text, 'DescriptionText')

    bubble_card_layout.addWidget(bubble_text)
    bubble_card = GalleryCard(bubble_card_layout)
    bubble_card.set_theme({
        'dark_bg_default': '#141c30', 'dark_border_default': '#141c30', 
        'light_bg_default': '#bcc5cf', 'light_border_default': '#bcc5cf'})
    bubble_card.RemoveShadow()

    return bubble_card

def _home_hero_layout():
    """渐变图片上方挂载的内容：大标题 + 副标题。"""
    layout = QVBoxLayout()
    layout.setContentsMargins(36, 50, 0, 0)
    layout.setSpacing(4)

    bubble_versions = bubble.__version__.split('-', maxsplit=1)
    uiml_versions = uiml.__version__.split('-', maxsplit=1)

    bubble_version_layout = QHBoxLayout()
    bubble_version = QLabel(f'Bubble UI {bubble_versions[0]}')

    # 添加
    bubble_version_layout.addWidget(bubble_version)
    if len(bubble_versions) == 2:
        bubble_version_layout.addWidget(create_version_card(bubble_versions[1]))
    bubble_version_layout.addStretch()

    uiml_version_layout = QHBoxLayout()
    uiml_version = QLabel(f'UIML {uiml_versions[0]}')

    # 添加
    uiml_version_layout.addWidget(uiml_version)
    if len(uiml_versions) == 2:
        uiml_version_layout.addWidget(create_version_card(uiml_versions[1]))
    uiml_version_layout.addStretch()

    text = QLabel('Bubble UI Gallery')
    uiml.set_style(text, 'TitleLargeText')

    layout.addLayout(bubble_version_layout)
    layout.addLayout(uiml_version_layout)
    layout.addWidget(text)
    layout.addStretch(0)

    return layout

def _home_cards():
    """首页示例卡片：两张站内、一张外链。"""
    icon = assets('icon.png')
    return [
        LinkCard(icon, 'Bubble UI', '窗口玻璃、导航与主题色。'),
        LinkCard(icon, 'UIML', 'XML 布局与控件绑定。'),
        LinkCard(icon, 'GitHub', '源码与版本记录。', external=True),
    ]

def _iconography_layout():
    layout = QVBoxLayout()
    layout.setContentsMargins(36, 36, 36, 36)

    title = QLabel('Iconography')
    uiml.set_style(title, 'TitleText')
    title.setContentsMargins(0, 0, 0, 36)

    description = QLabel('The icons below use Segoe Fluent Icons on Windows 11 and Segoe MDL2 Assets on Windows 10.')
    description.setContentsMargins(0, 0, 0, 18)

    def load_cards(data):
        loader.show_items(data)

    def search_card(text):
        load_cards(search.search(icon_data, text))

    searcher = IconInput(left_placeholder='Search icons by name, code, or tags', right_placeholder='\uE71E')
    searcher.setFixedWidth(400)
    searcher.textChanged.connect(search_card)

    flow_layout = QHBoxLayout()
    flow_layout.setContentsMargins(0, 16, 4, 4) # 清除边距
    flow_layout.setSpacing(0)

    flow_card = GalleryCard(layout=flow_layout)

    flow_card.set_theme({
        'dark_bg_default': '#202020',
        'dark_border_default': '#232323'
    })

    flow = FlowGrid()

    scroll = QScrollArea()
    scroll.setWidgetResizable(True)
    scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    scroll.setFrameShape(QScrollArea.NoFrame)
    scroll.setWidget(flow)

    # 不设 maximumHeight（或设很大的值）
    scroll.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)

    # 卡片控件池：第 i 个槽位固定放在网格第 i 格。搜索结果变少时只隐藏
    # 尾部卡片，变多时复用已有卡片并按需补建，不再每次把全部卡片销毁重建。
    loader = _IconCardLoader(flow)
    flow._icon_loader = loader

    right_frame = QFrame() # 右侧布局
    right_frame.setFixedWidth(333) # 固定大小
    right_frame.setStyleSheet('background-color: #272727; border-left: 1px solid #323232')

    right_layout = QVBoxLayout(right_frame)

    flow_layout.addWidget(scroll, 0)
    flow_layout.addWidget(right_frame)

    load_cards(icon_data)

    layout.addWidget(title)
    layout.addWidget(description)
    layout.addWidget(searcher)
    layout.addSpacing(8)
    layout.addWidget(flow_card)
    layout.addStretch(0)

    return layout

def _home_layout():
    # 0 边距：渐变图片要贴着内容页的左右边缘，占满整个父组件宽度。
    layout = QVBoxLayout()
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)

    layout.addWidget(_HomeBanner(_home_cards()))

    content = QVBoxLayout()
    content.setContentsMargins(36, 36, 36, 36)
    content.setSpacing(8)

    helloText = QLabel('Hello, we are testing Bubble UI.')
    uiml.set_style(helloText, 'BodyStrongText')

    content.addWidget(helloText)
    
    layout.addLayout(content)
    layout.addStretch(0)

    return layout

def change_theme(index):
    if index == 0:
        color_manager.follow_system()
    elif index == 1:
        color_manager.set_dark(True)
    else:
        color_manager.set_dark(False)

def reload_githubicon(is_dark):
    global githubicon

    color = '#ffffff' if is_dark else '#1b1b1b'
    githubicon = githubicon_raw.format(color=color)

CWD = Path(__file__).parent.resolve()

app = QApplication.instance() or QApplication(sys.argv)
i18n = i18nManager()
# i18n.select_section = 'en'
register_parser(i18n)

color_manager = ColorModeManager()

with open(assets('langs.json'), 'r', encoding='utf-8') as f:
    langs = f.read()
i18n.add_from_json(langs)

with open(assets('githubIcon.svg'), 'r', encoding='utf-8') as f:
    githubicon_raw = f.read()

with open(assets('PagesData', 'fonticon', 'iconsData.json'), 'r', encoding='utf-8') as f:
    icon_data = json.load(f)

reload_githubicon(color_manager.is_dark())
color_manager.theme_changed.connect(reload_githubicon)

if __name__ == '__main__':
    window_layout = load_layout(assets('uis/mainWindow.uiml'))
    
    window = init_window(window_layout, color_manager)

    # nav_view = window.nav
    # home = nav_view.addNavItem('\uE80F', 'Home', _home_layout())
    # home_id = home.index
    # i18n.bind(home, 'navagtion.home', 'setName')
    # nav_view.setSelectedNavItem(home_id)

    window.show()

    raise SystemExit(app.exec())
