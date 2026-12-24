"""
src/infrastructure/proxies/__init__.py
حزمة إدارة البروكسيات (Phase 2 — P2-4)
"""
from __future__ import annotations

from src.infrastructure.proxies.rotator import (
    ProxyConfig,
    ProxyManager,
    proxy_manager,
    get_proxy_for_bot,
)

__all__ = [
    "ProxyConfig",
    "ProxyManager",
    "proxy_manager",
    "get_proxy_for_bot",
]
