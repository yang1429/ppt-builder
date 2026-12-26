from __future__ import annotations

from datetime import date
from pathlib import Path

from .constants import PAGE_H, PAGE_W

MARK = "**"


def strip_marks(text: str) -> str:
    """去掉强调标记，用于测量与换行；渲染时再按区间还原。"""
    return str(text or "").replace(MARK, "")


def mark_ranges(text: str) -> tuple[str, list[tuple[int, int]]]:
    """把 **…** 包住的片段解析成区间，返回（去标记文本，强调区间）。

    未闭合的单个 ** 按普通标记删除，不产生强调区间。
    """
    raw = str(text or "")
    plain: list[str] = []
    ranges: list[tuple[int, int]] = []
    start: int | None = None
    index = 0
    while index < len(raw):
        if raw.startswith(MARK, index):
            if start is None:
                start = len(plain)
            else:
                if len(plain) > start:
                    ranges.append((start, len(plain)))
                start = None
            index += len(MARK)
            continue
        plain.append(raw[index])
        index += 1
    return "".join(plain), ranges


def tip_content(slide: dict) -> tuple[str, str]:
    """提示框：支持字符串或 {kind, text} 两种写法，返回（类型，正文）。"""
    tip = slide.get("tip")
    if isinstance(tip, dict):
        text = str(tip.get("text") or "").strip()
        kind = str(tip.get("kind") or "exam").strip().lower()
        return (kind or "exam"), text
    return "exam", str(tip or "").strip()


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


def display_date(raw) -> str:
    """显式给的日期原样使用，缺省取当天，统一成 2026年12月16日 这种写法。"""
    text = str(raw or "").strip()
    if text:
        return text
    today = date.today()
    return f"{today.year}年{today.month}月{today.day}日"


def display_meta(outline: dict) -> str:
    """封面底行：听众 → 讲解人 → 时间，三段依次排列，缺省也至少保留时间。"""
    parts = []
    audience = (outline.get("audience") or "").strip()
    if audience:
        parts.append(f"听众：{audience}")
    presenter = (outline.get("presenter") or "").strip()
    if presenter:
        parts.append(f"讲解人：{presenter}")
    parts.append(f"时间：{display_date(outline.get('date'))}")
    return " · ".join(parts)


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
    if slot_name == "tag":
        return "text", str(slide.get("tag") or "").strip()
    if slot_name == "tip":
        return "text", tip_content(slide)[1]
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