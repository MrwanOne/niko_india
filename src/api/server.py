"""
src/api/server.py — تشغيل Uvicorn مع إيقاف نظيف لتدفقات SSE.
"""

from __future__ import annotations

import socket

import uvicorn
from uvicorn.supervisors import ChangeReload


class DashboardServer(uvicorn.Server):
    """خادم Uvicorn ينهي تدفقات SSE قبل انتظار المهام النشطة."""

    async def shutdown(self, sockets: list[socket.socket] | None = None) -> None:
        """طلب إيقاف التطبيق قبل بدء انتظار Uvicorn للمهام."""
        from src.api.main import request_shutdown

        request_shutdown()
        await super().shutdown(sockets=sockets)


def run_dashboard_server(host: str, port: int, reload: bool) -> None:
    """تشغيل لوحة FastAPI مع دعم إعادة التحميل والإيقاف السلس."""
    config = uvicorn.Config(
        "src.api.main:app",
        host=host,
        port=port,
        reload=reload,
        timeout_graceful_shutdown=10,
    )
    server = DashboardServer(config)
    if config.should_reload:
        sock = config.bind_socket()
        ChangeReload(config, target=server.run, sockets=[sock]).run()
    else:
        server.run()
        if not server.started:
            raise SystemExit(1)
