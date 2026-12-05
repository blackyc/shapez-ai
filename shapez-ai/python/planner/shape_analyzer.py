"""
Shape code analyzer and transformer for Shapez AI.
Author: QXIK_mIJ
License: Apache License 2.0
"""

from collections import deque
from typing import List, Tuple, Dict, Any, Optional

SUB_SHAPES = {"C": "Circle", "R": "Rectangle", "S": "Star", "W": "Windmill", "-": "Empty"}
COLORS = {
    "u": "Uncolored", "r": "Red", "g": "Green", "b": "Blue",
    "y": "Yellow", "p": "Purple", "c": "Cyan", "w": "White", "-": "Empty"
}

class Quadrant:
    def __init__(self, shape: str = "-", color: str = "-"):
        self.shape = shape
        self.color = color

    @property
    def is_empty(self) -> bool:
        return self.shape == "-"

    def to_code(self) -> str:
        return f"{self.shape}{self.color}"

    def __repr__(self):
        return self.to_code()

class ShapeLayer:
    def __init__(self, quadrants: Optional[List[Quadrant]] = None):
        # Quadrants order: 0: TR (Top-Right), 1: BR (Bottom-Right), 2: BL (Bottom-Left), 3: TL (Top-Left)
        self.quadrants = quadrants or [Quadrant() for _ in range(4)]

    @classmethod
    def from_string(cls, code: str) -> "ShapeLayer":
        if len(code) != 8:
            raise ValueError(f"Invalid layer code length: '{code}'")
        quads = []
        for i in range(0, 8, 2):
            quads.append(Quadrant(code[i], code[i+1]))
        return cls(quads)

    def to_code(self) -> str:
        return "".join(q.to_code() for q in self.quadrants)

    def rotate_cw(self) -> "ShapeLayer":
        # Clockwise rotation shifts: TL -> TR, TR -> BR, BR -> BL, BL -> TL
        # indices: new[0]=old[3], new[1]=old[0], new[2]=old[1], new[3]=old[2]
        new_quads = [self.quadrants[3], self.quadrants[0], self.quadrants[1], self.quadrants[2]]
        return ShapeLayer(new_quads)

    def rotate_ccw(self) -> "ShapeLayer":
        new_quads = [self.quadrants[1], self.quadrants[2], self.quadrants[3], self.quadrants[0]]
        return ShapeLayer(new_quads)

    def rotate_180(self) -> "ShapeLayer":
        new_quads = [self.quadrants[2], self.quadrants[3], self.quadrants[0], self.quadrants[1]]
        return ShapeLayer(new_quads)

    def cut_half(self) -> Tuple["ShapeLayer", "ShapeLayer"]:
        # Cutter cuts vertically into Left half (BL, TL) and Right half (TR, BR)
        # Left output keeps Left half (BL, TL), empties Right half:
        left_layer = ShapeLayer([Quadrant(), Quadrant(), self.quadrants[2], self.quadrants[3]])
        # Right output keeps Right half (TR, BR), empties Left half:
        right_layer = ShapeLayer([self.quadrants[0], self.quadrants[1], Quadrant(), Quadrant()])
        return left_layer, right_layer

    @property
    def is_empty(self) -> bool:
        return all(q.is_empty for q in self.quadrants)

class ParsedShape:
    def __init__(self, layers: List[ShapeLayer]):
        self.layers = layers

    @classmethod
    def from_code(cls, code: str) -> "ParsedShape":
        if not code:
            return cls([])
        parts = code.split(":")
        layers = [ShapeLayer.from_string(p) for p in parts]
        return cls(layers)

    def to_code(self) -> str:
        return ":".join(l.to_code() for l in self.layers)

    @property
    def num_layers(self) -> int:
        return len(self.layers)

    def is_pure_raw(self) -> bool:
        """Returns True if the shape is a single unmanipulated layer of 4 uncolored, identical quadrants."""
        if len(self.layers) != 1:
            return False
        q0 = self.layers[0].quadrants[0]
        if q0.is_empty:
            return False
        # In Shapez, natural raw shapes from resource patches are strictly uncolored ('u')
        return all(q.shape == q0.shape and q.color == "u" for q in self.layers[0].quadrants)

    def describe(self) -> str:
        res = []
        for idx, l in enumerate(self.layers):
            q_desc = [f"Q{i+1}:{SUB_SHAPES.get(q.shape, q.shape)}-{COLORS.get(q.color, q.color)}" for i, q in enumerate(l.quadrants)]
            res.append(f"Layer {idx+1}: " + ", ".join(q_desc))
        return "\n".join(res)

COLOR_CODE_TO_NAME = {
    "r": "red",
    "g": "green",
    "b": "blue",
    "y": "yellow",
    "p": "purple",
    "c": "cyan",
    "w": "white",
}

COLOR_MIX_RECIPES = {
    "purple": ("red", "blue"),
    "yellow": ("red", "green"),
    "cyan": ("green", "blue"),
}

class ProductionRequirement:
    def __init__(
        self,
        op_type: str,
        raw_shape: str,
        keep_half: Optional[int] = None,
        rotation: int = 0,
        color: Optional[str] = None,
        color_mix: Optional[Tuple[str, str]] = None,
        chain: Optional[List[Dict[str, Any]]] = None,
        assembly: Optional[Dict[str, Any]] = None
    ):
        # "raw", "cut", "paint", "mix_and_paint", "cut_and_paint", "chain", "assemble"
        # "chain" = multi-stage cut/rotate pipeline that a single cutter cannot reach
        # "assemble" = several coloured quadrant shapes fused by stackers
        self.op_type = op_type
        self.raw_shape = raw_shape
        self.keep_half = keep_half  # 0: left half, 1: right half
        self.rotation = rotation
        self.color = color  # "red", "green", "blue", etc.
        self.color_mix = color_mix
        # Ordered operations from raw_shape to the target, e.g.
        # [{"op": "cut", "keep_half": 0}, {"op": "rotate", "degrees": 90}, {"op": "cut", "keep_half": 1}]
        self.chain = chain or []
        # Quadrant decomposition + stack order for goals with several colours/layers.
        self.assembly = assembly or None

CHAIN_RAW_CANDIDATES = ["CuCuCuCu", "RuRuRuRu", "SuSuSuSu", "WuWuWuWu"]


def uncolored_layer_code(layer: ShapeLayer) -> str:
    """Strips color information so a layer can be compared against cut/rotate output."""
    return ShapeLayer([
        Quadrant(q.shape, "u") if not q.is_empty else Quadrant()
        for q in layer.quadrants
    ]).to_code()


def apply_chain(raw_code: str, chain: List[Dict[str, Any]]) -> Optional[str]:
    """Replays a chain plan on a raw shape code and returns the resulting shape code."""
    try:
        layer = ShapeLayer.from_string(raw_code)
    except ValueError:
        return None
    for op in chain:
        kind = op.get("op")
        if kind == "cut":
            left, right = layer.cut_half()
            layer = right if op.get("keep_half") == 1 else left
        elif kind == "rotate":
            degrees = op.get("degrees", 90) % 360
            if degrees == 90:
                layer = layer.rotate_cw()
            elif degrees == 180:
                layer = layer.rotate_180()
            elif degrees == 270:
                layer = layer.rotate_ccw()
            else:
                return None
        else:
            return None
    return layer.to_code()


def plan_shape_chain(
    target_code: str,
    raw_candidates: Optional[List[str]] = None,
    max_stages: int = 4,
    allow_ccw: bool = False
) -> Optional[Tuple[str, List[Dict[str, Any]]]]:
    """
    Breadth-first search over cutter/rotater operations.

    Returns (raw_shape_code, ops) where ops is an ordered list of
    {"op": "cut", "keep_half": 0|1} and {"op": "rotate", "degrees": 90|180|270}.
    degrees=90 means the default (clockwise) rotater; 180/270 need unlocked variants
    and are therefore only emitted when allow_ccw=True.

    Returns None when the target is not reachable with cut/rotate alone (painting,
    stacking, multi-layer targets, or chains longer than max_stages).
    """
    parsed = ParsedShape.from_code(target_code)
    if parsed.num_layers != 1:
        return None
    layer = parsed.layers[0]
    if any((not q.is_empty) and q.color != "u" for q in layer.quadrants):
        # Colored targets need a painter; not a pure cut/rotate chain.
        return None
    target = uncolored_layer_code(layer)

    raws = raw_candidates or CHAIN_RAW_CANDIDATES
    for raw in raws:
        start = ShapeLayer.from_string(raw).to_code()
        if start == target:
            return raw, []
        seen = {start}
        queue = deque([(start, [])])
        while queue:
            code, ops = queue.popleft()
            if len(ops) >= max_stages:
                continue
            current = ShapeLayer.from_string(code)
            children = []
            left, right = current.cut_half()
            children.append((left.to_code(), {"op": "cut", "keep_half": 0}))
            children.append((right.to_code(), {"op": "cut", "keep_half": 1}))
            children.append((current.rotate_cw().to_code(), {"op": "rotate", "degrees": 90}))
            if allow_ccw:
                children.append((current.rotate_180().to_code(), {"op": "rotate", "degrees": 180}))
                children.append((current.rotate_ccw().to_code(), {"op": "rotate", "degrees": 270}))

            for child_code, op in children:
                if child_code in seen:
                    continue
                child_layer = ShapeLayer.from_string(child_code)
                if child_layer.is_empty:
                    continue
                seen.add(child_code)
                next_ops = ops + [op]
                if child_code == target:
                    return raw, next_ops
                queue.append((child_code, next_ops))
    return None


def single_quadrant_code(shape_char: str, quadrant: int, color_char: str = "u") -> str:
    """Builds a layer holding exactly one quadrant (order in a layer code is TR, BR, BL, TL)."""
    if quadrant not in (0, 1, 2, 3):
        raise ValueError(f"Invalid quadrant index: {quadrant}")
    parts = ["--", "--", "--", "--"]
    parts[quadrant] = f"{shape_char}{color_char}"
    return "".join(parts)


def paint_shape_code(code: str, color_char: str) -> Optional[str]:
    """Replaces the uncoloured marker of every filled quadrant with the painted colour."""
    try:
        parsed = ParsedShape.from_code(code)
    except ValueError:
        return None
    painted = []
    for layer in parsed.layers:
        painted.append(ShapeLayer([
            Quadrant(q.shape, color_char) if not q.is_empty else Quadrant()
            for q in layer.quadrants
        ]))
    return ParsedShape(painted).to_code()


def stack_shape_codes(base_code: str, top_code: str, max_layers: int = 4) -> Optional[str]:
    """
    Simulates one stacker pass.

    Item 0 is the base, item 1 is the top (MetaStackerBuilding -> _process_STACKER ->
    shapeActionStack(items[0], items[1]) -> cloneAndStackWith): each quadrant of the top
    is appended *above* whatever that quadrant already holds, so a top item fills the
    free quadrants of the base instead of overwriting them.
    """
    try:
        base = ParsedShape.from_code(base_code)
        top = ParsedShape.from_code(top_code)
    except ValueError:
        return None
    if not base.layers or not top.layers:
        return None
    stacks: List[List[Quadrant]] = []
    for quadrant in range(4):
        column: List[Quadrant] = []
        for parsed in (base, top):
            for layer in parsed.layers:
                quad = layer.quadrants[quadrant]
                if not quad.is_empty:
                    column.append(quad)
        if len(column) > max_layers:
            return None
        stacks.append(column)
    depth = max(len(column) for column in stacks)
    layers = [
        ShapeLayer([
            stacks[quadrant][index] if index < len(stacks[quadrant]) else Quadrant()
            for quadrant in range(4)
        ])
        for index in range(depth)
    ]
    return ParsedShape(layers).to_code()


def plan_shape_assembly(
    target_code: str,
    raw_candidates: Optional[List[str]] = None,
    max_atoms: int = 8
) -> Optional[Dict[str, Any]]:
    """
    Decomposes a multi-colour / multi-layer goal into single-quadrant atoms and a stack order.

    Each atom is produced by a cut/rotate chain (plan_shape_chain) followed by a painter,
    then the atoms are fused left-deep in (layer, quadrant) order. That order is required:
    a stacked item only lands above what the base already holds in that quadrant, so
    bottom-layer atoms must be fused before anything from the next layer goes on top.

    Returns {"atoms": [...], "merge_order": [{"base": i, "top": j}, ...]} or None when the
    goal needs more atoms than the stacker chain can carry, or an atom is unreachable.
    """
    try:
        parsed = ParsedShape.from_code(target_code)
    except ValueError:
        return None
    if not parsed.layers:
        return None
    atoms: List[Dict[str, Any]] = []
    for layer_index, layer in enumerate(parsed.layers):
        for quadrant, quad in enumerate(layer.quadrants):
            if quad.is_empty:
                continue
            atoms.append({
                "layer": layer_index,
                "quadrant": quadrant,
                "shape": quad.shape,
                "color": quad.color,
            })
    if len(atoms) < 2 or len(atoms) > max_atoms:
        return None

    raws = raw_candidates or CHAIN_RAW_CANDIDATES
    planned: List[Dict[str, Any]] = []
    for atom in atoms:
        shape_code = single_quadrant_code(atom["shape"], atom["quadrant"])
        chain_plan = plan_shape_chain(shape_code, raw_candidates=raws)
        if chain_plan is None:
            return None
        raw, ops = chain_plan
        color_code = atom["color"]
        colored = paint_shape_code(shape_code, color_code) if color_code not in ("-", "u") else shape_code
        if colored is None:
            return None
        planned.append({
            **atom,
            "shape_code": shape_code,
            "colored_code": colored,
            "raw": raw,
            "chain": ops,
            "color_code": color_code,
            "color_name": COLOR_CODE_TO_NAME.get(color_code),
            "needs_painter": color_code not in ("-", "u"),
        })

    planned.sort(key=lambda item: (item["layer"], item["quadrant"]))
    current = planned[0]["colored_code"]
    merge_order: List[Dict[str, int]] = []
    for index in range(1, len(planned)):
        merged = stack_shape_codes(current, planned[index]["colored_code"])
        if merged is None:
            return None
        merge_order.append({"base": 0, "top": index})
        current = merged
    if current != target_code:
        return None
    return {"goal": target_code, "atoms": planned, "merge_order": merge_order}


def analyze_target_goal(target_code: str) -> ProductionRequirement:
    """Analyzes a target shape code and determines whether it can be mined directly or requires processing."""
    parsed = ParsedShape.from_code(target_code)
    if parsed.is_pure_raw():
        return ProductionRequirement(op_type="raw", raw_shape=target_code)

    # Check if target is a single-layer shape with uniform color across non-empty quadrants (e.g. cut & painted 'RbRb----')
    if len(parsed.layers) == 1:
        layer = parsed.layers[0]
        non_empty = [q for q in layer.quadrants if not q.is_empty]
        if non_empty and all(q.shape == non_empty[0].shape and q.color == non_empty[0].color for q in non_empty):
            color_code = non_empty[0].color
            if color_code != "u" and color_code in COLOR_CODE_TO_NAME:
                color_name = COLOR_CODE_TO_NAME[color_code]
                # If all 4 quadrants are present, it is pure paint (direct or mixed)
                if len(non_empty) == 4:
                    base_raw = f"{non_empty[0].shape}u{non_empty[0].shape}u{non_empty[0].shape}u{non_empty[0].shape}u"
                    if color_name in COLOR_MIX_RECIPES:
                        return ProductionRequirement(
                            op_type="mix_and_paint",
                            raw_shape=base_raw,
                            color=color_name,
                            color_mix=COLOR_MIX_RECIPES[color_name]
                        )
                    return ProductionRequirement(op_type="paint", raw_shape=base_raw, color=color_name)

                # Otherwise it has empty quadrants - test uncolored version against cutter operations
                uncolored_layer = ShapeLayer([
                    Quadrant(q.shape, "u") if not q.is_empty else Quadrant()
                    for q in layer.quadrants
                ])
                uncolored_code = uncolored_layer.to_code()

                raw_candidates = ["CuCuCuCu", "RuRuRuRu", "SuSuSuSu", "WuWuWuWu"]
                for raw in raw_candidates:
                    rl = ShapeLayer.from_string(raw)
                    left, right = rl.cut_half()

                    if uncolored_code == left.to_code():
                        return ProductionRequirement(op_type="cut_and_paint", raw_shape=raw, color=color_name, keep_half=0, rotation=0)
                    if uncolored_code == right.to_code():
                        return ProductionRequirement(op_type="cut_and_paint", raw_shape=raw, color=color_name, keep_half=1, rotation=0)

                    if uncolored_code == left.rotate_cw().to_code():
                        return ProductionRequirement(op_type="cut_and_paint", raw_shape=raw, color=color_name, keep_half=0, rotation=90)
                    if uncolored_code == right.rotate_cw().to_code():
                        return ProductionRequirement(op_type="cut_and_paint", raw_shape=raw, color=color_name, keep_half=1, rotation=90)

                    if uncolored_code == left.rotate_180().to_code():
                        return ProductionRequirement(op_type="cut_and_paint", raw_shape=raw, color=color_name, keep_half=0, rotation=180)
                    if uncolored_code == right.rotate_180().to_code():
                        return ProductionRequirement(op_type="cut_and_paint", raw_shape=raw, color=color_name, keep_half=1, rotation=180)

                    if uncolored_code == left.rotate_ccw().to_code():
                        return ProductionRequirement(op_type="cut_and_paint", raw_shape=raw, color=color_name, keep_half=0, rotation=270)
                    if uncolored_code == right.rotate_ccw().to_code():
                        return ProductionRequirement(op_type="cut_and_paint", raw_shape=raw, color=color_name, keep_half=1, rotation=270)

    raw_candidates = ["CuCuCuCu", "RuRuRuRu", "SuSuSuSu", "WuWuWuWu"]
    for raw in raw_candidates:
        layer = ShapeLayer.from_string(raw)
        left, right = layer.cut_half()

        # Direct cut (no rotation)
        if target_code == left.to_code():
            return ProductionRequirement(op_type="cut", raw_shape=raw, keep_half=0, rotation=0)
        if target_code == right.to_code():
            return ProductionRequirement(op_type="cut", raw_shape=raw, keep_half=1, rotation=0)

        # Cut + 90 deg Clockwise rotation
        if target_code == left.rotate_cw().to_code():
            return ProductionRequirement(op_type="cut", raw_shape=raw, keep_half=0, rotation=90)
        if target_code == right.rotate_cw().to_code():
            return ProductionRequirement(op_type="cut", raw_shape=raw, keep_half=1, rotation=90)

        # Cut + 180 deg rotation
        if target_code == left.rotate_180().to_code():
            return ProductionRequirement(op_type="cut", raw_shape=raw, keep_half=0, rotation=180)
        if target_code == right.rotate_180().to_code():
            return ProductionRequirement(op_type="cut", raw_shape=raw, keep_half=1, rotation=180)

        # Cut + 270 deg (CCW) rotation
        if target_code == left.rotate_ccw().to_code():
            return ProductionRequirement(op_type="cut", raw_shape=raw, keep_half=0, rotation=270)
        if target_code == right.rotate_ccw().to_code():
            return ProductionRequirement(op_type="cut", raw_shape=raw, keep_half=1, rotation=270)

    # Multi-stage pipelines (e.g. level 6 "Cu------" = cut -> rotate CW -> cut) cannot be
    # produced by a single cutter; plan the whole chain before falling back to mining.
    chain_plan = plan_shape_chain(target_code)
    if chain_plan is not None:
        raw, ops = chain_plan
        if len(ops) > 1:
            return ProductionRequirement(op_type="chain", raw_shape=raw, chain=ops)

    # Several colours or several layers (e.g. level 11 "CgScScCg", level 12 "CbCbCbRb:CwCwCwCw")
    # cannot come from cut/rotate/paint at all: they need stackers fusing one atom per quadrant.
    assembly = plan_shape_assembly(target_code)
    if assembly is not None:
        return ProductionRequirement(
            op_type="assemble",
            raw_shape=assembly["atoms"][0]["raw"],
            assembly=assembly
        )

    return ProductionRequirement(op_type="raw", raw_shape=target_code)


