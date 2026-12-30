from __future__ import annotations

from pathlib import Path

from .constants import GEOMETRY_TOL, PAGE_H, PAGE_W
from .content import strip_marks
from .errors import EngineError
from .fit import FitResult, fit_text
from .icons import canonical_icon, icon_names
from .layout import check_image_file, color_token_ok

# 大纲 slide.layout.elements 支持的通用元素，以及模板 decor 复用的文本排版规则
ELEMENT_KINDS = ("text", "rect", "ellipse", "line", "icon", "image")
MAX_ELEMENTS = 40
ELEMENT_TEXT_MAX = 160
# 带底色块的 text 元素，文字会按该内边距内缩，避免贴边
ELEMENT_PAD_X = 0.12
ELEMENT_PAD_Y = 0.08
MIN_SIDE = 0.05
LINE_MIN_SIDE = 0.02


def _clean(value) -> str:
    return "" if value is None else str(value).strip()


def _num(raw, key: str, label: str, low: float, high: float) -> float:
    value = raw.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise EngineError("BAD_ELEMENT", f"{label} 的 {key} 必须是数字",
                          hint=f"{key} 取值范围 {low}–{high}（英寸）")
    number = float(value)
    if not (low - 1e-9 <= number <= high + 1e-9):
        raise EngineError("BAD_ELEMENT", f"{label} 的 {key}={number} 超出 {low}–{high}")
    return number


def _flag(raw, key: str, default: bool, label: str) -> bool:
    value = raw.get(key, default)
    if not isinstance(value, bool):
        raise EngineError("BAD_ELEMENT", f"{label} 的 {key} 必须是 true/false")
    return value


def _color(raw, key: str, colors: dict, default: str | None, label: str) -> str:
    value = _clean(raw.get(key)) or (default or "")
    if not value:
        raise EngineError("BAD_ELEMENT", f"{label} 缺少颜色 {key}",
                          hint="使用 #RRGGBB 或主题色名")
    if not color_token_ok(value, colors):
        raise EngineError("BAD_COLOR", f"{label} 的 {key} 颜色非法: {value}",
                          hint="使用 #RRGGBB 或主题色名，如 primary / accent / text")
    return value


def _enum(raw, key: str, allowed: tuple, default: str, label: str) -> str:
    value = _clean(raw.get(key)) or default
    if value not in allowed:
        raise EngineError("BAD_ELEMENT", f"{label} 的 {key} 非法: {value}",
                          hint=f"可选: {' / '.join(allowed)}")
    return value


def _geometry(raw: dict, kind: str, label: str) -> tuple[float, float, float, float]:
    x = _num(raw, "x", label, 0.0, PAGE_W)
    y = _num(raw, "y", label, 0.0, PAGE_H)
    w = _num(raw, "w", label, 0.0, PAGE_W)
    h = _num(raw, "h", label, 0.0, PAGE_H)
    min_side = LINE_MIN_SIDE if kind == "line" else MIN_SIDE
    if w < min_side or h < min_side:
        raise EngineError("BAD_ELEMENT", f"{label} 宽高过小（至少 {min_side}in）")
    if x + w > PAGE_W + GEOMETRY_TOL or y + h > PAGE_H + GEOMETRY_TOL:
        raise EngineError("BAD_ELEMENT", f"{label} 越出页面",
                          hint=f"x+w ≤ {PAGE_W}，y+h ≤ {PAGE_H}")
    return x, y, w, h


def normalize_element(raw, colors: dict, base_dir: Path | None) -> dict:
    """校验并归一化单个自由排版元素，返回补全默认值的字典。"""
    if not isinstance(raw, dict):
        raise EngineError("BAD_ELEMENT", "元素必须是对象",
                          hint="每个元素至少包含 kind / x / y / w / h")
    kind = _clean(raw.get("kind"))
    if kind not in ELEMENT_KINDS:
        raise EngineError("BAD_ELEMENT", f"不支持的元素类型: {kind or '(空)'}",
                          hint=f"可选: {' / '.join(ELEMENT_KINDS)}")
    label = f"元素({kind})"
    x, y, w, h = _geometry(raw, kind, label)
    base = {"kind": kind, "x": x, "y": y, "w": w, "h": h}

    if kind == "text":
        text = raw.get("text")
        if not isinstance(text, str) or not strip_marks(text).strip():
            raise EngineError("BAD_ELEMENT", "text 元素缺少 text",
                              hint="写成字符串，可用 **关键词** 强调")
        visible = strip_marks(text).strip()
        if len(visible) > ELEMENT_TEXT_MAX:
            raise EngineError("BAD_ELEMENT",
                              f"text 元素 {len(visible)} 字，超过 {ELEMENT_TEXT_MAX}",
                              hint="拆成多个 text 元素或精简文案")
        font_size = raw.get("font_size", 20)
        if isinstance(font_size, bool) or not isinstance(font_size, (int, float)) \
                or int(font_size) != font_size or not 8 <= int(font_size) <= 96:
            raise EngineError("BAD_ELEMENT", "text 元素 font_size 必须是 8–96 的整数")
        max_lines = raw.get("max_lines", 6)
        if isinstance(max_lines, bool) or not isinstance(max_lines, (int, float)) \
                or int(max_lines) != max_lines or not 1 <= int(max_lines) <= 12:
            raise EngineError("BAD_ELEMENT", "text 元素 max_lines 必须是 1–12 的整数")
        indent = raw.get("indent_in", 0.0)
        if isinstance(indent, bool) or not isinstance(indent, (int, float)) \
                or not 0 <= float(indent) < w / 2:
            raise EngineError("BAD_ELEMENT", "text 元素 indent_in 必须 ≥ 0 且小于半个宽度")
        spacing_raw = raw.get("line_spacing")
        spacing = None
        if spacing_raw is not None:
            if isinstance(spacing_raw, bool) or not isinstance(spacing_raw, (int, float)) \
                    or not 0.8 <= float(spacing_raw) <= 2.5:
                raise EngineError("BAD_ELEMENT", "text 元素 line_spacing 必须在 0.8–2.5 之间")
            spacing = float(spacing_raw)
        radius = _num(raw, "radius", label, 0.0, min(w, h) / 2) if "radius" in raw else 0.0
        fill_alpha = _num(raw, "fill_alpha", label, 0.0, 1.0) if "fill_alpha" in raw else 1.0
        font = _clean(raw.get("font")) or "body"
        if len(font) > 40:
            raise EngineError("BAD_ELEMENT", "text 元素 font 名称过长",
                              hint="写主题字体角色（title/body）或字体族名")
        fill = None
        if _clean(raw.get("fill")):
            fill = _color(raw, "fill", colors, None, label)
        base.update({
            "text": " ".join(text.split()),
            "font_size": int(font_size),
            "max_lines": int(max_lines),
            "bold": _flag(raw, "bold", False, label),
            "bullet": _flag(raw, "bullet", False, label),
            "indent_in": float(indent),
            "color": _color(raw, "color", colors, "text", label),
            "align": _enum(raw, "align", ("left", "center", "right"), "left", label),
            "anchor": _enum(raw, "anchor", ("top", "middle", "bottom"), "top", label),
            "font": font,
            "line_spacing": spacing,
            "fill": fill,
            "radius": radius,
            "fill_alpha": fill_alpha,
        })
        return base

    if kind == "rect":
        base.update({
            "fill": _color(raw, "fill", colors, None, label),
            "radius": _num(raw, "radius", label, 0.0, min(w, h) / 2) if "radius" in raw else 0.0,
            "line": _color(raw, "line", colors, None, label) if _clean(raw.get("line")) else None,
            "line_width": _num(raw, "line_width", label, 0.25, 8.0)
            if "line_width" in raw else 1.0,
            "fill_alpha": _num(raw, "fill_alpha", label, 0.0, 1.0)
            if "fill_alpha" in raw else 1.0,
        })
        return base

    if kind == "ellipse":
        base.update({
            "fill": _color(raw, "fill", colors, "primary", label),
            "line": _color(raw, "line", colors, None, label) if _clean(raw.get("line")) else None,
            "line_width": _num(raw, "line_width", label, 0.25, 8.0)
            if "line_width" in raw else 1.0,
            "fill_alpha": _num(raw, "fill_alpha", label, 0.0, 1.0)
            if "fill_alpha" in raw else 1.0,
        })
        return base

    if kind == "line":
        base.update({"color": _color(raw, "color", colors, "divider", label)})
        return base

    if kind == "icon":
        name_raw = _clean(raw.get("name"))
        canonical = canonical_icon(name_raw)
        if canonical is None:
            raise EngineError("BAD_ICON", f"未知图标: {name_raw or '(空)'}",
                              hint=f"可用图标: {', '.join(icon_names())}")
        chip = _flag(raw, "chip", True, label)
        chip_shape = _enum(raw, "chip_shape", ("circle", "round"), "circle", label)
        chip_color = _color(raw, "chip_color", colors, "primary", label)
        color = _color(raw, "color", colors, "bg" if chip else "primary", label)
        base.update({
            "name": canonical,
            "chip": chip,
            "chip_shape": chip_shape,
            "chip_color": chip_color,
            "color": color,
        })
        return base

    # kind == "image"
    raw_path = _clean(raw.get("path"))
    if not raw_path:
        raise EngineError("BAD_ELEMENT", "image 元素缺少 path",
                          hint="写成相对大纲文件的路径，如 images/illustration.png")
    check_image_file(raw_path, base_dir, slot="layout", label="元素图片")
    base.update({
        "path": raw_path,
        "fit": _enum(raw, "fit", ("contain", "cover", "stretch"), "contain", label),
    })
    return base


def resolve_font(token: str | None, theme, default_role: str = "body") -> str:
    """把主题角色名（title/body/...）或字体族名解析成实际字体名。"""
    key = token or default_role
    return theme.fonts.get(key, key)


def element_spacing(element: dict, theme) -> float:
    value = element.get("line_spacing")
    return float(value) if value else theme.line_spacing


def element_inner_box(element: dict) -> tuple[float, float, float, float]:
    """带底色块的文字按内边距内缩，返回文字实际可用的 (x, y, w, h)。"""
    x, y, w, h = element["x"], element["y"], element["w"], element["h"]
    if not element.get("fill"):
        return x, y, w, h
    return (
        x + ELEMENT_PAD_X,
        y + ELEMENT_PAD_Y,
        max(w - 2 * ELEMENT_PAD_X, 0.1),
        max(h - 2 * ELEMENT_PAD_Y, 0.1),
    )


def element_text_fit(element: dict, theme) -> FitResult:
    x, y, w, h = element_inner_box(element)
    font_size = int(element.get("font_size") or 20)
    return fit_text(
        strip_marks(element.get("text") or ""),
        w,
        h,
        font_size,
        int(element.get("max_lines") or 6),
        bold=bool(element.get("bold")),
        min_size=max(8, round(font_size * 0.6)),
        spacing=element_spacing(element, theme),
        indent_in=float(element.get("indent_in") or 0) if element.get("bullet") else 0.0,
    )
