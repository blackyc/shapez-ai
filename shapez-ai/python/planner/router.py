"""
Deterministic A* grid pathfinder and conveyor router for Shapez AI (N-0.3.3 Smart & Aesthetic Factory).
Features orthogonal turn penalties for clean Manhattan factory layouts, modular processing cells, and line reuse.
Author: QXIK_mIJ
License: Apache License 2.0
"""

import heapq
from typing import Any, Callable, Tuple, List, Dict, Set, Optional

try:
    from ..bridge.protocol import EntitySpec
except (ImportError, ValueError):
    from bridge.protocol import EntitySpec

# Cardinal directions and vector offsets
# (dx, dy): rotation in degrees
OFFSETS = {
    (0, -1): 0,    # top
    (1, 0): 90,    # right
    (0, 1): 180,   # bottom
    (-1, 0): 270,  # left
}

ROTATION_TO_DIR = {
    0: (0, -1),
    90: (1, 0),
    180: (0, 1),
    270: (-1, 0),
}

# Building footprints in their default variant/orientation. Anything unknown falls
# back to 1x1 and is repaired by the preflight retry loop, so a missing entry can
# never silently place a building on top of an existing factory.
BUILDING_SIZES: Dict[str, Tuple[int, int]] = {
    "belt": (1, 1),
    "underground_belt": (1, 1),
    "miner": (1, 1),
    "rotater": (1, 1),
    "trash": (1, 1),
    "storage": (2, 2),
    "reader": (1, 1),
    "lever": (1, 1),
    "filter": (2, 1),
    "display": (1, 1),
    "cutter": (2, 1),
    "painter": (2, 1),
    "stacker": (2, 1),
    "mixer": (2, 1),
    "balancer": (2, 1),
    "hub": (4, 4),
    "SkHubBuilding": (4, 4),
}

# Measured in-game (probe on 1.5.6): balancer 2x1 accepts from the south on both
# tiles and ejects north from both; filter 2x1 accepts south into tile 0 and ejects
# from both tiles; storage 2x2 accepts on its lower row. underground_belt is 1x1 and
# only accepts -- it teleports to its paired tunnel exit.
VARIANT_SIZES: Dict[str, Dict[str, Tuple[int, int]]] = {
    "cutter": {"default": (2, 1), "quad": (4, 1)},
    "painter": {"default": (2, 1), "double": (2, 2), "quad": (4, 1)},
    # Measured on 1.5.6 (bundle MetaBalancerBuilding + live probe):
    #   default         2x1, 2 in from the back side, 2 out to the front side
    #   splitter(-inv)  1x1, 1 in from the back, 2 out (front + right/left side)
    #   merger(-inv)    1x1, 2 in (back + right/left side), 1 out front
    "balancer": {
        "default": (2, 1),
        "splitter": (1, 1),
        "splitter-inverse": (1, 1),
        "merger": (1, 1),
        "merger-inverse": (1, 1),
    },
}


def rotate_vec(vec: Tuple[int, int], rotation: int) -> Tuple[int, int]:
    """Rotate an integer vector by the building rotation (screen space, y down)."""
    x, y = vec
    rot = int(rotation or 0) % 360
    if rot == 90:
        return (-y, x)
    if rot == 180:
        return (-x, -y)
    if rot == 270:
        return (y, -x)
    return (x, y)


def footprint_tiles(
    building: str,
    x: int,
    y: int,
    rotation: int = 0,
    variant: Optional[str] = None,
) -> Set[Tuple[int, int]]:
    """Tiles covered by a building, matching the game StaticMapEntity rotation."""
    size = (VARIANT_SIZES.get(building) or {}).get(variant or "default")
    if size is None:
        size = BUILDING_SIZES.get(building, (1, 1))
    w, h = size
    rot = int(rotation or 0) % 360
    span_x, span_y = (h, w) if rot in (90, 270) else (w, h)
    # Measured against the live game (getTileSpaceBounds): the origin is the
    # north-west corner for rotations 0/90, the north-east corner for 180 and the
    # south-west corner for 270.
    if rot == 180:
        start_x, start_y = int(x) - span_x + 1, int(y)
    elif rot == 270:
        start_x, start_y = int(x), int(y) - span_y + 1
    else:
        start_x, start_y = int(x), int(y)
    return {
        (start_x + i, start_y + j)
        for i in range(span_x)
        for j in range(span_y)
    }

def manhattan_distance(p1: Tuple[int, int], p2: Tuple[int, int]) -> int:
    return abs(p1[0] - p2[0]) + abs(p1[1] - p2[1])

# Underground belt pairing (calibrated on 1.5.6, bundle.js _computeOptimalDirect +
# live probe): a tunnel is two 1x1 entities on the same line of travel. The sender
# keeps the travel rotation with rotationVariant 0, the receiver uses the SAME
# rotation with rotationVariant 1 -- not the opposite one. execute_batch writes the
# rotation verbatim, so the game never auto-pairs them and the variant is what makes
# the receiver a receiver. An unpaired tunnel jams the feeding belt within seconds.
UNDERGROUND_MAX_TILES: Dict[int, int] = {0: 5, 1: 9}


def tunnel_rotation(entry: Tuple[int, int], exit_tile: Tuple[int, int]) -> Optional[int]:
    """Rotation (travel direction) of a tunnel from 'entry' to 'exit_tile'."""
    dx = int(exit_tile[0]) - int(entry[0])
    dy = int(exit_tile[1]) - int(entry[1])
    if dx and dy:
        return None
    if dx > 0:
        return 90
    if dx < 0:
        return 270
    if dy > 0:
        return 180
    if dy < 0:
        return 0
    return None


def plan_tunnel(
    entry: Tuple[int, int],
    exit_tile: Tuple[int, int],
    tier: int = 0,
) -> Optional[List[EntitySpec]]:
    """Sender + receiver pair spanning the gap between 'entry' and 'exit_tile'."""
    rotation = tunnel_rotation(entry, exit_tile)
    if rotation is None:
        return None
    distance = manhattan_distance((int(entry[0]), int(entry[1])),
                                  (int(exit_tile[0]), int(exit_tile[1])))
    max_tiles = UNDERGROUND_MAX_TILES.get(int(tier), 5)
    if distance < 1 or distance > max_tiles:
        return None
    return [
        EntitySpec(building="underground_belt", x=int(entry[0]), y=int(entry[1]),
                   rotation=rotation, rotationVariant=0),
        EntitySpec(building="underground_belt", x=int(exit_tile[0]), y=int(exit_tile[1]),
                   rotation=rotation, rotationVariant=1),
    ]

# ---------------------------------------------------------------------------
# Splitters / mergers (balancer building variants, calibrated on 1.5.6)
#
# The game exposes one building id "balancer" with five variants. Only the
# 1x1 splitter/merger variants are useful for routing:
#   splitter         1 in (back) -> 2 out: front and right side
#   splitter-inverse 1 in (back) -> 2 out: front and left side
#   merger           2 in (back + right side) -> 1 out front
#   merger-inverse   2 in (back + left side) -> 1 out front
# "back" always means the tile behind the building rotation, i.e. the feeding
# belt travels in the building rotation. Both rewards (reward_splitter,
# reward_merger) are unlocked in a normal save (verified live).
# ---------------------------------------------------------------------------

SPLITTER_VARIANTS = ("splitter", "splitter-inverse")
MERGER_VARIANTS = ("merger", "merger-inverse")


def patch_tiles(patch: Dict[str, Any]) -> List[Tuple[int, int]]:
    """Every tile a resource patch covers.

    A miner may sit on any tile of the patch, so one 2x2 vein can host four
    miners -- that is the cheapest throughput multiplier available: each lane is
    an independent miner -> ... -> hub run instead of one shared belt.
    """
    try:
        x = int(round(patch["tileX"]))
        y = int(round(patch["tileY"]))
        size = max(1, int(patch.get("size") or 1))
    except (KeyError, TypeError, ValueError):
        return []
    return [(x + dx, y + dy) for dy in range(size) for dx in range(size)]


def splitter_geometry(
    x: int,
    y: int,
    rotation: int = 0,
    variant: str = "splitter",
) -> Dict[str, Any]:
    """Ports of a 1x1 splitter/merger at (x, y).

    'side_rotation' is the travel direction of the belt that sits on the side
    tile, and it differs between the two roles -- calibrated on 1.5.6 with a
    live splitter at (102,49) rot 0: its side ejector pushed east into
    (103,49) and only a belt travelling east (rotation 90) carried the item
    away. A splitter pushes items out to its side, so that belt travels away
    from the machine; a merger pulls items in from its side, so the belt
    travels towards it. Getting this backwards silently jams the lane.
    """
    rot = int(rotation or 0) % 360
    front = ROTATION_TO_DIR[rot]
    side_sign = 1 if str(variant) in ("splitter", "merger") else -1
    side = rotate_vec((side_sign, 0), rot)
    if str(variant) in SPLITTER_VARIANTS:
        side_rotation = (rot + 90) % 360 if side_sign > 0 else (rot + 270) % 360
    else:
        side_rotation = (rot + 270) % 360 if side_sign > 0 else (rot + 90) % 360
    return {
        "origin": (int(x), int(y)),
        "rotation": rot,
        "back": (int(x) - front[0], int(y) - front[1]),
        "front": (int(x) + front[0], int(y) + front[1]),
        "side": (int(x) + side[0], int(y) + side[1]),
        "side_rotation": side_rotation,
    }


def plan_splitter(
    feed_tile: Tuple[int, int],
    rotation: int = 0,
    variant: str = "splitter",
    obstacles: Optional[Set[Tuple[int, int]]] = None,
) -> Optional[Tuple[List[EntitySpec], List[Tuple[int, int]]]]:
    """Split one belt feed into two lanes; returns (specs, [front_out, side_out])."""
    if variant not in SPLITTER_VARIANTS:
        return None
    rot = int(rotation or 0) % 360
    front = ROTATION_TO_DIR[rot]
    origin = (int(feed_tile[0]) + front[0], int(feed_tile[1]) + front[1])
    if obstacles and origin in obstacles:
        return None
    geo = splitter_geometry(origin[0], origin[1], rot, variant)
    if geo["back"] != (int(feed_tile[0]), int(feed_tile[1])):
        return None
    spec = EntitySpec(building="balancer", x=origin[0], y=origin[1], rotation=rot, variant=variant)
    return [spec], [geo["front"], geo["side"]]


def plan_merger(
    feed_tile: Tuple[int, int],
    rotation: int = 0,
    variant: str = "merger",
    obstacles: Optional[Set[Tuple[int, int]]] = None,
) -> Optional[Tuple[List[EntitySpec], Tuple[int, int]]]:
    """Merge the feed (and its side feed) into one lane; returns (specs, out_tile)."""
    if variant not in MERGER_VARIANTS:
        return None
    rot = int(rotation or 0) % 360
    front = ROTATION_TO_DIR[rot]
    origin = (int(feed_tile[0]) + front[0], int(feed_tile[1]) + front[1])
    if obstacles and origin in obstacles:
        return None
    geo = splitter_geometry(origin[0], origin[1], rot, variant)
    if geo["back"] != (int(feed_tile[0]), int(feed_tile[1])):
        return None
    spec = EntitySpec(building="balancer", x=origin[0], y=origin[1], rotation=rot, variant=variant)
    return [spec], geo["front"]




def plan_fanout(
    feed_tile: Tuple[int, int],
    rotation: int = 0,
    count: int = 2,
    variant: str = "splitter",
    obstacles: Optional[Set[Tuple[int, int]]] = None,
) -> Optional[Tuple[List[EntitySpec], List[Tuple[Tuple[int, int], int]]]]:
    """Spread one feed over 'count' lanes with a chain of splitters.

    Returns (specs, [(lane_tile, travel_rotation), ...]). 'count' lanes need
    count-1 splitters: each splitter sends its front lane away in its own
    rotation and hands the side lane to the next splitter, which sits directly
    on that side tile. The last splitter's side lane is the final branch.
    Every branch still has to be carried away by a belt or a machine -- an
    unclaimed lane compresses its splitter within seconds and stalls upstream.
    """
    if int(count) < 2 or variant not in SPLITTER_VARIANTS:
        return None
    tile = (int(feed_tile[0]), int(feed_tile[1]))
    rot = int(rotation or 0) % 360
    specs: List[EntitySpec] = []
    branches: List[Tuple[Tuple[int, int], int]] = []
    used: Set[Tuple[int, int]] = set(obstacles or ())
    for _ in range(int(count) - 1):
        planned = plan_splitter(tile, rot, variant, used)
        if planned is None:
            return None
        split_specs, outputs = planned
        spec = split_specs[0]
        if (int(spec.x), int(spec.y)) in used:
            return None
        used.add((int(spec.x), int(spec.y)))
        specs.extend(split_specs)
        front, side = outputs
        geo = splitter_geometry(spec.x, spec.y, rot, variant)
        branches.append((front, rot))
        tile, rot = side, geo["side_rotation"]
        if _ < int(count) - 2:
            # The lane handed to the next splitter still needs a belt: a splitter
            # ejects into the tile, it does not feed the next one across a gap.
            if tile in used:
                return None
            specs.append(EntitySpec(building="belt", x=tile[0], y=tile[1], rotation=rot))
            used.add(tile)
    branches.append((tile, rot))
    return specs, branches


def get_cutter_geometry(cx: int, cy: int, c_rot: int, keep_half: int):
    """
    Returns (footprint_tiles, t_input, in_dir, t_trash, t_out, out_dir):
    - c_rot: 0 (north), 90 (east), 180 (south), 270 (west)
    - keep_half: 0 (left half) or 1 (right half)
    """
    if c_rot == 0:
        footprint = {(cx, cy), (cx + 1, cy)}
        t_input = (cx, cy + 1)
        in_dir = 0
        s0 = (cx, cy - 1)
        s1 = (cx + 1, cy - 1)
        out_dir = 0
    elif c_rot == 90:
        footprint = {(cx, cy), (cx, cy + 1)}
        t_input = (cx - 1, cy)
        in_dir = 90
        s0 = (cx + 1, cy)
        s1 = (cx + 1, cy + 1)
        out_dir = 90
    elif c_rot == 180:
        footprint = {(cx - 1, cy), (cx, cy)}
        t_input = (cx, cy - 1)
        in_dir = 180
        s0 = (cx, cy + 1)
        s1 = (cx - 1, cy + 1)
        out_dir = 180
    else:  # 270
        footprint = {(cx, cy - 1), (cx, cy)}
        t_input = (cx + 1, cy)
        in_dir = 270
        s0 = (cx - 1, cy)
        s1 = (cx - 1, cy - 1)
        out_dir = 270

    t_trash = s0 if keep_half == 1 else s1
    t_out = s1 if keep_half == 1 else s0
    return footprint, t_input, in_dir, t_trash, t_out, out_dir

def get_painter_geometry(px: int, py: int, p_rot: int):
    """
    Returns (footprint_tiles, t_in_shape, shape_in_dir, t_in_color, color_in_dir, t_out, out_dir):
    """
    if p_rot == 0:
        footprint = {(px, py), (px + 1, py)}
        t_in_shape = (px - 1, py)
        shape_in_dir = 90
        t_in_color = (px + 1, py - 1)
        color_in_dir = 180
        t_out = (px + 2, py)
        out_dir = 90
    elif p_rot == 90:
        footprint = {(px, py), (px, py + 1)}
        t_in_shape = (px, py - 1)
        shape_in_dir = 180
        t_in_color = (px + 1, py + 1)
        color_in_dir = 270
        t_out = (px, py + 2)
        out_dir = 180
    elif p_rot == 180:
        footprint = {(px - 1, py), (px, py)}
        t_in_shape = (px + 1, py)
        shape_in_dir = 270
        t_in_color = (px - 1, py + 1)
        color_in_dir = 0
        t_out = (px - 2, py)
        out_dir = 270
    else:  # 270
        footprint = {(px, py - 1), (px, py)}
        t_in_shape = (px, py + 1)
        shape_in_dir = 0
        t_in_color = (px - 1, py - 1)
        color_in_dir = 90
        t_out = (px, py - 2)
        out_dir = 0

    return footprint, t_in_shape, shape_in_dir, t_in_color, color_in_dir, t_out, out_dir

class ConveyorRouter:
    def __init__(self, hub_bounds: Tuple[int, int, int, int] = (-2, -2, 4, 4)):
        # Hub bounds: x, y, w, h -> tiles occupied by Hub
        self.hub_x, self.hub_y, self.hub_w, self.hub_h = hub_bounds
        self.hub_tiles = {
            (self.hub_x + dx, self.hub_y + dy)
            for dx in range(self.hub_w)
            for dy in range(self.hub_h)
        }

    def is_blocked(self, tile: Tuple[int, int], obstacles: Set[Tuple[int, int]]) -> bool:
        return tile in self.hub_tiles or tile in obstacles

    def obstacles_from_entities(self, entities: List[Dict[str, Any]]) -> Set[Tuple[int, int]]:
        """Every tile occupied by an existing building (not just its origin).

        The game reports an entity by its origin tile; a 2x1 machine rotated 270
        degrees covers a tile that has no entity of its own. Recording origins only
        made the router plan into half of such a machine and the bridge then rejected
        the whole batch, so footprints are expanded here.
        """
        blocked: Set[Tuple[int, int]] = set()
        for ent in entities or []:
            try:
                x = int(round(ent.get("x", 0)))
                y = int(round(ent.get("y", 0)))
            except (TypeError, ValueError):
                continue
            blocked |= footprint_tiles(
                str(ent.get("building") or ""),
                x,
                y,
                int(ent.get("rotation") or 0),
                ent.get("variant"),
            )
        return blocked

    def find_path(
        self,
        start: Tuple[int, int],
        goal: Tuple[int, int],
        obstacles: Set[Tuple[int, int]],
        max_search: int = 5000,
        turn_penalty: float = 1.5
    ) -> Optional[List[Tuple[int, int]]]:
        """
        A* search for a 2D tile path from start to goal.
        Includes turn_penalty to heavily favor straight, clean, aesthetic conveyor runs
        over chaotic zigzagging (Manhattan bus routing).
        """
        if start == goal:
            return [start]

        # A fixed node budget silently fails on long runs: a 90-tile approach with
        # a turn penalty explores far more than 4000 states, so the planner would
        # report "no route" for any patch that is not next to the Hub. Scale the
        # budget with the distance instead, with a hard cap so a walled-off goal
        # still terminates quickly.
        budget = max(max_search, min(200000, 400 * (manhattan_distance(start, goal) + 10)))
        max_search = budget

        # state: (f_score, g_cost, current_tile, current_dir)
        open_set = []
        heapq.heappush(open_set, (manhattan_distance(start, goal), 0.0, start, (0, 0)))
        came_from: Dict[Tuple[Tuple[int, int], Tuple[int, int]], Tuple[Tuple[int, int], Tuple[int, int]]] = {}
        cost_so_far: Dict[Tuple[Tuple[int, int], Tuple[int, int]], float] = {(start, (0, 0)): 0.0}
        searched = 0
        final_state = None

        while open_set and searched < max_search:
            searched += 1
            _, current_cost, current, last_dir = heapq.heappop(open_set)

            if current == goal:
                final_state = (current, last_dir)
                break

            for delta in OFFSETS.keys():
                neighbor = (current[0] + delta[0], current[1] + delta[1])
                if neighbor != goal and self.is_blocked(neighbor, obstacles):
                    continue

                is_turn = (last_dir != (0, 0) and last_dir != delta)
                step_cost = 1.0 + (turn_penalty if is_turn else 0.0)
                new_cost = current_cost + step_cost
                next_state = (neighbor, delta)

                if next_state not in cost_so_far or new_cost < cost_so_far[next_state]:
                    cost_so_far[next_state] = new_cost
                    priority = new_cost + manhattan_distance(neighbor, goal)
                    heapq.heappush(open_set, (priority, new_cost, neighbor, delta))
                    came_from[next_state] = (current, last_dir)

        if not final_state:
            return None

        # Reconstruct path
        path = []
        curr_state = final_state
        visited = set()
        while curr_state in came_from and curr_state not in visited:
            visited.add(curr_state)
            path.append(curr_state[0])
            curr_state = came_from[curr_state]
        path.append(start)
        path.reverse()
        return path

    def path_to_belts(
        self,
        path: List[Tuple[int, int]],
        start_direction: Optional[int] = None,
        final_rotation: Optional[int] = None
    ) -> List[EntitySpec]:
        """Converts an ordered list of tiles into Belt EntitySpecs with correct rotations and rotationVariants."""
        if not path:
            return []

        specs = []
        for i in range(len(path)):
            curr = path[i]

            # Inbound movement vector into curr
            if i == 0:
                if start_direction is not None and start_direction in ROTATION_TO_DIR:
                    d_in = ROTATION_TO_DIR[start_direction]
                elif len(path) > 1:
                    d_in = (path[1][0] - curr[0], path[1][1] - curr[1])
                else:
                    d_in = (0, -1)
            else:
                d_in = (curr[0] - path[i - 1][0], curr[1] - path[i - 1][1])

            # Outbound movement vector out of curr
            if i < len(path) - 1:
                d_out = (path[i + 1][0] - curr[0], path[i + 1][1] - curr[1])
            else:
                if final_rotation is not None and final_rotation in ROTATION_TO_DIR:
                    d_out = ROTATION_TO_DIR[final_rotation]
                else:
                    d_out = d_in

            in_rot = OFFSETS.get(d_in, 0)
            out_rot = OFFSETS.get(d_out, in_rot)

            rot = in_rot
            rot_diff = (out_rot - in_rot) % 360

            if rot_diff == 270:
                # Left turn
                variant = 1
            elif rot_diff == 90:
                # Right turn
                variant = 2
            else:
                # Straight
                variant = 0

            specs.append(EntitySpec(
                building="belt",
                x=curr[0],
                y=curr[1],
                rotation=rot,
                rotationVariant=variant
            ))

        return specs

    def hub_entry_slots(self) -> List[Tuple[Tuple[int, int], int]]:
        """Every hub entry tile with the belt rotation that feeds it (16 slots)."""
        slots: List[Tuple[Tuple[int, int], int]] = []
        # Top side (y = -3, moving south/bottom into y = -2)
        for x in range(-2, 2):
            slots.append(((x, -3), 180))
        # Bottom side (y = 2, moving north/top into y = 1)
        for x in range(-2, 2):
            slots.append(((x, 2), 0))
        # Left side (x = -3, moving east/right into x = -2)
        for y in range(-2, 2):
            slots.append(((-3, y), 90))
        # Right side (x = 2, moving west/left into x = 1)
        for y in range(-2, 2):
            slots.append(((2, y), 270))
        return slots

    def find_hub_slot_for_rotation(
        self,
        rotation: int,
        from_pos: Tuple[int, int] = (0, 0),
        obstacles: Optional[Set[Tuple[int, int]]] = None
    ) -> Optional[Tuple[Tuple[int, int], int]]:
        """Nearest hub entry fed by a belt with this rotation, or None.

        A design whose last belt heads north can only enter the hub from the
        south side; matching the rotation keeps the port on the right edge.
        """
        want = int(rotation) % 360
        slots = [s for s in self.hub_entry_slots() if s[1] == want]
        if obstacles:
            free = [s for s in slots if s[0] not in obstacles]
            if free:
                slots = free
        if not slots:
            return None
        return min(slots, key=lambda s: manhattan_distance(from_pos, s[0]))

    def find_nearest_hub_slot(
        self,
        from_pos: Tuple[int, int],
        obstacles: Optional[Set[Tuple[int, int]]] = None
    ) -> Tuple[Tuple[int, int], int]:
        """
        Returns the optimal ((entry_x, entry_y), belt_rotation_into_hub)
        for any source position.
        Hub occupies [-2..1, -2..1].
        """
        slots = self.hub_entry_slots()

        if obstacles:
            free_slots = [s for s in slots if s[0] not in obstacles]
            if free_slots:
                slots = free_slots

        best_slot = min(slots, key=lambda s: manhattan_distance(from_pos, s[0]))
        return best_slot

    def plan_miner_and_conveyor(
        self,
        patch_tile: Tuple[int, int],
        hub_entry_tile: Tuple[int, int],
        entry_direction: int,
        obstacles: Set[Tuple[int, int]]
    ) -> Optional[List[EntitySpec]]:
        """
        Plans a miner on the patch and an aesthetic conveyor belt directly connecting into the Hub.
        """
        miner_x, miner_y = int(round(patch_tile[0])), int(round(patch_tile[1]))

        # Find best exit direction from the miner towards the hub entry
        best_delta = None
        min_dist = float("inf")
        for delta in OFFSETS.keys():
            neighbor = (miner_x + delta[0], miner_y + delta[1])
            if not self.is_blocked(neighbor, obstacles):
                d = manhattan_distance(neighbor, hub_entry_tile)
                if d < min_dist:
                    min_dist = d
                    best_delta = delta

        if not best_delta:
            return None

        miner_rot = OFFSETS[best_delta]
        miner_spec = EntitySpec(
            building="miner",
            x=miner_x,
            y=miner_y,
            rotation=miner_rot,
            variant="default"
        )

        belt_start = (miner_x + best_delta[0], miner_y + best_delta[1])
        obs = obstacles | {(miner_x, miner_y)}

        path = self.find_path(belt_start, hub_entry_tile, obs)
        if not path:
            return None

        belt_specs = self.path_to_belts(path, start_direction=miner_rot, final_rotation=entry_direction)
        return [miner_spec] + belt_specs

    def plan_cutter_and_conveyor(
        self,
        patch_tile: Tuple[int, int],
        hub_entry_tile: Tuple[int, int],
        entry_direction: int,
        obstacles: Set[Tuple[int, int]],
        keep_half: int = 0,
        rotation: int = 0
    ) -> Optional[List[EntitySpec]]:
        """
        Plans a compact, symmetrical processing block:
        Miner -> Inbound Belt -> Cutter (2x1) -> Trash on unwanted output -> (Optional Rotater) -> Outbound Belt -> Hub.
        """
        miner_x, miner_y = int(round(patch_tile[0])), int(round(patch_tile[1]))

        best_delta = None
        min_dist = float("inf")
        for delta in OFFSETS.keys():
            neighbor = (miner_x + delta[0], miner_y + delta[1])
            if not self.is_blocked(neighbor, obstacles):
                d = manhattan_distance(neighbor, hub_entry_tile)
                if d < min_dist:
                    min_dist = d
                    best_delta = delta

        if not best_delta:
            return None

        miner_rot = OFFSETS[best_delta]
        miner_spec = EntitySpec(
            building="miner",
            x=miner_x,
            y=miner_y,
            rotation=miner_rot,
            variant="default"
        )

        belt_start = (miner_x + best_delta[0], miner_y + best_delta[1])
        base_obs = obstacles | {(miner_x, miner_y)}

        best_plan = None
        min_total_cost = float("inf")

        # Determine rotater variant if rotation is needed
        rot_variant = None
        if rotation == 90:
            rot_variant = "default"  # CW
        elif rotation == 180:
            rot_variant = "rotate180"
        elif rotation == 270:
            rot_variant = "ccw"

        # Preferred cutter orientations sorted by alignment with general vector to Hub
        dx_to_hub = hub_entry_tile[0] - miner_x
        dy_to_hub = hub_entry_tile[1] - miner_y
        orientations = [0, 90, 180, 270]
        if abs(dx_to_hub) > abs(dy_to_hub):
            target_rot = 90 if dx_to_hub > 0 else 270
        else:
            target_rot = 180 if dy_to_hub > 0 else 0
        orientations.sort(key=lambda r: 0 if r == target_rot else (1 if abs(r - target_rot) == 90 else 2))

        # Scan a local grid around the patch for a compact, neat cutter installation
        for dy in range(-8, 9):
            for dx in range(-8, 9):
                cx = miner_x + dx
                cy = miner_y + dy

                for c_rot in orientations:
                    footprint, t_input, in_dir, t_trash, t_raw_out, out_dir = get_cutter_geometry(cx, cy, c_rot, keep_half)
                    needed = footprint | {t_input, t_trash, t_raw_out}

                    if rot_variant:
                        dx_o, dy_o = ROTATION_TO_DIR[out_dir]
                        t_rotater = t_raw_out
                        t_out = (t_rotater[0] + dx_o, t_rotater[1] + dy_o)
                        needed |= {t_rotater, t_out}
                    else:
                        t_rotater = None
                        t_out = t_raw_out

                    if any(self.is_blocked(t, base_obs) for t in needed):
                        continue

                    cutter_occupied = footprint | {t_trash}
                    if t_rotater:
                        cutter_occupied.add(t_rotater)

                    # Path 1: miner -> cutter input
                    obs1 = base_obs | cutter_occupied | {t_out}
                    path1 = self.find_path(belt_start, t_input, obs1, max_search=1200)
                    if not path1:
                        continue

                    # Path 2: processing output -> hub
                    obs2 = base_obs | set(path1) | cutter_occupied
                    path2 = self.find_path(t_out, hub_entry_tile, obs2, max_search=2500)
                    if not path2:
                        continue

                    # Cost metric balances compact closeness to miner and straight lines
                    cost = len(path1) * 1.5 + len(path2)
                    if cost < min_total_cost:
                        min_total_cost = cost
                        best_plan = (cx, cy, c_rot, t_trash, t_rotater, out_dir, in_dir, path1, path2)

        if not best_plan:
            return None

        cx, cy, c_rot, t_trash, t_rotater, out_dir, in_dir, path1, path2 = best_plan

        path1_belts = self.path_to_belts(path1, start_direction=miner_rot, final_rotation=in_dir)

        cutter_spec = EntitySpec(
            building="cutter",
            x=cx,
            y=cy,
            rotation=c_rot,
            variant="default"
        )

        trash_spec = EntitySpec(
            building="trash",
            x=t_trash[0],
            y=t_trash[1],
            rotation=out_dir,
            variant="default"
        )

        mid_machines = [cutter_spec, trash_spec]
        if t_rotater and rot_variant:
            mid_machines.append(EntitySpec(
                building="rotater",
                x=t_rotater[0],
                y=t_rotater[1],
                rotation=out_dir,
                variant=rot_variant
            ))

        path2_belts = self.path_to_belts(path2, start_direction=out_dir, final_rotation=entry_direction)
        return [miner_spec] + path1_belts + mid_machines + path2_belts

    # ------------------------------------------------------------------ #
    # Multi-stage cut/rotate pipelines (level 6 "Cu------" and friends)
    # ------------------------------------------------------------------ #

    def plan_chain_and_conveyor(
        self,
        patch_tile: Tuple[int, int],
        hub_entry_tile: Tuple[int, int],
        entry_direction: int,
        obstacles: Set[Tuple[int, int]],
        chain: List[Dict[str, Any]],
        spine_dir: Optional[int] = None
    ) -> Optional[List[EntitySpec]]:
        """
        Plans miner -> [cutter | rotater]* -> Hub for an ordered operation chain.

        Geometry (verified against the live game, see router.get_cutter_geometry):
          * a cutter with rotation r sits at origin O, occupies {O, O+p} and is fed by a belt
            on O-f; it ejects the two halves onto O+f (left half) and O+f+p (right half);
          * a rotater sits at M, is fed by a belt on M-f and ejects onto M+f;
          * f = ROTATION_TO_DIR[r], p = right normal of f.

        Every cutter's unwanted half is dropped straight into a trash placed on that output
        tile: a belt that dead-ends without a receiver saturates after ~4 s and stalls the
        whole pipeline, which is the classic "cutter produces nothing" failure.
        """
        if not chain:
            return None

        miner_x, miner_y = int(round(patch_tile[0])), int(round(patch_tile[1]))
        miner_tile = (miner_x, miner_y)

        if spine_dir is not None:
            candidates = [spine_dir]
        else:
            # Prefer a spine pointing at the Hub, then the opposite, then the two laterals.
            candidates = [
                entry_direction,
                (entry_direction + 180) % 360,
                (entry_direction + 90) % 360,
                (entry_direction + 270) % 360,
            ]

        best_specs: Optional[List[EntitySpec]] = None
        best_belt_count = float("inf")
        for rot in candidates:
            attempt = self._layout_chain(
                miner_tile, rot, hub_entry_tile, entry_direction, obstacles, chain
            )
            if attempt is None:
                continue
            specs, belt_count = attempt
            if belt_count < best_belt_count:
                best_specs, best_belt_count = specs, belt_count
        return best_specs

    def _layout_chain(
        self,
        miner_tile: Tuple[int, int],
        spine_rotation: int,
        hub_entry_tile: Tuple[int, int],
        entry_direction: int,
        obstacles: Set[Tuple[int, int]],
        chain: List[Dict[str, Any]]
    ) -> Optional[Tuple[List[EntitySpec], int]]:
        f = ROTATION_TO_DIR[spine_rotation]
        p = (-f[1], f[0])

        specs: List[EntitySpec] = []
        used: Set[Tuple[int, int]] = set()

        def is_free(tile: Tuple[int, int]) -> bool:
            return (
                tile not in self.hub_tiles
                and tile not in obstacles
                and tile not in used
            )

        def step(tile: Tuple[int, int], times: int = 1) -> Tuple[int, int]:
            return (tile[0] + f[0] * times, tile[1] + f[1] * times)

        belted: Set[Tuple[int, int]] = set()

        def belt(tile: Tuple[int, int]) -> None:
            if tile in belted:
                return
            belted.add(tile)
            used.add(tile)
            specs.append(EntitySpec(
                building="belt",
                x=tile[0],
                y=tile[1],
                rotation=spine_rotation,
                rotationVariant=0,
            ))

        if not is_free(miner_tile):
            return None
        used.add(miner_tile)
        specs.append(EntitySpec(
            building="miner",
            x=miner_tile[0],
            y=miner_tile[1],
            rotation=spine_rotation,
            variant="default",
        ))

        # feed = tile that must hold a belt pushing into the next machine.
        feed = step(miner_tile)

        for op in chain:
            if op.get("op") == "cut":
                origin = step(feed)                      # O, fed by the belt on O-f
                second = (origin[0] + p[0], origin[1] + p[1])
                left_out = step(origin)                  # O+f   -> left half  (slot 0)
                right_out = (left_out[0] + p[0], left_out[1] + p[1])  # O+f+p -> right half (slot 1)
                keep_half = int(op.get("keep_half", 0))
                keep = left_out if keep_half == 0 else right_out
                reject = right_out if keep_half == 0 else left_out

                needed = [origin, second, keep, reject]
                if feed not in belted:
                    needed.insert(0, feed)
                if len(set(needed)) != len(needed) or not all(is_free(t) for t in needed):
                    return None

                belt(feed)
                used.update({origin, second})
                specs.append(EntitySpec(
                    building="cutter",
                    x=origin[0],
                    y=origin[1],
                    rotation=spine_rotation,
                    rotationVariant=0,
                    variant="default",
                ))
                used.add(reject)
                specs.append(EntitySpec(
                    building="trash",
                    x=reject[0],
                    y=reject[1],
                    rotation=0,
                    variant="default",
                ))
                belt(keep)
                feed = keep

            elif op.get("op") == "rotate":
                degrees = int(op.get("degrees", 90)) % 360
                variant = {90: "default", 180: "rotate180", 270: "ccw"}.get(degrees)
                if variant is None:
                    return None
                machine = step(feed)
                out = step(machine)

                needed = [machine, out]
                if feed not in belted:
                    needed.insert(0, feed)
                if len(set(needed)) != len(needed) or not all(is_free(t) for t in needed):
                    return None

                belt(feed)
                used.add(machine)
                specs.append(EntitySpec(
                    building="rotater",
                    x=machine[0],
                    y=machine[1],
                    rotation=spine_rotation,
                    rotationVariant=0,
                    variant=variant,
                ))
                belt(out)
                feed = out

            else:
                return None

        # Final approach: route belts from the tile after the last stage into the Hub slot.
        approach_start = step(feed)
        path = self.find_path(
            approach_start, hub_entry_tile, obstacles | used, max_search=4000
        )
        if not path:
            return None

        approach = self.path_to_belts(
            path, start_direction=spine_rotation, final_rotation=entry_direction
        )
        for spec in approach:
            if (spec.x, spec.y) in used:
                return None

        return specs + approach, len(approach)

    def plan_painting_line(
        self,
        shape_patch_tile: Tuple[int, int],
        color_patch_tile: Tuple[int, int],
        hub_entry_tile: Tuple[int, int],
        entry_direction: int,
        obstacles: Set[Tuple[int, int]]
    ) -> Optional[List[EntitySpec]]:
        """
        Plans a compact, aesthetic painting production line:
        - Shape Miner -> Conveyor into Painter shape input at (px, py) from left (rot 90).
        - Color Miner -> Conveyor into Painter color input at (px+1, py) from top (rot 180).
        - Painter (2x1 at (px, py), rotation 0).
        - Outbound Conveyor from (px+2, py) with rotation 90 -> Hub entry slot.
        """
        sm_x, sm_y = int(round(shape_patch_tile[0])), int(round(shape_patch_tile[1]))
        cm_x, cm_y = int(round(color_patch_tile[0])), int(round(color_patch_tile[1]))

        # 1. Best delta for shape miner
        best_sm_delta = None
        min_sm_dist = float("inf")
        for delta in OFFSETS.keys():
            n = (sm_x + delta[0], sm_y + delta[1])
            if not self.is_blocked(n, obstacles):
                d = manhattan_distance(n, hub_entry_tile)
                if d < min_sm_dist:
                    min_sm_dist = d
                    best_sm_delta = delta

        # 2. Best delta for color miner
        best_cm_delta = None
        min_cm_dist = float("inf")
        for delta in OFFSETS.keys():
            n = (cm_x + delta[0], cm_y + delta[1])
            if not self.is_blocked(n, obstacles):
                d = manhattan_distance(n, hub_entry_tile)
                if d < min_cm_dist:
                    min_cm_dist = d
                    best_cm_delta = delta

        if not best_sm_delta or not best_cm_delta:
            return None

        sm_rot = OFFSETS[best_sm_delta]
        cm_rot = OFFSETS[best_cm_delta]

        shape_belt_start = (sm_x + best_sm_delta[0], sm_y + best_sm_delta[1])
        color_belt_start = (cm_x + best_cm_delta[0], cm_y + best_cm_delta[1])

        base_obs = obstacles | {(sm_x, sm_y), (cm_x, cm_y)}

        best_plan = None
        min_total_cost = float("inf")

        # Scan candidate locations for painter placement near Hub entry tile
        hx, hy = hub_entry_tile
        for py in range(hy - 6, hy + 7):
            for px in range(hx - 6, hx + 7):
                for p_rot in [0, 90, 180, 270]:
                    footprint, t_in_shape, shape_in_dir, t_in_color, color_in_dir, t_out, out_dir = get_painter_geometry(px, py, p_rot)
                    needed = footprint | {t_in_shape, t_in_color, t_out}
                    if any(self.is_blocked(t, base_obs) for t in needed):
                        continue
                    # The miner feed tile must be outside the painter footprint: the belts
                    # feeding the painter cannot share a tile with the machine itself.
                    if shape_belt_start in footprint or color_belt_start in footprint:
                        continue
                    if shape_belt_start == color_belt_start:
                        continue
                    if t_out in footprint or t_in_shape in footprint or t_in_color in footprint:
                        continue

                    # Path 1 (Fast Prune): Painter output -> Hub entry
                    obs_out = base_obs | footprint | {t_in_shape, t_in_color}
                    path_out = self.find_path(t_out, hub_entry_tile, obs_out, max_search=400)
                    if not path_out:
                        continue

                    # Path 2: shape miner -> painter shape input
                    obs1 = base_obs | footprint | {t_in_color, t_out, hub_entry_tile} | set(path_out)
                    path_shape = self.find_path(shape_belt_start, t_in_shape, obs1, max_search=2000)
                    if not path_shape:
                        continue

                    # Path 3: color miner -> painter color input
                    obs2 = base_obs | footprint | {t_in_shape, t_out, hub_entry_tile} | set(path_shape) | set(path_out)
                    path_color = self.find_path(color_belt_start, t_in_color, obs2, max_search=2000)
                    if not path_color:
                        continue

                    # Reject crossing / overlapping conveyor runs and any belt that would
                    # sit on the painter footprint or on the other miner's feed tile.
                    tiles_shape = set(path_shape)
                    tiles_color = set(path_color)
                    tiles_out = set(path_out)
                    if (tiles_shape & tiles_color) or (tiles_shape & tiles_out) or (tiles_color & tiles_out):
                        continue
                    if (tiles_shape | tiles_color | tiles_out) & footprint:
                        continue
                    if (tiles_color | tiles_out) & {shape_belt_start}:
                        continue
                    if (tiles_shape | tiles_out) & {color_belt_start}:
                        continue

                    cost = len(path_shape) + len(path_color) + len(path_out)
                    if cost < min_total_cost:
                        min_total_cost = cost
                        best_plan = (px, py, p_rot, shape_in_dir, color_in_dir, out_dir, path_shape, path_color, path_out)

        if not best_plan:
            return None

        px, py, p_rot, shape_in_dir, color_in_dir, out_dir, path_shape, path_color, path_out = best_plan

        shape_miner = EntitySpec(building="miner", x=sm_x, y=sm_y, rotation=sm_rot, variant="default")
        color_miner = EntitySpec(building="miner", x=cm_x, y=cm_y, rotation=cm_rot, variant="default")
        painter = EntitySpec(building="painter", x=px, y=py, rotation=p_rot, variant="default")

        belts_shape = self.path_to_belts(path_shape, start_direction=sm_rot, final_rotation=shape_in_dir)
        belts_color = self.path_to_belts(path_color, start_direction=cm_rot, final_rotation=color_in_dir)
        belts_out = self.path_to_belts(path_out, start_direction=out_dir, final_rotation=entry_direction)

        return [shape_miner, color_miner, painter] + belts_shape + belts_color + belts_out

    def plan_cut_and_paint_line(
        self,
        shape_patch_tile: Tuple[int, int],
        color_patch_tile: Tuple[int, int],
        hub_entry_tile: Tuple[int, int],
        entry_direction: int,
        obstacles: Set[Tuple[int, int]],
        keep_half: int = 1,
        rotation: int = 0
    ) -> Optional[List[EntitySpec]]:
        """
        Plans a compact, aesthetic cut & paint production line with 4-way machine orientation:
        - Raw Shape Miner -> Inbound Conveyor -> Cutter (2x1, any 4 orientations) -> Trash on unwanted half.
        - Kept half output -> Optional inline Rotater (if rotation != 0) -> Conveyor into Painter shape input.
        - Color Miner -> Conveyor into Painter color input (Painter 2x1, any 4 orientations).
        - Painter output -> Conveyor -> Hub entry slot.
        """
        sm_x, sm_y = int(round(shape_patch_tile[0])), int(round(shape_patch_tile[1]))
        cm_x, cm_y = int(round(color_patch_tile[0])), int(round(color_patch_tile[1]))

        # 1. Best delta for shape miner
        best_sm_delta = None
        min_sm_dist = float("inf")
        for delta in OFFSETS.keys():
            n = (sm_x + delta[0], sm_y + delta[1])
            if not self.is_blocked(n, obstacles):
                d = manhattan_distance(n, hub_entry_tile)
                if d < min_sm_dist:
                    min_sm_dist = d
                    best_sm_delta = delta

        # 2. Best delta for color miner
        best_cm_delta = None
        min_cm_dist = float("inf")
        for delta in OFFSETS.keys():
            n = (cm_x + delta[0], cm_y + delta[1])
            if not self.is_blocked(n, obstacles):
                d = manhattan_distance(n, hub_entry_tile)
                if d < min_cm_dist:
                    min_cm_dist = d
                    best_cm_delta = delta

        if not best_sm_delta or not best_cm_delta:
            return None

        sm_rot = OFFSETS[best_sm_delta]
        cm_rot = OFFSETS[best_cm_delta]

        shape_belt_start = (sm_x + best_sm_delta[0], sm_y + best_sm_delta[1])
        color_belt_start = (cm_x + best_cm_delta[0], cm_y + best_cm_delta[1])

        base_obs = obstacles | {(sm_x, sm_y), (cm_x, cm_y)}

        rot_variant = None
        if rotation == 90:
            rot_variant = "default"
        elif rotation == 180:
            rot_variant = "rotate180"
        elif rotation == 270:
            rot_variant = "ccw"

        # 3. Search best Cutter placements across all 4 orientations
        dx_to_hub = hub_entry_tile[0] - sm_x
        dy_to_hub = hub_entry_tile[1] - sm_y
        c_orientations = [0, 90, 180, 270]
        if abs(dx_to_hub) > abs(dy_to_hub):
            target_c_rot = 90 if dx_to_hub > 0 else 270
        else:
            target_c_rot = 180 if dy_to_hub > 0 else 0
        c_orientations.sort(key=lambda r: 0 if r == target_c_rot else (1 if abs(r - target_c_rot) == 90 else 2))

        cutter_candidates = []
        for dy in range(-6, 7):
            for dx in range(-6, 7):
                cx = sm_x + dx
                cy = sm_y + dy
                for c_rot in c_orientations:
                    footprint, t_input, in_dir, t_trash, t_raw_out, c_out_dir = get_cutter_geometry(cx, cy, c_rot, keep_half)
                    needed = footprint | {t_input, t_trash, t_raw_out}
                    if rot_variant:
                        dx_o, dy_o = ROTATION_TO_DIR[c_out_dir]
                        t_rotater = t_raw_out
                        t_cutter_out = (t_rotater[0] + dx_o, t_rotater[1] + dy_o)
                        needed |= {t_rotater, t_cutter_out}
                    else:
                        t_rotater = None
                        t_cutter_out = t_raw_out

                    if any(self.is_blocked(t, base_obs) for t in needed):
                        continue

                    cutter_occupied = footprint | {t_trash}
                    if t_rotater:
                        cutter_occupied.add(t_rotater)

                    obs_c = base_obs | cutter_occupied | {t_cutter_out}
                    p_in = self.find_path(shape_belt_start, t_input, obs_c, max_search=800)
                    if not p_in:
                        continue

                    cost = len(p_in) * 1.5 + manhattan_distance(t_cutter_out, hub_entry_tile)
                    cutter_candidates.append((cost, cx, cy, c_rot, t_trash, t_rotater, t_cutter_out, c_out_dir, in_dir, p_in, cutter_occupied))

        if not cutter_candidates:
            return None

        cutter_candidates.sort(key=lambda c: c[0])
        best_overall_plan = None
        min_total_cost = float("inf")

        hx, hy = hub_entry_tile
        for _, cx, cy, c_rot, t_trash, t_rotater, t_cutter_out, c_out_dir, in_dir, path_sm_to_cutter, cutter_occupied in cutter_candidates[:2]:
            cutter_obs = base_obs | set(path_sm_to_cutter) | cutter_occupied

            # 4. Search candidate locations for Painter placement near Hub entry tile
            for py in range(hy - 6, hy + 7):
                for px in range(hx - 6, hx + 7):
                    for p_rot in [0, 90, 180, 270]:
                        p_footprint, t_in_shape, shape_in_dir, t_in_color, color_in_dir, t_out, p_out_dir = get_painter_geometry(px, py, p_rot)
                        needed = p_footprint | {t_in_shape, t_in_color, t_out}
                        if any(self.is_blocked(t, cutter_obs) for t in needed):
                            continue

                        # Path 1 (Fast Prune): Painter output to Hub entry slot
                        obs_out = cutter_obs | p_footprint | {t_in_shape, t_in_color}
                        path_out = self.find_path(t_out, hub_entry_tile, obs_out, max_search=400)
                        if not path_out:
                            continue

                        # Path 2: Cutter output (facing c_out_dir) to Painter shape input
                        obs1 = cutter_obs | p_footprint | {t_in_color, t_out, hub_entry_tile} | set(path_out)
                        path_shape = self.find_path(t_cutter_out, t_in_shape, obs1, max_search=2000)
                        if not path_shape:
                            continue

                        # Path 3: Color miner to Painter color input
                        obs2 = cutter_obs | p_footprint | {t_in_shape, t_out, hub_entry_tile} | set(path_shape) | set(path_out)
                        path_color = self.find_path(color_belt_start, t_in_color, obs2, max_search=2000)
                        if not path_color:
                            continue

                        total_cost = len(path_sm_to_cutter) + len(path_shape) + len(path_color) + len(path_out)
                        if total_cost < min_total_cost:
                            min_total_cost = total_cost
                            best_overall_plan = (
                                cx, cy, c_rot, t_trash, t_rotater, c_out_dir, in_dir, path_sm_to_cutter,
                                px, py, p_rot, shape_in_dir, color_in_dir, p_out_dir,
                                path_shape, path_color, path_out
                            )

            if best_overall_plan:
                break

        if not best_overall_plan:
            return None

        (
            cx, cy, c_rot, t_trash, t_rotater, c_out_dir, in_dir, path_sm_to_cutter,
            px, py, p_rot, shape_in_dir, color_in_dir, p_out_dir,
            path_shape, path_color, path_out
        ) = best_overall_plan

        shape_miner = EntitySpec(building="miner", x=sm_x, y=sm_y, rotation=sm_rot, variant="default")
        color_miner = EntitySpec(building="miner", x=cm_x, y=cm_y, rotation=cm_rot, variant="default")
        cutter_spec = EntitySpec(building="cutter", x=cx, y=cy, rotation=c_rot, variant="default")
        trash_spec = EntitySpec(building="trash", x=t_trash[0], y=t_trash[1], rotation=c_out_dir, variant="default")
        painter_spec = EntitySpec(building="painter", x=px, y=py, rotation=p_rot, variant="default")

        mid_machines = [cutter_spec, trash_spec]
        if t_rotater and rot_variant:
            mid_machines.append(EntitySpec(
                building="rotater",
                x=t_rotater[0],
                y=t_rotater[1],
                rotation=c_out_dir,
                variant=rot_variant
            ))

        belts_sm_to_cutter = self.path_to_belts(path_sm_to_cutter, start_direction=sm_rot, final_rotation=in_dir)
        belts_shape = self.path_to_belts(path_shape, start_direction=c_out_dir, final_rotation=shape_in_dir)
        belts_color = self.path_to_belts(path_color, start_direction=cm_rot, final_rotation=color_in_dir)
        belts_out = self.path_to_belts(path_out, start_direction=p_out_dir, final_rotation=entry_direction)

        return (
            [shape_miner] + belts_sm_to_cutter + mid_machines +
            [color_miner, painter_spec] + belts_shape + belts_color + belts_out
        )


    def plan_mix_and_paint_line(
        self,
        shape_patch_tile: Tuple[int, int],
        color1_patch_tile: Tuple[int, int],
        color2_patch_tile: Tuple[int, int],
        hub_entry_tile: Tuple[int, int],
        entry_direction: int,
        obstacles: Set[Tuple[int, int]]
    ) -> Optional[List[EntitySpec]]:
        """
        Plans a compact, modular multi-stage production line:
        - Shape Miner on shape_patch_tile (e.g. CuCuCuCu).
        - Color 1 Miner on color1_patch_tile (e.g. Red).
        - Color 2 Miner on color2_patch_tile (e.g. Blue).
        - Color Mixer (2x1 at (px+1, py-2), rotation 180) mixing Color 1 + Color 2 into composite dye (e.g. Purple).
        - Direct vertical feeder belt at (px+1, py-1) with rotation 180 (South) into Painter.
        - Painter (2x1 at (px, py), rotation 0) receiving shape from left (East 90) and mixed dye from top (South 180).
        - Outbound conveyor from (px+2, py) with rotation 90 (East) directly into Hub entry slot.
        """
        sm_x, sm_y = int(round(shape_patch_tile[0])), int(round(shape_patch_tile[1]))
        c1_x, c1_y = int(round(color1_patch_tile[0])), int(round(color1_patch_tile[1]))
        c2_x, c2_y = int(round(color2_patch_tile[0])), int(round(color2_patch_tile[1]))

        # 1. Best delta for shape miner
        best_sm_delta = None
        min_sm_dist = float("inf")
        for delta in OFFSETS.keys():
            n = (sm_x + delta[0], sm_y + delta[1])
            if not self.is_blocked(n, obstacles):
                d = manhattan_distance(n, hub_entry_tile)
                if d < min_sm_dist:
                    min_sm_dist = d
                    best_sm_delta = delta

        # 2. Best delta for color 1 miner
        best_c1_delta = None
        min_c1_dist = float("inf")
        for delta in OFFSETS.keys():
            n = (c1_x + delta[0], c1_y + delta[1])
            if not self.is_blocked(n, obstacles):
                d = manhattan_distance(n, hub_entry_tile)
                if d < min_c1_dist:
                    min_c1_dist = d
                    best_c1_delta = delta

        # 3. Best delta for color 2 miner
        best_c2_delta = None
        min_c2_dist = float("inf")
        for delta in OFFSETS.keys():
            n = (c2_x + delta[0], c2_y + delta[1])
            if not self.is_blocked(n, obstacles):
                d = manhattan_distance(n, hub_entry_tile)
                if d < min_c2_dist:
                    min_c2_dist = d
                    best_c2_delta = delta

        if not best_sm_delta or not best_c1_delta or not best_c2_delta:
            return None

        sm_rot = OFFSETS[best_sm_delta]
        c1_rot = OFFSETS[best_c1_delta]
        c2_rot = OFFSETS[best_c2_delta]

        shape_belt_start = (sm_x + best_sm_delta[0], sm_y + best_sm_delta[1])
        c1_belt_start = (c1_x + best_c1_delta[0], c1_y + best_c1_delta[1])
        c2_belt_start = (c2_x + best_c2_delta[0], c2_y + best_c2_delta[1])

        base_obs = obstacles | {(sm_x, sm_y), (c1_x, c1_y), (c2_x, c2_y)}

        best_plan = None
        min_total_cost = float("inf")

        center_x = (sm_x + c1_x + hub_entry_tile[0]) // 3
        center_y = (sm_y + c1_y + hub_entry_tile[1]) // 3

        # Prioritize candidate cells near the Hub entry slot for clean, compact delivery runs
        search_candidates = []
        for dy in range(-8, 9):
            for dx in range(-8, 9):
                search_candidates.append((hub_entry_tile[0] + dx, hub_entry_tile[1] + dy))
        # Fallback to geometric center
        for dy in range(-8, 9):
            for dx in range(-8, 9):
                cand = (center_x + dx, center_y + dy)
                if cand not in search_candidates:
                    search_candidates.append(cand)

        for px, py in search_candidates:
            t_p1 = (px, py)
            t_p2 = (px + 1, py)
            t_m1 = (px, py - 2)
            t_m2 = (px + 1, py - 2)
            t_mid_belt = (px + 1, py - 1)
            t_in_c1 = (px + 1, py - 3)
            t_in_c2 = (px, py - 3)
            t_in_shape = (px - 1, py)
            t_out = (px + 2, py)

            cell_footprint = {t_p1, t_p2, t_m1, t_m2, t_mid_belt, t_in_c1, t_in_c2, t_in_shape, t_out}
            if any(self.is_blocked(t, base_obs) for t in cell_footprint):
                continue

            # Path 1: Output from (px+2, py) to hub_entry_tile
            obs_out = base_obs | cell_footprint
            obs_out.discard(t_out)
            path_out = self.find_path(t_out, hub_entry_tile, obs_out, max_search=3000)
            if not path_out:
                continue

            # Path 2: Shape from shape_belt_start to t_in_shape
            obs_shape = base_obs | cell_footprint | set(path_out)
            obs_shape.discard(t_in_shape)
            path_shape = self.find_path(shape_belt_start, t_in_shape, obs_shape, max_search=4000)
            if not path_shape:
                continue

            # Path 3: Color 1 from c1_belt_start to t_in_c1
            obs_c1 = base_obs | cell_footprint | set(path_out) | set(path_shape)
            obs_c1.discard(t_in_c1)
            path_c1 = self.find_path(c1_belt_start, t_in_c1, obs_c1, max_search=4000)
            if not path_c1:
                continue

            # Path 4: Color 2 from c2_belt_start to t_in_c2
            obs_c2 = base_obs | cell_footprint | set(path_out) | set(path_shape) | set(path_c1)
            obs_c2.discard(t_in_c2)
            path_c2 = self.find_path(c2_belt_start, t_in_c2, obs_c2, max_search=5000)
            if not path_c2:
                continue

            cost = len(path_out) + len(path_shape) + len(path_c1) + len(path_c2)
            if cost < min_total_cost:
                min_total_cost = cost
                best_plan = (px, py, path_out, path_shape, path_c1, path_c2)
                break

        if not best_plan:
            return None

        px, py, path_out, path_shape, path_c1, path_c2 = best_plan
        specs = []

        # Miners
        specs.append(EntitySpec(building="miner", x=sm_x, y=sm_y, rotation=sm_rot, variant="default"))
        specs.append(EntitySpec(building="miner", x=c1_x, y=c1_y, rotation=c1_rot, variant="default"))
        specs.append(EntitySpec(building="miner", x=c2_x, y=c2_y, rotation=c2_rot, variant="default"))

        # Input belt paths
        specs.extend(self.path_to_belts(path_shape, start_direction=sm_rot, final_rotation=90))
        specs.extend(self.path_to_belts(path_c1, start_direction=c1_rot, final_rotation=180))
        specs.extend(self.path_to_belts(path_c2, start_direction=c2_rot, final_rotation=180))

        # Mixer at (px+1, py-2) with rotation 180 (occupies (px, py-2) and (px+1, py-2))
        specs.append(EntitySpec(building="mixer", x=px + 1, y=py - 2, rotation=180, variant="default"))

        # Interconnecting belt from mixer ejector to painter
        specs.append(EntitySpec(building="belt", x=px + 1, y=py - 1, rotation=180, variant="default"))

        # Painter at (px, py) with rotation 0
        specs.append(EntitySpec(building="painter", x=px, y=py, rotation=0, variant="default"))

        # Outbound path to hub
        specs.extend(self.path_to_belts(path_out, start_direction=90, final_rotation=entry_direction))

        return specs

    def plan_parallel_lines(
        self,
        build_one: Callable[[Tuple[int, int], Tuple[int, int], int, Set[Tuple[int, int]]], Optional[List[EntitySpec]]],
        shape_tiles: List[Tuple[int, int]],
        hub_slots: Optional[List[Tuple[Tuple[int, int], int]]] = None,
        obstacles: Optional[Set[Tuple[int, int]]] = None,
        max_lanes: int = 8,
    ) -> Optional[Tuple[List[EntitySpec], List[Dict[str, Any]]]]:
        """Repeat one production line over several patch tiles and hub slots.

        Throughput in shapez is bounded by the machines, not by the belts: a
        painter needs 6 seconds per item, so one painter caps a line at ten
        items per minute no matter how fast the miner is. The fix is parallel
        lanes -- one miner on each tile of the vein, each with its own painter
        and its own hub entry slot. This method only decides *which* tiles and
        slots, then asks build_one (a bound planner) for each lane and refuses
        any lane whose footprint hits something already planned.

        Returns (specs, lanes) where each lane records the tiles and direction
        it was built with, so a repair can replay exactly the same lanes.
        """
        obs = set(obstacles or ())
        slots = list(hub_slots) if hub_slots is not None else self.hub_entry_slots()
        specs: List[EntitySpec] = []
        lanes: List[Dict[str, Any]] = []
        # Bound the search: a mix & paint lane costs several seconds to route, so a
        # futile sweep over every tile x every hub slot would stall planning entirely.
        for shape_tile in list(shape_tiles)[: int(max_lanes) + 2]:
            if len(lanes) >= int(max_lanes):
                break
            tile = (int(round(shape_tile[0])), int(round(shape_tile[1])))
            if tile in obs:
                continue
            # Every one of the Hub's 16 acceptor slots (4 per side) is usable, so the
            # candidate list is the whole set: cutting it to 6 made the 7th and later
            # lanes fail even though free slots existed on the far sides.
            for slot, entry_dir in sorted(slots, key=lambda s: manhattan_distance(tile, s[0]))[:len(slots)]:
                if slot in obs:
                    continue
                try:
                    lane_specs = build_one(tile, slot, entry_dir, obs)
                except Exception:
                    lane_specs = None
                if not lane_specs:
                    continue
                footprint: Set[Tuple[int, int]] = set()
                for spec in lane_specs:
                    footprint |= footprint_tiles(
                        spec.building, spec.x, spec.y, spec.rotation, spec.variant
                    )
                if footprint & obs:
                    continue
                obs |= footprint
                specs.extend(lane_specs)
                lanes.append({
                    "shape_patch": [tile[0], tile[1]],
                    "hub_entry": [slot[0], slot[1]],
                    "entry_dir": int(entry_dir),
                })
                break
        if not specs or not lanes:
            return None
        return specs, lanes

    def build_from_recipe(
        self,
        recipe: Optional[Dict[str, Any]],
        obstacles: Set[Tuple[int, int]]
    ) -> Optional[List[EntitySpec]]:
        """Replay a previously chosen plan recipe against the current map.

        A recipe records *what* the line is supposed to produce (operation type plus
        the patches it was built on), never the belt tiles. Repair must rebuild the
        same pipeline: re-routing a cut & paint line as "miner -> hub" would place a
        perfectly valid belt run that delivers the raw shape and can never satisfy
        the goal, which is exactly the repair loop this guards against.
        """
        if not recipe:
            return None
        lanes = recipe.get("lanes")
        if isinstance(lanes, list) and lanes:
            # Parallel build: each lane is the same recipe over a different patch
            # tile and hub slot. Replaying only one of them would silently rebuild
            # a factory with a fraction of the throughput it was designed for.
            combined: List[EntitySpec] = []
            lane_obstacles = set(obstacles or ())
            for lane in lanes:
                single = {k: v for k, v in recipe.items() if k != "lanes"}
                if isinstance(lane, dict):
                    single.update(lane)
                lane_specs = self.build_from_recipe(single, lane_obstacles)
                if not lane_specs:
                    continue
                for spec in lane_specs:
                    lane_obstacles |= footprint_tiles(
                        spec.building, spec.x, spec.y, spec.rotation, spec.variant
                    )
                combined.extend(lane_specs)
            return combined or None
        op = recipe.get("op")
        try:
            patch = tuple(recipe["shape_patch"])
            hub_entry = tuple(recipe["hub_entry"])
            entry_dir = int(recipe.get("entry_dir") or 0)
        except (KeyError, TypeError):
            return None

        if op == "raw":
            return self.plan_miner_and_conveyor(patch, hub_entry, entry_dir, obstacles)
        if op == "cut":
            return self.plan_cutter_and_conveyor(
                patch, hub_entry, entry_dir, obstacles,
                keep_half=recipe.get("keep_half") if recipe.get("keep_half") is not None else 0,
                rotation=int(recipe.get("rotation") or 0),
            )
        if op == "chain":
            chain = recipe.get("chain") or []
            if not chain:
                return None
            return self.plan_chain_and_conveyor(patch, hub_entry, entry_dir, obstacles, chain)
        if op == "paint":
            color = recipe.get("color_patch")
            if color is None:
                return None
            return self.plan_painting_line(patch, tuple(color), hub_entry, entry_dir, obstacles)
        if op == "cut_and_paint":
            color = recipe.get("color_patch")
            if color is None:
                return None
            return self.plan_cut_and_paint_line(
                patch, tuple(color), hub_entry, entry_dir, obstacles,
                keep_half=recipe.get("keep_half") if recipe.get("keep_half") is not None else 1,
                rotation=int(recipe.get("rotation") or 0),
            )
        if op == "mix_and_paint":
            c1, c2 = recipe.get("color1_patch"), recipe.get("color2_patch")
            if c1 is None or c2 is None:
                return None
            return self.plan_mix_and_paint_line(patch, tuple(c1), tuple(c2), hub_entry, entry_dir, obstacles)
        return None

