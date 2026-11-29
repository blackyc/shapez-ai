"""
Shapez AI knowledge base helpers.

Single source of truth for loading, validating and rendering design records that
live under ``knowledge/designs/<category>/<design-id>/``.

Design goals
------------
* No third-party dependencies (stdlib only) so the MCP server can import it.
* Validation is intentionally conservative: it reports what is *provably* wrong
  (out of bounds, duplicate ids, broken tunnel pairs, status lying about tests)
  and only warns about things that depend on the running game version
  (unknown building ids, unverified throughput).

Author: Shapez AI contributors
License: Apache License 2.0
"""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Tuple

KB_ROOT = Path(__file__).resolve().parents[1] / "knowledge"
DESIGNS_ROOT = KB_ROOT / "designs"
INDEX_FILE = KB_ROOT / "index.json"

DESIGN_STATUS = {"reference_only", "encoded_unverified", "tested", "failed", "deprecated"}
LAYOUT_STATUS = {"not_encoded", "encoded"}
CATEGORIES = {
    "stacking", "painting", "cutting", "mixing",
    "balancing", "routing", "mining", "smart-factory", "utility",
}

# Travel direction -> shapez rotation (0 = north, 90 = east, 180 = south, 270 = west)
DIRECTION_TO_ROTATION = {"north": 0, "east": 90, "south": 180, "west": 270}
ROTATION_TO_DIRECTION = {v: k for k, v in DIRECTION_TO_ROTATION.items()}
# Belt variant names used by the in-game bridge
BELT_SHAPE_TO_VARIANT = {"straight": 0, "left": 1, "right": 2}

CATALOG_FILE = KB_ROOT / "schema" / "building_catalog.json"
_catalog_cache: Optional[Dict[str, Any]] = None


def building_catalog() -> Dict[str, Any]:
    """Measured building footprints for the supported game version."""
    global _catalog_cache
    if _catalog_cache is None:
        try:
            _catalog_cache = _read_json(CATALOG_FILE)
        except (OSError, ValueError):
            _catalog_cache = {"buildings": {}}
    return _catalog_cache


def footprint_for(building: str, variant: str = "default", rotation: int = 0) -> Tuple[int, int]:
    """Return (width, height) of a building at a rotation; unknown ids fall back to 1x1."""
    entry = (building_catalog().get("buildings") or {}).get(building) or {}
    dims = (entry.get("variants") or {}).get(variant) or entry.get("footprint") or [1, 1]
    w, h = int(dims[0]), int(dims[1])
    if rotation % 180 == 90:
        w, h = h, w
    return w, h


# Building ids observed in shapez 1.5.6 (mod `unlockedBuildings` snapshot).
KNOWN_BUILDINGS = {
    "belt", "balancer", "underground_belt", "miner", "cutter", "rotater",
    "stacker", "mixer", "painter", "trash", "storage", "reader", "lever",
    "filter", "display",
}


# --------------------------------------------------------------------------- #
# Loading
# --------------------------------------------------------------------------- #

def _read_json(path: Path) -> Any:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def iter_design_dirs() -> Iterable[Path]:
    """Yield every directory that contains a ``design.json``."""
    if not DESIGNS_ROOT.exists():
        return []
    for design_file in sorted(DESIGNS_ROOT.rglob("design.json")):
        yield design_file.parent


def _safe_child(base: Path, rel: str) -> Optional[Path]:
    """Resolve ``rel`` under ``base`` and refuse anything that escapes it.

    Guards against absolute paths, ``..`` segments and symlink escapes coming from
    community-supplied design.json files.
    """
    if not rel or Path(rel).is_absolute():
        return None
    candidate = (base / rel).resolve()
    try:
        candidate.relative_to(base.resolve())
    except ValueError:
        return None
    return candidate


def load_design(design_dir: Path) -> Dict[str, Any]:
    design = _read_json(design_dir / "design.json")
    layout = None
    layout_path = None
    declared = (design.get("layout") or {}).get("file")
    if declared:
        candidate = _safe_child(design_dir, declared)
        if candidate is not None and candidate.exists():
            layout_path = candidate
            layout = _read_json(candidate)
    return {"dir": design_dir, "design": design, "layout": layout, "layout_path": layout_path}


def find_design(design_id: str) -> Optional[Dict[str, Any]]:
    for design_dir in iter_design_dirs():
        if design_dir.name == design_id:
            return load_design(design_dir)
    return None


def all_designs() -> List[Dict[str, Any]]:
    return [load_design(d) for d in iter_design_dirs()]


# --------------------------------------------------------------------------- #
# Validation
# --------------------------------------------------------------------------- #

def validate_record(record: Dict[str, Any]) -> Dict[str, List[str]]:
    errors: List[str] = []
    warnings: List[str] = []
    design_dir: Path = record["dir"]
    design: Dict[str, Any] = record["design"]
    layout: Optional[Dict[str, Any]] = record["layout"]

    required = [
        "schema_version", "id", "name", "category", "game", "purpose", "footprint",
        "requirements", "ports", "layout", "performance", "source", "assets", "verification",
    ]
    for key in required:
        if key not in design:
            errors.append(f"design.json: missing required field '{key}'")
    if errors:
        return {"errors": errors, "warnings": warnings}

    if design["id"] != design_dir.name:
        errors.append(f"design.json: id '{design['id']}' != directory '{design_dir.name}'")
    if design.get("schema_version") != "1.0":
        errors.append("design.json: schema_version must be '1.0'")

    cats = design.get("category") or []
    for cat in cats:
        if cat not in CATEGORIES:
            errors.append(f"design.json: unknown category '{cat}'")

    game = design.get("game") or {}
    if game.get("edition") not in {"shapez-classic", "shapez-2", "unknown"}:
        errors.append(f"game.edition invalid: {game.get('edition')!r}")
    if not game.get("version_constraints"):
        warnings.append("game.version_constraints is empty; record what you tested against")

    footprint = design.get("footprint") or {}
    fw, fh = footprint.get("width"), footprint.get("height")
    if not isinstance(fw, int) or not isinstance(fh, int) or fw < 1 or fh < 1:
        errors.append("footprint must be positive integers")

    for entry in design.get("source") or []:
        if not entry.get("url"):
            errors.append("source[]: entry without url")

    verification = design.get("verification") or {}
    status = verification.get("status")
    if status not in DESIGN_STATUS:
        errors.append(f"verification.status invalid: {status!r}")
    if status == "tested":
        if not verification.get("tested_game_version"):
            errors.append("verification.status=tested requires tested_game_version")
        if not verification.get("test_date"):
            errors.append("verification.status=tested requires test_date")
    if status == "encoded_unverified" and design.get("layout", {}).get("status") != "encoded":
        errors.append("verification.status=encoded_unverified requires layout.status='encoded'")

    assets = design.get("assets") or {}
    for rel in assets.get("reference_images") or []:
        asset_path = _safe_child(design_dir, rel)
        if asset_path is None:
            errors.append(f"assets.reference_images: '{rel}' escapes the design directory")
        elif not asset_path.exists():
            errors.append(f"assets.reference_images: '{rel}' not found")

    # ---- layout -----------------------------------------------------------
    layout_status = (design.get("layout") or {}).get("status")
    if layout_status not in LAYOUT_STATUS:
        errors.append(f"layout.status invalid: {layout_status!r}")

    if layout is None:
        if layout_status == "encoded":
            errors.append("layout.status=encoded but layout file is missing")
    else:
        errors.extend(_validate_layout(layout, fw, fh, warnings))

    # ports in design.json must stay inside the footprint
    for role in ("inputs", "outputs"):
        for port in (design.get("ports") or {}).get(role, []):
            x, y = port.get("x"), port.get("y")
            if not isinstance(x, int) or not isinstance(y, int):
                errors.append(f"ports.{role}: non-integer coordinate")
            elif isinstance(fw, int) and isinstance(fh, int) and not (0 <= x < fw and 0 <= y < fh):
                errors.append(f"ports.{role}: ({x},{y}) outside footprint {fw}x{fh}")
            if port.get("direction") not in DIRECTION_TO_ROTATION:
                errors.append(f"ports.{role}: bad direction {port.get('direction')!r}")

    return {"errors": errors, "warnings": warnings}


def _validate_layout(layout: Dict[str, Any], fw: Any, fh: Any, warnings: List[str]) -> List[str]:
    errors: List[str] = []
    if layout.get("layout_schema_version") != "1.0":
        errors.append("layout.json: layout_schema_version must be '1.0'")
    if layout.get("coordinate_system") != "integer-grid-top-left-y-down":
        errors.append("layout.json: coordinate_system must be 'integer-grid-top-left-y-down'")

    size = layout.get("size") or {}
    lw, lh = size.get("width"), size.get("height")
    if not isinstance(lw, int) or not isinstance(lh, int):
        errors.append("layout.json: size must contain integer width/height")
        return errors
    if isinstance(fw, int) and isinstance(fh, int) and (lw != fw or lh != fh):
        errors.append(f"layout.json: size {lw}x{lh} != footprint {fw}x{fh}")

    seen_ids: set = set()
    occupied: Dict[Tuple[int, int], str] = {}
    ids_by_tunnel: Dict[str, str] = {}

    for obj in layout.get("objects") or []:
        oid = obj.get("id")
        kind = obj.get("kind")
        x, y = obj.get("x"), obj.get("y")
        if not oid:
            errors.append("layout.json: object without id")
            continue
        if oid in seen_ids:
            errors.append(f"layout.json: duplicate object id '{oid}'")
        seen_ids.add(oid)

        if not isinstance(x, int) or not isinstance(y, int):
            errors.append(f"layout.json: object '{oid}' has non-integer coordinates")
            continue
        if not (0 <= x < lw and 0 <= y < lh):
            errors.append(f"layout.json: object '{oid}' at ({x},{y}) outside {lw}x{lh}")

        variant = obj.get("variant") or "default"
        rot = obj.get("rotation") or 0
        bw, bh = (1, 1) if kind in {"conveyor", "tunnel"} else footprint_for(
            obj.get("building", ""), variant, rot
        )
        for cx in range(x, x + bw):
            for cy in range(y, y + bh):
                if not (0 <= cx < lw and 0 <= cy < lh):
                    errors.append(
                        f"layout.json: object '{oid}' footprint {bw}x{bh} at ({x},{y}) exceeds {lw}x{lh}"
                    )
                    break
                if (cx, cy) in occupied:
                    errors.append(f"layout.json: '{oid}' overlaps '{occupied[(cx, cy)]}' at ({cx},{cy})")
                else:
                    occupied[(cx, cy)] = oid

        if kind == "conveyor":
            if obj.get("rotation") not in ROTATION_TO_DIRECTION:
                errors.append(f"layout.json: conveyor '{oid}' bad rotation {obj.get('rotation')!r}")
            if obj.get("shape") not in BELT_SHAPE_TO_VARIANT:
                errors.append(f"layout.json: conveyor '{oid}' bad shape {obj.get('shape')!r}")
        elif kind == "building":
            building = obj.get("building")
            if not building:
                errors.append(f"layout.json: building '{oid}' without building id")
            elif building not in KNOWN_BUILDINGS:
                warnings.append(f"layout.json: building '{building}' not in the known-id list for 1.5.6")
            if obj.get("rotation") not in ROTATION_TO_DIRECTION:
                errors.append(f"layout.json: building '{oid}' bad rotation {obj.get('rotation')!r}")
        elif kind == "tunnel":
            if obj.get("role") not in {"entrance", "exit"}:
                errors.append(f"layout.json: tunnel '{oid}' role must be entrance/exit")
            ids_by_tunnel[oid] = obj.get("role")
            if obj.get("rotation") not in ROTATION_TO_DIRECTION:
                errors.append(f"layout.json: tunnel '{oid}' bad rotation {obj.get('rotation')!r}")
        else:
            errors.append(f"layout.json: object '{oid}' has unknown kind {kind!r}")

    objects_by_id = {o.get("id"): o for o in (layout.get("objects") or [])}
    paired: Dict[str, int] = {}
    for pair in layout.get("tunnel_pairs") or []:
        a, b = pair.get("entrance"), pair.get("exit")
        for tid in (a, b):
            paired[tid] = paired.get(tid, 0) + 1
        oa, ob = objects_by_id.get(a), objects_by_id.get(b)
        if oa and ob:
            if oa.get("rotation") != ob.get("rotation"):
                errors.append(
                    f"layout.json: tunnel pair {a}/{b} must share one rotation "
                    f"({oa.get('rotation')} vs {ob.get('rotation')})"
                )
            rot = oa.get("rotation")
            dx = ob["x"] - oa["x"]
            dy = ob["y"] - oa["y"]
            if rot in (0, 180) and dx != 0:
                errors.append(f"layout.json: tunnel pair {a}/{b} is not on a vertical axis")
            if rot in (90, 270) and dy != 0:
                errors.append(f"layout.json: tunnel pair {a}/{b} is not on a horizontal axis")
            span = abs(dx) + abs(dy)
            if span < 1:
                errors.append(f"layout.json: tunnel pair {a}/{b} occupies the same tile")
            elif span > 6:
                warnings.append(f"layout.json: tunnel pair {a}/{b} spans {span} tiles (tier 1 max is ~6)")

    for pair in layout.get("tunnel_pairs") or []:
        a, b = pair.get("entrance"), pair.get("exit")
        if a not in ids_by_tunnel:
            errors.append(f"layout.json: tunnel_pairs entrance '{a}' not found")
        elif ids_by_tunnel[a] != "entrance":
            errors.append(f"layout.json: '{a}' is declared as {ids_by_tunnel[a]}, not entrance")
        if b not in ids_by_tunnel:
            errors.append(f"layout.json: tunnel_pairs exit '{b}' not found")
        elif ids_by_tunnel[b] != "exit":
            errors.append(f"layout.json: '{b}' is declared as {ids_by_tunnel[b]}, not exit")

    for tid in ids_by_tunnel:
        if paired.get(tid, 0) != 1:
            errors.append(f"layout.json: tunnel '{tid}' must appear in exactly one pair (found {paired.get(tid, 0)})")

    for role in ("inputs", "outputs"):
        for port in (layout.get("ports") or {}).get(role, []):
            px, py = port.get("x"), port.get("y")
            if not isinstance(px, int) or not isinstance(py, int):
                errors.append(f"layout.json: port in {role} has non-integer coordinates")
            elif not (0 <= px < lw and 0 <= py < lh):
                errors.append(f"layout.json: port ({px},{py}) outside layout {lw}x{lh}")

    return errors


# --------------------------------------------------------------------------- #
# Rendering (SVG preview)
# --------------------------------------------------------------------------- #

_CELL = 34
_PAD = 18
_COLORS = {
    "conveyor": "#2b3442",
    "building": "#3a2f5e",
    "tunnel": "#233b36",
}


def _arrow(rotation: int) -> int:
    """Map a layout rotation to an SVG rotation.

    The chevron is drawn pointing north, so the transform is the identity:
    0=north, 90=east, 180=south, 270=west (SVG rotates clockwise).
    """
    return rotation % 360


def render_svg(record: Dict[str, Any]) -> str:
    layout = record["layout"]
    design = record["design"]
    lw = layout["size"]["width"]
    lh = layout["size"]["height"]
    title = f'{design.get("name", design.get("id"))}  ·  {lw}x{lh}  ·  {design.get("verification", {}).get("status", "?")}'
    # rough CJK-aware width estimate so the caption never clips on small grids
    title_px = sum(14 if ord(ch) > 0x2E80 else 8 for ch in title) + _PAD * 2
    width = max(lw * _CELL + _PAD * 2, int(title_px))
    height = lh * _CELL + _PAD * 2 + 44

    parts: List[str] = []
    parts.append(
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}" font-family="Segoe UI, Microsoft YaHei, sans-serif">'
    )
    parts.append(f'<rect width="{width}" height="{height}" fill="#0f1116"/>')
    parts.append(
        f'<text x="{_PAD}" y="26" fill="#e6e9ef" font-size="14">{design.get("name", design.get("id"))}'
        f'  ·  {lw}x{lh}  ·  {design.get("verification", {}).get("status", "?")}</text>'
    )

    # grid
    for gx in range(lw + 1):
        x = _PAD + gx * _CELL
        parts.append(
            f'<line x1="{x}" y1="{_PAD + 18}" x2="{x}" y2="{_PAD + 18 + lh * _CELL}" '
            f'stroke="#242a35" stroke-width="1"/>'
        )
    for gy in range(lh + 1):
        y = _PAD + 18 + gy * _CELL
        parts.append(
            f'<line x1="{_PAD}" y1="{y}" x2="{_PAD + lw * _CELL}" y2="{y}" '
            f'stroke="#242a35" stroke-width="1"/>'
        )

    for obj in layout.get("objects") or []:
        kind = obj.get("kind")
        if kind == "building":
            bw, bh = footprint_for(obj.get("building", ""), obj.get("variant") or "default", obj.get("rotation") or 0)
        else:
            bw, bh = 1, 1
        x = _PAD + obj["x"] * _CELL
        y = _PAD + 18 + obj["y"] * _CELL
        fill = _COLORS.get(kind, "#2b3442")
        parts.append(
            f'<rect x="{x + 2}" y="{y + 2}" width="{_CELL * bw - 4}" height="{_CELL * bh - 4}" '
            f'rx="5" fill="{fill}" stroke="#4a5568"/>'
        )

        if kind == "conveyor":
            cx, cy = x + _CELL / 2, y + _CELL / 2
            parts.append(
                f'<path d="M{cx - 7},{cy + 7} L{cx},{cy - 6} L{cx + 7},{cy + 7}" fill="none" '
                f'stroke="#7dd3fc" stroke-width="2.4" stroke-linecap="round" '
                f'transform="rotate({_arrow(obj["rotation"])} {cx} {cy})"/>'
            )
        elif kind == "building":
            label = (obj.get("building") or "?")[:4]
            parts.append(
                f'<text x="{x + _CELL / 2}" y="{y + _CELL / 2 + 5}" fill="#ffd7a8" font-size="11" '
                f'text-anchor="middle">{label}</text>'
            )
        elif kind == "tunnel":
            marker = "▣" if obj.get("role") == "entrance" else "▢"
            parts.append(
                f'<text x="{x + _CELL / 2}" y="{y + _CELL / 2 + 6}" fill="#8ef0c8" font-size="15" '
                f'text-anchor="middle">{marker}</text>'
            )

    for role, color in (("inputs", "#3ddc97"), ("outputs", "#ff9f6e")):
        for port in (layout.get("ports") or {}).get(role, []):
            px = _PAD + port["x"] * _CELL
            py = _PAD + 18 + port["y"] * _CELL
            parts.append(
                f'<circle cx="{px + _CELL / 2}" cy="{py + _CELL / 2}" r="4.5" fill="{color}"/>'
            )

    parts.append(
        f'<text x="{_PAD}" y="{height - 12}" fill="#6b7484" font-size="11">'
        f'direction 0=N 90=E 180=S 270=W · ports: green=input, orange=output</text>'
    )
    parts.append("</svg>")
    return "".join(parts)


# --------------------------------------------------------------------------- #
# Index
# --------------------------------------------------------------------------- #

def file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as fh:
        for chunk in iter(lambda: fh.read(65536), b""):
            digest.update(chunk)
    return digest.hexdigest()


def build_index() -> Dict[str, Any]:
    entries: List[Dict[str, Any]] = []
    for record in all_designs():
        design = record["design"]
        design_dir: Path = record["dir"]
        requirements = design.get("requirements", {})
        entry = {
            "id": design.get("id", design_dir.name),
            "name": design.get("name"),
            "purpose": design.get("purpose"),
            "category": design.get("category", []),
            "status": design.get("verification", {}).get("status"),
            "layout_status": design.get("layout", {}).get("status"),
            "footprint": design.get("footprint"),
            "buildings": requirements.get("buildings", []),
            "unlock_level": requirements.get("unlock_level"),
            "minimum_upgrade_tiers": requirements.get("minimum_upgrade_tiers", {}),
            "path": design_dir.relative_to(KB_ROOT).as_posix(),
            "hashes": {"design.json": file_sha256(design_dir / "design.json")},
        }
        layout_path = record["layout_path"]
        if layout_path is not None:
            entry["hashes"][layout_path.name] = file_sha256(layout_path)
        entries.append(entry)
    entries.sort(key=lambda e: (e["category"], e["id"]))
    return {"schema_version": "1.0", "generated_by": "tools/build_index.py", "designs": entries}


def search(
    category: str = "",
    building: str = "",
    status: str = "",
    max_width: int = 0,
    max_height: int = 0,
    text: str = "",
) -> List[Dict[str, Any]]:
    """Filter designs.

    Uses ``knowledge/index.json`` when it exists (cheap, no full scan); falls back
    to scanning the design tree when the index is missing or stale-looking.
    """
    entries: Optional[List[Dict[str, Any]]] = None
    if INDEX_FILE.exists():
        try:
            entries = _read_json(INDEX_FILE).get("designs", [])
        except (OSError, ValueError):
            entries = None

    if entries is None:
        entries = build_index()["designs"]

    needle = text.strip().lower()
    results: List[Dict[str, Any]] = []
    for entry in entries:
        if category and category not in (entry.get("category") or []):
            continue
        if building and building not in (entry.get("buildings") or []):
            continue
        if status and entry.get("status") != status:
            continue
        fp = entry.get("footprint") or {}
        if max_width and (fp.get("width") or 0) > max_width:
            continue
        if max_height and (fp.get("height") or 0) > max_height:
            continue
        if needle:
            haystack = " ".join(filter(None, [
                entry.get("id"), entry.get("name"), entry.get("purpose"),
                " ".join(entry.get("category") or []),
                " ".join(entry.get("buildings") or []),
            ])).lower()
            if needle not in haystack:
                continue
        results.append({
            "id": entry.get("id"),
            "name": entry.get("name"),
            "purpose": entry.get("purpose"),
            "category": entry.get("category"),
            "status": entry.get("status"),
            "footprint": fp,
            "layout_status": entry.get("layout_status"),
            "path": entry.get("path"),
        })
    return results


def _rotate_xy(x: int, y: int, w: int, h: int, rotate: int) -> Tuple[int, int, int, int]:
    """Rotate a tile clockwise inside a w x h box; returns (x, y, new_w, new_h)."""
    if rotate == 0:
        return x, y, w, h
    if rotate == 90:      # clockwise, y grows downwards
        return h - 1 - y, x, h, w
    if rotate == 180:
        return w - 1 - x, h - 1 - y, w, h
    if rotate == 270:
        return y, w - 1 - x, h, w
    raise ValueError(f"rotate must be 0/90/180/270, got {rotate}")


def layout_to_entities(
    layout: Dict[str, Any],
    anchor_x: int = 0,
    anchor_y: int = 0,
    rotate: int = 0,
    mirror_x: bool = False,
) -> Dict[str, Any]:
    """Convert a neutral layout into ``execute_batch`` entity specs.

    Returns ``{"entities": [...], "ports": {...}, "size": {...}, "warnings": [...]}``.
    Tunnel entities are emitted as ``underground_belt`` and flagged as unverified,
    because tier/variant mapping has not been calibrated in-game yet.
    """
    size = layout.get("size") or {}
    w, h = int(size.get("width", 0)), int(size.get("height", 0))
    warnings: List[str] = []
    entities: List[Dict[str, Any]] = []

    def place(x: int, y: int, rotation: int) -> Tuple[int, int, int]:
        if mirror_x:
            x = w - 1 - x
            rotation = (-rotation) % 360
        x, y, nw, nh = _rotate_xy(x, y, w, h, rotate)
        rotation = (rotation + rotate) % 360
        return anchor_x + x, anchor_y + y, rotation

    for obj in layout.get("objects") or []:
        kind = obj.get("kind")
        gx, gy, rot = place(int(obj["x"]), int(obj["y"]), int(obj.get("rotation", 0)))

        if kind == "conveyor":
            entities.append({
                "building": "belt",
                "x": gx, "y": gy,
                "rotation": rot,
                "originalRotation": rot,
                "rotationVariant": BELT_SHAPE_TO_VARIANT.get(obj.get("shape"), 0),
                "variant": "default",
                "layer": "regular",
            })
        elif kind == "building":
            entities.append({
                "building": obj["building"],
                "x": gx, "y": gy,
                "rotation": rot,
                "originalRotation": rot,
                "rotationVariant": int(obj.get("rotation_variant", 0)),
                "variant": obj.get("variant") or "default",
                "layer": "regular",
            })
        elif kind == "tunnel":
            # measured 2026-11-29: rotationVariant 0 = sender/entrance, 1 = receiver/exit;
            # both ends share the same rotation and must sit on the same axis.
            rv = 0 if obj.get("role") == "entrance" else 1
            if int(obj.get("tier", 1)) != 1:
                warnings.append(f"tunnel '{obj.get('id')}' tier {obj.get('tier')} is unverified; emitted as tier 1")
            entities.append({
                "building": "underground_belt",
                "x": gx, "y": gy,
                "rotation": rot,
                "originalRotation": rot,
                "rotationVariant": rv,
                "variant": "default",
                "layer": "regular",
            })
        else:
            warnings.append(f"object '{obj.get('id')}' skipped: unknown kind '{kind}'")

    rot_size = _rotate_xy(0, 0, w, h, rotate)
    ports: Dict[str, List[Dict[str, Any]]] = {"inputs": [], "outputs": []}
    for role in ("inputs", "outputs"):
        for port in (layout.get("ports") or {}).get(role, []):
            px, py, prot = place(int(port["x"]), int(port["y"]), DIRECTION_TO_ROTATION.get(port.get("direction"), 0))
            ports[role].append({
                "item": port.get("item"),
                "x": px, "y": py,
                "direction": ROTATION_TO_DIRECTION[prot % 360],
            })

    return {
        "entities": entities,
        "ports": ports,
        "size": {"width": rot_size[2], "height": rot_size[3]},
        "warnings": warnings,
    }


def compare_area(
    layout: Dict[str, Any],
    entities: List[Dict[str, Any]],
    anchor_x: int = 0,
    anchor_y: int = 0,
    rotate: int = 0,
    mirror_x: bool = False,
) -> Dict[str, Any]:
    """Compare live entities against the layout's expected cells.

    ``entities`` is the ``entities`` list returned by ``get_game_state``.
    Compares (building, rotation, rotationVariant, variant, layer); belt flow
    direction is checked when the snapshot exposes it. Entities inside the
    design bounding box that do not belong to the layout are reported as extras.
    """
    expected = layout_to_entities(layout, anchor_x, anchor_y, rotate, mirror_x)
    want = {(e["x"], e["y"]): e for e in expected["entities"]}
    got = {(e["x"], e["y"]): e for e in entities}

    size = expected["size"]
    x0, y0 = anchor_x, anchor_y
    x1, y1 = anchor_x + size["width"] - 1, anchor_y + size["height"] - 1

    missing = [{"x": x, "y": y, "building": spec["building"]}
               for (x, y), spec in want.items() if (x, y) not in got]
    wrong: List[Dict[str, Any]] = []
    alias = {"right": "east", "down": "south", "left": "west", "up": "north"}

    for (x, y), spec in want.items():
        live = got.get((x, y))
        if not live:
            continue
        for field in ("building", "rotation", "rotationVariant", "variant", "layer"):
            if field in live and live.get(field) != spec.get(field):
                wrong.append({
                    "x": x, "y": y, "field": field,
                    "expected": spec.get(field), "actual": live.get(field),
                })
        if spec["building"] == "belt" and live.get("direction"):
            want_dir = ROTATION_TO_DIRECTION[spec["rotation"]]
            if alias.get(live["direction"], live["direction"]) != want_dir:
                wrong.append({
                    "x": x, "y": y, "field": "direction",
                    "expected": want_dir, "actual": live["direction"],
                })

    extra = [
        {"x": e["x"], "y": e["y"], "building": e.get("building")}
        for e in entities
        if x0 <= e.get("x", -1) <= x1 and y0 <= e.get("y", -1) <= y1
        and (e["x"], e["y"]) not in want
        and e.get("building") != "hub"
    ]

    return {
        "ok": not missing and not wrong and not extra,
        "checked_cells": len(want),
        "missing": missing,
        "mismatched": wrong,
        "extra": extra,
        "warnings": expected["warnings"],
    }


# --------------------------------------------------------------------------- #
# Deployment policy (shared by CLI and MCP)
# --------------------------------------------------------------------------- #

def _parse_version(text: str) -> Optional[Tuple[int, ...]]:
    parts = []
    for chunk in str(text).strip().lstrip("v").split("."):
        digits = "".join(ch for ch in chunk if ch.isdigit())
        if not digits:
            return None
        parts.append(int(digits))
    return tuple(parts) if parts else None


def _version_ok(constraint: str, version: str) -> Optional[bool]:
    """Return True/False for simple constraints, None when it cannot be parsed."""
    if not constraint or constraint in {"to-be-verified", "unknown"}:
        return None
    constraint = constraint.strip()
    want = _parse_version(version)
    if want is None:
        return None
    for op in (">=", "<=", "==", ">", "<", "="):
        if constraint.startswith(op):
            target = _parse_version(constraint[len(op):])
            if target is None:
                return None
            return {
                ">=": want >= target, "<=": want <= target, "==": want == target,
                "=": want == target, ">": want > target, "<": want < target,
            }[op]
    target = _parse_version(constraint)
    return None if target is None else want == target


def deployment_policy(
    record: Dict[str, Any],
    runtime: Optional[Dict[str, Any]] = None,
    allow_unverified: bool = False,
    allow_tunnels: bool = False,
) -> Dict[str, Any]:
    """Decide whether a design may be deployed right now.

    ``runtime`` keys (all optional): ``paused``, ``edition``, ``game_version``,
    ``unlocked_buildings``, ``upgrade_tiers``. Missing data yields warnings, not
    silent passes.
    """
    reasons: List[str] = []
    warnings: List[str] = []
    design = record["design"]
    layout = record["layout"]
    runtime = runtime or {}

    if layout is None:
        reasons.append("design has no executable layout.json")
        return {"allowed": False, "reasons": reasons, "warnings": warnings}

    status = (design.get("verification") or {}).get("status")
    if status in {"reference_only", "failed", "deprecated"}:
        reasons.append(f"verification.status={status} is not deployable")
    elif status == "encoded_unverified" and not allow_unverified:
        reasons.append("verification.status=encoded_unverified requires allow_unverified=true")
    elif status not in {"tested", "encoded_unverified"}:
        reasons.append(f"unknown verification.status={status!r}")

    if runtime.get("paused"):
        reasons.append("AI is paused; resume before mutating the world")

    edition = (design.get("game") or {}).get("edition")
    live_edition = runtime.get("edition")
    if live_edition and edition != "unknown" and edition != live_edition:
        reasons.append(f"design targets {edition}, running {live_edition}")

    constraint = (design.get("game") or {}).get("version_constraints") or ""
    live_version = runtime.get("game_version")
    if live_version:
        verdict = _version_ok(constraint, live_version)
        if verdict is False:
            reasons.append(f"version constraint '{constraint}' excludes running {live_version}")
        elif verdict is None:
            warnings.append(f"version constraint '{constraint}' could not be checked against {live_version}")
    else:
        warnings.append("runtime game version unknown; version compatibility unchecked")

    unlocked = set(runtime.get("unlocked_buildings") or [])
    if unlocked:
        missing = [b for b in (design.get("requirements") or {}).get("buildings", []) if b not in unlocked]
        if missing:
            reasons.append("missing buildings: " + ", ".join(sorted(set(missing))))
    else:
        warnings.append("unlocked building list unknown; unlock check skipped")

    tiers = runtime.get("upgrade_tiers") or {}
    if tiers:
        required = (design.get("requirements") or {}).get("minimum_upgrade_tiers") or {}
        short = [f"{k}>={v}(have {tiers.get(k, 0)})" for k, v in required.items()
                 if tiers.get(k, 0) < v]
        if short:
            reasons.append("upgrade tiers too low: " + ", ".join(sorted(short)))

    has_tunnel = any(o.get("kind") == "tunnel" for o in (layout.get("objects") or []))
    if has_tunnel and not allow_tunnels:
        reasons.append("layout uses tunnels and tunnel mapping is not calibrated yet")

    if status == "tested":
        tested_version = (design.get("verification") or {}).get("tested_game_version")
        if live_version and tested_version and tested_version != live_version:
            warnings.append(f"design tested on {tested_version}, running {live_version}")

    return {"allowed": not reasons, "reasons": reasons, "warnings": warnings}
