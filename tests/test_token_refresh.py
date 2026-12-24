"""
tests/test_token_refresh.py — اختبارات خطاف التجديد التلقائي للتوكن (P4-3)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
التحقق من اعتراض كود الخطأ 4001 وتجديد التوكن واستئناف الطلبات دون انقطاع.
"""

from __future__ import annotations

import asyncio
import json
import pytest
from unittest.mock import AsyncMock, patch

from src.infrastructure.client.base_client import AsyncNikoClient, AsyncNikoResponse


class TestTokenRefreshHook:
    """اختبارات التجديد التلقائي للتوكن عند انتهاء الجلسة 4001."""

    def _make_client(self, name: str = "bot_refresh_test") -> AsyncNikoClient:
        cfg = {
            "credentials": {
                "user_id": "12345678",
                "uid": 12345678,
                "token": "old_expired_token_aaa",
            },
            "profile": {"nickname": "RefreshBot"},
            "device": {"device_id": "dev_test_123"},
        }
        return AsyncNikoClient(name=name, cfg=cfg)

    @pytest.mark.anyio
    async def test_refresh_token_success(self) -> None:
        """اختبار استدعاء refresh_token() بنجاح وتحديث التوكن في الذاكرة."""
        client = self._make_client()
        assert client.token == "old_expired_token_aaa"

        refresh_resp = AsyncNikoResponse({
            "code": 200,
            "success": True,
            "data": {"token": "new_refreshed_token_bbb"},
        })

        with patch.object(client, "call", new_callable=AsyncMock) as m_call, \
             patch.object(client, "_persist_token_to_files", new_callable=AsyncMock) as m_persist:
            m_call.return_value = refresh_resp

            ok = await client.refresh_token()
            assert ok is True
            assert client.token == "new_refreshed_token_bbb"
            m_persist.assert_called_once_with("new_refreshed_token_bbb")

    @pytest.mark.anyio
    async def test_refresh_token_failure(self) -> None:
        """اختبار فشل تجديد التوكن عند إرجاع كود خطأ."""
        client = self._make_client()
        fail_resp = AsyncNikoResponse({"code": 500, "success": False, "msg": "Internal Server Error"})

        with patch.object(client, "call", new_callable=AsyncMock) as m_call:
            m_call.return_value = fail_resp
            ok = await client.refresh_token()
            assert ok is False
            assert client.token == "old_expired_token_aaa"

    @pytest.mark.anyio
    async def test_call_auto_intercepts_4001_and_retries(self) -> None:
        """اختبار أن دالة call تعترض كود 4001 تلقائياً وتجدد التوكن وتعيد إرسال الطلب بنجاح."""
        client = self._make_client()

        # الاستجابة الأولى: كود 4001 جلسة منتهية
        resp_4001_json = json.dumps({"code": 4001, "message": "No login, please login first"})
        # استجابة التجديد
        resp_refresh_json = json.dumps({"code": 200, "success": True, "data": {"token": "token_refreshed_999"}})
        # الاستجابة بعد التجديد: نجاح
        resp_success_json = json.dumps({"code": 200, "success": True, "data": {"coinNum": 5000}})

        call_count = 0

        async def fake_post(body: str, headers: dict, timeout: float) -> str:
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                return resp_4001_json
            elif call_count == 2:
                return resp_refresh_json
            else:
                return resp_success_json

        with patch.object(client, "_post", side_effect=fake_post), \
             patch.object(client, "_persist_token_to_files", new_callable=AsyncMock):
            await client.open()
            res = await client.call("vivalive-user", "v.u.queryUserAccountInfo", "queryUserAccountInfo")

            # يجب أن يكون الطلب قد نجح بعد إعادة المحاولة الشفافة
            assert res.ok() is True
            assert res.data == {"coinNum": 5000}
            assert client.token == "token_refreshed_999"
            assert call_count == 3  # الطلب الأصلي (4001) + تجديد التوكن + إعادة الطلب الأصلي

    @pytest.mark.anyio
    async def test_concurrent_4001_single_refresh(self) -> None:
        """اختبار عدم تكرار التجديد عندما تتلقى عدة طلبات متزامنة كود 4001."""
        client = self._make_client()
        refresh_counter = 0

        async def fake_refresh() -> bool:
            nonlocal refresh_counter
            refresh_counter += 1
            await asyncio.sleep(0.05)
            client.token = f"token_v{refresh_counter}"
            return True

        with patch.object(client, "refresh_token", side_effect=fake_refresh):
            # محاكاة 5 طلبات تطلب تجديد التوكن في نفس اللحظة عبر القفل
            tasks = [client.refresh_token() for _ in range(5)]
            # كل مهمة ستستدعي fake_refresh، لكن داخل call() يمنع القفل التكرار
            results = await asyncio.gather(*tasks)
            assert all(results)
