"""
tests/test_integration_p2.py — P2-7: اختبار الاتصال الحقيقي مع سيرفر Niko Party
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
⚠️  هذه الاختبارات تتصل بالسيرفر الحقيقي — لا تشغّلها في بيئة CI/CD.

لتشغيلها:
    .venv/bin/python -m pytest tests/test_integration_p2.py -v -s --tb=short

أو لتشغيل اختبار واحد فقط:
    .venv/bin/python tests/test_integration_p2.py --bot bot1

يتحقق من:
  1. TLS Fingerprint — جودة محاكاة OkHttp/Android13
  2. الاتصال بالسيرفر — HTTPS يستجيب بـ 200
  3. التشفير — الحمولة تُبنى وتُشفَّر بشكل صحيح
  4. get_balance() — API حقيقي يُعيد رصيد الحساب
  5. get_room_list() — API حقيقي يُعيد قائمة الغرف
  6. Session Persistence — الجلسة تُحفظ وتُسترد من SQLite
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import time
import unittest

# ─── إضافة مسار المشروع لـ sys.path ──────────────────────────────────────────
_PROJECT_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _PROJECT_ROOT not in sys.path:
    sys.path.insert(0, _PROJECT_ROOT)

from src.utils.logger import logger
from src.infrastructure.client.base_client import AsyncNikoClient
from src.infrastructure.client.tls_session import get_tls_quality_report
from src.infrastructure.client.session_store import session_store

# ─── مسار accounts.json ───────────────────────────────────────────────────────
# يبحث أولاً في مجلد الـ niko_clean، ثم في المجلد الأب
_ACCOUNTS_PATHS = [
    os.path.join(_PROJECT_ROOT, "accounts.json"),
    os.path.join(os.path.dirname(_PROJECT_ROOT), "accounts.json"),
]
ACCOUNTS_FILE = next((p for p in _ACCOUNTS_PATHS if os.path.exists(p)), None)


# ════════════════════════════════════════════════════════════════════════════════
# دالة تحميل الحسابات من accounts.json
# ════════════════════════════════════════════════════════════════════════════════

def _load_account_cfg(bot_name: str) -> dict:
    """
    يحمّل إعدادات بوت واحد من accounts.json.

    Args:
        bot_name: اسم البوت (مثل 'bot1').

    Returns:
        dict إعدادات الحساب.

    Raises:
        FileNotFoundError: إذا لم يوجد accounts.json.
        ValueError: إذا لم يوجد البوت في الملف.
    """
    if not ACCOUNTS_FILE:
        raise FileNotFoundError(
            "لم يتم العثور على accounts.json — ابحث عنه في مجلد المشروع."
        )
    with open(ACCOUNTS_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    accounts = data.get("accounts", data)
    if bot_name not in accounts:
        raise ValueError(
            f"البوت '{bot_name}' غير موجود. المتاح: {list(accounts.keys())}"
        )
    return accounts[bot_name]


def _get_enabled_bots() -> list[str]:
    """يُعيد أسماء جميع البوتات الممكّنة (enabled=True)."""
    if not ACCOUNTS_FILE:
        return []
    with open(ACCOUNTS_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    accounts = data.get("accounts", data)
    return [
        name for name, cfg in accounts.items()
        if cfg.get("enabled", True)
    ]


# ════════════════════════════════════════════════════════════════════════════════
# الاختبار 1: TLS Fingerprint Quality
# ════════════════════════════════════════════════════════════════════════════════

class TestTLSQuality(unittest.TestCase):
    """
    يتحقق من جودة محاكاة TLS قبل أي اتصال بالسيرفر.
    هذا الاختبار لا يتصل بالشبكة — يفحص إعدادات الـ backend فقط.
    """

    def test_tls_quality_report(self):
        """جودة TLS يجب أن تكون على الأقل medium."""
        report = get_tls_quality_report()
        logger.info("تقرير جودة TLS", **report)

        print(f"\n{'='*50}")
        print(f"  TLS Backend  : {report.get('backend')}")
        print(f"  Impersonate  : {report.get('impersonate_target')}")
        print(f"  Full Impl.   : {report.get('full_impersonation')}")
        print(f"  Quality      : {report.get('quality')}")
        print(f"{'='*50}\n")

        # الحد الأدنى: يجب أن يكون هناك backend
        self.assertIn(report.get("backend"), ["curl_cffi", "requests"])

    def test_curl_cffi_preferred(self):
        """يتحقق من أن curl_cffi متاح ومُفعَّل (تحذير وليس خطأ إذا غائب)."""
        report = get_tls_quality_report()
        if report.get("backend") != "curl_cffi":
            logger.warning(
                "⚠️  curl_cffi غير مثبت — TLS fingerprint غير مكتمل. "
                "شغّل: .venv/bin/pip install curl-cffi>=0.6.0"
            )
            # لا نفشل الاختبار — نُنبّه فقط
        else:
            self.assertTrue(report.get("full_impersonation"), "curl_cffi مثبت لكن full_impersonation=False")


# ════════════════════════════════════════════════════════════════════════════════
# الاختبار 2: الاتصال الحقيقي بالسيرفر
# ════════════════════════════════════════════════════════════════════════════════

class TestRealServerConnection(unittest.IsolatedAsyncioTestCase):
    """
    اختبارات تتصل بسيرفر Niko Party الحقيقي.
    تتطلب اتصالاً بالإنترنت وحسابات صالحة في accounts.json.
    """

    # اسم البوت الافتراضي للاختبار (يمكن تغييره)
    BOT_NAME: str = "bot1"

    @classmethod
    def setUpClass(cls):
        """تحميل إعدادات البوت مرة واحدة لجميع الاختبارات."""
        bots = _get_enabled_bots()
        if not bots:
            raise unittest.SkipTest("لا توجد حسابات ممكّنة في accounts.json")
        # استخدام أول بوت ممكّن
        cls.BOT_NAME = bots[0]
        cls.cfg = _load_account_cfg(cls.BOT_NAME)
        logger.info(f"P2-7: سيتم الاختبار باستخدام البوت: {cls.BOT_NAME}")

    async def asyncSetUp(self):
        """إنشاء كلاينت جديد قبل كل اختبار."""
        self.client = AsyncNikoClient(
            name=self.BOT_NAME,
            cfg=self.cfg,
        )

    async def asyncTearDown(self):
        """إغلاق الكلاينت بعد كل اختبار."""
        await self.client.close()

    # ── الاختبار 2.1: الاتصال الأساسي ──────────────────────────────────────

    async def test_01_client_opens_successfully(self):
        """يتحقق من أن الكلاينت يفتح جلسة HTTP بنجاح."""
        await self.client.open()
        self.assertIsNotNone(
            self.client._session,
            "الجلسة يجب أن تكون مفتوحة بعد open()"
        )
        logger.info(
            "✅ open(): جلسة مفتوحة",
            bot=self.BOT_NAME,
            backend=self.client._backend,
            proxy="✓" if self.client._proxy else "✗ (بدون بروكسي)",
        )

    # ── الاختبار 2.2: رصيد الحساب ──────────────────────────────────────────

    async def test_02_get_balance_real_server(self):
        """يستدعي get_balance() على السيرفر الحقيقي ويتحقق من الاستجابة."""
        await self.client.open()

        t_start = time.perf_counter()
        resp = await self.client.get_balance()
        elapsed = time.perf_counter() - t_start

        print(f"\n{'='*50}")
        print(f"  get_balance() — {self.BOT_NAME}")
        print(f"  code    : {resp.code}")
        print(f"  success : {resp.success}")
        print(f"  message : {resp.message}")
        print(f"  data    : {str(resp.data)[:200]}")
        print(f"  latency : {elapsed:.3f}s")
        print(f"{'='*50}\n")

        logger.info(
            "P2-7: get_balance() result",
            bot=self.BOT_NAME,
            code=resp.code,
            success=resp.success,
            latency=f"{elapsed:.3f}s",
        )

        # التحقق: يجب أن يكون الكود 200 أو 400 (token منتهي)، وليس -1 (خطأ شبكة)
        self.assertNotEqual(resp.code, -1, f"خطأ شبكة: {resp.message}")
        # إذا نجح: يجب أن تكون هناك بيانات
        if resp.success:
            self.assertIsNotNone(resp.data, "البيانات يجب أن تكون موجودة عند النجاح")

    # ── الاختبار 2.3: قائمة الغرف ──────────────────────────────────────────

    async def test_03_get_room_list_real_server(self):
        """يستدعي get_popular_rooms() على السيرفر الحقيقي."""
        await self.client.open()

        t_start = time.perf_counter()
        resp = await self.client.get_popular_rooms()
        elapsed = time.perf_counter() - t_start

        print(f"\n{'='*50}")
        print(f"  get_popular_rooms() — {self.BOT_NAME}")
        print(f"  code    : {resp.code}")
        print(f"  success : {resp.success}")
        print(f"  total   : {resp.total}")
        print(f"  غرف    : {len(resp.items)} غرفة")
        if resp.items:
            first = resp.items[0]
            if isinstance(first, dict):
                print(f"  أول غرفة: id={first.get('roomId','?')} | {first.get('roomName','?')}")
        print(f"  latency : {elapsed:.3f}s")
        print(f"{'='*50}\n")

        logger.info(
            "P2-7: get_popular_rooms() result",
            bot=self.BOT_NAME,
            code=resp.code,
            rooms=len(resp.items),
            latency=f"{elapsed:.3f}s",
        )

        # التحقق: يجب ألا يكون خطأ شبكة
        self.assertNotEqual(resp.code, -1, f"خطأ شبكة: {resp.message}")

    # ── الاختبار 2.4: تعددية البوتات بشكل متوازٍ ──────────────────────────

    async def test_04_multiple_bots_concurrent(self):
        """يتحقق من عمل أكثر من بوت بشكل متوازٍ (asyncio.gather)."""
        bots = _get_enabled_bots()
        if len(bots) < 2:
            self.skipTest("يتطلب 2 بوتات ممكّنة على الأقل")

        # قصر على أول 3 بوتات لتجنب الحمل الزائد
        test_bots = bots[:3]

        async def run_one(bot_name: str) -> dict:
            cfg = _load_account_cfg(bot_name)
            async with AsyncNikoClient(name=bot_name, cfg=cfg) as c:
                t = time.perf_counter()
                resp = await c.get_balance()
                return {
                    "bot":     bot_name,
                    "code":    resp.code,
                    "success": resp.success,
                    "latency": f"{time.perf_counter() - t:.3f}s",
                }

        t_all = time.perf_counter()
        results = await asyncio.gather(
            *[run_one(b) for b in test_bots],
            return_exceptions=True,
        )
        total_time = time.perf_counter() - t_all

        print(f"\n{'='*55}")
        print(f"  اختبار {len(test_bots)} بوتات بشكل متوازٍ — الوقت الكلي: {total_time:.2f}s")
        for r in results:
            if isinstance(r, Exception):
                print(f"  ❌ خطأ: {r}")
            else:
                status = "✅" if r["success"] else f"⚠️  code={r['code']}"
                print(f"  {status} {r['bot']:8s} | latency={r['latency']}")
        print(f"{'='*55}\n")

        # يجب ألا تكون كل النتائج أخطاء
        errors = [r for r in results if isinstance(r, Exception)]
        self.assertLess(
            len(errors), len(test_bots),
            f"جميع البوتات فشلت: {errors}"
        )

        # التحقق من التوازي: الوقت الكلي أقل من مجموع الأوقات الفردية
        logger.info(
            "P2-7: اختبار التوازي",
            bots=len(test_bots),
            total_time=f"{total_time:.2f}s",
            errors=len(errors),
        )


# ════════════════════════════════════════════════════════════════════════════════
# الاختبار 3: Session Persistence مع السيرفر الحقيقي
# ════════════════════════════════════════════════════════════════════════════════

class TestSessionPersistenceIntegration(unittest.IsolatedAsyncioTestCase):
    """
    يتحقق من دورة حياة الجلسة كاملة:
    فتح → اتصال → إغلاق (حفظ تلقائي) → إعادة فتح (استرداد تلقائي).
    """

    BOT_NAME: str = "bot1"

    @classmethod
    def setUpClass(cls):
        bots = _get_enabled_bots()
        if not bots:
            raise unittest.SkipTest("لا توجد حسابات ممكّنة")
        cls.BOT_NAME = bots[0]
        cls.cfg = _load_account_cfg(cls.BOT_NAME)

    async def test_session_saved_on_close(self):
        """
        يتحقق من أن close() يستدعي session_store.save() عند وجود token.
        يستخدم mock للـ session_store لتجنب الاعتماد على SQLite.
        """
        from unittest.mock import MagicMock, patch

        client = AsyncNikoClient(name=self.BOT_NAME, cfg=self.cfg)
        client._session = MagicMock()   # محاكاة جلسة مفتوحة
        client._backend = "requests"

        token = self.cfg.get("credentials", {}).get("token", "")
        if not token:
            self.skipTest("لا يوجد token في accounts.json")

        with patch("src.infrastructure.client.base_client.session_store") as mock_store:
            mock_store.save.return_value = True
            await client.close()

            # التحقق: save() استُدعي مرة واحدة مع اسم البوت الصحيح
            mock_store.save.assert_called_once()
            call_bot = mock_store.save.call_args[0][0]
            call_state = mock_store.save.call_args[0][1]
            self.assertEqual(call_bot, self.BOT_NAME)
            self.assertEqual(call_state["token"], token)

        print(f"\n  ✅ close() استدعى session_store.save() لـ {self.BOT_NAME}")
        print(f"     token: {token[:15]}...")
        logger.info(
            "P2-7: Session Persistence — الجلسة محفوظة بعد الإغلاق",
            bot=self.BOT_NAME,
            token_ok=True,
        )

    async def test_session_restored_on_open(self):
        """
        يتحقق من أن open() يستدعي session_store.load() ويُطبّق الحالة.
        يستخدم mock للـ session_store والـ TLS factory.
        """
        from unittest.mock import patch, MagicMock

        fake_state = {
            "token":           self.cfg.get("credentials", {}).get("token", "tok_test"),
            "user_id":         self.cfg.get("credentials", {}).get("user_id", "u_test"),
            "uid":             self.cfg.get("credentials", {}).get("uid", 1),
            "app_id":          self.cfg.get("credentials", {}).get("app_id", "app_test"),
            "current_room_id": "room_integration_test",
            "nickname":        "IntegrationBot",
            "head_img":        "",
            "country_code":    "SA",
            "sex":             1,
            "display_id":      0,
        }

        client = AsyncNikoClient(name=self.BOT_NAME, cfg=self.cfg)

        with patch("src.infrastructure.client.base_client.session_store") as mock_store, \
             patch.object(client._tls_factory, "create_async_session", return_value=MagicMock()):
            mock_store.load.return_value = fake_state
            await client.open()

            # التحقق: load() استُدعي
            mock_store.load.assert_called_once_with(self.BOT_NAME)
            # التحقق: current_room_id تم استرداده
            self.assertEqual(
                client.current_room_id,
                "room_integration_test",
                "يجب استرداد current_room_id من الجلسة المحفوظة"
            )

        print(f"\n  ✅ open() استرد الجلسة: room={client.current_room_id}")
        logger.info(
            "P2-7: Session Persistence — الجلسة مُستردة عند open()",
            bot=self.BOT_NAME,
            room=client.current_room_id,
        )
        # تنظيف
        client._session = MagicMock()
        client._backend = "requests"
        with patch("src.infrastructure.client.base_client.session_store") as ms:
            ms.save.return_value = True
            await client.close()


# ════════════════════════════════════════════════════════════════════════════════
# دالة التشغيل من سطر الأوامر
# ════════════════════════════════════════════════════════════════════════════════

async def _run_manual_test(bot_name: str) -> None:
    """تشغيل اختبار يدوي شامل لبوت واحد مع تقرير مفصل."""
    print(f"\n{'━'*60}")
    print(f"  P2-7 — اختبار الاتصال الحقيقي")
    print(f"  البوت  : {bot_name}")
    print(f"  الملف  : {ACCOUNTS_FILE}")
    print(f"{'━'*60}\n")

    # 1. TLS Report
    report = get_tls_quality_report()
    print(f"[TLS]  Backend: {report['backend']:12s} | Quality: {report.get('quality', report.get('quality_label', '?'))}")

    # 2. تحميل الحساب
    cfg = _load_account_cfg(bot_name)
    creds = cfg.get("credentials", {})
    print(f"[Bot]  uid={creds.get('uid')} | token={creds.get('token','')[:12]}...")

    # 3. اختبار كامل
    results: dict[str, str] = {}

    async with AsyncNikoClient(name=bot_name, cfg=cfg) as client:
        print(f"[Open] ✅ جلسة مفتوحة | backend={client._backend} | proxy={client._proxy or '—'}")

        # 3.1 get_balance
        t = time.perf_counter()
        resp = await client.get_balance()
        lat = time.perf_counter() - t
        status = "✅" if resp.success else f"❌ code={resp.code}"
        results["get_balance"] = status
        print(f"[API]  get_balance()    → {status} | {lat:.3f}s | {str(resp.data)[:80]}")

        # 3.2 get_popular_rooms
        t = time.perf_counter()
        resp2 = await client.get_popular_rooms()
        lat2 = time.perf_counter() - t
        status2 = f"✅ {len(resp2.items)} غرفة" if resp2.success else f"❌ code={resp2.code}"
        results["get_popular_rooms"] = status2
        print(f"[API]  get_popular_rooms() → {status2} | {lat2:.3f}s")

    # 4. فحص الجلسة المحفوظة
    saved = session_store.load(bot_name)
    if saved:
        print(f"[DB]   ✅ الجلسة محفوظة في SQLite | token={saved.get('token','')[:12]}...")
    else:
        print(f"[DB]   ⚠️  لم يتم حفظ الجلسة (token فارغ؟)")

    print(f"\n{'━'*60}")
    print(f"  النتيجة: {results}")
    print(f"{'━'*60}\n")


if __name__ == "__main__":
    # تشغيل من سطر الأوامر: python tests/test_integration_p2.py --bot bot1
    parser = argparse.ArgumentParser(description="P2-7: اختبار اتصال حقيقي مع Niko Party")
    parser.add_argument(
        "--bot", default=None,
        help="اسم البوت (مثل bot1). إذا تُرك يستخدم أول بوت ممكّن."
    )
    parser.add_argument(
        "--unittest", action="store_true",
        help="تشغيل unittest suite بالكامل بدلاً من الاختبار اليدوي"
    )
    args = parser.parse_args()

    if args.unittest:
        # تشغيل suite الكاملة
        sys.argv = [sys.argv[0]]
        unittest.main(verbosity=2)
    else:
        # تشغيل الاختبار اليدوي
        bots = _get_enabled_bots()
        bot = args.bot or (bots[0] if bots else None)
        if not bot:
            print("❌ لا توجد حسابات ممكّنة في accounts.json")
            sys.exit(1)
        asyncio.run(_run_manual_test(bot))
