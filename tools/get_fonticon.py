"""命令行：IconsData.json 格式的目录 → 添加两套 SVG 字段的紧凑 JSON。

用法::

    python cli.py <输入.json> <输出.json>

只有这两个参数，没有其他开关。
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

try:
    from tqdm import tqdm
except ImportError as error:  # pragma: no cover - 仅为给出友好的安装提示
    raise SystemExit("缺少 tqdm，请先执行：python -m pip install -r requirements.txt") from error

from ..fontsvg import (
    EmptyGlyphError,
    FontSvgError,
    FontUnavailableError,
    GlyphNotFoundError,
    discover_icon_fonts,
    outline_to_svg,
    parse_code,
)

MD2_FIELD = "SegoeMD2SVG"
FLUENT_FIELD = "SegoeFluentSVG"


def _write_compact_json(data: list, output_path: Path) -> None:
    """写成一个单行、无缩进的 UTF-8 JSON 文件（非 ASCII 字符原样保留）。"""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    text = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
    output_path.write_text(text, encoding="utf-8", newline="\n")


def convert_catalog(input_path: str, output_path: str) -> list[str]:
    """读取目录 JSON，为每个项原地添加 ``SegoeMD2SVG`` 与 ``SegoeFluentSVG``。

    返回警告列表（例如本机 MDL2 字体缺某个未标记为 FluentOnly 的字形时，
    该项的 ``SegoeMD2SVG`` 写为 null）。
    """

    source = Path(input_path)
    destination = Path(output_path)

    try:
        raw_text = source.read_text(encoding="utf-8-sig")
    except OSError as error:
        raise OSError(f"无法读取输入文件 {source}：{error}") from error
    try:
        data = json.loads(raw_text)
    except json.JSONDecodeError as error:
        raise ValueError(f"输入文件不是有效的 JSON（{source}）：{error}") from error

    if not isinstance(data, list):
        raise ValueError("输入文件必须是 JSON 数组，形如 IconsData.json。")
    for index, item in enumerate(data):
        if not isinstance(item, dict):
            raise ValueError(f"输入文件的第 {index + 1} 项不是 JSON 对象。")

    if not data:
        _write_compact_json([], destination)
        return []

    faces = discover_icon_fonts()
    fluent = next((face for face in faces if face.is_fluent), None)
    if fluent is None:
        raise FontUnavailableError(
            "没有找到 Segoe Fluent Icons。请安装该字体后再运行。"
        )

    def _is_fluent_only(item: dict) -> bool:
        return bool(item.get("IsSegoeFluentOnly", False))

    need_mdl2 = any(not _is_fluent_only(item) for item in data)
    mdl2 = next((face for face in faces if face.is_mdl2), None)
    if need_mdl2 and mdl2 is None:
        raise FontUnavailableError(
            "没有找到 Segoe MDL2 Assets，但有未标记 IsSegoeFluentOnly 的图标需要生成 SegoeMD2SVG。"
            "请安装该字体，或把对应图标的 IsSegoeFluentOnly 设为 true。"
        )

    warnings: list[str] = []
    progress = tqdm(data, desc="生成 SVG", unit="icon", file=sys.stderr)
    for index, item in enumerate(progress):
        code_text = item.get("Code")
        try:
            code = parse_code(code_text)
        except ValueError as error:
            raise ValueError(
                f"第 {index + 1} 项（{item.get('Name') or '?'}）的 Code 无效：{code_text!r}。{error}"
            ) from error

        label = f"U+{code:04X}"
        name = item.get("Name")
        if name:
            label += f" {name}"
        try:
            fluent_svg = outline_to_svg(fluent.font, code).svg
        except FontSvgError as error:
            raise FontSvgError(f"第 {index + 1} 项 {label} 无法从 Segoe Fluent Icons 生成：{error}") from error

        if _is_fluent_only(item):
            mdl2_svg: str | None = None
        else:
            try:
                mdl2_svg = outline_to_svg(mdl2.font, code).svg
            except (GlyphNotFoundError, EmptyGlyphError):
                mdl2_svg = None
                warnings.append(
                    f"{label} 在 Segoe MDL2 Assets 中没有可用的字形轮廓，"
                    "SegoeMD2SVG 已写为 null。"
                )

        # 先移除旧值再按固定顺序追加，重复运行时会刷新结果而不是保留过期内容。
        item.pop(MD2_FIELD, None)
        item.pop(FLUENT_FIELD, None)
        item[MD2_FIELD] = mdl2_svg
        item[FLUENT_FIELD] = fluent_svg

    progress.close()
    for warning in warnings:
        print(f"警告：{warning}", file=sys.stderr)

    try:
        _write_compact_json(data, destination)
    except OSError as error:
        raise OSError(f"无法写入输出文件 {destination}：{error}") from error
    return warnings


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cli.py",
        description=(
            "读取 IconsData.json 格式的 JSON 数组，为每个项添加 SegoeMD2SVG 和 "
            "SegoeFluentSVG 字段，以无缩进的紧凑 JSON 保存。"
        ),
    )
    parser.add_argument("input", help="输入文件（形如 IconsData.json）")
    parser.add_argument("output", help="输出文件")
    return parser


def main(argv: list[str] | None = None) -> int:
    # 管道/重定向下统一使用 UTF-8，避免中文进度信息乱码；交互式控制台不受影响。
    for stream in (sys.stdout, sys.stderr):
        try:
            if not stream.isatty() and hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError, OSError):
            pass

    args = build_parser().parse_args(argv)
    try:
        warnings = convert_catalog(args.input, args.output)
    except (OSError, ValueError, FontSvgError, FontUnavailableError) as error:
        print(f"错误：{error}", file=sys.stderr)
        return 1

    suffix = f"（{len(warnings)} 条警告）" if warnings else ""
    print(f"完成：{args.input} → {args.output}{suffix}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
