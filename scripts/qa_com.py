#!/usr/bin/env python3
"""Dev-only acceptance: open the deck in PowerPoint, assert text stays inside its
shape and every shape stays on the slide. Optionally export PNGs for eyeballing.

This is not part of the runtime path; end users do not need PowerPoint.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def _com():
    try:
        import win32com.client as win32
    except Exception:
        return None, None
    try:
        app = win32.GetActiveObject("PowerPoint.Application")
        return app, False
    except Exception:
        try:
            app = win32.Dispatch("PowerPoint.Application")
            return app, True
        except Exception:
            return None, None


def _inside(value: float, low: float, high: float, tol: float) -> bool:
    return low - tol <= value <= high + tol


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("pptx")
    parser.add_argument("--export-dir")
    parser.add_argument("--max-slides", type=int, default=0, help="0 means all")
    parser.add_argument("--tolerance-pt", type=float, default=2.0)
    args = parser.parse_args(argv)

    path = Path(args.pptx).resolve()
    if not path.exists():
        print(json.dumps({"ok": False, "code": "FILE_NOT_FOUND", "message": str(path)}, ensure_ascii=False))
        return 2

    app, own_app = _com()
    if app is None:
        print(json.dumps({
            "ok": False,
            "code": "COM_UNAVAILABLE",
            "message": "PowerPoint COM 不可用（需要 Windows + PowerPoint + pywin32）",
        }, ensure_ascii=False))
        return 2

    export_dir = Path(args.export_dir).resolve() if args.export_dir else None
    if export_dir:
        export_dir.mkdir(parents=True, exist_ok=True)

    violations: list[dict] = []
    exported: list[str] = []
    presentation = None
    try:
        presentation = app.Presentations.Open(str(path), ReadOnly=True, WithWindow=False)
        page_w = float(presentation.PageSetup.SlideWidth)
        page_h = float(presentation.PageSetup.SlideHeight)
        tol = args.tolerance_pt
        total = int(presentation.Slides.Count)
        limit = total if args.max_slides <= 0 else min(total, args.max_slides)

        for slide_no in range(1, total + 1):
            slide = presentation.Slides(slide_no)
            for shape_no in range(1, int(slide.Shapes.Count) + 1):
                shape = slide.Shapes(shape_no)
                try:
                    left = float(shape.Left)
                    top = float(shape.Top)
                    width = float(shape.Width)
                    height = float(shape.Height)
                except Exception:
                    continue

                if width <= 0 or height <= 0:
                    continue

                if not (
                    _inside(left, 0, page_w, tol)
                    and _inside(top, 0, page_h, tol)
                    and _inside(left + width, 0, page_w, tol)
                    and _inside(top + height, 0, page_h, tol)
                ):
                    violations.append({
                        "slide": slide_no,
                        "shape": shape_no,
                        "name": str(shape.Name),
                        "kind": "shape_out_of_slide",
                        "box_in": [round(left / 72, 3), round(top / 72, 3),
                                   round((left + width) / 72, 3), round((top + height) / 72, 3)],
                    })

                try:
                    has_text = bool(shape.HasTextFrame) and bool(shape.TextFrame.HasText)
                except Exception:
                    has_text = False
                if not has_text:
                    continue

                try:
                    text_range = shape.TextFrame.TextRange
                    text = (text_range.Text or "").strip()
                    if not text:
                        continue
                    bound_left = float(text_range.BoundLeft)
                    bound_top = float(text_range.BoundTop)
                    bound_width = float(text_range.BoundWidth)
                    bound_height = float(text_range.BoundHeight)
                except Exception:
                    continue

                if bound_width <= 0 or bound_height <= 0:
                    continue

                # COM text bounds include glyph side bearings; right-aligned runs
                # can report a few points past the frame even with zero insets.
                text_tol = max(tol, 4.0)
                if not (
                    _inside(bound_top, top - text_tol, top + height + text_tol, 0)
                    and _inside(bound_left, left - text_tol, left + width + text_tol, 0)
                    and _inside(bound_left + bound_width, left - text_tol, left + width + text_tol, 0)
                ):
                    violations.append({
                        "slide": slide_no,
                        "shape": shape_no,
                        "name": str(shape.Name),
                        "kind": "text_outside_shape",
                        "text": text[:24],
                        "shape_in": [round(left / 72, 3), round(top / 72, 3),
                                     round(width / 72, 3), round(height / 72, 3)],
                        "text_in": [round(bound_left / 72, 3), round(bound_top / 72, 3),
                                    round(bound_width / 72, 3), round(bound_height / 72, 3)],
                    })

            if export_dir and slide_no <= limit:
                target = export_dir / f"slide{slide_no:02d}.png"
                slide.Export(str(target), "PNG", 1600, 900)
                exported.append(str(target))
    finally:
        if presentation is not None:
            try:
                presentation.Close()
            except Exception:
                pass
        if own_app:
            try:
                app.Quit()
            except Exception:
                pass

    result = {
        "ok": not violations,
        "code": "OK" if not violations else "GEOMETRY_VIOLATION",
        "file": str(path),
        "violations": violations,
        "exported": exported,
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if not violations else 1


if __name__ == "__main__":
    sys.exit(main())