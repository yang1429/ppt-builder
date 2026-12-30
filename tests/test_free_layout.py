from __future__ import annotations

import json
import shutil
import zipfile
from io import BytesIO
from pathlib import Path

import pytest
from PIL import Image

from engine.checker import check_outline
from engine.errors import EngineError
from engine.layout import load_template
from engine.render import render
from engine.validate import validate_outline

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"


def codes(report: dict, bucket: str = "errors") -> set[str]:
    return {item["code"] for item in report[bucket]}


def make_image(path: Path, size=(1200, 800), mode="RGB", color="steelblue") -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    Image.new(mode, size, color).save(path)
    return path


def run(outline: dict, base_dir: Path | None = None):
    report = validate_outline(outline, base_dir=base_dir)
    assert report["errors"] == [], report["errors"]
    normalized = report["outline"]
    template = load_template(normalized["template_id"])
    layout_report = check_outline(normalized, template)
    assert layout_report["errors"] == [], layout_report["errors"]
    return normalized, template, layout_report


def slide_xml(blob: bytes, number: int) -> str:
    with zipfile.ZipFile(BytesIO(blob)) as archive:
        return archive.read(f"ppt/slides/slide{number}.xml").decode("utf-8")


def test_slide_gradient_and_slot_override(course):
    course["slides"][1]["layout"] = {
        "bg": {"gradient": {"colors": ["#EAF2FB", "#FFFFFF", "#DCE8F8"], "angle": 90}},
        "slots": {
            "title": {
                "x": 0.9, "y": 0.5, "w": 11.5, "h": 0.85,
                "font_size": 32, "color": "#1F3A5F", "font": "title", "spacing": 1.2,
            }
        },
    }
    normalized, template, _ = run(course)
    xml = slide_xml(render(normalized, template), 2)
    assert "gradFill" in xml
    assert 'pos="0"' in xml and 'pos="50000"' in xml and 'pos="100000"' in xml
    assert 'ang="5400000"' in xml
    assert 'sz="3200"' in xml
    assert "1F3A5F" in xml


def test_slide_elements_text_icon_image_shape(course, tmp_path):
    make_image(tmp_path / "illus.png", (1000, 1000), mode="RGBA", color=(60, 120, 200, 180))
    course["slides"][1]["layout"] = {
        "hide": ["points", "source", "tip"],
        "slots": {"title": {"x": 0.8, "y": 0.45, "w": 11.8, "h": 0.9, "font_size": 30}},
        "elements": [
            {"kind": "rect", "x": 0.8, "y": 1.7, "w": 5.6, "h": 2.2,
             "fill": "#FFFFFF", "radius": 0.16, "fill_alpha": 0.85},
            {"kind": "icon", "x": 1.05, "y": 1.95, "w": 0.5, "h": 0.5, "name": "database"},
            {"kind": "text", "x": 1.7, "y": 1.95, "w": 4.4, "h": 0.55,
             "text": "**数据库**：存储数据的仓库", "font_size": 18, "bold": True, "color": "primary"},
            {"kind": "text", "x": 1.05, "y": 2.7, "w": 5.0, "h": 0.9,
             "text": "图标与文字自由摆放", "font_size": 16, "color": "text",
             "fill": "#EAF2FB", "radius": 0.1},
            {"kind": "image", "x": 7.0, "y": 1.8, "w": 5.2, "h": 3.5,
             "path": "illus.png", "fit": "contain"},
            {"kind": "ellipse", "x": 11.2, "y": 5.8, "w": 0.8, "h": 0.8, "fill": "#3C7DBF"},
            {"kind": "line", "x": 0.8, "y": 5.2, "w": 5.6, "h": 0.03, "color": "#3C7DBF"},
        ],
    }
    normalized, template, _ = run(course, base_dir=tmp_path)
    blob = render(normalized, template, base_dir=tmp_path)
    xml = slide_xml(blob, 2)
    assert "数据库" in xml and "图标与文字自由摆放" in xml
    assert "非计划停机占总停机时长" not in xml  # points 已隐藏
    assert 'prst="can"' in xml  # database 图标
    assert 'prst="ellipse"' in xml
    assert 'alpha val="85000"' in xml
    with zipfile.ZipFile(BytesIO(blob)) as archive:
        assert any(name.startswith("ppt/media/") for name in archive.namelist())


def test_slide_background_image_with_overlay(course, tmp_path):
    make_image(tmp_path / "bg.png", (1600, 900), color="#DCE8F8")
    course["slides"][0]["layout"] = {
        "bg": {"image": "bg.png", "overlay": {"color": "#FFFFFF", "alpha": 0.55}}
    }
    normalized, template, _ = run(course, base_dir=tmp_path)
    xml = slide_xml(render(normalized, template, base_dir=tmp_path), 1)
    assert "<p:pic>" in xml
    assert 'alpha val="55000"' in xml


def test_custom_template_decor_gradient_icon_image_text(tmp_path, monkeypatch, course):
    dest = tmp_path / "templates" / "blue-demo"
    shutil.copytree(TEMPLATES / "简约深蓝", dest)
    meta = json.loads((dest / "meta.json").read_text(encoding="utf-8"))
    meta["id"] = "blue-demo"
    (dest / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    make_image(dest / "illus.png", (800, 800), mode="RGBA", color=(60, 120, 200, 200))

    cover = json.loads((dest / "cover.json").read_text(encoding="utf-8"))
    cover["bg"] = {"gradient": {"colors": ["#EAF2FB", "#FFFFFF"], "angle": 90}}
    cover["decor"] += [
        {"kind": "ellipse", "x": 10.6, "y": 0.4, "w": 2.2, "h": 2.2, "color": "#DCE8F8"},
        {"kind": "image", "x": 10.2, "y": 0.8, "w": 3.0, "h": 3.0, "path": "illus.png", "fit": "contain"},
        {"kind": "icon", "x": 0.95, "y": 5.2, "w": 0.5, "h": 0.5, "name": "gear"},
        {"kind": "text", "x": 1.6, "y": 5.24, "w": 2.4, "h": 0.45,
         "text": "01", "font_size": 24, "bold": True, "color": "accent"},
    ]
    (dest / "cover.json").write_text(json.dumps(cover, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setenv("PQ_TEMPLATE_DIRS", str(tmp_path / "templates"))

    course["template_id"] = "blue-demo"
    normalized, template, _ = run(course, base_dir=tmp_path)
    xml = slide_xml(render(normalized, template, base_dir=tmp_path), 1)
    assert "gradFill" in xml
    assert "<p:pic>" in xml
    assert 'prst="gear6"' in xml
    assert "01" in xml


def test_template_decor_rejects_unknown_icon(tmp_path, monkeypatch, course):
    dest = tmp_path / "templates" / "bad-demo"
    shutil.copytree(TEMPLATES / "简约深蓝", dest)
    meta = json.loads((dest / "meta.json").read_text(encoding="utf-8"))
    meta["id"] = "bad-demo"
    (dest / "meta.json").write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    cover = json.loads((dest / "cover.json").read_text(encoding="utf-8"))
    cover["decor"].append({"kind": "icon", "x": 0.5, "y": 0.5, "w": 0.5, "h": 0.5,
                           "name": "not-an-icon"})
    (dest / "cover.json").write_text(json.dumps(cover, ensure_ascii=False), encoding="utf-8")
    monkeypatch.setenv("PQ_TEMPLATE_DIRS", str(tmp_path / "templates"))
    course["template_id"] = "bad-demo"
    report = validate_outline(course)
    assert "TEMPLATE_INVALID" in codes(report)


def test_layout_unknown_slot(course):
    course["slides"][1]["layout"] = {"hide": ["nope"]}
    assert "UNKNOWN_SLOT" in codes(validate_outline(course))

    course["slides"][1]["layout"] = {"slots": {"nope": {"x": 1.0}}}
    assert "UNKNOWN_SLOT" in codes(validate_outline(course))


def test_layout_bad_icon(course):
    course["slides"][1]["layout"] = {
        "elements": [{"kind": "icon", "x": 1, "y": 1, "w": 0.5, "h": 0.5, "name": "rocket"}]
    }
    assert "BAD_ICON" in codes(validate_outline(course))


def test_layout_bad_color(course):
    course["slides"][1]["layout"] = {"slots": {"title": {"color": "not-a-color"}}}
    assert "BAD_COLOR" in codes(validate_outline(course))


def test_layout_element_out_of_page(course):
    course["slides"][1]["layout"] = {
        "elements": [{"kind": "rect", "x": 12.8, "y": 1, "w": 1.2, "h": 1, "fill": "#FFFFFF"}]
    }
    assert "BAD_ELEMENT" in codes(validate_outline(course))


def test_layout_element_missing_image(course, tmp_path):
    course["slides"][1]["layout"] = {
        "elements": [{"kind": "image", "x": 1, "y": 1, "w": 2, "h": 2, "path": "missing.png"}]
    }
    report = validate_outline(course, base_dir=tmp_path)
    assert "IMAGE_NOT_FOUND" in codes(report)


def test_layout_bad_bg(course):
    course["slides"][1]["layout"] = {"bg": {"gradient": {"colors": ["#FFFFFF"]}}}
    assert "BAD_BG" in codes(validate_outline(course))


def test_layout_too_many_elements(course):
    elements = [
        {"kind": "icon", "x": 0.5 + (i % 8) * 0.6, "y": 5.8, "w": 0.4, "h": 0.4, "name": "star"}
        for i in range(41)
    ]
    course["slides"][1]["layout"] = {"elements": elements}
    assert "BAD_LAYOUT" in codes(validate_outline(course))


def test_layout_element_text_overflow(course):
    course["slides"][1]["layout"] = {
        "hide": ["points"],
        "elements": [{
            "kind": "text", "x": 1.0, "y": 2.0, "w": 2.0, "h": 0.4,
            "text": "这是一段很长的自由排版文字，单行装不下也不允许被悄悄截断",
            "font_size": 24, "max_lines": 1,
        }],
    }
    validated = validate_outline(course)
    assert validated["errors"] == [], validated["errors"]
    normalized = validated["outline"]
    template = load_template("简约深蓝")
    report = check_outline(normalized, template)
    assert "ELEMENT_OVERFLOW" in codes(report)
    with pytest.raises(EngineError) as exc:
        render(normalized, template)
    assert exc.value.code == "ELEMENT_OVERFLOW"


def test_slot_override_overflow_detected(course):
    course["slides"][1]["layout"] = {
        "slots": {"points": {"x": 0.9, "y": 2.0, "w": 3.0, "h": 0.4, "font_size": 22}}
    }
    report = validate_outline(course)
    assert report["errors"] == [], report["errors"]
    template = load_template("简约深蓝")
    layout_report = check_outline(report["outline"], template)
    assert layout_report["errors"]
    assert layout_report["errors"][0]["code"] in ("SLOT_OVERFLOW", "CONTENT_DROPPED")


def test_slot_override_overlap_rejected(course):
    course["slides"][1]["layout"] = {
        "slots": {"points": {"x": 0.9, "y": 0.4, "w": 11.5, "h": 1.0}}
    }
    assert "BAD_LAYOUT" in codes(validate_outline(course))


def test_content_can_hide_points_without_points(course):
    slide = course["slides"][1]
    slide.pop("points", None)
    slide["layout"] = {
        "hide": ["points"],
        "elements": [{"kind": "text", "x": 1.0, "y": 2.2, "w": 6.0, "h": 0.8,
                      "text": "完全自由排版的正文", "font_size": 20}],
    }
    normalized, template, _ = run(course)
    xml = slide_xml(render(normalized, template), 2)
    assert "完全自由排版的正文" in xml
    assert "非计划停机占总停机时长" not in xml


def test_layout_decor_false_removes_template_decor(course):
    from engine.layout import apply_slide_layout

    template = load_template("简约深蓝")
    page = template.pages["content"]
    assert apply_slide_layout(page, {"layout": {"decor": False}}).decor == []
    assert apply_slide_layout(page, {"layout": {"decor": True}}).decor == page.decor
    assert apply_slide_layout(page, {}).decor == page.decor
    assert apply_slide_layout(page, {"layout": {"page_number": False}}).page_number is False
    assert apply_slide_layout(page, {"layout": {"page_number": True}}).page_number is True

    course["slides"][1]["layout"] = {"decor": "no"}
    assert "BAD_LAYOUT" in codes(validate_outline(course))
    course["slides"][1]["layout"] = {"page_number": "no"}
    assert "BAD_LAYOUT" in codes(validate_outline(course))
