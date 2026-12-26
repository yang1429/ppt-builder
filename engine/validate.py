from __future__ import annotations

import copy
import json
import math
import re
from pathlib import Path

from .constants import (
    AUDIENCE_MAX,
    DATE_MAX,
    HEADLINE_MAX,
    IMAGE_CAPTION_MAX,
    IMAGE_EXTENSIONS,
    IMAGE_MIN_WIDTH_PX,
    MAX_SLIDES,
    NOTES_MAX,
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
from .layout import available_templates, find_template_path

PAGE_TYPES = ("cover", "content", "data", "compare", "summary", "section")
CHART_KINDS = ("bar", "line", "pie")
VISUAL_KINDS = ("none",) + CHART_KINDS + ("table", "image")
_DIGITS = re.compile(r"\d")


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


def _template_meta(templates_dir: Path | None, template_id: str) -> dict | None:
    path = find_template_path(template_id, templates_dir)
    if path is None:
        return None
    try:
        return json.loads((path / "meta.json").read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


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


def _template_page_slots(template_path: Path | None, page_type: str,
                         cache: dict[str, set[str]]) -> set[str]:
    if page_type in cache:
        return cache[page_type]
    names: set[str] = set()
    if template_path is not None:
        try:
            raw = json.loads((template_path / f"{page_type}.json").read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            raw = {}
        names = {
            str(slot.get("name"))
            for slot in (raw.get("slots") or [])
            if isinstance(slot, dict) and slot.get("name")
        }
    cache[page_type] = names
    return names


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
    meta = None
    template_path = find_template_path(template_id, templates_dir) if template_id else None
    slot_cache: dict[str, set[str]] = {}
    if template_id not in available:
        errors.append(_issue("UNKNOWN_TEMPLATE", f"模板不存在: {template_id or '(空)'}",
                             hint=f"可用模板: {', '.join(available) or '无'}"))
    else:
        meta = _template_meta(templates_dir, template_id)
        if meta is None:
            errors.append(_issue("TEMPLATE_INVALID", f"模板 {template_id} 的 meta.json 无法读取"))
    page_types = [str(t) for t in ((meta or {}).get("page_types") or [])]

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

        if page_type == "cover":
            sub = _clean(slide.get("sub"))
            if sub and len(sub) > SUB_MAX:
                errors.append(_issue("FIELD_TOO_LONG", f"副标题 {len(sub)} 字，超过 {SUB_MAX}",
                                     number, "sub"))
            slide["sub"] = sub
            if slide.get("points"):
                errors.append(_issue("FIELD_NOT_ALLOWED", "cover 页不能有 points", number, "points"))
        elif page_type in ("content", "summary"):
            _check_points(slide, number, errors)
        elif page_type == "compare":
            _check_compare(slide, number, errors)
        elif page_type == "section":
            kicker = _clean(slide.get("kicker"))
            if kicker and len(kicker) > 8:
                errors.append(_issue("FIELD_TOO_LONG", "kicker 超过 8 字", number, "kicker"))
            slide["kicker"] = kicker

        _check_visual(slide, page_type, number, errors, warnings, base_dir)
        _check_source(slide, page_type, number, errors, warnings)
        _check_tag_tip(
            slide,
            number,
            errors,
            warnings,
            _template_page_slots(template_path, page_type, slot_cache),
        )

    return {"errors": errors, "warnings": warnings, "outline": data}