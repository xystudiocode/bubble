import uiml

class MyLayout(uiml.UIMLLayout):
    def __init__(self, list=None):
        super().__init__(list)

    def layout_loader(self, current, part):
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
        print('subelements:', current)
        return super().subelements(current)

app = uiml.QApplication()
uiml.add_parser(uiml.ParserEnum.uiml_class, MyLayout)

def test_find_widget():
    uiml_code = '<layout direction="v" name="root"><layout direction="v" name="root2"><QPushButton name="hello" Text="123" /></layout></layout>'

    ast = uiml.UIMLLayout(uiml.compile_ui(uiml.xml_parse(uiml_code)))

    assert ast.find_widget('hello') is not None
    assert ast.find_widget('root2.hello') is not None
    assert ast.find_widget('root.root2.hello') is not None
    assert ast.find_widget('root2.hello') == ast.find_widget('hello')

test_find_widget()