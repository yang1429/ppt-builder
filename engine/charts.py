from __future__ import annotations

from dataclasses import dataclass

from .constants import SAFE_RATIO
from .fit import _truncate, line_pitch_pt, wrap
from .measure import text_width_in

CELL_MARGIN_IN = 0.18
MAX_CELL_LINES = 2


@dataclass(frozen=True)
class TablePlan:
    font_size: int
    pitch_pt: int
    col_widths: list[float]
    row_heights: list[float]
    cell_lines: list[list[list[str]]]
    truncated: bool
    overflow: bool

    @property
    def total_height(self) -> float:
        return sum(self.row_heights)


def choose_chart(kind: str, n_points: int) -> str:
    if kind == "table":
        return "table"
    if kind == "pie":
        return "pie"
    if kind == "line":
        return "line"
    if n_points <= 6:
        return "bar"
    return "bar_horizontal"


def _column_widths(header: list, rows: list[list], size: int) -> list[float]:
    widths = [0.6] * len(header)
    for row_index, row in enumerate([header] + rows):
        bold = row_index == 0
        for col_index, cell in enumerate(row):
            needed = text_width_in(str(cell), size, bold) + CELL_MARGIN_IN
            widths[col_index] = max(widths[col_index], needed)
    return widths


def _scale_widths(widths: list[float], box_w: float) -> list[float]:
    total = sum(widths)
    if total <= 0:
        return [box_w / len(widths)] * len(widths)
    factor = box_w / total
    return [w * factor for w in widths]


def _build_plan(
    header: list,
    rows: list[list],
    box_w: float,
    box_h: float,
    size: int,
    spacing: float,
    allow_truncate: bool,
) -> TablePlan | None:
    pitch = line_pitch_pt(size, spacing)
    col_widths = _scale_widths(_column_widths(header, rows, size), box_w)

    cell_lines: list[list[list[str]]] = []
    row_heights: list[float] = []
    truncated = False
    overflow = False

    for row_index, row in enumerate([header] + rows):
        bold = row_index == 0
        lines_row: list[list[str]] = []
        max_lines = 1
        for col_index, cell in enumerate(row):
            usable = max(col_widths[col_index] - CELL_MARGIN_IN, 0.2)
            lines = wrap(str(cell), usable, size, bold)
            if len(lines) > MAX_CELL_LINES:
                if not allow_truncate:
                    return None
                lines = lines[:MAX_CELL_LINES]
                lines[-1] = _truncate(lines[-1], usable * SAFE_RATIO, size, bold)
                truncated = True
            if not lines:
                lines = [""]
            lines_row.append(lines)
            max_lines = max(max_lines, len(lines))
        cell_lines.append(lines_row)
        minimum = 0.38 if row_index == 0 else 0.34
        row_heights.append(max(minimum, max_lines * pitch / 72 + 0.10))

    total = sum(row_heights)
    if total > box_h + 1e-9:
        overflow = True
    return TablePlan(size, pitch, col_widths, row_heights, cell_lines, truncated, overflow)


def fit_table(
    header: list,
    rows: list[list],
    box_w: float,
    box_h: float,
    font_size: int = 13,
    min_size: int = 9,
    spacing: float = 1.4,
) -> TablePlan:
    floor = max(6, min(min_size, font_size))
    for size in range(font_size, floor - 1, -1):
        plan = _build_plan(header, rows, box_w, box_h, size, spacing, allow_truncate=False)
        if plan is not None and not plan.overflow:
            return plan
    plan = _build_plan(header, rows, box_w, box_h, floor, spacing, allow_truncate=True)
    assert plan is not None
    return plan