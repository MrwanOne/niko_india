"""
src/infrastructure/client/tcp_warmup.py
إدارة تدفئة اتصالات TCP/TLS المسبقة (Phase 3 — P3-3).
يبقي مقابس الشبكة ومصافحات TLS حية ومجهزة (Warm Keep-Alive) قبل موعد فتح الحقيبة،
لتفادي تأخير الاتصال البارد (Cold Handshake) واختصار 200-500ms في بداية سباق الاقتناص.
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, Optional

from config.settings import get
from src.infrastructure.client.base_client import AsyncNikoClient
from src.utils.logger import logger
from src.utils.timing import PrecisionTimer


class TCPWarmupManager:
    """
    مدير تدفئة اتصالات الشبكة:
    - يرسل طلباً خفيفاً وغير اقتحامي (مثل فحص الرصيد get_balance) لتجهيز مقبس TCP ومصافحة TLS.
    - يسجل زمن الاستجابة (RTT) تلقائياً في PrecisionTimer لرفع دقة التوقيت.
    - يتفادى إرسال طلبات متكررة إذا كان الاتصال قد دُفّئ مؤخراً (خلال max_idle_warm_s).
    - يدعم تدفئة كتيبة كاملة من البوتات بالتوازي دون تجميد حلقة الأحداث.
    """

    _instance: Optional["TCPWarmupManager"] = None

    def __init__(
        self,
        timer: Optional[PrecisionTimer] = None,
        max_idle_warm_s: float = 20.0,
    ) -> None:
        self.warmup_before_s = float(get("sniper.tcp_warmup_before_s", 3.0))
        self.max_idle_warm_s = max_idle_warm_s
        self._timer = timer or PrecisionTimer.get_default()
        self._last_warmup: dict[str, float] = {}  # bot_name -> timestamp
        self._lock = asyncio.Lock()

    @classmethod
    def get_default(cls) -> "TCPWarmupManager":
        """الحصول على كائن افتراضي مشترك."""
        if cls._instance is None:
            cls._instance = cls()
        return cls._instance

    # ── فحص حالة الاتصال ──────────────────────────────────────────────────────

    def is_warm(self, bot_name: str) -> bool:
        """
        التحقق مما إذا كان اتصال البوت ما زال دافئاً ونشطاً.
        يعيد True إذا دُفّئ خلال فترة max_idle_warm_s الأخيرة.
        """
        last_time = self._last_warmup.get(bot_name)
        if last_time is None:
            return False
        return (time.time() - last_time) <= self.max_idle_warm_s

    # ── تدفئة عميل واحد ───────────────────────────────────────────────────────

    async def warmup_client(self, client: AsyncNikoClient, force: bool = False) -> bool:
        """
        تدفئة اتصال عميل محدد.

        Args:
            client: عميل البوت غير المتزامن.
            force: إجبار التدفئة حتى لو كان دافئاً مسبقاً.

        Returns:
            True إذا نجحت التدفئة أو كان الاتصال دافئاً بالفعل.
        """
        bot_name = client.name
        if not force and self.is_warm(bot_name):
            logger.debug("TCPWarmup: الاتصال دافئ بالفعل — تم التخطي", bot=bot_name)
            return True

        start = time.perf_counter()
        try:
            # التأكد من فتح الجلسة
            if client._session is None:
                await client.open()

            # إرسال طلب رصيد خفيف وسريع لتجهيز مصافحة TLS وإبقاء المقبس في وضع ESTABLISHED
            resp = await client.get_balance()
            duration = time.perf_counter() - start

            if resp.ok():
                self._last_warmup[bot_name] = time.time()
                # تسجيل RTT تلقائياً في المؤقت لضبط التوقيت
                self._timer.record_rtt(duration)
                logger.debug(
                    "TCPWarmup: تم تدفئة الاتصال بنجاح",
                    bot=bot_name,
                    rtt_ms=round(duration * 1000, 2),
                )
                return True
            else:
                logger.warning(
                    "TCPWarmup: استجاب السيرفر برمز خطأ أثناء التدفئة",
                    bot=bot_name,
                    code=resp.code,
                )
                return False

        except Exception as e:
            logger.warning(
                "TCPWarmup: فشل تدفئة الاتصال",
                bot=bot_name,
                error=str(e),
            )
            return False

    # ── تدفئة كتيبة كاملة بالتوازي ────────────────────────────────────────────

    async def warmup_squad(
        self,
        squad: list[AsyncNikoClient],
        force: bool = False,
    ) -> dict[str, bool]:
        """
        تدفئة جميع حسابات الكتيبة بالتوازي عبر asyncio.gather.

        Args:
            squad: قائمة عملاء الكتيبة المخصصة للاقتناص.
            force: إجبار إعادة التدفئة للجميع.

        Returns:
            قاموس {bot_name: True/False} بنتائج كل حساب.
        """
        if not squad:
            return {}

        tasks = [self.warmup_client(client, force=force) for client in squad]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        status_dict: dict[str, bool] = {}
        for client, res in zip(squad, results):
            status_dict[client.name] = (res is True)

        success_count = sum(1 for v in status_dict.values() if v)
        logger.info(
            "TCPWarmup: اكتملت تدفئة الكتيبة",
            total=len(squad),
            successful=success_count,
        )
        return status_dict

    # ── الإدارة والتقارير ─────────────────────────────────────────────────────

    def reset(self, bot_name: Optional[str] = None) -> None:
        """إعادة تعيين حالة التدفئة لحساب معين أو لجميع الحسابات."""
        if bot_name:
            self._last_warmup.pop(bot_name, None)
        else:
            self._last_warmup.clear()

    def status_report(self) -> dict[str, Any]:
        """تقرير بحالة التدفئة الحالية لجميع الحسابات."""
        now = time.time()
        return {
            "warmup_before_s": self.warmup_before_s,
            "max_idle_warm_s": self.max_idle_warm_s,
            "active_warm_count": sum(1 for t in self._last_warmup.values() if (now - t) <= self.max_idle_warm_s),
            "tracked_bots": {
                name: {
                    "is_warm": (now - t) <= self.max_idle_warm_s,
                    "seconds_since_warm": round(now - t, 1),
                }
                for name, t in self._last_warmup.items()
            },
        }
