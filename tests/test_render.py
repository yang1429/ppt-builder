from __future__ import annotations

import zipfile
from io import BytesIO

import pytest

from engine.checker import check_outline
from engine.errors import EngineError
from engine.layout import load_template
from engine.render import render
from engine.validate import validate_outline


def build(outline: dict) -> bytes:
    report = validate_outline(outline)
    assert report["errors"] == [], report["errors"]
    normalized = report["outline"]
    template = load_template(normalized["template_id"])
    layout = check_outline(normalized, template)
    assert layout["errors"] == [], layout["errors"]
    return render(normalized, template)


def slide_names(blob: bytes) -> list[str]:
    with zipfile.ZipFile(BytesIO(blob)) as archive:
        names = [n for n in archive.namelist() if n.startswith("ppt/slides/slide") and n.endswith(".xml")]
    return sorted(names, key=lambda n: int(n.rsplit("slide", 1)[1].split(".")[0]))


def test_render_quarterly(quarterly):
    blob = build(quarterly)
    assert blob[:2] == b"PK"
    assert len(slide_names(blob)) == len(quarterly["slides"])


def test_render_proposal(proposal):
    assert len(slide_names(build(proposal))) == len(proposal["slides"])


def test_render_course(course):
    assert len(slide_names(build(course))) == len(course["slides"])


def test_render_rejects_unknown_page_type(quarterly):
    report = validate_outline(quarterly)
    template = load_template("quarterly-review")
    normalized = report["outline"]
    normalized["slides"][0]["type"] = "section"
    with pytest.raises(EngineError) as exc:
        render(normalized, template)
    assert exc.value.code == "UNSUPPORTED_PAGE_TYPE"


def test_checker_reports_overflow():
    template = load_template("quarterly-review")
    outline = {
        "slides": [
            {
                "index": 1,
                "type": "content",
                "headline": "超长内容测试",
                "points": ["这是一条非常长的要点，需要折行才能放下" * 2 for _ in range(8)],
            }
        ]
    }
    report = check_outline(outline, template)
    assert report["errors"]
    assert report["errors"][0]["code"] in ("SLOT_OVERFLOW", "CONTENT_DROPPED")