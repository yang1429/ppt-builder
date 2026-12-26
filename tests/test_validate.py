from __future__ import annotations

import copy

import pytest

from engine.validate import validate_outline


def codes(report: dict, bucket: str = "errors") -> set[str]:
    return {item["code"] for item in report[bucket]}


def test_all_fixtures_validate(quarterly, proposal, course):
    for outline in (quarterly, proposal, course):
        report = validate_outline(outline)
        assert report["errors"] == [], report["errors"]


def test_validation_does_not_mutate_input(quarterly):
    original = copy.deepcopy(quarterly)
    validate_outline(quarterly)
    assert quarterly == original


def test_index_is_assigned(quarterly):
    report = validate_outline(quarterly)
    slides = report["outline"]["slides"]
    assert [slide["index"] for slide in slides] == list(range(1, len(slides) + 1))


def test_wrong_schema_version(quarterly):
    quarterly["schema_version"] = "0.9"
    assert "SCHEMA_INVALID" in codes(validate_outline(quarterly))


def test_unknown_template(quarterly):
    quarterly["template_id"] = "nope"
    assert "UNKNOWN_TEMPLATE" in codes(validate_outline(quarterly))


def test_unsupported_page_type(quarterly):
    quarterly["slides"][1]["type"] = "section"
    assert "UNSUPPORTED_PAGE_TYPE" in codes(validate_outline(quarterly))


def test_notes_wrong_visual_side_warns(quarterly, tmp_path):
    from PIL import Image

    Image.new("RGB", (800, 500), "white").save(tmp_path / "fig.png")
    slide = next(s for s in quarterly["slides"] if s["type"] == "content")
    slide["visual"] = {"kind": "image", "path": "fig.png", "caption": "图 1.1 示例"}
    slide["notes"] = "看左边这张图，说明了对应关系。"
    report = validate_outline(quarterly, base_dir=tmp_path)
    assert "NOTES_VISUAL_SIDE" in codes(report, "warnings")


def test_headline_too_long(quarterly):
    quarterly["slides"][1]["headline"] = "这是一个非常长的标题" * 3
    assert "FIELD_TOO_LONG" in codes(validate_outline(quarterly))


def test_tag_too_long(quarterly):
    slide = next(s for s in quarterly["slides"] if s["type"] == "content")
    slide["tag"] = "这是一个很长的标签"
    assert "FIELD_TOO_LONG" in codes(validate_outline(quarterly))


def test_tip_kind_invalid(quarterly):
    slide = next(s for s in quarterly["slides"] if s["type"] == "content")
    slide["tip"] = {"kind": "notice", "text": "一句话辨析"}
    assert "BAD_ENUM" in codes(validate_outline(quarterly))


def test_emphasis_marks_do_not_count_toward_length(quarterly):
    slide = next(s for s in quarterly["slides"] if s["type"] == "content")
    slide["points"] = ["**" + "数" * 14 + "**" + "据" * 14]
    assert "FIELD_TOO_LONG" not in codes(validate_outline(quarterly))



def test_too_few_points(quarterly):
    quarterly["slides"][1]["points"] = ["只有一条"]
    assert "BAD_POINTS_COUNT" in codes(validate_outline(quarterly))


def test_too_many_points(quarterly):
    quarterly["slides"][1]["points"] = [f"第{i}条" for i in range(6)]
    assert "BAD_POINTS_COUNT" in codes(validate_outline(quarterly))


def test_data_page_requires_source(quarterly):
    quarterly["slides"][2]["source"] = ""
    assert "MISSING_SOURCE" in codes(validate_outline(quarterly))


def test_data_page_requires_visual(quarterly):
    quarterly["slides"][2]["visual"] = {"kind": "none"}
    assert "MISSING_FIELD" in codes(validate_outline(quarterly))


def test_chart_only_on_data_pages(quarterly):
    quarterly["slides"][1]["visual"] = {
        "kind": "bar",
        "categories": ["A", "B"],
        "series": [{"name": "S", "values": [1, 2]}],
    }
    assert "VISUAL_NOT_ALLOWED" in codes(validate_outline(quarterly))


def test_chart_series_length_must_match(quarterly):
    quarterly["slides"][2]["visual"]["series"][0]["values"] = [1]
    assert "BAD_CHART" in codes(validate_outline(quarterly))


def test_pie_rejects_more_than_six_slices(quarterly):
    quarterly["slides"][8]["visual"] = {
        "kind": "pie",
        "categories": [f"C{i}" for i in range(7)],
        "series": [{"name": "占比", "values": [1] * 7}],
    }
    assert "BAD_CHART" in codes(validate_outline(quarterly))


def test_pie_rejects_multiple_series(quarterly):
    visual = quarterly["slides"][8]["visual"]
    visual["series"] = [visual["series"][0], {"name": "第二组", "values": [1, 1, 1, 1]}]
    assert "BAD_CHART" in codes(validate_outline(quarterly))


def test_table_row_width_must_match_header(quarterly):
    visual = quarterly["slides"][6]["visual"]
    assert visual["kind"] == "table"
    visual["rows"][0] = visual["rows"][0][:-1]
    assert "BAD_TABLE" in codes(validate_outline(quarterly))


def test_table_header_column_limit(quarterly):
    visual = quarterly["slides"][6]["visual"]
    visual["header"] = [f"H{i}" for i in range(9)]
    visual["rows"] = [["x"] * 9 for _ in range(2)]
    assert "BAD_TABLE" in codes(validate_outline(quarterly))


def test_compare_requires_both_sides(proposal):
    compare_slide = next(s for s in proposal["slides"] if s["type"] == "compare")
    del compare_slide["compare"]["right"]
    assert "MISSING_FIELD" in codes(validate_outline(proposal))


def test_cover_numbers_do_not_warn(quarterly):
    cover = quarterly["slides"][0]
    assert cover["type"] == "cover"
    assert any(ch.isdigit() for ch in cover["headline"])
    report = validate_outline(quarterly)
    assert "NUMBER_WITHOUT_SOURCE" not in codes(report, "warnings")


def test_content_numbers_without_source_warn(quarterly):
    slide = quarterly["slides"][1]
    slide["points"] = ["华东新增 42 家"]
    slide["source"] = ""
    report = validate_outline(quarterly)
    assert "NUMBER_WITHOUT_SOURCE" in codes(report, "warnings")


def test_empty_slides_rejected(quarterly):
    quarterly["slides"] = []
    assert "NO_SLIDES" in codes(validate_outline(quarterly))