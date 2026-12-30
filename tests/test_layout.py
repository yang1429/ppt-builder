from __future__ import annotations

import json
from pathlib import Path

import pytest

from engine.constants import PAGE_H, PAGE_W
from engine.errors import EngineError
from engine.layout import (
    Box,
    PageLayout,
    Slot,
    Theme,
    available_templates,
    check_template,
    load_template,
)

# 开源版内置三套；其余三套属于 Pro 模板包，只由宿主经 PQ_TEMPLATE_DIRS 注入
TEMPLATES = (
    "清爽蓝白",
    "沉稳炭灰",
    "简约深蓝",
)

PRO_TEMPLATES = Path(__file__).resolve().parents[2] / "host" / "templates"


def test_available_templates():
    assert set(available_templates()) >= set(TEMPLATES)


def test_builtin_templates_use_chinese_names_and_have_previews():
    root = Path(__file__).resolve().parents[1]
    for tid in TEMPLATES:
        meta = json.loads((root / "templates" / tid / "meta.json").read_text(encoding="utf-8"))
        assert meta["id"] == tid
        assert meta["name"] == tid
        assert (root / "previews" / f"{tid}.png").is_file()


@pytest.mark.skipif(not PRO_TEMPLATES.is_dir(), reason="未检出 Pro 模板包")
def test_pro_template_pack_injected(monkeypatch):
    monkeypatch.setenv("PQ_TEMPLATE_DIRS", str(PRO_TEMPLATES))
    names = set(available_templates())
    assert set(TEMPLATES) <= names
    assert {"极简·灰度", "雾彩·淡雅", "水墨·留白"} <= names


@pytest.mark.parametrize("template_id", TEMPLATES)
def test_every_template_loads_and_is_inside_safe_area(template_id):
    template = load_template(template_id)
    assert template.meta["id"] == template_id
    assert template.pages
    margin = template.theme.margin_in
    for page_type, layout in template.pages.items():
        assert layout.page_type == page_type
        for slot in layout.slots.values():
            assert slot.x >= margin - 0.01, (page_type, slot.name)
            assert slot.y >= margin - 0.01, (page_type, slot.name)
            assert slot.x + slot.w <= PAGE_W - margin + 0.01, (page_type, slot.name)
            assert slot.y + slot.h <= PAGE_H - margin + 0.01, (page_type, slot.name)


@pytest.mark.parametrize("template_id", TEMPLATES)
def test_template_slots_do_not_overlap(template_id):
    template = load_template(template_id)
    for page_type, layout in template.pages.items():
        slots = list(layout.slots.values())
        for i, first in enumerate(slots):
            for second in slots[i + 1:]:
                a, b = first.box, second.box
                overlap = not (
                    a.right <= b.x + 0.01
                    or b.right <= a.x + 0.01
                    or a.bottom <= b.y + 0.01
                    or b.bottom <= a.y + 0.01
                )
                assert not overlap, (template_id, page_type, first.name, second.name)


def test_theme_defaults_and_required_colors():
    theme = Theme.from_dict({"colors": {"primary": "#112233"}})
    assert theme.colors["primary"] == "#112233"
    assert theme.colors["accent"] == "#000000"
    assert theme.fonts["title"] == "Microsoft YaHei"
    assert theme.palette


def test_unknown_template_raises():
    with pytest.raises(EngineError) as exc:
        load_template("does-not-exist")
    assert exc.value.code == "UNKNOWN_TEMPLATE"


def test_slot_outside_safe_area_rejected():
    layout = PageLayout(
        page_type="content",
        slots={
            "title": Slot("title", 0.1, 0.2, 4.0, 0.8),
            "points": Slot("points", 0.6, 1.5, 4.0, 3.0),
        },
    )
    with pytest.raises(EngineError) as exc:
        check_template(layout, Theme.from_dict({}))
    assert exc.value.code == "TEMPLATE_INVALID"


def test_overlapping_slots_rejected():
    layout = PageLayout(
        page_type="content",
        slots={
            "title": Slot("title", 0.8, 0.7, 8.0, 0.9),
            "points": Slot("points", 1.0, 1.0, 8.0, 3.0),
        },
    )
    with pytest.raises(EngineError) as exc:
        check_template(layout, Theme.from_dict({}))
    assert exc.value.code == "TEMPLATE_INVALID"


def test_missing_required_slot_rejected():
    layout = PageLayout(page_type="data", slots={"title": Slot("title", 0.8, 0.7, 8.0, 0.9)})
    with pytest.raises(EngineError) as exc:
        check_template(layout, Theme.from_dict({}))
    assert "chart" in exc.value.message


def test_box_edges():
    box = Box(1, 2, 3, 4)
    assert box.right == 4
    assert box.bottom == 6