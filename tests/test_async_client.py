"""
tests/test_async_client.py — P2-1: اختبارات AsyncNikoClient
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
يغطي:
  1. التشفير وفك التشفير AES (round-trip)
  2. التوقيع الرقمي MD5 (sign_request)
  3. بناء رؤوس HTTP المشفرة (build_encrypted_headers)
  4. دورة حياة AsyncNikoClient (open/close/context manager)
  5. بناء حمولة الطلب (_build_payload_sync)
  6. AsyncNikoResponse تحليل الاستجابات بجميع أشكالها
  7. اختبار call() مع mock لـ _post() بدون شبكة
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

from __future__ import annotations

import asyncio
import json
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

from src.infrastructure.client.crypto import (
    aes_encrypt,
    aes_decrypt,
    sign_request,
    build_encrypted_headers,
)
from src.infrastructure.client.base_client import (
    AsyncNikoClient,
    AsyncNikoResponse,
    _build_payload_sync,
    _decrypt_response_sync,
    _HTTP_BACKEND,
)

# ── ثوابت الاختبار ────────────────────────────────────────────────────────────
_TEST_KEY    = "A9LAMhY/PHA9tcPC"   # PUBLIC_KEY
_TEST_SECRET = "58df15b922e44225"   # BODY_SECRET
_TEST_CFG = {
    "credentials": {
        "user_id": "u_test_1",
        "uid": 999,
        "token": "tok_abc123",
        "app_id": "app_xyz",
    },
    "profile": {
        "nickname": "TestBot",
        "head_img": "",
        "country_code": "SA",
        "sex": 1,
        "display_id": 12345,
    },
    "device": {
        "device_id": "dev_stable_001",
        "lang": "ar",
        "sys_language": "ar",
        "sys_country_code": "SA",
        "sim_country_code": "sa",
        "isp_country_code": "sa",
        "user_agent": "okhttp/4.12.0",
    },
}


def run(coro):
    """مساعد لتشغيل coroutine في اختبارات unittest."""
    return asyncio.run(coro)


class TestCryptoModule(unittest.TestCase):
    """اختبارات وحدة crypto.py (P2-2)."""

    def test_aes_encrypt_decrypt_roundtrip(self) -> None:
        """فك التشفير يُعيد النص الأصلي بالضبط."""
        texts = [
            "hello world",
            "مرحبا بالعالم",
            '{"key": "value", "num": 42}',
            "A" * 100,
        ]
        for text in texts:
            with self.subTest(text=text[:20]):
                enc = aes_encrypt(_TEST_KEY, text)
                dec = aes_decrypt(_TEST_KEY, enc)
                self.assertEqual(dec, text)

    def test_aes_encrypt_returns_base64(self) -> None:
        """الناتج يجب أن يكون Base64 صالح بدون أسطر جديدة."""
        import base64
        enc = aes_encrypt(_TEST_KEY, "test")
        self.assertNotIn("\n", enc)
        self.assertNotIn("\r", enc)
        base64.b64decode(enc)  # يرفع استثناء إن لم يكن base64 صالح

    def test_aes_decrypt_invalid_raises(self) -> None:
        """فك تشفير نص غير صالح يرفع ValueError."""
        with self.assertRaises(ValueError):
            aes_decrypt(_TEST_KEY, "INVALID_BASE64_!!!")

    def test_sign_request_returns_md5_uppercase(self) -> None:
        """التوقيع يجب أن يكون MD5 بحروف كبيرة (32 حرف)."""
        sig = sign_request(
            method="receiveRoomRedPacket",
            module="vivalive-activity",
            timestamp="1700000000000",
            encrypted_body="enc_body_test",
            public_key=_TEST_KEY,
            rtc_type="dubbo",
            header_app_key="vivalive",
        )
        self.assertEqual(len(sig), 32)
        self.assertEqual(sig, sig.upper())

    def test_sign_request_deterministic(self) -> None:
        """نفس المدخلات تُنتج دائماً نفس التوقيع."""
        args = dict(
            method="testMethod", module="testModule",
            timestamp="123456", encrypted_body="body",
            public_key=_TEST_KEY, rtc_type="dubbo", header_app_key="vivalive",
        )
        self.assertEqual(sign_request(**args), sign_request(**args))

    def test_build_encrypted_headers_keys(self) -> None:
        """رؤوس HTTP تحتوي على جميع الحقول المطلوبة."""
        enc_body = aes_encrypt(_TEST_SECRET, '{"test": true}')
        headers = build_encrypted_headers(
            module="vivalive-activity", method="receiveRoomRedPacket",
            app_id="v.acti.test", public_key=_TEST_KEY, body_key="62294dd9",
            header_app_key="vivalive", rtc_type="dubbo",
            timestamp="1700000000000", encrypted_body=enc_body,
        )
        required_keys = [
            "Content-Type", "appKey", "rpcType", "timestamp",
            "appVersion", "publicKey", "module", "method", "appId",
            "secretKey", "sign", "User-Agent",
        ]
        for key in required_keys:
            with self.subTest(key=key):
                self.assertIn(key, headers, f"الحقل المفقود: {key}")


class TestAsyncNikoResponse(unittest.TestCase):
    """اختبارات AsyncNikoResponse."""

    def test_success_response(self) -> None:
        raw = {"code": 200, "success": True, "message": "ok", "data": {"amount": 500}}
        resp = AsyncNikoResponse(raw)
        self.assertTrue(resp.ok())
        self.assertEqual(resp.code, 200)
        self.assertEqual(resp.data, {"amount": 500})

    def test_failure_response(self) -> None:
        raw = {"code": 403, "success": False, "message": "forbidden"}
        resp = AsyncNikoResponse(raw)
        self.assertFalse(resp.ok())
        self.assertEqual(resp.code, 403)

    def test_string_payload_response(self) -> None:
        """استجابة نصية (non-JSON) لا تُسبب استثناء."""
        resp = AsyncNikoResponse("unexpected string")
        self.assertFalse(resp.ok())
        self.assertEqual(resp.code, -1)

    def test_json_string_payload(self) -> None:
        """استجابة JSON مُمرَّرة كنص تُحلَّل بشكل صحيح."""
        raw = json.dumps({"code": 200, "success": True, "message": "ok", "data": None})
        resp = AsyncNikoResponse(raw)
        self.assertTrue(resp.ok())

    def test_none_payload(self) -> None:
        resp = AsyncNikoResponse(None)
        self.assertFalse(resp.ok())

    def test_items_fallback_to_empty_list(self) -> None:
        resp = AsyncNikoResponse({"code": 200, "success": True})
        self.assertEqual(resp.items, [])


class TestAsyncNikoClientInit(unittest.TestCase):
    """اختبارات تهيئة AsyncNikoClient."""

    def setUp(self) -> None:
        self.client = AsyncNikoClient("bot_test", _TEST_CFG)

    def test_credentials_loaded(self) -> None:
        self.assertEqual(self.client.user_id, "u_test_1")
        self.assertEqual(self.client.uid, 999)
        self.assertEqual(self.client.token, "tok_abc123")

    def test_device_fingerprint_bound(self) -> None:
        """بصمة الجهاز ثابتة ومرتبطة بالحساب."""
        self.assertEqual(self.client.device_id, "dev_stable_001")
        self.assertEqual(self.client.user_agent, "okhttp/4.12.0")

    def test_session_initially_none(self) -> None:
        """الجلسة تكون None قبل استدعاء open()."""
        self.assertIsNone(self.client._session)

    def test_repr(self) -> None:
        r = repr(self.client)
        self.assertIn("bot_test", r)
        self.assertIn("999", r)


class TestAsyncNikoClientLifecycle(unittest.TestCase):
    """اختبارات دورة حياة الجلسة."""

    def test_context_manager_opens_and_closes(self) -> None:
        """context manager يفتح ويغلق الجلسة بشكل صحيح."""
        async def _run():
            async with AsyncNikoClient("bot_lc", _TEST_CFG) as client:
                self.assertIsNotNone(client._session)
            self.assertIsNone(client._session)
        run(_run())

    def test_double_open_is_safe(self) -> None:
        """استدعاء open() مرتين لا يُسبب خطأ."""
        async def _run():
            client = AsyncNikoClient("bot_dbl", _TEST_CFG)
            await client.open()
            session1 = client._session
            await client.open()  # لا يُنشئ جلسة جديدة
            self.assertIs(client._session, session1)
            await client.close()
        run(_run())

    def test_close_without_open_is_safe(self) -> None:
        """استدعاء close() بدون open() لا يُسبب خطأ."""
        async def _run():
            client = AsyncNikoClient("bot_co", _TEST_CFG)
            await client.close()  # يجب أن لا يرفع استثناء
        run(_run())


class TestAsyncNikoClientCall(unittest.TestCase):
    """اختبارات استدعاء call() مع mock."""

    def _make_mocked_response(self, payload: dict) -> str:
        """يبني استجابة API مشفرة وهمية."""
        raw = json.dumps(payload)
        return aes_encrypt(_TEST_SECRET, raw)

    def test_call_success(self) -> None:
        """call() مع استجابة ناجحة يُعيد AsyncNikoResponse.ok() = True."""
        enc_resp = self._make_mocked_response({
            "code": 200, "success": True, "message": "ok", "data": {"amount": 100}
        })

        async def _run():
            client = AsyncNikoClient("bot_call", _TEST_CFG)
            with patch.object(client, "_post", new=AsyncMock(return_value=enc_resp)):
                await client.open()
                resp = await client.call("vivalive-activity", "v.acti.test", "testMethod", {})
                await client.close()
            return resp

        resp = run(_run())
        self.assertTrue(resp.ok())
        self.assertEqual(resp.data, {"amount": 100})

    def test_call_network_failure_returns_error_response(self) -> None:
        """فشل الشبكة يُعيد AsyncNikoResponse بكود خطأ بدون رفع استثناء."""
        import requests as _r

        async def _run():
            client = AsyncNikoClient("bot_fail", _TEST_CFG)
            with patch.object(
                client, "_post",
                new=AsyncMock(side_effect=_r.exceptions.ConnectionError("refused"))
            ):
                await client.open()
                resp = await client.call("vivalive-activity", "v.acti.test", "testMethod", {})
                await client.close()
            return resp

        resp = run(_run())
        self.assertFalse(resp.ok())
        self.assertIn(resp.code, [-3, -4, -5, -6])

    def test_call_without_open_auto_opens(self) -> None:
        """call() بدون open() مسبق يفتح الجلسة تلقائياً."""
        enc_resp = self._make_mocked_response({"code": 200, "success": True, "message": "ok"})

        async def _run():
            client = AsyncNikoClient("bot_auto", _TEST_CFG)
            self.assertIsNone(client._session)
            with patch.object(client, "_post", new=AsyncMock(return_value=enc_resp)):
                resp = await client.call("m", "a", "mth", {})
            self.assertIsNotNone(client._session)
            await client.close()
            return resp

        resp = run(_run())
        self.assertTrue(resp.ok())

    def test_receive_packet_with_public_msg(self) -> None:
        """receive_packet يمرر publicMsgContent عند الحاجة."""
        enc_resp = self._make_mocked_response({"code": 200, "success": True, "message": "ok"})
        captured_params = {}

        async def fake_call(module, app_id, method, params=None, **kw):
            captured_params.update(params or {})
            return AsyncNikoResponse({"code": 200, "success": True, "message": "ok"})

        async def _run():
            client = AsyncNikoClient("bot_pkt", _TEST_CFG)
            with patch.object(client, "call", new=fake_call):
                await client.receive_packet("pkt_123", is_message_packet=True, public_msg_content="hello")

        run(_run())
        self.assertIn("publicMsgContent", captured_params)
        self.assertEqual(captured_params["publicMsgContent"], "hello")
        self.assertIn("extraUserInfo", captured_params)


class TestBuildPayloadSync(unittest.TestCase):
    """اختبارات _build_payload_sync (التشفير المتزامن)."""

    def setUp(self) -> None:
        self.client = AsyncNikoClient("bot_payload", _TEST_CFG)

    def test_returns_tuple_of_three(self) -> None:
        result = _build_payload_sync(self.client, "vivalive-activity", "v.acti.test", "testMethod", {})
        self.assertEqual(len(result), 3)
        enc_body, timestamp, headers = result
        self.assertIsInstance(enc_body, str)
        self.assertIsInstance(timestamp, str)
        self.assertIsInstance(headers, dict)

    def test_timestamp_is_numeric(self) -> None:
        _, ts, _ = _build_payload_sync(self.client, "m", "a", "mth", {})
        self.assertTrue(ts.isdigit())

    def test_headers_contain_user_agent(self) -> None:
        _, _, headers = _build_payload_sync(self.client, "m", "a", "mth", {})
        self.assertIn("User-Agent", headers)
        self.assertEqual(headers["User-Agent"], "okhttp/4.12.0")

    def test_extra_params_included_in_body(self) -> None:
        """المعاملات الإضافية تُدمج في جسم الطلب المشفر."""
        enc_body, _, _ = _build_payload_sync(
            self.client, "m", "a", "mth", {"roomId": "room_999"}
        )
        # فك التشفير للتحقق من المحتوى
        decrypted = aes_decrypt(_TEST_SECRET, enc_body)
        payload = json.loads(decrypted)
        self.assertEqual(payload["business"]["roomId"], "room_999")


if __name__ == "__main__":
    unittest.main()
