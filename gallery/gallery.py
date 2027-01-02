from PySide6.QtCore import (
    Qt,Signal,QPoint,QObject
)
from PySide6.QtGui import (
    QFont,QColor,QMouseEvent,QImage,
    QRegion,QResizeEvent
)
from PySide6.QtWidgets import (
    QWidget,QVBoxLayout,QHBoxLayout,
    QLabel,QScrollArea,QSizePolicy,QFrame,
    QApplication, QComboBox
)
from PySide6.QtSvgWidgets import QSvgWidget

from bubble.navigate import HighLightPanel
from bubble.uiml import load_layout, register_parser, init_window
from bubble.i18n import i18nManager
from bubble.color_manager import (
    ColorModeManager,
    color_to_rgba
)
from bubble.widgets import (
    IconInput,
    EllipsisLabel,
    FlowGrid
)
from bubble.icon import FontIcon, IconImage, GradientImage
from bubble.glasskit import FrostStyle
from bubble.glasskit.config import backdrop
from bubble.cards import GeneralCard, GalleryCardTheme
from bubble.QUI import * # 上面的导入来解决编辑器报错

from bubble import search
import bubble

import uiml

from pathlib import Path
import os
import sys
import json
from dataclasses import fields as dataclass_fields
import webbrowser
import pyperclip

# To helpers/ is importable.
_GALLERY_FILE = str(Path(__file__).resolve())
_GALLERY_DIR = str(Path(_GALLERY_FILE).parent)
if _GALLERY_DIR not in sys.path:
    sys.path.insert(0, _GALLERY_DIR)
from helpers import url

__version__ = '0.2.1.dev3'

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

class LinkCard(GeneralCard):
    """230×170 的链接卡片：把它排好的 layout 应用到 :class:`GeneralCard`。

    LinkCard 只负责排版（图标 + 标题 + 内容 + 可选外部链接角标）：建好一个
    ``QVBoxLayout`` 后交给 GeneralCard 挂载；外阴影、圆角、主题、玻璃材质
    全部由 GeneralCard 提供，并默认调用 ``addGlassBrush()`` 用上 ``card``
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
        theme: 可选，自定义 GeneralCard 主题（:class:`GeneralCardTheme`）。

    文本块贴底排布：左 ``TEXT_LEFT``、下 ``TEXT_BOTTOM``，标题在上、内容
    在其下 ``TITLE_CONTENT_GAP``。松开鼠标左键（且仍在卡片内）发出
    ``clicked``。LinkCard 默认把 GeneralCard 的 ``clickable`` 打开；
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

    #: 内容 / 角标的浅色与深色配色（不属于 GeneralCardTheme 的 12 项）。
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

        default_theme = {
            'light_border_default': '#eaeaea',
            'light_bg_hover': '#ededed',
            'light_border_hover': '#e6e6e6',
            'light_bg_pressed': '#e7ebef',
            'light_border_pressed': '#e2e4e8'
        }
        if theme is None:
            overrides = {}
        elif isinstance(theme, GalleryCardTheme):
            overrides = {
                field.name: getattr(theme, field.name)
                for field in dataclass_fields(theme)
                if getattr(theme, field.name) is not None
            }
        else:
            overrides = dict(theme)
        self.set_theme({**default_theme, **overrides})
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
        # GeneralCard 提供。
        self.addGlassBrush()
        self._apply_theme()

    # ------------------------------------------------------------------ API
    @property
    def title(self) -> str:
        return self._title.text()

    def set_title(self, text: str) -> None:
        self._title.setText(str(text))

    @property
    def content(self) -> str:
        return self._content.text()

    def set_content(self, text: str) -> None:
        self._content.setText(str(text))

    @property
    def icon(self):
        """卡片右上角的 :class:`IconImage`；没有图标时为 ``None``。"""
        return self._icon

    @property
    def external(self) -> bool:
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
        self._content.setStyleSheet(f'color: {color_to_rgba(secondary)};')
        if self._external_icon is not None:
            self._external_icon.set_icon_color(secondary)

    def mousePressEvent(self, event: QMouseEvent) -> None:
        if self._clickable and event.button() == Qt.LeftButton:
            super().mousePressEvent(event)  # GeneralCard 记录 pressed 状态
            event.accept()
            return
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        if self._clickable and event.button() == Qt.LeftButton:
            was_pressed = self._pressed
            super().mouseReleaseEvent(event)  # GeneralCard 清掉 pressed 状态
            inside = self.rect().contains(event.position().toPoint())
            if was_pressed and inside:
                self.clicked.emit()
            event.accept()
            return
        super().mouseReleaseEvent(event)

CARD_SPACING = 12 #: 首页卡片之间的间距。
CARD_ROW_LEFT = 0 #: 卡片行距内容页左边的距离（0 = 贴左边缘）。
CARD_ANCHOR = 0.8 #: 卡片自身的哪条线对准 Hero 渐变结束点：0.8 = 卡片 80% 高度线。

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
    HEIGHT = 350

    def __init__(self, cards, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._cards = list(cards)
        self._source_cache_key: tuple | None = None
        self._source_cache = QImage()

        # 渐变结束点用 GradientImage 自己的 fade_end（默认 100%）。
        self._hero = GradientImage(
            _home_hero_layout(),
            light_start_color='#d0d9e4',
            dark_start_color='#020b20',
            stop=95,
            image=assets('PagesData', 'home', 'HeaderImage.png'),
            height=self.HEIGHT,
            top_left_radius=8
        )
        self._hero.setParent(self)

        self._row = QWidget(self)
        row = QHBoxLayout(self._row)
        # 外阴影会画到卡片矩形之外：四周（尤其下方 4px 偏移 + 8px 模糊）要
        # 在布局里预留空间，否则阴影会被行 / banner 的边界裁掉。
        shadow = GeneralCard.SHADOW_MARGIN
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
            max(self.HEIGHT,
                self.card_top_y() + LinkCard.HEIGHT + shadow)
        )

    def fade_end_y(self) -> int:
        """Hero 渐变结束点的 y，直接取 Hero 当前设置里的结束百分比。"""
        _, _, end_pct = self._hero.gradient()
        return int(round(self.HEIGHT * end_pct / 100.0))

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
        self._hero.setGeometry(0, 0, self.width(), self.HEIGHT)
        shadow = GeneralCard.SHADOW_MARGIN
        self._row.setGeometry(
            0,
            self.card_top_y() - shadow,
            self.width(),
            LinkCard.HEIGHT + 2 * shadow,
        )

class IconCard(GeneralCard):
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
    bubble_card = GeneralCard(bubble_card_layout)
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
        load_cards(search.search(icon_data, text, keys=['Tags', 'Code', 'Name']))

    searcher = IconInput(left_placeholder='Search icons by name, code, or tags', right_placeholder='\uE71E')
    searcher.setFixedWidth(400)
    searcher.textChanged.connect(search_card)

    flow_layout = QHBoxLayout()
    flow_layout.setContentsMargins(0, 16, 4, 4) # 清除边距
    flow_layout.setSpacing(0)

    flow_card = GeneralCard(layout=flow_layout)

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
color_manager = ColorModeManager()
dev_mode = os.path.exists(os.path.join(_GALLERY_DIR, 'IS_CODE')) # Dev mode

with open(assets('langs.json'), 'r', encoding='utf-8') as f:
    langs = f.read()
with open(assets('githubIcon.svg'), 'r', encoding='utf-8') as f:
    githubicon_raw = f.read()
with open(assets('PagesData', 'fonticon', 'iconsData.json'), 'r', encoding='utf-8') as f:
    icon_data = json.load(f)

register_parser(i18n)
i18n.add_from_json(langs)

reload_githubicon(color_manager.is_dark())
color_manager.theme_changed.connect(reload_githubicon)

if __name__ == '__main__':
    url.register('bubblegallery', [f'"{sys.executable}"', f'"{_GALLERY_FILE}"', 'url', '"%1"'] if dev_mode else [f'{_GALLERY_DIR}/gallery.exe', 'url', '"%1"']) # Register URL

    window_layout = load_layout(assets('uis/mainWindow.uiml'))

    window = init_window(window_layout, color_manager)
    window.show()
    raise SystemExit(app.exec())
