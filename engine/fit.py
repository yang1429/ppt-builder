from __future__ import annotations

import re
from dataclasses import dataclass

from .constants import PPT_SINGLE_LINE_EM, SAFE_RATIO
from .measure import is_cjk, text_width_in

_WORD = re.compile(r"[A-Za-z0-9]+(?:[._%+\-/:#][A-Za-z0-9]+)*")
_OPEN = set("（《「『【([{“‘")
_CLOSE = set("，。！？；：、）》」』】)]}%”’,.;:!?")


def line_pitch_pt(size_pt: int, spacing: float) -> int:
    """Single source of truth for the line pitch used by fit and render."""
    return max(1, round(size_pt * spacing * PPT_SINGLE_LINE_EM))


def block_height_in(line_count: int, pitch_pt: int) -> float:
    return line_count * pitch_pt / 72.0


def _units(text: str) -> list[str]:
    units: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch.isspace():
            while i < n and text[i].isspace():
                i += 1
            units.append(" ")
            continue
        if is_cjk(ch):
            units.append(ch)
            i += 1
            continue
        match = _WORD.match(text, i)
        if match:
            units.append(match.group(0))
            i = match.end()
            continue
        units.append(ch)
        i += 1

    # Keep closing punctuation with the preceding unit and opening
    # punctuation with the following unit, so no line starts with "，".
    merged: list[str] = []
    for unit in units:
        if unit in _CLOSE and merged and merged[-1] != " ":
            merged[-1] += unit
        else:
            merged.append(unit)

    final: list[str] = []
    pending = ""
    for unit in merged:
        if unit in _OPEN:
            pending += unit
            continue
        if pending:
            unit = pending + unit
            pending = ""
        final.append(unit)
    if pending:
        final.append(pending)
    return final


def wrap(
    text: str,
    box_w_in: float,
    size_pt: int,
    bold: bool = False,
    indent_in: float = 0.0,
) -> list[str]:
    usable = max(box_w_in - indent_in, 0.1) * SAFE_RATIO
    if not text:
        return []

    lines: list[str] = []
    current = ""
    current_w = 0.0

    for unit in _units(text):
        if unit == " " and not current:
            continue
        width = text_width_in(unit, size_pt, bold)
        if current and current_w + width > usable:
            lines.append(current.rstrip())
            current = ""
            current_w = 0.0
            if unit == " ":
                continue
        if not current and width > usable:
            for ch in unit:
                ch_w = text_width_in(ch, size_pt, bold)
                if current and current_w + ch_w > usable:
                    lines.append(current.rstrip())
                    current = ""
                    current_w = 0.0
                current += ch
                current_w += ch_w
            continue
        current += unit
        current_w += width

    if current.strip():
        lines.append(current.rstrip())
    return [line for line in lines if line.strip()]


def _truncate(line: str, usable_w: float, size_pt: int, bold: bool) -> str:
    if not line:
        return "…"
    if text_width_in(line + "…", size_pt, bold) <= usable_w:
        return line + "…"
    trimmed = line
    while trimmed and text_width_in(trimmed + "…", size_pt, bold) > usable_w:
        trimmed = trimmed[:-1]
    return (trimmed + "…") if trimmed else "…"


@dataclass(frozen=True)
class FitResult:
    font_size: int
    lines: list[str]
    pitch_pt: int
    truncated: bool
    overflow: bool

    @property
    def height_in(self) -> float:
        return block_height_in(len(self.lines), self.pitch_pt)


@dataclass(frozen=True)
class BlockFit:
    font_size: int
    lines: list[list[str]]
    pitch_pt: int
    truncated: bool
    overflow: bool
    dropped: int

    @property
    def total_lines(self) -> int:
        return sum(len(item) for item in self.lines)

    @property
    def height_in(self) -> float:
        return block_height_in(self.total_lines, self.pitch_pt)


def fit_text(
    text: str,
    box_w_in: float,
    box_h_in: float,
    font_size: int,
    max_lines: int,
    bold: bool = False,
    min_size: int = 12,
    spacing: float = 1.4,
    indent_in: float = 0.0,
) -> FitResult:
    text = text or ""
    max_lines = max(1, max_lines)
    floor = max(6, min(min_size, font_size))

    for size in range(font_size, floor - 1, -1):
        pitch = line_pitch_pt(size, spacing)
        lines = wrap(text, box_w_in, size, bold, indent_in)
        if len(lines) <= max_lines and block_height_in(len(lines), pitch) <= box_h_in + 1e-9:
            return FitResult(size, lines, pitch, False, False)

    size = floor
    pitch = line_pitch_pt(size, spacing)
    all_lines = wrap(text, box_w_in, size, bold, indent_in)
    usable = max(box_w_in - indent_in, 0.1) * SAFE_RATIO
    truncated = len(all_lines) > max_lines
    if truncated:
        lines = all_lines[:max_lines]
        lines[-1] = _truncate(lines[-1], usable, size, bold)
    else:
        lines = all_lines
    height = block_height_in(len(lines), pitch)
    return FitResult(size, lines, pitch, truncated, height > box_h_in + 1e-9)


def fit_block(
    items: list[str],
    box_w_in: float,
    box_h_in: float,
    font_size: int,
    max_lines: int,
    bold: bool = False,
    min_size: int = 12,
    spacing: float = 1.4,
    indent_in: float = 0.0,
) -> BlockFit:
    items = [str(item) for item in (items or [])]
    max_lines = max(1, max_lines)
    floor = max(6, min(min_size, font_size))

    for size in range(font_size, floor - 1, -1):
        pitch = line_pitch_pt(size, spacing)
        lines = [wrap(item, box_w_in, size, bold, indent_in) for item in items]
        total = sum(len(item) for item in lines)
        if total <= max_lines and block_height_in(total, pitch) <= box_h_in + 1e-9:
            return BlockFit(size, lines, pitch, False, False, 0)

    size = floor
    pitch = line_pitch_pt(size, spacing)
    usable = max(box_w_in - indent_in, 0.1) * SAFE_RATIO

    kept: list[list[str]] = []
    used = 0
    dropped = 0
    truncated = False
    for index, item in enumerate(items):
        item_lines = wrap(item, box_w_in, size, bold, indent_in)
        if not item_lines:
            kept.append([""])
            continue
        remaining = max_lines - used
        if remaining <= 0:
            dropped = len(items) - index
            truncated = True
            break
        if len(item_lines) <= remaining:
            kept.append(item_lines)
            used += len(item_lines)
        else:
            head = item_lines[:remaining]
            head[-1] = _truncate(head[-1], usable, size, bold)
            kept.append(head)
            used += remaining
            dropped = len(items) - index - 1
            truncated = True
            break

    height = block_height_in(used, pitch)
    return BlockFit(size, kept, pitch, truncated, height > box_h_in + 1e-9, dropped)