#!/usr/bin/env python3
"""Place a knowledge-base layout into the running game (dry-run by default).

Usage:
    python tools/apply_design.py straight-belt-1x3 --anchor 40 40
    python tools/apply_design.py straight-belt-1x3 --anchor 40 40 --rotate 90 --execute
    python tools/apply_design.py straight-belt-1x3 --anchor 40 40 --execute --verify

The script only talks to the local bridge (ws/HTTP on 127.0.0.1:8765); it never
edits save files. ``--execute`` performs preflight, a single atomic batch, then
optionally re-reads the world and compares the placed cells.
"""
from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request

import kb

DEFAULT_URL = "http://127.0.0.1:8765"


def rpc(url: str, action: str, params: dict, timeout: float = 15.0) -> dict:
    payload = json.dumps({"action": action, "params": params}).encode("utf-8")
    req = urllib.request.Request(
        f"{url}/api/rpc", data=payload,
        headers={"Content-Type": "application/json"}, method="POST",
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def _fetch_runtime(url: str) -> dict:
    """Best-effort runtime facts used by the deployment policy."""
    runtime: dict = {"edition": "shapez-classic"}
    try:
        paused = rpc(url, "get_ai_paused", {}, timeout=5.0)
        runtime["paused"] = bool((paused.get("result") or {}).get("isPaused"))
    except Exception:
        runtime["paused"] = None
    try:
        state = rpc(url, "get_game_state", {}, timeout=8.0)
        result = state.get("result") or {}
        runtime["unlocked_buildings"] = result.get("unlockedBuildings") or []
        runtime["game_version"] = result.get("gameVersion")
    except Exception:
        pass
    try:
        up = rpc(url, "get_upgrades", {}, timeout=8.0)
        runtime["upgrade_tiers"] = (up.get("result") or {}).get("currentLevels") or {}
    except Exception:
        pass
    return runtime


def main() -> int:
    ap = argparse.ArgumentParser(description="Apply a knowledge layout to shapez")
    ap.add_argument("design_id")
    ap.add_argument("--anchor", nargs=2, type=int, default=[0, 0], metavar=("X", "Y"))
    ap.add_argument("--rotate", type=int, default=0, choices=[0, 90, 180, 270])
    ap.add_argument("--mirror", action="store_true", help="mirror on the X axis before rotating")
    ap.add_argument("--execute", action="store_true", help="actually place the entities")
    ap.add_argument("--allow-unverified", action="store_true", help="permit encoded_unverified designs")
    ap.add_argument("--allow-tunnels", action="store_true", help="permit layouts containing tunnels")
    ap.add_argument("--verify", action="store_true", help="re-read the world after placing")
    ap.add_argument("--url", default=DEFAULT_URL)
    args = ap.parse_args()

    record = kb.find_design(args.design_id)
    if record is None:
        print(f"design '{args.design_id}' not found", file=sys.stderr)
        return 1
    if record["layout"] is None:
        print("design has no layout.json", file=sys.stderr)
        return 1

    plan = kb.layout_to_entities(
        record["layout"], args.anchor[0], args.anchor[1], args.rotate, args.mirror
    )
    print(json.dumps({
        "entities": len(plan["entities"]),
        "size": plan["size"],
        "ports": plan["ports"],
        "warnings": plan["warnings"],
        "first": plan["entities"][:2],
    }, ensure_ascii=False, indent=2))

    runtime = _fetch_runtime(args.url)
    policy = kb.deployment_policy(
        record, runtime,
        allow_unverified=args.allow_unverified,
        allow_tunnels=args.allow_tunnels,
    )
    print("policy: " + json.dumps({**policy, "runtime": runtime}, ensure_ascii=False, indent=2))

    if not args.execute:
        print("\ndry-run only (add --execute to place)")
        return 0
    if not policy["allowed"]:
        print("deployment blocked by policy", file=sys.stderr)
        return 1

    try:
        pre = rpc(args.url, "preflight_check", {"entities": plan["entities"]})
    except (urllib.error.URLError, TimeoutError) as exc:
        print(f"bridge unreachable: {exc}", file=sys.stderr)
        return 1
    if not pre.get("success") or not (pre.get("result") or {}).get("valid"):
        print(f"preflight failed: {json.dumps(pre, ensure_ascii=False)}", file=sys.stderr)
        return 1

    res = rpc(args.url, "execute_batch", {"entities": plan["entities"]})
    print(f"execute: {json.dumps(res, ensure_ascii=False)}")
    if not res.get("success"):
        return 1

    if args.verify:
        state = rpc(args.url, "get_game_state", {})
        entities = (state.get("result") or {}).get("entities", [])
        report = kb.compare_area(
            record["layout"], entities,
            args.anchor[0], args.anchor[1], args.rotate, args.mirror,
        )
        print(f"verify: {json.dumps(report, ensure_ascii=False, indent=2)}")
        if not report["ok"]:
            return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
