#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
按「模糊子串」在条目列表中搜索，输出命中项的 Name 标签。

搜索规则
--------
1. 搜索词按空格切分成若干 token；
2. 每个 token 分别去匹配条目的 Code、Name、Tags 的每一项（子串包含即可）；
3. 多个 token 的结果取交集（只有所有 token 都命中的条目才输出）；
4. 大小写不敏感。

用法
----
    python search.py icons.json "GlobalNav menu"
    python search.py icons.json E7 hambur
    python search.py icons.json -u symbol
"""

import argparse
import json
import sys


def load_items(path):
    """读取 JSON 列表，出错时直接退出并给出友好提示。"""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except OSError as e:
        sys.exit(f"无法读取文件 {path}: {e}")
    except json.JSONDecodeError as e:
        sys.exit(f"JSON 解析失败: {e}")
    if not isinstance(data, list):
        sys.exit("错误: JSON 根节点必须是一个数组 [...]")
    return data


def searchable_fields(item):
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


def search(items, query):
    """返回所有 token 都命中的条目列表（保持原始顺序）。"""
    tokens = [t.casefold() for t in query.split() if t]
    if not tokens:
        sys.exit("错误: 搜索词为空")

    # 预先折叠成小写，避免每个 token 重复处理
    index = [[f.casefold() for f in searchable_fields(it)] for it in items]

    matched = None  # None 表示还没开始（对应「全集」）
    for tok in tokens:
        hits = {i for i, fields in enumerate(index) if any(tok in f for f in fields)}
        matched = hits if matched is None else matched & hits
        if not matched:          # 交集已空，提前结束
            break

    return [items[i] for i in sorted(matched or ())]


def pick_name(item):
    """优先取 Name；缺失时用 Code 兜底。"""
    if not isinstance(item, dict):
        return None
    for key in ("Name", "Code"):
        v = item.get(key)
        if isinstance(v, str) and v:
            return v
    return None


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="在 JSON 条目列表中按 Code/Name/Tags 模糊搜索并输出 Name"
    )
    ap.add_argument("json_file", help="搜索列表 JSON 文件路径")
    ap.add_argument("query", nargs="+", help="搜索词，空格分隔多个 token")
    ap.add_argument("-u", "--unique", action="store_true", help="对输出的 Name 去重")
    args = ap.parse_args(argv)

    items = load_items(args.json_file)
    results = search(items, " ".join(args.query))

    names = [n for n in (pick_name(it) for it in results) if n]

    if args.unique:
        seen = set()
        deduped = []
        for n in names:
            if n not in seen:
                seen.add(n)
                deduped.append(n)
        names = deduped

    for n in names:
        print(n)

    return 0 if names else 1


if __name__ == "__main__":
    sys.exit(main())