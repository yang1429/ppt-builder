from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass, field, replace
from pathlib import Path

from .constants import GEOMETRY_TOL, IMAGE_EXTENSIONS, PAGE_H, PAGE_W, TEMPLATES_DIR
from .content import REQUIRED_SLOTS, image_size
from .errors import EngineError
from .icons import icon_exists, icon_names

HEX_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")

# 大纲 slide.layout.slots 允许覆盖的槽位字段
SLOT_OVERRIDE_FIELDS = (
    "x", "y", "w", "h", "font_size", "max_lines", "bold", "bullet",
    "indent_in", "align", "anchor", "color", "fill", "font", "spacing",
)

# 模板 decor / 大纲 elements 共用的装饰元素类型
DECOR_KINDS = ("rect", "card", "ellipse", "image", "icon", "text")


def color_token_ok(value, colors: dict) -> bool:
    """颜色只接受 #RRGGBB 或主题色名。"""
    text = str(value or "")
    return bool(HEX_COLOR.match(text)) or text in colors


def resolve_color_hex(value, colors: dict) -> str:
    """把颜色 token 解析成不带 # 的大写十六进制（用于渐变 XML）。"""
    text = str(value or "")
    if HEX_COLOR.match(text):
        return text[1:].upper()
    raw = colors.get(text)
    if raw and HEX_COLOR.match(str(raw)):
        return str(raw)[1:].upper()
    raise EngineError("BAD_COLOR", f"颜色非法: {text or '(空)'}",
                      hint="使用 #RRGGBB 或主题色名，如 primary / text / bg")


def parse_bg(raw, colors: dict) -> dict | None:
    """把页面背景归一化成 solid / gradient / image 三种结构。

    - "primary" 或 "#FFFFFF"：纯色
    - {"gradient": {"colors": ["#...", "#..."], "angle": 90}}：线性渐变
    - {"image": "images/bg.png", "overlay": {"color": "#FFFFFF", "alpha": 0.6}}：背景图
    """
    if raw in (None, ""):
        return None
    if isinstance(raw, str):
        if not color_token_ok(raw, colors):
            raise EngineError("BAD_COLOR", f"背景色非法: {raw}",
                              hint="使用 #RRGGBB 或主题色名")
        return {"kind": "solid", "color": raw}
    if not isinstance(raw, dict):
        raise EngineError("BAD_BG", "bg 必须是颜色字符串或对象",
                          hint="纯色用字符串；渐变用 {gradient:{colors,angle}}；背景图用 {image,overlay}")
    if "gradient" in raw:
        spec = raw.get("gradient")
        if not isinstance(spec, dict):
            raise EngineError("BAD_BG", "bg.gradient 必须是对象",
                              hint="写成 {gradient: {colors: [#.., #..], angle: 90}}")
        colors_raw = spec.get("colors")
        if not isinstance(colors_raw, list) or not (2 <= len(colors_raw) <= 4):
            raise EngineError("BAD_BG", "bg.gradient.colors 必须是 2–4 个颜色",
                              hint="如 [\"#EAF2FB\", \"#FFFFFF\"]")
        for item in colors_raw:
            if not color_token_ok(item, colors):
                raise EngineError("BAD_COLOR", f"渐变色非法: {item}",
                                  hint="使用 #RRGGBB 或主题色名")
        try:
            angle = float(spec.get("angle", 90))
        except (TypeError, ValueError) as exc:
            raise EngineError("BAD_BG", "bg.gradient.angle 必须是数字",
                              hint="0=从左到右，90=从上到下") from exc
        if not 0 <= angle <= 360:
            raise EngineError("BAD_BG", "bg.gradient.angle 超出 0–360",
                              hint="0=从左到右，90=从上到下")
        return {"kind": "gradient", "colors": [str(c) for c in colors_raw], "angle": angle}
    if "image" in raw:
        image = str(raw.get("image") or "").strip()
        if not image:
            raise EngineError("BAD_BG", "bg.image 不能为空",
                              hint="写成相对大纲文件的图片路径，如 images/bg.png")
        overlay_raw = raw.get("overlay")
        overlay = None
        if overlay_raw is not None:
            if not isinstance(overlay_raw, dict):
                raise EngineError("BAD_BG", "bg.overlay 必须是对象",
                                  hint="写成 {color: \"#FFFFFF\", alpha: 0.6}")
            color = str(overlay_raw.get("color") or "#FFFFFF")
            if not color_token_ok(color, colors):
                raise EngineError("BAD_COLOR", f"bg.overlay.color 非法: {color}",
                                  hint="使用 #RRGGBB 或主题色名")
            try:
                alpha = float(overlay_raw.get("alpha", 0.6))
            except (TypeError, ValueError) as exc:
                raise EngineError("BAD_BG", "bg.overlay.alpha 必须是 0–1 的数字") from exc
            if not 0 <= alpha <= 1:
                raise EngineError("BAD_BG", "bg.overlay.alpha 必须在 0–1 之间")
            overlay = {"color": color, "alpha": alpha}
        return {"kind": "image", "image": image, "overlay": overlay}
    raise EngineError("BAD_BG", "bg 对象缺少 gradient 或 image",
                      hint="纯色用字符串；渐变用 gradient；背景图用 image")


def check_image_file(raw: str, base_dir: Path | None, slot: str = "visual",
                     label: str = "图片") -> Path:
    """校验图片路径、格式与可解码性，返回绝对路径。"""
    path = Path(str(raw).strip())
    if not path.is_absolute():
        path = (Path(base_dir) if base_dir else Path.cwd()) / path
    if path.suffix.lower() not in IMAGE_EXTENSIONS:
        raise EngineError("BAD_IMAGE", f"不支持的{label}格式: {path.suffix or '(无后缀)'}",
                          slot=slot, hint="使用 .png / .jpg / .jpeg")
    if not path.exists():
        raise EngineError("IMAGE_NOT_FOUND", f"找不到{label}: {raw}",
                          slot=slot, hint="路径相对大纲文件（或模板目录）解析，先确认文件存在")
    try:
        image_size(path)
    except Exception as exc:  # noqa: BLE001 - 解码失败统一转成引擎错误
        raise EngineError("BAD_IMAGE", f"{label}无法读取: {raw}",
                          slot=slot, hint="换一张能正常打开的 PNG/JPEG") from exc
    return path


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
    font: str | None = None
    spacing: float | None = None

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
    bg: dict | None = None
    image_zone: ImageZone | None = None
    source_path: Path | None = None
    elements: list[dict] = field(default_factory=list)
    page_number: bool = True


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
            font=(str(raw["font"]) if raw.get("font") else None),
            spacing=(float(raw["spacing"]) if raw.get("spacing") is not None else None),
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
    if slot.spacing is not None and not 0.8 <= slot.spacing <= 2.5:
        raise EngineError("TEMPLATE_INVALID", f"slot {name} spacing 超出 0.8–2.5", slot=name)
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


def boxes_overlap(a: Box, b: Box) -> bool:
    return not (
        a.right <= b.x + GEOMETRY_TOL
        or b.right <= a.x + GEOMETRY_TOL
        or a.bottom <= b.y + GEOMETRY_TOL
        or b.bottom <= a.y + GEOMETRY_TOL
    )


_overlap = boxes_overlap


def _decor_number(item: dict, key: str, kind: str) -> float:
    try:
        return float(item[key])
    except (KeyError, TypeError, ValueError) as exc:
        raise EngineError(
            "TEMPLATE_INVALID",
            f"decor({kind}) 的 {key} 缺失或不是数字",
            hint="装饰元素必须包含数字 x/y/w/h",
        ) from exc


def _decor_color(item: dict, key: str, theme: Theme, required: bool = True) -> None:
    raw = item.get(key)
    if raw in (None, ""):
        if required:
            raise EngineError("TEMPLATE_INVALID", f"decor 缺少颜色 {key}")
        return
    if not color_token_ok(raw, theme.colors):
        raise EngineError(
            "TEMPLATE_INVALID",
            f"decor 颜色非法: {key}={raw!r}",
            hint="使用 #RRGGBB 或 theme.json 里的颜色名",
        )


def _check_decor(layout: PageLayout, theme: Theme) -> None:
    base_dir = layout.source_path.parent if layout.source_path else None
    for item in layout.decor:
        if not isinstance(item, dict):
            raise EngineError("TEMPLATE_INVALID", "decor 条目必须是对象")
        kind = str(item.get("kind") or "")
        if kind not in DECOR_KINDS:
            raise EngineError(
                "TEMPLATE_INVALID",
                f"不支持的装饰元素: {kind!r}",
                hint=f"支持 kind={' / '.join(DECOR_KINDS)}",
            )
        x, y, w, h = (_decor_number(item, key, kind) for key in ("x", "y", "w", "h"))
        if w <= 0 or h <= 0:
            raise EngineError("TEMPLATE_INVALID", f"decor({kind}) 宽高必须为正")
        if kind == "rect":
            _decor_color(item, "color", theme)
        elif kind == "card":
            _decor_color(item, "color", theme)
            _decor_color(item, "line", theme, required=False)
        elif kind == "ellipse":
            _decor_color(item, "color", theme)
            _decor_color(item, "line", theme, required=False)
        elif kind == "text":
            if not str(item.get("text") or "").strip():
                raise EngineError("TEMPLATE_INVALID", "decor(text) 缺少 text")
            _decor_color(item, "color", theme)
        elif kind == "icon":
            name = str(item.get("name") or "")
            if not icon_exists(name):
                raise EngineError(
                    "TEMPLATE_INVALID",
                    f"decor(icon) 未知图标: {name or '(空)'}",
                    hint=f"可用图标: {', '.join(icon_names())}",
                )
            _decor_color(item, "color", theme, required=False)
            _decor_color(item, "chip_color", theme, required=False)
        elif kind == "image":
            try:
                check_image_file(str(item.get("path") or ""), base_dir,
                                 slot="decor", label="装饰图片")
            except EngineError as exc:
                raise EngineError("TEMPLATE_INVALID", exc.message, hint=exc.hint) from exc
            fit = str(item.get("fit") or "contain")
            if fit not in ("contain", "cover", "stretch"):
                raise EngineError("TEMPLATE_INVALID", f"decor(image) fit 非法: {fit}")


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

    _check_decor(layout, theme)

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
            bg=None,
            image_zone=(
                _image_zone_from_dict(raw["image_zone"], page_type)
                if isinstance(raw.get("image_zone"), dict)
                else None
            ),
            source_path=page_path,
        )
        try:
            layout.bg = parse_bg(raw.get("bg"), theme.colors)
            if layout.bg and layout.bg["kind"] == "image":
                check_image_file(layout.bg["image"], path, slot="bg", label="背景图")
        except EngineError as exc:
            raise EngineError("TEMPLATE_INVALID", f"{page_path.name}: {exc.message}",
                              hint=exc.hint) from exc
        check_template(layout, theme)
        pages[page_type] = layout

    return Template(meta=meta, theme=theme, pages=pages, path=path)


def apply_slide_layout(layout: PageLayout, slide: dict) -> PageLayout:
    """把大纲 slide.layout 的隐藏/槽位覆盖/自由元素合并到模板页版式上。"""
    override = slide.get("layout")
    if not isinstance(override, dict):
        return layout
    hide = override.get("hide")
    if hide is True:
        hidden = set(layout.slots)
    elif isinstance(hide, (list, tuple)):
        hidden = {str(name) for name in hide}
    else:
        hidden = set()
    patches = override.get("slots") if isinstance(override.get("slots"), dict) else {}
    slots: dict[str, Slot] = {}
    for name, slot in layout.slots.items():
        if name in hidden:
            continue
        patch = patches.get(name)
        if isinstance(patch, dict):
            fields = {k: v for k, v in patch.items() if k in SLOT_OVERRIDE_FIELDS and v is not None}
            if fields:
                slot = replace(slot, **fields)
        slots[name] = slot
    elements = override.get("elements")
    decor = [] if override.get("decor") is False else list(layout.decor)
    return PageLayout(
        page_type=layout.page_type,
        slots=slots,
        decor=decor,
        bg=override.get("bg") if override.get("bg") is not None else layout.bg,
        image_zone=layout.image_zone,
        source_path=layout.source_path,
        elements=list(elements) if isinstance(elements, list) else [],
        page_number=override.get("page_number") is not False,
    )