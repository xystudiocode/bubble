'''
本项目对 uiml 的扩展（新版 Parser API）。

调用 register_parser() 即可一键注册值替换器、组件解析器、布局解析器、
自定义渲染类 uiml.UIMLLayout 以及需要自动读取的字段；
不需要再调用 uiml.enable_namespace_api() / uiml.set_namespace()。
'''
import uiml
import os
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QLayout, QVBoxLayout

from .i18n import i18nManager

from .widgets import ToggleSwitch, UnitInputLayout, IconInput
from .cards import Expander, PressableRow, create_expander_row, Card, ContentCard, _add_smart
from .navigate import NavigationView, BubbleWindow, NavItem
from .icon import FontIcon
from .color_manager import ColorModeManager
from .glasskit.config import backdrop

from typing import Any

__all__ = [
    'register_parser', 'widget_replacer', 'widget_parser', 'layout_parser',
    'uiml.UIMLLayout', 'BubbleLayout', 'load_layout', 'BubbleWindow'
]

# 解析阶段由 bubble 消费、需要从结果中移除的布局字段
used_widget_key = []
used_layout_key = ['pressed']

def widget_replacer(ui_data: str):
    '''
    替换UI中的widget，使用函数式返回

    ``!lang <id>``：取当前语言的文本。
    ``!lang <id> <section>``：取指定分区的文本。
    '''
    if not isinstance(ui_data, str):
        return ui_data # 如果不是字符串，直接返回原始数据 
    if ui_data.startswith('!lang '):
        parts = ui_data.split()
        if len(parts) < 2:
            return ""
        if len(parts) == 2:
            return i18nManager().get(parts[1]) # 语言解析
        return i18nManager().get(parts[1], section=parts[2]) # 指定分区

def _compile_children(ui_data, namespace, additional_value):
    '''顺序编译 u 布局的子组件；u 模式下不支持 <stretch> 伸缩占位'''
    compiled_list = []
    for item in ui_data.get('content', []):
        compiled = uiml.compile_ui(item, namespace, additional=additional_value) # 递归解析
        if compiled is None or compiled is uiml.NoPaint or uiml.is_stretch(compiled):
            continue # 跳过 NoPaint 与伸缩占位组件
        compiled_list.append(compiled)
    return compiled_list

def layout_parser(ui_data: dict[str, Any], namespace=None, additional=None):
    additional_value = additional if additional is not None else {} # 额外参数
    if ui_data.get('direction').lower() == 'u':
        # 索引0 -- 字
        # 索引1 -- 输入框
        # 索引2 -- 选择框
        inputs = ui_data['content'][1]
        combos = ui_data['content'][2] # 组合框
        return {
            'name': ui_data.get('name'), 'direction': ui_data.get('direction'), 
            "texts": ui_data['content'][0]['values'], 
            'inputs': _compile_children(inputs, namespace, additional_value), 
            'combos': _compile_children(combos, namespace, additional_value)
        }

def _move_content(d):
    '''移动 content，同义转换'''
    contents = d.pop("content", [])
    for item in contents:
        if not isinstance(item, dict):
            continue
        key = item.get("type")
        if key is None:
            continue
        d.setdefault(key, item.get("content"))  # 根里已有同名键时不覆盖
    return d

def _find_key(d: list[dict], key: str) -> list[dict]:
    '''根据一个key，寻找所有d['type']为key的字典'''
    out = [] # 输出列表

    for value in d:
        if value.get('type') == key:
            out.append(value)
    return out

def _apply_widget_properties(widget, ui_data: dict[str, Any], consumed=()) -> None:
    '''应用自定义组件未消费的 XML 属性。

    ``bubble`` 的自定义组件解析器会绕过 uiml 默认的 ``set<Key>`` 属性处理，
    因此 ``FixedWidth`` / ``MinimumWidth`` 之类的设定会失效。这里按与 uiml
    默认解析器相同的规则补齐；找不到 setter 的属性静默忽略。
    '''
    for key, value in ui_data.items():
        if key in ('name', 'type') or key in consumed:
            continue

        if isinstance(value, str):
            value = uiml.replacer_chain.run(value)

        # 宽高允许在 XML 里写成字符串（如 FixedWidth="300"）。
        if isinstance(value, str) and key.endswith(('Width', 'Height')):
            try:
                value = int(value)
            except ValueError:
                pass

        setter = getattr(widget, f'set{key}', None)
        if setter is None and key.lower() == 'width':
            # QWidget 没有 setWidth；Width 按固定宽度处理。
            setter = getattr(widget, 'setFixedWidth', None)
        if not callable(setter):
            continue
        try:
            setter(value)
        except (TypeError, ValueError):
            pass

def _load_layout_tree(layout):
    if isinstance(layout, QLayout):
        return layout
    elif isinstance(layout, str): # 路径模式：读取uiml
        return uiml.UIMLLayout(uiml.compile_ui_file(layout))

def widget_parser(ui_data: dict[str, Any], namespace=None, additional=None):
    from PySide6.QtCore import QEasingCurve

    additional_value = additional if additional is not None else {} # 额外参数

    if ui_data['type'] == 'bubble::Expander':
        _move_content(ui_data)

        for key in list(ui_data.keys()):  # 用 list 复制键，避免遍历时修改字典结构
            if key not in ('name', 'type'):
                ui_data[key] = uiml.replacer_chain.run(ui_data[key])

        headericon = ui_data.get('headerIcon', None)

        if isinstance(headericon, list):
            show_headericon = uiml.widget_parser_chain.run(headericon[0], namespace, additional_value)['content']
        elif isinstance(headericon, str):
            show_headericon = FontIcon(headericon, size=20)

        header = ui_data.get('header', None)
        description = ui_data.get('description', None)

        right_layout = ui_data.get('rightLayout', [])

        if len(right_layout) > 1 :
            raise uiml.UIMLException(f'The component "bubble::Expander.rightLayout" must have zero or one child component')
        elif len(right_layout) == 1:
            right_layout_window = uiml.UIMLLayout(uiml.compile_ui(right_layout[0], namespace, additional_value)) # 编译ui
        elif len(right_layout) == 0:
            right_layout_window = uiml.UIMLLayout({})

        expanded_layout = ui_data.get('ExpandedLayouts', [])
        expanded_line = [] # 展开列表
        for item in expanded_layout:
            if item.get('type') == 'ExpandedItem':
                if len(item.get('content', [])) != 2:
                    raise uiml.UIMLException(f'The component "bubble::Expander.ExpandedLayouts.ExpandedItem" must have two child components')
                left_item = uiml.UIMLLayout(uiml.compile_ui(item['content'][0], namespace, additional_value)) # 编译左侧菜单
                right_item = uiml.UIMLLayout(uiml.compile_ui(item['content'][1], namespace, additional_value)) # 编译右侧菜单
                expanded_line.append({
                    'name': item.get('name'),
                    'type': 'expanded',
                    'left': left_item,
                    'right': right_item,
                    'pressed': item.get('pressed', None)
                })
            elif item.get('type') == 'layout':
                pressed = item.get('pressed', None)
                layout = uiml.UIMLLayout(uiml.compile_ui(item, namespace, additional_value)) # 编译ui

                if pressed:
                    expanded_line.append({
                        'name': item.get('name'), 
                        'type': 'layout',
                        'widget': PressableRow(on_click=pressed),
                        'content': layout
                    })
                else:
                    expanded_line.append(layout.list)
            else:
                raise uiml.UIMLException(f'The child component type of "bubble::Expander.ExpandedLayouts" must be "uiml::layout" or "bubble::Expander.ExpandedLayouts.ExpandedItem"') # 特殊布局必须是 layout

        return {
            'name': ui_data.get('name'), 
            'widget': Expander(
                title=show_headericon, 
                subtitle=header, 
                description=description,
                # right_layout=right_layout_window, 
                # layouts=expanded_line,
                expanded=ui_data.get('expanded', False), 
                duration=ui_data.get('duration', 250), 
            ),
            'right_layout': right_layout_window,
            'content': expanded_line
        }
    elif ui_data['type'] == 'bubble::PressableLayout': # 按下布局
        pressed = ui_data.get('pressed', None)

        content = ui_data.get('content', [])
        if len(content) > 1:
            raise uiml.UIMLException(f'The component "bubble::PressableRow" must have zero or one child component')
        elif len(content) == 1:
            layout = uiml.UIMLLayout(uiml.compile_ui(content[0], namespace, additional_value)) # 编译ui
            return {
                'name': ui_data.get('name'), 
                'widget': PressableRow(on_click=pressed),
                'content': layout
            }
        else: # = 0
            return {
                'name': ui_data.get('name'), 
                'widget': PressableRow(on_click=pressed),
                'content': uiml.UIMLLayout({})
            }
    elif ui_data['type'] == 'bubble::fonticon':
        widget = FontIcon(uiml.replacer_chain.run(ui_data.get('glyph', '')), size=ui_data.get('size', 14), color=ui_data.get('color', None))

        return {
            'name': ui_data.get('name'), 
            'content': widget
        }
    elif ui_data['type'] == 'bubble::Card':
        layout = ui_data.get('content', '')

        if len(layout) > 1:
            raise uiml.UIMLException(f'The component "bubble::Card.layout" must have zero or one child component')
        elif len(layout) == 1:
            show_layout = uiml.UIMLLayout(uiml.compile_ui(layout[0], namespace, additional_value)) # 编译ui
        else:
            show_layout = uiml.UIMLLayout({})

        return {
            'name': ui_data.get('name'), 
            'widget': Card(),
            'content': show_layout
        }
    elif ui_data['type'] == 'bubble::contentCard':
        _move_content(ui_data)

        for key in list(ui_data.keys()):  # 用 list 复制键，避免遍历时修改字典结构
            if key not in ('name', 'type'):
                ui_data[key] = uiml.replacer_chain.run(ui_data[key])

        headericon = ui_data.get('headerIcon', None)

        if isinstance(headericon, list):
            show_headericon = widget_parser(headericon[0], namespace, additional_value)['content']
        elif isinstance(headericon, str):
            show_headericon = FontIcon(headericon, size=20)

        header = ui_data.get('header', None)
        description = ui_data.get('description', None)

        layout = ui_data.get('rightLayout', [])

        if len(layout) > 1 :
            raise uiml.UIMLException(f'The component "bubble::contentCard.rightLayout" must have zero or one child component')
        elif len(layout) == 1:
            layout_window = uiml.UIMLLayout(uiml.compile_ui(layout[0], namespace, additional_value)) # 编译ui
        elif len(layout) == 0:
            layout_window = None

        return {
            'name': ui_data.get('name'), 
            'widget': ContentCard(
                title=show_headericon, 
                subtitle=header, 
                description=description, 
                wrap_threshold=ui_data.get('maxWarp', 475), 
                no_icon_threshold=ui_data.get('maxNoIcon', 100), 
            ),
            'content': layout_window
        }
    elif ui_data['type'] == 'bubble::toggleSwitch':
        state_text = (ui_data.get('offText', None), ui_data.get('onText', None))
        off, on = state_text[0], state_text[1]

        if off is None and on is None:
            state = None
        elif off is None or on is None:
            print('Warning: bubble::toggleSwitch must have offText and onText, but one of them is None. So it will use default value.')
            state = None
        else:
            state = state_text

        widget = ToggleSwitch(
            state_text = state,

            checked = ui_data.get('checked', False), 
            track_width = ui_data.get('width', 40), 
            track_height = ui_data.get('height', 20), 
            animation_duration = ui_data.get('duration', 250), 
            easing_curve = ui_data.get('easing_curve', QEasingCurve.OutCubic), 
        )

        for sign, func in ui_data.get('signals', {}).items():
            getattr(widget, sign).connect(func) # 连接信号，需要专门处理

        return {
            'name': ui_data.get('name'), 
            'content': widget
        }
    elif ui_data['type'] == 'bubble::IconInput':
        widget = IconInput(
            left_placeholder = uiml.replacer_chain.run(ui_data.get('leftPlaceholder', '')),
            right_placeholder = uiml.replacer_chain.run(ui_data.get('rightPlaceholder', '')),
            icon_size = ui_data.get('iconSize', None),
            action = ui_data.get('action', None),
            enter_trigger = ui_data.get('enterTrigger', ui_data.get('enter_trigger', None)),
        )

        for sign, func in ui_data.get('signals', {}).items():
            getattr(widget, sign).connect(func) # 连接信号，需要专门处理

        # 自定义解析器跳过了 uiml 通用的 set<Key> 处理，补上 FixedWidth 等属性。
        _apply_widget_properties(
            widget, ui_data,
            consumed = (
                'leftPlaceholder', 'rightPlaceholder', 'iconSize',
                'action', 'enterTrigger', 'enter_trigger', 'signals',
            ),
        )

        return {
            'name': ui_data.get('name'),
            'content': widget
        }
    elif ui_data['type'] == 'bubble::Window':
        icon=ui_data.get('icon', None)
        if isinstance(icon, QIcon):
            icon_show = icon
        elif isinstance(icon, str):
            if os.path.exists(icon):
                icon_show = QIcon(icon)
            else:
                icon_show = QIcon()
                print(f'Warning: icon path {icon} not found, use empty icon.')
        elif icon is None:
            icon_show = QIcon()
        else:
            raise uiml.UIMLException(f'Invaild "icon" type: choose from "str" or "QIcon", got {type(icon)}')

        window = BubbleWindow(
            title=ui_data.get('title', 'Bubble UI Window'),
            icon=icon_show
        )

        _backdrop = _find_key(ui_data.get('content', []), 'bubble::Window.backdrop')
        if len(_backdrop) > 1:
            raise uiml.UIMLException(f'Duplicate key: bubble::Window.backdrop (Find {len(_backdrop)} times)')

        if not _backdrop:
            glass_backdrop = None
        else:
            backdrops = _find_key(_backdrop[0].get('content'), 'useBackdrop')        
            if len(backdrops) > 1:
                raise uiml.UIMLException(f'Duplicate key: bubble::MainWindow.backdrop.useBackdrop (Find {len(backdrops)} times)')
            glass_backdrop = backdrops[0].get('backdrop', 'normal')

        backdrop.useConfig(glass_backdrop)

        window.setWindowIcon(icon_show)

        window.setGeometry(0, 0, ui_data.get('width', 1900), ui_data.get('height', 800))
        window.setMinimumSize(ui_data.get('minWidth', 0), ui_data.get('minHeight', 0))
        window.setMaximumSize(ui_data.get('maxWidth', 100000), ui_data.get('maxHeight', 100000))

        title_content = _find_key(ui_data.get('content', []), 'bubble::Window.titlebar')
        title_length = len(title_content)

        if title_length > 1:
            raise uiml.UIMLException(f'Duplicate key: bubble::Window.titlebar (Find {len(title_length)} times)')
        elif title_length == 1:
            title_content_list = title_content[0].get('content', [])

            if len(title_content_list) > 1:
                raise uiml.UIMLException('The component "bubble::MainWindow.titlebar" must have zero or one child component')

            title = title_content[0]
            titlebar = window.title_bar
    
            titlebar.set_title_bar_height(title.get('height', 32))
            titlebar.setSubTitle(title.get('subtitle', ''))

            if title.get('removeTitle', False):
                titlebar.removeTitleArea()
            if title.get('removeControls', False):
                titlebar.removeControls()

            titlebar.setControlHeight(title.get('controlHeight', 0))
        else: # =0
            title_content_list = []

        ui_content = _find_key(ui_data.get('content', []), 'content')
        ui_length = len(ui_content)

        if ui_length > 1:
            raise uiml.UIMLException(f'Duplicate key: bubble::MainWindow.content (Find {len(ui_length)} times)')
        elif ui_length == 1:
            ui_content_list = ui_content[0].get('content', [])

            if len(ui_content_list) > 1:
                raise uiml.UIMLException('The component "bubble::MainWindow.content" must have zero or one child component')

            widget = uiml.UIMLLayout(uiml.compile_ui(ui_content_list[0]))
        else:
            widget = []

        output = {
            'name': ui_data.get('name'),
            'widget': window,
            'titlebarInit': ui_content_list[0].get('titlebarInit', True),
            'moveControls': ui_content_list[0].get('moveControls', True),
            'content': widget,
        }
        if len(title_content_list) != 0:
            output.update(
                {'titlebar': uiml.UIMLLayout(uiml.compile_ui(title_content_list[0]))}
            )
        return output
    elif ui_data['type'] == 'bubble::NavigationView':
        navigation_view = NavigationView(
            show_pane = ui_data.get('showPane', True),
            show_back = ui_data.get('showBack', True),
            show_settings = ui_data.get('showSettings', True),
            hide_threshold = ui_data.get('hideThreshold', 700),
            compact_threshold = ui_data.get('compactThreshold', 1000)
        )

        out_contents = []
        navigation_view.setAutoHideBack(ui_data.get('autoHideBackButton', True))

        settings_layout = ui_data.get('settingsLayout', None)
        out_contents.append({'name': 'settings','content': _load_layout_tree(settings_layout)})

        contents = ui_data.get('content', [])

        for content in contents:
            if content['type'] == 'NavigateItem':
                if content.get('name') == 'settings':
                    raise uiml.UIMLException('NavigateItem name "settings" is used to settings, please use other names.')

                nav_item = navigation_view.addNavItem(
                    fonticon=uiml.replacer_chain.run(content.get('fonticon', '')),
                    name=content.get('text', '')
                )

                current_content = {
                    'name': content.get('name'),
                    'widget': nav_item
                }
                current_content.update({'content': _load_layout_tree(content.get('layout'))})

                bind_id = content.get('lang_binds')
                if bind_id is not None:
                    if default_i18n is not None and isinstance(default_i18n, i18nManager):
                        default_i18n.bind(nav_item, bind_id, 'setName')

                if ui_data.get('defaultSelection') == content.get('name') and content.get('name') is not None: # 不是None，用来防止未定义组件
                    navigation_view.setSelectedNavItem(nav_item.index)
                out_contents.append(current_content)
            elif content['type'] == 'NavigateFoldItem':
                # navigation_view.addNavFoldItem(uiml.replacer_chain.run(content.get('fonticon', '')), content.get('text', ''), content.get('layout'))
                pass
            else:
                raise uiml.UIMLException('Type Bubble::NavigationView`s child componment must be "NavigateItem" or "NavigateFoldItem".')

        return {
            'name': ui_data.get('name'),
            'widget': navigation_view,
            'content': out_contents
        }

class BubbleLayout(uiml.UIMLLayout):
    def __init__(self, list=None):
        super().__init__(list)

    def layout_loader(self, current, part=None):
        direction = current.get('direction', '').lower()

        if direction == 'u':
            # 特殊布局：返回 texts、inputs、combos 组成的字典
            return {
                'texts': current.get('texts', []),
                'inputs': current.get('inputs', []),
                'combos': current.get('combos', [])
            }
        return super().layout_loader(current, part) # 交给 UIML 进行操作

    def subelements(self, current):
        # `u` 布局的子元素在 inputs / combos 里，不在 content 里
        direction = str(current.get('direction', '')).lower()

        if direction == 'u':
            return list(current.get('inputs', [])) + list(current.get('combos', []))
        elif isinstance(current.get('widget'), BubbleWindow): # Window类型
            return super().subelements(current) + [{'name': 'titlebar', 'content': current.get('titlebar', [])}]
        elif 'left' in current and 'right' in current: # 判断为ExpandedRow
            return [{'name': 'left', 'content': self.widget_loader(current['left'].list)}, {'name': 'right', 'content': self.layout_loader(current['right'].list)}]
        
        return super().subelements(current)
    
    def extend_layout(self, list_info):
        if list_info['direction'].lower() == 'u':
            layout = UnitInputLayout()
            for text, input, combo in zip(list_info['texts'], list_info['inputs'], list_info['combos']):
                if text.startswith('!lang '): # 语言解析
                    text = i18nManager().get(text[6:].strip())
                layout.addUnitRow(text, input['content'], combo['content'])
            return layout, 'layout'
        else:
            return super().extend_layout(list_info) # 未知方向交给 uiml 抛出 UIMLException
        
    def extend_widget(self, widget_info):
        widget = widget_info.get('widget', None)
        if isinstance(widget, NavigationView): # 侧边栏处理
            for content in widget_info['content']:
                if content['name'] == 'settings': # 设置
                    widget.setSettingLayout(self._build_layout(content['content']))
                else:
                    widget._set_item_layout(content['widget'], self._build_layout(content['content']))
            return widget, 'widget'
        elif isinstance(widget, ContentCard):
            widget.set_right_layout(widget_info['content'].show())
            return widget, 'widget'
        elif isinstance(widget, BubbleWindow):
            _add_smart(widget.title_bar.custom_layout, widget_info.get('titlebar', uiml.UIMLLayout({})).show())

            ui_data = widget_info['content'].list
            if isinstance(ui_data.get('widget'), NavigationView): # 先判断类型是否是侧边栏，再选择是否合并进 titlebar
                widget.nav = BubbleLayout(ui_data).show()

                if (widget_info.get('titlebarInit', True)):
                    widget.initNavigationView(move_button=widget_info.get('moveControls', True))
            else:
                _add_smart(widget.body_layout, uiml.UIMLLayout(ui_data).show())

            return widget, 'widget'
        elif isinstance(widget, PressableRow):
            widget.mount_layout(widget_info.get('content', uiml.UIMLLayout({})).show())
            return widget, 'widget'
        elif isinstance(widget, Expander):
            rows = []
            for content in widget_info.get('content'):
                if content.get('type', 'layout') == 'expanded': # ExpandedRow
                    rows.append(create_expander_row(content['left'].show(), content['right'].show(), press_command=content.get('pressed', None)))
                elif content.get('type', 'layout') == 'layout':
                    rows.append(uiml.UIMLLayout(content).show())
                else:
                    raise TypeError(f'Invilid Type: {type(content)}, reqiures uiml::layout or EnpandedRow.')
            right_layout = widget_info['right_layout'].show()

            widget.set_right_layout(right_layout)
            for obj in rows:
                widget.add_layout(obj)

            return widget, 'widget'
        elif isinstance(widget, Card):
            widget.mount_layout(widget_info['content'].show())
            return widget, 'widget'

        if default_i18n is not None:
            for d in widget_info.get('lang_binds', []):
                if 'id' not in d:
                    raise uiml.UIMLException('The value "lang_binds" must have key "id".')
                default_i18n.bind(widget_info['content'], d['id'], d.get('setter'), section=d.get('section')) # 绑定组件
        return super().extend_widget(widget_info)

    def _build_layout(self, layout: QLayout | uiml.UIMLLayout) -> QLayout:
        if isinstance(layout, QLayout):
            return layout
        elif isinstance(layout, uiml.UIMLLayout):
            return layout.show()
        else:
            raise uiml.UIMLException(f'Layout must uiml::UIMLLayout or QLayout, got {type(layout)}')

# 注册到 uiml 的解析器/字段列表；reset=True 时需要能移除后重新注册
_PARSER_ITEMS = (
    (uiml.ParserEnum.replacer, widget_replacer),
    (uiml.ParserEnum.widget_parser, widget_parser),
    (uiml.ParserEnum.layout_parser, layout_parser),
    (uiml.ParserEnum.uiml_class, BubbleLayout),
)

_USED_KEY_ITEMS = (
    (uiml.UsedKeyEnum.widget, used_widget_key),
    (uiml.UsedKeyEnum.layout, used_layout_key),
)

_registered = False
default_i18n: i18nManager | None = None

def register_parser(i18n: i18nManager | None = None, reset: bool = False):
    '''
    一键注册本项目对 uiml 的全部扩展（新版 Parser API）。

    注册内容：
    - `ParserEnum.replacer`：`widget_replacer`（`!lang` 语言替换）
    - `ParserEnum.widget_parser`：`widget_parser`（bubble:: 组件）
    - `ParserEnum.layout_parser`：`layout_parser`（`u` 方向布局；其余交给 uiml 默认解析器）
    - `ParserEnum.uiml_class`：`uiml.UIMLLayout`（自定义渲染类）
    - `UsedKeyEnum.layout`：`pressed` 等 bubble 自定义布局字段

    `show_if` 与 `<stretch>` 由 uiml 内置解析器处理，这里不再重复注册。

    参数:
        reset: 为 `True` 时先恢复 uiml 的默认解析器和字段列表，再重新注册；
               默认为 `False`，只注册一次。

    用法:
        from bubble.uiml import register_parser

        register_parser()

    注意:
        注册后 `uiml.compile_ui(...)` 会自动使用本项目的解析器；
        `uiml.UIMLLayout(data)` 会返回 `uiml.UIMLLayout` 实例。
        不能与旧版 Namespace API 混用，请勿再调用
        `uiml.enable_namespace_api()` / `uiml.set_namespace(...)`。
    '''
    global _registered, default_i18n

    default_i18n = i18n

    if uiml.namespace_api_enabled:
        raise RuntimeError(
            'register_parser() uses Parser API, please disable Namespace API first.'
        )

    if reset: # 先恢复默认解析器/字段列表，避免重复注册
        for enum, _ in _PARSER_ITEMS:
            uiml.add_parser(enum, uiml.ControlEnum.reset)
        for enum, _ in _USED_KEY_ITEMS:
            uiml.add_used_key(enum, uiml.ControlEnum.reset)
        _registered = False

    if _registered: # 已注册过，直接返回
        return

    for enum, parser in _PARSER_ITEMS:
        uiml.add_parser(enum, parser)
    for enum, keys in _USED_KEY_ITEMS:
        uiml.add_used_key(enum, keys)

    _registered = True

def load_layout(file_path):
    '''Easy add layout.'''
    return uiml.UIMLLayout(uiml.compile_ui_file(file_path))

def init_window(window_input: uiml.UIMLLayout, manager: ColorModeManager):
    window = window_input.show()
    if not isinstance(window, BubbleWindow):
        raise TypeError(f'`init_window` function must use bubble.navigation.BubbleWindow(), got {type(window)}')

    window.initManager(manager)
    manager.theme_changed.connect(window._on_theme_changed)
    window._apply_color_theme()

    return window