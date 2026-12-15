from __future__ import annotations

import pytest

from engine.charts import choose_chart, fit_table

MAX_LINES = 2


def test_chart_selection():
    assert choose_chart("bar", 4) == "bar"
    assert choose_chart("bar", 7) == "bar_horizontal"
    assert choose_chart("line", 12) == "line"
    assert choose_chart("pie", 5) == "pie"
    assert choose_chart("table", 3) == "table"


def test_table_widths_fill_the_box():
    plan = fit_table(["区域", "新增", "占比"], [["华东", 42, "46%"], ["华南", 18, "21%"]], 10.0, 4.0)
    assert sum(plan.col_widths) == pytest.approx(10.0, rel=1e-3)
    assert len(plan.row_heights) == 3
    assert plan.total_height <= 4.0
    assert not plan.overflow


def test_table_respects_minimum_row_height():
    plan = fit_table(["A", "B"], [["1", "2"]], 6.0, 3.0)
    assert all(height >= 0.34 for height in plan.row_heights)


def test_table_truncates_long_cells():
    header = ["项目", "说明"]
    rows = [["测试", "这是一段非常长的说明文字" * 8]]
    plan = fit_table(header, rows, 4.0, 2.0, font_size=10, min_size=10)
    assert plan.truncated
    assert all(len(cell) <= MAX_LINES for cell in plan.cell_lines[1])
    assert plan.cell_lines[1][1][-1].endswith("…")


def test_table_reports_overflow():
    header = ["A", "B"]
    rows = [[str(i), "数值"] for i in range(12)]
    plan = fit_table(header, rows, 3.0, 1.0, font_size=12)
    assert plan.overflow