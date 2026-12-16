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

from .charts import choose_chart, fit_table
from .constants import PAGE_H, PAGE_W
from .content import image_size, page_number_box, resolve_image_path, slot_payload
from .errors import EngineError
from .fit import fit_block, fit_text
from .layout import Box, ImageZone, PageLayout, Slot, Template, Theme, fit_image_slot

_ALIGN = {"left": PP_ALIGN.LEFT, "center": PP_ALIGN.CENTER, "right": PP_ALIGN.RIGHT}
_ANCHOR = {"top": MSO_ANCHOR.TOP, "middle": MSO_ANCHOR.MIDDLE, "bottom": MSO_ANCHOR.BOTTOM}
_NUMERIC = re.compile(r"^-?\d+(\.\d+)?%?$")


def _rgb(value: str, theme: Theme) -> RGBColor:
    raw = theme.colors.get(value, value).lstrip("#")
    return RGBColor.from_string(raw.upper())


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


def _add_text(
    slide,
    slot: Slot,
    paragraphs: list[list[str]],
    theme: Theme,
    size: int,
    pitch: int,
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
    font_name = theme.fonts["title"] if title_slot else theme.fonts["body"]
    color = _rgb(slot.color, theme)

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
            run = paragraph.add_run()
            run.text = line
            _run(run, font_name, size, slot.bold, color)


def _paint_background(slide, layout: PageLayout, theme: Theme) -> None:
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = _rgb(layout.bg or "bg", theme)


def _paint_decor(slide, layout: PageLayout, theme: Theme) -> None:
    for item in layout.decor:
        box = Box(float(item["x"]), float(item["y"]), float(item["w"]), float(item["h"]))
        _rect(slide, box, _rgb(str(item.get("color", "divider")), theme))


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
    frame = slide.shapes.add_table(
        count,
        cols,
        Inches(box.x),
        Inches(box.y),
        Inches(box.w),
        Inches(min(box.h, plan.total_height)),
    )
    table = frame.table
    table.first_row = True
    table.horz_banding = False

    for index, width in enumerate(plan.col_widths):
        table.columns[index].width = Inches(width)
    for index, height in enumerate(plan.row_heights):
        table.rows[index].height = Inches(height)

    font_name = theme.fonts["body"]
    for row_index, row in enumerate([header] + rows):
        for col_index, cell in enumerate(row):
            cell_obj = table.cell(row_index, col_index)
            cell_obj.margin_left = Inches(0.08)
            cell_obj.margin_right = Inches(0.08)
            cell_obj.margin_top = Inches(0.03)
            cell_obj.margin_bottom = Inches(0.03)
            cell_obj.vertical_anchor = MSO_ANCHOR.MIDDLE
            cell_obj.fill.solid()
            if row_index == 0:
                cell_obj.fill.fore_color.rgb = _rgb("primary", theme)
            elif row_index % 2 == 1:
                cell_obj.fill.fore_color.rgb = _rgb("surface", theme)
            else:
                cell_obj.fill.fore_color.rgb = _rgb("bg", theme)

            frame_text = cell_obj.text_frame
            frame_text.word_wrap = True
            paragraph = frame_text.paragraphs[0]
            paragraph.line_spacing = Pt(plan.pitch_pt)
            paragraph.space_before = Pt(0)
            paragraph.space_after = Pt(0)
            numeric = row_index > 0 and _is_numeric(cell)
            paragraph.alignment = PP_ALIGN.RIGHT if numeric else PP_ALIGN.LEFT

            color = _rgb("bg" if row_index == 0 else "text", theme)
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


def _paint_page_number(slide, slide_data: dict, layout: PageLayout, theme: Theme) -> None:
    if not theme.page_number or slide_data.get("type") in ("cover", "section"):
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

    if slot.fill:
        _rect(slide, slot.box, _rgb(slot.fill, theme))

    number = int(slide_data.get("index", 0))
    min_size = max(8, min(slot.font_size, round(slot.font_size * 0.6)))

    if kind == "text":
        text = str(payload or "")
        if not text:
            return
        fit = fit_text(
            text,
            slot.w,
            slot.h,
            slot.font_size,
            slot.max_lines,
            bold=slot.bold,
            min_size=min_size,
            spacing=theme.line_spacing,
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
            _add_text(slide, slot, [fit.lines], theme, fit.font_size, fit.pitch_pt)
        return

    if kind == "block":
        items = [str(item) for item in (payload or [])]
        if not items:
            return
        fit = fit_block(
            items,
            slot.w,
            slot.h,
            slot.font_size,
            slot.max_lines,
            bold=slot.bold,
            min_size=min_size,
            spacing=theme.line_spacing,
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
        _add_text(slide, slot, fit.lines or [[""]], theme, fit.font_size, fit.pitch_pt)
        return

    if kind == "table":
        _paint_table(slide, slot.box, payload, slot, theme, number)
        return

    if kind == "chart":
        visual = payload or {}
        if visual.get("kind") in ("bar", "line", "pie"):
            _paint_chart(slide, slot.box, visual, theme)
        return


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
        slide = prs.slides.add_slide(blank)
        _paint_background(slide, layout, template.theme)
        _paint_decor(slide, layout, template.theme)
        visual = slide_data.get("visual") or {}
        has_image = visual.get("kind") == "image" and layout.image_zone is not None
        if has_image:
            _paint_image(slide, layout.image_zone, visual, template.theme,
                         base_dir, int(slide_data.get("index", 0)))
        for slot in layout.slots.values():
            shaped = (
                fit_image_slot(slot, layout.image_zone)
                if has_image and slot.name == "points"
                else slot
            )
            _paint_slot(slide, slide_data, outline, shaped, template.theme)
        _paint_page_number(slide, slide_data, layout, template.theme)
        notes = slide_data.get("notes")
        if isinstance(notes, str) and notes.strip():
            slide.notes_slide.notes_text_frame.text = notes.strip()

    buffer = io.BytesIO()
    prs.save(buffer)
    return buffer.getvalue()