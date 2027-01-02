from PySide6.QtCore import (
    Qt,Property,QRect,QRectF,
    QPoint,QSize,QEvent,QPointF
)
from PySide6.QtGui import (
    QColor,QPixmap,QPainter,
    QIcon,QPaintEvent,QImage,
    QLinearGradient,QResizeEvent,
    QPainterPath,QBrush
)
from PySide6.QtWidgets import (
    QLabel,QSizePolicy,QWidget,
    QVBoxLayout,QLayout
)

from .color_manager import ColorModeManager
from typing import Optional
from uiml import set_style

_FONT_FAMILIES = ["Segoe Fluent Icons", "Segoe MDL2 Assets"]


def _qss_color(color: QColor) -> str:
    """把 QColor 转成 QSS 颜色文本，并保留 alpha（``#AARRGGBB``）。

    ``QColor.name()`` 只返回 ``#RRGGBB``，会把半透明颜色（例如按下时主题
    提供的 ``pressedText``，可能是 ``rgba(..., 0x99)``）写成不透明色。
    未旋转的 FontIcon 由 QLabel 用样式表颜色绘制，于是「按下变淡」只对
    旋转绘制的图标生效；这里统一输出 ``#AARRGGBB``，让两条绘制路径的
    透明度表现一致。
    """
    if color.alpha() < 255:
        return color.name(QColor.NameFormat.HexArgb)
    return color.name()


class FontIcon(QLabel):
    """图标字体标签（Segoe Fluent Icons / Segoe MDL2 Assets），支持原地旋转。

    angle 属性可直接交给 QPropertyAnimation 做旋转动画。
    icon_color / icon_size 也可由 qss 用 qproperty-* 覆盖。

    配色由 qss 决定：默认取 `.FontIcon`（或全局文字色）的 color；
    需要单独配色的位置在 qss 里用自己的 class 声明 color（如 `.ExpanderArrow`），
    代码只在显式传入 color 时才把颜色写进控件自身样式表。

    颜色支持 alpha（半透明）：颜色带 alpha 时会如实绘制，无论图标是否旋转。
    因此按下时把 icon_color 设为半透明色（例如主题的 ``pressedText``），
    就能得到「图标变淡」的按下反馈，与文字 / 其他图标保持一致。

    字号通过「控件自身样式表」设置：全局样式表里的 `* { font-size: ... }`
    会覆盖 setFont()，但覆盖不了控件自身样式表，因此图标字号不会被带跑。

    示例：
        icon = FontIcon("\uE799", size=24)                    # 颜色交给 qss 的 .FontIcon
        icon = FontIcon("\uE70D", size=12, color="#F7F7F7")   # 单独配色
        icon.set_icon_color(QColor(255, 255, 255, 153))       # 半透明（按下变淡）
        icon.set_angle(90)                                    # 原地旋转 90°
        # angle 是 Qt Property，可直接交给 QPropertyAnimation 做动画
    """

    STYLE_CLASS = "FontIcon"

    def __init__(self, icon="", size: int = 20, color: Optional[str] = None, parent=None):
        super().__init__(icon, parent)

        self._color = QColor(color) if color is not None else None
        self._icon_size = int(size)
        self._angle = 0.0
        self._pixmap = None
        self._pixmap_key = None

        self.setAlignment(Qt.AlignCenter)
        self.setMinimumWidth(0)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
        self._apply_style()
        set_style(self, self.STYLE_CLASS)

    def _apply_style(self):
        """把字号写进控件自身样式表（优先级高于全局 `*` 规则）。

        只有显式指定颜色时才写入 color，否则交给 qss 的 `.FontIcon` 决定。
        """
        f = self.font()
        f.setPixelSize(self._icon_size)
        f.setFamilies(_FONT_FAMILIES)
        self.setFont(f)
        # 不在这里写 background：背景交给样式表按层级（level）决定
        css = f"font-size: {self._icon_size}px;"
        if self._color is not None:
            css += f" color: {_qss_color(self._color)};"
        self.setStyleSheet(css)
        self.updateGeometry()

    def _effective_color(self) -> QColor:
        """当前生效的图标颜色：显式颜色优先，否则取 qss 设置的前景色。"""
        if self._color is not None:
            return self._color
        return self.palette().color(self.foregroundRole())

    # --------------------------- 原地旋转 ---------------------------
    def get_angle(self) -> float:
        return self._angle

    def set_angle(self, angle: float):
        angle = float(angle)
        if angle != self._angle:
            self._angle = angle
            self.update()

    angle = Property(float, get_angle, set_angle)

    # --------------------------- 配色 / 字号 ---------------------------
    def get_icon_color(self) -> QColor:
        return self._effective_color()

    def set_icon_color(self, color):
        new_color = QColor(color) if color is not None else QColor()
        if not new_color.isValid():
            new_color = None
        if new_color != self._color:
            self._color = new_color
            # 旋转时由 _effective_color() 自绘；未旋转时 QLabel 取样式表的颜色
            self._apply_style()

    def get_icon_size(self) -> int:
        return self._icon_size

    def set_icon_size(self, size: int):
        size = int(size)
        if size != self._icon_size:
            self._icon_size = size
            self._apply_style()

    icon_color = Property(QColor, get_icon_color, set_icon_color)
    icon_size = Property(int, get_icon_size, set_icon_size)

    def _icon_pixmap(self) -> QPixmap:
        """先把图标按 0° 渲染成 pixmap，再整体旋转绘制。

        直接把文字交给旋转后的 painter 画，在部分平台上不会输出任何像素，
        因此这里始终先渲染成位图再旋转。
        """
        color = self._effective_color()
        dpr = self.devicePixelRatioF()
        key = (self.size(), self.text(), self.font().key(), color.rgba(), dpr)
        if self._pixmap is None or self._pixmap_key != key:
            pm = QPixmap(int(self.width() * dpr), int(self.height() * dpr))
            pm.setDevicePixelRatio(dpr)
            pm.fill(Qt.transparent)

            painter = QPainter(pm)
            painter.setRenderHint(QPainter.Antialiasing, True)
            painter.setRenderHint(QPainter.TextAntialiasing, True)
            painter.setPen(color)
            painter.setFont(self.font())
            painter.drawText(QRect(QPoint(0, 0), self.size()), Qt.AlignCenter, self.text())
            painter.end()

            self._pixmap = pm
            self._pixmap_key = key
        return self._pixmap

    def changeEvent(self, event):
        # 主题 / 样式变化会改变 qss 决定的颜色，缓存的旋转位图必须失效
        if event.type() in (QEvent.PaletteChange, QEvent.StyleChange, QEvent.FontChange):
            self._pixmap = None
            self._pixmap_key = None
        super().changeEvent(event)

    def paintEvent(self, event):
        # 未旋转时走 QLabel 默认绘制，保证与普通图标标签完全一致
        if self._angle % 360.0 == 0.0:
            super().paintEvent(event)
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        rect = QRectF(self.rect())
        painter.translate(rect.center())
        painter.rotate(self._angle)
        painter.translate(-rect.center())
        painter.drawPixmap(0, 0, self._icon_pixmap())

class IconImage(QLabel):
    """内嵌图片图标（QLabel + QPixmap）。

    与 FontIcon（图标字体）不同，它不依赖图标字体，图片直接内嵌在控件里，
    因此完全不受全局 `* { font-size / font-family }` 之类规则影响。

    参数：
        image —— QPixmap / QIcon / 图片文件路径；None 表示暂无图片
        size  —— 目标尺寸：int（正方形）或 QSize；None 表示按原图尺寸

    示例：
        logo = IconImage("logo.png", size=48)                  # 文件路径 + 48×48
        logo = IconImage(QPixmap(48, 48), size=QSize(48, 48))  # QPixmap + 指定尺寸
        logo.set_angle(90)                                     # 原地旋转（可做动画）
    """

    def __init__(self, image=None, size=None, parent=None):
        super().__init__(parent)

        self._source = QPixmap()      # 原图
        self._icon_size = QSize()     # 空 QSize 表示按原图
        self._angle = 0.0

        self.setAlignment(Qt.AlignCenter)
        self.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
        self.setMinimumWidth(0)

        if size is not None:
            self.set_icon_size(size)
        if image is not None:
            self.set_image(image)

    # --------------------------- 图片 ---------------------------
    def set_image(self, image):
        """设置图片：QPixmap / QIcon / 文件路径。"""
        if isinstance(image, QPixmap):
            pixmap = image
        elif isinstance(image, QIcon):
            size = self._icon_size if not self._icon_size.isEmpty() else QSize(64, 64)
            pixmap = image.pixmap(size)
        elif isinstance(image, str):
            pixmap = QPixmap(image)
        elif image is None:
            pixmap = QPixmap()
        else:
            raise TypeError("Image must QPixmap / QIcon / File path.")

        self._source = pixmap
        self._refresh()

    def image(self) -> QPixmap:
        return self._source

    def has_image(self) -> bool:
        return not self._source.isNull()

    def _refresh(self):
        """按目标尺寸等比缩放后显示（保持宽高比）。"""
        if self._source.isNull():
            self.clear()
        else:
            if self._icon_size.isEmpty():
                shown = self._source
            else:
                shown = self._source.scaled(self._icon_size, Qt.KeepAspectRatio,
                                            Qt.SmoothTransformation)
            super().setPixmap(shown)
            self.setFixedSize(shown.size())
        self.updateGeometry()

    # --------------------------- 尺寸 ---------------------------
    def get_icon_size(self) -> QSize:
        return self._icon_size

    def set_icon_size(self, size):
        size = QSize(size, size) if isinstance(size, int) else QSize(size)
        if size != self._icon_size:
            self._icon_size = size
            self._refresh()

    icon_size = Property(QSize, get_icon_size, set_icon_size)

    # --------------------------- 原地旋转（与 FontIcon 一致，可交给动画） ---------------------------
    def get_angle(self) -> float:
        return self._angle

    def set_angle(self, angle: float):
        angle = float(angle)
        if angle != self._angle:
            self._angle = angle
            self.update()

    angle = Property(float, get_angle, set_angle)

    def paintEvent(self, event):
        # 未旋转时走 QLabel 默认绘制
        if self._angle % 360.0 == 0.0 or self.pixmap() is None:
            super().paintEvent(event)
            return

        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.SmoothPixmapTransform, True)

        rect = QRectF(self.rect())
        painter.translate(rect.center())
        painter.rotate(self._angle)
        painter.translate(-rect.center())
        painter.drawPixmap(rect, self.pixmap(), QRectF(self.pixmap().rect()))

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

    def __init__(
        self,
        layout=None,
        parent=None,
        *,
        light_start_color='#ffffff',
        stop=90,
        dark_start_color='#020b20',
        image=None,
        height: int = 350,
        top_left_radius: int = 0
    ) -> None:
        super().__init__(parent)
        self.setObjectName('GradientImage')
        self.setFixedHeight(height)
        # 宽度跟随父组件，高度固定，不会被父布局压缩 / 拉伸。
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setAutoFillBackground(False)
        self.setAttribute(Qt.WA_StyledBackground, False)
        # 左上角是圆角、底部可能整体透明：这些像素不绘制，必须让父级背景
        # 透出来，所以不能声明成 opaque（否则会残留上一次的内容）。
        self.setAttribute(Qt.WA_OpaquePaintEvent, False)

        self.fade_end = 100.0
        self.top_left_radius = top_left_radius

        self._light = self._make_gradient(light_start_color, stop, self.fade_end)
        self._dark = self._make_gradient(dark_start_color, stop, self.fade_end)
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
        self.set_image_fade(stop, self.fade_end)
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
            0, min(self.top_left_radius, rect.width() // 2, rect.height() // 2)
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
