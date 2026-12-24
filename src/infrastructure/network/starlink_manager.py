from __future__ import annotations

import asyncio
from dataclasses import asdict
from typing import Any, Dict, List, Optional

from config.settings import get
from src.infrastructure.network.proxy_multiplexer import LocalProxyMultiplexer
from src.infrastructure.network.starlink_probe import (
    ProbeReport,
    StarlinkNetworkProbe,
)
from src.utils.logger import logger

# ── الحد الأقصى الموصى به للحسابات على مخرج واحد (Starlink Dish) ─────────────
# بناءً على دراسة أنظمة حماية الحسابات (Anti-Fraud Risk Engine):
# - 1 إلى 3 حسابات/مخرج: غير مريب — يبدو كمستخدمين في منزل واحد
# - 4 إلى 6 حسابات/مخرج: خطر متوسط — يستوجب استخدام بصمات مختلفة تماماً لكل حساب
# - أكثر من 6 حسابات/مخرج: خطر مرتفع حتى مع بصمات مختلفة
_MAX_SAFE_ACCOUNTS_PER_EGRESS: int = 3


class StarlinkMultiProxyService:
    """Orchestrates Starlink network diagnosis, multi-egress local proxy creation,

    and dynamic account binding for the bot fleet.
    """

    def __init__(
        self,
        base_port: int = 10800,
        num_ports: int = 10,
        host: str = "127.0.0.1",
    ) -> None:
        self.host = host
        self.base_port = base_port
        self.num_ports = num_ports
        self.probe = StarlinkNetworkProbe()
        self.last_probe_report: Optional[ProbeReport] = None
        self.multiplexer: Optional[LocalProxyMultiplexer] = None
        self._is_running = False

    async def initialize_and_start(
        self, bot_names: Optional[List[str]] = None
    ) -> Dict[str, Any]:
        """Runs the probe, instantiates multiplexer routes, and activates listeners."""
        logger.info(
            "StarlinkService: Initializing Starlink Multi-Proxy Engine..."
        )

        # 1. Run network probe
        self.last_probe_report = await self.probe.run_full_probe()
        strategy = self.last_probe_report.recommended_strategy

        # 2. Configure routes with safety check on account count
        routes_config = []
        bots = bot_names or [f"bot_{i}" for i in range(1, self.num_ports + 1)]

        # Warn if too many accounts share one egress
        if len(bots) > _MAX_SAFE_ACCOUNTS_PER_EGRESS and strategy == "micro_tunnels":
            logger.warning(
                f"StarlinkService: {len(bots)} accounts sharing a single Starlink egress. "
                f"Recommended max is {_MAX_SAFE_ACCOUNTS_PER_EGRESS} per dish. "
                "Ensure each account has a unique device fingerprint to reduce detection risk."
            )

        # Prepare route entries
        for idx, bot_name in enumerate(bots, start=1):
            port = self.base_port + idx
            route_item = {
                "port": port,
                "account_uid": bot_name,
                "outbound_ip": None,
                "outbound_interface": None,
            }
            routes_config.append(route_item)

        # 3. Create & start multiplexer
        self.multiplexer = LocalProxyMultiplexer(
            base_port=self.base_port,
            num_ports=len(routes_config),
            host=self.host,
            routes_config=routes_config,
        )
        await self.multiplexer.start()
        self._is_running = True

        # 4. Generate bot-to-proxy mapping dictionary & register to proxy_manager
        from src.infrastructure.proxies.rotator import proxy_manager
        bot_proxies = {}
        for r in routes_config:
            p_url = f"http://{self.host}:{r['port']}"
            bot_proxies[r["account_uid"]] = p_url
            try:
                # force_register_proxy: يستبدل أي تسجيل سابق (مباشر أو بروكسي آخر)
                # ضروري لأن SMEP يعمل بعد تحميل الحسابات التي سجّلت نفسها كـ direct
                proxy_manager.force_register_proxy(r["account_uid"], p_url)
            except Exception as e:
                logger.warning(f"StarlinkService: Error registering proxy to manager: {e}")

        logger.info(
            f"StarlinkService: Engine active. Strategy={strategy}. "
            f"Assigned {len(bot_proxies)} dedicated sticky proxy ports."
        )

        return {
            "status": "active",
            "strategy": strategy,
            "starlink_detected": self.last_probe_report.starlink_asn_detected,
            "bot_proxies": bot_proxies,
            "active_ports": list(self.multiplexer.routes.keys()),
            "safety_note": (
                f"Max recommended accounts per single Starlink egress: {_MAX_SAFE_ACCOUNTS_PER_EGRESS}"
                if strategy == "micro_tunnels"
                else "Multiple egress paths detected — full account isolation active."
            ),
        }

    async def health_check(self) -> Dict[str, Any]:
        """Checks if all proxy ports are reachable and responding.

        Returns a per-port health map useful for monitoring dashboards.
        """
        import socket

        health: Dict[str, Any] = {}
        if not self.multiplexer:
            return {"error": "Multiplexer not initialized"}

        for port, route in self.multiplexer.routes.items():
            try:
                # Quick TCP connect test to the local listener
                loop = asyncio.get_running_loop()
                reader, writer = await asyncio.wait_for(
                    asyncio.open_connection("127.0.0.1", port), timeout=2.0
                )
                writer.close()
                await writer.wait_closed()
                health[str(port)] = {
                    "account": route.account_uid,
                    "reachable": True,
                    "total_requests": route.total_requests,
                    "last_error": route.last_error,
                }
            except Exception as e:
                health[str(port)] = {
                    "account": route.account_uid,
                    "reachable": False,
                    "error": str(e),
                }
        return health

        logger.info(
            f"StarlinkService: Engine active. Assigned {len(bot_proxies)} dedicated sticky proxy ports."
        )

        return {
            "status": "active",
            "strategy": self.last_probe_report.recommended_strategy,
            "starlink_detected": self.last_probe_report.starlink_asn_detected,
            "bot_proxies": bot_proxies,
            "active_ports": list(self.multiplexer.routes.keys()),
        }

    async def stop(self) -> None:
        """Stops the proxy service."""
        if self.multiplexer:
            await self.multiplexer.stop()
        self._is_running = False
        logger.info("StarlinkService: Engine stopped.")

    def get_status(self) -> Dict[str, Any]:
        """Returns comprehensive diagnostic and runtime status."""
        stats = self.multiplexer.get_stats() if self.multiplexer else {}
        return {
            "is_running": self._is_running,
            "probe_report": (
                asdict(self.last_probe_report)
                if self.last_probe_report
                else None
            ),
            "multiplexer_stats": stats,
        }
