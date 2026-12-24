"""
tests/test_fingerprint.py — P2-5: اختبارات وحدة Device Fingerprint Binding
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
يغطي هذه الاختبارات:
  - DeviceFingerprint: frozen, as_dict, fingerprint_hash, __repr__
  - _resolve_user_agent: العلامات التجارية المدعومة والاحتياطي
  - build_fingerprint_from_cfg: بناء من قاموس كامل وناقص
  - FingerprintManager: مخبأ ثابت، رفض التغيير، verify_consistency
  - FingerprintManager: get_status_report
  - تكامل AsyncNikoClient مع FingerprintManager
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""
from __future__ import annotations

import unittest
from unittest.mock import patch

from src.infrastructure.client.fingerprint import (
    DeviceFingerprint,
    FingerprintManager,
    build_fingerprint_from_cfg,
    fingerprint_manager,
    _resolve_user_agent,
    _BRAND_UA_TEMPLATES,
)


# ══════════════════════════════════════════════════════════════════════════════
# اختبارات DeviceFingerprint
# ══════════════════════════════════════════════════════════════════════════════

class TestDeviceFingerprint(unittest.TestCase):
    """اختبار نموذج بيانات DeviceFingerprint."""

    def _make_fp(self, **kwargs) -> DeviceFingerprint:
        defaults = dict(
            device_id        = "556ddedcaeeed169",
            brand            = "Samsung",
            model            = "SM-G998B",
            android_version  = "13",
            user_agent       = "okhttp/4.12.0",
            gps_adid         = "14eaf57e-551f-486f-a0ad-dfe63138a8b0",
            lang             = "Arabic",
            sys_language     = "ar",
            sys_country_code = "SA",
            sim_country_code = "sa",
            isp_country_code = "",
            bot_name         = "bot1",
        )
        defaults.update(kwargs)
        return DeviceFingerprint(**defaults)

    def test_frozen_immutable(self) -> None:
        """DeviceFingerprint غير قابل للتعديل بعد الإنشاء (frozen=True)."""
        fp = self._make_fp()
        with self.assertRaises((AttributeError, TypeError)):
            fp.device_id = "new_id"  # type: ignore[misc]

    def test_as_dict_contains_required_keys(self) -> None:
        """as_dict يحتوي على جميع الحقول المطلوبة."""
        fp = self._make_fp()
        d = fp.as_dict
        required = {
            "device_id", "brand", "model", "android_version",
            "user_agent", "gps_adid", "lang", "sys_language",
            "sys_country_code", "sim_country_code", "isp_country_code",
        }
        self.assertTrue(required.issubset(set(d.keys())))

    def test_as_dict_values_correct(self) -> None:
        """as_dict يُعيد القيم الصحيحة."""
        fp = self._make_fp()
        self.assertEqual(fp.as_dict["device_id"], "556ddedcaeeed169")
        self.assertEqual(fp.as_dict["brand"], "Samsung")
        self.assertEqual(fp.as_dict["user_agent"], "okhttp/4.12.0")

    def test_fingerprint_hash_is_16_chars(self) -> None:
        """fingerprint_hash يُعيد سلسلة hex بطول 16 حرف."""
        fp = self._make_fp()
        h = fp.fingerprint_hash
        self.assertEqual(len(h), 16)
        self.assertTrue(all(c in "0123456789abcdef" for c in h))

    def test_fingerprint_hash_deterministic(self) -> None:
        """نفس بيانات الجهاز تُنتج نفس الـ hash دائماً."""
        fp1 = self._make_fp()
        fp2 = self._make_fp()
        self.assertEqual(fp1.fingerprint_hash, fp2.fingerprint_hash)

    def test_different_devices_different_hashes(self) -> None:
        """أجهزة مختلفة تُنتج hashes مختلفة."""
        fp1 = self._make_fp(device_id="aaa111")
        fp2 = self._make_fp(device_id="bbb222")
        self.assertNotEqual(fp1.fingerprint_hash, fp2.fingerprint_hash)

    def test_repr_does_not_expose_full_device_id(self) -> None:
        """__repr__ لا يكشف device_id كاملاً."""
        fp = self._make_fp(device_id="556ddedcaeeed169")
        r = repr(fp)
        self.assertIn("556ddedc...", r)           # يظهر أول 8 أحرف فقط
        self.assertNotIn("556ddedcaeeed169", r)   # لا يظهر كاملاً

    def test_repr_contains_brand_and_model(self) -> None:
        """__repr__ يحتوي العلامة التجارية والموديل."""
        fp = self._make_fp()
        r = repr(fp)
        self.assertIn("Samsung", r)
        self.assertIn("SM-G998B", r)


# ══════════════════════════════════════════════════════════════════════════════
# اختبارات _resolve_user_agent
# ══════════════════════════════════════════════════════════════════════════════

class TestResolveUserAgent(unittest.TestCase):
    """اختبار دالة تحديد User-Agent."""

    def test_samsung_returns_okhttp(self) -> None:
        """Samsung يُعيد User-Agent OkHttp صحيح."""
        ua = _resolve_user_agent("Samsung", "SM-G998B", "abc123")
        self.assertIn("okhttp", ua.lower())

    def test_xiaomi_returns_okhttp(self) -> None:
        """Xiaomi يُعيد User-Agent OkHttp صحيح."""
        ua = _resolve_user_agent("Xiaomi", "POCO F5", "abc123")
        self.assertIn("okhttp", ua.lower())

    def test_case_insensitive(self) -> None:
        """البحث عن العلامة التجارية غير حساس لحالة الأحرف."""
        ua1 = _resolve_user_agent("SAMSUNG", "SM-G998B", "abc")
        ua2 = _resolve_user_agent("samsung", "SM-G998B", "abc")
        ua3 = _resolve_user_agent("Samsung", "SM-G998B", "abc")
        self.assertEqual(ua1, ua2)
        self.assertEqual(ua2, ua3)

    def test_unknown_brand_uses_default(self) -> None:
        """علامة تجارية غير معروفة تستخدم النمط الافتراضي."""
        ua = _resolve_user_agent("UnknownBrand", "X100", "abc")
        self.assertEqual(ua, _BRAND_UA_TEMPLATES["default"])

    def test_all_supported_brands_return_okhttp(self) -> None:
        """جميع العلامات التجارية المدعومة تُعيد User-Agent OkHttp."""
        for brand in _BRAND_UA_TEMPLATES:
            if brand == "default":
                continue
            ua = _resolve_user_agent(brand, "model", "abc")
            self.assertIn("okhttp", ua.lower(), f"Brand {brand} failed")


# ══════════════════════════════════════════════════════════════════════════════
# اختبارات build_fingerprint_from_cfg
# ══════════════════════════════════════════════════════════════════════════════

class TestBuildFingerprintFromCfg(unittest.TestCase):
    """اختبار بناء DeviceFingerprint من قاموس الإعدادات."""

    _FULL_DEVICE_CFG = {
        "device_id":        "556ddedcaeeed169",
        "brand":            "Samsung",
        "model":            "SM-G998B",
        "lang":             "Arabic",
        "sys_language":     "ar",
        "sys_country_code": "YE",
        "sim_country_code": "ye",
        "isp_country_code": "",
        "gps_adid":         "14eaf57e-551f-486f-a0ad-dfe63138a8b0",
    }

    def test_full_cfg_builds_correctly(self) -> None:
        """قاموس كامل يبني بصمة صحيحة."""
        fp = build_fingerprint_from_cfg("bot1", self._FULL_DEVICE_CFG)
        self.assertEqual(fp.device_id, "556ddedcaeeed169")
        self.assertEqual(fp.brand, "Samsung")
        self.assertEqual(fp.model, "SM-G998B")
        self.assertEqual(fp.sys_country_code, "YE")
        self.assertIn("okhttp", fp.user_agent.lower())

    def test_empty_cfg_uses_defaults(self) -> None:
        """قاموس فارغ يستخدم القيم الافتراضية."""
        fp = build_fingerprint_from_cfg("bot_empty", {})
        self.assertIsNotNone(fp.device_id)
        self.assertIsNotNone(fp.user_agent)
        self.assertIn("okhttp", fp.user_agent.lower())

    def test_saved_user_agent_takes_priority(self) -> None:
        """user_agent المحفوظ في الإعدادات يأخذ الأولوية على المُشتق."""
        cfg = dict(self._FULL_DEVICE_CFG)
        cfg["user_agent"] = "okhttp/4.9.0"
        fp = build_fingerprint_from_cfg("bot_ua", cfg)
        self.assertEqual(fp.user_agent, "okhttp/4.9.0")

    def test_returns_device_fingerprint_instance(self) -> None:
        """تُعيد كائن DeviceFingerprint."""
        fp = build_fingerprint_from_cfg("bot1", self._FULL_DEVICE_CFG)
        self.assertIsInstance(fp, DeviceFingerprint)

    def test_bot_name_stored_correctly(self) -> None:
        """اسم البوت مُخزَّن بشكل صحيح في البصمة."""
        fp = build_fingerprint_from_cfg("my_special_bot", self._FULL_DEVICE_CFG)
        self.assertEqual(fp.bot_name, "my_special_bot")

    def test_gps_adid_preserved(self) -> None:
        """gps_adid محفوظ كما هو."""
        fp = build_fingerprint_from_cfg("bot1", self._FULL_DEVICE_CFG)
        self.assertEqual(fp.gps_adid, "14eaf57e-551f-486f-a0ad-dfe63138a8b0")


# ══════════════════════════════════════════════════════════════════════════════
# اختبارات FingerprintManager
# ══════════════════════════════════════════════════════════════════════════════

class TestFingerprintManager(unittest.TestCase):
    """اختبار مدير بصمات الأجهزة."""

    _DEVICE_CFG = {
        "device_id": "aabbccddeeff0011",
        "brand": "Xiaomi",
        "model": "POCO F5",
        "lang": "ar",
        "sys_language": "ar",
        "sys_country_code": "SA",
        "sim_country_code": "sa",
        "isp_country_code": "",
        "gps_adid": "test-gps-adid-123",
    }

    def _make_manager(self) -> FingerprintManager:
        """إنشاء مدير جديد نظيف لكل اختبار."""
        with patch("src.infrastructure.client.fingerprint.get") as mock_get:
            mock_get.side_effect = lambda key, default=None: {
                "fingerprint.binding_enabled": True,
                "fingerprint.default_os_version": "13",
                "fingerprint.okhttp_version": "4.12.0",
            }.get(key, default)
            return FingerprintManager()

    def test_get_returns_device_fingerprint(self) -> None:
        """get() يُعيد DeviceFingerprint صحيح."""
        manager = self._make_manager()
        fp = manager.get("bot_test", self._DEVICE_CFG)
        self.assertIsInstance(fp, DeviceFingerprint)

    def test_sticky_same_bot_always_same_fingerprint(self) -> None:
        """نفس البوت يحصل دائماً على نفس البصمة (Immutable Binding)."""
        manager = self._make_manager()
        fp1 = manager.get("bot_sticky", self._DEVICE_CFG)
        fp2 = manager.get("bot_sticky", self._DEVICE_CFG)
        fp3 = manager.get("bot_sticky", self._DEVICE_CFG)
        # نفس الكائن في الذاكرة
        self.assertIs(fp1, fp2)
        self.assertIs(fp2, fp3)

    def test_cache_used_on_repeated_calls(self) -> None:
        """الطلبات المتكررة تُعيد نفس الكائن من المخبأ."""
        manager = self._make_manager()
        fp_first  = manager.get("bot_cache", self._DEVICE_CFG)
        fp_second = manager.get("bot_cache", {})  # cfg مختلف → يجب إعادة المُخزَّن
        self.assertIs(fp_first, fp_second)

    def test_different_bots_different_fingerprints(self) -> None:
        """بوتات مختلفة تحصل على بصمات مختلفة."""
        manager = self._make_manager()
        cfg_a = dict(self._DEVICE_CFG, device_id="aaa000", brand="Samsung")
        cfg_b = dict(self._DEVICE_CFG, device_id="bbb111", brand="Xiaomi")
        fp_a = manager.get("bot_a", cfg_a)
        fp_b = manager.get("bot_b", cfg_b)
        self.assertIsNot(fp_a, fp_b)
        self.assertNotEqual(fp_a.device_id, fp_b.device_id)

    def test_is_bound_false_before_get(self) -> None:
        """is_bound() يُعيد False قبل استدعاء get()."""
        manager = self._make_manager()
        self.assertFalse(manager.is_bound("unknown_bot"))

    def test_is_bound_true_after_get(self) -> None:
        """is_bound() يُعيد True بعد استدعاء get()."""
        manager = self._make_manager()
        manager.get("bot_bound", self._DEVICE_CFG)
        self.assertTrue(manager.is_bound("bot_bound"))

    def test_verify_consistency_true_when_unbound(self) -> None:
        """verify_consistency() يُعيد True للبوت غير المرتبط."""
        manager = self._make_manager()
        result = manager.verify_consistency("unbound_bot", self._DEVICE_CFG)
        self.assertTrue(result)

    def test_verify_consistency_true_when_same_id(self) -> None:
        """verify_consistency() يُعيد True عند تطابق device_id."""
        manager = self._make_manager()
        manager.get("bot_v", self._DEVICE_CFG)
        result = manager.verify_consistency("bot_v", self._DEVICE_CFG)
        self.assertTrue(result)

    def test_verify_consistency_false_when_id_changed(self) -> None:
        """verify_consistency() يُعيد False عند اختلاف device_id (تحذير أمني)."""
        manager = self._make_manager()
        manager.get("bot_changed", self._DEVICE_CFG)
        different_cfg = dict(self._DEVICE_CFG, device_id="totally_different_id")
        result = manager.verify_consistency("bot_changed", different_cfg)
        self.assertFalse(result)

    def test_status_report_keys(self) -> None:
        """get_status_report() يحتوي على المفاتيح المطلوبة."""
        manager = self._make_manager()
        manager.get("bot_report", self._DEVICE_CFG)
        report = manager.get_status_report()
        self.assertIn("binding_enabled", report)
        self.assertIn("total_bound", report)
        self.assertIn("bots", report)

    def test_status_report_total_bound(self) -> None:
        """get_status_report() يعكس عدد البصمات المرتبطة بشكل صحيح."""
        manager = self._make_manager()
        manager.get("bot_a", self._DEVICE_CFG)
        manager.get("bot_b", dict(self._DEVICE_CFG, device_id="xyz"))
        report = manager.get_status_report()
        self.assertEqual(report["total_bound"], 2)

    def test_status_report_bots_list_contains_correct_info(self) -> None:
        """قائمة البوتات في التقرير تحتوي على المعلومات الصحيحة."""
        manager = self._make_manager()
        manager.get("bot_info", self._DEVICE_CFG)
        report = manager.get_status_report()
        bot_names = [b["name"] for b in report["bots"]]
        self.assertIn("bot_info", bot_names)


# ══════════════════════════════════════════════════════════════════════════════
# اختبار تكامل AsyncNikoClient مع FingerprintManager
# ══════════════════════════════════════════════════════════════════════════════

class TestAsyncNikoClientFingerprintIntegration(unittest.TestCase):
    """اختبار تكامل بصمة الجهاز مع AsyncNikoClient."""

    _BASE_CFG = {
        "credentials": {"user_id": "u1", "uid": 1, "token": "tok", "app_id": "app1"},
        "profile": {},
        "device": {
            "device_id":        "556ddedcaeeed169",
            "brand":            "Samsung",
            "model":            "SM-G998B",
            "lang":             "Arabic",
            "sys_language":     "ar",
            "sys_country_code": "YE",
            "sim_country_code": "ye",
            "isp_country_code": "",
            "gps_adid":         "test-gps-adid",
        },
        "session": {},
    }

    def test_client_has_fingerprint_attribute(self) -> None:
        """AsyncNikoClient يحتوي على _fingerprint بعد التهيئة."""
        from src.infrastructure.client.base_client import AsyncNikoClient
        client = AsyncNikoClient("test_fp_bot", self._BASE_CFG)
        self.assertIsInstance(client._fingerprint, DeviceFingerprint)

    def test_client_device_id_from_fingerprint(self) -> None:
        """device_id في العميل مشتق من بصمة الجهاز."""
        from src.infrastructure.client.base_client import AsyncNikoClient
        client = AsyncNikoClient("test_fp_bot2", self._BASE_CFG)
        self.assertEqual(client.device_id, "556ddedcaeeed169")

    def test_client_user_agent_from_fingerprint(self) -> None:
        """user_agent في العميل مشتق من بصمة الجهاز."""
        from src.infrastructure.client.base_client import AsyncNikoClient
        client = AsyncNikoClient("test_fp_bot3", self._BASE_CFG)
        self.assertIn("okhttp", client.user_agent.lower())

    def test_client_sys_country_from_fingerprint(self) -> None:
        """sys_country_code في العميل مشتق من بصمة الجهاز."""
        from src.infrastructure.client.base_client import AsyncNikoClient
        client = AsyncNikoClient("test_fp_bot4", self._BASE_CFG)
        self.assertEqual(client.sys_country_code, "YE")

    def test_fingerprint_sticky_between_clients(self) -> None:
        """نفس البوت يحصل على نفس البصمة حتى مع إنشاء عميل جديد."""
        from src.infrastructure.client.base_client import AsyncNikoClient
        client1 = AsyncNikoClient("sticky_fp_bot", self._BASE_CFG)
        client2 = AsyncNikoClient("sticky_fp_bot", self._BASE_CFG)
        # نفس البصمة مشتركة (من المخبأ)
        self.assertIs(client1._fingerprint, client2._fingerprint)
        self.assertEqual(
            client1._fingerprint.fingerprint_hash,
            client2._fingerprint.fingerprint_hash,
        )


if __name__ == "__main__":
    unittest.main()
