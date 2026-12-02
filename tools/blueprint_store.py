#!/usr/bin/env python3
"""Store and inspect shapez blueprint codes.

Blueprints are the game's own copy/paste format: select an area, save it as a
blueprint, and shapez keeps the code. Keeping that code under version control is
what lets us reuse human designs without re-encoding every tile by hand.

Usage:
    python tools/blueprint_store.py add code.txt --name "3-shape stacker" --design-id stacker-3shape-9x2
    python tools/blueprint_store.py list
    python tools/blueprint_store.py show stacker-3shape-9x2

Layout:
    knowledge/blueprints/<slug>/blueprint.txt   raw code, byte-exact
    knowledge/blueprints/<slug>/meta.json       sha256, size, source, design ref
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import date
from pathlib import Path

KB_ROOT = Path(__file__).resolve().parents[1] / "knowledge"
BLUEPRINTS = KB_ROOT / "blueprints"

CODE_RE = re.compile(r"^[A-Za-z0-9+/=\s]+$")
MIN_LEN = 40
MAX_LEN = 4_000_000


def slugify(text: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return slug[:64] or "blueprint"


def _validate_code(code: str) -> str:
    stripped = code.strip()
    if len(stripped) < MIN_LEN:
        raise ValueError(f"blueprint code too short ({len(stripped)} chars)")
    if len(stripped) > MAX_LEN:
        raise ValueError("blueprint code too large")
    if not CODE_RE.match(stripped):
        raise ValueError("blueprint code contains unexpected characters (expected base64-like text)")
    return stripped


def add(code_path: Path, name: str, design_id: str = "", author: str = "", source: str = "") -> Path:
    code = _validate_code(code_path.read_text(encoding="utf-8", errors="strict"))
    slug = design_id or slugify(name)
    target = BLUEPRINTS / slug
    target.mkdir(parents=True, exist_ok=True)

    (target / "blueprint.txt").write_text(code + "\n", encoding="utf-8")
    meta = {
        "schema_version": "1.0",
        "id": slug,
        "name": name,
        "sha256": hashlib.sha256(code.encode("utf-8")).hexdigest(),
        "characters": len(code),
        "added_at": date.today().isoformat(),
        "design_ref": design_id or None,
        "source": {"author": author or None, "url": source or None, "license": "unknown"},
        "verification": {"applied_in_game": False, "note": "record what happens when you paste it"},
    }
    (target / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return target


def iter_blueprints():
    if not BLUEPRINTS.exists():
        return []
    items = []
    for meta_path in sorted(BLUEPRINTS.glob("*/meta.json")):
        try:
            meta = json.loads(meta_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        meta["path"] = meta_path.parent.name
        items.append(meta)
    return items


def main() -> int:
    ap = argparse.ArgumentParser(description="Manage stored shapez blueprints")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_add = sub.add_parser("add", help="store a blueprint code file")
    p_add.add_argument("code_file")
    p_add.add_argument("--name", required=True)
    p_add.add_argument("--design-id", default="")
    p_add.add_argument("--author", default="")
    p_add.add_argument("--source", default="")

    sub.add_parser("list", help="list stored blueprints")

    p_show = sub.add_parser("show", help="print metadata for one blueprint")
    p_show.add_argument("id")

    args = ap.parse_args()

    if args.cmd == "add":
        try:
            target = add(Path(args.code_file), args.name, args.design_id, args.author, args.source)
        except (OSError, ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        print(f"stored {target}")
        return 0

    if args.cmd == "list":
        items = iter_blueprints()
        if not items:
            print("no blueprints stored")
            return 0
        for item in items:
            print(f"{item['id']:40} {item['name']}  ({item['characters']} chars)")
        return 0

    if args.cmd == "show":
        for item in iter_blueprints():
            if item["id"] == args.id:
                print(json.dumps(item, ensure_ascii=False, indent=2))
                return 0
        print("not found", file=sys.stderr)
        return 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
