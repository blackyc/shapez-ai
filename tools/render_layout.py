#!/usr/bin/env python3
"""Render a design's layout.json into a standalone SVG preview.

Usage:
    python tools/render_layout.py straight-belt-1x3
    python tools/render_layout.py straight-belt-1x3 --out preview.svg
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import kb


def main() -> int:
    ap = argparse.ArgumentParser(description="Render a knowledge layout as SVG")
    ap.add_argument("design_id")
    ap.add_argument("--out", help="output path (default: <design dir>/preview.svg)")
    args = ap.parse_args()

    record = kb.find_design(args.design_id)
    if record is None:
        print(f"design '{args.design_id}' not found under {kb.DESIGNS_ROOT}", file=sys.stderr)
        return 1
    if record["layout"] is None:
        print(f"design '{args.design_id}' has no layout.json", file=sys.stderr)
        return 1

    svg = kb.render_svg(record)
    out = Path(args.out) if args.out else record["dir"] / "preview.svg"
    out.write_text(svg, encoding="utf-8")
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
