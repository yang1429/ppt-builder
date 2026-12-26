from __future__ import annotations

import importlib.util
import json
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def _load_gather():
    spec = importlib.util.spec_from_file_location("gather", ROOT / "scripts" / "gather.py")
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


gather = _load_gather()


def _make_docx(path: Path, text: str) -> None:
    body = f"<w:document><w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body></w:document>"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("word/document.xml", body)


def _make_pptx(path: Path, slides: int) -> None:
    with zipfile.ZipFile(path, "w") as archive:
        for i in range(1, slides + 1):
            archive.writestr(f"ppt/slides/slide{i}.xml", "<p:sld/>")


def _populate(root: Path) -> None:
    (root / "讲义.md").write_text("数据库系统由四部分组成。", encoding="utf-8")
    (root / "数据.csv").write_text("a,b\n1,2\n", encoding="utf-8")
    (root / "教材.pdf").write_bytes(b"%PDF-1.4 fake")
    (root / "旧版.doc").write_bytes(b"\xd0\xcf\x11\xe0")
    _make_docx(root / "课标.docx", "数据库系统概述")
    _make_pptx(root / "参考课件.pptx", 3)
    (root / "images").mkdir()
    from PIL import Image

    Image.new("RGB", (800, 600), "white").save(root / "images" / "fig1.png")


def test_scan_mixed_material(tmp_path):
    _populate(tmp_path)
    result = gather.scan(tmp_path)

    assert result["ok"] is True
    assert result["count"] == 7

    files = {item["path"]: item for item in result["files"]}
    assert files["讲义.md"]["kind"] == "text"
    assert files["讲义.md"]["chars"] > 0
    assert files["讲义.md"]["needs_host_read"] is False

    assert files["课标.docx"]["kind"] == "docx"
    assert files["课标.docx"]["chars"] == len("数据库系统概述")

    assert files["参考课件.pptx"]["kind"] == "pptx"
    assert files["参考课件.pptx"]["pages"] == 3

    assert files["教材.pdf"]["kind"] == "pdf"
    assert files["教材.pdf"]["needs_host_read"] is True

    assert files["旧版.doc"]["kind"] == "legacy-office"
    assert files["旧版.doc"]["needs_host_read"] is True

    image = files["images/fig1.png"]
    assert image["kind"] == "image"
    assert (image["width"], image["height"]) == (800, 600)

    assert result["by_kind"]["text"] == 2
    assert any("PDF" in note for note in result["notes"])


def test_scan_missing_root(tmp_path):
    result = gather.scan(tmp_path / "nope")

    assert result["ok"] is False
    assert result["code"] == "NOT_FOUND"


def test_scan_empty_directory(tmp_path):
    result = gather.scan(tmp_path)

    assert result["ok"] is True
    assert result["count"] == 0
    assert any("空" in note for note in result["notes"])


def test_main_writes_manifest(tmp_path, capsys):
    _populate(tmp_path)
    out = tmp_path / ".draft" / "deck-sources.json"

    code = gather.main([str(tmp_path), "--out", str(out)])

    assert code == 0
    payload = json.loads(out.read_text(encoding="utf-8"))
    assert payload["count"] == 7
    assert json.loads(capsys.readouterr().out)["ok"] is True
