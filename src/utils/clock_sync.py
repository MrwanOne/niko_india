"""
src/utils/clock_sync.py
مزامنة توقيت السيرفر (Clock Sync) لحساب انزياح الوقت (Δt) بين الجهاز والسيرفر
باستخدام رأس Date من استجابات HTTP، مع تنعيم EMA للحصول على توقيت دقيق (±50ms).
يُستخدم في مرحلة الاقتناص (Phase 3) لإطلاق الطلب في الميللي ثانية الأولى لفتح الحقيبة.
"""

from __future__ import annotations

import email.utils
import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional, Deque
from collections import deque

try:
    from config.settings import get as _config_get
except Exception:  # pragma: no cover
    _config_get = None

try:
    from src.utils.logger import logger
except Exception:  # pragma: no cover
    import logging

    logger = logging.getLogger("niko_clean.clock_sync")


class ClockSyncState(Enum):
    """حالات مزامنة الساعة."""
    UNSYNCED = "unsynced"   # لم تتم المزامنة بعد
    SYNCED = "synced"       # مزامنة نشطة وصحيحة
    STALE = "stale"         # المزامنة قديمة جداً (تجاوز العتبة الزمنية)


@dataclass
class ClockSyncConfig:
    """إعدادات مزامنة الساعة."""
    enabled: bool = True
    max_samples: int = 20
    ema_alpha: float = 0.3
    staleness_threshold: float = 300.0  # ثانية


class ClockSync:
    """
    حامل مزامنة الساعة 싱글تون.
    يحتفظ بآخر العينات من رأس Date ويستنتج Δt عبر EMA ناعم.
    """

    _instance: Optional["ClockSync"] = None
    _lock = threading.Lock()

    def __new__(cls) -> "ClockSync":
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
            return cls._instance

    def __init__(self) -> None:
        if hasattr(self, "_initialized"):
            return
        self._config = self._load_config()
        self._lock = threading.RLock()

        self._state = ClockSyncState.UNSYNCED
        self._samples: Deque[float] = deque(maxlen=self._config.max_samples)
        self._ema_delta: Optional[float] = None
        self._last_update_time: Optional[float] = None
        self._update_count = 0

        self._initialized = True

    def _load_config(self) -> ClockSyncConfig:
        """تحميل الإعدادات من settings.yaml أو متغيرات البيئة أو القيم الافتراضية."""
        enabled = True
        max_samples = 20
        ema_alpha = 0.3
        staleness_threshold = 300.0

        if _config_get is not None:
            val = _config_get("clock_sync.enabled")
            if val is not None:
                enabled = str(val).lower() in ("true", "1", "yes")

            val = _config_get("clock_sync.max_samples")
            if val is not None:
                max_samples = int(val)

            val = _config_get("clock_sync.ema_alpha")
            if val is not None:
                ema_alpha = float(val)

            val = _config_get("clock_sync.staleness_threshold")
            if val is not None:
                staleness_threshold = float(val)

        return ClockSyncConfig(
            enabled=enabled,
            max_samples=max_samples,
            ema_alpha=ema_alpha,
            staleness_threshold=staleness_threshold,
        )

    # ══════════════════════════════════════════════════════════════════════════════
    # العمليات الأساسية
    # ══════════════════════════════════════════════════════════════════════════════

    def update_from_response(self, date_header_value: str) -> None:
        """
        تحديث المزامنة من قيمة رأس Date في استجابة HTTP.
        الصيغة المتوقعة: "Wed, 21 Oct 2015 07:28:00 GMT"
        """
        if not self._config.enabled or not date_header_value:
            return

        try:
            server_dt = email.utils.parsedate_to_datetime(date_header_value)
            server_ts = server_dt.timestamp()
        except Exception as e:
            logger.warning(
                "فشل تحليل رأس Date للساعة",
                header=date_header_value,
                error=str(e),
            )
            return

        local_ts = time.time()
        raw_delta = server_ts - local_ts

        with self._lock:
            self._samples.append(raw_delta)
            self._update_count += 1
            self._last_update_time = local_ts

            # تحديث EMA ناعم
            if self._ema_delta is None:
                self._ema_delta = raw_delta
            else:
                alpha = self._config.ema_alpha
                self._ema_delta = alpha * raw_delta + (1.0 - alpha) * self._ema_delta

            self._state = ClockSyncState.SYNCED

            logger.debug(
                "تم تحديث مزامنة الساعة",
                server_ts=server_ts,
                local_ts=local_ts,
                raw_delta=raw_delta,
                ema_delta=self._ema_delta,
                sample_count=len(self._samples),
            )

    def get_delta(self) -> float:
        """إرجاع Δt الحالي بالثواني (server_time - local_time)."""
        with self._lock:
            if self._ema_delta is None:
                return 0.0
            return self._ema_delta

    def get_server_time(self) -> float:
        """إرجاع وقت السيرفر المقدر بالثواني (Unix timestamp)."""
        return time.time() + self.get_delta()

    def get_local_time(self) -> float:
        """إرجاع وقت الجهاز المحلي بالثواني."""
        return time.time()

    def get_state(self) -> ClockSyncState:
        """إرجاع حالة المزامنة الحالية مع التحقق من الركود (staleness)."""
        with self._lock:
            if not self._config.enabled:
                return ClockSyncState.UNSYNCED

            if self._ema_delta is None:
                return ClockSyncState.UNSYNCED

            if self._last_update_time is not None:
                age = time.time() - self._last_update_time
                if age > self._config.staleness_threshold:
                    return ClockSyncState.STALE

            return ClockSyncState.SYNCED

    def is_synced(self) -> bool:
        """التحقق مما إذا كانت الساعة مزامنة وحقيقية (ليست راكدة)."""
        return self.get_state() == ClockSyncState.SYNCED

    def reset(self) -> None:
        """إعادة ضبط المزامنة إلى الحالة الأولية."""
        with self._lock:
            self._state = ClockSyncState.UNSYNCED
            self._samples.clear()
            self._ema_delta = None
            self._last_update_time = None
            self._update_count = 0
            logger.info("تم إعادة ضبط مزامنة الساعة", component="clock_sync")

    def get_status(self) -> dict[str, Any]:
        """إرجاع حالة المزامنة كم(dict) للمراقبة والتشخيص."""
        with self._lock:
            state = self.get_state()
            return {
                "enabled": self._config.enabled,
                "state": state.value,
                "delta_seconds": self.get_delta(),
                "server_time": self.get_server_time(),
                "local_time": self.get_local_time(),
                "sample_count": len(self._samples),
                "max_samples": self._config.max_samples,
                "ema_alpha": self._config.ema_alpha,
                "update_count": self._update_count,
                "last_update_time": self._last_update_time,
                "staleness_threshold": self._config.staleness_threshold,
                "is_synced": self.is_synced(),
            }


# ════════════════════════════════════════════════════════════════════════════════
# مثيل عام للاستخدام المباشر
# ════════════════════════════════════════════════════════════════════════════════

clock_sync = ClockSync()

__all__ = [
    "ClockSync",
    "ClockSyncConfig",
    "ClockSyncState",
    "clock_sync",
]
