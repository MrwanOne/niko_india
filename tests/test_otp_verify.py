#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
اختبارات إصلاح تعطل التحقق من رمز OTP عندما يعيد واجهة API استجابة ليست قاموساً.
"""
import unittest
from unittest.mock import patch

from niko_client import NikoResponse
from niko_register import verify_otp_and_login_detailed


class TestNikoResponseNonDict(unittest.TestCase):
    """التأكد من أن NikoResponse لا تتعطل عند استلام استجابة غير قاموسية."""

    def test_dict_response(self):
        resp = NikoResponse({"code": 200, "success": True, "message": "ok", "data": {"token": "abc"}})
        self.assertEqual(resp.code, 200)
        self.assertTrue(resp.ok())
        self.assertEqual(resp.data, {"token": "abc"})

    def test_string_response(self):
        # واجهة API أعادت سلسلة نصية بدلاً من قاموس (حالة العطل المبلغ عنها)
        resp = NikoResponse("خطأ غير متوقع من السيرفر")
        self.assertEqual(resp.code, -1)
        self.assertFalse(resp.ok())
        self.assertIn("غير متوقعة", resp.message)
        self.assertEqual(resp.data, "خطأ غير متوقع من السيرفر")
        self.assertEqual(resp.items, [])
        self.assertEqual(resp.total, 0)

    def test_none_response(self):
        resp = NikoResponse(None)
        self.assertEqual(resp.code, -1)
        self.assertFalse(resp.ok())
        self.assertEqual(resp.data, None)

    def test_list_response(self):
        resp = NikoResponse([1, 2, 3])
        self.assertEqual(resp.code, -1)
        self.assertFalse(resp.ok())
        self.assertEqual(resp.data, [1, 2, 3])


class TestVerifyOTPNonDictResponse(unittest.TestCase):
    """التأكد من أن التحقق من OTP لا يتحطم عند استلام استجابة نصية من واجهة thirdAuth."""

    @patch("niko_register.NikoClient.call")
    def test_api_returns_string_instead_of_dict(self, mock_call):
        # محاكاة استجابة thirdAuth التي تعيد سلسلة نصية (يرجع str.get Crash)
        mock_call.return_value = NikoResponse("string payload from server")

        res = verify_otp_and_login_detailed("512345678", "966", "123456", "bot_test")

        self.assertFalse(res["success"])
        self.assertEqual(res["code"], -1)
        self.assertIsNone(res["account"])
        # الرسالة يجب أن تكون واضحة وليس "str object has no attribute 'get'"
        self.assertIn("غير متوقعة", res["message"])
        self.assertNotIn("has no attribute 'get'", res["message"])

    @patch("niko_register.NikoClient.call")
    def test_api_returns_dict_without_token(self, mock_call):
        mock_call.return_value = NikoResponse({
            "code": 200,
            "success": True,
            "message": "ok",
            "data": {"userInfo": "not a dict"},
        })
        res = verify_otp_and_login_detailed("512345678", "966", "123456", "bot_test")
        self.assertFalse(res["success"])
        self.assertIsNone(res["account"])

    @patch("niko_register.NikoClient.call")
    def test_successful_login(self, mock_call):
        mock_call.return_value = NikoResponse({
            "code": 200,
            "success": True,
            "message": "ok",
            "data": {
                "token": "abc-token",
                "uid": 12345,
                "userId": "user-1",
                "userInfo": {"nickname": "bot_test"},
            },
        })
        res = verify_otp_and_login_detailed("512345678", "966", "123456", "bot_test")
        self.assertTrue(res["success"])
        self.assertIsNotNone(res["account"])
        self.assertEqual(res["account"]["token"], "abc-token")


if __name__ == "__main__":
    unittest.main()
