from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .checker import check_outline
from .errors import EngineError
from .layout import available_templates, load_template
from .render import render
from .validate import validate_outline


def load_outline(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise EngineError(
            "FILE_NOT_FOUND",
            f"找不到大纲文件: {path}",
            hint="确认路径正确，或先把大纲写到该文件",
        ) from exc
    except json.JSONDecodeError as exc:
        raise EngineError(
            "BAD_JSON",
            f"大纲 JSON 解析失败: 第 {exc.lineno} 行第 {exc.colno} 列",
            hint="检查逗号、引号和中括号",
        ) from exc


def prepare(path: Path):
    outline = load_outline(path)
    result = validate_outline(outline, base_dir=path.parent)
    data = result["outline"]
    errors = list(result["errors"])
    warnings = list(result["warnings"])
    template = None
    if not errors:
        template = load_template(data["template_id"])
        layout_report = check_outline(data, template)
        errors.extend(layout_report["errors"])
        warnings.extend(layout_report["warnings"])
    return data, errors, warnings, template


def _summary(data: dict, errors: list, warnings: list, template=None, **extra) -> dict:
    first = errors[0] if errors else None
    payload = {
        "ok": not errors,
        "code": first["code"] if first else "OK",
        "message": first["message"] if first else "ok",
        "errors": errors,
        "warnings": warnings,
        "slides": len(data.get("slides") or []),
        "template": data.get("template_id"),
    }
    if template is not None:
        payload["page_types"] = template.page_types
    payload.update(extra)
    return payload


_PREVIEW_KEYS = ("sub", "kicker", "points", "compare", "visual", "source")


def _layout_preview(layout) -> dict | None:
    if not isinstance(layout, dict) or not layout:
        return None
    preview: dict = {}
    bg = layout.get("bg")
    if isinstance(bg, str):
        preview["bg"] = bg
    elif isinstance(bg, dict):
        if bg.get("kind") == "gradient":
            preview["bg"] = "渐变：" + " → ".join(bg.get("colors") or [])
        elif bg.get("kind") == "image":
            preview["bg"] = f"背景图：{bg.get('image')}"
        else:
            preview["bg"] = bg.get("color")
    if layout.get("decor") is False:
        preview["decor"] = False
    if layout.get("page_number") is False:
        preview["page_number"] = False
    if layout.get("hide"):
        preview["hide"] = layout["hide"]
    if layout.get("slots"):
        preview["slots"] = {name: sorted(patch) for name, patch in layout["slots"].items()}
    elements = layout.get("elements") or []
    if elements:
        items = []
        for element in elements:
            kind = element.get("kind")
            if kind == "text":
                items.append({"text": element.get("text")})
            elif kind == "icon":
                items.append({"icon": element.get("name")})
            elif kind == "image":
                items.append({"image": element.get("path")})
            else:
                items.append({"shape": kind})
        preview["elements"] = items
    return preview or None


def outline_preview(data: dict) -> dict:
    """Readable outline for the confirmation step; no schema/engine fields."""
    pages = []
    for slide in data.get("slides") or []:
        page = {
            "n": slide.get("index"),
            "type": slide.get("type"),
            "headline": slide.get("headline", ""),
        }
        for key in _PREVIEW_KEYS:
            value = slide.get(key)
            if key == "visual" and isinstance(value, dict) and value.get("kind") in (None, "", "none"):
                continue
            if value:
                page[key] = value
        layout_preview = _layout_preview(slide.get("layout"))
        if layout_preview:
            page["layout"] = layout_preview
        pages.append(page)
    return {
        "title": data.get("title", ""),
        "audience": data.get("audience", ""),
        "presenter": data.get("presenter", ""),
        "date": data.get("date", ""),
        "slides": pages,
    }


def run_check(path: Path) -> dict:
    data, errors, warnings, template = prepare(path)
    payload = _summary(data, errors, warnings, template)
    payload["outline"] = outline_preview(data)
    return payload


def run_build(path: Path, output: str | None = None) -> dict:
    data, errors, warnings, template = prepare(path)
    if errors or template is None:
        return _summary(data, errors, warnings, template)

    blob = render(data, template, base_dir=Path(path).parent)
    target = Path(output) if output else Path(path).with_suffix(".pptx")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(blob)
    return _summary(
        data,
        errors,
        warnings,
        template,
        file=str(target.resolve()),
        bytes=len(blob),
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="pptqoder")
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check", help="validate and simulate layout")
    check.add_argument("outline")

    build = sub.add_parser("build", help="render pptx")
    build.add_argument("outline")
    build.add_argument("-o", "--output")

    sub.add_parser("templates", help="list templates")

    args = parser.parse_args(argv)
    try:
        if args.command == "templates":
            result = {"ok": True, "code": "OK", "templates": available_templates()}
        elif args.command == "check":
            result = run_check(Path(args.outline))
        else:
            result = run_build(Path(args.outline), args.output)
    except EngineError as exc:
        result = exc.to_dict()
    except Exception as exc:  # noqa: BLE001 - the host must never see a traceback
        result = {
            "ok": False,
            "code": "INTERNAL",
            "message": f"内部错误: {exc}",
            "hint": "把这条信息反馈给维护者，不要重试同一份大纲",
        }

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())