"""
Goal detection for shapez AI.

Turns raw game telemetry into an explicit, ordered task list. shapez has exactly
two kinds of acceptance criteria:

* level goals   — deliver N of a shape (or reach a rate in throughput mode)
* hub upgrades  — deliver a bundle of shapes to buy the next tier

Both are represented here so planners/agents do not have to re-derive them.

Author: Shapez AI contributors
License: Apache License 2.0
"""

from __future__ import annotations

from typing import Any, Dict, List, Optional


def _upgrade_steps(upgrades: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not upgrades:
        return []
    levels = upgrades.get("currentLevels") or {}
    can_unlock = upgrades.get("canUnlock") or {}
    requirements = upgrades.get("requirements") or {}

    steps: List[Dict[str, Any]] = []
    for key in sorted(requirements):
        req = requirements.get(key) or {}
        if req.get("maxLevel"):
            continue
        tier = req.get("tier")
        items = req.get("required") or []
        steps.append({
            "id": f"upgrade-{key}-{tier}",
            "type": "upgrade",
            "key": key,
            "tier": tier,
            "current_level": levels.get(key, 0),
            "requirements": items,
            "total_amount": sum(int(i.get("amount", 0)) for i in items),
            "unlockable": bool(can_unlock.get(key)),
            "improvement": req.get("improvement"),
        })
    return steps


def detect_objectives(
    state: Optional[Dict[str, Any]],
    upgrades: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Return the ordered objectives for the current save.

    ``state`` is the payload of ``get_game_state``; ``upgrades`` is the payload of
    ``get_upgrades``. Missing data is reported as ``unknown`` rather than guessed.
    """
    state = state or {}
    goal = state.get("goal") or {}
    shape = goal.get("shape") or ""
    required = goal.get("required")
    delivered = goal.get("delivered")

    objectives: List[Dict[str, Any]] = []
    if shape:
        throughput_only = bool(goal.get("throughputOnly"))
        remaining = None
        progress = None
        if isinstance(required, (int, float)) and isinstance(delivered, (int, float)):
            remaining = max(0, required - delivered)
            progress = round(min(1.0, delivered / required), 4) if required else None
        objectives.append({
            "id": f"level-{state.get('level', '?')}",
            "type": "level",
            "level": state.get("level"),
            "shape": shape,
            "required": required,
            "delivered": delivered,
            "remaining": remaining,
            "progress": progress,
            "throughput_only": throughput_only,
        })

    for step in _upgrade_steps(upgrades):
        objectives.append(step)

    for index, obj in enumerate(objectives):
        obj["priority"] = index

    level = next((o for o in objectives if o["type"] == "level"), None)
    next_upgrade = next((o for o in objectives if o["type"] == "upgrade"), None)

    return {
        "level": state.get("level"),
        "objectives": objectives,
        "primary": level,
        "suggested_next_upgrade": next_upgrade,
        "notes": _notes(level, next_upgrade),
    }


def _notes(level: Optional[Dict[str, Any]], upgrade: Optional[Dict[str, Any]]) -> List[str]:
    notes: List[str] = []
    if level and level.get("progress") is not None and level["progress"] < 1:
        notes.append(
            f"关卡目标 {level.get('shape')} 还差 {level.get('remaining')} 件"
        )
    if upgrade and not upgrade.get("unlockable"):
        notes.append(f"升级 {upgrade.get('key')} 暂不可购买（材料不足）")
    if upgrade and upgrade.get("unlockable"):
        notes.append(f"升级 {upgrade.get('key')} 已满足材料，可立即购买")
    return notes


def summarize(objectives: Dict[str, Any]) -> str:
    """One-line human readable summary, used by HUD/logs."""
    level = objectives.get("primary")
    if not level:
        return "无明确目标"
    if level.get("required") is None:
        return f"第 {level.get('level')} 关：{level.get('shape')}"
    return (
        f"第 {level.get('level')} 关：{level.get('shape')} "
        f"{level.get('delivered')}/{level.get('required')}"
    )
