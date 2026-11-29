#!/usr/bin/env python3
"""Rebuild knowledge/index.json from the design directories.

Usage:
    python tools/build_index.py
"""
from __future__ import annotations

import json

import kb


def main() -> int:
    index = kb.build_index()
    kb.INDEX_FILE.write_text(
        json.dumps(index, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(f"wrote {kb.INDEX_FILE} ({len(index['designs'])} designs)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
