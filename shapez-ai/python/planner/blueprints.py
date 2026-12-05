"""Copy and paste factory designs ("blueprints").

The game ships a blueprint UI, but nothing in the running game object exposes a
usable library (the blueprint handlers are UI-only and the object graph is opaque),
so designs are captured and replayed through our own durable format. A blueprint is
a region-relative list of entity specs: paste it anywhere, rotate or mirror it, and
verify the pasted result tile by tile against the source region.

Why bother when the planner can generate a line from scratch: a verified line that
already delivers becomes a reusable asset. Copying it is deterministic, costs no
pathfinding, and the copy can be diffed against the original, which is exactly what
the knowledge base needs before it can claim a design is "tested".
"""

import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

from bridge.protocol import EntitySpec

BLUEPRINTS_ROOT = Path(__file__).resolve().parents[3] / "knowledge" / "blueprints"

_ROTATION_TO_DIR = {0: (0, -1), 90: (1, 0), 180: (0, 1), 270: (-1, 0)}


def _entity_tiles(entity: Dict[str, Any], sizes: Dict[str, Tuple[int, int]]) -> List[Tuple[int, int]]:
    """Footprint tiles of an entity, using the shared size table."""
    from planner.router import footprint_tiles

    return sorted(footprint_tiles(
        entity.get("building", ""), int(entity.get("x", 0)), int(entity.get("y", 0)),
        int(entity.get("rotation", 0)), entity.get("variant"),
    ))


# The Hub is part of the map, not of a design: capturing it would make every
# blueprint claim a 4x4 building the planner may not re-place.
EXCLUDED_BUILDINGS = ("hub", "SkHubBuilding")


class Blueprint:
    """A region-relative set of entity specs that can be pasted and diffed."""

    def __init__(self, name: str, origin: Tuple[int, int], entities: List[Dict[str, Any]],
                 meta: Optional[Dict[str, Any]] = None):
        self.name = name
        self.origin = (int(origin[0]), int(origin[1]))
        self.entities = entities
        self.meta = meta or {}

    # ---- capture -------------------------------------------------------
    @classmethod
    def capture(cls, name: str, entities: Iterable[Dict[str, Any]],
                boxes: Optional[Iterable[Tuple[int, int]]] = None,
                meta: Optional[Dict[str, Any]] = None,
                exclude: Iterable[str] = EXCLUDED_BUILDINGS) -> "Blueprint":
        """Capture every entity whose origin lies on one of 'boxes'.

        Coordinates are stored relative to the top-left of the captured region so
        the blueprint can be pasted anywhere.
        """
        wanted = {(int(x), int(y)) for x, y in (boxes or ())}
        skip = {str(b) for b in (exclude or ())}
        picked = [
            e for e in entities
            if (not wanted or (int(e.get("x", 0)), int(e.get("y", 0))) in wanted)
            and str(e.get("building")) not in skip
        ]
        if not picked:
            raise ValueError("no entities to capture")
        origin = (min(int(e["x"]) for e in picked), min(int(e["y"]) for e in picked))
        rel = []
        for e in picked:
            spec = {
                "building": e.get("building"),
                "x": int(e["x"]) - origin[0],
                "y": int(e["y"]) - origin[1],
                "rotation": int(e.get("rotation", 0)),
            }
            for key in ("rotationVariant", "variant", "layer"):
                if e.get(key) not in (None, "", 0, "default") or key == "variant":
                    spec[key] = e.get(key)
            rel.append(spec)
        return cls(name, origin, rel, meta)

    @classmethod
    def capture_around(cls, name: str, entities: Iterable[Dict[str, Any]],
                       center: Tuple[int, int], radius: int,
                       meta: Optional[Dict[str, Any]] = None,
                       exclude: Iterable[str] = EXCLUDED_BUILDINGS) -> "Blueprint":
        """Capture everything within a square radius of a centre tile."""
        cx, cy = int(center[0]), int(center[1])
        skip = {str(b) for b in (exclude or ())}
        picked = [
            e for e in entities
            if abs(int(e.get("x", 0)) - cx) <= radius and abs(int(e.get("y", 0)) - cy) <= radius
            and str(e.get("building")) not in skip
        ]
        return cls.capture(name, picked, meta=meta, exclude=exclude)

    # ---- transforms ----------------------------------------------------
    def transformed(self, rotate: int = 0, mirror_x: bool = False) -> "Blueprint":
        """Return a copy rotated (0/90/180/270, clockwise) and optionally mirrored.

        Rotation is applied before the mirror, and the result is normalised so the
        minimum coordinate is (0, 0) again.
        """
        rotate = int(rotate) % 360
        out: List[Dict[str, Any]] = []
        for e in self.entities:
            x, y = int(e["x"]), int(e["y"])
            if mirror_x:
                # Mirror across the region's vertical axis; width comes from the span.
                width = max(int(o["x"]) for o in self.entities)
                x = width - x
            for _ in range(rotate // 90):
                x, y = -y, x
            spec = dict(e)
            spec["x"], spec["y"] = x, y
            if mirror_x and e.get("rotation") is not None:
                spec["rotation"] = (180 - int(e["rotation"])) % 360
            spec["rotation"] = (int(spec.get("rotation", 0)) + rotate) % 360
            out.append(spec)
        min_x = min(int(e["x"]) for e in out)
        min_y = min(int(e["y"]) for e in out)
        for e in out:
            e["x"] -= min_x
            e["y"] -= min_y
        return Blueprint(self.name, (0, 0), out, dict(self.meta))

    # ---- paste ---------------------------------------------------------
    def to_specs(self, anchor: Tuple[int, int], rotate: int = 0,
                 mirror_x: bool = False) -> List[EntitySpec]:
        """Entity specs ready for execute_batch, anchored at 'anchor'."""
        blueprint = self.transformed(rotate=rotate, mirror_x=mirror_x)
        ax, ay = int(anchor[0]), int(anchor[1])
        specs: List[EntitySpec] = []
        for e in blueprint.entities:
            payload = {
                "building": e["building"],
                "x": ax + int(e["x"]),
                "y": ay + int(e["y"]),
                "rotation": int(e.get("rotation", 0)),
            }
            if e.get("rotationVariant") is not None:
                payload["rotationVariant"] = int(e["rotationVariant"])
            if e.get("variant") is not None:
                payload["variant"] = e["variant"]
            if e.get("layer") is not None:
                payload["layer"] = e["layer"]
            specs.append(EntitySpec(**payload))
        return specs

    def tiles(self, anchor: Tuple[int, int] = (0, 0)) -> List[Tuple[int, int]]:
        """Footprint tiles of every entity, absolute to 'anchor'."""
        from planner.router import footprint_tiles

        ax, ay = int(anchor[0]), int(anchor[1])
        tiles: List[Tuple[int, int]] = []
        for e in self.entities:
            tiles.extend(footprint_tiles(
                e["building"], ax + int(e["x"]), ay + int(e["y"]),
                int(e.get("rotation", 0)), e.get("variant"),
            ))
        return sorted(set(tiles))

    # ---- persistence ---------------------------------------------------
    def to_dict(self) -> Dict[str, Any]:
        return {
            "schema_version": 1,
            "name": self.name,
            "origin": {"x": self.origin[0], "y": self.origin[1]},
            "entity_count": len(self.entities),
            "meta": self.meta,
            "entities": self.entities,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "Blueprint":
        origin = data.get("origin") or {}
        return cls(
            data.get("name") or "blueprint",
            (int(origin.get("x", 0)), int(origin.get("y", 0))),
            list(data.get("entities") or []),
            dict(data.get("meta") or {}),
        )

    def save(self, root: Optional[Path] = None) -> Path:
        root = Path(root) if root else BLUEPRINTS_ROOT
        root.mkdir(parents=True, exist_ok=True)
        path = root / f"{self.name}.json"
        path.write_text(json.dumps(self.to_dict(), ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    @classmethod
    def load(cls, name: str, root: Optional[Path] = None) -> "Blueprint":
        root = Path(root) if root else BLUEPRINTS_ROOT
        path = root / f"{name}.json"
        return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))


def compare_blueprint(blueprint: Blueprint, entities: Iterable[Dict[str, Any]],
                      anchor: Tuple[int, int] = (0, 0)) -> Dict[str, Any]:
    """Diff a pasted region against the blueprint, tile by tile.

    Returns {"ok", "checked", "missing", "mismatched"}; a paste is only trusted when
    ok is True, because a partially placed factory looks healthy until it starves.
    """
    ax, ay = int(anchor[0]), int(anchor[1])
    expected = {
        (ax + int(e["x"]), ay + int(e["y"])): e for e in blueprint.entities
    }
    actual = {
        (int(e.get("x", 0)), int(e.get("y", 0))): e for e in entities
    }
    missing: List[str] = []
    mismatched: List[str] = []
    for tile, want in expected.items():
        have = actual.get(tile)
        if have is None:
            missing.append(f"{want['building']}@{tile[0]},{tile[1]}")
            continue
        if have.get("building") != want.get("building"):
            mismatched.append(
                f"{tile[0]},{tile[1]}: expected {want.get('building')}, found {have.get('building')}"
            )
        elif int(have.get("rotation", 0)) % 360 != int(want.get("rotation", 0)) % 360:
            mismatched.append(
                f"{tile[0]},{tile[1]}: {want.get('building')} rotation "
                f"{want.get('rotation')} -> {have.get('rotation')}"
            )
    return {
        "ok": not missing and not mismatched,
        "checked": len(expected),
        "missing": missing,
        "mismatched": mismatched,
    }
