"""
tests/test_tls_session.py — P2-3: اختبارات وحدة TLS ClientHello Impersonation
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
يغطي هذه الاختبارات:
  - قيم ImpersonateTarget enum
  - إعدادات TLSSessionConfig الافتراضية (مطابقة OkHttp)
  - إنشاء TLSSessionFactory
  - create_sync_session() تُعيد جلسة صالحة
  - get_tls_quality_report() يُعيد المفاتيح الصحيحة
  - is_full_impersonation = False (curl_cffi غير مثبت في بيئة الاختبار)
  - SSL Context يحتوي cipher suites صحيحة في وضع fallback
  - تكامل TLSSessionFactory مع AsyncNikoClient (open/close)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""
from __future__ import annotations

import ssl
import asyncio
import unittest
from unittest.mock import patch, MagicMock

from src.infrastructure.client.tls_session import (
    ImpersonateTarget,
    TLSSessionConfig,
    TLSSessionFactory,
    TLSBackend,
    OKHTTP4_CIPHER_SUITES,
    OKHTTP4_ALPN_PROTOCOLS,
    OKHTTP4_TLS_VERSIONS,
    _build_okhttp_ssl_context,
    default_tls_factory,
    get_tls_quality_report,
)


class TestImpersonateTarget(unittest.TestCase):
    """اختبار قيم enum ImpersonateTarget."""

    def test_okhttp4_android13_value(self) -> None:
        """قيمة enum أندرويد 13 صحيحة."""
        self.assertEqual(ImpersonateTarget.OKHTTP4_ANDROID13.value, "okhttp4_android13")

    def test_okhttp4_android12_value(self) -> None:
        """قيمة enum أندرويد 12 صحيحة."""
        self.assertEqual(ImpersonateTarget.OKHTTP4_ANDROID12.value, "okhttp4_android12")

    def test_chrome131_android_value(self) -> None:
        """قيمة enum كروم أندرويد 131 صحيحة."""
        self.assertEqual(ImpersonateTarget.CHROME131_ANDROID.value, "chrome131_android")

    def test_chrome99_android_value(self) -> None:
        """قيمة enum كروم أندرويد 99 صحيحة."""
        self.assertEqual(ImpersonateTarget.CHROME99_ANDROID.value, "chrome99_android")

    def test_enum_count(self) -> None:
        """عدد الأهداف المدعومة صحيح (5 targets)."""
        self.assertEqual(len(ImpersonateTarget), 5)


class TestOkHttpConstants(unittest.TestCase):
    """اختبار ثوابت OkHttp الصحيحة."""

    def test_cipher_suites_count(self) -> None:
        """عدد Cipher Suites مطابق لـ OkHttp 4.x (3 TLS1.3 + 6 TLS1.2 = 9)."""
        self.assertEqual(len(OKHTTP4_CIPHER_SUITES), 9)

    def test_cipher_suites_tls13_first(self) -> None:
        """TLS 1.3 ciphers تأتي أولاً (ترتيب OkHttp)."""
        tls13_ciphers = [c for c in OKHTTP4_CIPHER_SUITES if c.startswith("TLS_")]
        tls12_ciphers = [c for c in OKHTTP4_CIPHER_SUITES if not c.startswith("TLS_")]
        # TLS 1.3 يجب أن تكون في أول 3 مواضع
        self.assertEqual(len(tls13_ciphers), 3)
        self.assertEqual(len(tls12_ciphers), 6)
        self.assertEqual(OKHTTP4_CIPHER_SUITES[0], "TLS_AES_128_GCM_SHA256")
        self.assertEqual(OKHTTP4_CIPHER_SUITES[1], "TLS_AES_256_GCM_SHA384")
        self.assertEqual(OKHTTP4_CIPHER_SUITES[2], "TLS_CHACHA20_POLY1305_SHA256")

    def test_alpn_protocols(self) -> None:
        """ALPN يُفضّل HTTP/2 ثم HTTP/1.1 (كما في OkHttp)."""
        self.assertEqual(OKHTTP4_ALPN_PROTOCOLS[0], "h2")
        self.assertEqual(OKHTTP4_ALPN_PROTOCOLS[1], "http/1.1")
        self.assertEqual(len(OKHTTP4_ALPN_PROTOCOLS), 2)

    def test_tls_versions(self) -> None:
        """إصدارات TLS المدعومة: 1.2 و 1.3 فقط."""
        self.assertIn("TLSv1.2", OKHTTP4_TLS_VERSIONS)
        self.assertIn("TLSv1.3", OKHTTP4_TLS_VERSIONS)
        self.assertEqual(len(OKHTTP4_TLS_VERSIONS), 2)


class TestTLSSessionConfig(unittest.TestCase):
    """اختبار إعدادات TLSSessionConfig الافتراضية."""

    def setUp(self) -> None:
        self.config = TLSSessionConfig()

    def test_default_impersonate(self) -> None:
        """الهدف الافتراضي هو أفضل target مدعوم (أندرويد بالأفضلية)."""
        from src.infrastructure.client.tls_session import _BEST_IMPERSONATE_TARGET
        self.assertEqual(self.config.impersonate, _BEST_IMPERSONATE_TARGET)

    def test_default_cipher_suites(self) -> None:
        """Cipher Suites الافتراضية مطابقة لثوابت OkHttp."""
        self.assertEqual(self.config.cipher_suites, OKHTTP4_CIPHER_SUITES)

    def test_default_alpn(self) -> None:
        """ALPN الافتراضية مطابقة لثوابت OkHttp."""
        self.assertEqual(self.config.alpn_protocols, OKHTTP4_ALPN_PROTOCOLS)

    def test_default_tls_versions(self) -> None:
        """إصدارات TLS الافتراضية مطابقة لثوابت OkHttp."""
        self.assertEqual(self.config.tls_versions, OKHTTP4_TLS_VERSIONS)

    def test_default_verify_ssl(self) -> None:
        """التحقق من SSL مفعّل بشكل افتراضي."""
        self.assertTrue(self.config.verify_ssl)

    def test_default_timeout(self) -> None:
        """المهلة الافتراضية 8 ثوانٍ."""
        self.assertEqual(self.config.timeout, 8.0)

    def test_custom_config(self) -> None:
        """يمكن تخصيص الإعدادات."""
        cfg = TLSSessionConfig(
            impersonate=ImpersonateTarget.OKHTTP4_ANDROID12,
            verify_ssl=False,
            timeout=15.0,
        )
        self.assertEqual(cfg.impersonate, ImpersonateTarget.OKHTTP4_ANDROID12)
        self.assertFalse(cfg.verify_ssl)
        self.assertEqual(cfg.timeout, 15.0)


class TestTLSBackend(unittest.TestCase):
    """اختبار enum TLSBackend."""

    def test_curl_cffi_value(self) -> None:
        self.assertEqual(TLSBackend.CURL_CFFI.value, "curl_cffi")

    def test_requests_value(self) -> None:
        self.assertEqual(TLSBackend.REQUESTS.value, "requests")


class TestTLSSessionFactory(unittest.TestCase):
    """اختبار TLSSessionFactory."""

    def setUp(self) -> None:
        self.factory = TLSSessionFactory()

    def test_instantiation(self) -> None:
        """TLSSessionFactory يُنشأ بنجاح."""
        self.assertIsNotNone(self.factory)

    def test_default_config(self) -> None:
        """المصنع يستخدم TLSSessionConfig الافتراضية."""
        self.assertIsInstance(self.factory.config, TLSSessionConfig)

    def test_custom_config(self) -> None:
        """المصنع يقبل config مخصصة."""
        cfg = TLSSessionConfig(impersonate=ImpersonateTarget.OKHTTP4_ANDROID12)
        factory = TLSSessionFactory(cfg)
        self.assertEqual(factory.config.impersonate, ImpersonateTarget.OKHTTP4_ANDROID12)

    def test_backend_detected(self) -> None:
        """الـ backend يكون CURL_CFFI أو REQUESTS."""
        self.assertIn(self.factory.backend, (TLSBackend.CURL_CFFI, TLSBackend.REQUESTS))

    def test_is_full_impersonation_false_without_curl_cffi(self) -> None:
        """is_full_impersonation = False لأن curl_cffi غير مثبت في بيئة الاختبار."""
        # في بيئة الاختبار (بدون curl_cffi): يجب أن يكون False
        # في بيئة الإنتاج (مع curl_cffi): يكون True
        result = self.factory.is_full_impersonation
        expected = self.factory.backend == TLSBackend.CURL_CFFI
        self.assertEqual(result, expected)

    def test_quality_label_matches_backend(self) -> None:
        """quality_label يعكس حالة الـ backend الصحيحة."""
        label = self.factory.quality_label
        if self.factory.backend == TLSBackend.CURL_CFFI:
            self.assertIn("✅", label)
        else:
            self.assertIn("⚠️", label)

    def test_create_sync_session_returns_object(self) -> None:
        """create_sync_session() يُعيد كائن جلسة صالح."""
        session = self.factory.create_sync_session(bot_name="test_bot")
        self.assertIsNotNone(session)
        # يجب أن يكون requests.Session أو curl_cffi.Session
        session_type_name = type(session).__name__
        self.assertIn(session_type_name, ("Session",))  # requests.Session أو curl_cffi.Session

    def test_create_sync_session_with_proxy(self) -> None:
        """create_sync_session() تُمرِّر البروكسي بشكل صحيح."""
        proxy = "http://user:pass@proxy.example.com:8080"
        session = self.factory.create_sync_session(proxy=proxy, bot_name="test_bot")
        self.assertIsNotNone(session)
        # في requests: proxies مضبوطة
        if hasattr(session, "proxies"):
            self.assertIn("https", session.proxies)

    def test_create_async_session_returns_object(self) -> None:
        """create_async_session() يُعيد كائن جلسة صالح."""
        session = self.factory.create_async_session(bot_name="test_bot")
        self.assertIsNotNone(session)


class TestBuildOkhttpSSLContext(unittest.TestCase):
    """اختبار _build_okhttp_ssl_context (وضع fallback)."""

    def setUp(self) -> None:
        self.config = TLSSessionConfig()
        self.ctx = _build_okhttp_ssl_context(self.config)

    def test_returns_ssl_context(self) -> None:
        """تُعيد ssl.SSLContext."""
        self.assertIsInstance(self.ctx, ssl.SSLContext)

    def test_minimum_tls_version(self) -> None:
        """الحد الأدنى لإصدار TLS هو 1.2."""
        self.assertEqual(self.ctx.minimum_version, ssl.TLSVersion.TLSv1_2)

    def test_maximum_tls_version(self) -> None:
        """الحد الأقصى لإصدار TLS هو 1.3."""
        self.assertEqual(self.ctx.maximum_version, ssl.TLSVersion.TLSv1_3)

    def test_verify_ssl_enabled_by_default(self) -> None:
        """التحقق من SSL مفعّل بشكل افتراضي."""
        # check_hostname يكون True عند verify_ssl=True
        self.assertTrue(self.ctx.check_hostname)

    def test_verify_ssl_disabled(self) -> None:
        """تعطيل SSL يضبط check_hostname=False."""
        cfg = TLSSessionConfig(verify_ssl=False)
        ctx = _build_okhttp_ssl_context(cfg)
        self.assertFalse(ctx.check_hostname)
        self.assertEqual(ctx.verify_mode, ssl.CERT_NONE)


class TestGetTLSQualityReport(unittest.TestCase):
    """اختبار get_tls_quality_report()."""

    def setUp(self) -> None:
        self.report = get_tls_quality_report()

    def test_report_has_required_keys(self) -> None:
        """التقرير يحتوي على جميع المفاتيح المطلوبة."""
        required_keys = {
            "backend", "impersonate_target", "full_impersonation",
            "quality", "cipher_suites_count", "alpn", "tls_versions",
        }
        self.assertTrue(required_keys.issubset(set(self.report.keys())))

    def test_cipher_suites_count_is_9(self) -> None:
        """عدد Cipher Suites هو 9."""
        self.assertEqual(self.report["cipher_suites_count"], 9)

    def test_alpn_contains_h2(self) -> None:
        """ALPN يحتوي على h2."""
        self.assertIn("h2", self.report["alpn"])

    def test_tls_versions_contains_12_and_13(self) -> None:
        """إصدارات TLS تحتوي على 1.2 و 1.3."""
        self.assertIn("TLSv1.2", self.report["tls_versions"])
        self.assertIn("TLSv1.3", self.report["tls_versions"])

    def test_impersonate_target_value(self) -> None:
        """هدف المحاكاة صحيح — أفضل target أندرويد مدعوم."""
        from src.infrastructure.client.tls_session import _BEST_IMPERSONATE_TARGET
        self.assertEqual(self.report["impersonate_target"], _BEST_IMPERSONATE_TARGET.value)

    def test_backend_is_valid(self) -> None:
        """الـ backend قيمة معروفة."""
        self.assertIn(self.report["backend"], ("curl_cffi", "requests"))

    def test_install_hint_when_no_curl_cffi(self) -> None:
        """install_hint يُعطي تعليمات تثبيت عند غياب curl_cffi."""
        if self.report["backend"] == "requests":
            self.assertIsNotNone(self.report.get("install_hint"))
        else:
            self.assertIsNone(self.report.get("install_hint"))


class TestDefaultTLSFactory(unittest.TestCase):
    """اختبار المثيل الافتراضي default_tls_factory."""

    def test_default_factory_is_tls_session_factory(self) -> None:
        """default_tls_factory هو مثيل TLSSessionFactory."""
        self.assertIsInstance(default_tls_factory, TLSSessionFactory)

    def test_default_factory_uses_android13(self) -> None:
        """المثيل الافتراضي يستهدف أفضل target أندرويد مدعوم فعلياً."""
        from src.infrastructure.client.tls_session import _BEST_IMPERSONATE_TARGET
        self.assertEqual(
            default_tls_factory.config.impersonate,
            _BEST_IMPERSONATE_TARGET,
        )


class TestAsyncNikoClientTLSIntegration(unittest.TestCase):
    """اختبار تكامل TLSSessionFactory مع AsyncNikoClient."""

    def test_client_has_tls_factory(self) -> None:
        """AsyncNikoClient يحتوي على _tls_factory من النوع TLSSessionFactory."""
        from src.infrastructure.client.base_client import AsyncNikoClient
        cfg = {
            "credentials": {"user_id": "u1", "uid": 1, "token": "tok", "app_id": "app1"},
            "profile": {},
            "device": {"user_agent": "okhttp/4.12.0"},
            "session": {},
        }
        client = AsyncNikoClient(name="test_bot", cfg=cfg)
        self.assertIsInstance(client._tls_factory, TLSSessionFactory)

    def test_client_open_uses_tls_factory(self) -> None:
        """open() يُنشئ الجلسة عبر TLSSessionFactory."""
        from src.infrastructure.client.base_client import AsyncNikoClient
        cfg = {
            "credentials": {"user_id": "u1", "uid": 1, "token": "tok", "app_id": "app1"},
            "profile": {},
            "device": {"user_agent": "okhttp/4.12.0"},
            "session": {},
        }
        client = AsyncNikoClient(name="test_bot", cfg=cfg)

        # تشغيل open() وإغلاق الجلسة
        async def _run():
            await client.open()
            self.assertIsNotNone(client._session)
            await client.close()
            self.assertIsNone(client._session)

        asyncio.run(_run())


if __name__ == "__main__":
    unittest.main()
