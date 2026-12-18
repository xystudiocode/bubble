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
    opacity=80,
    blur=64,
    frost=0,
    noise=0,
    sheen=0,
    saturation=95,
    brightness=105,
    border=2,
    radius=8,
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
    HEIGHT = 340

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
    light_bg_default='#f5f5f5',
    light_border_default=QColor(0, 0, 0, 20),
    light_bg_hover=QColor(0, 0, 0, 16),
    light_border_hover=QColor(0, 0, 0, 48),
    light_bg_pressed=QColor(0, 0, 0, 32),
    light_border_pressed=QColor(0, 0, 0, 72),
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
    RADIUS = 8

    #: 外阴影：水平 0 / 向下 4px / 模糊 8px / 极淡的黑色。
    SHADOW_BLUR = 8
    SHADOW_OFFSET_Y = 4
    SHADOW_COLOR = QColor(0, 0, 0, 24)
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


def assets(*path):
    path = os.path.join(CWD, 'assets', *path)

    if not os.path.exists(path):
        raise FileNotFoundError(f'Path {path} is not exist.')
    return path

def create_version_card(version):
    bubble_card_layout = QVBoxLayout()
    # 默认 QVBoxLayout 的四边 contentsMargins 是 9px，和 10px 的字差不多大；
    # 压成紧凑的胶囊：左右 8、上下 4。
    bubble_card_layout.setContentsMargins(8, 4, 8, 4)
    bubble_card_layout.setSpacing(0)
    bubble_text = QLabel(version)
    bubble_text.setStyleSheet('font-size: 10px;')

    bubble_card_layout.addWidget(bubble_text)
    bubble_card = GalleryCard(bubble_card_layout)
    bubble_card.set_theme({'dark_bg_default': '#141c30'})

    return bubble_card

def _home_hero_layout():
    """渐变图片上方挂载的内容：大标题 + 副标题。"""
    layout = QVBoxLayout()
    layout.setContentsMargins(36, 50, 0, 0)
    layout.setSpacing(4)

    bubble_version_layout = QHBoxLayout()
    bubble_version = QLabel(f'Bubble UI {bubble.__version__.split('-')[0]}')

    # 添加
    bubble_version_layout.addWidget(bubble_version)
    bubble_version_layout.addWidget(create_version_card(bubble.__version__.split('-')[1]))
    bubble_version_layout.addStretch()

    uiml_version_layout = QHBoxLayout()
    uiml_version = QLabel(f'UIML {uiml.__version__.split('-')[0]}')

    # 添加
    uiml_version_layout.addWidget(uiml_version)
    uiml_version_layout.addWidget(create_version_card(uiml.__version__.split('-')[1]))
    uiml_version_layout.addStretch()

    text = QLabel('Bubble UI Gallery')

    text.setStyleSheet('font-family: "Segoe UI"; font-size: 40px; font-weight: 600;')
    bubble_version.setStyleSheet('font-family: "Segoe UI"; font-weight: 600;')
    uiml_version.setStyleSheet('font-family: "Segoe UI"; font-weight: 600;')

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

def _home_layout():
    # 0 边距：渐变图片要贴着内容页的左右边缘，占满整个父组件宽度。
    layout = QVBoxLayout()
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(0)

    layout.addWidget(_HomeBanner(_home_cards()))
    layout.addWidget(QLabel('Hello'))
    layout.addStretch(0)

    return layout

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
