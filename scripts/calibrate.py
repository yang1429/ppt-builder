#!/usr/bin/env python3
"""Re-verify the one constant the whole layout depends on: PowerPoint's line pitch.

Usage: python scripts/calibrate.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from pptx import Presentation  # noqa: E402
from pptx.enum.text import MSO_AUTO_SIZE, MSO_ANCHOR  # noqa: E402
from pptx.oxml.ns import qn  # noqa: E402
from pptx.util import Inches, Pt  # noqa: E402

from engine.constants import PPT_SINGLE_LINE_EM  # noqa: E402


def _build(path: Path, spacing) -> None:
    prs = Presentation()
    prs.slide_width = Inches(13.333)
    prs.slide_height = Inches(7.5)
    slide = prs.slides.add_slide(prs.slide_layouts[6])
    frame = slide.shapes.add_textbox(Inches(1), Inches(1), Inches(10), Inches(4)).text_frame
    frame.word_wrap = True
    frame.auto_size = MSO_AUTO_SIZE.NONE
    frame.margin_left = frame.margin_right = frame.margin_top = frame.margin_bottom = 0
    frame.vertical_anchor = MSO_ANCHOR.TOP
    for index in range(4):
        paragraph = frame.paragraphs[0] if index == 0 else frame.add_paragraph()
        paragraph.line_spacing = spacing
        paragraph.space_before = Pt(0)
        paragraph.space_after = Pt(0)
        run = paragraph.add_run()
        run.text = f"Line {index + 1}"
        run.font.size = Pt(20)
        run.font.name = "Microsoft YaHei"
        run.font._rPr.set(qn("a:ea"), "Microsoft YaHei")
    prs.save(path)


def main() -> int:
    try:
        import win32com.client as win32
    except Exception:
        print(json.dumps({"ok": False, "code": "COM_UNAVAILABLE"}, ensure_ascii=False))
        return 2

    tmp = Path(tempfile.gettempdir())
    percent_path = tmp / "pptqoder_cal_pct.pptx"
    points_path = tmp / "pptqoder_cal_pts.pptx"
    _build(percent_path, 1.4)
    _build(points_path, Pt(20 * 1.4 * PPT_SINGLE_LINE_EM))

    own_app = False
    try:
        app = win32.GetActiveObject("PowerPoint.Application")
    except Exception:
        app = win32.Dispatch("PowerPoint.Application")
        own_app = True
    results = {}
    try:
        for path, label in ((percent_path, "spcPct140"), (points_path, "spcPts")):
            presentation = app.Presentations.Open(str(path), WithWindow=False)
            text_range = presentation.Slides(1).Shapes(1).TextFrame.TextRange
            tops = [text_range.Lines(i).BoundTop for i in range(2, 5)]
            pitch_pt = (tops[1] - tops[0])
            results[label] = {
                "pitch_pt": round(pitch_pt, 2),
                "em": round(pitch_pt / 20, 3),
                "bound_height_in": round(text_range.BoundHeight / 72, 3),
            }
            presentation.Close()
    finally:
        if own_app:
            try:
                app.Quit()
            except Exception:
                pass
        for path in (percent_path, points_path):
            try:
                os.remove(path)
            except OSError:
                pass

    expected = round(20 * 1.4 * PPT_SINGLE_LINE_EM, 2)
    measured = results.get("spcPct140", {}).get("pitch_pt")
    result = {
        "ok": measured is not None and abs(measured - expected) <= 0.6,
        "constant": PPT_SINGLE_LINE_EM,
        "expected_pitch_pt": expected,
        "measured": results,
        "note": "expected = font_pt * line_spacing * PPT_SINGLE_LINE_EM",
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())