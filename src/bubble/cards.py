from .QUI import *
from .icon import FontIcon, IconImage
from .levels import level_component
from .color_manager import ColorModeManager

from typing import Optional, Union
from enum import IntEnum
from uiml import set_style

from .glasskit import (
    FrostStyle,
    GlassPanel,
    rounded_path,
)
from dataclasses import dataclass, fields

__all__ = ['Card', 'ContentCard', 'ContentCardState', 'PressableRow', 'Expander', 'create_expander_row', 'GradientImage', 'GeneralCard']

def _has_visual_content(label) -> bool:
    """判断图标 / 文字标签是否有内容：有文字或有图片都算。"""
    if label is None:
        return False
    pixmap = label.pixmap() if isinstance(label, QLabel) else None
    if pixmap is not None and not pixmap.isNull():
        return True
    return not _is_empty(label.text())


# ----------------------------- 通用小工具 -----------------------------
def _normalize_text(text) -> str:
    return "" if text is None else str(text)


def _is_empty(text) -> bool:
    """None、空字符串（含仅空白）都算无内容。"""
    return text is None or not str(text).strip()


def _prep_text_label(label: QLabel):
    label.setWordWrap(True)
    label.setMinimumWidth(0)
    label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)


def _hfw_policy(horizontal, vertical) -> QSizePolicy:
    """带 heightForWidth 的尺寸策略。

    自动换行的文字，其高度取决于宽度；只有打开 heightForWidth，
    父布局才能拿到正确高度，否则会按「一行」的最小高度把文字压扁。
    """
    policy = QSizePolicy(horizontal, vertical)
    policy.setHeightForWidth(True)
    return policy


class _HFWContainer(QWidget):
    """把内部布局的 heightForWidth / sizeHint 透传给父布局的容器。

    普通 QWidget 不会把布局的 heightForWidth 暴露出去，父布局于是会
    算出错误高度（要么大得离谱，要么把换行文字压成一行）。
    """

    def heightForWidth(self, width: int) -> int:
        lay = self.layout()
        if lay is not None and lay.hasHeightForWidth():
            return lay.heightForWidth(width)
        return super().heightForWidth(width)

    def sizeHint(self) -> QSize:
        lay = self.layout()
        if lay is not None and lay.hasHeightForWidth() and self.width() > 0:
            return QSize(max(1, lay.sizeHint().width()), max(1, lay.heightForWidth(self.width())))
        return super().sizeHint()


def _as_icon_label(title) -> Optional[QLabel]:
    """把 title 参数（QLabel / QPixmap / QIcon / 图标字符 / None）统一成 QLabel。

    - QLabel：原样使用（例如内嵌图片的 iconImg）
    - QPixmap / QIcon：包成内嵌图片图标 IconImage
    - 其它：按图标字符生成 fonticon
    """
    if title is None or isinstance(title, QLabel):
        return title
    if isinstance(title, (QPixmap, QIcon)):
        return IconImage(image=title)
    return str(title)


class TextLabel(QLabel):
    """带 text_color / text_size 属性的文字标签。

    颜色与字号都写进控件自身样式表，优先级高于全局样式表里的
    `* { color: ...; font-size: ... }`（这类全局规则会覆盖 setFont() 的效果）；
    并可由 qss 里的 `qproperty-text_color` / `qproperty-text_size` 覆盖（见 Gui/res/styles/dark.qss）。

    示例：
        title = TextLabel("副标题", color="#FFFFFF", size=14)
        desc = TextLabel("描述", color="#D1D1D1", size=12)
        desc.set_text_color("#FFB020")     # 也可由 qss 用 qproperty-text_color 覆盖
    """

    def __init__(self, text: str = "", color: str = "#FFFFFF", size: int = 14, parent=None):
        super().__init__(_normalize_text(text), parent)
        self._text_color = QColor(color)
        self._text_size = int(size)
        self._apply_style()

    def _apply_style(self):
        f = self.font()
        f.setPixelSize(self._text_size)
        self.setFont(f)
        # 不在这里写 background：背景交给样式表按层级（level）决定
        self.setStyleSheet(
            f"color: {self._text_color.name()}; "
            f"font-size: {self._text_size}px;"
        )

    def get_text_color(self) -> QColor:
        return self._text_color

    def set_text_color(self, color):
        color = QColor(color)
        if color != self._text_color:
            self._text_color = color
            self._apply_style()

    def get_text_size(self) -> int:
        return self._text_size

    def set_text_size(self, size: int):
        size = int(size)
        if size != self._text_size:
            self._text_size = size
            self._apply_style()

    text_color = Property(QColor, get_text_color, set_text_color)
    text_size = Property(int, get_text_size, set_text_size)


@level_component(contribution=1)
class Card(QWidget):
    """基础卡片：只负责背景、圆角与边框，并挂载一个外部布局。

    参数：
        layout —— 要挂载到卡片上的布局（None 则只是一块背景板）。
                  布局的边距 / 间距完全由调用方决定，Card 不做干预。

    配色：底色 / 边框色的默认值见 _BG、_BORDER，可由 qss 里的
          `.Card { qproperty-bg_color: ...; qproperty-border_color: ...; }` 覆盖；圆角、边框宽度等形状属性仍由代码控制。

    示例：
        layout = QVBoxLayout()
        layout.setContentsMargins(16, 16, 16, 16)
        layout.addWidget(TextLabel("卡片内容"))
        card = Card(layout=layout)
    """

    STYLE_CLASS = "Card"

    _BG = "#323232"        # 默认底色（qss 未加载时的兜底值）
    _BORDER = "#232323"    # 默认边框色
    _RADIUS = 4            # 圆角（形状，不由 qss 控制）
    _BORDER_WIDTH = 1      # 边框宽度（形状，不由 qss 控制）

    def __init__(self, layout=None, parent=None):
        super().__init__(parent)

        # ---- 形状参数 ----
        self._radius = self._RADIUS
        self._border_width = self._BORDER_WIDTH

        # ---- 配色（默认值，可被 qss 覆盖）----
        self._bg_color = QColor(self._BG)
        self._border_color = QColor(self._BORDER)

        self.setSizePolicy(_hfw_policy(QSizePolicy.Expanding, QSizePolicy.Preferred))

        if layout is not None:
            self.mount_layout(layout)

        set_style(self, self.STYLE_CLASS)

    # --------------------------- 高度随宽度变化（换行文字） ---------------------------
    def heightForWidth(self, width: int) -> int:
        """返回布局在给定宽度下所需的高度（供父布局使用）。"""
        lay = self.layout()
        if lay is not None and lay.hasHeightForWidth():
            return lay.heightForWidth(width)
        return super().heightForWidth(width)

    def sizeHint(self) -> QSize:
        """宽度已知时按换行后的高度给建议尺寸（否则 Qt 会算出巨大且错误的高度）。"""
        lay = self.layout()
        if lay is not None and lay.hasHeightForWidth():
            width = self.width()
            if width > 0:
                return QSize(max(1, lay.sizeHint().width()), max(1, lay.heightForWidth(width)))
        return super().sizeHint()

    def _sync_content_height(self):
        """把自身最小高度锁到「当前宽度下换行后的自然高度」。

        换行文字的高度取决于宽度，而父布局只会在尺寸变化时重新询问一次，
        因此这里在每次尺寸变化后主动把最小高度对齐，避免被父布局压扁
        （典型场景：Expander 展开时把多行描述压成一行）。
        """
        lay = self.layout()
        if lay is None or not lay.hasHeightForWidth():
            return
        width = self.width()
        if width <= 0:
            return

        lay.invalidate()
        natural = lay.heightForWidth(width)
        if natural > 0 and self.minimumHeight() != natural:
            self.setMinimumHeight(natural)
            self.updateGeometry()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._sync_content_height()

    def showEvent(self, event):
        super().showEvent(event)
        self._sync_content_height()

    # --------------------------- 配色 ---------------------------
    def get_bg_color(self) -> QColor:
        return self._bg_color

    def set_bg_color(self, color):
        color = QColor(color)
        if color != self._bg_color:
            self._bg_color = color
            self.update()

    def get_border_color(self) -> QColor:
        return self._border_color

    def set_border_color(self, color):
        color = QColor(color)
        if color != self._border_color:
            self._border_color = color
            self.update()

    bg_color = Property(QColor, get_bg_color, set_bg_color)
    border_color = Property(QColor, get_border_color, set_border_color)

    # --------------------------- 布局挂载 ---------------------------
    def mount_layout(self, layout):
        """把外部布局挂载为卡片布局（会替换已有布局）。"""
        old = self.layout()
        if old is not None and old is not layout:
            while old.count():
                item = old.takeAt(0)
                w = item.widget()
                if w is not None:
                    w.setParent(None)
            # 交给临时 widget 释放旧布局，否则 setLayout 会拒绝安装新布局
            QWidget().setLayout(old)
        self.setLayout(layout)

    # --------------------------- 自绘 ---------------------------
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)

        rect = QRectF(self.rect())

        path = QPainterPath()
        path.addRoundedRect(rect, self._radius, self._radius)
        painter.fillPath(path, self._bg_color)

        # QPen 宽度为 0 时是 cosmetic pen（仍会画 1px），无边框必须直接跳过描边
        if self._border_width > 0:
            pen = QPen(self._border_color)
            pen.setWidthF(self._border_width)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            inner = rect.adjusted(0.5, 0.5, -0.5, -0.5)
            painter.drawRoundedRect(inner, self._radius, self._radius)


class ContentCardState(IntEnum):
    """ContentCard 的显示模式。

    Wide / Warp / NoIcon 是卡片实际可能处于的显示模式；Auto 只用于
    setCardMode() 恢复按宽度自适应，不会出现在 cardModeChanged 信号里。
    cardStateChanged 只会广播 Wide / Warp；cardModeChanged 广播 Wide / Warp / NoIcon。

    示例：
        card.setCardMode(ContentCardState.Warp)   # 强制窄模式
        card.setCardMode(ContentCardState.Auto)   # 恢复自动
    """

    Wide = 0
    Warp = 1
    NoIcon = 2
    Auto = 3


class ContentCard(Card):
    """可自定义的内容卡片（宽 / 窄模式自适应），布局由 Card 基类挂载。

    参数：
        title       —— 图标 QLabel（用 fonticon() 生成）；None 表示无图标
        subtitle    —— 子标题文字
        description —— 描述文字

    宽模式：
        [图标] ←20px→ [副标题]                   ←32px→ [右侧 layout]
                      [描述（自动换行）]

    窄模式：
        [图标] ←20px→ [副标题]
                      ↓ 2px
                      [描述]
                      ↓ 8px
                      [右侧 layout（左对齐）]

    阈值参数：
        wrap_threshold     —— 组件宽度 < 该值时切到窄模式（默认 475）
        no_icon_threshold  —— 组件宽度 < 该值时隐藏图标（默认 100）

    空内容处理（None / 空字符串 / 纯空白 都视为「无内容」，对应布局项隐藏）：
        title 为空       —— 按无图标模式处理，中间列不再保留 20px 缩进
        subtitle 为空    —— 隐藏副标题，剩下的描述居中
        description 为空 —— 隐藏描述，剩下的副标题居中
        subtitle 与 description 都为空 —— 两个布局项都隐藏，中间列收敛为 0 宽（不再进入窄模式）

    显示模式（ContentCardState，忽略当前宽度强制切换）：
        Wide   —— 强制宽模式（图标 + 文字并排、右侧 layout 贴右）
        Warp   —— 强制窄模式（右侧 layout 换到描述下方）
        NoIcon —— 强制隐藏图标（宽 / 窄保持当前设置），等同 hideIcon(True)
        Auto   —— 恢复按宽度自适应；只用于 setCardMode，不会出现在 cardModeChanged 里
        Wide / Warp / Auto 只切换宽 / 窄，不改变图标显隐（图标由 hideIcon / NoIcon 单独控制）。

    信号：
        cardModeChanged(旧模式, 新模式) —— 显示模式变化（Wide / Warp / NoIcon），
                                          参数都是 ContentCardState
        cardStateChanged(新模式)        —— 只有宽 / 窄布局变化时发出（只有 Wide / Warp）：
                                          手动切 Wide / Warp 总会广播一次；
                                          Auto 结果与当前状态不同才广播 Wide / Warp
                                          （宽度小到自动隐藏图标时按 Warp 算）；
                                          尺寸变化导致宽 / 窄切换时广播；
                                          NoIcon / ShowIcon 只改图标，不广播。
        IconHided(bool)                 —— 图标显隐变化，bool 为更新后是否隐藏
        hideIcon(bool)：True 强制隐藏，False 恢复自动（Auto 模式下宽度低于
        no_icon_threshold 时仍会隐藏）。
        hideIcon(bool) 单独控制图标：True 强制隐藏；False 恢复自动
        （Auto 模式下宽度低于 no_icon_threshold 时仍会隐藏）。

    示例：
        right = QHBoxLayout()
        right.addWidget(fonticon("\uE76C", size=14))
        card = ContentCard(
            title=fonticon("\uE799", size=20),
            subtitle="Wi-Fi",
            description="已连接：Office-5G",
            right_layout=right,
        )
        card.set_subtitle("蓝牙")            # 文字可随时修改
        card.setCardMode(ContentCardState.Warp)    # 强制窄模式
        card.setCardMode(ContentCardState.Auto)    # 恢复按宽度自适应
        card.hideIcon(True)                        # 单独隐藏图标
        card.hideIcon(False)                       # 恢复显示（不影响宽 / 窄）
        card.cardModeChanged.connect(lambda old, new: print(old, new))
        card.cardStateChanged.connect(lambda state: print(state))
        card.IconHided.connect(lambda hidden: print(hidden))
    """

    cardModeChanged = Signal(ContentCardState, ContentCardState)
    cardStateChanged = Signal(ContentCardState)
    IconHided = Signal(bool)

    _ICON_GAP = 20         # 图标 ↔ 中间列
    _CONTENT_GAP = 32      # 中间列 ↔ 右侧 layout（宽模式）
    _NARROW_TOP_GAP = 8    # 右侧 layout 顶部额外间距（窄模式）
    _ROW_GAP = 2           # 副标题 ↔ 描述

    _SUBTITLE_COLOR = "#FFFFFF"    # 默认配色，可由 qss 的 .CardSubtitle 覆盖
    _DESC_COLOR = "#D1D1D1"        # 默认配色，可由 qss 的 .CardDescription 覆盖
    _SUBTITLE_SIZE = 14            # 字号（写进标签自身样式表，不受全局 `*` 影响）
    _DESC_SIZE = 12

    def __init__(self, title="\uE799", subtitle="副标题文字",
                 description="描述说明文字", right_layout=None,
                 wrap_threshold=475, no_icon_threshold=100, parent=None):
        self._wrap_threshold = wrap_threshold
        self._no_icon_threshold = no_icon_threshold

        # ---- 状态 ----
        self._width_mode = ContentCardState.Auto     # 宽度模式：Auto / Wide / Warp
        self._hide_icon = False                      # hideIcon() 的强制隐藏标记
        self._card_mode = ContentCardState.Wide      # 当前显示模式（供 cardModeChanged）
        self._card_state = ContentCardState.Wide     # 已上报的宽 / 窄布局状态（供 cardStateChanged）
        self._icon_hidden = False                    # 已上报的图标隐藏状态（供 IconHided）
        self._is_narrow = False
        self._icon_visible = True
        self._mid_empty = False
        self._suspend = False
        self._has_title = False
        self._has_subtitle = False
        self._has_description = False

        subtitle = _normalize_text(subtitle)
        description = _normalize_text(description)

        # ================= 根布局（交给 Card 基类挂载） =================
        self._root = QHBoxLayout()
        self._root.setContentsMargins(16, 16, 16, 16)
        # spacing = 0，水平间距全部由 mid_layout 的 left margin
        # 和右侧 layout 的 left margin 精确控制
        self._root.setSpacing(0)

        super().__init__(layout=self._root, parent=parent)

        # 垂直方向按内容高度收敛（仍保留 heightForWidth，换行文字才能算对高度）
        self.setSizePolicy(_hfw_policy(QSizePolicy.Expanding, QSizePolicy.Fixed))

        # ================= 第一列：图标（外部传入的 QLabel，None 则整列省略） =================
        self._title_label = _as_icon_label(title)
        if self._title_label is not None:
            self._root.addWidget(self._title_label, 0, Qt.AlignVCenter)

        # ================= 第二列：副标题 + 描述 =================
        # 中间列放在容器里，副标题与描述都为空时该列收敛为 0 宽（不占位），
        # 但仍保留拉伸因子，保证右侧 layout 依旧贴右。
        self._mid_container = _HFWContainer(self)
        self._mid_container.setSizePolicy(
            _hfw_policy(QSizePolicy.Expanding, QSizePolicy.Preferred))
        self._mid_container.setMinimumWidth(0)

        self._mid_layout = QVBoxLayout(self._mid_container)
        # left = 24 → 图标 ↔ 中间列内容 24px
        self._mid_layout.setContentsMargins(self._ICON_GAP, 0, 0, 0)
        self._mid_layout.setSpacing(self._ROW_GAP)

        self._subtitle_label = TextLabel(subtitle, self._SUBTITLE_COLOR, self._SUBTITLE_SIZE)
        _prep_text_label(self._subtitle_label)
        set_style(self._subtitle_label, "CardSubtitle")

        self._desc_label = TextLabel(description, self._DESC_COLOR, self._DESC_SIZE)
        _prep_text_label(self._desc_label)
        set_style(self._desc_label, "CardDescription")

        self._mid_layout.addWidget(self._subtitle_label, 1, Qt.AlignVCenter)
        self._mid_layout.addWidget(self._desc_label, 1, Qt.AlignVCenter)

        self._root.addWidget(self._mid_container, 1)

        # ================= 第三列：右侧 layout 容器 =================
        self._right_container = QWidget(self)
        self._right_container.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
        self._right_container.setMinimumWidth(0)
        self._root.addWidget(self._right_container, 0, Qt.AlignVCenter)

        if right_layout is not None:
            self.set_right_layout(right_layout)

        self._sync_content_state()

    # --------------------------- 帮助函数 ---------------------------
    def _sync_content_state(self):
        """按 title / subtitle / description 是否有内容（文字或图片）同步可见性。"""
        self._has_title = _has_visual_content(self._title_label)
        self._has_subtitle = _has_visual_content(self._subtitle_label)
        self._has_description = _has_visual_content(self._desc_label)

        if self._title_label is not None:
            self._title_label.setVisible(self._has_title)
        self._subtitle_label.setVisible(self._has_subtitle)
        self._desc_label.setVisible(self._has_description)

        # 副标题与描述都没有 → 中间列无内容（宽度收敛为 0，不占位）
        mid_empty = not (self._has_subtitle or self._has_description)
        if mid_empty != self._mid_empty:
            self._mid_empty = mid_empty
            self._apply_right_margins_for_mode()
            self._update_layout_mode()
            self.updateGeometry()
        self._sync_content_height()

    # --------------------------- 文字自定义 ---------------------------
    def set_title(self, title: Optional[Union[QLabel, str]]):
        """设置图标；传入 QLabel（fonticon() 生成）或在位替换旧的图标。"""
        label = _as_icon_label(title)
        old = self._title_label
        if label is not old:
            index = self._root.indexOf(old) if old is not None else 0
            if old is not None:
                self._root.removeWidget(old)
                old.setParent(None)
            self._title_label = label
            if label is not None:
                self._root.insertWidget(index, label, 0, Qt.AlignVCenter)
        self._sync_content_state()
        self._update_layout_mode()

    def title(self) -> Optional[QLabel]:
        return self._title_label

    def set_subtitle(self, text: Optional[str]):
        self._subtitle_label.setText(_normalize_text(text))
        self._sync_content_state()
        self._update_layout_mode()

    def subtitle(self) -> str:
        return self._subtitle_label.text()

    def set_description(self, text: Optional[str]):
        self._desc_label.setText(_normalize_text(text))
        self._sync_content_state()
        self._update_layout_mode()

    def description(self) -> str:
        return self._desc_label.text()

    # --------------------------- 右侧 layout 自定义 ---------------------------
    def set_right_layout(self, layout):
        old = self._right_container.layout()
        if old is not None:
            while old.count():
                item = old.takeAt(0)
                w = item.widget()
                if w is not None:
                    w.setParent(None)
            QWidget().setLayout(old)

        self._right_container.setLayout(layout)
        # Card 内部统一管理间距，不保留用户 layout 的外部边距
        self._apply_right_margins_for_mode()

        if self.isVisible():
            self._update_layout_mode()

    def right_container(self) -> QWidget:
        return self._right_container

    # --------------------------- 间距随模式调整 ---------------------------
    def _apply_right_margins_for_mode(self):
        """Card 内部统一为右侧 layout 设定边距：
        - 宽模式：left = 32  → 与描述保持 32px
        - 窄模式：left = 0、top = 8 → 与描述左对齐，且行间 4 + 8 = 12px
        - 中间列隐藏：left = 0 → 不保留与空中间列的间隔
        """
        lay = self._right_container.layout()
        if lay is None:
            return
        if self._is_narrow:
            lay.setContentsMargins(0, self._NARROW_TOP_GAP, 0, 0)
        elif self._mid_empty:
            lay.setContentsMargins(0, 0, 0, 0)
        else:
            lay.setContentsMargins(self._CONTENT_GAP, 0, 0, 0)

    # --------------------------- 模式切换 ---------------------------
    def _switch_mode(self, narrow: bool):
        if self._suspend or narrow == self._is_narrow:
            return
        self._suspend = True
        try:
            if narrow:
                self._apply_narrow()
            else:
                self._apply_wide()
        finally:
            self._suspend = False

    def _apply_wide(self):
        self._mid_layout.removeWidget(self._right_container)
        self._right_container.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
        self._root.addWidget(self._right_container, 0, Qt.AlignVCenter)
        self._is_narrow = False
        self._apply_right_margins_for_mode()
        self._right_container.show()
        self.updateGeometry()

    def _apply_narrow(self):
        self._root.removeWidget(self._right_container)
        self._right_container.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self._mid_layout.addWidget(self._right_container, 0, Qt.AlignLeft)
        self._is_narrow = True
        self._apply_right_margins_for_mode()
        self._right_container.show()
        self.updateGeometry()

    def _set_card_mode(self, mode: ContentCardState):
        """更新当前显示模式并发出 cardModeChanged（Auto 不会作为状态出现）。"""
        if mode == self._card_mode:
            return
        old = self._card_mode
        self._card_mode = mode
        self.cardModeChanged.emit(old, mode)

    def _set_card_state(self, state: ContentCardState):
        """更新宽 / 窄布局状态并发出 cardStateChanged（只有 Wide / Warp）。"""
        if state == self._card_state:
            return
        self._card_state = state
        self.cardStateChanged.emit(state)

    def _set_icon_hidden(self, hidden: bool):
        """更新图标显隐状态并发出 IconHided（bool 为更新后是否隐藏）。"""
        hidden = bool(hidden)
        if hidden == self._icon_hidden:
            return
        self._icon_hidden = hidden
        self.IconHided.emit(hidden)

    def _update_layout_mode(self):
        """按模式 / 宽度更新图标与宽窄布局，并同步 cardModeChanged。"""
        if self._suspend:
            return

        width = self.width()
        auto = self._width_mode == ContentCardState.Auto

        self._suspend = True
        try:
            # --- 图标可见性 ---
            # 强制模式忽略宽度阈值；Auto 才按 no_icon_threshold 自动隐藏
            if self._hide_icon:
                show_icon = False
            elif auto and width > 0:
                show_icon = self._has_title and width >= self._no_icon_threshold
            else:
                show_icon = self._has_title

            if self._title_label is not None and show_icon != self._icon_visible:
                self._title_label.setVisible(show_icon)
                self._icon_visible = show_icon
            # 图标隐藏（或被隐藏的中间列）时不再需要 24px 左缩进
            left = self._ICON_GAP if (show_icon and not self._mid_empty) else 0
            m = self._mid_layout.contentsMargins()
            if m.left() != left:
                self._mid_layout.setContentsMargins(left, m.top(), m.right(), m.bottom())

            # --- 宽 / 窄 ---
            if auto:
                if width <= 0:
                    narrow = self._is_narrow          # 尺寸未知时保持现状
                elif self._mid_empty:
                    narrow = False                    # 中间列没有文字时无需换行
                else:
                    narrow = width < self._wrap_threshold
            else:
                narrow = self._width_mode == ContentCardState.Warp
        finally:
            self._suspend = False

        self._switch_mode(narrow)

        # --- 当前布局状态 / 图标状态 / 组合显示模式 ---
        state = ContentCardState.Warp if self._is_narrow else ContentCardState.Wide
        icon_hidden = bool(self._has_title and not show_icon)
        # 图标隐藏时 cardModeChanged 上报 NoIcon；Auto 永远不会作为状态出现
        mode = ContentCardState.NoIcon if icon_hidden else state

        self._set_icon_hidden(icon_hidden)
        self._set_card_state(state)
        self._set_card_mode(mode)

    # --------------------------- 显示模式 ---------------------------
    def setCardMode(self, mode: ContentCardState):
        """强制切换显示模式（不论当前宽度）。

        mode 取 ContentCardState：
            Wide   —— 强制宽模式，并广播 cardStateChanged(Wide)
            Warp   —— 强制窄模式，并广播 cardStateChanged(Warp)
            NoIcon —— 强制隐藏图标，宽 / 窄保持当前设置（等同 hideIcon(True)）；
                      只改图标，不广播 cardStateChanged
            Auto   —— 恢复按宽度自动切换；解析结果与当前状态不同才广播
                      Wide / Warp（不会广播 Auto）
        Wide / Warp / Auto 只切换宽 / 窄，不改变图标显隐；要重新显示图标请调 hideIcon(False)。
        手动切 Wide / Warp 时总会广播一次 cardStateChanged（即使状态没变）。
        """
        mode = ContentCardState(mode)
        if mode == ContentCardState.NoIcon:
            self.hideIcon(True)
            return
        previous_state = self._card_state
        self._width_mode = mode
        self._update_layout_mode()
        if mode in (ContentCardState.Wide, ContentCardState.Warp) and previous_state == mode:
            # 状态真正变化时 _update_layout_mode 已经发过；这里补发“手动切到相同状态”
            self.cardStateChanged.emit(mode)

    def hideIcon(self, hidden: bool = True):
        """单独控制图标显隐（与宽 / 窄模式无关）。

        hidden=True 时无论宽度都隐藏图标（优先于 Wide / Warp 模式）；
        hidden=False 恢复自动：强制模式（Wide / Warp）下直接显示，
        Auto 模式下仍受 no_icon_threshold 限制。
        图标显隐实际发生变化时发出 IconHided(bool)。
        setCardMode(Wide / Warp / Auto) 不会改变这里的强制隐藏；要显示图标请调 hideIcon(False)。
        """
        hidden = bool(hidden)
        if hidden == self._hide_icon:
            return
        self._hide_icon = hidden
        self._update_layout_mode()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        self._update_layout_mode()

    def showEvent(self, event):
        super().showEvent(event)
        self._update_layout_mode()

@level_component(contribution=0)
class PressableRow(Card):
    """可按下的一行（下拉按钮 / 下拉菜单项）：悬浮与按下变色，释放时触发槽函数。

    参数：
        layout   —— 行内布局（挂载到 Card 上，边距由调用方决定）
        on_click —— 释放时调用的槽函数；也可以连接 clicked 信号
        variant  —— 样式变体：
                    "default" 独立使用：无边框、透明背景、上下左右 8px 内边距、4px 圆角，
                              悬浮 / 按下只改背景色
                    "menu"    挂载在 Expander 下时使用：卡片底色 + 边框配色

    挂载时切换样式（与 layout 挂载同理）：Expander.add_layout 会把 PressableRow
    切到 "menu" 变体；也可直接调用 set_variant()。

    配色：普通 / 悬浮 / 按下三套 class 都在 qss 里
          （.PressableRow / .PressableRowHover / .PressableRowPressed 与
          .ExpanderRow / .ExpanderRowHover / .ExpanderRowPressed，见 Gui/res/styles/dark.qss），
          代码只按状态与变体调用 set_style 切换 class。

    信号：
        clicked  —— 在行内释放时触发（按下后拖出再拖回、仍在行内释放也算）
        pressed  —— 按下时触发（按住拖出后拖回会再次触发，与 QPushButton 一致）
        released —— 松开或按住拖出时触发（与 QPushButton 一致）

    示例：
        row_layout = QHBoxLayout()
        row_layout.addWidget(fonticon("\uE713", size=16))
        row_layout.addWidget(TextLabel("菜单项"), 1)
        row = PressableRow(layout=row_layout, on_click=lambda: print("clicked"))
        row.clicked.connect(lambda: print("clicked signal"))
        row.pressed.connect(lambda: print("pressed"))
        row.released.connect(lambda: print("released"))
    """

    clicked = Signal()
    pressed = Signal()
    released = Signal()

    VARIANT_DEFAULT = "default"
    VARIANT_MENU = "menu"

    STYLE_CLASS = "PressableRow"
    HOVER_CLASS = "PressableRowHover"
    PRESSED_CLASS = "PressableRowPressed"

    MENU_STYLE_CLASS = "ExpanderRow"
    MENU_HOVER_CLASS = "ExpanderRowHover"
    MENU_PRESSED_CLASS = "ExpanderRowPressed"

    _CLASSES = {
        VARIANT_DEFAULT: (STYLE_CLASS, HOVER_CLASS, PRESSED_CLASS),
        VARIANT_MENU: (MENU_STYLE_CLASS, MENU_HOVER_CLASS, MENU_PRESSED_CLASS),
    }

    _BG = "#343434"        # menu 变体默认配色（qss 未加载时的兜底值）
    _BORDER = "#232323"
    _RADIUS = 4            # 圆角（形状，不由 qss 控制）
    _BORDER_WIDTH = 1      # menu 变体边框宽度（default 变体无边框）
    _PADDING = 8           # default 变体上下左右内边距

    def __init__(self, layout=None, on_click=None, parent=None,
                 variant=VARIANT_DEFAULT):
        # Card.__init__ 会读取 _source_margins / variant 相关状态
        self._variant = self._normalize_variant(variant)
        self._source_margins = None

        super().__init__(layout=layout, parent=parent)

        self._on_click = on_click
        self._hover = False
        self._pressed = False
        self._down = False

        # 背景自绘（paintEvent），不需要 QSS 背景
        self.setCursor(Qt.PointingHandCursor)
        self._apply_variant()

    # --------------------------- 变体 ---------------------------
    @classmethod
    def _normalize_variant(cls, variant) -> str:
        if variant not in cls._CLASSES:
            raise ValueError(f"Unknow PressableRow :{variant!r}")
        return variant

    def variant(self) -> str:
        return self._variant

    def set_variant(self, variant):
        """切换样式变体（挂载到 Expander 时由 Expander 调用）。"""
        variant = self._normalize_variant(variant)
        if variant == self._variant:
            return
        self._variant = variant
        self._apply_variant()

    def _apply_variant(self):
        """按变体设置形状、内边距与配色 class。"""
        if self._variant == self.VARIANT_MENU:
            self._border_width = self._BORDER_WIDTH
        else:
            self._border_width = 0
        self._radius = self._RADIUS

        self._apply_padding()
        self._sync_state_class()
        self._sync_content_height()
        self.updateGeometry()
        self.update()

    # --------------------------- 内边距 ---------------------------
    def mount_layout(self, layout):
        """挂载布局时记录调用方边距，便于切回 menu 变体时恢复。"""
        super().mount_layout(layout)
        self._source_margins = layout.contentsMargins()
        self._apply_padding()

    def _apply_padding(self):
        """default 变体：上下左右 8px；menu 变体：恢复调用方设置的边距。"""
        lay = self.layout()
        if lay is None:
            return
        if self._variant == self.VARIANT_MENU:
            if self._source_margins is None:
                return
            target = self._source_margins
        else:
            target = QMargins(self._PADDING, self._PADDING,
                              self._PADDING, self._PADDING)
        if lay.contentsMargins() != target:
            lay.setContentsMargins(target)
            self.updateGeometry()

    # --------------------------- 交互 ---------------------------
    def set_on_click(self, on_click):
        self._on_click = on_click

    def _base_bg_color(self) -> QColor:
        return QColor(self._BG) if self._variant == self.VARIANT_MENU else QColor(0, 0, 0, 0)

    def _base_border_color(self) -> QColor:
        return QColor(self._BORDER) if self._variant == self.VARIANT_MENU else QColor(0, 0, 0, 0)

    def _sync_state_class(self):
        """按当前状态切换样式 class（颜色定义在 qss 里）。"""
        normal, hover, pressed = self._CLASSES[self._variant]
        if self._pressed:
            set_style(self, pressed)
        elif self._hover:
            set_style(self, hover)
        else:
            # qss 未提供对应 class 时也要干净地回到常态配色
            self._bg_color = self._base_bg_color()
            self._border_color = self._base_border_color()
            set_style(self, normal)

    def _set_down(self, down: bool):
        """更新按下状态并发出 pressed / released（与 QPushButton 一致）。"""
        down = bool(down)
        if down == self._down:
            return
        self._down = down
        self._pressed = down
        self._sync_state_class()
        if down:
            self.pressed.emit()
        else:
            self.released.emit()

    def enterEvent(self, event):
        self._hover = True
        self._sync_state_class()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._hover = False
        if not self._down:
            self._pressed = False
        self._sync_state_class()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._hover = True
            if not self._down and self.rect().contains(event.position().toPoint()):
                self._set_down(True)
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        # 与 QPushButton 一致：按住拖出时 released、拖回时再次 pressed
        if event.buttons() & Qt.LeftButton:
            inside = self.rect().contains(event.position().toPoint())
            if inside != self._down:
                self._set_down(inside)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton and self._down:
            inside = self.rect().contains(event.position().toPoint())
            self._set_down(False)
            if inside:
                self._emit_click()
        super().mouseReleaseEvent(event)

    def _emit_click(self):
        self.clicked.emit()
        if self._on_click is not None:
            self._on_click()

    def trigger(self):
        """程序化触发一次点击（等价 QPushButton.click()：pressed → released → clicked）。"""
        self._set_down(True)
        self._set_down(False)
        self._emit_click()


class _Divider(QFrame):
    """下拉内容之间的 1px 分割线。

    颜色默认值见 _COLOR，可由 qss 里的
    `.ExpanderDivider { qproperty-color: ... }` 覆盖（见 Gui/res/styles/dark.qss）。

    示例：
        line = _Divider()
        line.setFixedHeight(1)
        line.set_color("#3A3A3A")     # 或交给 qss 的 .ExpanderDivider
    """

    STYLE_CLASS = "ExpanderDivider"

    _COLOR = "#232323"

    def __init__(self, parent=None):
        super().__init__(parent)
        self._color = QColor(self._COLOR)
        self._apply_color()
        set_style(self, self.STYLE_CLASS)

    def _apply_color(self):
        self.setStyleSheet(f"background-color: {self._color.name()}; border: none;")

    def get_color(self) -> QColor:
        return self._color

    def set_color(self, color):
        color = QColor(color)
        if color != self._color:
            self._color = color
            self._apply_color()

    color = Property(QColor, get_color, set_color)

def _add_smart(layout, obj, stretch: int = 0):
    """把一个控件 / 布局 / 布局项添加到布局里（按类型自动选择 addWidget / addLayout / addItem）。

    示例：
        row = QHBoxLayout()
        add_smart(row, fonticon("\uE799"))          # QWidget → addWidget
        add_smart(row, QVBoxLayout(), stretch=1)    # QLayout  → addLayout
    """
    if isinstance(obj, QWidget):
        layout.addWidget(obj, stretch)
    elif isinstance(obj, QLayout):
        layout.addLayout(obj, stretch)
    elif isinstance(obj, QLayoutItem):
        layout.addItem(obj)
    else:
        raise TypeError(f"add_smart not supported type: {type(obj).__name__}")


def _iter_labels(widget: QWidget):
    """遍历控件自身（若是文字标签）及其内部的文字标签。"""
    if isinstance(widget, QLabel):
        yield widget
    yield from widget.findChildren(QLabel)


def _one_char_width(label: QLabel) -> int:
    """一个字符的最小宽度（一行至少能放一个字符）。"""
    fm = label.fontMetrics()
    return max(1, fm.horizontalAdvance("M"), fm.horizontalAdvance("字"))


def _as_side_widget(obj, hfw: bool = False):
    """把一侧内容统一成可设置尺寸策略的控件；spacer 等无法包装的对象原样返回。

    传入 QLayout 时会包进容器：外层行已提供内边距，内部布局的默认 9px 边距
    （Qt 默认值）必须清零，否则那一侧会比纯控件高 18px，内容还会内缩。
    hfw=True 用支持 heightForWidth 的容器（供左侧换行压缩使用）。
    """
    if isinstance(obj, QWidget):
        return obj
    if isinstance(obj, QLayout):
        container = _HFWContainer() if hfw else QWidget()
        obj.setContentsMargins(0, 0, 0, 0)
        container.setLayout(obj)
        return container
    if isinstance(obj, QLayoutItem):
        widget = obj.widget()
        if widget is not None:
            return widget
        layout = obj.layout()
        if layout is not None:
            return _as_side_widget(layout, hfw)
    return obj


def _prepare_expander_side(obj, compressible: bool):
    """按左右两侧的不同需求设置尺寸策略。

    左侧（compressible=True）：文字自动换行，可一路压缩到一行一个字符；
    右侧（compressible=False）：保持原有尺寸，不随可用宽度收缩。
    """
    widget = _as_side_widget(obj, hfw=compressible)
    if not isinstance(widget, QWidget):
        return obj

    if compressible:
        for label in _iter_labels(widget):
            label.setWordWrap(True)
            label.setMinimumWidth(_one_char_width(label))
            label.setSizePolicy(_hfw_policy(QSizePolicy.Preferred, QSizePolicy.Preferred))
        if isinstance(widget, QLabel):
            widget.setSizePolicy(_hfw_policy(QSizePolicy.Preferred, QSizePolicy.Preferred))
        else:
            policy = widget.sizePolicy()
            policy.setHorizontalPolicy(QSizePolicy.Preferred)
            lay = widget.layout()
            # 只有真正支持 heightForWidth 的内容才开启，否则布局会算出错误高度
            policy.setHeightForWidth(bool(lay is not None and lay.hasHeightForWidth()))
            widget.setSizePolicy(policy)
            # 容器最小宽度 = 内部内容的最小宽度（文字已按一个字符为下限）
            widget.setMinimumWidth(widget.minimumSizeHint().width())
    else:
        # 不换行 + Fixed：sizeHint 即上限，右侧不会被压缩
        for label in _iter_labels(widget):
            label.setWordWrap(False)
            label_policy = label.sizePolicy()
            label_policy.setHeightForWidth(False)
            label.setSizePolicy(label_policy)
        policy = widget.sizePolicy()
        policy.setHorizontalPolicy(QSizePolicy.Fixed)
        policy.setHeightForWidth(False)
        widget.setSizePolicy(policy)
    return widget

def create_expander_row(left_widget, right_widget, press_command=None) -> PressableRow | QLayout:
    '''
    创建一个两边布局的项目

    左侧按可用宽度自动换行压缩（最小压缩到一行一个字符），右侧保持原尺寸不被压缩。

    参数：
        left_widget   —— 左侧组件
        right_widget  —— 右侧组件
        press_command —— 按下的操作，为None不注册

    示例：
        row = create_expander_row(
            TextLabel("Wi-Fi"),                        # 左侧：可压缩、自动换行
            fonticon("\uE72E", size=14),               # 右侧：保持原尺寸
            press_command=lambda: print("clicked"),    # 传入则返回 PressableRow
        )
        expander = Expander(layouts=[row])
    '''
    layout = QHBoxLayout()
    layout.setContentsMargins(60, 20, 16, 20)

    _add_smart(layout, _prepare_expander_side(left_widget, compressible=True), stretch=1)
    _add_smart(layout, _prepare_expander_side(right_widget, compressible=False), stretch=0)

    if press_command:
        return PressableRow(layout=layout, on_click=press_command)
    else:
        return layout

class Expander(Card):
    """下拉框（Expander）：标题行常显，下拉区可挂载多个布局，1px 分割线分隔。

    参数：
        title        —— 图标 QLabel（用 fonticon() 生成）；None 表示无图标
        subtitle     —— 标题文字
        description  —— 描述文字
        layouts      —— 下拉内容列表，元素可以是 QLayout，也可以是 QWidget
                        （例如 PressableRow，按下触发槽函数；挂载时会自动切到
                        「菜单」样式变体）；相邻两项间自动插入 1px 分割线
        expanded     —— 初始是否展开（默认收起）
        duration     —— 展开 / 收起动画时长（ms），<= 0 表示立即切换
        right_layout —— 自定义右侧布局（可选），放在下拉箭头左侧，间隔 8px；
                        用法与 ContentCard 的 right_layout 一致

    信号：
        toggled(bool)            —— 展开状态变化后发出（旧信号，保留兼容）
        expandStateChanged(bool) —— 展开状态变化后发出，bool 为变化后的展开状态

    配色：下拉区底色 / 文字 / 箭头 / 分割线的颜色都在 qss 里
          （.Expander、.ExpanderSubtitle、.ExpanderDescription、.ExpanderArrow、
          .ExpanderDivider，见 Gui/res/styles/dark.qss），代码只用 set_style 挂 class，
          具体颜色值不写在代码里。

    布局（不随宽度自适应缩放）：
        16px │ 图标(跨两行) 20px 标题 ···· [右侧布局] 8px 箭头(居右) │ 16px
             │                      8px
             │                      描述
        16px
    （图标、文字列、右侧布局、箭头都在竖直方向居中）

    组件层级：Expander 继承 Card（贡献 +1），所以标题栏（PressableRow）和
    下拉区的每个布局 / 控件都处于 1 级；Expander 自身是否加层由它所在
    的父组件决定（挂在页面根上时 raw=0）。

    示例：
        expander = Expander(
            title=fonticon("\uE713", size=20),
            subtitle="设置",
            description="网络 / 蓝牙 / 飞行模式",
            layouts=[
                create_expander_row(TextLabel("Wi-Fi"), fonticon("\uE72E", size=14)),
                create_expander_row(TextLabel("蓝牙"), TextLabel("关", "#9A9A9A", 12)),
            ],
            expanded=False,
        )
        expander.expandStateChanged.connect(
            lambda expanded: print("展开状态:", expanded))
    """

    _PAD = 16              # 上下左右内边距
    _GAP = 4               # 基础间距
    _ICON_GAP = 20         # 图标 ↔ 文字列
    _ROW_GAP = 2    # 8px（2 个 Gap），标题 ↔ 描述
    _RIGHT_GAP = 8         # 右侧布局 ↔ 箭头
    _DURATION = 250        # 展开 / 收起动画时长
    _ARROW_ICON = "\uE70D"
    _ARROW_SIZE = 12

    _SUBTITLE_COLOR = "#FFFFFF"  # 默认配色，可由 qss 的 .ExpanderSubtitle 覆盖
    _DESC_COLOR = "#D1D1D1"      # 默认配色，可由 qss 的 .ExpanderDescription 覆盖
    _SUBTITLE_SIZE = 14          # 字号（写进标签自身样式表，不受全局 `*` 影响）
    _DESC_SIZE = 12

    STYLE_CLASS = "Expander"
    ARROW_CLASS = "ExpanderArrow"

    _BG = "#323232"        # 下拉菜单底色默认值（可由 qss 的 .Expander 覆盖）
    _BORDER = "#232323"

    toggled = Signal(bool)
    expandStateChanged = Signal(bool)

    def __init__(self, title=None, subtitle="", description="", layouts=None,
                 expanded=False, duration=None, right_layout=None, parent=None):
        self._expanded = bool(expanded)
        self._duration = self._DURATION if duration is None else int(duration)

        # ================= 根布局（交给 Card 基类挂载） =================
        self._root = QVBoxLayout()
        self._root.setContentsMargins(0, 0, 0, 0)
        self._root.setSpacing(0)

        super().__init__(layout=self._root, parent=parent)

        # Card 底色即下拉菜单背景（#323232 / #232323）；
        # 标题行（PressableRow）自带下拉按钮配色

        # ================= 标题行 =================
        self._title_label = _as_icon_label(title)
        self._arrow = FontIcon(self._ARROW_ICON, size=self._ARROW_SIZE)
        set_style(self._arrow, self.ARROW_CLASS)

        self._header = PressableRow(layout=self._build_header_layout(subtitle, description),
                                    on_click=self.toggle, parent=self,
                                    variant=PressableRow.VARIANT_MENU)
        self._root.addWidget(self._header)
        if right_layout is not None:
            self.set_right_layout(right_layout)
        self._apply_right_margins()

        # ================= 下拉区（透明，露出 Card 的菜单底色） =================
        self._items = []
        self._create_body()
        for obj in layouts or []:
            self.add_layout(obj)

        # ================= 动画 =================
        self._arrow_anim = QPropertyAnimation(self._arrow, b"angle", self)
        self._arrow_anim.setDuration(self._duration)
        self._arrow_anim.setStartValue(0.0)
        self._arrow_anim.setEndValue(180.0)

        self._body_anim = QPropertyAnimation(self._body, b"maximumHeight", self)
        self._body_anim.setDuration(self._duration)
        self._body_anim.finished.connect(self._on_body_anim_finished)

        self._sync_content_state()
        self._apply_expanded_state()

    # --------------------------- 标题行布局 ---------------------------
    def _build_header_layout(self, subtitle, description) -> QHBoxLayout:
        # 标题行：只有标题（箭头放到整行右侧，见下方 box）
        title_row = QHBoxLayout()
        title_row.setContentsMargins(0, 0, 0, 0)
        title_row.setSpacing(0)

        self._subtitle_label = TextLabel(_normalize_text(subtitle), self._SUBTITLE_COLOR,
                                         self._SUBTITLE_SIZE)
        _prep_text_label(self._subtitle_label)
        set_style(self._subtitle_label, "ExpanderSubtitle")

        self._desc_label = TextLabel(_normalize_text(description), self._DESC_COLOR,
                                     self._DESC_SIZE)
        _prep_text_label(self._desc_label)
        set_style(self._desc_label, "ExpanderDescription")

        title_row.addWidget(self._subtitle_label, 1, Qt.AlignVCenter)

        # 文字列容器：全空时宽度收敛为 0，但仍吸收拉伸，
        # 保证右侧布局与箭头始终贴右（与 ContentCard 的中间列同思路）
        self._text_container = _HFWContainer()
        self._text_container.setSizePolicy(
            _hfw_policy(QSizePolicy.Expanding, QSizePolicy.Preferred))
        self._text_container.setMinimumWidth(0)

        # 文字列：图标右侧 20px，标题 ↔ 描述 8px
        self._text_layout = QVBoxLayout(self._text_container)
        self._text_layout.setContentsMargins(self._ICON_GAP, 0, 0, 0)
        self._text_layout.setSpacing(self._ROW_GAP)
        self._text_layout.addLayout(title_row)
        self._text_layout.addWidget(self._desc_label, 0, Qt.AlignVCenter)

        # 右侧自定义布局容器（可选）
        self._right_container = QWidget()
        self._right_container.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
        self._right_container.setMinimumWidth(0)

        # 箭头容器：只在有右侧布局时留出 8px，避免箭头被推离右边缘
        self._arrow_container = QWidget()
        self._arrow_container.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Preferred)
        self._arrow_layout = QHBoxLayout(self._arrow_container)
        self._arrow_layout.setContentsMargins(0, 0, 0, 0)
        self._arrow_layout.setSpacing(0)
        self._arrow_layout.addWidget(self._arrow, 0, Qt.AlignVCenter)

        # 标题行：图标 / 文字列 / 右侧布局 / 箭头（居右），都在竖直方向居中
        box = QHBoxLayout()
        box.setContentsMargins(self._PAD, self._PAD, self._PAD, self._PAD)
        box.setSpacing(0)
        if self._title_label is not None:
            box.addWidget(self._title_label, 0, Qt.AlignVCenter)
        box.addWidget(self._text_container, 1)
        box.addWidget(self._right_container, 0, Qt.AlignVCenter)
        box.addWidget(self._arrow_container, 0, Qt.AlignVCenter)
        return box

    def _sync_content_height(self):
        """Expander 自身高度由展开 / 收起动画控制，不能锁自己的最小高度。

        否则展开时会把最小高度锁成「标题行 + 下拉内容」，收起后父布局再也压不下去，
        腾出来的空间会被标题行吸收 —— 看起来就是「按钮变高到下拉框的高度」
        而不是下拉菜单向上收回。
        这里只需要保证标题行（内部是 Card）不被压扁即可。
        """
        header = getattr(self, "_header", None)   # __init__ 早于标题行创建
        if header is not None:
            header._sync_content_height()

    # --------------------------- 右侧自定义布局 ---------------------------
    def set_right_layout(self, layout):
        """设置右侧布局（箭头左侧，间隔 8px）；会替换已有布局。"""
        old = self._right_container.layout()
        if old is not None and old is not layout:
            while old.count():
                item = old.takeAt(0)
                widget = item.widget()
                if widget is not None:
                    widget.setParent(None)
            QWidget().setLayout(old)

        self._right_container.setLayout(layout)
        self._apply_right_margins()
        self._sync_content_height()

    def right_layout(self):
        return self._right_container.layout()

    def right_container(self) -> QWidget:
        return self._right_container

    def _apply_right_margins(self):
        """Expander 统一管理右侧间距（与 ContentCard 一致，不留用户 layout 的外部边距）：
        - 右侧布局：边距归零
        - 箭头：与右侧布局之间 8px；没有右侧布局时不留空隙
        """
        lay = self._right_container.layout()
        if lay is not None:
            lay.setContentsMargins(0, 0, 0, 0)

        m = self._arrow_layout.contentsMargins()
        left = self._RIGHT_GAP if lay is not None else 0
        if m.left() != left:
            self._arrow_layout.setContentsMargins(left, m.top(), m.right(), m.bottom())

    # --------------------------- 内容可见性 ---------------------------
    def _sync_content_state(self):
        """空的 title / subtitle / description 对应布局项隐藏（有图片也算有内容）。"""
        self._has_title = _has_visual_content(self._title_label)
        self._has_subtitle = _has_visual_content(self._subtitle_label)
        self._has_description = _has_visual_content(self._desc_label)

        if self._title_label is not None:
            self._title_label.setVisible(self._has_title)
        self._subtitle_label.setVisible(self._has_subtitle)
        self._desc_label.setVisible(self._has_description)

        # 图标不可见、或没有任何文字时，文字列不再保留 20px 缩进
        has_text = self._has_subtitle or self._has_description
        left = self._ICON_GAP if (self._has_title and has_text) else 0
        m = self._text_layout.contentsMargins()
        if m.left() != left:
            self._text_layout.setContentsMargins(left, m.top(), m.right(), m.bottom())
        self._text_container.updateGeometry()
        self.updateGeometry()
        self._sync_content_height()

    # --------------------------- 下拉内容 ---------------------------
    def _create_body(self):
        """新建下拉区容器（旧容器连同其中的布局 / 控件一并销毁）。"""
        old = getattr(self, "_body", None)
        self._body = QWidget(self)
        self._body_layout = QVBoxLayout(self._body)
        self._body_layout.setContentsMargins(0, 0, 0, 0)
        self._body_layout.setSpacing(0)
        self._root.addWidget(self._body)

        if old is not None:
            self._root.removeWidget(old)
            old.setParent(None)
            old.deleteLater()
            anim = getattr(self, "_body_anim", None)
            if anim is not None:
                anim.setTargetObject(self._body)

    def set_layouts(self, layouts):
        """重建下拉内容：元素为 QLayout 或 QWidget，中间自动插入 1px 分割线。"""
        self._items = []
        self._create_body()
        for obj in layouts or []:
            self.add_layout(obj)

    def add_layout(self, obj):
        """追加一个下拉项（自动补 1px 分割线）。"""
        # 挂载时切换样式：Expander 内的 PressableRow 使用菜单配色
        if isinstance(obj, PressableRow):
            obj.set_variant(PressableRow.VARIANT_MENU)
        if self._items:
            self._body_layout.addWidget(self._make_divider())
        if isinstance(obj, QLayout):
            self._body_layout.addLayout(obj)
        elif isinstance(obj, QWidget):
            self._body_layout.addWidget(obj)
        else:
            raise TypeError("layout`s elements must be QLayout or QWidget")
        self._items.append(obj)
        self._resize_body()

    def layouts(self):
        """当前下拉项列表。"""
        return list(self._items)

    @staticmethod
    def _make_divider() -> "_Divider":
        line = _Divider()
        line.setFixedHeight(1)
        line.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        return line

    def _body_height(self) -> int:
        """展开后的内容高度。

        文字换行时内容高度随宽度变化，因此优先用布局的 heightForWidth；
        没有 heightForWidth 的内容退回 sizeHint。
        """
        lay = self._body_layout
        hint = lay.sizeHint().height()
        if lay.hasHeightForWidth():
            # 下拉区与 Expander 同宽（根布局无边距），resizeEvent 里 body 的宽度还是旧值，
            # 因此优先用自身的宽度计算
            width = self.width() if self.width() > 0 else self._body.width()
            if width > 0:
                return max(hint, lay.heightForWidth(width))
        return hint

    def _resize_body(self):
        """收起时高度锁 0，展开时按内容高度。"""
        self._body.setMaximumHeight(self._body_height() if self._expanded else 0)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        # 宽度变化会改变换行内容的高度，展开状态下需要同步下拉区高度
        anim = getattr(self, "_body_anim", None)
        if (self._expanded and anim is not None
                and anim.state() != QAbstractAnimation.Running):
            self._resize_body()

    # --------------------------- 展开 / 收起 ---------------------------
    def is_expanded(self) -> bool:
        return self._expanded

    def toggle(self):
        self.set_expanded(not self._expanded)

    def set_expanded(self, expanded: bool, animate: bool = True):
        expanded = bool(expanded)
        if expanded == self._expanded:
            return
        self._expanded = expanded

        if animate and self._duration > 0:
            self._animate_to(expanded)
        else:
            self._apply_expanded_state()
        self.toggled.emit(expanded)
        self.expandStateChanged.emit(expanded)

    def _apply_expanded_state(self):
        """不做动画，直接切到当前展开状态。"""
        self._body_anim.stop()
        self._arrow_anim.stop()
        self._body.setVisible(self._expanded)
        self._resize_body()
        self._arrow.set_angle(180.0 if self._expanded else 0.0)

    def _animate_to(self, expanded: bool):
        self._body_anim.stop()
        if expanded:
            self._body.setVisible(True)
            self._body.setMaximumHeight(0)
            self._body_anim.setStartValue(0)
            self._body_anim.setEndValue(self._body_height())
            self._arrow_anim.setDirection(QAbstractAnimation.Forward)
        else:
            self._body_anim.setStartValue(self._body.height())
            self._body_anim.setEndValue(0)
            self._arrow_anim.setDirection(QAbstractAnimation.Backward)
        self._body_anim.start()
        self._arrow_anim.start()

    def _on_body_anim_finished(self):
        if self._expanded:
            self._body.setMaximumHeight(16777215)   # QWIDGETSIZE_MAX
        else:
            self._body.setVisible(False)

    # --------------------------- 文字自定义 ---------------------------
    def set_title(self, title: Optional[Union[QLabel, str]]):
        label = _as_icon_label(title)
        old = self._title_label
        if label is not old:
            header = self._header.layout()
            index = header.indexOf(old) if old is not None else 0
            if old is not None:
                header.removeWidget(old)
                old.setParent(None)
            self._title_label = label
            if label is not None:
                header.insertWidget(index, label, 0, Qt.AlignVCenter)
        self._sync_content_state()

    def title(self) -> Optional[QLabel]:
        return self._title_label

    def set_subtitle(self, text: Optional[str]):
        self._subtitle_label.setText(_normalize_text(text))
        self._sync_content_state()

    def subtitle(self) -> str:
        return self._subtitle_label.text()

    def set_description(self, text: Optional[str]):
        self._desc_label.setText(_normalize_text(text))
        self._sync_content_state()

    def description(self) -> str:
        return self._desc_label.text()

    def header(self) -> PressableRow:
        return self._header

    def body(self) -> QWidget:
        return self._body

    def arrow(self) -> FontIcon:
        return self._arrow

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

class GeneralCard(GlassPanel):
    """通用卡片：挂载任意 layout，默认没有玻璃效果。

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
