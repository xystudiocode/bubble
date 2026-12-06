'''``BubbleLayout.find_widget``：两种路径写法 + ``u`` 布局的子元素查找。'''

import pytest

from bubble.uiml import BubbleLayout


def _tree():
    return {
        'name': 'root',
        'direction': 'v',
        'content': [
            {
                'name': 'header',
                'direction': 'h',
                'content': [
                    {'name': 'button', 'type': 'QPushButton', 'content': object()},
                ],
            },
            {
                'name': 'body',
                'direction': 'v',
                'content': [
                    {'name': 'button', 'type': 'QPushButton', 'content': object()},
                ],
            },
        ],
    }


def _u_data():
    return {
        'name': 'form',
        'direction': 'u',
        'texts': ['用户名'],
        'inputs': [
            {'name': 'user', 'type': 'QLineEdit', 'content': object()},
        ],
        'combos': [
            {'name': 'role', 'type': 'QComboBox', 'content': object()},
        ],
    }


def test_u_layout_children_are_found_by_simple_name():
    data = _u_data()
    layout = BubbleLayout(data)

    assert layout.find_widget('user') is data['inputs'][0]['content']
    assert layout.find_widget('role') is data['combos'][0]['content']


def test_u_layout_children_are_found_by_full_name():
    data = _u_data()
    layout = BubbleLayout(data)

    assert layout.find_widget('form.user') is data['inputs'][0]['content']
    assert layout.find_widget('form.role') is data['combos'][0]['content']


def test_u_layout_loader_still_returns_the_three_columns():
    data = _u_data()
    layout = BubbleLayout(data)

    loaded = layout.find_widget('form')
    assert loaded['texts'] == ['用户名']
    assert loaded['inputs'] == data['inputs']
    assert loaded['combos'] == data['combos']


def test_simple_name_and_full_name_are_the_only_two_modes():
    data = _tree()
    layout = BubbleLayout(data)
    header_button = data['content'][0]['content'][0]['content']
    body_button = data['content'][1]['content'][0]['content']

    # 不带点 = 简单名：按文档顺序取第一个同名节点。
    assert layout.find_widget('button') is header_button
    # 带点 = 完整名：从根名开始逐段精确匹配。
    assert layout.find_widget('root.body.button') is body_button
    # 不能只写后半段，也不能跳级。
    with pytest.raises(KeyError):
        layout.find_widget('body.button')
    with pytest.raises(KeyError):
        layout.find_widget('root.button')

