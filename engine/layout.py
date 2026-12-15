from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from .constants import GEOMETRY_TOL, PAGE_H, PAGE_W, TEMPLATES_DIR
from .content import REQUIRED_SLOTS
from .errors import EngineError


@dataclass(frozen=True)
class Slot:
    name: str
    x: float
    y: float
    w: float
    h: float
    font_size: int = 18
    max_lines: int = 4
    bold: bool = False
    bullet: bool = False
    indent_in: float = 0.0
    align: str = "left"
    anchor: str = "top"
    color: str = "text"
    fill: str | None = None
    optional: bool = False

    @property
    def box(self) -> "Box":
        return Box(self.x, self.y, self.w, self.h)


@dataclass(frozen=True)
class Box:
    x: float
    y: float
    w: float
    h: float

    @property
    def right(self) -> float:
        return self.x + self.w

    @property
    def bottom(self) -> float:
        return self.y + self.h


@dataclass
class Theme:
    colors: dict[str, str]
    fonts: dict[str, str]
    margin_in: float
    line_spacing: float
    page_number: bool
    palette: list[str]

    @classmethod
    def from_dict(cls, data: dict) -> "Theme":
        colors = {str(k): str(v) for k, v in (data.get("colors") or {}).items()}
        for required in ("primary", "accent", "text", "muted", "bg"):
            colors.setdefault(required, "#000000")
        colors.setdefault("surface", "#F4F6F8")
        colors.setdefault("divider", "#DDE1E6")
        fonts = {str(k): str(v) for k, v in (data.get("fonts") or {}).items()}
        fonts.setdefault("title", "Microsoft YaHei")
        fonts.setdefault("body", fonts["title"])
        palette = [str(c) for c in (data.get("palette") or [])]
        if not palette:
            palette = [
                colors["primary"],
                colors["accent"],
                "#8FB0CC",
                "#E0C48A",
                colors["muted"],
            ]
        return cls(
            colors=colors,
            fonts=fonts,
            margin_in=float(data.get("margin_in", 0.6)),
            line_spacing=float(data.get("line_spacing", 1.4)),
            page_number=bool(data.get("page_number", True)),
            palette=palette,
        )


@dataclass
class PageLayout:
    page_type: str
    slots: dict[str, Slot]
    decor: list[dict] = field(default_factory=list)
    bg: str | None = None
    source_path: Path | None = None


@dataclass
class Template:
    meta: dict
    theme: Theme
    pages: dict[str, PageLayout]
    path: Path

    @property
    def page_types(self) -> list[str]:
        return list(self.meta.get("page_types") or [])


def available_templates(templates_dir: Path = TEMPLATES_DIR) -> list[str]:
    if not templates_dir.exists():
        return []
    return sorted(
        child.name
        for child in templates_dir.iterdir()
        if child.is_dir() and (child / "meta.json").exists()
    )


def _read_json(path: Path) -> dict:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise EngineError(
            "TEMPLATE_INVALID",
            f"模板文件缺失: {path.name}",
            hint="检查 templates/<id>/ 下的文件是否齐全",
        ) from exc
    except json.JSONDecodeError as exc:
        raise EngineError(
            "TEMPLATE_INVALID",
            f"模板 JSON 解析失败: {path.name} 第 {exc.lineno} 行",
            hint="修复模板 JSON 语法",
        ) from exc


def _slot_from_dict(raw: dict, page_type: str) -> Slot:
    try:
        name = str(raw["name"])
        slot = Slot(
            name=name,
            x=float(raw["x"]),
            y=float(raw["y"]),
            w=float(raw["w"]),
            h=float(raw["h"]),
            font_size=int(raw.get("font_size", 18)),
            max_lines=int(raw.get("max_lines", 4)),
            bold=bool(raw.get("bold", False)),
            bullet=bool(raw.get("bullet", False)),
            indent_in=float(raw.get("indent_in", 0.0)),
            align=str(raw.get("align", "left")),
            anchor=str(raw.get("anchor", "top")),
            color=str(raw.get("color", "text")),
            fill=(str(raw["fill"]) if raw.get("fill") else None),
            optional=bool(raw.get("optional", False)),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise EngineError(
            "TEMPLATE_INVALID",
            f"{page_type} 页存在非法 slot: {raw!r}",
            hint="slot 必须包含 name/x/y/w/h",
        ) from exc

    if slot.w <= 0 or slot.h <= 0:
        raise EngineError("TEMPLATE_INVALID", f"slot {name} 宽高必须为正", slot=name)
    if slot.font_size < 6:
        raise EngineError("TEMPLATE_INVALID", f"slot {name} 字号过小", slot=name)
    if slot.max_lines < 1:
        raise EngineError("TEMPLATE_INVALID", f"slot {name} max_lines 必须 >= 1", slot=name)
    if slot.indent_in >= slot.w / 2:
        raise EngineError("TEMPLATE_INVALID", f"slot {name} 缩进过大", slot=name)
    if slot.align not in ("left", "center", "right"):
        raise EngineError("TEMPLATE_INVALID", f"slot {name} align 非法", slot=name)
    if slot.anchor not in ("top", "middle", "bottom"):
        raise EngineError("TEMPLATE_INVALID", f"slot {name} anchor 非法", slot=name)
    return slot


def _overlap(a: Box, b: Box) -> bool:
    return not (
        a.right <= b.x + GEOMETRY_TOL
        or b.right <= a.x + GEOMETRY_TOL
        or a.bottom <= b.y + GEOMETRY_TOL
        or b.bottom <= a.y + GEOMETRY_TOL
    )


def check_template(layout: PageLayout, theme: Theme) -> None:
    margin = theme.margin_in
    slots = list(layout.slots.values())

    for required in REQUIRED_SLOTS.get(layout.page_type, ()):
        if required not in layout.slots:
            raise EngineError(
                "TEMPLATE_INVALID",
                f"{layout.page_type} 页缺少必需 slot: {required}",
                hint=f"在 {layout.source_path.name if layout.source_path else layout.page_type} 中补上",
            )

    for slot in slots:
        if slot.x < margin - GEOMETRY_TOL or slot.y < margin - GEOMETRY_TOL:
            raise EngineError(
                "TEMPLATE_INVALID",
                f"slot {slot.name} 越出安全区左上边界",
                slot=slot.name,
                hint=f"x/y 至少为 {margin}in",
            )
        if slot.x + slot.w > PAGE_W - margin + GEOMETRY_TOL:
            raise EngineError(
                "TEMPLATE_INVALID",
                f"slot {slot.name} 越出安全区右边界",
                slot=slot.name,
                hint=f"x+w 最多为 {PAGE_W - margin:.3f}in",
            )
        if slot.y + slot.h > PAGE_H - margin + GEOMETRY_TOL:
            raise EngineError(
                "TEMPLATE_INVALID",
                f"slot {slot.name} 越出安全区下边界",
                slot=slot.name,
                hint=f"y+h 最多为 {PAGE_H - margin:.3f}in",
            )

    for i, first in enumerate(slots):
        for second in slots[i + 1:]:
            if _overlap(first.box, second.box):
                raise EngineError(
                    "TEMPLATE_INVALID",
                    f"slot 重叠: {first.name} 与 {second.name}",
                    slot=first.name,
                    hint="调整坐标或尺寸，槽位之间不能相互覆盖",
                )

    for decor in layout.decor:
        if decor.get("kind") != "rect":
            raise EngineError(
                "TEMPLATE_INVALID",
                f"不支持的装饰元素: {decor.get('kind')!r}",
                hint="当前只支持 kind=rect",
            )
        for key in ("x", "y", "w", "h"):
            if key not in decor:
                raise EngineError("TEMPLATE_INVALID", f"装饰元素缺少 {key}")


def load_template(
    template_id: str,
    templates_dir: Path = TEMPLATES_DIR,
) -> Template:
    path = templates_dir / template_id
    if not path.is_dir():
        raise EngineError(
            "UNKNOWN_TEMPLATE",
            f"模板不存在: {template_id}",
            hint=f"可用模板: {', '.join(available_templates(templates_dir)) or '无'}",
        )

    meta = _read_json(path / "meta.json")
    theme = Theme.from_dict(_read_json(path / "theme.json"))
    page_types = [str(t) for t in (meta.get("page_types") or [])]
    if not page_types:
        raise EngineError("TEMPLATE_INVALID", f"模板 {template_id} 未声明 page_types")

    pages: dict[str, PageLayout] = {}
    for page_type in page_types:
        page_path = path / f"{page_type}.json"
        raw = _read_json(page_path)
        if raw.get("page_type") != page_type:
            raise EngineError(
                "TEMPLATE_INVALID",
                f"{page_path.name} 的 page_type 与文件名不一致",
            )
        slots: dict[str, Slot] = {}
        for raw_slot in raw.get("slots") or []:
            slot = _slot_from_dict(raw_slot, page_type)
            if slot.name in slots:
                raise EngineError(
                    "TEMPLATE_INVALID",
                    f"{page_type} 页 slot 重名: {slot.name}",
                )
            slots[slot.name] = slot
        layout = PageLayout(
            page_type=page_type,
            slots=slots,
            decor=[dict(item) for item in (raw.get("decor") or [])],
            bg=(str(raw["bg"]) if raw.get("bg") else None),
            source_path=page_path,
        )
        check_template(layout, theme)
        pages[page_type] = layout

    return Template(meta=meta, theme=theme, pages=pages, path=path)