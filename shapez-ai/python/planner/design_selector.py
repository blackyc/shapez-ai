"""Knowledge-base design selection for the autonomous planner (audit F1 / Phase 1).

The planner used to pick a resource patch, then hand the build to ConveyorRouter,
with the local knowledge base (knowledge/designs) completely unused. This module
turns the KB into a real input source:

    GameState + Goal + Unlocks + UpgradeTiers + Obstacles
        -> candidate designs, each with match reasons and mismatch reasons
        -> a deployable choice, or an explicit fallback to procedural generation

Design rules kept deliberately strict:
* every candidate carries why it matched and why it was rejected, so an
  incompatible design is never silently deployed;
* the KB is read through tools/kb.py (single source of truth for layout ->
  entities, deployment policy and area verification);
* the selector never talks to the game bridge. It returns data, main.py executes
  it and records design id / hash / anchor / rotate / verify into history.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple


def _import_kb():
    """Import the repository tools/kb.py module (returns None when unavailable)."""
    repo_root = Path(__file__).resolve().parents[3]
    tools_dir = str(repo_root / "tools")
    if tools_dir not in sys.path:
        sys.path.insert(0, tools_dir)
    try:
        import kb  # type: ignore
        return kb
    except Exception:  # pragma: no cover - the KB is optional at runtime
        return None


KB = _import_kb()

#: Machines a goal category needs before a design counts as a full line.
OP_MACHINES: Dict[str, Set[str]] = {
    "raw": {"miner"},
    "cut": {"miner", "cutter"},
    "chain": {"miner", "cutter", "rotater"},
    "paint": {"miner", "painter"},
    "mix_and_paint": {"miner", "mixer", "painter"},
    "cut_and_paint": {"miner", "cutter", "painter"},
}

DEFAULT_GAME_VERSION = "1.5.6"
DEFAULT_EDITION = "shapez-classic"

#: Layout port direction -> belt rotation that feeds the hub from that side.
DIRECTION_TO_ROTATION: Dict[str, int] = {"north": 0, "east": 90, "south": 180, "west": 270}


@dataclass
class RuntimeCompatibility:
    """Snapshot of everything that decides whether a design may run right now."""

    game_version: str = ""
    edition: str = ""
    unlocked_buildings: Set[str] = field(default_factory=set)
    upgrade_tiers: Dict[str, int] = field(default_factory=dict)
    mod_ids: List[str] = field(default_factory=list)
    occupied: Set[Tuple[int, int]] = field(default_factory=set)
    goal_shape: str = ""
    paused: bool = False
    level: int = 0
    hub: Optional[Tuple[int, int, int, int]] = None  # x, y, width, height
    #: ore item -> tiles carrying it (a miner must stand on one of them)
    patches: Dict[str, Set[Tuple[int, int]]] = field(default_factory=dict)

    @classmethod
    def from_game_state(
        cls,
        state: Optional[Dict[str, Any]],
        upgrades: Optional[Dict[str, Any]] = None,
        mod_ids: Optional[List[str]] = None,
        game_version: str = DEFAULT_GAME_VERSION,
        edition: str = DEFAULT_EDITION,
        paused: bool = False,
    ) -> "RuntimeCompatibility":
        state = state or {}
        occupied: Set[Tuple[int, int]] = set()
        for ent in state.get("entities") or []:
            if isinstance(ent, dict) and "x" in ent and "y" in ent:
                occupied.add((int(ent["x"]), int(ent["y"])))
        patches: Dict[str, Set[Tuple[int, int]]] = {}
        for patch in state.get("patches") or []:
            if not isinstance(patch, dict):
                continue
            item = patch.get("item")
            if not item or "tileX" not in patch or "tileY" not in patch:
                continue
            try:
                ox, oy = int(patch["tileX"]), int(patch["tileY"])
                size = int(patch.get("size", 1) or 1)
            except (TypeError, ValueError):
                continue
            tiles = patches.setdefault(str(item), set())
            for dx in range(max(size, 1)):
                for dy in range(max(size, 1)):
                    tiles.add((ox + dx, oy + dy))
        goal = state.get("goal") or {}
        hub = state.get("hub") or {}
        bounds = hub.get("bounds") if isinstance(hub.get("bounds"), dict) else hub
        hub_box = None
        if isinstance(bounds, dict) and "x" in bounds and "y" in bounds:
            hub_box = (
                int(bounds["x"]), int(bounds["y"]),
                int(bounds.get("w", bounds.get("width", 4))),
                int(bounds.get("h", bounds.get("height", 4))),
            )
        return cls(
            game_version=game_version,
            edition=edition,
            unlocked_buildings=set(state.get("unlockedBuildings") or []),
            upgrade_tiers=_coerce_tiers(upgrades),
            mod_ids=list(mod_ids or []),
            occupied=occupied,
            goal_shape=goal.get("shape", ""),
            paused=paused,
            level=int(state.get("level", 0) or 0),
            hub=hub_box,
            patches=patches,
        )

    def policy_runtime(self) -> Dict[str, Any]:
        return {
            "paused": self.paused,
            "edition": self.edition,
            "game_version": self.game_version,
            "unlocked_buildings": sorted(self.unlocked_buildings),
            "upgrade_tiers": dict(self.upgrade_tiers),
        }


def _coerce_tiers(upgrades: Optional[Dict[str, Any]]) -> Dict[str, int]:
    """Flatten the get_upgrades payload into {tier_key: level}."""
    if not upgrades:
        return {}
    source = upgrades.get("levels") or upgrades.get("upgrades") or upgrades.get("tiers")
    if source is None:
        source = {k: v for k, v in upgrades.items() if isinstance(v, (int, float))}
    tiers: Dict[str, int] = {}
    if isinstance(source, dict):
        for key, value in source.items():
            if isinstance(value, dict):
                value = value.get("level", value.get("tier", 0))
            try:
                tiers[str(key)] = int(value)
            except (TypeError, ValueError):
                continue
    return tiers


@dataclass
class DesignCandidate:
    """One KB design evaluated against the live runtime."""

    design_id: str
    name: str
    status: str
    layout_status: str
    footprint: Dict[str, int]
    score: float = 0.0
    matched: List[str] = field(default_factory=list)
    rejected: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    buildable: bool = False
    hashes: Dict[str, str] = field(default_factory=dict)
    record: Optional[Dict[str, Any]] = None

    def describe(self) -> str:
        verdict = "可部署" if self.buildable else "不可用"
        detail = "；".join(self.rejected) if self.rejected else "；".join(self.matched)
        return f"{self.design_id}（{verdict}，{self.status}/{self.layout_status}）: {detail}"


@dataclass
class SelectionResult:
    candidates: List[DesignCandidate] = field(default_factory=list)
    chosen: Optional[DesignCandidate] = None
    fallback_reason: str = ""
    notes: List[str] = field(default_factory=list)

    @property
    def used_knowledge_base(self) -> bool:
        return self.chosen is not None

    def summary(self) -> str:
        if self.chosen is not None:
            return f"复用知识库设计 {self.chosen.design_id}（{self.chosen.status}）"
        return f"回退程序化生成：{self.fallback_reason}"

    def history_payload(self) -> Dict[str, Any]:
        """Everything the decision history must remember about this selection."""
        payload: Dict[str, Any] = {
            "source": "kb" if self.chosen is not None else "procedural",
            "fallback_reason": self.fallback_reason,
            "candidates": [
                {
                    "design_id": c.design_id,
                    "status": c.status,
                    "score": round(c.score, 2),
                    "buildable": c.buildable,
                    "matched": list(c.matched),
                    "rejected": list(c.rejected),
                }
                for c in self.candidates[:5]
            ],
        }
        if self.chosen is not None:
            payload.update({
                "design_id": self.chosen.design_id,
                "design_hash": self.chosen.hashes,
                "design_status": self.chosen.status,
                "footprint": self.chosen.footprint,
                "matched": list(self.chosen.matched),
            })
        return payload


class DesignSelector:
    """Search the local knowledge base for a design that fits the current goal."""

    def __init__(self, kb_module=None):
        self.kb = kb_module if kb_module is not None else KB

    # -- discovery ---------------------------------------------------------
    def _entries(self) -> List[Dict[str, Any]]:
        if self.kb is None:
            return []
        try:
            return self.kb.search()
        except Exception:  # pragma: no cover - a corrupt index must not kill planning
            return []

    def _load(self, entry: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        try:
            record = self.kb.find_design(entry.get("id") or "")
        except Exception:
            return None
        if not record or not record.get("design"):
            return None
        return record

    # -- scoring -----------------------------------------------------------
    def _covers_goal(
        self,
        design: Dict[str, Any],
        goal_shape: str,
        requirement: Any,
    ) -> Tuple[bool, List[str], List[str]]:
        """Return (covers, matched_reasons, mismatch_reasons)."""
        matched: List[str] = []
        missing: List[str] = []
        declared_output = False
        for port in ((design.get("ports") or {}).get("outputs") or []):
            item = port.get("item")
            if item and item != "any" and goal_shape and item == goal_shape:
                declared_output = True
                matched.append(f"输出端口声明 item={item}")
        if declared_output:
            return True, matched, []

        # A design that declares a concrete output shape which is not the goal can
        # never satisfy it, even when its machinery covers the required operation:
        # the level6 cutter chain covers "raw (miner)" yet only emits Cu------.
        declared_items = [
            port.get("item")
            for port in ((design.get("ports") or {}).get("outputs") or [])
            if port.get("item") and port.get("item") != "any"
        ]
        if declared_items and goal_shape and goal_shape not in declared_items:
            missing.append(
                "输出形状不符：设计产出 " + ", ".join(declared_items) + "，目标 " + goal_shape
            )
            return False, matched, missing

        op_type = getattr(requirement, "op_type", "") or ""
        needed = OP_MACHINES.get(op_type, set())
        if not needed:
            needed = OP_MACHINES["raw"]
        buildings = set((design.get("requirements") or {}).get("buildings") or [])
        if op_type:
            absent = sorted(needed - buildings)
            if absent:
                missing.append(f"不覆盖目标工序 {op_type}：缺少 " + ", ".join(absent))
            else:
                matched.append(f"建筑覆盖目标工序 {op_type}（" + ", ".join(sorted(needed)) + "）")
                return True, matched, []
        overlap = sorted(needed & buildings)
        if overlap:
            matched.append("部分覆盖：" + ", ".join(overlap))
        return False, matched, missing

    def _anchor_collisions(
        self,
        record: Dict[str, Any],
        anchor: Tuple[int, int],
        rotate: int,
        mirror_x: bool,
        compat: RuntimeCompatibility,
    ) -> List[str]:
        try:
            built = self.kb.layout_to_entities(
                record.get("layout") or {}, anchor[0], anchor[1], rotate, mirror_x
            )
        except Exception as exc:
            return [f"layout 无法转换为指令: {exc}"]
        problems: List[str] = []
        hits: List[str] = []
        hub_hits: List[str] = []
        miner_hits: List[str] = []
        required_ore = ""
        for port in ((record.get("design") or {}).get("ports") or {}).get("inputs") or []:
            item = port.get("item")
            if item and item != "any":
                required_ore = str(item)
                break
        all_ore = set().union(*compat.patches.values()) if compat.patches else set()
        hub = compat.hub
        for ent in built.get("entities") or []:
            tile = (int(ent["x"]), int(ent["y"]))
            if tile in compat.occupied:
                hits.append(f"{tile[0]},{tile[1]}")
            if hub and hub[0] <= tile[0] < hub[0] + hub[2] and hub[1] <= tile[1] < hub[1] + hub[3]:
                hub_hits.append(f"{tile[0]},{tile[1]}")
            if str(ent.get("building")) == "miner":
                allowed = compat.patches.get(required_ore, set()) if required_ore else all_ore
                if allowed and tile not in allowed:
                    wanted = required_ore or "任何矿点"
                    miner_hits.append(f"{tile[0]},{tile[1]} 无{wanted}")
        if hub_hits:
            problems.append("与 Hub 重叠: " + ", ".join(hub_hits[:6]))
        if hits:
            problems.append("与地图已有建筑冲突: " + ", ".join(hits[:6]))
        if miner_hits:
            problems.append("矿工未落在矿点上: " + ", ".join(miner_hits[:6]))
        return problems

    # -- public API --------------------------------------------------------
    def select(
        self,
        goal_shape: str,
        compat: RuntimeCompatibility,
        requirement: Any = None,
        anchor: Optional[Tuple[int, int]] = None,
        rotate: int = 0,
        mirror_x: bool = False,
        allow_unverified: bool = True,
        max_candidates: int = 5,
    ) -> SelectionResult:
        result = SelectionResult()
        if self.kb is None:
            result.fallback_reason = "知识库模块不可用（tools/kb.py 未导入）"
            return result

        entries = self._entries()
        if not entries:
            result.fallback_reason = "知识库为空（knowledge/index.json 无设计）"
            return result

        policy_runtime = compat.policy_runtime()
        scored: List[DesignCandidate] = []
        for entry in entries:
            record = self._load(entry)
            if record is None:
                result.notes.append(f"{entry.get('id')}: design.json 无法加载，已跳过")
                continue
            design = record["design"]
            policy = self.kb.deployment_policy(
                record, policy_runtime, allow_unverified=allow_unverified, allow_tunnels=False
            )
            covers, matched, mismatch = self._covers_goal(design, goal_shape, requirement)
            rejected = list(policy.get("reasons") or []) + list(mismatch)
            if not covers and not mismatch:
                rejected.append("与目标形状无关")
            if anchor is not None and covers:
                rejected.extend(self._anchor_collisions(
                    record, anchor, rotate, mirror_x, compat
                ))

            score = 0.0
            score += 4.0 * len(matched)
            if covers:
                score += 6.0
            if (design.get("verification") or {}).get("status") == "tested":
                score += 3.0
            score -= 5.0 * len(rejected)
            footprint = (design.get("footprint") or {})
            candidate = DesignCandidate(
                design_id=str(design.get("id") or entry.get("id")),
                name=str(design.get("name") or ""),
                status=str((design.get("verification") or {}).get("status") or ""),
                layout_status=str((design.get("layout") or {}).get("status") or ""),
                footprint={
                    "width": int(footprint.get("width", 0) or 0),
                    "height": int(footprint.get("height", 0) or 0),
                },
                score=score,
                matched=matched,
                rejected=rejected,
                warnings=list(policy.get("warnings") or []),
                buildable=covers and not rejected,
                hashes=self._hashes(record),
                record=record,
            )
            scored.append(candidate)

        scored.sort(key=lambda c: c.score, reverse=True)
        result.candidates = scored[:max_candidates]
        deployable = [c for c in scored if c.buildable]
        if deployable:
            result.chosen = deployable[0]
            if anchor is None:
                result.notes.append("未指定落点：部署前需给出 anchor 以便做占用校验")
            return result

        if scored:
            closest = result.candidates[0]
            result.fallback_reason = (
                f"{len(scored)} 个设计均不兼容，最接近的 {closest.design_id} 被拒："
                + ("；".join(closest.rejected) or "未声明目标覆盖")
            )
        else:
            result.fallback_reason = "知识库中没有可解析的设计"
        return result

    def _hashes(self, record: Dict[str, Any]) -> Dict[str, str]:
        hashes: Dict[str, str] = {}
        design_dir = record.get("dir")
        if design_dir is None:
            return hashes
        for name in ("design.json", "layout.json"):
            path = Path(design_dir) / name
            if not path.exists():
                continue
            try:
                hashes[name] = self.kb.file_sha256(path)
            except Exception:
                continue
        return hashes

    def output_port(self, candidate: DesignCandidate) -> Optional[Dict[str, Any]]:
        """First declared output port of a design, with the belt rotation it needs.

        The rotation is what lets main.py pick a hub side the design can actually
        feed: a design that ends heading north must enter the hub from the south.
        """
        record = (candidate.record if candidate is not None else None) or {}
        ports = ((record.get("design") or {}).get("ports") or {}) or {}
        outputs = ports.get("outputs") or []
        if not outputs:
            return None
        port = dict(outputs[0])
        rotation = DIRECTION_TO_ROTATION.get(str(port.get("direction", "")).strip().lower())
        if rotation is None:
            return None
        port["rotation"] = rotation
        try:
            port["x"] = int(port.get("x", 0))
            port["y"] = int(port.get("y", 0))
        except (TypeError, ValueError):
            return None
        return port

    # -- deployment helpers ------------------------------------------------
    def build_entities(
        self,
        candidate: DesignCandidate,
        anchor: Tuple[int, int],
        rotate: int = 0,
        mirror_x: bool = False,
    ) -> Dict[str, Any]:
        """Turn the chosen design into execute_batch specs."""
        if candidate is None or candidate.record is None:
            return {"entities": [], "ports": {}, "size": {}, "warnings": ["no design chosen"]}
        return self.kb.layout_to_entities(
            candidate.record.get("layout") or {}, anchor[0], anchor[1], rotate, mirror_x
        )

    def verify_placement(
        self,
        candidate: DesignCandidate,
        entities: List[Dict[str, Any]],
        anchor: Tuple[int, int],
        rotate: int = 0,
        mirror_x: bool = False,
    ) -> Dict[str, Any]:
        """Compare the world against the design layout after deploying it."""
        if candidate is None or candidate.record is None:
            return {"ok": False, "warnings": ["no design chosen"]}
        try:
            return self.kb.compare_area(
                candidate.record.get("layout") or {}, entities,
                anchor[0], anchor[1], rotate, mirror_x,
            )
        except Exception as exc:
            return {"ok": False, "error": str(exc), "warnings": []}
