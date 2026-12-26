from __future__ import annotations

import json
import os
from dataclasses import dataclass, field, replace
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


@dataclass(frozen=True)
class ImageZone:
    """content 页右侧的图区；有图时 points 槽位按 gap 自动收窄。"""

    x: float
    y: float
    w: float
    h: float
    caption_h: float = 0.32
    gap: float = 0.35
    points_font_size: int | None = None
    points_max_lines: int | None = None

    @property
    def box(self) -> "Box":
        return Box(self.x, self.y, self.w, self.h)

    @property
    def media_box(self) -> "Box":
        return Box(self.x, self.y, self.w, self.h - self.caption_h)


def fit_image_slot(slot: Slot, zone: ImageZone) -> Slot:
    """有配图时把 points 槽位收窄到图区左侧，并按图区声明的字号/行数排版。"""
    width = zone.x - zone.gap - slot.x
    return replace(
        slot,
        w=width,
        font_size=zone.points_font_size or slot.font_size,
        max_lines=zone.points_max_lines or slot.max_lines,
    )


@dataclass
class PageLayout:
    page_type: str
    slots: dict[str, Slot]
    decor: list[dict] = field(default_factory=list)
    bg: str | None = None
    image_zone: ImageZone | None = None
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


def template_search_dirs(templates_dir: Path | None = None) -> list[Path]:
    """开源版只扫内置 templates/；Pro 模板包由宿主用 PQ_TEMPLATE_DIRS 注入。

    PQ_TEMPLATE_DIRS 用 os.pathsep 分隔多个目录，前面的优先；同 id 出现在多处时，
    先命中的那一份生效。
    """
    if templates_dir is not None:
        return [templates_dir]
    dirs = [TEMPLATES_DIR]
    for part in os.environ.get("PQ_TEMPLATE_DIRS", "").split(os.pathsep):
        part = part.strip()
        if not part:
            continue
        extra = Path(part).expanduser()
        if not extra.is_dir():
            continue
        if extra.resolve() not in {item.resolve() for item in dirs}:
            dirs.append(extra)
    return dirs


def available_templates(templates_dir: Path | None = None) -> list[str]:
    names: set[str] = set()
    for folder in template_search_dirs(templates_dir):
        if not folder.exists():
            continue
        names.update(
            child.name
            for child in folder.iterdir()
            if child.is_dir() and (child / "meta.json").exists()
        )
    return sorted(names)


def find_template_path(template_id: str, templates_dir: Path | None = None) -> Path | None:
    for folder in template_search_dirs(templates_dir):
        path = folder / template_id
        if (path / "meta.json").exists():
            return path
    return None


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


def _image_zone_from_dict(raw: dict, page_type: str) -> ImageZone:
    try:
        zone = ImageZone(
            x=float(raw["x"]),
            y=float(raw["y"]),
            w=float(raw["w"]),
            h=float(raw["h"]),
            caption_h=float(raw.get("caption_h", 0.32)),
            gap=float(raw.get("gap", 0.35)),
            points_font_size=(
                int(raw["points_font_size"]) if raw.get("points_font_size") else None
            ),
            points_max_lines=(
                int(raw["points_max_lines"]) if raw.get("points_max_lines") else None
            ),
        )
    except (KeyError, TypeError, ValueError) as exc:
        raise EngineError(
            "TEMPLATE_INVALID",
            f"{page_type} 页 image_zone 非法: {raw!r}",
            hint="image_zone 必须包含 x/y/w/h",
        ) from exc

    if zone.w < 2.0 or zone.h < 1.5:
        raise EngineError("TEMPLATE_INVALID", f"{page_type} 页图区过小", slot="image_zone")
    if not 0.2 <= zone.caption_h <= zone.h - 1.0:
        raise EngineError(
            "TEMPLATE_INVALID",
            f"{page_type} 页图注高度 {zone.caption_h} 不合理",
            slot="image_zone",
            hint="caption_h 至少 0.2in，且要留够图片高度",
        )
    if zone.gap < 0.1:
        raise EngineError("TEMPLATE_INVALID", f"{page_type} 页图文间距过小", slot="image_zone")
    return zone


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
        if decor.get("kind") not in ("rect", "card"):
            raise EngineError(
                "TEMPLATE_INVALID",
                f"不支持的装饰元素: {decor.get('kind')!r}",
                hint="当前只支持 kind=rect / card",
            )
        for key in ("x", "y", "w", "h"):
            if key not in decor:
                raise EngineError("TEMPLATE_INVALID", f"装饰元素缺少 {key}")

    zone = layout.image_zone
    if zone is None:
        return
    if (
        zone.x < margin - GEOMETRY_TOL
        or zone.y < margin - GEOMETRY_TOL
        or zone.x + zone.w > PAGE_W - margin + GEOMETRY_TOL
        or zone.y + zone.h > PAGE_H - margin + GEOMETRY_TOL
    ):
        raise EngineError(
            "TEMPLATE_INVALID",
            f"{layout.page_type} 页图区越出安全区",
            slot="image_zone",
            hint=f"四周至少留 {margin}in",
        )
    points = layout.slots.get("points")
    if points is not None and zone.x - zone.gap - points.x < 3.0:
        raise EngineError(
            "TEMPLATE_INVALID",
            f"{layout.page_type} 页有图时正文只剩 {zone.x - zone.gap - points.x:.2f}in",
            slot="points",
            hint="把图区右移或缩小，正文至少保留 3in",
        )
    for slot in slots:
        if slot.name != "points" and _overlap(slot.box, zone.box):
            raise EngineError(
                "TEMPLATE_INVALID",
                f"图区与 slot {slot.name} 重叠",
                slot="image_zone",
                hint="调整 image_zone 或该 slot 的坐标",
            )


def load_template(
    template_id: str,
    templates_dir: Path | None = None,
) -> Template:
    path = find_template_path(template_id, templates_dir)
    if path is None:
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
            image_zone=(
                _image_zone_from_dict(raw["image_zone"], page_type)
                if isinstance(raw.get("image_zone"), dict)
                else None
            ),
            source_path=page_path,
        )
        check_template(layout, theme)
        pages[page_type] = layout

    return Template(meta=meta, theme=theme, pages=pages, path=path)