"""
tests/test_proxy_rotator.py — P2-4: اختبارات وحدة ProxyManager (Sticky IP)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
يغطي هذه الاختبارات:
  - ProxyConfig: frozen, masked_url, as_requests_dict, is_direct
  - _validate_proxy_url: صيغ صحيحة وخاطئة
  - ProxyManager: أولوية الحل (explicit > cfg > settings > direct)
  - ProxyManager: Sticky IP — نفس البوت يحصل دائماً على نفس البروكسي
  - ProxyManager: register_proxy + رفض التغيير
  - ProxyManager: get_status_report
  - ProxyManager: disabled mode
  - تكامل AsyncNikoClient مع ProxyManager
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""
from __future__ import annotations

import unittest
from unittest.mock import patch, MagicMock

from src.infrastructure.proxies.rotator import (
    ProxyConfig,
    ProxyManager,
    _validate_proxy_url,
    get_proxy_for_bot,
)


# ══════════════════════════════════════════════════════════════════════════════
# اختبارات ProxyConfig
# ══════════════════════════════════════════════════════════════════════════════

class TestProxyConfig(unittest.TestCase):
    """اختبار نموذج بيانات ProxyConfig."""

    def test_direct_connection_when_no_url(self) -> None:
        """ProxyConfig بدون URL يمثّل اتصالاً مباشراً."""
        cfg = ProxyConfig(url=None, bot_name="bot1")
        self.assertTrue(cfg.is_direct)
        self.assertIsNone(cfg.as_requests_dict)

    def test_proxy_config_not_direct(self) -> None:
        """ProxyConfig بـ URL ليس اتصالاً مباشراً."""
        cfg = ProxyConfig(url="http://host:8080", bot_name="bot1")
        self.assertFalse(cfg.is_direct)

    def test_as_requests_dict(self) -> None:
        """as_requests_dict يُعيد قاموس http/https صحيح."""
        url = "http://user:pass@proxy.example.com:3128"
        cfg = ProxyConfig(url=url, bot_name="bot1")
        d = cfg.as_requests_dict
        self.assertIsNotNone(d)
        self.assertEqual(d["http"], url)
        self.assertEqual(d["https"], url)

    def test_masked_url_hides_password(self) -> None:
        """masked_url يُخفي كلمة المرور."""
        cfg = ProxyConfig(url="http://user:secret123@host:8080", bot_name="bot1")
        self.assertIn("****", cfg.masked_url)
        self.assertNotIn("secret123", cfg.masked_url)
        self.assertIn("user", cfg.masked_url)

    def test_masked_url_no_password(self) -> None:
        """masked_url لبروكسي بدون كلمة مرور يُعاد كما هو."""
        url = "http://host:8080"
        cfg = ProxyConfig(url=url, bot_name="bot1")
        self.assertIn("host", cfg.masked_url)

    def test_masked_url_direct(self) -> None:
        """masked_url للاتصال المباشر يُعيد نص وصفي."""
        cfg = ProxyConfig(url=None, bot_name="bot1")
        self.assertIn("مباشر", cfg.masked_url)

    def test_frozen_config_immutable(self) -> None:
        """ProxyConfig غير قابل للتعديل بعد الإنشاء (frozen=True)."""
        cfg = ProxyConfig(url="http://host:8080", bot_name="bot1")
        with self.assertRaises((AttributeError, TypeError)):
            cfg.url = "http://other:9090"  # type: ignore[misc]

    def test_socks5_proxy_config(self) -> None:
        """ProxyConfig يقبل بروكسي SOCKS5."""
        cfg = ProxyConfig(url="socks5://host:1080", bot_name="bot1")
        self.assertFalse(cfg.is_direct)

    def test_repr_does_not_expose_password(self) -> None:
        """__repr__ لا يكشف كلمة المرور."""
        cfg = ProxyConfig(url="http://user:topsecret@host:8080", bot_name="bot1")
        self.assertNotIn("topsecret", repr(cfg))


# ══════════════════════════════════════════════════════════════════════════════
# اختبارات _validate_proxy_url
# ══════════════════════════════════════════════════════════════════════════════

class TestValidateProxyUrl(unittest.TestCase):
    """اختبار دالة التحقق من صحة عنوان البروكسي."""

    def test_valid_http_proxy(self) -> None:
        """بروكسي HTTP صحيح لا يرفع استثناء."""
        _validate_proxy_url("http://user:pass@proxy.example.com:3128", "bot1")

    def test_valid_https_proxy(self) -> None:
        """بروكسي HTTPS صحيح."""
        _validate_proxy_url("https://proxy.example.com:443")

    def test_valid_socks5_proxy(self) -> None:
        """بروكسي SOCKS5 صحيح."""
        _validate_proxy_url("socks5://host:1080")

    def test_valid_socks5h_proxy(self) -> None:
        """بروكسي SOCKS5H صحيح."""
        _validate_proxy_url("socks5h://host:1080")

    def test_valid_socks4_proxy(self) -> None:
        """بروكسي SOCKS4 صحيح."""
        _validate_proxy_url("socks4://host:1080")

    def test_empty_url_accepted(self) -> None:
        """URL فارغ مقبول (يعني اتصالاً مباشراً)."""
        _validate_proxy_url("")
        _validate_proxy_url("   ")

    def test_unsupported_scheme_raises(self) -> None:
        """بروتوكول غير مدعوم يرفع ValueError."""
        with self.assertRaises(ValueError):
            _validate_proxy_url("ftp://proxy:21")

    def test_missing_hostname_raises(self) -> None:
        """عنوان بدون اسم مضيف يرفع ValueError."""
        with self.assertRaises(ValueError):
            _validate_proxy_url("http://:8080")

    def test_invalid_port_raises(self) -> None:
        """رقم منفذ خارج النطاق يرفع ValueError."""
        with self.assertRaises(ValueError):
            _validate_proxy_url("http://host:99999")


# ══════════════════════════════════════════════════════════════════════════════
# اختبارات ProxyManager
# ══════════════════════════════════════════════════════════════════════════════

class TestProxyManagerDisabled(unittest.TestCase):
    """اختبار ProxyManager عند تعطيل البروكسيات."""

    def _make_manager(self) -> ProxyManager:
        with patch("src.infrastructure.proxies.rotator.get") as mock_get:
            mock_get.side_effect = lambda key, default=None: {
                "proxies.enabled":       False,
                "proxies.mode":          "sticky",
                "proxies.default_proxy": "",
                "proxies.bot_proxies":   {},
            }.get(key, default)
            return ProxyManager()

    def test_disabled_returns_none_proxy(self) -> None:
        """عند التعطيل، جميع البوتات تحصل على None (اتصال مباشر)."""
        manager = self._make_manager()
        self.assertIsNone(manager.get_proxy_url("bot1"))
        self.assertIsNone(manager.get_proxy_url("bot2"))

    def test_disabled_is_enabled_false(self) -> None:
        """is_enabled() يُعيد False عند التعطيل."""
        manager = self._make_manager()
        self.assertFalse(manager.is_enabled())

    def test_disabled_has_proxy_false(self) -> None:
        """has_proxy() يُعيد False عند التعطيل."""
        manager = self._make_manager()
        self.assertFalse(manager.has_proxy("bot1"))


class TestProxyManagerEnabled(unittest.TestCase):
    """اختبار ProxyManager عند تفعيل البروكسيات."""

    _BOT_PROXIES = {
        "bot1": "http://user1:pass1@proxy1.example.com:3128",
        "bot2": "http://user2:pass2@proxy2.example.com:3128",
    }
    _DEFAULT_PROXY = "http://default:pass@default-proxy.example.com:3128"

    def _make_manager(
        self,
        bot_proxies: dict | None = None,
        default_proxy: str = "",
    ) -> ProxyManager:
        bots = bot_proxies if bot_proxies is not None else self._BOT_PROXIES
        with patch("src.infrastructure.proxies.rotator.get") as mock_get:
            mock_get.side_effect = lambda key, default=None: {
                "proxies.enabled":       True,
                "proxies.mode":          "sticky",
                "proxies.default_proxy": default_proxy,
                "proxies.bot_proxies":   bots,
            }.get(key, default)
            return ProxyManager()

    def test_bot_specific_proxy_returned(self) -> None:
        """البوت يحصل على بروكسيه الخاص."""
        manager = self._make_manager()
        self.assertEqual(manager.get_proxy_url("bot1"), self._BOT_PROXIES["bot1"])
        self.assertEqual(manager.get_proxy_url("bot2"), self._BOT_PROXIES["bot2"])

    def test_sticky_same_bot_always_same_proxy(self) -> None:
        """نفس البوت يحصل دائماً على نفس البروكسي (Sticky IP)."""
        manager = self._make_manager()
        proxy_first  = manager.get_proxy_url("bot1")
        proxy_second = manager.get_proxy_url("bot1")
        proxy_third  = manager.get_proxy_url("bot1")
        self.assertEqual(proxy_first, proxy_second)
        self.assertEqual(proxy_second, proxy_third)

    def test_different_bots_different_proxies(self) -> None:
        """بوتات مختلفة تحصل على بروكسيات مختلفة."""
        manager = self._make_manager()
        self.assertNotEqual(
            manager.get_proxy_url("bot1"),
            manager.get_proxy_url("bot2"),
        )

    def test_unknown_bot_falls_back_to_default(self) -> None:
        """بوت غير محدد في bot_proxies يحصل على البروكسي الافتراضي."""
        manager = self._make_manager(default_proxy=self._DEFAULT_PROXY)
        self.assertEqual(manager.get_proxy_url("unknown_bot"), self._DEFAULT_PROXY)

    def test_unknown_bot_no_default_returns_none(self) -> None:
        """بوت غير محدد وبدون بروكسي افتراضي → اتصال مباشر."""
        manager = self._make_manager(default_proxy="")
        self.assertIsNone(manager.get_proxy_url("unknown_bot"))

    def test_get_proxy_config_returns_proxy_config(self) -> None:
        """get_proxy_config() يُعيد ProxyConfig صحيح."""
        manager = self._make_manager()
        cfg = manager.get_proxy_config("bot1")
        self.assertIsInstance(cfg, ProxyConfig)
        self.assertEqual(cfg.url, self._BOT_PROXIES["bot1"])
        self.assertFalse(cfg.is_direct)

    def test_cache_used_on_second_call(self) -> None:
        """الطلب الثاني يُعيد نفس الكائن من المخبأ."""
        manager = self._make_manager()
        cfg1 = manager.get_proxy_config("bot1")
        cfg2 = manager.get_proxy_config("bot1")
        self.assertIs(cfg1, cfg2)  # نفس الكائن في الذاكرة

    def test_is_enabled_true(self) -> None:
        """is_enabled() يُعيد True عند التفعيل."""
        manager = self._make_manager()
        self.assertTrue(manager.is_enabled())

    def test_has_proxy_true_for_configured_bot(self) -> None:
        """has_proxy() يُعيد True للبوت المُعدَّ."""
        manager = self._make_manager()
        self.assertTrue(manager.has_proxy("bot1"))


class TestProxyManagerRegister(unittest.TestCase):
    """اختبار register_proxy وحماية Sticky IP."""

    def _make_manager(self) -> ProxyManager:
        with patch("src.infrastructure.proxies.rotator.get") as mock_get:
            mock_get.side_effect = lambda key, default=None: {
                "proxies.enabled":       True,
                "proxies.mode":          "sticky",
                "proxies.default_proxy": "",
                "proxies.bot_proxies":   {},
            }.get(key, default)
            return ProxyManager()

    def test_register_proxy_success(self) -> None:
        """register_proxy() يُسجِّل بروكسياً جديداً بنجاح."""
        manager = self._make_manager()
        cfg = manager.register_proxy("bot_new", "http://newproxy:3128")
        self.assertEqual(cfg.url, "http://newproxy:3128")

    def test_register_proxy_sticky_no_change(self) -> None:
        """تسجيل بروكسي مختلف لنفس البوت يُعيد الأصلي (Sticky IP)."""
        manager = self._make_manager()
        original = manager.register_proxy("bot_sticky", "http://proxy1:3128")
        attempted = manager.register_proxy("bot_sticky", "http://proxy2:9999")
        # يجب أن يُعيد الأصلي وليس الجديد
        self.assertEqual(attempted.url, original.url)
        self.assertEqual(attempted.url, "http://proxy1:3128")

    def test_register_invalid_proxy_falls_to_direct(self) -> None:
        """تسجيل بروكسي غير صالح يُعيد اتصالاً مباشراً."""
        manager = self._make_manager()
        cfg = manager.register_proxy("bot_bad", "ftp://invalid:21")
        self.assertTrue(cfg.is_direct)


class TestProxyManagerStatusReport(unittest.TestCase):
    """اختبار get_status_report()."""

    def _make_manager_with_bots(self) -> ProxyManager:
        with patch("src.infrastructure.proxies.rotator.get") as mock_get:
            mock_get.side_effect = lambda key, default=None: {
                "proxies.enabled":       True,
                "proxies.mode":          "sticky",
                "proxies.default_proxy": "",
                "proxies.bot_proxies":   {
                    "bot_a": "http://proxy_a:3128",
                    "bot_b": "http://proxy_b:3128",
                },
            }.get(key, default)
            return ProxyManager()

    def test_status_report_keys(self) -> None:
        """التقرير يحتوي على جميع المفاتيح المطلوبة."""
        manager = self._make_manager_with_bots()
        report = manager.get_status_report()
        required_keys = {
            "enabled", "mode", "has_default",
            "configured_bots", "cached_bots",
            "bots_with_proxy", "bots_direct", "coverage_pct",
        }
        self.assertTrue(required_keys.issubset(set(report.keys())))

    def test_status_report_enabled_true(self) -> None:
        """التقرير يعكس حالة التفعيل."""
        manager = self._make_manager_with_bots()
        report = manager.get_status_report()
        self.assertTrue(report["enabled"])

    def test_status_report_coverage_after_access(self) -> None:
        """نسبة التغطية صحيحة بعد جلب بروكسيات."""
        manager = self._make_manager_with_bots()
        # جلب بروكسي بوت واحد فقط
        manager.get_proxy_config("bot_a")
        report = manager.get_status_report()
        self.assertEqual(report["coverage_pct"], 100.0)  # bot_a له بروكسي


class TestAsyncNikoClientProxyIntegration(unittest.TestCase):
    """اختبار تكامل ProxyManager مع AsyncNikoClient."""

    _BASE_CFG = {
        "credentials": {"user_id": "u1", "uid": 1, "token": "tok", "app_id": "app1"},
        "profile": {},
        "device": {"user_agent": "okhttp/4.12.0"},
        "session": {},
    }

    def test_client_proxy_from_explicit_param(self) -> None:
        """proxy المُمرَّر صراحةً يُعيَّن مباشرة."""
        from src.infrastructure.client.base_client import AsyncNikoClient
        cfg = dict(self._BASE_CFG)
        client = AsyncNikoClient("bot1", cfg, proxy="http://explicit:3128")
        self.assertEqual(client._proxy, "http://explicit:3128")

    def test_client_proxy_from_cfg(self) -> None:
        """proxy في قاموس cfg يُعيَّن ويُسجَّل في ProxyManager."""
        from src.infrastructure.client.base_client import AsyncNikoClient
        cfg = dict(self._BASE_CFG)
        cfg["proxy"] = "http://cfg-proxy:3128"
        client = AsyncNikoClient("bot_cfg", cfg)
        self.assertEqual(client._proxy, "http://cfg-proxy:3128")

    def test_client_proxy_none_when_disabled(self) -> None:
        """عند تعطيل البروكسيات في settings، proxy يكون None."""
        from src.infrastructure.client.base_client import AsyncNikoClient
        with patch("src.infrastructure.proxies.rotator.proxy_manager") as mock_pm:
            mock_pm.get_proxy_url.return_value = None
            mock_pm.register_proxy.return_value = MagicMock()
            cfg = dict(self._BASE_CFG)
            client = AsyncNikoClient("bot_disabled", cfg, proxy=None)
            # proxy من settings.yaml = None
            self.assertIsNone(client._proxy)

    def test_client_empty_string_proxy_treated_as_none(self) -> None:
        """proxy فارغ ('') يُعامَل كـ None."""
        from src.infrastructure.client.base_client import AsyncNikoClient
        cfg = dict(self._BASE_CFG)
        # proxy="" يُمرَّر صراحةً
        client = AsyncNikoClient("bot_empty", cfg, proxy="")
        self.assertIsNone(client._proxy)


if __name__ == "__main__":
    unittest.main()
