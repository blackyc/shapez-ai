#!/usr/bin/env python3
"""Ingest the design screenshot catalog JSONs in knowledge/inbox.

The inbox files describe diagrams (a PNG plus a one-line summary of what the layout
does), not executable layouts: they carry a category, a grid size and the components
they use, but no per-tile buildings. The planner therefore cannot deploy them
directly. What they are good for is (a) a searchable catalog so a human or the LLM
can find "there is a 10x2 three-shape stacker", and (b) evidence of which building
combinations real designs use, which is what the routing work tracks.

Usage:
    python tools/ingest_inbox.py            # write the catalog files
    python tools/ingest_inbox.py --check    # validate only, exit 1 on problems

Outputs:
    knowledge/design_catalog.json   merged, deduplicated, machine readable
    knowledge/design_catalog.md     grouped by category for humans/LLM prompts
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List

ROOT = Path(__file__).resolve().parents[1]
INBOX = ROOT / "knowledge" / "inbox"
CATALOG_JSON = ROOT / "knowledge" / "design_catalog.json"
CATALOG_MD = ROOT / "knowledge" / "design_catalog.md"

REQUIRED_DESIGN_KEYS = ("id", "file", "category", "size")
REQUIRED_SIZE_KEYS = ("width", "height")


def load_batches(inbox: Path) -> List[Dict[str, Any]]:
    batches = []
    for path in sorted(inbox.glob("*.json")):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except json.JSONDecodeError as exc:
            raise SystemExit(path.name + ": not valid JSON (" + str(exc) + ")")
        if not isinstance(data, dict) or "designs" not in data:
            raise SystemExit(path.name + ": missing a designs list")
        batches.append({"path": path, "data": data})
    return batches

def validate(batches: List[Dict[str, Any]]) -> List[str]:
    problems: List[str] = []
    seen: Dict[str, str] = {}
    for batch in batches:
        name = batch["path"].name
        data = batch["data"]
        if data.get("game") not in (None, "shapez"):
            problems.append(name + ": unexpected game " + repr(data.get("game")))
        for design in data.get("designs") or []:
            if not isinstance(design, dict):
                problems.append(name + ": design entry is not an object")
                continue
            missing = [key for key in REQUIRED_DESIGN_KEYS if key not in design]
            if missing:
                problems.append(name + ": design " + str(design.get("id")) + " missing " + str(missing))
                continue
            size = design.get("size") or {}
            if any(key not in size for key in REQUIRED_SIZE_KEYS):
                problems.append(name + ": design " + str(design["id"]) + " has no width/height")
            design_id = str(design["id"])
            if design_id in seen:
                problems.append(name + ": design id " + design_id + " already defined in " + seen[design_id])
            else:
                seen[design_id] = name
    return problems


def merge(batches: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    rows: Dict[str, Dict[str, Any]] = {}
    for batch in batches:
        data = batch["data"]
        for design in data.get("designs") or []:
            row = dict(design)
            row["id"] = str(design.get("id"))
            row["batch"] = data.get("batch")
            row["batch_file"] = batch["path"].name
            size = design.get("size") or {}
            row["width"] = int(size.get("width") or 0)
            row["height"] = int(size.get("height") or 0)
            row["tiles"] = row["width"] * row["height"]
            row["is_duplicate"] = bool(design.get("duplicate_of"))
            row.setdefault("key_components", [])
            rows[row["id"]] = row
    return sorted(rows.values(), key=lambda row: (str(row.get("category") or ""), row["id"]))


def render_markdown(rows: List[Dict[str, Any]]) -> str:
    lines = [
        "# 设计图录（由 knowledge/inbox 自动生成）",
        "",
        "这些条目描述的是截图里的布局图（尺寸 + 组成部件 + 一句话说明），不是可直接部署的",
        "design.json：图里没有逐格建筑坐标。用途是规划前检索「有没有现成的 10x2 三层堆叠器」，",
        "以及确认真实设计常用的部件组合（splitter + 地下带 + stacker）。",
        "",
    ]
    categories: Dict[str, List[Dict[str, Any]]] = {}
    for row in rows:
        categories.setdefault(str(row.get("category") or "uncategorised"), []).append(row)
    for category in sorted(categories):
        lines.append("## " + category + "（" + str(len(categories[category])) + " 个）")
        lines.append("")
        lines.append("| id | 文件 | 尺寸 | 部件 | 说明 |")
        lines.append("| --- | --- | --- | --- | --- |")
        for row in categories[category]:
            components = ", ".join(row.get("key_components") or []) or "-"
            summary = str(row.get("summary") or "").replace("|", "/")
            lines.append(
                "| " + row["id"] + " | " + str(row.get("file", "-")) + " | "
                + str(row["width"]) + "x" + str(row["height"]) + " | "
                + components + " | " + summary + " |"
            )
        lines.append("")
    return chr(10).join(lines).rstrip() + chr(10)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Merge the inbox design catalog JSONs")
    parser.add_argument("--check", action="store_true", help="validate only, do not write")
    args = parser.parse_args(argv)

    batches = load_batches(INBOX)
    if not batches:
        print("no inbox batches under " + str(INBOX))
        return 1
    problems = validate(batches)
    rows = merge(batches)
    print("batches=" + str(len(batches)) + " designs=" + str(len(rows)))
    for row in rows:
        print("  " + row["id"].rjust(4) + " " + str(row.get("category", "?")).ljust(10)
              + " " + str(row["width"]) + "x" + str(row["height"]) + "  " + str(row.get("file", "")))
    if problems:
        print("problems:")
        for problem in problems:
            print("  - " + problem)
        return 1
    if args.check:
        print("catalog is valid")
        return 0

    payload = {
        "schema_version": "1.0",
        "generated_by": "tools/ingest_inbox.py",
        "source": "knowledge/inbox/*.json",
        "count": len(rows),
        "designs": rows,
    }
    CATALOG_JSON.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + chr(10), encoding="utf-8")
    CATALOG_MD.write_text(render_markdown(rows), encoding="utf-8")
    print("wrote " + str(CATALOG_JSON.relative_to(ROOT)) + " and " + str(CATALOG_MD.relative_to(ROOT)))
    return 0


if __name__ == "__main__":
    sys.exit(main())

