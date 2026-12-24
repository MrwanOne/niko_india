"""
scripts/test_proxies.py — أداة فحص واختبار بروكسيات الـ VPS (P4-4)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
أداة CLI تفحص استقرار وزمن استجابة كافة البروكسيات المحددة في settings.yaml
أو accounts.json وتعرض تقريراً تفاعلياً قبل تشغيل الأسطول.

الاستخدام:
  py scripts/test_proxies.py
"""

from __future__ import annotations

import asyncio
import sys
import time

from config.settings import get
from src.infrastructure.proxies.rotator import ProxyManager


async def main() -> None:
    print("\n" + "═" * 60)
    print("  🌐 أداة فحص استقرار وزمن استجابة بروكسيات Niko Clean")
    print("═" * 60)

    manager = ProxyManager()
    bot_proxies = dict(get("proxies.bot_proxies", {}) or {})
    default_proxy = get("proxies.default_proxy", "")

    all_proxies: dict[str, str] = {}
    if default_proxy:
        all_proxies["default"] = default_proxy
    all_proxies.update(bot_proxies)

    if not all_proxies:
        print("⚠️ لم يتم العثور على بروكسيات معينة في settings.yaml تحت proxies.bot_proxies.")
        print("يمكنك إضافة البروكسيات بالصيغة: http://user:pass@host:port أو socks5://host:port\n")
        return

    print(f"جاري فحص {len(all_proxies)} بروكسي بالتوازي...\n")

    tasks = []
    for name, url in all_proxies.items():
        tasks.append((name, url, ProxyManager.check_proxy_health(url)))

    for name, url, coro in tasks:
        ok, latency, msg = await coro
        status_icon = "✅" if ok else "❌"
        masked_url = url
        if "@" in url:
            scheme, rest = url.split("://", 1)
            auth, host = rest.split("@", 1)
            user = auth.split(":")[0]
            masked_url = f"{scheme}://{user}:****@{host}"

        print(f" {status_icon} [{name:<10}] {masked_url:<35} | {latency:>6.1f}ms | {msg}")

    print("═" * 60)
    print("اكتمل الفحص.\n")


if __name__ == "__main__":
    asyncio.run(main())
