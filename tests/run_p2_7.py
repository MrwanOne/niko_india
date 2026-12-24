"""
سكريبت اختبار P2-7 الحقيقي — يشغّل البوتات واحداً تلو الآخر (ليس بالتوازي).
الاستخدام: .venv/bin/python tests/run_p2_7.py
"""
from __future__ import annotations
import asyncio, json, sys, time, os

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.infrastructure.client.base_client import AsyncNikoClient
from src.infrastructure.client.tls_session import get_tls_quality_report
from src.infrastructure.client.session_store import session_store

ACCOUNTS_FILE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "..", "accounts.json")


async def test_one_bot(name: str, cfg: dict) -> None:
    """يختبر بوتاً واحداً ويطبع النتيجة."""
    print(f"\n{'─'*55}")
    print(f"  البوت : {name}")
    print(f"  uid   : {cfg.get('credentials',{}).get('uid','?')}")

    async with AsyncNikoClient(name=name, cfg=cfg) as client:
        print(f"  backend: {client._backend} | proxy: {client._proxy or '—'}")

        # 1. get_balance
        t = time.perf_counter()
        r = await client.get_balance()
        lat = time.perf_counter() - t
        s = "✅" if r.success else f"❌ code={r.code}"
        print(f"  get_balance()   → {s} | {lat:.2f}s")
        if r.success and r.data:
            d = r.data if isinstance(r.data, dict) else {}
            print(f"    coins={d.get('coins','?')} | gold={d.get('gold','?')}")

        # 2. get_popular_rooms
        t = time.perf_counter()
        r2 = await client.get_popular_rooms()
        lat2 = time.perf_counter() - t
        s2 = f"✅ {len(r2.items)} غرفة" if r2.success else f"❌ code={r2.code}"
        print(f"  get_popular_rooms() → {s2} | {lat2:.2f}s")

    # فحص الجلسة
    saved = session_store.load(name)
    db_s = f"✅ token={saved.get('token','')[:8]}..." if saved else "⚠️  لم تُحفظ"
    print(f"  SQLite session  → {db_s}")


async def main() -> None:
    # TLS report
    report = get_tls_quality_report()
    print(f"\n{'━'*55}")
    print(f"  P2-7 — اختبار الاتصال الحقيقي")
    print(f"  TLS: {report['backend']} | {report.get('quality','?')}")
    print(f"  Target: {report['impersonate_target']}")
    print(f"{'━'*55}")

    # حمّل الحسابات
    with open(ACCOUNTS_FILE, encoding="utf-8") as f:
        data = json.load(f)
    all_bots = {k: v for k, v in data["accounts"].items() if v.get("enabled", True)}
    print(f"\n  البوتات الممكّنة: {list(all_bots.keys())}")

    # شغّل واحداً تلو الآخر
    for name, cfg in all_bots.items():
        try:
            await test_one_bot(name, cfg)
        except Exception as e:
            print(f"\n  ❌ {name}: {type(e).__name__}: {e}")
        # استراحة بين كل بوت
        await asyncio.sleep(0.5)

    print(f"\n{'━'*55}")
    print("  P2-7: الاختبار اكتمل ✅")
    print(f"{'━'*55}\n")


if __name__ == "__main__":
    asyncio.run(main())
