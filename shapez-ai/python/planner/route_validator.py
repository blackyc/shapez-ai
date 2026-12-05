"""Static topology validation for a planned route.

A plan can be valid tile-by-tile and still be a dead end. A belt that pushes its
item into empty space compresses the items behind it (globalConfig.itemSpacingOnBelts),
which stalls the whole upstream line within seconds. preflight_check only answers
"can this building sit on this tile", so nothing caught that class of bug until the
watchdog saw zero delivery and started rebuilding a healthy factory.

validate_route() walks the plan as a directed graph instead:

- every belt must push into another belt, a machine acceptor, or the Hub;
- the belt must arrive from the side the machine actually accepts from;
- every machine output tile must be carried away (belt, trash, or the Hub);
- no two entities may share a footprint tile, and nothing may sit inside the Hub;
- buildings whose routing is not modelled are reported as warnings, never accepted
  silently.
"""

from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

from planner.router import (
    ROTATION_TO_DIR,
    UNDERGROUND_MAX_TILES,
    footprint_tiles,
    get_cutter_geometry,
    get_painter_geometry,
)

Tile = Tuple[int, int]

# Belt rotationVariant: 0 straight, 1 left turn, 2 right turn.
BELT_TURN = {0: 0, 1: -90, 2: 90}
ANY_DIRECTION = frozenset({0, 90, 180, 270})

# Buildings whose routing is not modelled yet: reported, never silently accepted.
UNMODELLED = {"stacker", "mixer", "filter", "reader", "lever", "display", "storage"}


def outbound_tile(spec: Any) -> Tile:
    """Tile a belt pushes its item into (rotation + variant turn)."""
    turn = BELT_TURN.get(getattr(spec, "rotationVariant", 0) or 0, 0)
    direction = ROTATION_TO_DIR[(int(getattr(spec, "rotation", 0)) + turn) % 360]
    return (int(spec.x) + direction[0], int(spec.y) + direction[1])


def _accepting_tile(neighbour: Tile, belt_rotation: int) -> Tile:
    """The machine tile a belt at 'neighbour' moving at 'belt_rotation' feeds into."""
    direction = ROTATION_TO_DIR[int(belt_rotation) % 360]
    return (neighbour[0] + direction[0], neighbour[1] + direction[1])


def machine_acceptors(spec: Any) -> Dict[Tile, Set[int]]:
    """Map every tile of this building to the belt rotations it accepts items from."""
    building = getattr(spec, "building", "")
    x, y, rot = int(spec.x), int(spec.y), int(getattr(spec, "rotation", 0))
    if building == "cutter":
        _, t_input, in_dir, _, _, _ = get_cutter_geometry(x, y, rot, keep_half=0)
        return {_accepting_tile(t_input, in_dir): {in_dir}}
    if building == "painter":
        (_, t_in_shape, shape_in_dir, t_in_color, color_in_dir, _, _) = get_painter_geometry(x, y, rot)
        return {
            _accepting_tile(t_in_shape, shape_in_dir): {shape_in_dir},
            _accepting_tile(t_in_color, color_in_dir): {color_in_dir},
        }
    if building == "rotater":
        return {(x, y): {rot % 360}}
    if building == "trash":
        return {(x, y): set(ANY_DIRECTION)}
    if building in ("hub", "SkHubBuilding"):
        return {(x, y): set(ANY_DIRECTION)}
    if building == "underground_belt":
        # Calibrated on 1.5.6: the sender (rotationVariant 0) accepts from behind,
        # i.e. a belt travelling in the tunnel rotation; the receiver (variant 1)
        # takes nothing from belts at all -- items arrive through the pair.
        if int(getattr(spec, "rotationVariant", 0) or 0) == 1:
            return {}
        return {(x, y): {rot % 360}}
    if building == "balancer":
        variant = getattr(spec, "variant", None) or "default"
        if variant == "default":
            tiles = footprint_tiles("balancer", x, y, rot, None)
            return {tile: {rot % 360} for tile in tiles}
        from planner.router import splitter_geometry

        geo = splitter_geometry(x, y, rot, variant)
        if variant in ("splitter", "splitter-inverse"):
            return {(x, y): {rot % 360}}
        # merger: fed from behind AND from its side tile
        return {(x, y): {rot % 360, geo["side_rotation"]}}
    if building in ("mixer", "stacker", "filter", "storage"):
        # Not modelled directionally: accept items on any footprint tile from any
        # side (they are also reported as warnings) so a legitimate feed is never
        # mistaken for a dead end.
        tiles = footprint_tiles(building, x, y, rot, getattr(spec, "variant", None))
        return {tile: set(ANY_DIRECTION) for tile in tiles}
    return {}


def machine_outputs(spec: Any) -> Set[Tile]:
    """Tiles this building ejects items into (empty when it produces nothing)."""
    building = getattr(spec, "building", "")
    x, y, rot = int(spec.x), int(spec.y), int(getattr(spec, "rotation", 0))
    if building == "cutter":
        # Both halves leave the cutter; whichever is not used must be trashed.
        _, _, _, t_trash, t_out, _ = get_cutter_geometry(x, y, rot, keep_half=0)
        return {t_out, t_trash}
    if building == "painter":
        return {get_painter_geometry(x, y, rot)[5]}
    if building in ("miner", "rotater"):
        direction = ROTATION_TO_DIR[rot % 360]
        return {(x + direction[0], y + direction[1])}
    if building == "balancer":
        variant = getattr(spec, "variant", None) or "default"
        if variant == "default":
            direction = ROTATION_TO_DIR[rot % 360]
            return {(t[0] + direction[0], t[1] + direction[1])
                    for t in footprint_tiles("balancer", x, y, rot, None)}
        from planner.router import splitter_geometry

        geo = splitter_geometry(x, y, rot, variant)
        if variant in ("merger", "merger-inverse"):
            return {geo["front"]}
        return {geo["front"], geo["side"]}
    # underground_belt is validated as a sender/receiver pair further down.
    return set()


def _as_int_tiles(tiles: Iterable[Any]) -> Set[Tile]:
    return {(int(x), int(y)) for x, y in tiles}


def validate_route(
    specs: List[Any],
    hub_tiles: Optional[Iterable[Any]] = None,
    allow_unknown: bool = True,
) -> Dict[str, Any]:
    """Check a planned route is a connected, non-dead-end graph.

    Returns {"ok": bool, "errors": [...], "warnings": [...]}; errors are fatal for
    deployment, warnings are informational.
    """
    errors: List[str] = []
    warnings: List[str] = []
    hub: Set[Tile] = _as_int_tiles(hub_tiles or ())

    if not specs:
        return {"ok": False, "errors": ["plan is empty"], "warnings": warnings}

    # Footprint collisions and Hub intrusions
    owner: Dict[Tile, str] = {}
    for spec in specs:
        name = f"{spec.building}@{spec.x},{spec.y}"
        variant = getattr(spec, "variant", None)
        for tile in footprint_tiles(
            getattr(spec, "building", ""), int(spec.x), int(spec.y),
            int(getattr(spec, "rotation", 0)), variant,
        ):
            if tile in owner:
                errors.append(f"overlap at {tile}: {owner[tile]} and {name}")
            else:
                owner[tile] = name
            if tile in hub:
                errors.append(f"{name} sits inside the Hub at {tile}")

    plan_tiles: Set[Tile] = set(owner)
    belts_by_tile: Dict[Tile, Any] = {
        (int(s.x), int(s.y)): s for s in specs if getattr(s, "building", "") == "belt"
    }

    accepts: Dict[Tile, Set[int]] = {}
    for spec in specs:
        for tile, rotations in machine_acceptors(spec).items():
            accepts.setdefault(tile, set()).update(rotations)

    # Every belt needs somewhere for its item to go
    for spec in specs:
        if getattr(spec, "building", "") != "belt":
            continue
        target = outbound_tile(spec)
        rotation = (int(spec.rotation) + BELT_TURN.get(spec.rotationVariant or 0, 0)) % 360
        if target in hub:
            continue
        if target in belts_by_tile:
            continue
        if target in accepts:
            if rotation in accepts[target]:
                continue
            errors.append(
                f"belt@{spec.x},{spec.y} feeds {target} from the wrong side "
                f"(accepted rotations: {sorted(accepts[target])})"
            )
            continue
        if target in plan_tiles:
            errors.append(
                f"belt@{spec.x},{spec.y} feeds {target}, which neither carries items "
                f"nor accepts them ({owner.get(target)})"
            )
            continue
        errors.append(f"dead end: belt@{spec.x},{spec.y} pushes into empty tile {target}")

    # Every machine output needs something to carry it on
    for spec in specs:
        outputs = machine_outputs(spec)
        if not outputs:
            continue
        name = f"{spec.building}@{spec.x},{spec.y}"
        for tile in outputs:
            if tile in hub or tile in belts_by_tile or tile in accepts:
                carried = belts_by_tile.get(tile)
                if carried is not None and outbound_tile(carried) == (int(spec.x), int(spec.y)):
                    errors.append(f"{name} ejects into {tile} but that belt pushes back into it")
                continue
            errors.append(
                f"unrouted output: {name} ejects into {tile} with nothing to carry it on"
            )

    # Splitter/merger side lanes are direction-sensitive: a splitter pushes items
    # out to its side (so that belt must travel away from it), a merger pulls them in
    # (so that belt must travel towards it). Live calibration on 1.5.6 showed a
    # sideways belt with the opposite rotation silently never receives anything.
    from planner.router import MERGER_VARIANTS, SPLITTER_VARIANTS, splitter_geometry

    for spec in specs:
        if getattr(spec, "building", "") != "balancer":
            continue
        variant = getattr(spec, "variant", None) or "default"
        if variant not in SPLITTER_VARIANTS and variant not in MERGER_VARIANTS:
            continue
        rot = int(getattr(spec, "rotation", 0)) % 360
        geo = splitter_geometry(int(spec.x), int(spec.y), rot, variant)
        lanes = [(geo["side"], geo["side_rotation"])]
        if variant in SPLITTER_VARIANTS:
            lanes.append((geo["front"], rot))
        for tile, expected in lanes:
            lane = belts_by_tile.get(tile)
            if lane is None:
                continue
            if int(getattr(lane, "rotationVariant", 0) or 0) != 0:
                continue  # a turning belt has its own inbound side; not modelled here
            actual = int(getattr(lane, "rotation", 0)) % 360
            if actual != expected % 360:
                errors.append(
                    f"balancer@{spec.x},{spec.y} ({variant}) feeds {tile} but that belt "
                    f"travels {actual} instead of {expected % 360}"
                )

    # Underground belts travel as a pair: same rotation, same line, max tiles apart.
    tunnels: Dict[Tile, Any] = {
        (int(s.x), int(s.y)): s
        for s in specs
        if getattr(s, "building", "") == "underground_belt"
    }
    max_tunnel_tiles = UNDERGROUND_MAX_TILES.get(0, 5)
    for tile, spec in tunnels.items():
        rotation = int(getattr(spec, "rotation", 0)) % 360
        direction = ROTATION_TO_DIR[rotation]
        is_receiver = int(getattr(spec, "rotationVariant", 0) or 0) == 1
        kind = "receiver" if is_receiver else "sender"
        sign = -1 if is_receiver else 1
        partner: Optional[Tile] = None
        for step in range(1, max_tunnel_tiles + 1):
            probe = (tile[0] + direction[0] * step * sign, tile[1] + direction[1] * step * sign)
            other = tunnels.get(probe)
            if other is None:
                continue
            if int(getattr(other, "rotation", 0)) % 360 != rotation:
                continue
            other_receiver = int(getattr(other, "rotationVariant", 0) or 0) == 1
            if other_receiver != is_receiver:
                partner = probe
                break
        if partner is None:
            errors.append(
                f"unpaired tunnel: underground_belt@{tile[0]},{tile[1]} ({kind}) has no "
                f"partner within {max_tunnel_tiles} tiles"
            )
            continue
        if is_receiver:
            out = (tile[0] + direction[0], tile[1] + direction[1])
            if out in hub or out in belts_by_tile:
                continue
            if out in accepts and rotation in accepts[out]:
                continue
            errors.append(
                f"unrouted tunnel: receiver@{tile[0]},{tile[1]} ejects into {out} with "
                f"nothing to carry it on"
            )

    # Unfed belts and unmodelled buildings
    for spec in specs:
        building = getattr(spec, "building", "")
        tile = (int(spec.x), int(spec.y))
        if building == "belt":
            upstream = any(
                other is not spec and outbound_tile(other) == tile
                for other in belts_by_tile.values()
            )
            upstream_machine = any(tile in machine_outputs(other) for other in specs)
            if not upstream and not upstream_machine:
                warnings.append(f"belt@{spec.x},{spec.y} has no upstream feeder")
        if building in UNMODELLED and allow_unknown:
            warnings.append(f"{building}@{spec.x},{spec.y} routing is not modelled")

    return {"ok": not errors, "errors": errors, "warnings": warnings}
