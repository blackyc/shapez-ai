"""
Shapez AI Master Orchestrator (N-0.3.0).
Coordinates Game Bridge, Local LLM Inference, Conveyor Router, Closed-Loop Production Watchdog,
Pause/Resume Engine, Persistent History, Two-Way Agentic Chat with Real Tool Calling, and Mod Registry.
Author: QXIK_mIJ
License: Apache License 2.0
"""

import asyncio
import logging
import re
import signal
import sys
import time
from typing import Dict, Any, Optional, List

from bridge.ws_server import ShapezBridgeServer
from bridge.protocol import GameState, EntitySpec
from llm.client import LLMClient
from llm.prompts import (
    SYSTEM_PROMPT,
    make_planning_prompt,
    make_chat_prompt,
    make_chat_tool_feedback_prompt
)
from planner.router import ConveyorRouter, manhattan_distance, patch_tiles
from planner.route_validator import validate_route
from planner.blueprints import Blueprint, BLUEPRINTS_ROOT
from planner.design_selector import DesignSelector, RuntimeCompatibility
from planner.shape_analyzer import ParsedShape, analyze_target_goal, ProductionRequirement
from planner.upgrades import choose_upgrade_target
from aiohttp import web
from supervisor.watchdog import FactoryWatchdog
from supervisor.session_manager import SessionManager, ReasoningEntry, ActionRecord, ChatMessage
from supervisor.tools import AgentToolExecutor
from supervisor.monitor_html import MONITOR_HTML
from mods.mod_registry import ModRegistry

try:  # window control is an optional Windows convenience, not a hard dependency
    from move_window import move_shapez
except ImportError:  # pragma: no cover - headless/e2e environments
    def move_shapez(*args, **kwargs):
        logger.info("move_window unavailable: skipping window positioning")
        return False
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
    datefmt="%H:%M:%S"
)
logger = logging.getLogger("ShapezAI.Main")

class _ReplanRequest(Exception):
    """Internal control flow: the plan hit occupied tiles and must be replanned.

    Raised inside the planning lock and caught by plan_and_build_factory, which
    replans with these tiles added as obstacles. Never escapes the orchestrator.
    """

    def __init__(self, tiles):
        super().__init__(sorted(tiles))
        self.tiles = set(tiles)


class ShapezAiOrchestrator:
    def __init__(
        self,
        ws_port: int = 8765,
        llm_url: str = "http://127.0.0.1:18088/v1",
        session_id: str = "session_primary"
    ):
        self.session_id = session_id
        self.session_mgr = SessionManager()
        self.session_state = self.session_mgr.get_or_create(self.session_id, port=ws_port)
        self.mod_registry = ModRegistry()

        self.server = ShapezBridgeServer(host="127.0.0.1", port=ws_port)
        self.llm = LLMClient(base_url=llm_url)
        self.router = ConveyorRouter()
        # Knowledge-base design selection (audit F1): a planner input source, not a
        # side tool. Degrades to procedural routing when the KB is unavailable.
        self.design_selector = DesignSelector()
        self.watchdog = FactoryWatchdog(self.router)
        self.tool_executor = AgentToolExecutor(self)

        self.current_state: Optional[Dict[str, Any]] = None
        # Adoption: a factory that already runs for the current level (e.g. the AI
        # was restarted while it was delivering) must be monitored, not duplicated.
        self.adopted_level: Optional[int] = None
        self._adopted_last_delivered: int = 0
        self._adopted_last_change: float = 0.0
        self.planning_lock = asyncio.Lock()
        self.transition_lock = asyncio.Lock()
        self.is_running = True

        # Explicit State Machine
        # States: "PAUSED", "IDLE", "PLANNING", "CONSTRUCTING", "VERIFYING_PRODUCTION",
        #         "MONITORING_PROGRESS", "DIAGNOSING", "REPAIRING", "LEVEL_TRANSITION"
        self.state = "PAUSED" if self.session_mgr.is_paused(self.session_id) else "IDLE"
        self.active_level = self.session_state.level
        self.active_goal_shape = self.session_state.goal.get("shape", "")

        # Register Game Bridge push event handlers
        self.server.on_event("bridge:connected", self._on_bridge_connected)
        self.server.on_event("game:ready", self._on_game_ready)
        self.server.on_event("event:pause_toggle", self._on_pause_toggle)
        self.server.on_event("event:entity_destroyed", self._on_entity_destroyed)
        self.server.on_event("event:goal_completed", self._on_goal_completed)
        self.server.on_event("event:throughput_heartbeat", self._on_heartbeat)
        self.server.on_event("event:upgrade_purchased", self._on_upgrade_purchased)

        # Register HTTP routes for monitor dashboard and multi-session management
        self.server.app.router.add_get("/api/sessions", self._handle_get_sessions)
        self.server.app.router.add_get("/api/session", self._handle_get_session)
        self.server.app.router.add_post("/api/pause", self._handle_post_pause)
        self.server.app.router.add_post("/api/chat", self._handle_post_chat)
        self.server.app.router.add_get("/api/history", self._handle_get_history)
        self.server.app.router.add_get("/api/mods", self._handle_get_mods)
        self.server.app.router.add_get("/api/upgrades", self._handle_get_upgrades)
        self.server.app.router.add_post("/api/upgrade/unlock", self._handle_post_unlock_upgrade)
        self.server.app.router.add_post("/api/plan", self._handle_post_plan)
        self.server.app.router.add_post("/api/move_window", self._handle_move_window)
        self.server.app.router.add_get("/monitor", self._handle_get_monitor)
        self.server.app.router.add_get("/api/current_state", self._handle_get_current_state)

    async def _handle_get_current_state(self, request):
        if not self.current_state:
            return web.json_response({"ready": False})
        return web.json_response(self.current_state)

    async def _handle_get_sessions(self, request):
        return web.json_response({"sessions": self.session_mgr.list_all_sessions()})

    async def _handle_get_session(self, request):
        sid = request.query.get("session_id", self.session_id)
        session = self.session_mgr.get_or_create(sid)
        session_dict = session.model_dump()
        session_dict["state_machine_stage"] = self.state
        return web.json_response(session_dict)

    async def _handle_post_pause(self, request):
        try:
            body = await request.json()
            sid = body.get("session_id", self.session_id)
            paused = bool(body.get("paused", True))
            self.session_mgr.set_paused(sid, paused)
            self.state = "PAUSED" if paused else "IDLE"

            try:
                if self.server.active_ws and not self.server.active_ws.closed:
                    await self.server.call("set_ai_paused", {"paused": paused})
            except Exception as e:
                logger.debug(f"Could not forward pause state to game bridge: {e}")

            if not paused:
                asyncio.create_task(self.plan_and_build_factory(session_id=sid))
            return web.json_response({"success": True, "paused": paused, "session_id": sid})
        except Exception as e:
            return web.json_response({"success": False, "error": str(e)}, status=400)

    async def _handle_post_chat(self, request):
        """
        Two-Way Agentic Chat with REAL tool calling.
        If user asks to diagnose, fix, inspect, or rebuild:
        1. Calls appropriate tool via AgentToolExecutor
        2. Records actual executed action in ActionRecord and ReasoningEntry (visible in Monitor)
        3. Returns fact-grounded response to player
        """
        try:
            body = await request.json()
            user_msg = body.get("message", "").strip()
            sid = body.get("session_id", self.session_id)
            if not user_msg:
                return web.json_response({"error": "Empty message"}, status=400)

            # Record player message in session
            player_chat = ChatMessage(sender="player", text=user_msg)
            self.session_mgr.add_chat_message(sid, player_chat)

            session = self.session_mgr.get_or_create(sid)
            mods_summary = self.mod_registry.get_prompt_summary()

            chat_prompt = make_chat_prompt(
                user_message=user_msg,
                current_state=self.current_state,
                current_preferences=session.preferences,
                mods_summary=mods_summary,
                recent_history=[m.model_dump() for m in session.chat_history],
                is_paused=session.is_paused,
                orchestrator_state=self.state
            )

            messages = [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": chat_prompt}
            ]

            try:
                llm_res = await self.llm.chat_json(messages, temperature=0.1)
                tool_calls = llm_res.get("tool_calls", [])
                new_prefs = llm_res.get("update_preferences", {})
                if new_prefs:
                    self.session_mgr.update_preferences(sid, new_prefs)

                executed_actions = []

                if tool_calls:
                    tool_results = []
                    action_records = []

                    for tc in tool_calls:
                        t_name = tc.get("name")
                        t_args = tc.get("args", {})
                        t_res = await self.tool_executor.execute_tool(t_name, t_args, session_id=sid)
                        tool_results.append({"tool": t_name, "args": t_args, "result": t_res})
                        action_records.append(
                            ActionRecord(
                                action_type="chat_tool_call",
                                command=t_name,
                                params=t_args,
                                result=t_res,
                                duration_ms=t_res.get("duration_ms", 0.0)
                            )
                        )
                    executed_actions = tool_results

                    # Record reasoning entry for monitor and SQLite persistence
                    reasoning_entry = ReasoningEntry(
                        level=session.level,
                        goal_shape=session.goal.get("shape", ""),
                        model=self.llm.model,
                        thought=f"玩家指令：「{user_msg}」。调用真实工具：{', '.join(tc.get('name') for tc in tool_calls)}",
                        plan_action="chat_tool_execution",
                        dispatched_actions=action_records,
                        status="success"
                    )
                    self.session_mgr.record_reasoning(sid, reasoning_entry)

                    # Feed tool execution output back to LLM for factual verbal response
                    feedback_prompt = make_chat_tool_feedback_prompt(
                        user_message=user_msg,
                        tool_results=tool_results,
                        current_preferences=session.preferences,
                        is_paused=session.is_paused,
                        orchestrator_state=self.state
                    )
                    feedback_msgs = [
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": feedback_prompt}
                    ]
                    final_llm_res = await self.llm.chat_json(feedback_msgs, temperature=0.1)
                    reply_text = final_llm_res.get("reply", "已根据诊断数据执行操作。")

                else:
                    reply_text = llm_res.get("reply", "已收到你的指令。")

                ai_chat = ChatMessage(sender="ai", text=reply_text, applied_preferences=new_prefs)
                self.session_mgr.add_chat_message(sid, ai_chat)

                return web.json_response({
                    "success": True,
                    "reply": reply_text,
                    "preferences": session.preferences,
                    "actions_executed": executed_actions
                })

            except Exception as e:
                logger.error(f"Chat processing error: {e}", exc_info=True)
                fallback = f"已收到：「{user_msg}」。调用出错：{e}"
                ai_chat = ChatMessage(sender="ai", text=fallback)
                self.session_mgr.add_chat_message(sid, ai_chat)
                return web.json_response({"success": True, "reply": fallback, "preferences": session.preferences})

        except Exception as e:
            return web.json_response({"success": False, "error": str(e)}, status=400)

    async def _handle_get_history(self, request):
        sid = request.query.get("session_id", self.session_id)
        query = request.query.get("query", "")
        level_str = request.query.get("level", "0")
        level = int(level_str) if level_str.isdigit() else 0
        status = request.query.get("status", "all")
        limit = int(request.query.get("limit", 50))
        offset = int(request.query.get("offset", 0))

        entries = self.session_mgr.history_db.search_history(
            session_id=sid,
            query=query,
            level=level if level > 0 else None,
            status=status if status != "all" else None,
            limit=limit,
            offset=offset
        )
        stats = self.session_mgr.history_db.get_stats(session_id=sid)
        return web.json_response({"entries": entries, "stats": stats})

    async def _handle_get_mods(self, request):
        return web.json_response({"mods": self.mod_registry.to_dict_list()})

    async def _handle_get_upgrades(self, request):
        try:
            if not self.server.active_ws or self.server.active_ws.closed:
                return web.json_response({"success": False, "reason": "Game bridge not connected"})
            res = await self.server.call("get_upgrades")
            return web.json_response(res or {"success": False})
        except Exception as e:
            return web.json_response({"success": False, "error": str(e)})

    async def _handle_post_unlock_upgrade(self, request):
        try:
            if not self.server.active_ws or self.server.active_ws.closed:
                return web.json_response({"success": False, "reason": "Game bridge not connected"})
            body = await request.json()
            key = body.get("upgradeKey")
            res = await self.server.call("try_unlock_upgrade", {"upgradeKey": key})
            return web.json_response(res or {"success": False})
        except Exception as e:
            return web.json_response({"success": False, "error": str(e)}, status=400)

    async def _handle_post_plan(self, request):
        sid = request.query.get("session_id", self.session_id)
        asyncio.create_task(self.plan_and_build_factory(session_id=sid))
        return web.json_response({"status": "planning_triggered", "session_id": sid})

    async def _handle_move_window(self, request):
        try:
            body = await request.json()
            mon = int(body.get("monitor", 1))
            res = move_shapez(mon)
            return web.json_response({"success": res, "monitor": mon})
        except Exception as e:
            return web.json_response({"success": False, "error": str(e)}, status=400)

    async def _handle_get_monitor(self, request):
        return web.Response(text=MONITOR_HTML, content_type="text/html")

    async def _on_bridge_connected(self, data: Dict[str, Any]):
        logger.info(f"Game Bridge connected (v{data.get('version')}).")
        is_paused = self.session_mgr.is_paused(self.session_id)
        try:
            await self.server.call("set_ai_paused", {"paused": is_paused})
        except Exception as e:
            logger.debug(f"Could not forward pause state on bridge connect: {e}")

    async def _on_game_ready(self, data: Dict[str, Any]):
        logger.info("Game world is initialized and ready.")
        self.current_state = data
        self.active_level = data.get("level", 1)
        self.active_goal_shape = data.get("goal", {}).get("shape", "")

        is_paused = self.session_mgr.is_paused(self.session_id)
        if not is_paused:
            logger.info("AI is active. Initiating autonomous planning...")
            self.state = "PLANNING"
            asyncio.create_task(self.plan_and_build_factory())
        else:
            self.state = "PAUSED"
            logger.info("AI is in PAUSED state (default safe mode). Awaiting user resume command.")
            await self.server.call("set_hud_status", {
                "status": "已暂停",
                "thought": "AI 待命中。点击 [▶ 恢复 AI] 开始。"
            })

    async def _on_pause_toggle(self, data: Dict[str, Any]):
        paused = data.get("paused", True)
        logger.info(f"Received in-game HUD pause toggle: paused={paused}")
        self.session_mgr.set_paused(self.session_id, paused)
        self.state = "PAUSED" if paused else "IDLE"
        if not paused:
            asyncio.create_task(self.plan_and_build_factory(session_id=self.session_id))

    async def _on_entity_destroyed(self, data: Dict[str, Any]):
        if self.session_mgr.is_paused(self.session_id):
            logger.info("Entity destroyed while AI is paused. Watchdog recorded destruction without auto-rebuild.")
            return
        await self.watchdog.handle_destruction_event(data, self.server)

    async def _on_upgrade_purchased(self, data: Dict[str, Any]):
        logger.info(f"Upgrade purchased event: {data}")
        upgrades = await self.server.call("get_upgrades")
        if upgrades and upgrades.get("success"):
            self.session_mgr.update_upgrades_status(self.session_id, upgrades)

    async def _on_goal_completed(self, data: Dict[str, Any]):
        """Signal received from game engine when level completes."""
        await self._handle_level_transition(data.get("state") or self.current_state or {})

    async def _on_heartbeat(self, data: Dict[str, Any]):
        rate = data.get("throughput", 0.0)
        delivered = data.get("delivered", 0)
        required = data.get("required", 0)
        fps = data.get("fps", 60.0)
        level = data.get("level", self.active_level)
        goal_shape = data.get("goalShape", self.active_goal_shape)

        self.session_mgr.update_metrics(
            self.session_id,
            fps=fps,
            throughput=rate,
            revision=self.current_state.get("revision", 1) if self.current_state else 1,
            level=level,
            goal={"shape": goal_shape, "delivered": delivered, "required": required}
        )

        # Check for level completion directly inside heartbeat
        if required > 0 and delivered >= required:
            asyncio.create_task(self._handle_level_transition({
                "level": level + 1,
                "goal": {"shape": goal_shape, "delivered": delivered, "required": required}
            }))

    async def _supervisory_loop(self):
        """
        Continuous Supervisory & State Reconciliation Loop (Every 1.5s):
        1. Guarantees Zero-Drop Level Transitions even if signals were skipped or dropped.
        2. Closed-Loop Production Watchdog monitoring (detects stalls, zero progress, missing belts).
        3. Maintains accurate in-game HUD status.
        """
        logger.info("[Supervisory] Started autonomous reconciliation loop.")
        while self.is_running:
            try:
                await asyncio.sleep(1.5)
                if not self.server.active_ws or self.server.active_ws.closed:
                    continue

                state_data = await self.server.call("get_game_state")
                if not state_data or not state_data.get("ready"):
                    continue

                self.current_state = state_data
                game_lvl = state_data.get("level", 1)
                goal = state_data.get("goal", {})
                delivered = goal.get("delivered", 0)
                required = goal.get("required", 0)
                throughput = state_data.get("throughput", 0.0)

                # 1. Zero-Drop Level Reconciliation
                if game_lvl > self.active_level or (required > 0 and delivered >= required):
                    await self._handle_level_transition(state_data)
                    continue

                # 2. Adopted factory tracking (no duplicate build while it delivers)
                if self.adopted_level is not None:
                    if game_lvl != self.adopted_level:
                        self.adopted_level = None
                        self._adopted_last_change = 0.0
                    else:
                        await self._track_adopted_production(game_lvl, delivered, required)
                        continue

                # 3. Closed-Loop Watchdog Verification
                if self.state in ["VERIFYING_PRODUCTION", "MONITORING_PROGRESS"]:
                    health = self.watchdog.check_health(
                        current_throughput=throughput,
                        current_delivered=delivered,
                        game_state=state_data
                    )
                    if health.get("status") == "operational":
                        self.state = "MONITORING_PROGRESS"
                    elif health.get("stalled"):
                        logger.warning(f"[Watchdog] Production stall detected: {health.get('message')}")
                        self.state = "DIAGNOSING"
                        if not self.session_mgr.is_paused(self.session_id):
                            logger.info("[Watchdog] Initiating self-healing repair...")
                            self.state = "REPAIRING"
                            repair_res = await self.watchdog.repair_active_line(self.server)
                            if repair_res.get("success"):
                                logger.info("[Watchdog] Repair successful. Returning to production verification.")
                                self.state = "VERIFYING_PRODUCTION"
                            else:
                                logger.error(f"[Watchdog] Repair failed: {repair_res}")
                                if health.get("is_blocked"):
                                    logger.warning("[Watchdog] Escalation: 3 attempts failed. Initiating full replan...")
                                    self.state = "PLANNING"
                                    asyncio.create_task(self.plan_and_build_factory())
                        else:
                            await self.server.call("set_hud_status", {
                                "status": "已暂停（产线停滞）",
                                "thought": "检测到产线停滞。点击 [▶ 恢复 AI] 自动修复。"
                            })

            except Exception as e:
                logger.debug(f"[Supervisory] Loop iteration error: {e}")

    async def _handle_level_transition(self, state_data: Dict[str, Any]):
        """
        Deduplicated, deterministic level advancement handler:
        Works whether triggered by bridge signal, player manual fix, or background factory completion.
        """
        async with self.transition_lock:
            game_lvl = state_data.get("level", self.active_level)
            goal = state_data.get("goal", {})
            delivered = goal.get("delivered", 0)
            required = goal.get("required", 0)

            # Determine target next level
            if game_lvl > self.active_level:
                target_lvl = game_lvl
            elif required > 0 and delivered >= required:
                target_lvl = self.active_level + 1
            else:
                return

            if target_lvl <= self.active_level and self.state == "LEVEL_TRANSITION":
                return

            prev_lvl = self.active_level
            self.active_level = target_lvl
            self.state = "LEVEL_TRANSITION"
            self.adopted_level = None
            self._adopted_last_change = 0.0

            logger.info(f"*** LEVEL ADVANCED: Level {prev_lvl} -> Level {target_lvl} ***")

            # Record reasoning entry for history
            actions_list = [
                ActionRecord(
                    action_type="level_transition",
                    command="advance_level",
                    params={"previous_level": prev_lvl, "new_level": target_lvl},
                    result={"success": True}
                )
            ]
            reasoning_entry = ReasoningEntry(
                level=prev_lvl,
                goal_shape=goal.get("shape", ""),
                model=self.llm.model,
                thought=f"第 {prev_lvl} 关已完成！自动进入第 {target_lvl} 关。",
                plan_action=f"advance_to_level_{target_lvl}",
                dispatched_actions=actions_list,
                status="success"
            )
            self.session_mgr.record_reasoning(self.session_id, reasoning_entry)

            await self.server.call("set_hud_status", {
                "status": f"第 {prev_lvl} 关完成！",
                "thought": f"第 {prev_lvl} 关完成！正在为第 {target_lvl} 关启动自主流程…"
            })

            await asyncio.sleep(2.0)

            fresh_state = await self.server.call("get_game_state")
            self.current_state = fresh_state

            if not self.session_mgr.is_paused(self.session_id):
                self.state = "PLANNING"
                asyncio.create_task(self.plan_and_build_factory())
            else:
                self.state = "PAUSED"
                logger.info(f"Level {target_lvl} ready, but AI is paused. Awaiting user resume.")
                await self.server.call("set_hud_status", {
                    "status": "已暂停",
                    "thought": f"第 {target_lvl} 关已解锁。点击 [▶ 恢复 AI] 继续。"
                })

    # Preflight rejections are recoverable: the reason names the offending tile.
    MAX_PREFLIGHT_RETRIES = 3
    # Painters cost 6s per item, so a single lane caps delivery at ~10/min.
    # One miner per vein tile is the cheapest multiplier, and every lane needs its own
    # hub acceptor slot: the hub accepts on all four sides, 4 slots per side = 16 lanes.
    # Eight is the practical ceiling (each lane needs its own vein tile and has to be
    # routed before the plan can be validated).
    PARALLEL_LANES = 8

    @staticmethod
    def _blocked_tile_from_preflight(preflight_res: Optional[Dict[str, Any]]) -> Optional[tuple]:
        """Extract "(-12, 5)" from a bridge preflight rejection reason."""
        reason = str((preflight_res or {}).get("reason") or "")
        # Two shapes come from the bridge:
        #   "Tile occupied or invalid at (7, 6) for miner"          (preflight)
        #   "Placement returned null at index 86 (belt at 1, 2)"     (execute_batch)
        match = re.search(r"\((-?\d+),\s*(-?\d+)\)", reason) or re.search(
            r"at\s+(-?\d+),\s*(-?\d+)", reason
        )
        if not match:
            return None
        return (int(match.group(1)), int(match.group(2)))

    async def plan_and_build_factory(
        self,
        session_id: Optional[str] = None,
        attempt: int = 0,
        extra_obstacles: Optional[set] = None,
    ):
        """Planning cycle with tile-level retries.

        The retry cannot recurse into itself: the whole body runs under
        self.planning_lock and asyncio.Lock is not reentrant, so a recursive
        retry would deadlock the orchestrator forever. A rejected plan therefore
        raises _ReplanRequest and this wrapper replans with the named tiles added
        as obstacles.
        """
        obstacles = set(extra_obstacles or ())
        for i in range(self.MAX_PREFLIGHT_RETRIES + 1):
            try:
                return await self._plan_and_build_once(session_id, attempt + i, obstacles)
            except _ReplanRequest as req:
                obstacles |= set(req.tiles)
                logger.warning(
                    "Replanning around occupied tiles %s (attempt %d/%d).",
                    sorted(req.tiles), i + 1, self.MAX_PREFLIGHT_RETRIES,
                )
                await self.server.call("set_hud_status", {
                    "status": "重规划",
                    "thought": f"{sorted(req.tiles)} 已被占用，绕过它重新规划…",
                })
        logger.error("Plan rejected %d times; giving up this cycle.", self.MAX_PREFLIGHT_RETRIES + 1)
        await self.server.call("set_hud_status", {
            "status": "预检失败",
            "thought": "多次重规划仍被占用，本轮放弃。",
        })
        return

    async def _plan_and_build_once(
        self,
        session_id: Optional[str] = None,
        attempt: int = 0,
        extra_obstacles: Optional[set] = None,
    ):
        """Strategic AI Planning & Execution Cycle.

        attempt/extra_obstacles carry the preflight retry: when the bridge rejects a
        batch because a tile is already occupied, that tile is fed back as an
        obstacle and the cycle is planned again instead of giving up.
        """
        sid = session_id or self.session_id

        # Cancel-in-flight check: ensure AI is not paused
        if self.session_mgr.is_paused(sid):
            logger.info(f"AI for session '{sid}' is paused. Skipping autonomous planning cycle.")
            self.state = "PAUSED"
            return

        if not self.server.active_ws or self.server.active_ws.closed:
            logger.info("Game bridge is not connected. Awaiting game connection before planning.")
            return

        async with self.planning_lock:
            try:
                self.state = "PLANNING"
                # 1. Fetch fresh game state
                state_data = await self.server.call("get_game_state")
                if not state_data or not state_data.get("ready"):
                    logger.warning("Game state not ready yet.")
                    return

                self.current_state = state_data
                level = state_data.get("level", 1)
                goal = state_data.get("goal", {})
                target_shape = goal.get("shape", "CuCuCuCu")

                # A level that already has delivery on the board means a factory is
                # running (typically from before a restart). Building a second one
                # would only fight it for space, so adopt and monitor instead.
                if self.watchdog.get_active_line() is None and int(goal.get("delivered") or 0) > 0:
                    self._adopt_existing_production(level, target_shape, goal)
                    await self.server.call("set_hud_status", {
                        "status": "运行中",
                        "thought": (
                            f"第 {level} 关已有产线在交付 "
                            f"{int(goal.get('delivered') or 0)}/{goal.get('required')}，继续监控，不重复建造。"
                        ),
                    })
                    return
                patches = state_data.get("patches", [])
                fps = state_data.get("fps", 60.0)

                self.active_level = level
                self.active_goal_shape = target_shape

                self.session_mgr.update_metrics(
                    sid,
                    fps=fps,
                    throughput=0.0,
                    revision=state_data.get("revision", 1),
                    level=level,
                    goal=goal
                )

                logger.info(f"Starting planning for Level {level} (Target Shape: '{target_shape}', FPS: {fps})")
                await self.server.call("set_hud_status", {
                    "status": "分析目标",
                    "thought": f"正在分析第 {level} 关目标：{target_shape}，咨询 Qwen3.5…"
                })

                # 2. Consult LLM for strategic decision
                session_obj = self.session_mgr.get_or_create(sid)
                user_prompt = make_planning_prompt(
                    state_data,
                    preferences=session_obj.preferences,
                    mods_summary=self.mod_registry.get_prompt_summary()
                )
                messages = [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": user_prompt}
                ]

                reasoning_text = ""
                llm_latency = 0.0
                try:
                    llm_plan = await self.llm.chat_json(messages, temperature=0.1)
                    thought = llm_plan.get("thought", "规划紧凑的开采与运输产线")
                    meta = llm_plan.get("_meta", {})
                    reasoning_text = meta.get("reasoning_content", "")
                    llm_latency = meta.get("duration_ms", 0.0)
                    logger.info(f"LLM Decision ({llm_latency:.0f}ms): {thought}")
                    if reasoning_text:
                        logger.info(f"LLM Native CoT: {reasoning_text[:120]}...")
                    await self.server.call("set_hud_status", {
                        "status": "策略已生成",
                        "thought": f"AI：{thought}"
                    })
                except Exception as e:
                    logger.warning(f"LLM request error ({e}), proceeding with tactical fallback.")
                    thought = f"为 {target_shape} 自主战术建造"

                # Cancel-in-flight check: if user paused during LLM generation, discard
                if self.session_mgr.is_paused(sid):
                    logger.info(f"Session '{sid}' was paused during LLM thinking. Halting execution.")
                    self.state = "PAUSED"
                    return

                # 3. Analyze goal requirement (raw vs processed)
                req = analyze_target_goal(target_shape)
                logger.info(f"Goal analysis for '{target_shape}': op={req.op_type}, raw={req.raw_shape}, keep_half={req.keep_half}")

                # A goal that needs the stacker cascade cannot be built yet. The Hub stores
                # every delivery and each upgrade tier unlocks once its shapes are stored,
                # so supplying an upgrade keeps the factory productive instead of idling,
                # and belt/miner speed tiers shorten every later line.
                if req.op_type == "assemble":
                    upgrade = await self._pick_upgrade_goal(state_data)
                    if upgrade is not None:
                        logger.info(
                            f"Level goal '{target_shape}' needs stacked quadrants; supplying "
                            f"upgrade '{upgrade['kind']}' instead: {upgrade['shape']} "
                            f"{upgrade['stored']}/{upgrade['amount']}."
                        )
                        await self.server.call("set_hud_status", {
                            "status": "升级供给",
                            "thought": (
                                f"关卡目标「{target_shape}」需要堆叠装配（尚未实现），"
                                f"先为「{upgrade['kind']}」升级持续供给 {upgrade['shape']}："
                                f"{upgrade['stored']}/{upgrade['amount']}。"
                            ),
                        })
                        target_shape = upgrade["shape"]
                        req = analyze_target_goal(target_shape)
                        logger.info(
                            f"Upgrade goal analysis for '{target_shape}': op={req.op_type}, "
                            f"raw={req.raw_shape}"
                        )

                # Clean up registered active lines from previous levels if obsolete
                active_lines = self.session_mgr.get_active_lines(sid)
                obsolete_line_keys = [
                    k for k in active_lines.keys()
                    if not k.endswith(f"_{target_shape}")
                ]
                if obsolete_line_keys:
                    logger.info(f"Removing {len(obsolete_line_keys)} obsolete production lines from prior levels: {obsolete_line_keys}")
                    obsolete_coords = []
                    for k in obsolete_line_keys:
                        specs = active_lines[k].get("specs", [])
                        for s in specs:
                            obsolete_coords.append({"x": s.get("x"), "y": s.get("y")})
                        self.session_mgr.unregister_active_line(sid, k)
                    if obsolete_coords:
                        try:
                            await self.server.call("delete_batch", {"coords": obsolete_coords})
                            fresh_state = await self.server.call("get_game_state")
                            if fresh_state and fresh_state.get("ready"):
                                state_data = fresh_state
                                self.current_state = fresh_state
                        except Exception as e:
                            logger.warning(f"Could not clear obsolete line batch: {e}")


                # Collect existing obstacle entities (full footprints, see
                # ConveyorRouter.obstacles_from_entities) plus any tile the bridge
                # already rejected during a previous preflight attempt.
                obstacles = self.router.obstacles_from_entities(state_data.get("entities", []))
                if extra_obstacles:
                    obstacles |= set(extra_obstacles)

                # 4. Knowledge base first (audit F1 / Phase 1): a tested design beats a
                #    procedurally routed line. The selector explains every mismatch, so an
                #    incompatible design is never force-deployed.
                kb_choice = await self._select_kb_design(sid, target_shape, req, state_data)
                if kb_choice is not None:
                    if await self._deploy_kb_design(
                        sid, kb_choice, level=level, target_shape=target_shape,
                        thought=thought, reasoning_text=reasoning_text, llm_latency=llm_latency,
                    ):
                        return
                    logger.info("KB design did not verify; falling back to procedural routing.")

                lanes: Optional[List[Dict[str, Any]]] = None
                if req.op_type == "cut_and_paint":
                    # 1. Locate shape patch (e.g. RuRuRuRu)
                    shape_patches = [
                        p for p in patches
                        if p.get("type") == "shape" and p.get("item") == req.raw_shape
                    ]
                    if not shape_patches:
                        shape_patches = [p for p in patches if p.get("type") == "shape"]
                    shape_patches.sort(key=lambda p: abs(p["tileX"]) + abs(p["tileY"]))
                    chosen_shape = shape_patches[0]
                    shape_pos = (int(round(chosen_shape["tileX"])), int(round(chosen_shape["tileY"])))
                    if shape_pos in obstacles:
                        for radius in range(1, 6):
                            found = False
                            for dy in range(-radius, radius + 1):
                                for dx in range(-radius, radius + 1):
                                    cand = (shape_pos[0] + dx, shape_pos[1] + dy)
                                    if cand not in obstacles:
                                        shape_pos = cand
                                        found = True
                                        break
                                if found:
                                    break
                            if found:
                                break

                    # 2. Locate color patch (e.g. blue)
                    color_patches = [
                        p for p in patches
                        if p.get("type") == "color" and p.get("item") == req.color
                    ]
                    if not color_patches:
                        color_patches = [p for p in patches if p.get("type") == "color"]
                    color_patches.sort(key=lambda p: abs(p["tileX"]) + abs(p["tileY"]))
                    chosen_color = color_patches[0]
                    color_pos = (int(round(chosen_color["tileX"])), int(round(chosen_color["tileY"])))
                    if color_pos in obstacles:
                        for radius in range(1, 6):
                            found = False
                            for dy in range(-radius, radius + 1):
                                for dx in range(-radius, radius + 1):
                                    cand = (color_pos[0] + dx, color_pos[1] + dy)
                                    if cand not in obstacles:
                                        color_pos = cand
                                        found = True
                                        break
                                if found:
                                    break
                            if found:
                                break

                    logger.info(f"Selected shape patch at {shape_pos} ('{chosen_shape.get('item')}'), color patch at {color_pos} ('{chosen_color.get('item')}')")
                    chosen_patch = chosen_shape
                    patch_pos = shape_pos

                    # 3. Route one lane per tile of the vein. The painter is the
                    #    bottleneck (6s per item), so a second miner with its own
                    #    painter doubles delivered throughput at no extra risk.
                    lane_plan = self.router.plan_parallel_lines(
                        lambda st, hs, ed, ob: self.router.plan_cut_and_paint_line(
                            st, color_pos, hs, ed, ob,
                            keep_half=req.keep_half if req.keep_half is not None else 1,
                            rotation=req.rotation,
                        ),
                        self._lane_shape_tiles(patches, req.raw_shape, chosen_shape),
                        obstacles=obstacles,
                        max_lanes=self.PARALLEL_LANES,
                    )
                    if not lane_plan:
                        logger.warning("cut_and_paint: no lane could be routed to the Hub")
                        return
                    route_specs, lanes = lane_plan
                    hub_slot = tuple(lanes[0]["hub_entry"])
                    entry_dir = int(lanes[0]["entry_dir"])
                    logger.info(
                        f"Routed {len(lanes)} parallel cut & paint lane(s); "
                        f"hub slots {[l['hub_entry'] for l in lanes]}"
                    )
                    plan_action = f"cut_paint_and_deliver_{target_shape}"
                    short_plan = [
                        f"在 {shape_pos} 开采原料 {req.raw_shape}",
                        f"切割模块（保留半片={req.keep_half}）并销毁废料",
                        f"在 {color_pos} 开采染料 {req.color}",
                        f"{len(lanes)} 路并行染色（Painter）并把半片 {target_shape} 送入枢纽槽位 "
                        f"{[l['hub_entry'] for l in lanes]}"
                    ]

                elif req.op_type == "mix_and_paint":
                    # 1. Rank dye pairs by mutual distance, then pick the shape vein
                    # nearest to each pair -- the mixer needs both dyes side by side.
                    c1_target = req.color_mix[0] if req.color_mix else "red"
                    c2_target = req.color_mix[1] if len(req.color_mix or []) > 1 else "blue"
                    mix_tries = []
                    for shape_try, c1_try, c2_try in self._mix_paint_candidates(req, patches):
                        if shape_try in obstacles:
                            continue
                        mix_tries.append((shape_try, c1_try, c2_try))
                    if not mix_tries:
                        logger.warning("mix_and_paint: no usable dye pair on the map")
                        return

                    route_specs = None
                    hub_slot = entry_dir = None
                    for shape_try, c1_try, c2_try in mix_tries:
                        # Parallel lanes again: each lane carries its own painter,
                        # and the mixer is shared only through its own dye feed.
                        lane_plan = self.router.plan_parallel_lines(
                            lambda st, hs, ed, ob, a=c1_try, b=c2_try: self.router.plan_mix_and_paint_line(
                                st, a, b, hs, ed, ob
                            ),
                            self._lane_shape_tiles(patches, req.raw_shape, shape_try),
                            obstacles=obstacles,
                            max_lanes=self.PARALLEL_LANES,
                        )
                        if lane_plan:
                            specs_try, lanes = lane_plan
                            shape_pos, color1_pos, color2_pos = shape_try, c1_try, c2_try
                            route_specs = specs_try
                            hub_slot = tuple(lanes[0]["hub_entry"])
                            entry_dir = int(lanes[0]["entry_dir"])
                            logger.info(
                                f"mix_and_paint layout found: shape {shape_pos}, "
                                f"dyes {color1_pos}+{color2_pos} "
                                f"({manhattan_distance(color1_pos, color2_pos)} apart), "
                                f"{len(lanes)} lane(s) into hub slots "
                                f"{[l['hub_entry'] for l in lanes]}"
                            )
                            break
                    if not route_specs:
                        logger.warning(
                            f"mix_and_paint: tried {len(mix_tries)} dye pair(s) and none "
                            f"could be routed to the Hub; leaving the goal unbuilt."
                        )
                        return

                    chosen_patch = {"tileX": shape_pos[0], "tileY": shape_pos[1],
                                    "item": req.raw_shape, "type": "shape"}
                    patch_pos = shape_pos
                    plan_action = f"mix_paint_and_deliver_{target_shape}"
                    short_plan = [
                        f"在 {shape_pos} 开采形状 {req.raw_shape}",
                        f"在 {color1_pos} 开采染料 {c1_target}，在 {color2_pos} 开采 {c2_target}",
                        f"用混色器（Color Mixer）合成染料 {req.color}",
                        f"在 Painter 中染色并把 {target_shape} 送入枢纽槽位 {hub_slot}"
                    ]


                elif req.op_type == "paint":
                    # 1. Locate shape patch (e.g. CuCuCuCu)
                    shape_patches = [
                        p for p in patches
                        if p.get("type") == "shape" and p.get("item") == req.raw_shape
                    ]
                    if not shape_patches:
                        shape_patches = [p for p in patches if p.get("type") == "shape"]
                    shape_patches.sort(key=lambda p: abs(p["tileX"]) + abs(p["tileY"]))
                    chosen_shape = shape_patches[0]
                    shape_pos = (int(round(chosen_shape["tileX"])), int(round(chosen_shape["tileY"])))
                    if shape_pos in obstacles:
                        for radius in range(1, 6):
                            found = False
                            for dy in range(-radius, radius + 1):
                                for dx in range(-radius, radius + 1):
                                    cand = (shape_pos[0] + dx, shape_pos[1] + dy)
                                    if cand not in obstacles:
                                        shape_pos = cand
                                        found = True
                                        break
                                if found:
                                    break
                            if found:
                                break

                    # 2. Locate color patch (e.g. red)
                    color_patches = [
                        p for p in patches
                        if p.get("type") == "color" and p.get("item") == req.color
                    ]
                    if not color_patches:
                        color_patches = [p for p in patches if p.get("type") == "color"]
                    color_patches.sort(key=lambda p: abs(p["tileX"]) + abs(p["tileY"]))
                    chosen_color = color_patches[0]
                    color_pos = (int(round(chosen_color["tileX"])), int(round(chosen_color["tileY"])))
                    if color_pos in obstacles:
                        for radius in range(1, 6):
                            found = False
                            for dy in range(-radius, radius + 1):
                                for dx in range(-radius, radius + 1):
                                    cand = (color_pos[0] + dx, color_pos[1] + dy)
                                    if cand not in obstacles:
                                        color_pos = cand
                                        found = True
                                        break
                                if found:
                                    break
                            if found:
                                break

                    logger.info(f"Selected shape patch at {shape_pos} ('{chosen_shape.get('item')}'), color patch at {color_pos} ('{chosen_color.get('item')}')")
                    chosen_patch = chosen_shape
                    patch_pos = shape_pos

                    # 3. One painter per vein tile: painters, not miners, are the
                    #    throughput ceiling (6s per item each).
                    lane_plan = self.router.plan_parallel_lines(
                        lambda st, hs, ed, ob: self.router.plan_painting_line(
                            st, color_pos, hs, ed, ob
                        ),
                        self._lane_shape_tiles(patches, req.raw_shape, chosen_shape),
                        obstacles=obstacles,
                        max_lanes=self.PARALLEL_LANES,
                    )
                    if not lane_plan:
                        logger.warning("paint: no lane could be routed to the Hub")
                        return
                    route_specs, lanes = lane_plan
                    hub_slot = tuple(lanes[0]["hub_entry"])
                    entry_dir = int(lanes[0]["entry_dir"])
                    logger.info(
                        f"Routed {len(lanes)} parallel paint lane(s); "
                        f"hub slots {[l['hub_entry'] for l in lanes]}"
                    )
                    plan_action = f"paint_and_deliver_{target_shape}"
                    short_plan = [
                        f"在 {shape_pos} 开采形状 {req.raw_shape}",
                        f"在 {color_pos} 开采染料 {req.color}",
                        f"{len(lanes)} 路并行染色（Painter）并送入枢纽槽位 "
                        f"{[l['hub_entry'] for l in lanes]}"
                    ]

                elif req.op_type == "cut":
                    matching_patches = [
                        p for p in patches
                        if p.get("type") == "shape" and p.get("item") == req.raw_shape
                    ]
                    if not matching_patches:
                        matching_patches = [p for p in patches if p.get("type") == "shape"]
                    matching_patches.sort(key=lambda p: abs(p["tileX"]) + abs(p["tileY"]))
                    chosen_patch = matching_patches[0]
                    patch_pos = (int(round(chosen_patch["tileX"])), int(round(chosen_patch["tileY"])))
                    if patch_pos in obstacles:
                        for radius in range(1, 6):
                            found = False
                            for dy in range(-radius, radius + 1):
                                for dx in range(-radius, radius + 1):
                                    cand = (patch_pos[0] + dx, patch_pos[1] + dy)
                                    if cand not in obstacles:
                                        patch_pos = cand
                                        found = True
                                        break
                                if found:
                                    break
                            if found:
                                break

                    hub_slot, entry_dir = self.router.find_nearest_hub_slot(patch_pos, obstacles=obstacles)
                    route_specs = self.router.plan_cutter_and_conveyor(
                        patch_pos,
                        hub_slot,
                        entry_dir,
                        obstacles,
                        keep_half=req.keep_half or 0,
                        rotation=req.rotation
                    )
                    plan_action = f"cutter_and_deliver_{target_shape}"
                    short_plan = [
                        f"在 {patch_pos} 开采原料 {req.raw_shape}",
                        f"紧凑切割模块（保留半片={req.keep_half}）并销毁废料",
                        f"把半片 {target_shape} 送入枢纽槽位 {hub_slot}"
                    ]

                elif req.op_type == "chain":
                    # Multi-stage pipeline (e.g. level 6 "Cu------" = cut -> rotate CW -> cut):
                    # a single cutter can only ever produce two quadrants, so the whole chain
                    # has to be laid out and its unused halves trashed.
                    matching_patches = [
                        p for p in patches
                        if p.get("type") == "shape" and p.get("item") == req.raw_shape
                    ]
                    if not matching_patches:
                        matching_patches = [p for p in patches if p.get("type") == "shape"]
                    matching_patches.sort(key=lambda p: abs(p["tileX"]) + abs(p["tileY"]))
                    chosen_patch = matching_patches[0]
                    patch_pos = (int(round(chosen_patch["tileX"])), int(round(chosen_patch["tileY"])))
                    if patch_pos in obstacles:
                        for radius in range(1, 6):
                            found = False
                            for dy in range(-radius, radius + 1):
                                for dx in range(-radius, radius + 1):
                                    cand = (patch_pos[0] + dx, patch_pos[1] + dy)
                                    if cand not in obstacles:
                                        patch_pos = cand
                                        found = True
                                        break
                                if found:
                                    break
                            if found:
                                break

                    hub_slot, entry_dir = self.router.find_nearest_hub_slot(patch_pos, obstacles=obstacles)
                    route_specs = self.router.plan_chain_and_conveyor(
                        patch_pos,
                        hub_slot,
                        entry_dir,
                        obstacles,
                        req.chain
                    )
                    plan_action = f"chain_and_deliver_{target_shape}"
                    short_plan = [
                        f"在 {patch_pos} 开采原料 {req.raw_shape}",
                        "多段加工链: " + " -> ".join(
                            f"切割(保留{op.get('keep_half', 0)})" if op.get("op") == "cut"
                            else f"旋转{op.get('degrees', 90)}°"
                            for op in req.chain
                        ),
                        f"废料入粉碎机，成品 {target_shape} 送入枢纽槽位 {hub_slot}"
                    ]

                elif req.op_type == "assemble":
                    # Several colours / layers in one shape (level 11 "CgScScCg", level 12
                    # "CbCbCbRb:CwCwCwCw"): no vein carries it, and cut/rotate/paint cannot
                    # fuse quadrants. The decomposition is already computed by the analyzer,
                    # but the stacker cascade layout is not implemented yet - say so instead
                    # of mining a lookalike vein that can never match the goal.
                    atoms = (req.assembly or {}).get("atoms") or []
                    summary = ", ".join(
                        f"{atom['shape_code']}({atom['color_name'] or '原色'})x{len(atom['chain'])}"
                        for atom in atoms
                    )
                    logger.warning(
                        f"Target '{target_shape}' needs {len(atoms)} stacked, painted quadrants "
                        f"({summary}); the stacker cascade layout is not implemented yet, so no "
                        f"line was built."
                    )
                    await self.server.call("set_hud_status", {
                        "status": "需要堆叠装配",
                        "thought": (
                            f"「{target_shape}」由 {len(atoms)} 个象限组成，需要切割+染色+堆叠"
                            f"（{len(atoms) - 1} 次堆叠）；堆叠产线布局尚未实现。"
                        ),
                    })
                    self.state = "IDLE"
                    return

                else:
                    matching_patches = [
                        p for p in patches
                        if p.get("type") == "shape" and p.get("item") == req.raw_shape
                    ]
                    if not matching_patches:
                        # A compound goal (stacked layers, per-quadrant colours) has
                        # no vein of its own. Mining some other vein and shipping it
                        # costs a full factory and can never satisfy the goal, so
                        # stop and say why instead of burning the map on it.
                        logger.warning(
                            f"Target shape '{target_shape}' is not mineable and no "
                            f"assembly plan exists yet (op={req.op_type}); refusing to "
                            f"build a line that can never deliver it."
                        )
                        await self.server.call("set_hud_status", {
                            "status": "需要合成",
                            "thought": (
                                f"「{target_shape}」无法直接开采：需要切割/染色/堆叠合成，"
                                f"当前规划器尚未支持该装配链。"
                            ),
                        })
                        self.state = "IDLE"
                        return
                    matching_patches.sort(key=lambda p: abs(p["tileX"]) + abs(p["tileY"]))
                    chosen_patch = matching_patches[0]
                    patch_pos = (int(round(chosen_patch["tileX"])), int(round(chosen_patch["tileY"])))
                    if patch_pos in obstacles:
                        for radius in range(1, 6):
                            found = False
                            for dy in range(-radius, radius + 1):
                                for dx in range(-radius, radius + 1):
                                    cand = (patch_pos[0] + dx, patch_pos[1] + dy)
                                    if cand not in obstacles:
                                        patch_pos = cand
                                        found = True
                                        break
                                if found:
                                    break
                            if found:
                                break

                    hub_slot, entry_dir = self.router.find_nearest_hub_slot(patch_pos, obstacles=obstacles)
                    route_specs = self.router.plan_miner_and_conveyor(
                        patch_pos,
                        hub_slot,
                        entry_dir,
                        obstacles
                    )
                    plan_action = f"mine_and_deliver_{target_shape}"
                    short_plan = [
                        f"在矿脉 {patch_pos} 安装采矿机",
                        f"正交传送带总线接到枢纽槽位 {hub_slot}",
                        "接入枢纽并监控交付速率"
                    ]

                # Routing failed on a crowded map: never wipe the world.
                # Only entities registered to this session (i.e. built by the AI) may
                # ever be deleted; unknown buildings are treated as player property.
                if not route_specs and len(obstacles) > 40:
                    logger.warning(
                        "Routing blocked by %d entities; refusing global cleanup "
                        "(player/AI-owned buildings are not distinguishable here).",
                        len(obstacles),
                    )

                self.session_mgr.update_short_term_plan(sid, short_plan)

                if not route_specs:
                    logger.error("A* pathfinder could not find an unblocked path to the Hub!")
                    await self.server.call("set_hud_status", {
                        "status": "布线失败",
                        "thought": "未能找到从矿脉到枢纽的空闲路径。"
                    })
                    return

                logger.info(f"Route planned successfully: {len(route_specs)} components ({plan_action}).")

                # Cancel-in-flight check before preflight
                if self.session_mgr.is_paused(sid):
                    logger.info(f"Session '{sid}' was paused. Cancelling batch preflight.")
                    self.state = "PAUSED"
                    return

                # 4.5 Topology gate. preflight only answers "may this building sit
                # here"; a belt pointing at empty space stalls the whole line seconds
                # after it is built, so the plan is checked as a graph first.
                report = validate_route(route_specs, self.router.hub_tiles)
                if not report["ok"]:
                    logger.error(f"Route topology check failed: {report['errors'][:5]}")
                    self.state = "IDLE"
                    await self.server.call("set_hud_status", {
                        "status": "布线校验失败",
                        "thought": "；".join(report["errors"][:2])[:180],
                    })
                    return
                if report["warnings"]:
                    logger.debug(f"Route topology warnings: {report['warnings'][:5]}")

                # 5. Preflight verification
                self.state = "CONSTRUCTING"
                await self.server.call("set_hud_status", {
                    "status": "校验方案",
                    "thought": f"校验 {len(route_specs)} 个部件的可建造性…"
                })

                preflight_res = await self.server.call("preflight_check", {
                    "entities": [s.model_dump() for s in route_specs]
                })

                if not preflight_res or not preflight_res.get("valid"):
                    logger.error(f"Preflight check rejected plan: {preflight_res}")
                    blocked = self._blocked_tile_from_preflight(preflight_res)
                    if blocked is not None:
                        raise _ReplanRequest({blocked})
                    await self.server.call("set_hud_status", {
                        "status": "预检失败",
                        "thought": f"校验失败：{preflight_res.get('reason', 'Unknown')}"
                    })
                    return

                # Cancel-in-flight check before actual execution
                if self.session_mgr.is_paused(sid):
                    logger.info(f"Session '{sid}' was paused. Cancelling batch execution.")
                    self.state = "PAUSED"
                    return

                # 6. Execute atomic batch placement
                await self.server.call("set_hud_status", {
                    "status": "施工中",
                    "thought": f"正在建造工厂（{len(route_specs)} 个部件）…"
                })

                exec_res = await self.server.call("execute_batch", {
                    "entities": [s.model_dump() for s in route_specs]
                })

                exec_time_ms = exec_res.get("executionTimeMs", 0.0) if exec_res else 0.0

                # Copy-design loop: archive what was just placed as a blueprint so the
                # same layout can be diffed, re-pasted, or promoted into the KB later.
                if exec_res and exec_res.get("success"):
                    blueprint_path = self._archive_line_blueprint(
                        level, target_shape, plan_action, req, route_specs, hub_slot
                    )
                    if blueprint_path and isinstance(chosen_patch, dict):
                        chosen_patch = {**chosen_patch, "blueprint": str(blueprint_path)}

                # Record reasoning entry for monitor and persistence
                actions_list = [
                    ActionRecord(
                        action_type="preflight_check",
                        command="preflight_check",
                        params={"count": len(route_specs)},
                        result=preflight_res
                    ),
                    ActionRecord(
                        action_type="execute_batch",
                        command="execute_batch",
                        params={"placedCount": len(route_specs)},
                        result=exec_res,
                        duration_ms=exec_time_ms
                    )
                ]

                reasoning_entry = ReasoningEntry(
                    level=level,
                    goal_shape=target_shape,
                    model=self.llm.model,
                    reasoning_content=reasoning_text,
                    thought=thought,
                    plan_action=plan_action,
                    chosen_patch=chosen_patch,
                    dispatched_actions=actions_list,
                    llm_latency_ms=llm_latency,
                    execution_latency_ms=exec_time_ms,
                    status="success" if (exec_res and exec_res.get("success")) else "failed"
                )
                self.session_mgr.record_reasoning(sid, reasoning_entry)

                if exec_res and exec_res.get("success"):
                    line_id = f"line_lvl_{level}_{target_shape}"
                    # The recipe lets the watchdog rebuild *this* pipeline during repair
                    # instead of re-routing it as a bare miner run.
                    recipe = {
                        "op": req.op_type,
                        "shape_patch": patch_pos,
                        "hub_entry": hub_slot,
                        "entry_dir": entry_dir,
                        "keep_half": req.keep_half,
                        "rotation": req.rotation,
                        "chain": req.chain,
                        "color_patch": locals().get("color_pos"),
                        "color1_patch": locals().get("color1_pos"),
                        "color2_patch": locals().get("color2_pos"),
                        "lanes": locals().get("lanes"),
                    }
                    self.watchdog.register_line(
                        line_id, target_shape, patch_pos, route_specs,
                        hub_slot=hub_slot, recipe=recipe
                    )
                    self.session_mgr.register_active_line(sid, line_id, route_specs)
                    logger.info(f"Successfully constructed production line '{line_id}' ({exec_time_ms}ms)!")
                    self.state = "VERIFYING_PRODUCTION"
                    await self.server.call("set_hud_status", {
                        "status": "运行中",
                        "thought": f"工厂已启动（{exec_time_ms}ms）！正在验证「{target_shape}」的交付…"
                    })
                else:
                    logger.error(f"Batch execution failed: {exec_res}")
                    # execute_batch can reject a tile that preflight accepted (e.g. a
                    # belt already sitting on the hub entry); recover the tile from the
                    # detail string and replan around it instead of giving up.
                    blocked = self._blocked_tile_from_preflight(
                        {"reason": (exec_res or {}).get("detail") or (exec_res or {}).get("error")}
                    )
                    if blocked is not None:
                        raise _ReplanRequest({blocked})
                    self.state = "IDLE"
                    await self.server.call("set_hud_status", {
                        "status": "建造失败",
                        "thought": f"放置失败：{exec_res.get('detail', 'Unknown error')}"
                    })

            except _ReplanRequest:
                # Control flow, not a failure: the wrapper replans around the tiles.
                raise
            except Exception as e:
                logger.error(f"Error during plan_and_build_factory: {e}", exc_info=True)
                self.state = "IDLE"

    ADOPTION_STALL_SECONDS = 150.0

    def _archive_line_blueprint(
        self,
        level: int,
        target_shape: str,
        plan_action: str,
        req: ProductionRequirement,
        route_specs: List[EntitySpec],
        hub_slot: Optional[tuple],
    ):
        """Persist the placed layout under knowledge/blueprints/lines/ (best effort)."""
        try:
            name = f"lvl_{level}_{target_shape}".replace("/", "_")
            blueprint = Blueprint.capture(
                name,
                [spec.model_dump() for spec in route_specs],
                meta={
                    "level": level,
                    "target_shape": target_shape,
                    "op": getattr(req, "op_type", None),
                    "plan_action": plan_action,
                    "hub_entry": list(hub_slot) if hub_slot else None,
                    "entities": len(route_specs),
                },
            )
            path = blueprint.save(root=BLUEPRINTS_ROOT / "lines")
            logger.info(f"Archived blueprint '{name}' ({len(blueprint.entities)} parts) at {path}")
            return path
        except Exception as exc:  # archiving must never break deployment
            logger.debug(f"Blueprint archiving skipped: {exc}")
            return None

    def _adopt_existing_production(self, level: int, target_shape: str, goal: Dict[str, Any]) -> None:
        """Monitor an already-running factory instead of building a duplicate."""
        if self.adopted_level != level:
            logger.info(
                "Level %s is already delivering %s/%s; adopting the existing factory "
                "instead of building a duplicate.",
                level, goal.get("delivered"), goal.get("required"),
            )
        self.adopted_level = level
        delivered = int(goal.get("delivered") or 0)
        if delivered != self._adopted_last_delivered or not self._adopted_last_change:
            self._adopted_last_delivered = delivered
            self._adopted_last_change = time.time()
        self.state = "VERIFYING_PRODUCTION"

    async def _track_adopted_production(self, level: int, delivered: int, required: int) -> None:
        """Keep an adopted factory under observation; replan only if it truly stops."""
        if delivered > self._adopted_last_delivered:
            self._adopted_last_delivered = delivered
            self._adopted_last_change = time.time()
            if self.state != "MONITORING_PROGRESS":
                self.state = "MONITORING_PROGRESS"
            return
        idle_for = time.time() - (self._adopted_last_change or time.time())
        if idle_for < self.ADOPTION_STALL_SECONDS:
            return
        logger.warning(
            "[Adoption] Level %s stalled at %s/%s for %.0fs; planning a fresh line.",
            level, delivered, required, idle_for,
        )
        self.adopted_level = None
        self._adopted_last_change = 0.0
        self.state = "IDLE"
        asyncio.create_task(self.plan_and_build_factory())

    def _design_anchor(self, candidate, hub_slot):
        """Place a design so its declared output port lands on the hub entry tile."""
        if hub_slot is None:
            return None
        record = getattr(candidate, "record", None) or {}
        outputs = ((record.get("design") or {}).get("ports") or {}).get("outputs") or []
        if not outputs:
            return None
        port = outputs[0]
        try:
            return (
                int(hub_slot[0][0]) - int(port.get("x", 0)),
                int(hub_slot[0][1]) - int(port.get("y", 0)),
            )
        except (TypeError, ValueError, IndexError):
            return None

    def _lane_shape_tiles(self, patches: List[Dict[str, Any]], raw_shape: Optional[str],
                          anchor) -> List[tuple]:
        """Vein tiles to build parallel lanes on, anchor tile first.

        Every tile of a resource patch accepts its own miner, so a 2x2 vein can
        feed four independent lines. The anchor (the tile the single-lane planner
        would have used) goes first so the best-positioned lane is kept even when
        only one lane fits.
        """
        if isinstance(anchor, dict):
            first = (int(round(anchor.get("tileX") or 0)), int(round(anchor.get("tileY") or 0)))
        else:
            first = (int(round(anchor[0])), int(round(anchor[1])))
        tiles = [first]
        for entry in patches:
            if entry.get("type") != "shape":
                continue
            item = entry.get("item")
            if raw_shape and item and item != raw_shape:
                continue
            tiles.extend(patch_tiles(entry))
        seen = set()
        ordered = []
        for tile in tiles:
            if tile in seen:
                continue
            seen.add(tile)
            ordered.append(tile)
        return ordered

    def _mix_paint_candidates(self, req, patches: List[Dict[str, Any]], limit: int = 4
                             ) -> List[tuple]:
        """Candidate (shape, dye1, dye2) patch triples for a mix & paint line.

        The mixer is a rigid 2x1 block: both dyes must feed it from adjacent tiles,
        so the two dye veins have to sit close enough together for one compact
        layout. Choosing each dye independently as "nearest to the hub" can pick two
        veins 45 tiles apart, where no such layout exists -- the planner returns
        None and the AI would keep retrying the same impossible choice. Rank dye
        pairs by mutual distance first, then pick the shape vein closest to each
        pair's midpoint.
        """
        def coords(entry):
            return (int(round(entry["tileX"])), int(round(entry["tileY"])))

        shapes = [
            p for p in patches
            if p.get("type") == "shape" and p.get("item") == req.raw_shape
        ]
        if not shapes:
            shapes = [p for p in patches if p.get("type") == "shape"]
        c1_item = req.color_mix[0] if req.color_mix else "red"
        c2_item = req.color_mix[1] if len(req.color_mix or []) > 1 else "blue"
        dyes1 = [p for p in patches if p.get("type") == "color" and p.get("item") == c1_item]
        dyes2 = [p for p in patches if p.get("type") == "color" and p.get("item") == c2_item]
        if not dyes1:
            dyes1 = [p for p in patches if p.get("type") == "color"]
        if not dyes2:
            dyes2 = [p for p in patches if p.get("type") == "color"]

        pairs = []
        for a in dyes1:
            for b in dyes2:
                pa, pb = coords(a), coords(b)
                if pa == pb:
                    continue
                pairs.append((manhattan_distance(pa, pb), pa, pb))
        pairs.sort(key=lambda item: item[0])

        candidates: List[tuple] = []
        for _, pa, pb in pairs[:limit]:
            mid = ((pa[0] + pb[0]) // 2, (pa[1] + pb[1]) // 2)
            ordered = sorted(shapes, key=lambda p: manhattan_distance(coords(p), mid))
            if ordered:
                candidates.append((coords(ordered[0]), pa, pb))
        return candidates

    async def _pick_upgrade_goal(self, state_data) -> Optional[Dict[str, Any]]:
        """Picks the pending upgrade the current map can actually supply."""
        try:
            payload = await self.server.call("get_upgrades")
        except Exception as exc:
            logger.debug(f"get_upgrades unavailable for upgrade goal: {exc}")
            return None
        if isinstance(payload, dict) and isinstance(payload.get("result"), dict):
            payload = payload["result"]
        patches = state_data.get("patches") or []
        shapes = {p.get("item") for p in patches if p.get("type") == "shape"}
        has_color = any(p.get("type") == "color" for p in patches)
        return choose_upgrade_target(payload, shapes, has_color)

    async def _select_kb_design(self, sid, target_shape, req, state_data):
        """Search the knowledge base for a deployable design (audit F1)."""
        if getattr(self, "design_selector", None) is None:
            return None
        upgrades = None
        try:
            raw_upgrades = await self.server.call("get_upgrades")
            if isinstance(raw_upgrades, dict):
                upgrades = raw_upgrades.get("result", raw_upgrades)
        except Exception as exc:
            logger.debug(f"get_upgrades unavailable for design selection: {exc}")
        try:
            mod_ids = [str(m) for m in (self.mod_registry.installed_mods or [])]
        except Exception:
            mod_ids = []
        compat = RuntimeCompatibility.from_game_state(
            state_data, upgrades=upgrades, mod_ids=mod_ids,
            paused=self.session_mgr.is_paused(sid),
        )
        result = self.design_selector.select(
            target_shape, compat, requirement=req, allow_unverified=False
        )
        if not result.used_knowledge_base:
            logger.info(f"KB selection: {result.summary()}")
            await self.server.call("set_hud_status", {
                "status": "知识库无匹配",
                "thought": result.summary()[:160],
            })
            return None

        candidate = result.chosen
        port = self.design_selector.output_port(candidate)
        if port is None:
            logger.info(f"KB selection: {candidate.design_id} has no usable output port")
            return None
        slots = sorted(
            (s for s in self.router.hub_entry_slots() if s[1] == port["rotation"]),
            key=lambda s: abs(s[0][0]) + abs(s[0][1]),
        )
        if not slots:
            logger.info(f"KB selection: hub has no entry fed by rotation {port['rotation']}")
            return None
        anchored = None
        anchor = None
        hub_slot = None
        last_reason = ""
        for slot in slots:
            trial_anchor = self._design_anchor(candidate, slot)
            if trial_anchor is None:
                break
            trial = self.design_selector.select(
                target_shape, compat, requirement=req, anchor=trial_anchor, allow_unverified=False
            )
            if trial.used_knowledge_base:
                anchored, anchor, hub_slot = trial, trial_anchor, slot
                break
            last_reason = trial.fallback_reason
            logger.debug(f"KB anchor {trial_anchor} rejected: {last_reason}")
        if anchored is None or anchor is None or hub_slot is None:
            logger.info(
                f"KB selection: {candidate.design_id} has no workable anchor: {last_reason}"
            )
            await self.server.call("set_hud_status", {
                "status": "知识库无匹配",
                "thought": f"设计 {candidate.design_id} 落点冲突，回退程序化布线"[:160],
            })
            return None
        built = self.design_selector.build_entities(anchored.chosen, anchor)
        entities = built.get("entities") or []
        if not entities:
            logger.info(f"KB selection: {candidate.design_id} produced no entities")
            return None
        specs = []
        for ent in entities:
            try:
                specs.append(EntitySpec(**ent))
            except Exception as exc:
                logger.warning(f"KB entity rejected by protocol: {ent} ({exc})")
                return None
        return {
            "result": anchored,
            "candidate": anchored.chosen,
            "anchor": anchor,
            "hub_slot": hub_slot,
            "specs": specs,
        }

    async def _deploy_kb_design(self, sid, choice, *, level, target_shape, thought,
                                reasoning_text, llm_latency):
        """Deploy a knowledge-base design and record it in the decision history."""
        candidate = choice["candidate"]
        anchor = choice["anchor"]
        specs = choice["specs"]
        hub_slot = choice["hub_slot"]
        await self.server.call("set_hud_status", {
            "status": "复用设计",
            "thought": (
                f"知识库设计「{candidate.design_id}」匹配目标，部署到 "
                f"{anchor[0]},{anchor[1]}（{len(specs)} 个部件）…"
            ),
        })
        payload_specs = [s.model_dump() for s in specs]
        report = validate_route(specs, self.router.hub_tiles)
        if not report["ok"]:
            logger.error(
                f"KB design {candidate.design_id} failed topology validation: {report['errors'][:5]}"
            )
            await self.server.call("set_hud_status", {
                "status": "布线校验失败",
                "thought": "；".join(report["errors"][:2])[:180],
            })
            return False
        preflight_res = await self.server.call("preflight_check", {"entities": payload_specs})
        if not (preflight_res or {}).get("valid"):
            logger.warning(f"KB design {candidate.design_id} failed preflight: {preflight_res}")
            return False

        exec_res = await self.server.call("execute_batch", {"entities": payload_specs})
        exec_time_ms = (exec_res or {}).get("executionTimeMs", 0.0)
        if not (exec_res or {}).get("success"):
            logger.error(f"KB design {candidate.design_id} placement failed: {exec_res}")
            return False

        verify: Dict[str, Any] = {"ok": False}
        try:
            fresh = await self.server.call("get_game_state")
            verify = self.design_selector.verify_placement(
                candidate, (fresh or {}).get("entities") or [], anchor
            )
        except Exception as exc:
            verify = {"ok": False, "error": str(exc)}

        payload = choice["result"].history_payload()
        payload.update({
            "anchor": {"x": anchor[0], "y": anchor[1]},
            "rotate": 0,
            "hub_slot": {"x": hub_slot[0][0], "y": hub_slot[0][1]},
            "entry_direction": hub_slot[1],
            "entities_placed": len(specs),
            "verify": {
                key: verify.get(key)
                for key in ("ok", "checked_cells", "missing", "mismatched", "extra", "error")
            },
        })

        entry = ReasoningEntry(
            level=level,
            goal_shape=target_shape,
            model=self.llm.model,
            reasoning_content=reasoning_text,
            thought=thought,
            plan_action=f"kb_deploy_{candidate.design_id}",
            chosen_patch=payload,
            dispatched_actions=[
                ActionRecord(action_type="preflight_check", command="preflight_check",
                             params={"count": len(specs)}, result=preflight_res),
                ActionRecord(action_type="execute_batch", command="execute_batch",
                             params={"placedCount": len(specs)}, result=exec_res,
                             duration_ms=exec_time_ms),
            ],
            llm_latency_ms=llm_latency,
            execution_latency_ms=exec_time_ms,
            status="success" if verify.get("ok") else "failed",
            error_detail="" if verify.get("ok") else str(verify)[:400],
        )
        self.session_mgr.record_reasoning(sid, entry)

        if not verify.get("ok"):
            logger.warning(f"KB design {candidate.design_id} placed but verify failed: {verify}")
            return False

        line_id = f"line_kb_{level}_{candidate.design_id}"
        self.watchdog.register_line(line_id, target_shape, anchor, specs, hub_slot=hub_slot[0])
        self.session_mgr.register_active_line(sid, line_id, specs)
        self.state = "VERIFYING_PRODUCTION"
        await self.server.call("set_hud_status", {
            "status": "运行中",
            "thought": (
                f"知识库设计「{candidate.design_id}」已部署并校验通过（{exec_time_ms}ms），"
                "正在验证交付…"
            ),
        })
        logger.info(
            f"Deployed KB design '{candidate.design_id}' at {anchor} "
            f"({len(specs)} parts, verified)."
        )
        return True

    async def start(self):
        """Start the orchestrator services."""
        logger.info("Initializing Shapez AI Orchestrator N-0.3.0...")
        await self.server.start()
        logger.info("Awaiting game launch and connection...")

        # Start continuous supervisory and reconciliation loop
        asyncio.create_task(self._supervisory_loop())

        try:
            while self.is_running:
                await asyncio.sleep(1.0)
        except asyncio.CancelledError:
            pass
        finally:
            await self.server.stop()

def main():
    orchestrator = ShapezAiOrchestrator()
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)

    def shutdown():
        orchestrator.is_running = False
        for task in asyncio.all_tasks(loop):
            task.cancel()

    try:
        loop.run_until_complete(orchestrator.start())
    except KeyboardInterrupt:
        logger.info("Shutting down Shapez AI Orchestrator...")
    finally:
        loop.close()

if __name__ == "__main__":
    main()
