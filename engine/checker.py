from __future__ import annotations

from .charts import fit_table
from .content import slot_payload, strip_marks
from .elements import element_text_fit
from .errors import EngineError
from .fit import fit_block, fit_text
from .layout import Slot, Template, apply_slide_layout, fit_image_slot

# tip 槽位在渲染时会内缩留出色条与边距，检查时按同一尺寸量。
TIP_INSET = 0.40


def _min_size(slot: Slot) -> int:
    return max(8, min(slot.font_size, round(slot.font_size * 0.6)))


def _issue(code: str, message: str, slide: int, slot: str | None, hint: str | None) -> dict:
    data = {"code": code, "message": message, "slide": slide}
    if slot:
        data["slot"] = slot
    if hint:
        data["hint"] = hint
    return data


def check_outline(outline: dict, template: Template) -> dict:
    """Simulate layout without writing a file. Fast path for the outline loop."""
    errors: list[dict] = []
    warnings: list[dict] = []

    for slide in outline.get("slides", []):
        number = int(slide.get("index", 0))
        layout = template.pages.get(slide.get("type", ""))
        if layout is None:
            continue
        page = apply_slide_layout(layout, slide)

        has_image = (slide.get("visual") or {}).get("kind") == "image"
        if has_image and page.image_zone is None:
            errors.append(_issue(
                "IMAGE_UNSUPPORTED",
                f"模板 {template.meta.get('id')} 的 {page.page_type} 页没有图区",
                number,
                "visual",
                "换一个支持配图的模板或页型",
            ))
            has_image = False

        for slot in page.slots.values():
            if has_image and slot.name == "points":
                slot = fit_image_slot(slot, page.image_zone)
            spacing = slot.spacing or template.theme.line_spacing
            kind, payload = slot_payload(slot.name, slide, outline)
            if kind == "none":
                continue

            if kind == "text":
                text = str(payload or "")
                if not text:
                    continue
                if slot.name == "tip":
                    fit = fit_text(
                        strip_marks(text),
                        max(slot.w - TIP_INSET, 0.5),
                        max(slot.h - 0.08, 0.2),
                        slot.font_size,
                        1,
                        min_size=max(8, slot.font_size - 4),
                        spacing=spacing,
                    )
                    if fit.overflow:
                        errors.append(_issue(
                            "SLOT_OVERFLOW",
                            f"提示框放不下：需要 {fit.height_in:.2f}in，可用 {slot.h:.2f}in",
                            number,
                            "tip",
                            "把提示压到一行，或改到备注里",
                        ))
                    continue
                fit = fit_text(
                    strip_marks(text),
                    slot.w,
                    slot.h,
                    slot.font_size,
                    slot.max_lines,
                    bold=slot.bold,
                    min_size=_min_size(slot),
                    spacing=spacing,
                    indent_in=slot.indent_in,
                )
                if fit.overflow:
                    errors.append(_issue(
                        "SLOT_OVERFLOW",
                        f"“{slot.name}”放不下：需要 {fit.height_in:.2f}in，可用 {slot.h:.2f}in",
                        number,
                        slot.name,
                        "删减文字，或把这一页拆成两页",
                    ))
                elif fit.truncated and slot.name == "title":
                    errors.append(_issue(
                        "TITLE_TRUNCATED",
                        f"标题超过 {slot.max_lines} 行，会被截断",
                        number,
                        slot.name,
                        f"压缩到约 {slot.max_lines * 12} 字以内，或拆页",
                    ))
                elif fit.truncated:
                    warnings.append(_issue(
                        "SLOT_TRUNCATED",
                        f"“{slot.name}”过长，会以省略号结尾",
                        number,
                        slot.name,
                        "自动降字号后仍放不下，建议再删几个字",
                    ))

            elif kind == "block":
                items = [strip_marks(str(item)) for item in (payload or [])]
                if not items:
                    continue
                fit = fit_block(
                    items,
                    slot.w,
                    slot.h,
                    slot.font_size,
                    slot.max_lines,
                    bold=slot.bold,
                    min_size=_min_size(slot),
                    spacing=spacing,
                    indent_in=slot.indent_in if slot.bullet else 0.0,
                )
                if fit.overflow:
                    errors.append(_issue(
                        "SLOT_OVERFLOW",
                        f"“{slot.name}”放不下：需要 {fit.height_in:.2f}in，可用 {slot.h:.2f}in",
                        number,
                        slot.name,
                        "减少要点数量，或把每条压到一行",
                    ))
                elif fit.dropped:
                    errors.append(_issue(
                        "CONTENT_DROPPED",
                        f"“{slot.name}”有 {fit.dropped} 条要点放不下",
                        number,
                        slot.name,
                        "删掉或合并后面的要点；不要留下半条内容",
                    ))
                elif fit.truncated:
                    warnings.append(_issue(
                        "SLOT_TRUNCATED",
                        f"“{slot.name}”最后一条会被省略号截断",
                        number,
                        slot.name,
                        "缩短最后一条要点",
                    ))

            elif kind == "table":
                header = payload.get("header") or []
                rows = payload.get("rows") or []
                plan = fit_table(
                    header,
                    rows,
                    slot.w,
                    slot.h,
                    spacing=spacing,
                )
                if plan.overflow:
                    errors.append(_issue(
                        "TABLE_OVERFLOW",
                        f"表格放不下：需要 {plan.total_height:.2f}in，可用 {slot.h:.2f}in",
                        number,
                        slot.name,
                        "减少行数，或缩短单元格文字",
                    ))
                elif plan.truncated:
                    warnings.append(_issue(
                        "TABLE_TRUNCATED",
                        "表格有单元格被省略号截断",
                        number,
                        slot.name,
                        "把单元格压到两行以内",
                    ))

        for index, element in enumerate(page.elements):
            if element.get("kind") != "text":
                continue
            fit = element_text_fit(element, template.theme)
            if fit.overflow or fit.truncated:
                errors.append(_issue(
                    "ELEMENT_OVERFLOW",
                    f"文本元素放不下：需要 {fit.height_in:.2f}in 或超过 "
                    f"{element.get('max_lines')} 行，可用 {element.get('h'):.2f}in",
                    number,
                    f"elements[{index}]",
                    "放大文本框、删字、降低 font_size，或调大 max_lines",
                ))

    return {"errors": errors, "warnings": warnings}


def raise_on_errors(report: dict) -> None:
    errors = report.get("errors") or []
    if not errors:
        return
    first = errors[0]
    raise EngineError(
        first.get("code", "LAYOUT_ERROR"),
        first.get("message", "版式检查失败"),
        slide=first.get("slide"),
        slot=first.get("slot"),
        hint=first.get("hint"),
    )