"""
Model Context Protocol (MCP) Server for Shapez AI.
Allows external AI agents and MCP clients to query game state, inspect reasoning, and control factories.
Author: QXIK_mIJ
License: Apache License 2.0
"""

import asyncio
import json
import urllib.request
import urllib.error
from typing import Dict, Any, List, Optional

try:
    from mcp.server.mcpserver import MCPServer
except ImportError:
    from mcp.server import Server as MCPServer

ORCHESTRATOR_URL = "http://127.0.0.1:8765"

server = MCPServer("shapez-ai")

def _http_request(endpoint: str, method: str = "GET", data: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    url = f"{ORCHESTRATOR_URL}{endpoint}"
    payload = json.dumps(data).encode("utf-8") if data is not None else None
    headers = {"Content-Type": "application/json"} if payload else {}
    req = urllib.request.Request(url, data=payload, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=10.0) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except Exception as e:
        return {"error": str(e), "success": False}

@server.tool()
def list_sessions() -> List[Dict[str, Any]]:
    """List all active and persisted game sessions in Shapez AI."""
    res = _http_request("/api/sessions")
    if "sessions" in res:
        return res["sessions"]
    # Fallback to single session
    s = _http_request("/api/session")
    return [s] if "session_id" in s else []

@server.tool()
def get_session_state(session_id: str = "session_primary") -> Dict[str, Any]:
    """Retrieve full telemetry, goals, and cognitive reasoning history for a session."""
    return _http_request(f"/api/session?session_id={session_id}")

@server.tool()
def get_game_state(session_id: str = "session_primary") -> Dict[str, Any]:
    """Fetch live real-time game state (hub goals, patches, placed buildings, inventory) from the game client."""
    return _http_request("/api/rpc", method="POST", data={
        "action": "get_game_state",
        "params": {},
        "session_id": session_id
    })

@server.tool()
def plan_and_build(session_id: str = "session_primary") -> Dict[str, Any]:
    """Trigger autonomous AI strategic planning and building for the current level goal."""
    return _http_request(f"/api/plan?session_id={session_id}", method="POST")

@server.tool()
def inspect_tile(x: int, y: int, session_id: str = "session_primary") -> Dict[str, Any]:
    """Inspect world tile at coordinates (x, y) to check lower layer resources and placed buildings."""
    return _http_request("/api/rpc", method="POST", data={
        "action": "inspect_tile",
        "params": {"x": x, "y": y},
        "session_id": session_id
    })

@server.tool()
def eval_code(code: str, session_id: str = "session_primary") -> Dict[str, Any]:
    """Evaluate arbitrary JavaScript code inside the running shapez.io game client."""
    return _http_request("/api/rpc", method="POST", data={
        "action": "eval_code",
        "params": {"code": code},
        "session_id": session_id
    })

# --------------------------------------------------------------------------- #
# Knowledge base tools (local files, no game connection required)
# --------------------------------------------------------------------------- #

import sys
from pathlib import Path

_REPO_ROOT = Path(__file__).resolve().parents[2]
if str(_REPO_ROOT / "tools") not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT / "tools"))

try:
    import kb as _kb
except Exception as _kb_err:  # pragma: no cover - surfaced through tool errors
    _kb = None
    _KB_IMPORT_ERROR = str(_kb_err)
else:
    _KB_IMPORT_ERROR = ""


def _require_kb() -> Optional[Dict[str, Any]]:
    if _kb is None:
        return {"error": f"knowledge base unavailable: {_KB_IMPORT_ERROR}", "success": False}
    return None


@server.tool()
def search_designs(
    category: str = "",
    building: str = "",
    status: str = "",
    max_width: int = 0,
    max_height: int = 0,
) -> List[Dict[str, Any]]:
    """Search the local design knowledge base by category, building, verification status or footprint."""
    err = _require_kb()
    if err:
        return [err]
    return _kb.search(category, building, status, max_width, max_height)


@server.tool()
def get_design(design_id: str) -> Dict[str, Any]:
    """Return a design's metadata, structured layout and source/verification info."""
    err = _require_kb()
    if err:
        return err
    record = _kb.find_design(design_id)
    if record is None:
        return {"error": f"design '{design_id}' not found", "success": False}
    design = record["design"]
    return {
        "design": design,
        "layout": record["layout"],
        "path": record["dir"].relative_to(_kb.KB_ROOT).as_posix(),
        "executable": bool(record["layout"]) and design.get("verification", {}).get("status") in {"tested", "encoded_unverified"},
    }


@server.tool()
def validate_design(design_id: str) -> Dict[str, Any]:
    """Statically validate a design record (schema, bounds, overlaps, tunnel pairs, ports, status claims)."""
    err = _require_kb()
    if err:
        return err
    record = _kb.find_design(design_id)
    if record is None:
        return {"error": f"design '{design_id}' not found", "success": False}
    result = _kb.validate_record(record)
    return {"design": design_id, "ok": not result["errors"], **result}


@server.tool()
def render_design(design_id: str) -> Dict[str, Any]:
    """Render a design layout into an SVG preview (returned as text, no file written)."""
    err = _require_kb()
    if err:
        return err
    record = _kb.find_design(design_id)
    if record is None:
        return {"error": f"design '{design_id}' not found", "success": False}
    if record["layout"] is None:
        return {"error": "design has no layout.json", "success": False}
    return {"design": design_id, "svg": _kb.render_svg(record)}


@server.tool()
def get_objectives(session_id: str = "session_primary") -> Dict[str, Any]:
    """Return the current acceptance criteria: level goal plus hub upgrade steps."""
    try:
        from planner.objectives import detect_objectives, summarize
    except Exception as exc:  # pragma: no cover
        return {"error": f"objective module unavailable: {exc}", "success": False}

    state = _http_request("/api/rpc", method="POST", data={"action": "get_game_state", "params": {}})
    upgrades = _http_request("/api/rpc", method="POST", data={"action": "get_upgrades", "params": {}})
    if state.get("error") or upgrades.get("error"):
        return {"error": "game unreachable", "state": state.get("error"), "upgrades": upgrades.get("error")}
    result = detect_objectives(state.get("result") or {}, upgrades.get("result") or {})
    result["summary"] = summarize(result)
    return result


@server.tool()
def list_strategies() -> List[Dict[str, Any]]:
    """List the portable strategy packages stored under knowledge/strategies/profiles."""
    err = _require_kb()
    if err:
        return [err]
    import json as _json
    out = []
    for path in sorted((_kb.KB_ROOT / "strategies" / "profiles").glob("*.json")):
        try:
            data = _json.loads(path.read_text(encoding="utf-8"))
        except Exception:
            continue
        out.append({
            "id": data.get("id"), "name": data.get("name"), "style": data.get("style"),
            "description": data.get("description"), "design_refs": data.get("design_refs", []),
        })
    return out


@server.tool()
def get_strategy(strategy_id: str) -> Dict[str, Any]:
    """Return one strategy package (principles, decision rules, parameters, lessons)."""
    err = _require_kb()
    if err:
        return err
    import json as _json
    path = _kb.KB_ROOT / "strategies" / "profiles" / f"{strategy_id}.json"
    if not path.exists():
        return {"error": f"strategy '{strategy_id}' not found", "success": False}
    return _json.loads(path.read_text(encoding="utf-8"))


@server.tool()
def apply_design(
    design_id: str,
    anchor_x: int,
    anchor_y: int,
    rotate: int = 0,
    mirror: bool = False,
    execute: bool = False,
    allow_unverified: bool = False,
    allow_tunnels: bool = False,
) -> Dict[str, Any]:
    """Convert a knowledge layout into game entities and optionally place it.

    Deployment is gated by ``kb.deployment_policy``: verification status, pause
    state, edition/version, unlocked buildings and upgrade tiers must all pass.
    """
    err = _require_kb()
    if err:
        return err
    record = _kb.find_design(design_id)
    if record is None or record["layout"] is None:
        return {"error": f"design '{design_id}' has no executable layout", "success": False}

    plan = _kb.layout_to_entities(record["layout"], anchor_x, anchor_y, rotate, mirror)

    runtime: Dict[str, Any] = {"edition": "shapez-classic"}
    paused = _http_request("/api/rpc", method="POST", data={"action": "get_ai_paused", "params": {}})
    runtime["paused"] = bool((paused.get("result") or {}).get("isPaused"))
    state = _http_request("/api/rpc", method="POST", data={"action": "get_game_state", "params": {}})
    state_result = state.get("result") or {}
    runtime["unlocked_buildings"] = state_result.get("unlockedBuildings") or []
    runtime["game_version"] = state_result.get("gameVersion")
    upgrades = _http_request("/api/rpc", method="POST", data={"action": "get_upgrades", "params": {}})
    runtime["upgrade_tiers"] = (upgrades.get("result") or {}).get("currentLevels") or {}

    policy = _kb.deployment_policy(
        record, runtime,
        allow_unverified=allow_unverified,
        allow_tunnels=allow_tunnels,
    )
    result: Dict[str, Any] = {
        "design": design_id,
        "dry_run": not execute,
        "entities": plan["entities"],
        "size": plan["size"],
        "ports": plan["ports"],
        "warnings": plan["warnings"],
        "policy": {**policy, "runtime": runtime},
    }
    if not execute:
        return result
    if not policy["allowed"]:
        return {**result, "error": "deployment_blocked"}

    pre = _http_request("/api/rpc", method="POST", data={"action": "preflight_check", "params": {"entities": plan["entities"]}})
    if not pre.get("success") or not (pre.get("result") or {}).get("valid"):
        return {**result, "error": "preflight_failed", "preflight": pre}
    placed = _http_request("/api/rpc", method="POST", data={"action": "execute_batch", "params": {"entities": plan["entities"]}})
    if not placed.get("success"):
        return {**result, "error": "execute_failed", "execute": placed}

    state = _http_request("/api/rpc", method="POST", data={"action": "get_game_state", "params": {}})
    entities = (state.get("result") or {}).get("entities", [])
    verify = _kb.compare_area(record["layout"], entities, anchor_x, anchor_y, rotate, mirror)
    return {**result, "execute": placed, "verify": verify}

if __name__ == "__main__":
    # Run stdio MCP server for agent clients
    server.run()
