#!/usr/bin/env python3
"""Validate every design record in knowledge/designs.

Usage:
    python tools/validate_knowledge.py            # all designs
    python tools/validate_knowledge.py --design straight-belt-1x3
    python tools/validate_knowledge.py --json     # machine readable

Exit code: 0 = no errors (warnings allowed), 1 = at least one error.
"""
from __future__ import annotations

import argparse
import json
import sys

import kb


def main() -> int:
    ap = argparse.ArgumentParser(description="Validate shapez AI knowledge records")
    ap.add_argument("--design", help="only validate this design id")
    ap.add_argument("--json", action="store_true", help="print JSON report")
    args = ap.parse_args()

    if args.design:
        record = kb.find_design(args.design)
        records = [record] if record else []
        if not records:
            print(f"design '{args.design}' not found under {kb.DESIGNS_ROOT}", file=sys.stderr)
            return 1
    else:
        records = kb.all_designs()

    report = []
    has_error = False
    for record in records:
        result = kb.validate_record(record)
        if result["errors"]:
            has_error = True
        name = record["dir"].name
        report.append({"design": name, **result})
        if not args.json:
            state = "FAIL" if result["errors"] else ("WARN" if result["warnings"] else "OK")
            print(f"[{state}] {name}")
            for err in result["errors"]:
                print(f"    error: {err}")
            for warn in result["warnings"]:
                print(f"    warn : {warn}")

    if args.json:
        print(json.dumps({"designs": report, "ok": not has_error}, ensure_ascii=False, indent=2))
    else:
        total = len(report)
        print(f"\n{total} design(s) checked, errors: {'yes' if has_error else 'no'}")
    return 1 if has_error else 0


if __name__ == "__main__":
    raise SystemExit(main())
