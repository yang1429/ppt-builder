from __future__ import annotations

import unicodedata
import warnings
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from PIL import ImageFont

from .constants import BOLD_SYNTHETIC, FONT_DIR, SYSTEM_FONT_CANDIDATES


@dataclass(frozen=True)
class FontFace:
    path: Path
    index: int = 0
    name: str = ""


@dataclass(frozen=True)
class FontSet:
    regular: FontFace | None
    bold: FontFace | None
    origin: str


def is_cjk(ch: str) -> bool:
    return unicodedata.east_asian_width(ch) in ("W", "F")


@lru_cache(maxsize=1)
def resolve_fonts() -> FontSet:
    """Bundled face first, then known system faces, then heuristic."""
    regular: FontFace | None = None
    bold: FontFace | None = None

    for name in (
        "SourceHanSansSC-Regular.otf",
        "SourceHanSansSC-Regular.ttf",
        "NotoSansSC-Regular.otf",
        "NotoSansSC-Regular.ttf",
    ):
        path = FONT_DIR / name
        if path.exists():
            regular = FontFace(path, 0, name)
            break
    for name in (
        "SourceHanSansSC-Bold.otf",
        "SourceHanSansSC-Bold.ttf",
        "NotoSansSC-Bold.otf",
        "NotoSansSC-Bold.ttf",
    ):
        path = FONT_DIR / name
        if path.exists():
            bold = FontFace(path, 0, name)
            break

    origin = "bundled" if regular else "none"
    if regular is None:
        for raw, index, name in SYSTEM_FONT_CANDIDATES["regular"]:
            path = Path(raw)
            if path.exists():
                regular = FontFace(path, index, name)
                break
        for raw, index, name in SYSTEM_FONT_CANDIDATES["bold"]:
            path = Path(raw)
            if path.exists():
                bold = FontFace(path, index, name)
                break
        if regular is not None:
            origin = "system"

    if regular is None:
        warnings.warn(
            "No CJK font found; falling back to heuristic widths. "
            "Layout may drift on this machine.",
            RuntimeWarning,
            stacklevel=2,
        )
    elif bold is None:
        warnings.warn(
            "No bold CJK face found; bold widths use a synthetic factor.",
            RuntimeWarning,
            stacklevel=2,
        )
    return FontSet(regular, bold, origin)


def _face(bold: bool) -> FontFace | None:
    fonts = resolve_fonts()
    if bold:
        return fonts.bold or fonts.regular
    return fonts.regular


@lru_cache(maxsize=512)
def _font(path: str, index: int, size: int) -> ImageFont.FreeTypeFont:
    # 1px == 1pt at 72dpi, so getlength() is directly comparable to Pt.
    return ImageFont.truetype(path, size=size, index=index)


def _heuristic_width_in(text: str, size_pt: int, bold: bool) -> float:
    width_em = 0.0
    for ch in text:
        if is_cjk(ch):
            width_em += 1.0
        else:
            width_em += 0.55 * (BOLD_SYNTHETIC if bold else 1.0)
    return width_em * size_pt / 72.0


def text_width_in(text: str, size_pt: int, bold: bool = False) -> float:
    if not text or size_pt <= 0:
        return 0.0
    face = _face(bold)
    if face is None:
        return _heuristic_width_in(text, size_pt, bold)
    return _font(str(face.path), face.index, size_pt).getlength(text) / 72.0


def char_width_in(ch: str, size_pt: int, bold: bool = False) -> float:
    return text_width_in(ch, size_pt, bold)


def font_summary() -> dict:
    fonts = resolve_fonts()
    return {
        "origin": fonts.origin,
        "regular": str(fonts.regular.path) if fonts.regular else None,
        "bold": str(fonts.bold.path) if fonts.bold else None,
    }