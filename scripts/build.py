#!/usr/bin/env python3
"""Single entry point used by SKILL.md. Always prints JSON, never a traceback."""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.cli import run_build, run_check  # noqa: E402
from engine.errors import EngineError  # noqa: E402
from engine.layout import available_templates, find_template_path  # noqa: E402

GENERATION_COST = 1


def _utf8() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except Exception:
            pass


def _validator():
    path = Path(__file__).with_name("validate_pptx.py")
    spec = importlib.util.spec_from_file_location("validate_pptx", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("cannot load validate_pptx.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def run_smoke_qa(path: str) -> dict:
    report = _validator().validate(Path(path))
    return {
        "slides": report.get("slides", 0),
        "errors": report.get("errors", []),
        "warnings": report.get("warnings", []),
    }


def _computer_url(path: Path) -> str:
    posix = path.resolve().as_posix()
    if not posix.startswith("/"):
        posix = "/" + posix
    return f"computer://{posix}"


def template_details(ids: list[str]) -> list[dict]:
    """模板清单：中文名、适用场景、风格与封面预览图（绝对路径 + computer:// 链接）。"""
    details = []
    for tid in ids:
        path = find_template_path(tid)
        meta = {}
        if path is not None:
            try:
                meta = json.loads((path / "meta.json").read_text(encoding="utf-8"))
            except Exception:
                meta = {}
        builtin = ROOT / "previews" / f"{tid}.png"
        candidate = None
        if builtin.is_file():
            candidate = builtin
        elif path is not None and (path / "preview.png").is_file():
            candidate = path / "preview.png"
        details.append({
            "id": tid,
            "name": meta.get("name") or tid,
            "scene": meta.get("scene") or "",
            "personality": meta.get("personality") or "",
            "preview": str(candidate.resolve()) if candidate else None,
            "preview_url": _computer_url(candidate) if candidate else None,
        })
    return details


def main(argv: list[str] | None = None) -> int:
    _utf8()
    parser = argparse.ArgumentParser(prog="scripts/build.py")
    sub = parser.add_subparsers(dest="command", required=True)

    check = sub.add_parser("check")
    check.add_argument("outline")

    build = sub.add_parser("build")
    build.add_argument("outline")
    build.add_argument("-o", "--output")
    build.add_argument("--no-qa", action="store_true")
    build.add_argument(
        "--confirm",
        action="store_true",
        help="用户已确认页数与消耗次数；缺少时只返回 CONFIRM_REQUIRED，不写文件",
    )

    sub.add_parser("templates")

    args = parser.parse_args(argv)
    try:
        if args.command == "templates":
            ids = available_templates()
            result = {"ok": True, "code": "OK", "templates": ids,
                      "details": template_details(ids)}
        elif args.command == "check":
            result = run_check(Path(args.outline))
            result["charged"] = False
            result["confirm_required"] = bool(result.get("ok"))
            if result["confirm_required"]:
                result["cost_if_confirmed"] = GENERATION_COST
                result["confirm_hint"] = (
                    "把 outline 逐页列给用户（标题、要点、图表/表格数据），"
                    f"说明确认后才扣 {GENERATION_COST} 次、当前未扣；"
                    "然后用提问收尾：先改哪几页，还是确认扣次生成；"
                    "得到明确确认后再 build --confirm"
                )
            result["charge"] = None
        else:
            preview = run_check(Path(args.outline))
            if not preview.get("ok"):
                result = preview
            elif not args.confirm:
                result = {
                    "ok": False,
                    "code": "CONFIRM_REQUIRED",
                    "message": (
                        f"可生成 {preview.get('slides', 0)} 页；"
                        f"确认后将消耗 {GENERATION_COST} 次，当前未扣、未生成文件"
                    ),
                    "hint": (
                        "先跑 check，把返回的 outline 逐页列给用户，说明确认后才扣；"
                        "再用提问收尾（先改哪几页 / 是否确认生成），"
                        "得到明确确认后在 build 命令末尾加 --confirm 重跑"
                    ),
                    "confirm_required": True,
                    "cost_if_confirmed": GENERATION_COST,
                    "charged": False,
                    "slides": preview.get("slides", 0),
                    "template": preview.get("template"),
                    "warnings": preview.get("warnings", []),
                }
            else:
                result = run_build(Path(args.outline), args.output)
                if result.get("ok") and not args.no_qa:
                    qa = run_smoke_qa(result["file"])
                    result["qa"] = qa
                    if qa["errors"]:
                        result["ok"] = False
                        result["code"] = "QA_FAILED"
                        result["message"] = "文件已生成，但未通过结构质检"
                        result["hint"] = "根据 qa.errors 修正后重跑；不要把这个文件交付给用户"
                result["cost"] = GENERATION_COST
                result["deliverables"] = [result["file"]] if result.get("ok") else []
    except EngineError as exc:
        result = exc.to_dict()
    except Exception as exc:  # noqa: BLE001
        result = {
            "ok": False,
            "code": "INTERNAL",
            "message": f"内部错误: {exc}",
            "hint": "把这条信息反馈给维护者，不要重试同一份大纲",
        }

    if args.command == "build":
        charged = bool(result.get("ok")) and bool(result.get("deliverables"))
        result["charge"] = (
            {"credits": GENERATION_COST, "status": "due"} if charged else None
        )

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0 if result.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())