from __future__ import annotations

import io
import re
from pathlib import Path

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import (
    XL_CHART_TYPE,
    XL_LABEL_POSITION,
    XL_LEGEND_POSITION,
    XL_MARKER_STYLE,
    XL_TICK_MARK,
)
from pptx.enum.shapes import MSO_SHAPE
from pptx.enum.text import MSO_ANCHOR, MSO_AUTO_SIZE, PP_ALIGN
from pptx.oxml.ns import qn
from pptx.util import Inches, Pt

from . import icons
from .charts import choose_chart, fit_table
from .constants import PAGE_H, PAGE_W
from .content import (
    image_size,
    mark_ranges,
    page_number_box,
    resolve_image_path,
    slot_payload,
    strip_marks,
    tip_content,
)
from .elements import (
    element_inner_box,
    element_spacing,
    element_text_fit,
    resolve_font,
)
from .errors import EngineError
from .fit import fit_block, fit_text
from .layout import (
    Box,
    ImageZone,
    PageLayout,
    Slot,
    Template,
    Theme,
    apply_slide_layout,
    fit_image_slot,
    resolve_color_hex,
)

_ALIGN = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}
_ANCHOR = {"top": MSO_ANCHOR.TOP, "middle": MSO_ANCHOR.MIDDLE, "bottom": MSO_ANCHOR.BOTTOM}
_NUMERIC = re.compile(r"^-?\d+(\.\d+)?%?$")
_TIP_FALLBACK = {
    "exam": ("#FFF6E3", "#D9A441"),
    "warn": ("#FDECEC", "#C0504D"),
    "idea": ("#EAF2FB", "#3C7DBF"),
}


def _rgb(value: str, theme: Theme) -> RGBColor:
    raw = theme.colors.get(value, value).lstrip("#")
    return RGBColor.from_string(raw.upper())


def _color(theme: Theme, name: str, fallback: str) -> RGBColor:
    return _rgb(name if name in theme.colors else fallback, theme)


def _palette(theme: Theme, index: int) -> RGBColor:
    return _rgb(theme.palette[index % len(theme.palette)], theme)


def _rect(slide, box: Box, color: RGBColor):
    shape = slide.shapes.add_shape(
        MSO_SHAPE.RECTANGLE,
        Inches(box.x),
        Inches(box.y),
        Inches(box.w),
        Inches(box.h),
    )
    shape.fill.solid()
    shape.fill.fore_color.rgb = color
    shape.line.fill.background()
    shape.shadow.inherit = False
    return shape


def _apply_alpha(shape, alpha: float | None) -> None:
    """给已设置纯色填充的形状加透明度（0–1）。"""
    if alpha is None or alpha >= 0.999:
        return
    solid = shape.fill._xPr.find(qn("a:solidFill"))
    if solid is None:
        return
    srgb = solid.find(qn("a:srgbClr"))
    if srgb is None:
        return
    for old in srgb.findall(qn("a:alpha")):
        srgb.remove(old)
    srgb.append(srgb.makeelement(qn("a:alpha"), {"val": str(int(round(max(alpha, 0.0) * 100000)))}))


def _shape_box(slide, box: Box, shape_type, fill: RGBColor,
               line: RGBColor | None = None, line_width: float = 1.0,
               alpha: float | None = None, radius: float | None = None):
    shape = slide.shapes.add_shape(
        shape_type, Inches(box.x), Inches(box.y), Inches(box.w), Inches(box.h)
    )
    if radius is not None:
        try:
            shape.adjustments[0] = min(0.5, max(0.0, radius / min(box.w, box.h)))
        except (IndexError, ValueError, ZeroDivisionError):
            pass
    shape.fill.solid()
    shape.fill.fore_color.rgb = fill
    _apply_alpha(shape, alpha)
    if line is None:
        shape.line.fill.background()
    else:
        shape.line.color.rgb = line
        shape.line.width = Pt(line_width)
    shape.shadow.inherit = False
    return shape


def _round_rect(slide, box: Box, fill: RGBColor, line: RGBColor | None = None):
    return _shape_box(slide, box, MSO_SHAPE.ROUNDED_RECTANGLE, fill, line, 0.75,
                      radius=0.08 * min(box.w, box.h))


def _font_cjk(font, name: str) -> None:
    font.name = name
    r_pr = getattr(font, "_rPr", None)
    if r_pr is None:
        return
    r_pr.set(qn("a:ea"), name)
    r_pr.set(qn("a:cs"), name)


def _run(run, name: str, size: int, bold: bool, color: RGBColor) -> None:
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    _font_cjk(run.font, name)


def _set_bullet(paragraph, indent_in: float) -> None:
    p_pr = paragraph._p.get_or_add_pPr()
    mar_l = int(Inches(indent_in))
    p_pr.set("marL", str(mar_l))
    p_pr.set("indent", str(-mar_l))
    for tag in ("a:buNone", "a:buChar", "a:buAutoNum", "a:buFont"):
        for child in p_pr.findall(qn(tag)):
            p_pr.remove(child)
    p_pr.append(p_pr.makeelement(qn("a:buFont"), {"typeface": "Arial"}))
    p_pr.append(p_pr.makeelement(qn("a:buChar"), {"char": "•"}))


def _segments(line) -> list[tuple[str, bool]]:
    """一行里的文字片段：(文本, 是否强调)。强调来自 **…** 标记。"""
    if isinstance(line, str):
        return [(line, False)] if line else []
    return [(str(text), bool(bold)) for text, bold in line if str(text)]


def _emphasised_lines(original: str, lines: list[str]) -> list[list[tuple[str, bool]]]:
    """把换行结果按原始文本里的 **强调** 区间切回带样式的片段。"""
    plain, ranges = mark_ranges(original)
    result: list[list[tuple[str, bool]]] = []
    cursor = 0
    for line in lines:
        if not line:
            result.append([])
            continue
        start = plain.find(line, cursor)
        if start < 0:
            result.append([(line, False)])
            continue
        end = start + len(line)
        cursor = end
        segments: list[tuple[str, bool]] = []
        position = start
        for run_start, run_end in ranges:
            if run_end <= position or run_start >= end:
                continue
            if position < run_start:
                segments.append((plain[position:run_start], False))
            stop = min(run_end, end)
            segments.append((plain[max(position, run_start):stop], True))
            position = stop
        if position < end:
            segments.append((plain[position:end], False))
        result.append(segments or [(line, False)])
    return result


def _add_text(
    slide,
    slot: Slot,
    paragraphs: list[list],
    theme: Theme,
    size: int,
    pitch: int,
    emphasis_color: str | None = None,
) -> None:
    box = slot.box
    frame = slide.shapes.add_textbox(Inches(box.x), Inches(box.y), Inches(box.w), Inches(box.h))
    text_frame = frame.text_frame
    text_frame.word_wrap = True
    text_frame.auto_size = MSO_AUTO_SIZE.NONE
    text_frame.margin_left = 0
    text_frame.margin_right = 0
    text_frame.margin_top = 0
    text_frame.margin_bottom = 0
    text_frame.vertical_anchor = _ANCHOR.get(slot.anchor, MSO_ANCHOR.TOP)

    title_slot = slot.name in ("title", "kicker", "left_label", "right_label")
    default_font = theme.fonts["title"] if title_slot else theme.fonts["body"]
    font_name = resolve_font(slot.font, theme) if slot.font else default_font
    color = _rgb(slot.color, theme)
    mark_color = _rgb(emphasis_color, theme) if emphasis_color and not title_slot else None

    for index, lines in enumerate(paragraphs):
        paragraph = text_frame.paragraphs[0] if index == 0 else text_frame.add_paragraph()
        paragraph.alignment = _ALIGN.get(slot.align, PP_ALIGN.LEFT)
        paragraph.line_spacing = Pt(pitch)
        paragraph.space_before = Pt(0)
        paragraph.space_after = Pt(0)
        if slot.bullet:
            _set_bullet(paragraph, slot.indent_in)
        for line_index, line in enumerate(lines):
            if line_index > 0:
                paragraph.add_line_break()
            for text, bold in _segments(line):
                run = paragraph.add_run()
                run.text = text
                _run(run, font_name, size, slot.bold or bold,
                     mark_color if (bold and mark_color is not None) else color)


def _resolve_asset(raw: str, base_dir: Path | None, template_dir: Path | None) -> Path:
    """图片相对路径：先按大纲目录解析，找不到再按模板目录解析。"""
    path = Path(str(raw).strip())
    if path.is_absolute():
        return path
    for root in (base_dir, template_dir):
        if root is not None:
            candidate = Path(root) / path
            if candidate.exists():
                return candidate
    return (Path(base_dir) if base_dir else Path(template_dir or Path.cwd())) / path


def _crop_cover(picture, src_ratio: float, box_ratio: float) -> None:
    if src_ratio > box_ratio:
        crop = (1 - box_ratio / src_ratio) / 2
        picture.crop_left = crop
        picture.crop_right = crop
    elif src_ratio < box_ratio:
        crop = (1 - src_ratio / box_ratio) / 2
        picture.crop_top = crop
        picture.crop_bottom = crop


def _add_picture_fit(slide, path: Path, box: Box, fit: str):
    """按 box 放置图片：contain 居中留白，cover 裁切铺满，stretch 拉伸。"""
    try:
        width_px, height_px = image_size(path)
    except Exception as exc:  # noqa: BLE001 - 解码失败统一转成引擎错误
        raise EngineError("BAD_IMAGE", f"图片无法读取: {path}",
                          hint="换一张能正常打开的 PNG/JPEG") from exc
    ratio = (width_px / height_px) if height_px else 1.0
    if fit == "cover":
        picture = slide.shapes.add_picture(
            str(path), Inches(box.x), Inches(box.y), Inches(box.w), Inches(box.h)
        )
        _crop_cover(picture, ratio, box.w / box.h if box.h else 1.0)
        return picture
    if fit == "contain":
        draw_w = box.w
        draw_h = draw_w / ratio
        if draw_h > box.h:
            draw_h = box.h
            draw_w = draw_h * ratio
        left = box.x + (box.w - draw_w) / 2
        top = box.y + (box.h - draw_h) / 2
        return slide.shapes.add_picture(
            str(path), Inches(left), Inches(top), Inches(draw_w), Inches(draw_h)
        )
    return slide.shapes.add_picture(
        str(path), Inches(box.x), Inches(box.y), Inches(box.w), Inches(box.h)
    )


def _paint_gradient_background(slide, bg: dict, theme: Theme) -> None:
    fill = slide.background.fill
    fill.gradient()
    grad = fill._xPr.find(qn("a:gradFill"))
    if grad is None:
        return
    gs_lst = grad.find(qn("a:gsLst"))
    for child in list(gs_lst):
        gs_lst.remove(child)
    stops = bg.get("colors") or []
    count = len(stops)
    for index, token in enumerate(stops):
        pos = int(round(index * 100000 / max(count - 1, 1)))
        gs = gs_lst.makeelement(qn("a:gs"), {"pos": str(pos)})
        gs.append(gs.makeelement(qn("a:srgbClr"), {"val": resolve_color_hex(token, theme.colors)}))
        gs_lst.append(gs)
    lin = grad.find(qn("a:lin"))
    if lin is None:
        lin = grad.makeelement(qn("a:lin"), {})
        grad.append(lin)
    angle = int(round(float(bg.get("angle", 90)))) % 360
    lin.set("ang", str(angle * 60000))
    lin.set("scaled", "0")


def _paint_background(slide, page: PageLayout, theme: Theme, template: Template,
                      base_dir: Path | None, number: int) -> None:
    bg = page.bg or {"kind": "solid", "color": "bg"}
    kind = bg.get("kind")
    if kind == "gradient":
        _paint_gradient_background(slide, bg, theme)
        return
    if kind == "image":
        path = _resolve_asset(bg["image"], base_dir, template.path)
        if not path.exists():
            raise EngineError("IMAGE_NOT_FOUND", f"找不到背景图: {bg['image']}",
                              slide=number, hint="路径相对大纲文件（或模板目录）解析")
        _add_picture_fit(slide, path, Box(0, 0, PAGE_W, PAGE_H), "cover")
        overlay = bg.get("overlay")
        if overlay:
            rect = _rect(slide, Box(0, 0, PAGE_W, PAGE_H), _rgb(overlay["color"], theme))
            _apply_alpha(rect, float(overlay.get("alpha", 0.6)))
        return
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = _rgb(str(bg.get("color") or "bg"), theme)


def _paint_decor(slide, page: PageLayout, theme: Theme, template: Template,
                 base_dir: Path | None, number: int) -> None:
    template_dir = template.path
    for item in page.decor:
        kind = str(item.get("kind") or "")
        box = Box(float(item["x"]), float(item["y"]), float(item["w"]), float(item["h"]))
        if kind == "card":
            line = item.get("line")
            _round_rect(
                slide,
                box,
                _rgb(str(item.get("color", "surface")), theme),
                _rgb(str(line), theme) if line else None,
            )
            continue
        if kind == "rect":
            _rect(slide, box, _rgb(str(item.get("color", "divider")), theme))
            continue
        if kind == "ellipse":
            line = item.get("line")
            _shape_box(slide, box, MSO_SHAPE.OVAL,
                       _rgb(str(item.get("color", "primary")), theme),
                       _rgb(str(line), theme) if line else None)
            continue
        if kind == "image":
            path = _resolve_asset(str(item.get("path") or ""), template_dir, None)
            if not path.exists():
                raise EngineError("IMAGE_NOT_FOUND", f"模板装饰图找不到: {item.get('path')}",
                                  slide=number, hint="模板 decor.image 的 path 相对模板目录")
            _add_picture_fit(slide, path, box, str(item.get("fit") or "contain"))
            continue
        if kind == "icon":
            chip = bool(item.get("chip", True))
            icons.paint_icon(
                slide,
                (box.x, box.y, box.w, box.h),
                str(item.get("name") or ""),
                _rgb(str(item.get("color") or ("bg" if chip else "primary")), theme),
                chip=chip,
                chip_shape=str(item.get("chip_shape") or "circle"),
                chip_color=_rgb(str(item.get("chip_color") or "primary"), theme),
            )
            continue
        if kind == "text":
            spec = {
                "kind": "text",
                "x": box.x, "y": box.y, "w": box.w, "h": box.h,
                "text": str(item.get("text") or ""),
                "font_size": int(item.get("font_size", 14)),
                "max_lines": int(item.get("max_lines", 2)),
                "bold": bool(item.get("bold", False)),
                "color": str(item.get("color") or "text"),
                "align": str(item.get("align") or "left"),
                "anchor": str(item.get("anchor") or "top"),
                "font": str(item.get("font") or "body"),
                "line_spacing": item.get("line_spacing"),
                "bullet": False, "indent_in": 0.0,
                "fill": None, "radius": 0.0, "fill_alpha": 1.0,
            }
            _paint_text_spec(slide, spec, theme, number, "decor")
            continue


def _paint_chart(slide, box: Box, visual: dict, theme: Theme) -> None:
    categories = visual.get("categories") or []
    series = visual.get("series") or []
    unit = str(visual.get("unit") or "")
    kind = choose_chart(str(visual.get("kind")), len(categories))
    font_name = theme.fonts["body"]

    data = CategoryChartData()
    data.categories = categories
    for item in series:
        data.add_series(item["name"], item["values"])

    chart_types = {
        "bar": XL_CHART_TYPE.COLUMN_CLUSTERED,
        "bar_horizontal": XL_CHART_TYPE.BAR_CLUSTERED,
        "line": XL_CHART_TYPE.LINE_MARKERS,
        "pie": XL_CHART_TYPE.PIE,
    }
    frame = slide.shapes.add_chart(
        chart_types[kind],
        Inches(box.x),
        Inches(box.y),
        Inches(box.w),
        Inches(box.h),
        data,
    )
    chart = frame.chart
    chart.has_title = False
    chart.font.size = Pt(11)
    chart.font.color.rgb = _rgb("text", theme)
    _font_cjk(chart.font, font_name)

    if kind == "pie":
        chart.has_legend = True
        chart.legend.position = XL_LEGEND_POSITION.RIGHT
        chart.legend.include_in_layout = False
        chart.legend.font.size = Pt(10)
        _font_cjk(chart.legend.font, font_name)
    elif len(series) > 1:
        chart.has_legend = True
        chart.legend.position = XL_LEGEND_POSITION.BOTTOM
        chart.legend.include_in_layout = False
        chart.legend.font.size = Pt(10)
        _font_cjk(chart.legend.font, font_name)
    else:
        chart.has_legend = False

    plot = chart.plots[0]
    if kind in ("bar", "bar_horizontal"):
        plot.gap_width = 60
        plot.overlap = -10 if len(series) > 1 else 0

    if kind == "pie":
        for point_index, point in enumerate(plot.series[0].points):
            point.format.fill.solid()
            point.format.fill.fore_color.rgb = _palette(theme, point_index)
    elif kind == "line":
        for series_index, item in enumerate(plot.series):
            color = _palette(theme, series_index)
            item.smooth = False
            item.format.line.color.rgb = color
            item.format.line.width = Pt(2.25)
            item.marker.style = XL_MARKER_STYLE.CIRCLE
            item.marker.size = 7
            item.marker.format.fill.solid()
            item.marker.format.fill.fore_color.rgb = color
            item.marker.format.line.color.rgb = color
    else:
        for series_index, item in enumerate(plot.series):
            item.format.fill.solid()
            item.format.fill.fore_color.rgb = _palette(theme, series_index)

    plot.has_data_labels = True
    labels = plot.data_labels
    labels.font.size = Pt(10)
    labels.font.color.rgb = _rgb("text", theme)
    _font_cjk(labels.font, font_name)
    if kind == "pie":
        labels.show_percentage = True
        labels.show_value = False
        labels.position = XL_LABEL_POSITION.BEST_FIT
    else:
        labels.show_value = True
        labels.number_format = (
            'General"%"' if unit == "%" else (f'General" {unit}"' if unit else "General")
        )
        labels.number_format_is_linked = False
        labels.position = XL_LABEL_POSITION.ABOVE if kind == "line" else XL_LABEL_POSITION.OUTSIDE_END

    if kind != "pie":
        for axis in (chart.category_axis, chart.value_axis):
            axis.tick_labels.font.size = Pt(10)
            axis.tick_labels.font.color.rgb = _rgb("muted", theme)
            _font_cjk(axis.tick_labels.font, font_name)
            axis.format.line.color.rgb = _rgb("divider", theme)
            axis.major_tick_mark = XL_TICK_MARK.NONE
        chart.value_axis.has_major_gridlines = True
        grid = chart.value_axis.major_gridlines.format.line
        grid.color.rgb = _rgb("divider", theme)
        grid.width = Pt(0.5)
        if kind == "bar_horizontal":
            chart.category_axis.reverse_order = True


def _is_numeric(value) -> bool:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return True
    return bool(_NUMERIC.match(str(value).strip()))


def _cell_border(cell, color: RGBColor, width_pt: float = 0.75) -> None:
    """四边柔和细线；必须写在填充之前，保证 tcPr 子元素顺序合法。"""
    tc_pr = cell._tc.get_or_add_tcPr()
    for tag in ("a:lnL", "a:lnR", "a:lnT", "a:lnB"):
        for child in tc_pr.findall(qn(tag)):
            tc_pr.remove(child)
    for offset, tag in enumerate(("a:lnL", "a:lnR", "a:lnT", "a:lnB")):
        line = tc_pr.makeelement(
            qn(tag),
            {"w": str(int(Pt(width_pt))), "cap": "flat", "cmpd": "sng", "algn": "ctr"},
        )
        solid = line.makeelement(qn("a:solidFill"), {})
        solid.append(solid.makeelement(qn("a:srgbClr"), {"val": str(color)}))
        line.append(solid)
        tc_pr.insert(offset, line)


def _paint_table(slide, box: Box, visual: dict, slot: Slot, theme: Theme, number: int) -> None:
    header = visual.get("header") or []
    rows = visual.get("rows") or []
    plan = fit_table(
        header,
        rows,
        box.w,
        box.h,
        font_size=min(slot.font_size, 13),
        spacing=theme.line_spacing,
    )
    if plan.overflow:
        raise EngineError(
            "TABLE_OVERFLOW",
            f"表格放不下：需要 {plan.total_height:.2f}in，可用 {box.h:.2f}in",
            slide=number,
            slot=slot.name,
            hint="减少行数，或缩短单元格文字",
        )

    count = len(rows) + 1
    cols = len(header)
    natural = plan.total_height
    cap = 0.60
    tallest = max(plan.row_heights) if plan.row_heights else natural
    scale = max(1.0, min(box.h / natural if natural else 1.0, cap / tallest if tallest else 1.0))
    heights = [height * scale for height in plan.row_heights]
    used = sum(heights)
    top = box.y + max((box.h - used) / 2, 0)
    frame = slide.shapes.add_table(
        count,
        cols,
        Inches(box.x),
        Inches(top),
        Inches(box.w),
        Inches(used),
    )
    table = frame.table
    table.first_row = True
    table.horz_banding = False
    for index, height in enumerate(heights):
        table.rows[index].height = Inches(height)

    for index, width in enumerate(plan.col_widths):
        table.columns[index].width = Inches(width)

    font_name = theme.fonts["body"]
    head_fill = _color(theme, "table_head", "primary")
    head_text = _color(theme, "table_head_text", "bg")
    zebra = _color(theme, "table_zebra", "surface")
    body_fill = _rgb("bg", theme)
    border = _color(theme, "table_line", "divider")
    lead_color = _color(theme, "table_lead", "primary")
    for row_index, row in enumerate([header] + rows):
        for col_index, cell in enumerate(row):
            cell_obj = table.cell(row_index, col_index)
            cell_obj.margin_left = Inches(0.09)
            cell_obj.margin_right = Inches(0.09)
            cell_obj.margin_top = Inches(0.04)
            cell_obj.margin_bottom = Inches(0.04)
            cell_obj.vertical_anchor = MSO_ANCHOR.MIDDLE
            _cell_border(cell_obj, border, 0.9)
            cell_obj.fill.solid()
            if row_index == 0:
                cell_obj.fill.fore_color.rgb = head_fill
            elif row_index % 2 == 1:
                cell_obj.fill.fore_color.rgb = zebra
            else:
                cell_obj.fill.fore_color.rgb = body_fill

            frame_text = cell_obj.text_frame
            frame_text.word_wrap = True
            paragraph = frame_text.paragraphs[0]
            paragraph.line_spacing = Pt(plan.pitch_pt)
            paragraph.space_before = Pt(0)
            paragraph.space_after = Pt(0)
            numeric = row_index > 0 and _is_numeric(cell)
            paragraph.alignment = PP_ALIGN.RIGHT if numeric else PP_ALIGN.LEFT

            if row_index == 0:
                color = head_text
            elif col_index == 0:
                color = lead_color
            else:
                color = _rgb("text", theme)
            for line_index, line in enumerate(plan.cell_lines[row_index][col_index]):
                if line_index > 0:
                    paragraph.add_line_break()
                run = paragraph.add_run()
                run.text = line
                _run(run, font_name, plan.font_size, row_index == 0, color)


def _paint_image(slide, zone: ImageZone, visual: dict, theme: Theme,
                 base_dir: Path | None, number: int) -> None:
    raw = str(visual.get("path") or "").strip()
    path = resolve_image_path(raw, base_dir)
    if not raw or not path.exists():
        raise EngineError(
            "IMAGE_NOT_FOUND",
            f"找不到图片: {raw or '(空)'}",
            slide=number,
            slot="visual",
            hint="路径相对大纲文件所在目录",
        )
    try:
        width_px, height_px = image_size(path)
    except Exception as exc:  # noqa: BLE001 - 解码失败统一转成引擎错误
        raise EngineError(
            "BAD_IMAGE",
            f"图片无法读取: {raw}",
            slide=number,
            slot="visual",
            hint="换一张能正常打开的 PNG/JPEG",
        ) from exc

    area = zone.media_box
    ratio = (width_px / height_px) if height_px else 1.0
    draw_w = area.w
    draw_h = draw_w / ratio
    if draw_h > area.h:
        draw_h = area.h
        draw_w = draw_h * ratio
    left = area.x + (area.w - draw_w) / 2
    top = area.y + (area.h - draw_h) / 2
    _round_rect(
        slide,
        Box(area.x - 0.10, area.y - 0.10, area.w + 0.20, area.h + 0.20),
        _rgb("surface", theme),
        _color(theme, "cardline", "divider"),
    )
    slide.shapes.add_picture(
        str(path), Inches(left), Inches(top), Inches(draw_w), Inches(draw_h)
    )

    caption = str(visual.get("caption") or "").strip()
    if not caption:
        return
    caption_y = min(zone.y + zone.h - zone.caption_h, top + draw_h + 0.10)
    slot = Slot(
        name="caption",
        x=zone.x,
        y=caption_y,
        w=zone.w,
        h=zone.caption_h,
        font_size=10,
        max_lines=1,
        align="center",
        anchor="middle",
        color="muted",
    )
    fit = fit_text(
        caption,
        slot.w,
        slot.h,
        slot.font_size,
        slot.max_lines,
        min_size=8,
        spacing=theme.line_spacing,
    )
    if fit.lines:
        _add_text(slide, slot, [fit.lines], theme, fit.font_size, fit.pitch_pt)


def _tip_colors(theme: Theme, kind: str) -> tuple[RGBColor, RGBColor]:
    fallback_bg, fallback_bar = _TIP_FALLBACK.get(kind, _TIP_FALLBACK["exam"])
    bg_name, bar_name = f"{kind}_bg", f"{kind}_bar"
    if bg_name in theme.colors and bar_name in theme.colors:
        return _rgb(bg_name, theme), _rgb(bar_name, theme)
    return (
        RGBColor.from_string(fallback_bg.lstrip("#").upper()),
        RGBColor.from_string(fallback_bar.lstrip("#").upper()),
    )


def _paint_tip(slide, slot: Slot, slide_data: dict, theme: Theme, number: int) -> None:
    """提示框：圆角色块 + 左侧色条，正文一行；类型决定配色。"""
    kind, text = tip_content(slide_data)
    if not text:
        return
    fill, bar = _tip_colors(theme, kind)
    box = slot.box
    _round_rect(slide, box, fill, bar)
    _rect(slide, Box(box.x + 0.02, box.y + 0.11, 0.075, max(box.h - 0.22, 0.1)), bar)
    inner = Slot(
        name="tip_text",
        x=box.x + 0.28,
        y=box.y + 0.04,
        w=box.w - 0.40,
        h=box.h - 0.08,
        font_size=slot.font_size,
        max_lines=1,
        color=slot.color,
        anchor="middle",
    )
    fit = fit_text(
        strip_marks(text),
        inner.w,
        inner.h,
        inner.font_size,
        1,
        min_size=max(8, inner.font_size - 4),
        spacing=theme.line_spacing,
    )
    if fit.overflow:
        raise EngineError(
            "SLOT_OVERFLOW",
            f"提示框放不下：需要 {fit.height_in:.2f}in，可用 {inner.h:.2f}in",
            slide=number,
            slot="tip",
            hint="把提示压到一行，或改到备注里",
        )
    if fit.lines:
        _add_text(slide, inner, [_emphasised_lines(text, fit.lines)], theme,
                  fit.font_size, fit.pitch_pt, emphasis_color="accent")


def _paint_page_number(slide, slide_data: dict, layout: PageLayout, theme: Theme) -> None:
    if (not theme.page_number or not layout.page_number
            or slide_data.get("type") in ("cover", "section")):
        return
    x, y, w, h = page_number_box(theme.margin_in)
    frame = slide.shapes.add_textbox(Inches(x), Inches(y), Inches(w), Inches(h))
    text_frame = frame.text_frame
    text_frame.word_wrap = True
    text_frame.auto_size = MSO_AUTO_SIZE.NONE
    text_frame.margin_left = 0
    text_frame.margin_right = 0
    text_frame.margin_top = 0
    text_frame.margin_bottom = 0
    paragraph = text_frame.paragraphs[0]
    paragraph.alignment = PP_ALIGN.RIGHT
    run = paragraph.add_run()
    run.text = str(slide_data.get("index", ""))
    color = "bg" if layout.bg else "muted"
    _run(run, theme.fonts["body"], 9, False, _rgb(color, theme))


def _paint_slot(slide, slide_data: dict, outline: dict, slot: Slot, theme: Theme) -> None:
    kind, payload = slot_payload(slot.name, slide_data, outline)
    if kind == "none":
        return
    if kind == "text" and not str(payload or "").strip():
        return
    if kind == "block" and not (payload or []):
        return

    if slot.fill and slot.name != "tip":
        _rect(slide, slot.box, _rgb(slot.fill, theme))

    number = int(slide_data.get("index", 0))
    min_size = max(8, min(slot.font_size, round(slot.font_size * 0.6)))
    spacing = slot.spacing or theme.line_spacing

    if slot.name == "tip" and kind == "text":
        _paint_tip(slide, slot, slide_data, theme, number)
        return

    if kind == "text":
        text = str(payload or "")
        if not text:
            return
        plain = strip_marks(text)
        fit = fit_text(
            plain,
            slot.w,
            slot.h,
            slot.font_size,
            slot.max_lines,
            bold=slot.bold,
            min_size=min_size,
            spacing=spacing,
            indent_in=slot.indent_in,
        )
        if fit.overflow:
            raise EngineError(
                "SLOT_OVERFLOW",
                f"“{slot.name}”放不下：需要 {fit.height_in:.2f}in，可用 {slot.h:.2f}in",
                slide=number,
                slot=slot.name,
                hint="删减文字，或把这一页拆成两页",
            )
        if fit.lines:
            _add_text(slide, slot, [_emphasised_lines(text, fit.lines)], theme,
                      fit.font_size, fit.pitch_pt, emphasis_color="accent")
        return

    if kind == "block":
        items = [str(item) for item in (payload or [])]
        if not items:
            return
        fit = fit_block(
            [strip_marks(item) for item in items],
            slot.w,
            slot.h,
            slot.font_size,
            slot.max_lines,
            bold=slot.bold,
            min_size=min_size,
            spacing=spacing,
            indent_in=slot.indent_in if slot.bullet else 0.0,
        )
        if fit.overflow:
            raise EngineError(
                "SLOT_OVERFLOW",
                f"“{slot.name}”放不下：需要 {fit.height_in:.2f}in，可用 {slot.h:.2f}in",
                slide=number,
                slot=slot.name,
                hint="减少要点数量，或把每条压到一行",
            )
        paragraphs = [
            _emphasised_lines(original, lines)
            for original, lines in zip(items, fit.lines)
        ]
        _add_text(slide, slot, paragraphs or [[("", False)]], theme,
                  fit.font_size, fit.pitch_pt, emphasis_color="accent")
        return

    if kind == "table":
        _paint_table(slide, slot.box, payload, slot, theme, number)
        return

    if kind == "chart":
        visual = payload or {}
        if visual.get("kind") in ("bar", "line", "pie"):
            _paint_chart(slide, slot.box, visual, theme)
        return


def _paint_text_spec(slide, spec: dict, theme: Theme, number: int, label: str) -> None:
    """通用文本块：供大纲自由元素与模板 decor.text 复用。"""
    box = Box(float(spec["x"]), float(spec["y"]), float(spec["w"]), float(spec["h"]))
    fill = spec.get("fill")
    if fill:
        radius = float(spec.get("radius") or 0.0)
        shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius > 0 else MSO_SHAPE.RECTANGLE
        _shape_box(slide, box, shape_type, _rgb(str(fill), theme), None, 1.0,
                   float(spec.get("fill_alpha", 1.0)),
                   radius=radius if radius > 0 else None)
    fit = element_text_fit(spec, theme)
    if fit.truncated or fit.overflow:
        raise EngineError(
            "SLOT_OVERFLOW" if label == "decor" else "ELEMENT_OVERFLOW",
            f"{label} 文字放不下：需要 {fit.height_in:.2f}in 或超过 "
            f"{spec.get('max_lines', 6)} 行，可用 {spec['h']:.2f}in",
            slide=number,
            slot=label,
            hint="放大文本框、删字、降低 font_size，或调大 max_lines",
        )
    inner_x, inner_y, inner_w, inner_h = element_inner_box(spec)
    slot = Slot(
        name="element",
        x=inner_x,
        y=inner_y,
        w=inner_w,
        h=inner_h,
        font_size=fit.font_size,
        max_lines=int(spec.get("max_lines") or 6),
        bold=bool(spec.get("bold")),
        bullet=bool(spec.get("bullet")),
        indent_in=float(spec.get("indent_in") or 0.0),
        align=str(spec.get("align") or "left"),
        anchor=str(spec.get("anchor") or "top"),
        color=str(spec.get("color") or "text"),
        font=str(spec.get("font") or "body"),
        spacing=element_spacing(spec, theme),
    )
    text = str(spec.get("text") or "")
    if fit.lines:
        _add_text(slide, slot, [_emphasised_lines(text, fit.lines)], theme,
                  fit.font_size, fit.pitch_pt, emphasis_color="accent")


def _paint_elements(slide, elements: list[dict], theme: Theme, base_dir: Path | None,
                    number: int) -> None:
    for index, element in enumerate(elements):
        kind = str(element.get("kind") or "")
        label = f"elements[{index}]"
        box = Box(float(element["x"]), float(element["y"]),
                  float(element["w"]), float(element["h"]))
        if kind == "text":
            _paint_text_spec(slide, element, theme, number, label)
        elif kind == "rect":
            radius = float(element.get("radius") or 0.0)
            shape_type = MSO_SHAPE.ROUNDED_RECTANGLE if radius > 0 else MSO_SHAPE.RECTANGLE
            line = element.get("line")
            _shape_box(
                slide, box, shape_type, _rgb(str(element["fill"]), theme),
                _rgb(str(line), theme) if line else None,
                float(element.get("line_width") or 1.0),
                float(element.get("fill_alpha", 1.0)),
                radius=radius if radius > 0 else None,
            )
        elif kind == "ellipse":
            line = element.get("line")
            _shape_box(
                slide, box, MSO_SHAPE.OVAL, _rgb(str(element["fill"]), theme),
                _rgb(str(line), theme) if line else None,
                float(element.get("line_width") or 1.0),
                float(element.get("fill_alpha", 1.0)),
            )
        elif kind == "line":
            _rect(slide, box, _rgb(str(element.get("color") or "divider"), theme))
        elif kind == "icon":
            chip = bool(element.get("chip", True))
            icons.paint_icon(
                slide,
                (box.x, box.y, box.w, box.h),
                str(element.get("name") or ""),
                _rgb(str(element.get("color") or ("bg" if chip else "primary")), theme),
                chip=chip,
                chip_shape=str(element.get("chip_shape") or "circle"),
                chip_color=_rgb(str(element.get("chip_color") or "primary"), theme),
            )
        elif kind == "image":
            path = resolve_image_path(str(element.get("path") or ""), base_dir)
            if not path.exists():
                raise EngineError(
                    "IMAGE_NOT_FOUND", f"找不到图片: {element.get('path')}",
                    slide=number, slot=label, hint="路径相对大纲文件所在目录",
                )
            try:
                _add_picture_fit(slide, path, box, str(element.get("fit") or "contain"))
            except EngineError as exc:
                raise EngineError(exc.code, exc.message, slide=number, slot=label,
                                  hint=exc.hint) from exc


def render(outline: dict, template: Template, base_dir: Path | None = None) -> bytes:
    prs = Presentation()
    prs.slide_width = Inches(PAGE_W)
    prs.slide_height = Inches(PAGE_H)
    blank = prs.slide_layouts[6]

    for slide_data in outline["slides"]:
        page_type = slide_data.get("type", "")
        layout = template.pages.get(page_type)
        if layout is None:
            raise EngineError(
                "UNSUPPORTED_PAGE_TYPE",
                f"模板 {template.meta.get('id')} 不支持 {page_type} 页",
                slide=slide_data.get("index"),
                hint=f"支持: {', '.join(template.page_types)}",
            )
        page = apply_slide_layout(layout, slide_data)
        slide = prs.slides.add_slide(blank)
        number = int(slide_data.get("index", 0))
        _paint_background(slide, page, template.theme, template, base_dir, number)
        _paint_decor(slide, page, template.theme, template, base_dir, number)
        visual = slide_data.get("visual") or {}
        has_image = visual.get("kind") == "image" and page.image_zone is not None
        if has_image:
            _paint_image(slide, page.image_zone, visual, template.theme,
                         base_dir, number)
        for slot in page.slots.values():
            shaped = (
                fit_image_slot(slot, page.image_zone)
                if has_image and slot.name == "points"
                else slot
            )
            _paint_slot(slide, slide_data, outline, shaped, template.theme)
        _paint_elements(slide, page.elements, template.theme, base_dir, number)
        _paint_page_number(slide, slide_data, page, template.theme)
        notes = slide_data.get("notes")
        if isinstance(notes, str) and notes.strip():
            slide.notes_slide.notes_text_frame.text = notes.strip()

    buffer = io.BytesIO()
    prs.save(buffer)
    return buffer.getvalue()