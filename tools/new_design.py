#!/usr/bin/env python3
"""Scaffold a new design directory with a valid (but empty) record.

Usage:
    python tools/new_design.py stacker-3shape-9x2 \
        --category stacking --name "3-shape stacker (9x2)" \
        --width 9 --height 2 --source-url https://example/wiki --layout

Creates:
    knowledge/designs/<category>/<id>/design.json
    knowledge/designs/<category>/<id>/layout.json   (only with --layout)
    knowledge/designs/<category>/<id>/README.md
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import kb

README_TEMPLATE = """# {name}

- **id**: `{design_id}`
- **category**: {category}
- **footprint**: {w} x {h}
- **status**: {status}

## 用途

{purpose}

## 输入 / 输出

| 端口 | 物品 | 坐标 | 朝向 |
|---|---|---|---|
| 待填 | 待填 | 待填 | 待填 |

## 来源

- 页面：
- 作者：
- 获取日期：
- 许可：待核对

## 验证记录

| 日期 | 游戏版本 | 升级档位 | 结果 | 备注 |
|---|---|---|---|---|
"""


def main() -> int:
    ap = argparse.ArgumentParser(description="Scaffold a design record")
    ap.add_argument("design_id")
    ap.add_argument("--name", required=True)
    ap.add_argument("--category", required=True, choices=sorted(kb.CATEGORIES))
    ap.add_argument("--width", type=int, required=True)
    ap.add_argument("--height", type=int, required=True)
    ap.add_argument("--purpose", default="TODO: what problem does this design solve?")
    ap.add_argument("--source-url", default="TODO")
    ap.add_argument("--layout", action="store_true", help="also create a stub layout.json")
    args = ap.parse_args()

    design_dir = kb.DESIGNS_ROOT / args.category / args.design_id
    if design_dir.exists():
        print(f"already exists: {design_dir}")
        return 1
    design_dir.mkdir(parents=True)

    design = {
        "schema_version": "1.0",
        "id": args.design_id,
        "name": args.name,
        "category": [args.category],
        "game": {"edition": "shapez-classic", "version_constraints": "to-be-verified"},
        "purpose": args.purpose,
        "footprint": {"width": args.width, "height": args.height},
        "requirements": {
            "buildings": [],
            "building_variants": [],
            "minimum_upgrade_tiers": {},
            "unlock_level": None,
        },
        "ports": {"inputs": [], "outputs": []},
        "layout": {
            "file": "layout.json" if args.layout else None,
            "status": "encoded" if args.layout else "not_encoded",
        },
        "performance": {
            "input_rate_per_second": None,
            "output_rate_per_second": None,
            "bottlenecks": [],
            "measurement_conditions": None,
        },
        "source": [
            {
                "title": args.name,
                "url": args.source_url,
                "author": None,
                "retrieved_at": None,
                "license": "verify-before-redistribution",
            }
        ],
        "assets": {"reference_images": []},
        "verification": {
            "status": "reference_only" if not args.layout else "encoded_unverified",
            "tested_game_version": None,
            "tested_upgrade_tiers": {},
            "test_date": None,
            "test_notes": [],
        },
    }
    (design_dir / "design.json").write_text(
        json.dumps(design, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )

    if args.layout:
        layout = {
            "layout_schema_version": "1.0",
            "coordinate_system": "integer-grid-top-left-y-down",
            "size": {"width": args.width, "height": args.height},
            "objects": [],
            "tunnel_pairs": [],
            "ports": {"inputs": [], "outputs": []},
            "notes": ["stub: fill objects before marking verification.status=tested"],
        }
        (design_dir / "layout.json").write_text(
            json.dumps(layout, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )

    (design_dir / "README.md").write_text(
        README_TEMPLATE.format(
            name=args.name, design_id=args.design_id, category=args.category,
            w=args.width, h=args.height, purpose=args.purpose,
            status=design["verification"]["status"],
        ),
        encoding="utf-8",
    )

    print(f"created {design_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
