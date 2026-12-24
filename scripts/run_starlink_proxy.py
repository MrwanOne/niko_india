#!/usr/bin/env python3
"""CLI runner and daemon for Starlink Multi-Egress Proxy Multiplexer."""
from __future__ import annotations

import argparse
import asyncio
import signal
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.infrastructure.network.starlink_manager import (
    StarlinkMultiProxyService,
)
from src.utils.logger import logger


async def run_service(base_port: int, num_ports: int) -> None:
    print("\n" + "═" * 65)
    print(" 🛰️  STARLINK MULTI-EGRESS PROXY MULTIPLEXER (SMEP)")
    print("═" * 65)

    service = StarlinkMultiProxyService(
        base_port=base_port, num_ports=num_ports
    )

    result = await service.initialize_and_start()

    print("\n[+] ENGINE STATUS: ACTIVE ✅")
    print(f"  - Recommended Network Strategy: {result['strategy']}")
    print(
        f"  - Starlink ISP Detected: {'YES ✅' if result['starlink_detected'] else 'NO ⚠️'}"
    )
    print(f"  - Total Active Local Proxies: {len(result['active_ports'])}")

    print("\n[+] ASSIGNED STICKY PROXY ENDPOINTS:")
    for bot, p_url in result["bot_proxies"].items():
        print(f"  • {bot:10} ──> {p_url}")

    print("\n" + "─" * 65)
    print(" Press Ctrl+C to safely shut down the proxy multiplexer.")
    print("─" * 65 + "\n")

    stop_event = asyncio.Event()

    loop = asyncio.get_running_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, stop_event.set)
        except NotImplementedError:
            pass

    await stop_event.wait()
    print("\n[*] Shutting down proxy listeners...")
    await service.stop()
    print("[*] Engine stopped cleanly.\n")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Starlink Multi-Proxy Engine CLI"
    )
    parser.add_argument(
        "--base-port",
        type=int,
        default=10800,
        help="Base port number (default: 10800)",
    )
    parser.add_argument(
        "--ports",
        type=int,
        default=4,
        help="Number of proxy ports to allocate (default: 4)",
    )
    args = parser.parse_args()

    try:
        asyncio.run(
            run_service(base_port=args.base_port, num_ports=args.ports)
        )
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
