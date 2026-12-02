"""
Shapez AI bridge daemon.

Runs only the WebSocket/HTTP bridge used by the in-game mod — no autonomous
planner, no LLM, no automatic building. Use it when an external agent (MCP
client, script, or a human with curl) should drive the game instead of the
built-in orchestrator.

    python bridge_daemon.py                 # 127.0.0.1:8765, like main.py but idle
    python bridge_daemon.py --port 8765 --verbose

The mod connects to ws://127.0.0.1:8765 on its own; this process never mutates
the world unless a client sends an RPC.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import signal
import sys

from bridge.ws_server import ShapezBridgeServer

logger = logging.getLogger("ShapezAI.Daemon")


async def _run(host: str, port: int, announce_interval: float) -> None:
    server = ShapezBridgeServer(host=host, port=port)
    await server.start()
    logger.info("bridge daemon listening on ws://%s:%d (no autopilot)", host, port)

    stop = asyncio.Event()

    def _request_stop(*_args) -> None:
        stop.set()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _request_stop)
        except NotImplementedError:  # Windows: fall back to KeyboardInterrupt
            pass

    was_connected = None
    while not stop.is_set():
        connected = server.active_ws is not None and not server.active_ws.closed
        if connected != was_connected:
            if connected:
                logger.info("game connected")
            else:
                logger.info("game disconnected, waiting for the mod to reconnect ...")
            was_connected = connected
        try:
            await asyncio.wait_for(stop.wait(), timeout=announce_interval)
        except asyncio.TimeoutError:
            pass
        except asyncio.CancelledError:
            break

    await server.stop()
    logger.info("bridge daemon stopped")


def main() -> int:
    ap = argparse.ArgumentParser(description="Shapez AI bridge-only daemon")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--interval", type=float, default=5.0, help="connection check interval")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()

    logging.basicConfig(
        level=logging.DEBUG if args.verbose else logging.INFO,
        format="%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
        datefmt="%H:%M:%S",
    )
    try:
        asyncio.run(_run(args.host, args.port, args.interval))
    except KeyboardInterrupt:
        logger.info("interrupted")
    return 0


if __name__ == "__main__":
    sys.exit(main())
