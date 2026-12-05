"""Upgrade-tier goals: the library's other production driver besides levels.

The Hub stores everything delivered to it (get_upgrades -> storedShapes), and each
upgrade tier is unlocked once its required shapes are *in* that storage. So an
upgrade is satisfied by continuous supply of a shape the planner already knows how
to make - it is not a different kind of production, only a different goal source.

Why this exists: when a level target cannot be produced yet (multi-quadrant goals
that need the stacker cascade), the factory should keep earning upgrades instead of
sitting idle. Upgrades pay back immediately: belt and miner speed tiers shorten
every later line, processors and painting tiers are prerequisites for the levels
that need them.
"""

from typing import Any, Dict, Iterable, List, Optional

from .shape_analyzer import analyze_target_goal

# Speed tiers compound across every later line, so they are preferred when two
# requirements are equally cheap to finish.
KIND_PRIORITY = {"miner": 0, "belt": 1, "processors": 2, "painting": 3}


def parse_requirements(payload: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Flattens get_upgrades into one row per (kind, required shape)."""
    if not isinstance(payload, dict):
        return []
    requirements = payload.get("requirements") or {}
    stored = payload.get("storedShapes") or {}
    rows: List[Dict[str, Any]] = []
    for kind, spec in requirements.items():
        if not isinstance(spec, dict):
            continue
        for entry in spec.get("required") or []:
            shape = entry.get("shape")
            amount = int(entry.get("amount") or 0)
            if not shape or amount <= 0:
                continue
            have = int(stored.get(shape) or 0)
            rows.append({
                "kind": kind,
                "tier": spec.get("tier"),
                "shape": shape,
                "amount": amount,
                "stored": have,
                "deficit": max(0, amount - have),
            })
    return rows


def is_producible(shape: str, available_shapes: Iterable[str], has_color_patch: bool) -> bool:
    """True when the current planner can actually build a line for this shape.

    Only the veins that exist on this map count: a requirement naming a shape whose
    raw material is not on the map can never be supplied, so it must not be chosen.
    """
    veins = set(available_shapes)
    try:
        req = analyze_target_goal(shape)
    except Exception:
        return False
    if req.op_type == "assemble":
        return False
    if req.op_type in ("raw", "cut", "chain"):
        return req.raw_shape in veins
    if req.op_type in ("paint", "cut_and_paint", "mix_and_paint"):
        return has_color_patch and req.raw_shape in veins
    return False


def choose_upgrade_target(
    payload: Optional[Dict[str, Any]],
    available_shapes: Iterable[str],
    has_color_patch: bool,
) -> Optional[Dict[str, Any]]:
    """Picks the pending upgrade requirement that is cheapest to finish next.

    Cheapest = smallest remaining amount among the shapes this map can actually
    produce, tie-broken by KIND_PRIORITY so speed tiers land before cosmetics.
    """
    rows = [row for row in parse_requirements(payload) if row["deficit"] > 0]
    if not rows:
        return None
    feasible = [row for row in rows if is_producible(row["shape"], available_shapes, has_color_patch)]
    if not feasible:
        return None
    feasible.sort(key=lambda row: (row["deficit"], KIND_PRIORITY.get(row["kind"], 9)))
    return feasible[0]
