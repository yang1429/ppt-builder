from __future__ import annotations

from pathlib import Path

from .constants import PAGE_H, PAGE_W

# Slot names that every page type must provide. Decorations are exempt.
REQUIRED_SLOTS = {
    "cover": ("title",),
    "content": ("title", "points"),
    "data": ("title", "chart"),
    "summary": ("title", "points"),
    "compare": ("title", "left_points", "right_points"),
    "section": ("title",),
}


def display_source(source: str | None) -> str:
    source = (source or "").strip()
    if not source:
        return ""
    if source.startswith("来源"):
        return source
    return "来源：" + source


def display_meta(outline: dict) -> str:
    audience = (outline.get("audience") or "").strip()
    return f"听众：{audience}" if audience else ""


def display_kicker(slide: dict) -> str:
    kicker = (slide.get("kicker") or "").strip()
    return kicker or f"{int(slide.get('index', 1)):02d}"


def fit_source(source: str, box_w_in: float, size_pt: int, bold: bool = False) -> str:
    from .fit import fit_text

    text = display_source(source)
    if not text:
        return ""
    return fit_text(text, box_w_in, 0.4, size_pt, 1, bold=bold, min_size=8).lines[0]


def slot_payload(slot_name: str, slide: dict, outline: dict) -> tuple[str, object]:
    """Map a template slot to its content. Render and check share this mapping."""
    if slot_name == "title":
        return "text", slide.get("headline") or ""
    if slot_name == "sub":
        return "text", slide.get("sub") or ""
    if slot_name == "meta":
        return "text", display_meta(outline)
    if slot_name == "points":
        return "block", slide.get("points") or []
    if slot_name == "kicker":
        return "text", display_kicker(slide)
    if slot_name == "source":
        return "text", display_source(slide.get("source"))
    if slot_name in ("left_label", "right_label", "left_points", "right_points"):
        compare = slide.get("compare") or {}
        side = "left" if slot_name.startswith("left") else "right"
        block = compare.get(side) or {}
        if slot_name.endswith("_label"):
            return "text", block.get("label") or ""
        return "block", block.get("points") or []
    if slot_name == "chart":
        visual = slide.get("visual") or {"kind": "none"}
        if visual.get("kind") == "table":
            return "table", visual
        return "chart", visual
    return "none", None


def page_number_box(margin_in: float) -> tuple[float, float, float, float]:
    return (PAGE_W - margin_in - 1.0, PAGE_H - margin_in / 2 - 0.12, 1.0, 0.28)


def resolve_image_path(raw: str, base_dir: Path | None) -> Path:
    """相对路径按大纲文件所在目录解析；绝对路径原样返回。"""
    path = Path(str(raw).strip())
    if path.is_absolute():
        return path
    return (Path(base_dir) if base_dir else Path.cwd()) / path


def image_size(path: Path) -> tuple[int, int]:
    from PIL import Image

    with Image.open(path) as handle:
        return handle.size