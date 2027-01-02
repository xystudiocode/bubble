"""Gallery 图标卡片的搜索与加载性能回归。

* ``bubble.search``：多 token AND、Code/Name/Tags、大小写不敏感、
  保持顺序；预处理后的索引按数据集缓存，换列表 / clear_cache 后重建。
* ``FlowGrid``：一次 ``add_widgets`` 只重排一次；``set_visible_count``
  隐藏尾部格子复用控件，隐藏格子不占网格高度；宽度变化时重新排布。
* ``_iconography_layout``：搜索结果真正按 data 渲染（不再忽略搜索结果）；
  搜索复用同一批 IconCard，不销毁重建。
"""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from PySide6.QtCore import QPoint, QSize
from PySide6.QtTest import QTest
from PySide6.QtWidgets import (
    QApplication,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

_APP = None
SEARCH_KEYS = ["Tags", "Code", "Name"]


@pytest.fixture(scope="module")
def app():
    global _APP
    _APP = QApplication.instance() or QApplication([])
    return _APP


@pytest.fixture(scope="module")
def gallery(app):
    import importlib.util
    from pathlib import Path

    path = Path(__file__).resolve().parents[1] / "gallery" / "gallery.py"
    spec = importlib.util.spec_from_file_location(
        "bubble_gallery_main_search_test", path
    )
    module = importlib.util.module_from_spec(spec)
    assert spec is not None and spec.loader is not None
    spec.loader.exec_module(module)
    return module


@pytest.fixture(scope="module", autouse=True)
def _stop_watcher(app):
    yield
    try:
        from bubble.glasskit import shared_transparency_watcher

        shared_transparency_watcher().stop()
    except RuntimeError:
        pass
    app.processEvents()


def _make_items():
    return [
        {"Code": "E700", "Name": "GlobalNavButton",
         "Tags": ["menu", "Hamburger", "symbol-icon"]},
        {"Code": "E701", "Name": "Wifi",
         "Tags": ["wireless fidelity", "internet"]},
        {"Code": "E8A7", "Name": "OpenInNewWindow",
         "Tags": ["external", "link"]},
        {"Code": "AbC", "Name": "Alpha", "Tags": []},
        "not a dict",
        {"Name": "No Code"},
        {"Code": 123, "Name": "BadCode", "Tags": ["ok", 5]},
    ]


def _iconography_widgets(gallery, layout):
    """从图标页布局里取出搜索框与图标网格。"""
    searcher = None
    flow = None
    for index in range(layout.count()):
        widget = layout.itemAt(index).widget()
        if isinstance(widget, gallery.IconInput):
            searcher = widget
        elif widget is not None:
            found = widget.findChild(gallery.FlowGrid)
            if found is not None:
                flow = found
    assert searcher is not None
    assert flow is not None
    return searcher, flow


def test_search_matches_code_name_tags_case_insensitively(gallery):
    search = gallery.search
    items = _make_items()

    assert search.search(items, "menu", keys=SEARCH_KEYS) == [items[0]]
    assert search.search(items, "E700", keys=SEARCH_KEYS) == [items[0]]
    assert search.search(items, "e700", keys=SEARCH_KEYS) == [items[0]]
    assert search.search(items, "WIFI", keys=SEARCH_KEYS) == [items[1]]
    assert search.search(items, "HAMBURGER", keys=SEARCH_KEYS) == [items[0]]
    # 多 token：全部命中才算命中，且顺序保持原始顺序。
    assert search.search(items, "  nav   hambur ", keys=SEARCH_KEYS) == [items[0]]
    assert search.search(items, "symbol e70", keys=SEARCH_KEYS) == [items[0]]
    assert search.search(items, "link external", keys=SEARCH_KEYS) == [items[2]]
    assert search.search(items, "E7", keys=SEARCH_KEYS) == [items[0], items[1]]
    assert search.search(items, "menu e8", keys=SEARCH_KEYS) == []
    assert search.search(items, "nomatch", keys=SEARCH_KEYS) == []
    # 非 dict 条目、非字符串字段不应抛错。
    assert search.search(items, "ok", keys=SEARCH_KEYS) == [items[6]]
    assert search.search(items, "no code", keys=SEARCH_KEYS) == [items[5]]
    # 空查询返回全集副本。
    assert search.search(items, "", keys=SEARCH_KEYS) == items
    assert search.search(items, "   ", keys=SEARCH_KEYS) == items


def test_search_index_is_cached_and_rebuilt_for_another_dataset(
        gallery, monkeypatch):
    search = gallery.search
    search.clear_cache()
    calls = []
    original = search._build_haystacks

    def counting(items, keys):
        calls.append(1)
        return original(items, keys)

    monkeypatch.setattr(search, "_build_haystacks", counting)
    keys = SEARCH_KEYS
    try:
        a = [{"Code": "A1", "Name": "Alpha"}, {"Code": "B2", "Name": "Beta"}]
        b = [{"Code": "C3", "Name": "Gamma"}]

        assert search.search(a, "alpha", keys=keys) == [a[0]]
        assert search.search(a, "beta", keys=keys) == [a[1]]
        assert search.search(a, "alph", keys=keys) == [a[0]]
        assert len(calls) == 1, "同一列表的重复查询不应重复建索引"

        # 不同列表对象（即使长度相同）要重建，不能读到旧数据。
        assert search.search(b, "alpha", keys=keys) == []
        assert search.search(b, "gamma", keys=keys) == [b[0]]
        assert len(calls) == 2

        # 原地修改同一列表：clear_cache 后能看到新内容。
        a[0]["Name"] = "Changed"
        search.clear_cache()
        assert search.search(a, "changed", keys=keys) == [a[0]]
        assert len(calls) == 3

        # tuple 也能走缓存路径（len/身份判断都可用）。
        t = tuple(a)
        search.clear_cache()
        assert search.search(t, "changed", keys=keys) == [t[0]]
        assert len(calls) == 4
    finally:
        search.clear_cache()


def _make_flow(gallery, app, count, width=1000, height=800):
    flow = gallery.FlowGrid()
    flow.resize(width, height)
    flow.show()
    cards = [QWidget() for _ in range(count)]
    flow.add_widgets(cards)
    QTest.qWait(20)
    return flow, cards


def test_flowgrid_add_widgets_does_a_single_relayout(gallery, app):
    flow = gallery.FlowGrid()
    flow.resize(1000, 800)
    flow.show()
    emitted = []
    flow.columnsChanged.connect(emitted.append)
    try:
        cards = [QWidget() for _ in range(20)]
        flow.add_widgets(cards)
        QTest.qWait(20)

        # 1000 宽 -> (1000+8)//104 = 9 列；批量加入只发一次信号。
        assert emitted == [9]
        assert flow.item_count() == 20
        assert flow.visible_count() == 20
        assert all(card.size() == QSize(96, 96) for card in cards)
        assert cards[0].pos() == QPoint(0, 0)
        assert cards[1].pos() == QPoint(104, 0)
        assert cards[9].pos() == QPoint(0, 104)
        assert cards[10].pos() == QPoint(104, 104)

        # 单张加入也走同一条批量路径，位置紧接在末尾。
        extra = QWidget()
        flow.add_widget(extra)
        QTest.qWait(20)
        assert flow.item_count() == 21
        assert extra.pos() == QPoint(208, 208)  # 第 2 行第 2 列（20 // 9 = 2）
    finally:
        flow.clear()
        flow.deleteLater()
        app.processEvents()


def test_flowgrid_visible_count_reuses_widgets_and_collapses_height(gallery, app):
    flow, cards = _make_flow(gallery, app, 50)
    try:
        assert flow._columns == 9
        # 50 张 -> ceil(50/9)=6 行 -> 6*96 + 5*8 = 616
        assert flow.minimumSizeHint().height() == 616

        flow.set_visible_count(10)
        QTest.qWait(20)
        # 10 张 -> 2 行 -> 2*96 + 8 = 200；尾部隐藏但控件仍保留。
        assert flow.minimumSizeHint().height() == 200
        assert flow.item_count() == 50
        assert flow.visible_count() == 10
        assert cards[0].isVisible() and cards[9].isVisible()
        assert cards[10].isHidden() and not cards[10].isVisible()

        flow.set_visible_count(50)
        QTest.qWait(20)
        assert flow.minimumSizeHint().height() == 616
        assert cards[49].isVisible()

        # 变窄后重新排布：500 宽 -> 4 列；50 张 -> 13 行 -> 1344。
        emitted = []
        flow.columnsChanged.connect(emitted.append)
        flow.resize(500, 800)
        QTest.qWait(30)
        assert flow._columns == 4
        assert emitted == [4]
        assert flow.minimumSizeHint().height() == 1344
        # 隐藏状态在重排后保持。
        flow.set_visible_count(10)
        flow.resize(1000, 800)
        QTest.qWait(30)
        assert cards[9].isVisible()
        assert cards[10].isHidden()
    finally:
        flow.clear()
        flow.deleteLater()
        app.processEvents()


def test_home_layout_loads_search_results_and_reuses_cards(
        gallery, app, monkeypatch):
    fake = [
        {"Code": "E700", "Name": "Menu", "Tags": ["hamburger"]},
        {"Code": "E701", "Name": "Wifi", "Tags": ["internet"]},
        {"Code": "E702", "Name": "ArrowDown", "Tags": ["menu arrow"]},
        {"Code": "E703", "Name": "ArrowUp", "Tags": ["arrow"]},
        {"Code": "E704", "Name": "Settings", "Tags": ["gear"]},
        {"Code": "E705", "Name": "Search", "Tags": ["find", "menu"]},
    ]
    monkeypatch.setattr(gallery, "icon_data", fake)

    layout = gallery._iconography_layout()
    searcher, flow = _iconography_widgets(gallery, layout)
    assert isinstance(searcher, gallery.IconInput)
    assert isinstance(flow, gallery.FlowGrid)
    try:
        # 图标页构造时已经加载全部卡片。
        assert flow.item_count() == 6
        assert flow.visible_count() == 6
        cards = flow.items()
        first_card = cards[0]
        assert isinstance(first_card, gallery.IconCard)
        assert first_card.icon_data() is fake[0]
        assert first_card.name_label()._text == "Menu"

        # 搜索：只显示命中的卡片，内容更新为命中项，控件对象不变。
        searcher.setText("menu")
        expected = gallery.search.search(fake, "menu", keys=SEARCH_KEYS)
        assert [d["Name"] for d in expected] == ["Menu", "ArrowDown", "Search"]
        assert flow.visible_count() == 3
        assert flow.item_count() == 3
        assert flow.mounted_count() == 3
        assert flow._icon_loader.widget_count() == 6  # 没有新增 / 销毁卡片
        assert flow.items()[0] is first_card
        visible = flow.items()[:3]
        assert [c.name_label()._text for c in visible] == [
            d["Name"] for d in expected
        ]
        assert [c.icon_data() for c in visible] == expected
        assert cards[3].isHidden() and cards[5].isHidden()

        # 再次搜索：继续复用同一批控件；清空搜索恢复全部。
        searcher.setText("arrow")
        assert flow.visible_count() == 2
        assert flow.item_count() == 2
        assert [c.icon_data() for c in flow.items()[:2]] == [
            d for d in fake if "arrow" in d["Name"].casefold()
        ]
        assert flow.items()[0] is first_card

        searcher.setText("")
        assert flow.visible_count() == 6
        assert flow.item_count() == 6
        assert flow.items()[0] is first_card
        assert [c.icon_data() for c in flow.items()] == fake

        # 无结果：全部隐藏，不残留旧卡片。
        searcher.setText("does-not-exist")
        assert flow.visible_count() == 0
        assert flow.item_count() == 0
        assert all(c.isHidden() for c in cards)
        searcher.setText("")
    finally:
        flow._icon_loader.cancel()
        for card in flow.items():
            card.deleteLater()
        flow.deleteLater()
        app.processEvents()


def test_visible_grid_mounts_only_viewport_and_reuses_cards(
        gallery, app, monkeypatch):
    fake = [
        {"Code": "E%03X" % i, "Name": "Icon%03d" % i,
         "Tags": ["needle"] if i in (150, 170)
         else ["even" if i % 2 == 0 else "odd"]}
        for i in range(200)
    ]
    monkeypatch.setattr(gallery, "icon_data", fake)

    layout = gallery._iconography_layout()
    searcher, flow = _iconography_widgets(gallery, layout)
    loader = flow._icon_loader
    host = QWidget()
    host.setLayout(layout)
    host.resize(1000, 600)
    try:
        host.show()
        QTest.qWait(50)
        assert flow.isVisible()

        # 200 个结果但只挂载视口附近（含上下预取行）的卡片。
        QTest.qWait(30)
        assert flow.item_count() == 200
        assert flow.mounted_count() == len(loader.cards())
        assert flow.mounted_count() < 200
        # 页面未显示时构造已把全部卡片放进池子；显示后只挂载视口，
        # 之后滚动 / 搜索 / 改宽都不应再新增控件。
        initial_widgets = loader.widget_count()
        assert initial_widgets <= 200
        assert loader.active_slots()[0] == 0
        assert loader.cards()[0].name_label()._text == "Icon000"

        # 滚动到底部：只换入底部附近的槽位，池子复用，控件总数有界。
        scroll = flow.parentWidget()
        while scroll is not None and not isinstance(scroll, QScrollArea):
            scroll = scroll.parentWidget()
        assert scroll is not None
        bar = scroll.verticalScrollBar()
        assert bar.maximum() > 0
        bar.setValue(bar.maximum())
        QTest.qWait(50)
        slots_after = loader.active_slots()
        assert slots_after[0] > 0
        assert slots_after[-1] == 199
        assert any(c.icon_data() in fake[100:] for c in loader.cards())
        assert loader.widget_count() == initial_widgets

        # 搜索：重置滚动到顶部，只挂载命中的 2 个结果。
        searcher.setText("needle")
        expected = gallery.search.search(fake, "needle", keys=SEARCH_KEYS)
        assert len(expected) == 2
        assert bar.value() == 0
        assert flow.item_count() == 2
        assert flow.mounted_count() == 2
        assert [c.icon_data() for c in loader.cards()] == expected
        assert [c.name_label()._text for c in loader.cards()] == [
            "Icon150", "Icon170"
        ]

        # 清空搜索恢复全部：仍保持视口级挂载，并复用搜索前的卡片对象。
        before_ids = {id(c) for c in loader.cards()}
        searcher.setText("")
        QTest.qWait(30)
        assert flow.item_count() == 200
        assert flow.mounted_count() < 200
        assert loader.active_slots()[0] == 0
        assert loader.cards()[0].name_label()._text == "Icon000"
        assert loader.widget_count() == initial_widgets
        assert any(id(c) in before_ids for c in loader.cards())

        # 图标区容器变窄：列数重算，挂载的卡片按新列数重新定位且仍只覆盖视口。
        cols_before = flow.columns()
        scroll.setFixedWidth(600)
        QTest.qWait(60)
        cols = flow.columns()
        assert cols < cols_before
        slots = loader.active_slots()
        assert slots[0] == 0
        assert flow.mounted_count() < 200
        assert loader.widget_count() == initial_widgets
        step = flow.SIZE + flow.GAP
        for slot, card in zip(slots, loader.cards()):
            assert card.pos() == QPoint((slot % cols) * step,
                                        (slot // cols) * step)
    finally:
        loader.cancel()
        host.close()
        host.deleteLater()
        app.processEvents()
