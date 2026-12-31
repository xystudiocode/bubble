#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按「模糊子串」在条目列表中搜索（通用库版本）。

对外接口：
    search(items, query, keys) -> list[dict]
    clear_cache() -> None

- items: 条目列表，[{"a": 1, "b": 2, ...}, ...]
- query: 查询字符串；按空白切成多个 token，全部命中才算匹配
- keys:  参与搜索的字段名序列（如 ["name", "key"]）

匹配规则：子串、大小写不敏感；结果保持 items 的原始顺序。

缓存策略：
    预处理后的「搜索文本」按 (items 身份, keys 内容) 缓存。
    items 用对象身份判断、keys 用 frozenset 按内容判断：
      * 同一份 items + 同样的 keys 反复查（gallery 每次按键）→ 命中缓存；
      * 调用方每次新建 keys=["name","key"] 字面量 → 内容相同，仍命中；
      * 换了 items 或换了 keys → 自动重建，不会串字段。
    原地修改了 items 的内容（或替换了元素、长度不变）后请调用 clear_cache()。
"""

_cached_items = None
_cached_keys = None          # frozenset，规范化后的 keys
_cached_haystacks: list[str] = []


def _iter_field_strings(value):
    """从单个字段值中提取用于搜索的字符串。

    - str         -> 直接产出
    - list/tuple  -> 递归展开（类似原来的 Tags）
    - None / dict -> 忽略（避免把 dict 的 str() 变成奇怪的搜索词）
    - 其他标量     -> str(value)（数字也能被搜到，如 id=123 搜 "12"）
    """
    if value is None or isinstance(value, dict):
        return
    if isinstance(value, str):
        yield value
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from _iter_field_strings(v)
    else:
        yield str(value)


def _searchable_fields(item, keys):
    """返回一个条目中所有可被搜索的字符串。"""
    if not isinstance(item, dict):
        return []
    fields = []
    for key in keys:
        if key in item:
            fields.extend(_iter_field_strings(item[key]))
    return fields


def _build_haystacks(items, keys):
    # 用换行拼接各字段：token 由 split() 得到，不会包含空白，因此 token
    # 不可能跨字段命中；这样每个条目只需一次 C 层级的子串查找。
    return ["\n".join(f.casefold() for f in _searchable_fields(it, keys))
            for it in items]


def clear_cache() -> None:
    """清除索引缓存（原地修改了 items 内容后调用），释放内存。"""
    global _cached_items, _cached_keys, _cached_haystacks
    _cached_items = None
    _cached_keys = None
    _cached_haystacks = []


def _normalize_keys(keys):
    """把 keys 规范化为 frozenset。

    用 frozenset 而不是 tuple：与顺序无关、与是否重复无关，
    这样调用方每次写 ["name", "key"] 也能稳定命中缓存。
    """
    if not keys:
        return frozenset()
    if isinstance(keys, str):
        return frozenset((keys,))
    return frozenset(keys)


def _haystacks(items, keys_set):
    global _cached_items, _cached_keys, _cached_haystacks
    if (items is not _cached_items
            or keys_set != _cached_keys
            or len(items) != len(_cached_haystacks)):
        _cached_haystacks = _build_haystacks(items, keys_set)
        _cached_items = items
        _cached_keys = keys_set
    return _cached_haystacks


def search(items: list[dict[str, str | list[str]]], query: str, keys: list[str]):
    """返回所有 token 都命中的条目列表（保持原始顺序）。

    - query 为空（或只含空白）: 返回全部条目
    - keys  为空:             返回全部条目（没有任何过滤条件）
    """
    tokens = [t.casefold() for t in str(query or "").split() if t]

    if not isinstance(items, (list, tuple)):
        items = list(items)

    keys_set = _normalize_keys(keys)

    if not tokens or not keys_set:
        return list(items)

    haystacks = _haystacks(items, keys_set)

    if len(tokens) == 1:
        token = tokens[0]
        return [item for item, hay in zip(items, haystacks) if token in hay]

    return [item for item, hay in zip(items, haystacks)
            if all(token in hay for token in tokens)]