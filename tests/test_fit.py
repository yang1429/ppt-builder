from __future__ import annotations

import pytest

from engine.fit import block_height_in, fit_block, fit_text, line_pitch_pt, wrap
from engine.measure import font_summary, is_cjk, text_width_in


def test_cjk_detection():
    assert is_cjk("中")
    assert is_cjk("，")
    assert not is_cjk("A")
    assert not is_cjk("1")


def test_width_scales_linearly():
    narrow = text_width_in("中", 20)
    wide = text_width_in("中中中", 20)
    assert wide == pytest.approx(narrow * 3, rel=0.02)


def test_cjk_is_full_width_latin_is_narrower():
    size = 24
    assert text_width_in("中", size) > text_width_in("M", size)
    assert text_width_in("中", size) == pytest.approx(size / 72, rel=0.08)


def test_bold_not_narrower_than_regular():
    assert text_width_in("Revenue", 18, bold=True) >= text_width_in("Revenue", 18, bold=False)


def test_font_summary_has_origin():
    summary = font_summary()
    assert summary["origin"] in ("bundled", "system", "none")


def test_line_pitch_uses_measured_em():
    # PowerPoint measures single spacing at 1.2em, not 1.0em.
    assert line_pitch_pt(20, 1.4) == 34
    assert line_pitch_pt(16, 1.5) == 29
    assert block_height_in(3, 34) == pytest.approx(34 * 3 / 72)


def test_wrap_never_starts_with_closing_punctuation():
    text = "华东区域新增客户四十二家，占全部新增客户的百分之五十八，表现好于预期。"
    lines = wrap(text, 2.2, 20)
    assert len(lines) > 1
    assert all(not line.startswith(("，", "。", "、", "）")) for line in lines)
    assert "".join(lines).replace(" ", "") == text.replace(" ", "")


def test_wrap_keeps_short_text_on_one_line():
    assert wrap("复购率 61%", 6.0, 20) == ["复购率 61%"]


def test_wrap_splits_overlong_latin_word():
    lines = wrap("Supercalifragilisticexpialidocious", 0.9, 20)
    assert len(lines) > 1
    assert "".join(lines) == "Supercalifragilisticexpialidocious"


def test_fit_text_shrinks_before_truncating():
    text = "华东区域新增客户四十二家，占全部新增客户的百分之五十八，表现好于预期。"
    fit = fit_text(text, 4.0, 1.4, 24, 3)
    assert not fit.truncated
    assert not fit.overflow
    assert fit.font_size <= 24
    assert "".join(fit.lines).replace(" ", "") == text.replace(" ", "")


def test_fit_text_truncates_at_floor():
    text = "这是一段非常长的文字" * 12
    fit = fit_text(text, 3.0, 0.6, 20, 2, min_size=12)
    assert fit.truncated
    assert len(fit.lines) == 2
    assert fit.lines[-1].endswith("…")


def test_fit_block_drops_overflow_items():
    items = [f"第{i}条要点，内容足够长需要折行处理" for i in range(1, 9)]
    fit = fit_block(items, 5.0, 1.2, 20, 4)
    assert fit.truncated
    assert fit.dropped > 0
    assert fit.total_lines <= 4
    assert fit.truncated or fit.dropped


def test_fit_block_fits_short_items():
    fit = fit_block(["华东新增 42 家", "客单价提升 9%"], 8.0, 3.0, 20, 6)
    assert not fit.truncated
    assert not fit.dropped
    assert fit.total_lines == 2


def test_fit_block_indent_reduces_usable_width():
    items = ["华东区域新增客户四十二家，占全部新增客户的百分之五十八"]
    plain = fit_block(items, 4.0, 3.0, 20, 6)
    indented = fit_block(items, 4.0, 3.0, 20, 6, indent_in=0.5)
    assert indented.total_lines >= plain.total_lines