"""
tests/test_alerts.py — اختبارات نظام تنبيهات تيليجرام اللحظية (P4-5)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
التحقق من عمل TelegramAlertService، إدارة طابور الرسائل، والفلترة حسب الإعدادات.
"""

from __future__ import annotations

import asyncio
import pytest
from unittest.mock import AsyncMock, patch

from src.services.alerts import TelegramAlertService


class TestTelegramAlertService:
    """اختبارات خدمة تنبيهات تيليجرام."""

    def test_disabled_by_default_does_not_enqueue(self) -> None:
        """اختبار عدم وضع الرسائل في الطابور عند تعطيل الخدمة."""
        svc = TelegramAlertService(enabled=False)
        svc.notify_lucky_bag_win("bot1", "123", 500)
        assert svc._queue.empty()

    def test_filter_lucky_bag_below_min_coins(self) -> None:
        """اختبار تجاهل الصناديق الصغيرة التي تقل عن الحد الأدنى للكوينز."""
        svc = TelegramAlertService(bot_token="tok", chat_id="123", enabled=True)
        svc.min_coins = 100

        svc.notify_lucky_bag_win("bot1", "123", 40)
        assert svc._queue.empty()

        svc.notify_lucky_bag_win("bot1", "123", 250)
        assert svc._queue.qsize() == 1

    def test_rain_strike_notification(self) -> None:
        """اختبار تنبيه ضربة مطر الكوينز."""
        svc = TelegramAlertService(bot_token="tok", chat_id="123", enabled=True)
        svc.notify_rain_strike("room_888", 3500, 8)
        assert svc._queue.qsize() == 1
        msg = svc._queue.get_nowait()
        assert "ضربة مطر كوينز" in msg
        assert "3,500" in msg
        assert "room_888" in msg

    def test_token_refresh_notification(self) -> None:
        """اختبار تنبيه تجديد التوكن."""
        svc = TelegramAlertService(bot_token="tok", chat_id="123", enabled=True)
        svc.notify_token_refreshed("bot5", success=True)
        assert svc._queue.qsize() == 1
        msg = svc._queue.get_nowait()
        assert "تنبيه الجلسة والتوكن" in msg
        assert "bot5" in msg
        assert "تم التجديد بنجاح" in msg

    def test_account_isolated_notification(self) -> None:
        """اختبار تنبيه عزل الحساب المتعطل."""
        svc = TelegramAlertService(bot_token="tok", chat_id="123", enabled=True)
        svc.notify_account_isolated("bot9", reason="Invalid JWT Token")
        assert svc._queue.qsize() == 1
        msg = svc._queue.get_nowait()
        assert "عزل حساب" in msg
        assert "bot9" in msg
        assert "Invalid JWT Token" in msg

    @pytest.mark.anyio
    async def test_queue_worker_delivers_messages(self) -> None:
        """اختبار أن مهمة الخلفية تسحب الرسائل وتستدعي _send_http."""
        svc = TelegramAlertService(bot_token="tok", chat_id="123", enabled=True)
        svc.rate_limit_delay = 0.01

        sent_payloads: list[dict] = []

        async def fake_send_http(url: str, payload: dict) -> bool:
            sent_payloads.append(payload)
            return True

        with patch.object(svc, "_send_http", side_effect=fake_send_http):
            await svc.start()
            svc.send_message_nowait("Test Msg 1")
            svc.send_message_nowait("Test Msg 2")

            # انتظار إفراغ الطابور
            for _ in range(20):
                if len(sent_payloads) == 2:
                    break
                await asyncio.sleep(0.02)

            assert len(sent_payloads) == 2
            assert sent_payloads[0]["text"] == "Test Msg 1"
            assert sent_payloads[1]["text"] == "Test Msg 2"

            await svc.stop()
