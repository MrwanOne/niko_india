"""
src/services/alerts.py — خدمة تنبيهات تيليجرام اللحظية (P4-5)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
نظام إشعارات غير متزامن يرسل تنبيهات فورية إلى قناة أو محادثة تيليجرام
عند تحقيق أرباح كبرى، اختتام مطر الكوينز، تجديد التوكنات، أو عزل الحسابات.

الميزات:
  • طابور غير متزامن (asyncio.Queue) لمنع تجاوز حدود Telegram Rate Limit (429).
  • تنسيق HTML جذاب وسهل القراءة.
  • دعم تفعيل/تعطيل كامل من config/settings.yaml بدون أي تكلفة إضافية عند التعطيل.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

from __future__ import annotations

import asyncio
import json
import time
from typing import Any, Optional

from config.settings import get
from src.utils.logger import logger


class TelegramAlertService:
    """خدمة إرسال التنبيهات الفورية عبر بوت تيليجرام."""

    _default_instance: Optional["TelegramAlertService"] = None

    def __init__(
        self,
        bot_token: Optional[str] = None,
        chat_id: Optional[str] = None,
        enabled: Optional[bool] = None,
    ) -> None:
        self.enabled = bool(enabled if enabled is not None else get("telegram.enabled", False))
        self.bot_token = bot_token or get("telegram.bot_token", "")
        self.chat_id = chat_id or get("telegram.chat_id", "")
        self.min_coins = int(get("telegram.min_lucky_bag_coins", 50))
        self.notify_on_rain = bool(get("telegram.notify_on_rain", True))
        self.notify_on_token = bool(get("telegram.notify_on_token_error", True))
        self.rate_limit_delay = float(get("telegram.rate_limit_delay_s", 0.08))

        self._queue: asyncio.Queue[str] = asyncio.Queue(maxsize=500)
        self._worker_task: Optional[asyncio.Task[None]] = None
        self._running = False

    @classmethod
    def get_default(cls) -> "TelegramAlertService":
        """الحصول على المثيل الافتراضي المشترك للخدمة."""
        if cls._default_instance is None:
            cls._default_instance = cls()
        return cls._default_instance

    async def start(self) -> None:
        """بدء مهمة إرسال التنبيهات من الطابور في الخلفية."""
        if not self.enabled or not self.bot_token or not self.chat_id:
            logger.debug("TelegramAlertService: التنبيهات معطلة أو التوكن/المحادثة غير محددة")
            return

        if self._running:
            return

        self._running = True
        self._worker_task = asyncio.create_task(self._queue_worker(), name="telegram-alert-worker")
        logger.info("TelegramAlertService: انطلقت خدمة تنبيهات تيليجرام في الخلفية 📱")

    async def stop(self) -> None:
        """إيقاف الخدمة وتفريغ الطابور بأمان."""
        self._running = False
        if self._worker_task and not self._worker_task.done():
            self._worker_task.cancel()
            try:
                await self._worker_task
            except asyncio.CancelledError:
                pass
            self._worker_task = None

    def send_message_nowait(self, html_text: str) -> None:
        """إدراج رسالة في طابور الإرسال دون انتظار."""
        if not self.enabled or not self.bot_token or not self.chat_id:
            return

        try:
            self._queue.put_nowait(html_text)
        except asyncio.QueueFull:
            logger.warning("TelegramAlertService: طابور الرسائل ممتلئ، تم تخطي رسالة")

    async def _queue_worker(self) -> None:
        """حلقة استهلاك الرسائل من الطابور وإرسالها إلى Telegram API."""
        api_url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"

        while self._running:
            try:
                text = await self._queue.get()
                payload = {
                    "chat_id": self.chat_id,
                    "text": text,
                    "parse_mode": "HTML",
                    "disable_web_page_preview": True,
                }
                await self._send_http(api_url, payload)
                self._queue.task_done()
                await asyncio.sleep(self.rate_limit_delay)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.debug("TelegramAlertService: خطأ في حلقة الطابور", error=str(e))
                await asyncio.sleep(1.0)

    async def _send_http(self, url: str, payload: dict[str, Any]) -> bool:
        """إرسال طلب HTTP POST إلى Telegram."""
        try:
            import httpx
            async with httpx.AsyncClient(timeout=8.0) as client:
                r = await client.post(url, json=payload)
                return r.status_code == 200
        except Exception:
            try:
                import urllib.request
                data = json.dumps(payload).encode("utf-8")
                req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
                loop = asyncio.get_running_loop()
                await loop.run_in_executor(None, urllib.request.urlopen, req)
                return True
            except Exception as e:
                logger.debug("TelegramAlertService: تعذر إرسال التنبيه", error=str(e))
                return False

    # ── قوالب الإشعارات المجهزة ──────────────────────────────────────────────

    def notify_lucky_bag_win(
        self, bot_name: str, room_id: str, coins: int, response_ms: float = 0.0
    ) -> None:
        """إرسال تنبيه فوز بصندوق حظ (إذا كانت القيمة أعلى من الحد الأدنى)."""
        if coins < self.min_coins:
            return

        msg = (
            f"🎯 <b>اقتناص حقيبة حظ كبرى!</b>\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"🤖 <b>البوت:</b> <code>{bot_name}</code>\n"
            f"📍 <b>الغرفة:</b> <code>{room_id}</code>\n"
            f"💰 <b>الغنيمة:</b> <b>+{coins:,} Coins</b> 🪙\n"
            f"⚡ <b>سرعة الاستجابة:</b> {response_ms:.1f}ms\n"
            f"⏰ <b>الوقت:</b> {time.strftime('%H:%M:%S')}"
        )
        self.send_message_nowait(msg)

    def notify_rain_strike(
        self, room_id: str, total_coins: int, bot_count: int
    ) -> None:
        """إرسال تنبيه بنتائج مطر الكوينز الصاعق."""
        if not self.notify_on_rain:
            return

        msg = (
            f"🌧️ <b>ضربة مطر كوينز ناجحة!</b>\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"📍 <b>الغرفة:</b> <code>{room_id}</code>\n"
            f"💰 <b>إجمالي الصيد:</b> <b>+{total_coins:,} Coins</b> 🪙\n"
            f"👥 <b>الكتائب المشاركة:</b> {bot_count} حسابات\n"
            f"⏰ <b>الوقت:</b> {time.strftime('%H:%M:%S')}"
        )
        self.send_message_nowait(msg)

    def notify_token_refreshed(self, bot_name: str, success: bool, reason: str = "") -> None:
        """إرسال تنبيه بتجديد توكن الحساب."""
        if not self.notify_on_token:
            return

        status = "✅ <b>تم التجديد بنجاح!</b>" if success else "❌ <b>فشل التجديد!</b>"
        msg = (
            f"🔄 <b>تنبيه الجلسة والتوكن (4001)</b>\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"🤖 <b>البوت:</b> <code>{bot_name}</code>\n"
            f"الحالة: {status}\n"
            f"التفاصيل: {reason or 'تحديث تلقائي عبر v.u.refreshToken'}\n"
            f"⏰ <b>الوقت:</b> {time.strftime('%H:%M:%S')}"
        )
        self.send_message_nowait(msg)

    def notify_account_isolated(self, bot_name: str, reason: str) -> None:
        """إرسال تنبيه عزل حساب متعطل أو منتهي الصلاحية."""
        if not self.notify_on_token:
            return

        msg = (
            f"🚨 <b>تحذير أمني: عزل حساب!</b>\n"
            f"━━━━━━━━━━━━━━━━━━\n"
            f"🤖 <b>البوت:</b> <code>{bot_name}</code>\n"
            f"⚠️ <b>السبب:</b> {reason}\n"
            f"🛡️ <b>الإجراء:</b> تم استبعاد البوت لحماية الأسطول.\n"
            f"⏰ <b>الوقت:</b> {time.strftime('%H:%M:%S')}"
        )
        self.send_message_nowait(msg)
