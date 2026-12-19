#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按「模糊子串」在条目列表中搜索。

每个条目可搜索的字段是 ``Code``、``Name`` 与 ``Tags`` 的每一项；
查询按空白切成多个 token，所有 token 都命中（子串、大小写不敏感）
才算匹配，结果保持原始顺序。
"""

# 预处理后的“搜索文本”按数据集缓存：条目列表不变时（gallery 每次按键
# 都拿同一份 icon_data 来查），不需要重新 casefold 全部条目。
_cached_items = None
_cached_haystacks: list[str] = []


def _searchable_fields(item):
    """返回一个条目中所有可被搜索的字符串：Code、Name、Tags 的每一项。"""
    if not isinstance(item, dict):
        return []
    fields = []
    for key in ("Code", "Name"):
        v = item.get(key)
        if isinstance(v, str):
            fields.append(v)
    tags = item.get("Tags")
    if isinstance(tags, list):
        fields.extend(t for t in tags if isinstance(t, str))
    return fields


def _build_haystacks(items) -> list[str]:
    # 用换行拼接各字段：token 由 split() 得到，不会包含空白，因此 token
    # 不可能跨字段命中；这样每个条目只需一次 C 层级的子串查找。
    return ["\n".join(f.casefold() for f in _searchable_fields(it))
            for it in items]


def clear_cache() -> None:
    """清除索引缓存（原地修改了同一个列表的内容后调用）。"""
    global _cached_items, _cached_haystacks
    _cached_items = None
    _cached_haystacks = []


def _haystacks(items) -> list[str]:
    global _cached_items, _cached_haystacks
    if (items is not _cached_items
            or len(items) != len(_cached_haystacks)):
        _cached_haystacks = _build_haystacks(items)
        _cached_items = items
    return _cached_haystacks


def search(items, query):
    """返回所有 token 都命中的条目列表（保持原始顺序）。"""
    tokens = [t.casefold() for t in str(query or "").split() if t]
    if not isinstance(items, (list, tuple)):
        items = list(items)
    if not tokens:
        return items  # 没有搜索词：返回所有

    haystacks = _haystacks(items)
    if len(tokens) == 1:
        token = tokens[0]
        return [item for item, hay in zip(items, haystacks) if token in hay]
    return [item for item, hay in zip(items, haystacks)
            if all(token in hay for token in tokens)]
