#!/usr/bin/env python3
"""扫描素材目录，输出文件清单 JSON。

只描述文件（类型、体量、页数、图片尺寸），不抽正文、不改文件、不联网。
宿主拿到清单后自己读正文，把事实写进 `.draft/<deck>-sources.md` 的溯源表。
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path

MAX_FILES = 200
MAX_TEXT_BYTES = 512 * 1024
SKIP_DIRS = {".git", ".draft", "__pycache__", "node_modules"}

TEXT_EXT = {".md", ".markdown", ".txt", ".csv", ".tsv", ".json", ".yaml", ".yml"}
LEGACY_DOC_EXT = {".doc", ".xls", ".ppt"}
IMAGE_EXT = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif"}


def _utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass


def _decode(raw: bytes) -> str | None:
    for encoding in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return None


def _text_chars(path: Path) -> int | None:
    try:
        raw = path.read_bytes()[:MAX_TEXT_BYTES]
    except OSError:
        return None
    text = _decode(raw)
    return None if text is None else len(text)


def _docx_chars(path: Path) -> int | None:
    try:
        with zipfile.ZipFile(path) as archive:
            xml = archive.read("word/document.xml").decode("utf-8", "ignore")
    except (KeyError, OSError, zipfile.BadZipFile):
        return None
    return sum(len(run) for run in re.findall(r"<w:t[^>]*>([^<]*)</w:t>", xml))


def _zip_count(path: Path, pattern: str) -> int | None:
    try:
        with zipfile.ZipFile(path) as archive:
            return len([n for n in archive.namelist() if re.fullmatch(pattern, n)])
    except (OSError, zipfile.BadZipFile):
        return None


def _image_size(path: Path) -> tuple[int, int] | None:
    try:
        from PIL import Image
    except ImportError:
        return None
    try:
        with Image.open(path) as image:
            return image.size
    except Exception:
        return None


def describe(path: Path, root: Path) -> dict:
    suffix = path.suffix.lower()
    try:
        size = path.stat().st_size
    except OSError:
        size = 0
    item: dict = {
        "path": path.relative_to(root).as_posix(),
        "kind": "other",
        "bytes": size,
        "chars": None,
        "pages": None,
        "width": None,
        "height": None,
        "needs_host_read": True,
        "note": "",
    }

    if suffix in TEXT_EXT:
        item["kind"] = "text"
        item["chars"] = _text_chars(path)
        item["needs_host_read"] = False
        item["note"] = "纯文本，可直接读"
    elif suffix == ".docx":
        item["kind"] = "docx"
        item["chars"] = _docx_chars(path)
        item["needs_host_read"] = False
        item["note"] = "正文需打开读取，这里只给体量"
    elif suffix == ".pptx":
        item["kind"] = "pptx"
        item["pages"] = _zip_count(path, r"ppt/slides/slide\d+\.xml")
        item["needs_host_read"] = False
        item["note"] = "pages 为幻灯片数"
    elif suffix in {".xlsx", ".xlsm"}:
        item["kind"] = "xlsx"
        item["pages"] = _zip_count(path, r"xl/worksheets/sheet\d+\.xml")
        item["note"] = "不抽单元格，pages 为工作表数，需宿主读取数据"
    elif suffix == ".pdf":
        item["kind"] = "pdf"
        item["note"] = "PDF 不抽正文，需宿主读取（扫描件需 OCR 能力）"
    elif suffix in IMAGE_EXT:
        item["kind"] = "image"
        item["needs_host_read"] = False
        size_wh = _image_size(path)
        if size_wh:
            item["width"], item["height"] = size_wh
        item["note"] = "可作 content 页配图，宽度建议 ≥ 600px"
    elif suffix in LEGACY_DOC_EXT:
        item["kind"] = "legacy-office"
        item["note"] = "旧版 Office 格式，需宿主或用户先另存为新格式"
    else:
        item["note"] = "未识别类型，需宿主自行判断"

    return item


def scan(root: Path) -> dict:
    if not root.exists():
        return {"ok": False, "code": "NOT_FOUND", "message": f"素材目录不存在: {root}"}
    if not root.is_dir():
        return {"ok": False, "code": "NOT_DIRECTORY", "message": f"不是目录: {root}"}

    files: list[Path] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file():
            continue
        if any(part in SKIP_DIRS for part in path.relative_to(root).parts[:-1]):
            continue
        files.append(path)

    truncated = len(files) > MAX_FILES
    files = files[:MAX_FILES]

    items = [describe(path, root) for path in files]
    by_kind: dict[str, int] = {}
    for item in items:
        by_kind[item["kind"]] = by_kind.get(item["kind"], 0) + 1

    notes = []
    if truncated:
        notes.append(f"文件超过 {MAX_FILES} 个，只列出前 {MAX_FILES} 个，先筛出教材/讲义/数据")
    if any(item["kind"] == "pdf" for item in items):
        notes.append("PDF 未抽正文，扫描件需要 OCR；读完把事实补进溯源表")
    if not items:
        notes.append("目录为空，按“仅主题”处理，需要用户确认无素材降级")

    return {
        "ok": True,
        "root": str(root.resolve()),
        "count": len(items),
        "by_kind": by_kind,
        "files": items,
        "notes": notes,
    }


def main(argv: list[str] | None = None) -> int:
    _utf8()
    parser = argparse.ArgumentParser(prog="scripts/gather.py")
    parser.add_argument("root", help="素材目录")
    parser.add_argument("--out", help="把清单写到该路径（UTF-8）")
    args = parser.parse_args(argv)

    result = scan(Path(args.root))
    payload = json.dumps(result, ensure_ascii=False, indent=2)

    if result.get("ok") and args.out:
        target = Path(args.out)
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(payload + "\n", encoding="utf-8")
        except OSError as exc:
            result = {"ok": False, "code": "WRITE_FAILED", "message": str(exc)}
            payload = json.dumps(result, ensure_ascii=False, indent=2)

    print(payload)
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    raise SystemExit(main())
