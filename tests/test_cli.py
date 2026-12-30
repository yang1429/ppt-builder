from __future__ import annotations

import importlib.util
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = Path(__file__).resolve().parent / "fixtures"


def _cli():
    spec = importlib.util.spec_from_file_location("build_cli", ROOT / "scripts" / "build.py")
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


def _run(capsys, argv):
    code = _cli().main(argv)
    payload = json.loads(capsys.readouterr().out)
    return code, payload


def test_templates_returns_chinese_names_and_preview_urls(capsys):
    code, payload = _run(capsys, ["templates"])

    assert code == 0
    assert payload["ok"] is True
    assert set(payload["templates"]) == {"清爽蓝白", "沉稳炭灰", "简约深蓝"}
    details = {item["id"]: item for item in payload["details"]}
    for tid in ("清爽蓝白", "沉稳炭灰", "简约深蓝"):
        item = details[tid]
        assert item["name"] == tid
        assert Path(item["preview"]).is_absolute()
        assert Path(item["preview"]).is_file()
        assert item["preview_url"].startswith("computer:///")
        assert item["preview_url"].endswith(f"/previews/{tid}.png")


def test_check_returns_readable_outline_for_confirmation(capsys):
    code, payload = _run(capsys, ["check", str(FIXTURES / "清爽蓝白.json")])

    assert code == 0
    assert payload["ok"] is True
    assert payload["confirm_required"] is True
    assert payload["cost_if_confirmed"] == 1
    assert payload["charged"] is False
    assert payload["charge"] is None
    assert "cost" not in payload
    assert "提问" in payload["confirm_hint"]
    assert payload["slides"] == 13

    outline = payload["outline"]
    assert outline["title"] == "2026 Q3 经营复盘"
    assert len(outline["slides"]) == 13
    first, second = outline["slides"][0], outline["slides"][1]
    assert first == {
        "n": 1,
        "type": "cover",
        "headline": "Q3 营收同比增长 18%，毛利率承压",
        "sub": "2026 年第三季度经营复盘",
    }
    assert second["type"] == "content"
    assert second["points"]
    assert "schema_version" not in first
    assert "index" not in first


def test_check_keeps_chart_data_in_outline(capsys):
    _code, payload = _run(capsys, ["check", str(FIXTURES / "清爽蓝白.json")])

    visual_page = next(
        page for page in payload["outline"]["slides"] if page.get("visual", {}).get("kind") == "pie"
    )
    assert len(visual_page["visual"]["categories"]) == 4
    assert visual_page["visual"]["series"][0]["values"] == [58, 24, 13, 5]
    assert visual_page["source"]


def test_build_without_confirm_writes_nothing(capsys, tmp_path):
    target = tmp_path / "deck.pptx"

    code, payload = _run(capsys, ["build", str(FIXTURES / "清爽蓝白.json"), "-o", str(target)])

    assert code == 1
    assert payload["ok"] is False
    assert payload["code"] == "CONFIRM_REQUIRED"
    assert payload["cost_if_confirmed"] == 1
    assert payload["charged"] is False
    assert payload["charge"] is None
    assert "未扣" in payload["message"]
    assert payload["slides"] == 13
    assert not target.exists()


def test_build_with_confirm_writes_file(capsys, tmp_path):
    target = tmp_path / "deck.pptx"

    code, payload = _run(
        capsys,
        ["build", str(FIXTURES / "清爽蓝白.json"), "-o", str(target), "--no-qa", "--confirm"],
    )

    assert code == 0
    assert payload["ok"] is True
    assert payload["cost"] == 1
    assert payload["charge"] == {"credits": 1, "status": "due"}
    assert payload["deliverables"] == [str(target.resolve())]
    assert target.exists()
    assert target.stat().st_size > 0


def test_build_reports_real_errors_before_asking_for_confirmation(capsys, tmp_path):
    outline = json.loads((FIXTURES / "清爽蓝白.json").read_text(encoding="utf-8"))
    outline["template_id"] = "missing-template"
    broken = tmp_path / "broken.json"
    broken.write_text(json.dumps(outline, ensure_ascii=False), encoding="utf-8")

    code, payload = _run(capsys, ["build", str(broken), "-o", str(tmp_path / "deck.pptx")])

    assert code == 1
    assert payload["code"] == "UNKNOWN_TEMPLATE"
    assert not (tmp_path / "deck.pptx").exists()