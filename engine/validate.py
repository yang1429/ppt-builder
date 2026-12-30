from __future__ import annotations

import copy
import math
import re
from dataclasses import replace
from pathlib import Path

from .constants import (
    AUDIENCE_MAX,
    DATE_MAX,
    GEOMETRY_TOL,
    HEADLINE_MAX,
    IMAGE_CAPTION_MAX,
    IMAGE_EXTENSIONS,
    IMAGE_MIN_WIDTH_PX,
    MAX_SLIDES,
    NOTES_MAX,
    PAGE_H,
    PAGE_W,
    POINT_MAX,
    POINTS_MAX,
    POINTS_MIN,
    PRESENTER_MAX,
    SCHEMA_VERSION,
    SOURCE_MAX,
    SUB_MAX,
    TAG_MAX,
    TIP_KINDS,
    TIP_MAX,
)
from .content import display_date, image_size, resolve_image_path, strip_marks
from .elements import MAX_ELEMENTS, normalize_element
from .errors import EngineError
from .layout import (
    SLOT_OVERRIDE_FIELDS,
    available_templates,
    boxes_overlap,
    check_image_file,
    color_token_ok,
    load_template,
    parse_bg,
)

PAGE_TYPES = ("cover", "content", "data", "compare", "summary", "section")
CHART_KINDS = ("bar", "line", "pie")
VISUAL_KINDS = ("none",) + CHART_KINDS + ("table", "image")
_DIGITS = re.compile(r"\d")
_LAYOUT_KEYS = ("bg", "decor", "page_number", "hide", "slots", "elements")


def _clean(value) -> str:
    if value is None:
        return ""
    return str(value).strip()


def _issue(code: str, message: str, slide: int | None = None, slot: str | None = None,
           hint: str | None = None) -> dict:
    data = {"code": code, "message": message}
    if slide is not None:
        data["slide"] = slide
    if slot is not None:
        data["slot"] = slot
    if hint:
        data["hint"] = hint
    return data


def _is_number(value) -> bool:
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


def _check_points(slide: dict, number: int, errors: list, slot: str = "points",
                  minimum: int = POINTS_MIN, maximum: int = POINTS_MAX) -> None:
    raw = slide.get("points")
    if not isinstance(raw, list):
        errors.append(_issue("MISSING_FIELD", "缺少要点列表", number, slot,
                             f"提供 {minimum}–{maximum} 条要点"))
        return
    if not (minimum <= len(raw) <= maximum):
        errors.append(_issue("BAD_POINTS_COUNT", f"要点数量为 {len(raw)} 条", number, slot,
                             f"改为 {minimum}–{maximum} 条，超出请拆页"))
    cleaned = []
    for index, point in enumerate(raw):
        text = _clean(point)
        visible = strip_marks(text)
        if not visible:
            errors.append(_issue("EMPTY_FIELD", f"第 {index + 1} 条要点为空", number, slot))
        elif len(visible) > POINT_MAX:
            errors.append(_issue("FIELD_TOO_LONG",
                                 f"第 {index + 1} 条要点 {len(visible)} 字，超过 {POINT_MAX}",
                                 number, slot, "改写成短句，或拆成两条"))
        cleaned.append(text)
    slide["points"] = cleaned


def _check_table(visual: dict, number: int, errors: list) -> None:
    header = visual.get("header")
    rows = visual.get("rows")
    if not isinstance(header, list) or not (2 <= len(header) <= 8):
        errors.append(_issue("BAD_TABLE", "表格 header 必须是 2–8 列", number, "chart"))
        return
    clean_header = []
    for index, cell in enumerate(header):
        text = _clean(cell)
        if not text:
            errors.append(_issue("BAD_TABLE", f"表头第 {index + 1} 列为空", number, "chart"))
        elif len(text) > 10:
            errors.append(_issue("BAD_TABLE", f"表头“{text}”超过 10 字", number, "chart"))
        clean_header.append(text)
    visual["header"] = clean_header

    if not isinstance(rows, list) or not (2 <= len(rows) <= 10):
        errors.append(_issue("BAD_TABLE", "表格 rows 必须是 2–10 行", number, "chart",
                             "行数过多请拆分或改用图表"))
        return
    clean_rows = []
    for row_index, row in enumerate(rows):
        if not isinstance(row, list) or len(row) != len(clean_header):
            errors.append(_issue(
                "BAD_TABLE",
                f"第 {row_index + 1} 行有 {len(row) if isinstance(row, list) else '非列表'} 个单元格，"
                f"应为 {len(clean_header)} 个",
                number,
                "chart",
            ))
            continue
        clean_row = []
        for col_index, cell in enumerate(row):
            if isinstance(cell, str):
                text = cell.strip()
                if len(text) > 40:
                    errors.append(_issue("BAD_TABLE", f"第 {row_index + 1} 行第 {col_index + 1} 列过长",
                                         number, "chart", "单元格控制在 20 字以内"))
                clean_row.append(text)
            elif _is_number(cell):
                clean_row.append(cell)
            else:
                errors.append(_issue("BAD_TABLE", f"第 {row_index + 1} 行第 {col_index + 1} 列类型非法",
                                     number, "chart"))
                clean_row.append("")
        clean_rows.append(clean_row)
    visual["rows"] = clean_rows


def _check_chart(visual: dict, number: int, errors: list) -> None:
    kind = visual.get("kind")
    if kind not in CHART_KINDS:
        errors.append(_issue("BAD_ENUM", f"visual.kind 非法: {kind}", number, "chart",
                             "使用 bar / line / pie / table"))
        return
    categories = visual.get("categories")
    if not isinstance(categories, list) or not (2 <= len(categories) <= 12):
        errors.append(_issue("BAD_CHART", "categories 必须是 2–12 项", number, "chart"))
        return
    clean_categories = []
    for index, category in enumerate(categories):
        text = _clean(category)
        if not text:
            errors.append(_issue("BAD_CHART", f"第 {index + 1} 个分类为空", number, "chart"))
        elif len(text) > 12:
            errors.append(_issue("BAD_CHART", f"分类“{text}”超过 12 字", number, "chart"))
        clean_categories.append(text)
    visual["categories"] = clean_categories

    series = visual.get("series")
    if not isinstance(series, list) or not (1 <= len(series) <= 3):
        errors.append(_issue("BAD_CHART", "series 必须是 1–3 组", number, "chart"))
        return
    for series_index, item in enumerate(series):
        if not isinstance(item, dict):
            errors.append(_issue("BAD_CHART", f"第 {series_index + 1} 组 series 结构非法", number, "chart"))
            continue
        name = _clean(item.get("name"))
        if not name or len(name) > 16:
            errors.append(_issue("BAD_CHART", "series.name 必须为 1–16 字", number, "chart"))
        item["name"] = name
        values = item.get("values")
        if not isinstance(values, list) or len(values) != len(clean_categories):
            errors.append(_issue(
                "BAD_CHART",
                f"series“{name}”有 {len(values) if isinstance(values, list) else '非列表'} 个值，"
                f"应为 {len(clean_categories)} 个",
                number,
                "chart",
            ))
            continue
        for value in values:
            if not _is_number(value):
                errors.append(_issue("BAD_CHART", f"series“{name}”包含非数字值", number, "chart"))
                break
        item["values"] = values

    unit = _clean(visual.get("unit"))
    if len(unit) > 8:
        errors.append(_issue("BAD_CHART", "unit 超过 8 字", number, "chart"))
    visual["unit"] = unit

    if kind == "pie":
        if len(series) != 1:
            errors.append(_issue("BAD_CHART", "饼图只支持 1 组数据", number, "chart"))
        if len(clean_categories) > 6:
            errors.append(_issue("BAD_CHART", "饼图最多 6 个分类", number, "chart",
                                 "超过 6 项请改用柱状图"))
        for item in series:
            values = item.get("values") if isinstance(item, dict) else None
            if isinstance(values, list) and any(_is_number(v) and v < 0 for v in values):
                errors.append(_issue("BAD_CHART", "饼图不能包含负值", number, "chart"))


def _check_image(visual: dict, number: int, errors: list, warnings: list,
                 base_dir: Path | None) -> None:
    raw = _clean(visual.get("path"))
    visual["path"] = raw
    if not raw:
        errors.append(_issue("MISSING_FIELD", "配图缺少 path", number, "visual",
                             "写成相对大纲文件的路径，例如 images/fig1-1.png"))
        return

    path = resolve_image_path(raw, base_dir)
    if path.suffix.lower() not in IMAGE_EXTENSIONS:
        errors.append(_issue("BAD_IMAGE", f"不支持的图片格式: {path.suffix or '(无后缀)'}", number,
                             "visual", "使用 .png / .jpg / .jpeg"))
        return
    if not path.exists():
        errors.append(_issue("IMAGE_NOT_FOUND", f"找不到图片: {raw}", number, "visual",
                             "路径相对大纲文件所在目录；先确认文件存在"))
        return
    try:
        width, height = image_size(path)
    except Exception:  # noqa: BLE001 - 任何解码失败都按坏图处理
        errors.append(_issue("BAD_IMAGE", f"图片无法读取: {raw}", number, "visual",
                             "换一张能正常打开的 PNG/JPEG"))
        return
    if width < IMAGE_MIN_WIDTH_PX:
        warnings.append(_issue(
            "IMAGE_LOW_RES",
            f"图片宽 {width}px，投影时可能发虚",
            number,
            "visual",
            f"建议换成宽度 ≥ {IMAGE_MIN_WIDTH_PX}px 的图",
        ))

    caption = _clean(visual.get("caption"))
    if len(caption) > IMAGE_CAPTION_MAX:
        errors.append(_issue("FIELD_TOO_LONG",
                             f"图注 {len(caption)} 字，超过 {IMAGE_CAPTION_MAX}",
                             number, "visual", "图注只写图号和图名"))
    visual["caption"] = caption


def _check_visual(slide: dict, page_type: str, number: int, errors: list, warnings: list,
                  base_dir: Path | None = None) -> None:
    visual = slide.get("visual")
    if visual is None:
        visual = {"kind": "none"}
        slide["visual"] = visual
    if not isinstance(visual, dict):
        errors.append(_issue("BAD_ENUM", "visual 必须是对象", number, "visual"))
        slide["visual"] = {"kind": "none"}
        return

    kind = _clean(visual.get("kind")) or "none"
    visual["kind"] = kind
    if kind not in VISUAL_KINDS:
        errors.append(_issue("BAD_ENUM", f"visual.kind 非法: {kind}", number, "visual",
                             "使用 none / bar / line / pie / table / image"))
        return

    if kind == "image":
        if page_type != "content":
            errors.append(_issue(
                "VISUAL_NOT_ALLOWED",
                f"{page_type} 页不能配图，配图只放在 content 页",
                number,
                "visual",
                "把这一页改成 content 页，或删除 visual 字段",
            ))
            return
        _check_image(visual, number, errors, warnings, base_dir)
        return

    if page_type != "data" and kind != "none":
        errors.append(_issue(
            "VISUAL_NOT_ALLOWED",
            f"{page_type} 页不能带 {kind} 图表，图表只放在 data 页",
            number,
            "visual",
            "把这一页改成 data 页，或删除 visual 字段",
        ))
        return

    if page_type == "data":
        if kind == "none":
            errors.append(_issue("MISSING_FIELD", "data 页必须提供图表或表格", number, "visual"))
        elif kind == "table":
            _check_table(visual, number, errors)
        else:
            _check_chart(visual, number, errors)


def _check_source(slide: dict, page_type: str, number: int, errors: list, warnings: list) -> None:
    source = _clean(slide.get("source"))
    if len(source) > SOURCE_MAX:
        errors.append(_issue("FIELD_TOO_LONG", f"source 超过 {SOURCE_MAX} 字", number, "source"))
    slide["source"] = source

    if page_type == "data" and not source:
        errors.append(_issue("MISSING_SOURCE", "数据页必须填写 source", number, "source",
                             "写明数据来源和口径，例如 CRM 2026-Q3"))
        return

    texts = [slide.get("headline") or ""]
    if isinstance(slide.get("points"), list):
        texts.extend(str(p) for p in slide["points"])
    if slide.get("visual", {}).get("kind") == "table":
        texts.append(" ".join(str(c) for row in slide["visual"].get("rows", []) for c in row))
    if page_type in ("cover", "section") or source:
        return
    if _DIGITS.search(" ".join(texts)):
        warnings.append(_issue("NUMBER_WITHOUT_SOURCE", "正文含数字但未填 source", number, "source",
                               "补上来源，避免读者质疑数据"))


def _check_compare(slide: dict, number: int, errors: list) -> None:
    compare = slide.get("compare")
    if not isinstance(compare, dict):
        errors.append(_issue("MISSING_FIELD", "compare 页缺少 compare 对象", number, "compare"))
        return
    for side in ("left", "right"):
        block = compare.get(side)
        if not isinstance(block, dict):
            errors.append(_issue("MISSING_FIELD", f"compare.{side} 缺失", number, side))
            continue
        label = _clean(block.get("label"))
        if not label or len(label) > 10:
            errors.append(_issue("BAD_FIELD", f"compare.{side}.label 必须为 1–10 字", number, side))
        block["label"] = label
        points = block.get("points")
        if not isinstance(points, list) or not (1 <= len(points) <= 4):
            errors.append(_issue("BAD_POINTS_COUNT", f"compare.{side}.points 必须是 1–4 条",
                                 number, side))
            continue
        cleaned = []
        for point in points:
            text = _clean(point)
            if not text:
                errors.append(_issue("EMPTY_FIELD", f"compare.{side} 存在空要点", number, side))
            elif len(text) > POINT_MAX:
                errors.append(_issue("FIELD_TOO_LONG",
                                     f"compare.{side} 要点 {len(text)} 字，超过 {POINT_MAX}",
                                     number, side))
            cleaned.append(text)
        block["points"] = cleaned


def _check_tag_tip(slide: dict, number: int, errors: list, warnings: list,
                   slot_names: set[str]) -> None:
    """页眉标签与提示框：都是可选项，模板没有对应槽位时只给警告。"""
    tag = _clean(slide.get("tag"))
    if len(strip_marks(tag)) > TAG_MAX:
        errors.append(_issue("FIELD_TOO_LONG", f"tag 超过 {TAG_MAX} 字", number, "tag",
                             "标签只写“考点”“易错”“思考”这类短词"))
    slide["tag"] = tag
    if tag and slot_names and "tag" not in slot_names:
        warnings.append(_issue("TAG_NOT_RENDERED", "模板没有 tag 槽位，标签不会显示",
                               number, "tag", "换一个支持页眉标签的模板，或删掉 tag"))

    tip = slide.get("tip")
    if tip is None:
        return
    if isinstance(tip, str):
        kind, text = "exam", tip.strip()
    elif isinstance(tip, dict):
        kind = _clean(tip.get("kind")) or "exam"
        text = _clean(tip.get("text"))
        if kind not in TIP_KINDS:
            errors.append(_issue("BAD_ENUM", f"tip.kind 非法: {kind}", number, "tip",
                                 f"使用 {' / '.join(TIP_KINDS)}"))
            kind = "exam"
    else:
        errors.append(_issue("BAD_ENUM", "tip 必须是字符串或 {kind, text} 对象", number, "tip"))
        return

    visible = strip_marks(text)
    if not visible:
        errors.append(_issue("EMPTY_FIELD", "tip 正文为空", number, "tip"))
        return
    if len(visible) > TIP_MAX:
        errors.append(_issue("FIELD_TOO_LONG", f"tip 正文 {len(visible)} 字，超过 {TIP_MAX}",
                             number, "tip", "提示框只放一句辨析或考点"))
    slide["tip"] = {"kind": kind, "text": text}
    if slot_names and "tip" not in slot_names:
        warnings.append(_issue("TIP_NOT_RENDERED", "模板没有 tip 槽位，提示框不会显示",
                               number, "tip", "换一个带提示框的模板，或删掉 tip"))


def _patch_number(raw: dict, key: str, low: float, high: float, label: str,
                  number: int, errors: list, integral: bool = False) -> float | int | None:
    value = raw.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        errors.append(_issue("BAD_LAYOUT", f"{label} 的 {key} 必须是数字", number, "layout",
                             f"{key} 取值范围 {low}–{high}"))
        return None
    if integral and int(value) != value:
        errors.append(_issue("BAD_LAYOUT", f"{label} 的 {key} 必须是整数", number, "layout"))
        return None
    if not (low - 1e-9 <= float(value) <= high + 1e-9):
        errors.append(_issue("BAD_LAYOUT", f"{label} 的 {key}={value} 超出 {low}–{high}",
                             number, "layout"))
        return None
    return int(value) if integral else float(value)


def _check_slot_patch(name: str, raw: dict, base_slot, colors: dict,
                      number: int, errors: list) -> dict:
    label = f"槽位 {name}"
    patch: dict = {}
    for key, value in raw.items():
        if key not in SLOT_OVERRIDE_FIELDS:
            errors.append(_issue(
                "BAD_LAYOUT", f"{label} 含未知字段: {key}", number, "layout",
                f"可覆盖字段: {', '.join(SLOT_OVERRIDE_FIELDS)}",
            ))
            continue
        if key in ("x", "y", "w", "h"):
            high = PAGE_W if key in ("x", "w") else PAGE_H
            low = 0.05 if key in ("w", "h") else 0.0
            parsed = _patch_number(raw, key, low, high, label, number, errors)
        elif key == "font_size":
            parsed = _patch_number(raw, key, 6, 96, label, number, errors, integral=True)
        elif key == "max_lines":
            parsed = _patch_number(raw, key, 1, 12, label, number, errors, integral=True)
        elif key in ("bold", "bullet"):
            if not isinstance(value, bool):
                errors.append(_issue("BAD_LAYOUT", f"{label} 的 {key} 必须是 true/false",
                                     number, "layout"))
                continue
            parsed = value
        elif key == "indent_in":
            parsed = _patch_number(raw, key, 0.0, PAGE_W, label, number, errors)
        elif key in ("align", "anchor"):
            allowed = ("left", "center", "right") if key == "align" else ("top", "middle", "bottom")
            text = _clean(value)
            if text not in allowed:
                errors.append(_issue("BAD_LAYOUT", f"{label} 的 {key} 非法: {text}",
                                     number, "layout", f"可选: {' / '.join(allowed)}"))
                continue
            parsed = text
        elif key in ("color", "fill"):
            text = _clean(value)
            if not color_token_ok(text, colors):
                errors.append(_issue("BAD_COLOR", f"{label} 的 {key} 颜色非法: {text or '(空)'}",
                                     number, "layout", "使用 #RRGGBB 或主题色名"))
                continue
            parsed = text
        elif key == "font":
            text = _clean(value)
            if not text or len(text) > 40:
                errors.append(_issue("BAD_LAYOUT", f"{label} 的 font 必须为 1–40 字",
                                     number, "layout", "写主题字体角色（title/body）或字体族名"))
                continue
            parsed = text
        else:  # spacing
            parsed = _patch_number(raw, key, 0.8, 2.5, label, number, errors)
        if parsed is not None:
            patch[key] = parsed

    if base_slot is not None:
        merged_w = patch.get("w", base_slot.w)
        indent = patch.get("indent_in", base_slot.indent_in)
        if indent >= merged_w / 2:
            errors.append(_issue("BAD_LAYOUT", f"{label} 的 indent_in 过大",
                                 number, "layout", "indent_in 必须小于半个槽位宽度"))
    return patch


def _check_slide_layout(slide: dict, page_type: str, number: int, errors: list,
                        template, base_dir: Path | None) -> dict:
    """校验 slide.layout（背景/隐藏槽位/槽位覆盖/自由元素），写入归一化结果。"""
    raw = slide.get("layout")
    if raw is None:
        return {}
    if not isinstance(raw, dict):
        errors.append(_issue("BAD_LAYOUT", "layout 必须是对象", number, "layout",
                             "写成 {bg, hide, slots, elements} 的组合"))
        slide["layout"] = {}
        return {}
    if template is None:
        return raw

    normalized: dict = {}
    layout_obj = template.pages.get(page_type)
    theme = template.theme
    colors = theme.colors
    template_slots = layout_obj.slots if layout_obj is not None else {}

    for key in raw:
        if key not in _LAYOUT_KEYS:
            errors.append(_issue(
                "BAD_LAYOUT", f"layout 含未知字段: {key}", number, "layout",
                f"只支持 {' / '.join(_LAYOUT_KEYS)}",
            ))

    if "decor" in raw:
        if not isinstance(raw["decor"], bool):
            errors.append(_issue("BAD_LAYOUT", "layout.decor 必须是 true/false", number, "layout",
                                 "false 表示不画模板自带的装饰元素"))
        elif raw["decor"] is False:
            normalized["decor"] = False

    if "page_number" in raw:
        if not isinstance(raw["page_number"], bool):
            errors.append(_issue("BAD_LAYOUT", "layout.page_number 必须是 true/false",
                                 number, "layout", "false 表示不画模板自带的右下角页码"))
        elif raw["page_number"] is False:
            normalized["page_number"] = False

    if raw.get("bg") not in (None, ""):
        try:
            bg = parse_bg(raw["bg"], colors)
            if bg and bg["kind"] == "image":
                check_image_file(bg["image"], base_dir, slot="layout", label="背景图")
            if bg is not None:
                normalized["bg"] = bg
        except EngineError as exc:
            errors.append(_issue(exc.code, exc.message, number, "layout", exc.hint))

    hidden: set[str] = set()
    hide_raw = raw.get("hide")
    if hide_raw is True:
        hidden = set(template_slots)
        normalized["hide"] = sorted(hidden)
    elif isinstance(hide_raw, (list, tuple)):
        names = []
        for item in hide_raw:
            name = _clean(item)
            if not name:
                continue
            if name not in template_slots:
                errors.append(_issue(
                    "UNKNOWN_SLOT", f"hide 引用了模板不存在的槽位: {name}",
                    number, "layout", f"本页槽位: {', '.join(template_slots) or '无'}",
                ))
                continue
            names.append(name)
        hidden = set(names)
        if names:
            normalized["hide"] = names
    elif hide_raw not in (None, False):
        errors.append(_issue("BAD_LAYOUT", "layout.hide 必须是 true 或槽位名数组",
                             number, "layout", "如 \"hide\": [\"points\", \"source\"]"))

    slots_raw = raw.get("slots")
    slots_norm: dict = {}
    if slots_raw is not None:
        if not isinstance(slots_raw, dict):
            errors.append(_issue("BAD_LAYOUT", "layout.slots 必须是对象", number, "layout"))
        else:
            for key, patch_raw in slots_raw.items():
                name = _clean(key)
                if name not in template_slots:
                    errors.append(_issue(
                        "UNKNOWN_SLOT", f"layout.slots 引用了模板不存在的槽位: {name}",
                        number, "layout", f"本页槽位: {', '.join(template_slots) or '无'}",
                    ))
                    continue
                if not isinstance(patch_raw, dict):
                    errors.append(_issue("BAD_LAYOUT", f"槽位 {name} 的覆盖值必须是对象",
                                         number, "layout"))
                    continue
                patch = _check_slot_patch(name, patch_raw, template_slots[name],
                                          colors, number, errors)
                if patch:
                    slots_norm[name] = patch
    if slots_norm:
        normalized["slots"] = slots_norm

    if template_slots:
        resolved = []
        for name, base_slot in template_slots.items():
            if name in hidden:
                continue
            patch = slots_norm.get(name)
            slot = replace(base_slot, **patch) if patch else base_slot
            if (slot.x < -GEOMETRY_TOL or slot.y < -GEOMETRY_TOL
                    or slot.x + slot.w > PAGE_W + GEOMETRY_TOL
                    or slot.y + slot.h > PAGE_H + GEOMETRY_TOL):
                errors.append(_issue(
                    "BAD_LAYOUT", f"槽位 {name} 覆盖后越出页面", number, "layout",
                    f"画布 {PAGE_W}×{PAGE_H}in，x/y ≥ 0 且 x+w、y+h 不超边界",
                ))
            resolved.append((name, slot))
        for i, (name_a, slot_a) in enumerate(resolved):
            for name_b, slot_b in resolved[i + 1:]:
                if boxes_overlap(slot_a.box, slot_b.box):
                    errors.append(_issue(
                        "BAD_LAYOUT", f"槽位 {name_a} 与 {name_b} 重叠", number, "layout",
                        "调开坐标，或把其中一个槽位加进 hide",
                    ))

    elements_norm = []
    elements_raw = raw.get("elements")
    if elements_raw is not None:
        if not isinstance(elements_raw, list):
            errors.append(_issue("BAD_LAYOUT", "layout.elements 必须是数组", number, "layout"))
        elif len(elements_raw) > MAX_ELEMENTS:
            errors.append(_issue(
                "BAD_LAYOUT", f"elements 有 {len(elements_raw)} 个，超过 {MAX_ELEMENTS}",
                number, "layout", "一页控制在 40 个元素以内",
            ))
        else:
            for index, item in enumerate(elements_raw):
                try:
                    elements_norm.append(normalize_element(item, colors, base_dir))
                except EngineError as exc:
                    errors.append(_issue(exc.code, exc.message, number,
                                         f"elements[{index}]", exc.hint))
    if elements_norm:
        normalized["elements"] = elements_norm

    slide["layout"] = normalized
    return normalized


def validate_outline(
    outline: dict,
    templates_dir: Path | None = None,
    base_dir: Path | None = None,
) -> dict:
    """Return {"errors": [...], "warnings": [...], "outline": normalized}.

    base_dir 用于解析配图相对路径（通常是大纲文件所在目录）；
    templates_dir 为空时按内置 templates/ + PQ_TEMPLATE_DIRS 解析模板。
    """
    errors: list[dict] = []
    warnings: list[dict] = []

    if not isinstance(outline, dict):
        errors.append(_issue("SCHEMA_INVALID", "outline 必须是 JSON 对象"))
        return {"errors": errors, "warnings": warnings, "outline": {}}

    data = copy.deepcopy(outline)

    if _clean(data.get("schema_version")) != SCHEMA_VERSION:
        errors.append(_issue("SCHEMA_INVALID", f"schema_version 必须是 {SCHEMA_VERSION}"))
    data["schema_version"] = SCHEMA_VERSION

    data["title"] = _clean(data.get("title"))
    if not data["title"]:
        errors.append(_issue("MISSING_FIELD", "缺少 title"))
    elif len(data["title"]) > 40:
        errors.append(_issue("FIELD_TOO_LONG", "title 超过 40 字"))

    data["audience"] = _clean(data.get("audience"))
    if len(data["audience"]) > AUDIENCE_MAX:
        errors.append(_issue("FIELD_TOO_LONG", f"audience 超过 {AUDIENCE_MAX} 字",
                             hint="受众只写一行短标签，如“信息22”"))

    data["presenter"] = _clean(data.get("presenter"))
    if len(data["presenter"]) > PRESENTER_MAX:
        errors.append(_issue("FIELD_TOO_LONG", f"presenter 超过 {PRESENTER_MAX} 字",
                             hint="只写讲解人姓名"))

    data["date"] = display_date(data.get("date"))
    if len(data["date"]) > DATE_MAX:
        errors.append(_issue("FIELD_TOO_LONG", f"date 超过 {DATE_MAX} 字",
                             hint="写成 2026年12月16日 这种格式"))

    language = _clean(data.get("language")) or "zh"
    data["language"] = language
    if language != "zh":
        warnings.append(_issue("UNSUPPORTED_LANGUAGE", "当前模板只针对中文排版",
                               hint="英文混排可保留，但版式按中文标定"))

    template_id = _clean(data.get("template_id"))
    data["template_id"] = template_id
    available = available_templates(templates_dir)
    template = None
    if template_id not in available:
        errors.append(_issue("UNKNOWN_TEMPLATE", f"模板不存在: {template_id or '(空)'}",
                             hint=f"可用模板: {', '.join(available) or '无'}"))
    else:
        try:
            template = load_template(template_id, templates_dir)
        except EngineError as exc:
            errors.append(_issue(exc.code, exc.message, hint=exc.hint))
    page_types = template.page_types if template is not None else []

    slides = data.get("slides")
    if not isinstance(slides, list) or not slides:
        errors.append(_issue("NO_SLIDES", "slides 必须是非空数组"))
        return {"errors": errors, "warnings": warnings, "outline": data}
    if len(slides) > MAX_SLIDES:
        errors.append(_issue("TOO_MANY_SLIDES", f"页数 {len(slides)} 超过 {MAX_SLIDES}"))

    for index, slide in enumerate(slides):
        number = index + 1
        if not isinstance(slide, dict):
            errors.append(_issue("SCHEMA_INVALID", "slide 必须是对象", number))
            continue

        slide["index"] = number
        page_type = _clean(slide.get("type"))
        slide["type"] = page_type
        if page_type not in PAGE_TYPES:
            errors.append(_issue("BAD_ENUM", f"未知页型: {page_type}", number, "type",
                                 f"使用 {', '.join(PAGE_TYPES)}"))
            continue
        if page_types and page_type not in page_types:
            errors.append(_issue(
                "UNSUPPORTED_PAGE_TYPE",
                f"模板 {template_id} 不支持 {page_type} 页",
                number,
                "type",
                f"该模板支持: {', '.join(page_types)}",
            ))

        headline = _clean(slide.get("headline"))
        if not headline:
            errors.append(_issue("MISSING_FIELD", "缺少 headline", number, "title"))
        elif len(strip_marks(headline)) > HEADLINE_MAX:
            errors.append(_issue("FIELD_TOO_LONG",
                                 f"标题 {len(strip_marks(headline))} 字，超过 {HEADLINE_MAX}",
                                 number, "title", "标题必须是结论句，删掉修饰语"))
        slide["headline"] = headline

        notes = _clean(slide.get("notes"))
        if len(notes) > NOTES_MAX:
            errors.append(_issue("FIELD_TOO_LONG",
                                 f"备注 {len(notes)} 字，超过 {NOTES_MAX}",
                                 number, "notes", "精简讲稿，或只保留本页重点"))
        slide["notes"] = notes
        if notes and (slide.get("visual") or {}).get("kind") == "image":
            wrong_side = next(
                (w for w in ("左边的图", "左边这张图", "左侧的图", "左图") if w in notes),
                "",
            )
            if wrong_side:
                warnings.append(_issue(
                    "NOTES_VISUAL_SIDE",
                    f"备注写了“{wrong_side}”，但配图固定在右侧图区",
                    number,
                    "notes",
                    "改成“右边的图 1.x”，或去掉方位词",
                ))

        layout_override = _check_slide_layout(slide, page_type, number, errors,
                                              template, base_dir)
        hidden_slots = set(layout_override.get("hide") or [])

        if page_type == "cover":
            sub = _clean(slide.get("sub"))
            if sub and len(sub) > SUB_MAX:
                errors.append(_issue("FIELD_TOO_LONG", f"副标题 {len(sub)} 字，超过 {SUB_MAX}",
                                     number, "sub"))
            slide["sub"] = sub
            if slide.get("points"):
                errors.append(_issue("FIELD_NOT_ALLOWED", "cover 页不能有 points", number, "points"))
        elif page_type in ("content", "summary"):
            # 自由排版把 points 槽位隐藏且不写要点时，不再强制要求 points
            if not ("points" in hidden_slots and slide.get("points") in (None, [])):
                _check_points(slide, number, errors)
        elif page_type == "compare":
            if not ({"left_points", "right_points"} <= hidden_slots and not slide.get("compare")):
                _check_compare(slide, number, errors)
        elif page_type == "section":
            kicker = _clean(slide.get("kicker"))
            if kicker and len(kicker) > 8:
                errors.append(_issue("FIELD_TOO_LONG", "kicker 超过 8 字", number, "kicker"))
            slide["kicker"] = kicker

        _check_visual(slide, page_type, number, errors, warnings, base_dir)
        _check_source(slide, page_type, number, errors, warnings)
        if template is not None and page_type in template.pages:
            visible_slots = set(template.pages[page_type].slots) - hidden_slots
        else:
            visible_slots = None
        _check_tag_tip(
            slide,
            number,
            errors,
            warnings,
            visible_slots,
        )

    return {"errors": errors, "warnings": warnings, "outline": data}