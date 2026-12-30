from __future__ import annotations

from pptx.dml.color import RGBColor
from pptx.enum.shapes import MSO_SHAPE
from pptx.util import Inches, Pt

# 内置矢量小图标库：每个图标由若干原生自选图形拼成（0–1 归一化坐标），
# 输出的是可在 PowerPoint 里直接改色、缩放的矢量图形，不依赖外部图片或网络。

_SHAPES = {
    "rect": MSO_SHAPE.RECTANGLE,
    "round": MSO_SHAPE.ROUNDED_RECTANGLE,
    "oval": MSO_SHAPE.OVAL,
    "can": MSO_SHAPE.CAN,
    "gear": MSO_SHAPE.GEAR_6,
    "display": MSO_SHAPE.FLOWCHART_DISPLAY,
    "disk": MSO_SHAPE.FLOWCHART_MAGNETIC_DISK,
    "doc": MSO_SHAPE.FLOWCHART_DOCUMENT,
    "diamond": MSO_SHAPE.DIAMOND,
    "arrow": MSO_SHAPE.RIGHT_ARROW,
    "ring": MSO_SHAPE.DONUT,
    "star": MSO_SHAPE.STAR_5_POINT,
    "triangle": MSO_SHAPE.ISOSCELES_TRIANGLE,
    "cycle": MSO_SHAPE.CIRCULAR_ARROW,
    "parallelogram": MSO_SHAPE.PARALLELOGRAM,
}


def _L(shape: str, x: float, y: float, w: float, h: float, **extra) -> dict:
    """线框部件：只描边不填充。"""
    part = {"s": shape, "x": x, "y": y, "w": w, "h": h, "fill": 0, "line": 1}
    part.update(extra)
    return part


def _F(shape: str, x: float, y: float, w: float, h: float, **extra) -> dict:
    """实心部件：只填充不描边。"""
    part = {"s": shape, "x": x, "y": y, "w": w, "h": h, "fill": 1, "line": 0}
    part.update(extra)
    return part


_ICONS: dict[str, list[dict]] = {
    "database": [_L("can", 0.22, 0.12, 0.56, 0.76)],
    "document": [
        _L("round", 0.24, 0.10, 0.52, 0.80, adj=0.12),
        _F("rect", 0.35, 0.33, 0.30, 0.055),
        _F("rect", 0.35, 0.48, 0.30, 0.055),
        _F("rect", 0.35, 0.63, 0.22, 0.055),
    ],
    "gear": [_F("gear", 0.12, 0.12, 0.76, 0.76)],
    "monitor": [
        _L("display", 0.12, 0.16, 0.76, 0.50),
        _F("rect", 0.42, 0.66, 0.16, 0.13),
        _F("round", 0.28, 0.80, 0.44, 0.07, adj=0.5),
    ],
    "user": [
        _F("oval", 0.34, 0.10, 0.32, 0.32),
        _F("round", 0.20, 0.50, 0.60, 0.40, adj=0.5),
    ],
    "book": [
        _L("round", 0.10, 0.16, 0.38, 0.68, adj=0.12),
        _L("round", 0.52, 0.16, 0.38, 0.68, adj=0.12),
    ],
    "share": [
        _F("oval", 0.38, 0.06, 0.24, 0.24),
        _F("rect", 0.47, 0.28, 0.06, 0.30),
        _F("rect", 0.23, 0.55, 0.54, 0.06),
        _F("oval", 0.10, 0.62, 0.24, 0.24),
        _F("oval", 0.66, 0.62, 0.24, 0.24),
    ],
    "chart": [
        _F("round", 0.18, 0.56, 0.16, 0.28, adj=0.2),
        _F("round", 0.42, 0.40, 0.16, 0.44, adj=0.2),
        _F("round", 0.66, 0.20, 0.16, 0.64, adj=0.2),
        _F("rect", 0.12, 0.86, 0.76, 0.05),
    ],
    "target": [
        _L("oval", 0.10, 0.10, 0.80, 0.80),
        _L("oval", 0.28, 0.28, 0.44, 0.44),
        _F("oval", 0.42, 0.42, 0.16, 0.16),
    ],
    "lightbulb": [
        _F("oval", 0.27, 0.08, 0.46, 0.54),
        _F("round", 0.38, 0.66, 0.24, 0.07, adj=0.5),
        _F("round", 0.41, 0.78, 0.18, 0.06, adj=0.5),
    ],
    "clock": [
        _L("oval", 0.10, 0.10, 0.80, 0.80),
        _F("rect", 0.47, 0.24, 0.06, 0.28),
        _F("rect", 0.47, 0.49, 0.22, 0.06),
    ],
    "check": [
        _L("oval", 0.10, 0.10, 0.80, 0.80),
        {"s": "poly", "pts": [[0.28, 0.52], [0.44, 0.68], [0.73, 0.34]],
         "fill": 0, "line": 1},
    ],
    "list": [
        _F("oval", 0.14, 0.25, 0.10, 0.10),
        _F("oval", 0.14, 0.45, 0.10, 0.10),
        _F("oval", 0.14, 0.65, 0.10, 0.10),
        _F("round", 0.32, 0.27, 0.50, 0.06, adj=0.5),
        _F("round", 0.32, 0.47, 0.50, 0.06, adj=0.5),
        _F("round", 0.32, 0.67, 0.36, 0.06, adj=0.5),
    ],
    "flag": [
        _F("rect", 0.20, 0.10, 0.07, 0.80),
        _F("round", 0.27, 0.14, 0.50, 0.30, adj=0.18),
    ],
    "shield": [
        {"s": "poly", "close": 1,
         "pts": [[0.50, 0.06], [0.82, 0.18], [0.78, 0.56],
                 [0.50, 0.92], [0.22, 0.56], [0.18, 0.18]],
         "fill": 0, "line": 1},
    ],
    "star": [_F("star", 0.12, 0.10, 0.76, 0.76)],
    "cycle": [
        _F("ring", 0.16, 0.16, 0.68, 0.68),
        _F("triangle", 0.62, 0.02, 0.30, 0.30, rot=135),
    ],
    "table": [
        _L("round", 0.10, 0.14, 0.80, 0.72, adj=0.10),
        _F("rect", 0.11, 0.42, 0.78, 0.05),
        _F("rect", 0.47, 0.15, 0.05, 0.70),
    ],
    "pin": [
        _F("oval", 0.26, 0.08, 0.48, 0.48),
        _F("triangle", 0.36, 0.52, 0.28, 0.36, rot=180),
    ],
}

_ALIASES = {
    "db": "database",
    "doc": "document",
    "settings": "gear",
    "screen": "monitor",
    "person": "user",
    "user-group": "user",
    "network": "share",
    "idea": "lightbulb",
    "bulb": "lightbulb",
    "time": "clock",
    "done": "check",
    "safe": "shield",
    "security": "shield",
    "refresh": "cycle",
    "grid": "table",
    "location": "pin",
    "marker": "pin",
    "bar-chart": "chart",
}


def canonical_icon(name: str) -> str | None:
    raw = str(name or "").strip().lower()
    if raw in _ICONS:
        return raw
    return _ALIASES.get(raw)


def icon_exists(name: str) -> bool:
    return canonical_icon(name) is not None


def icon_names() -> list[str]:
    return sorted(_ICONS)


def _paint_part(slide, part: dict, inner_x: float, inner_y: float, inner_side: float,
                fg: RGBColor, stroke: float) -> None:
    fill_on = bool(part.get("fill"))
    line_on = bool(part.get("line"))
    shape_key = str(part.get("s") or "")

    if shape_key == "poly":
        pts = part.get("pts") or []
        if len(pts) < 2:
            return
        absolute = [
            (int(Inches(inner_x + float(px) * inner_side)),
             int(Inches(inner_y + float(py) * inner_side)))
            for px, py in pts
        ]
        builder = slide.shapes.build_freeform(absolute[0][0], absolute[0][1])
        builder.add_line_segments(absolute[1:], close=bool(part.get("close")))
        shape = builder.convert_to_shape()
    else:
        shape_type = _SHAPES.get(shape_key)
        if shape_type is None:
            return
        left = inner_x + float(part.get("x", 0)) * inner_side
        top = inner_y + float(part.get("y", 0)) * inner_side
        width = float(part.get("w", 0)) * inner_side
        height = float(part.get("h", 0)) * inner_side
        if width <= 0 or height <= 0:
            return
        shape = slide.shapes.add_shape(
            shape_type, Inches(left), Inches(top), Inches(width), Inches(height)
        )
        if "adj" in part:
            try:
                shape.adjustments[0] = float(part["adj"])
            except (IndexError, ValueError):
                pass

    shape.shadow.inherit = False
    if fill_on:
        shape.fill.solid()
        shape.fill.fore_color.rgb = fg
    else:
        shape.fill.background()

    if line_on:
        shape.line.color.rgb = fg
        shape.line.width = Pt(stroke)
    else:
        shape.line.fill.background()

    rotation = part.get("rot")
    if rotation:
        shape.rotation = float(rotation)


def paint_icon(slide, box, name: str, fg: RGBColor, chip: bool = True,
               chip_shape: str = "circle", chip_color: RGBColor | None = None) -> None:
    """在 box=(x,y,w,h)（英寸）里画图标；chip=True 时先画圆形/圆角底板。"""
    key = canonical_icon(name)
    if key is None:
        return
    x, y, w, h = box
    if chip:
        chip_type = MSO_SHAPE.OVAL if chip_shape == "circle" else MSO_SHAPE.ROUNDED_RECTANGLE
        chip_obj = slide.shapes.add_shape(
            chip_type, Inches(x), Inches(y), Inches(w), Inches(h)
        )
        if chip_shape != "circle":
            try:
                chip_obj.adjustments[0] = 0.22
            except (IndexError, ValueError):
                pass
        chip_obj.shadow.inherit = False
        chip_obj.line.fill.background()
        chip_obj.fill.solid()
        chip_obj.fill.fore_color.rgb = chip_color or fg

    side = min(w, h)
    inner_side = side * (0.54 if chip else 0.92)
    inner_x = x + (w - inner_side) / 2
    inner_y = y + (h - inner_side) / 2
    stroke = max(1.0, min(3.5, inner_side * 72 * 0.085))

    for part in _ICONS[key]:
        _paint_part(slide, part, inner_x, inner_y, inner_side, fg, stroke)
