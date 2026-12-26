from __future__ import annotations

from engine.content import mark_ranges, strip_marks, tip_content


def test_mark_ranges_splits_emphasis():
    plain, ranges = mark_ranges("**数据**与**语义**不可分")
    assert plain == "数据与语义不可分"
    assert ranges == [(0, 2), (3, 5)]


def test_strip_marks_keeps_text():
    assert strip_marks("**整体结构化**是本质区别") == "整体结构化是本质区别"


def test_unclosed_mark_is_removed_but_not_emphasised():
    plain, ranges = mark_ranges("数据**与语义")
    assert plain == "数据与语义"
    assert ranges == []


def test_tip_content_accepts_string_and_mapping():
    assert tip_content({"tip": "一句话"}) == ("exam", "一句话")
    assert tip_content({"tip": {"kind": "warn", "text": "辨析"}}) == ("warn", "辨析")
    assert tip_content({}) == ("exam", "")
