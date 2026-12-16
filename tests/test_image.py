from __future__ import annotations

import sys
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image
from pptx import Presentation
from pptx.enum.shapes import MSO_SHAPE_TYPE

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.checker import check_outline  # noqa: E402
from engine.layout import load_template  # noqa: E402
from engine.render import render  # noqa: E402
from engine.validate import validate_outline  # noqa: E402

POINTS = [
    "数据库提供数据的存储功能",
    "数据库管理系统负责定义与管理",
    "应用程序按需访问数据库",
    "数据库管理员负责全面管理",
]


def codes(report: dict) -> list[str]:
    return [item["code"] for item in report["errors"]]


def make_png(path: Path, size: tuple[int, int] = (1200, 800)) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", size, "white").save(path)
    return path


def make_outline(path_value: str, page_type: str = "content",
                 caption: str = "图 1.1 数据库系统") -> dict:
    slide = {
        "type": page_type,
        "headline": "数据库系统由四部分组成",
        "points": list(POINTS),
        "visual": {"kind": "image", "path": path_value, "caption": caption},
        "source": "教材 1.1",
    }
    return {
        "schema_version": "1.0",
        "title": "配图测试",
        "template_id": "quarterly-review",
        "slides": [
            {"type": "cover", "headline": "封面标题", "sub": "副标题"},
            slide,
        ],
    }


def test_image_outline_passes_validation(tmp_path):
    make_png(tmp_path / "images" / "fig1-1.png")
    report = validate_outline(make_outline("images/fig1-1.png"), base_dir=tmp_path)
    assert report["errors"] == [], report["errors"]
    visual = report["outline"]["slides"][1]["visual"]
    assert visual["kind"] == "image"
    assert visual["path"] == "images/fig1-1.png"
    assert visual["caption"] == "图 1.1 数据库系统"


def test_image_missing_file(tmp_path):
    report = validate_outline(make_outline("images/nope.png"), base_dir=tmp_path)
    assert "IMAGE_NOT_FOUND" in codes(report)


def test_image_rejected_on_summary(tmp_path):
    make_png(tmp_path / "fig.png")
    outline = make_outline("fig.png", page_type="summary")
    report = validate_outline(outline, base_dir=tmp_path)
    assert "VISUAL_NOT_ALLOWED" in codes(report)


def test_image_caption_too_long(tmp_path):
    make_png(tmp_path / "fig.png")
    report = validate_outline(make_outline("fig.png", caption="图" * 41), base_dir=tmp_path)
    assert "FIELD_TOO_LONG" in codes(report)


def test_image_low_resolution_warns(tmp_path):
    make_png(tmp_path / "small.png", size=(300, 200))
    report = validate_outline(make_outline("small.png"), base_dir=tmp_path)
    assert report["errors"] == []
    assert "IMAGE_LOW_RES" in [item["code"] for item in report["warnings"]]


def test_image_requires_template_zone(tmp_path):
    make_png(tmp_path / "fig.png")
    report = validate_outline(make_outline("fig.png"), base_dir=tmp_path)
    template = load_template("quarterly-review")
    template.pages["content"].image_zone = None
    layout = check_outline(report["outline"], template)
    assert "IMAGE_UNSUPPORTED" in codes(layout)


def test_render_places_picture_and_caption(tmp_path):
    make_png(tmp_path / "images" / "fig1-1.png")
    report = validate_outline(make_outline("images/fig1-1.png"), base_dir=tmp_path)
    assert report["errors"] == []
    template = load_template("quarterly-review")
    layout = check_outline(report["outline"], template)
    assert layout["errors"] == [], layout["errors"]

    blob = render(report["outline"], template, base_dir=tmp_path)
    prs = Presentation(BytesIO(blob))
    slide = prs.slides[1]
    pictures = [sh for sh in slide.shapes if sh.shape_type == MSO_SHAPE_TYPE.PICTURE]
    assert len(pictures) == 1
    picture = pictures[0]
    assert picture.left >= 0 and picture.top >= 0
    assert (picture.left + picture.width) <= prs.slide_width
    assert (picture.top + picture.height) <= prs.slide_height

    texts = [sh.text_frame.text for sh in slide.shapes if sh.has_text_frame]
    assert any("图 1.1" in text for text in texts)


def test_image_narrows_points_and_reports_dropped(tmp_path):
    make_png(tmp_path / "fig.png")
    outline = make_outline("fig.png")
    outline["slides"][1]["points"] = ["这是一条非常长的要点，需要折行才能放下" * 2 for _ in range(5)]
    report = validate_outline(outline, base_dir=tmp_path)
    template = load_template("quarterly-review")
    layout = check_outline(report["outline"], template)
    assert layout["errors"]
    assert layout["errors"][0]["code"] in ("CONTENT_DROPPED", "SLOT_OVERFLOW")


def test_render_without_image_keeps_full_width(tmp_path):
    outline = make_outline("fig.png")
    outline["slides"][1].pop("visual")
    report = validate_outline(outline, base_dir=tmp_path)
    template = load_template("quarterly-review")
    blob = render(report["outline"], template, base_dir=tmp_path)
    prs = Presentation(BytesIO(blob))
    pictures = [
        sh for sh in prs.slides[1].shapes if sh.shape_type == MSO_SHAPE_TYPE.PICTURE
    ]
    assert pictures == []


@pytest.mark.parametrize("template_id", ["project-proposal", "course-defense"])
def test_image_zone_loads_for_other_templates(template_id):
    template = load_template(template_id)
    zone = template.pages["content"].image_zone
    assert zone is not None
    assert zone.w >= 2.0 and zone.h >= 1.5
