"""
src/utils/circuit_breaker.py
تنفيذ نمط قاطع الدائرة (Circuit Breaker Pattern) لحماية استدعاءات API
من التعطل المتكرر ومنع تحميل الخادم عند حدوث أخطاء متتالية.

الحالات:
  - CLOSED:   الحالة الطبيعية، الطلبات تمر بشكل طبيعي.
  - OPEN:     القاطع مفتوح، الطلبات تُرفض فوراً بدون تنفيذ.
  - HALF_OPEN: حالة تجريبية، يُسمح بعدد محدود من الطلبات لاختبار التعافي.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass, field
from enum import Enum
from functools import wraps
from typing import Any, Callable, Optional

try:
    from config.settings import get as _config_get
except Exception:  # pragma: no cover
    _config_get = None

try:
    from src.utils.logger import logger
except Exception:  # pragma: no cover - fallback إذا لم يتم إعداد المسار
    import logging

    logger = logging.getLogger("niko_clean.circuit_breaker")


class CircuitState(Enum):
    """حالات قاطع الدائرة."""
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


@dataclass
class CircuitBreakerConfig:
    """إعدادات قاطع الدائرة."""
    failure_threshold: int = 5          # عدد الأخطاء المتتالية قبل الفتح
    recovery_timeout: float = 60.0      # ثانية الانتظار في حالة OPEN قبل التجريب
    half_open_max_calls: int = 1        # عدد الطلبات المسموحة في حالة HALF_OPEN


class CircuitBreaker:
    """
    قاطع الدائرةシングلتون لكل اسم (service name).
    يتبع состоянию واحدة لكل مثيل ويمنع استدعاءات الدالة عند التعطل المتكرر.
    """

    _instances: dict[str, "CircuitBreaker"] = {}
    _lock = threading.Lock()

    def __new__(cls, name: str = "default", *args, **kwargs) -> "CircuitBreaker":
        with cls._lock:
            if name not in cls._instances:
                cls._instances[name] = super().__new__(cls)
            return cls._instances[name]

    def __init__(
        self,
        name: str = "default",
        failure_threshold: Optional[int] = None,
        recovery_timeout: Optional[float] = None,
        half_open_max_calls: Optional[int] = None,
    ) -> None:
        # تجنب إعادة التهيئة إذا كان المثيل موجوداً بالفعل (سينجليتون)
        if hasattr(self, "_initialized"):
            return

        self.name = name
        self._config = self._load_config(
            failure_threshold, recovery_timeout, half_open_max_calls
        )

        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._last_failure_time: Optional[float] = None
        self._half_open_calls = 0
        self._lock = threading.RLock()

        self._initialized = True

    def _load_config(
        self,
        failure_threshold: Optional[int],
        recovery_timeout: Optional[float],
        half_open_max_calls: Optional[int],
    ) -> CircuitBreakerConfig:
        """تحميل الإعدادات من المعاملات أو الإعدادات الخارجية أو القيم الافتراضية."""
        if failure_threshold is None and _config_get is not None:
            val = _config_get("circuit_breaker.failure_threshold")
            if val is not None:
                failure_threshold = int(val)

        if recovery_timeout is None and _config_get is not None:
            val = _config_get("circuit_breaker.recovery_timeout")
            if val is not None:
                recovery_timeout = float(val)

        if half_open_max_calls is None and _config_get is not None:
            val = _config_get("circuit_breaker.half_open_max_calls")
            if val is not None:
                half_open_max_calls = int(val)

        return CircuitBreakerConfig(
            failure_threshold=failure_threshold or 5,
            recovery_timeout=recovery_timeout or 60.0,
            half_open_max_calls=half_open_max_calls or 1,
        )

    # ══════════════════════════════════════════════════════════════════════════════
    # حالة القاطع والعمليات الأساسية
    # ══════════════════════════════════════════════════════════════════════════════

    @property
    def state(self) -> CircuitState:
        with self._lock:
            self._evaluate_state()
            return self._state

    @property
    def is_closed(self) -> bool:
        return self.state == CircuitState.CLOSED

    @property
    def is_open(self) -> bool:
        return self.state == CircuitState.OPEN

    @property
    def is_half_open(self) -> bool:
        return self.state == CircuitState.HALF_OPEN

    def _evaluate_state(self) -> None:
        """تقييم الحالة الحالية بناءً على الوقت وعدد الفشلات."""
        now = time.monotonic()

        if self._state == CircuitState.OPEN:
            if (
                self._last_failure_time is not None
                and now - self._last_failure_time >= self._config.recovery_timeout
            ):
                self._transition_to(CircuitState.HALF_OPEN)
                self._half_open_calls = 0
                logger.info(
                    "قاطع الدائرة انتقل إلى حالة نصف مفتوحة (HALF_OPEN)",
                    breaker=self.name,
                )

    def _transition_to(self, new_state: CircuitState) -> None:
        """الانتقال إلى حالة جديدة وتسجيل الحدث."""
        old_state = self._state
        self._state = new_state

        if new_state == CircuitState.CLOSED:
            self._failure_count = 0
            self._half_open_calls = 0
        elif new_state == CircuitState.OPEN:
            self._last_failure_time = time.monotonic()
        elif new_state == CircuitState.HALF_OPEN:
            self._half_open_calls = 0

        logger.warning(
            "قاطع الدائرة تغير الحالة",
            breaker=self.name,
            from_state=old_state.value,
            to_state=new_state.value,
        )

    def record_success(self) -> None:
        """تسجيل عملية ناجحة."""
        with self._lock:
            if self._state == CircuitState.HALF_OPEN:
                self._half_open_calls += 1
                if self._half_open_calls >= self._config.half_open_max_calls:
                    self._transition_to(CircuitState.CLOSED)
                    logger.info(
                        "قاطع الدائرة أغلق بعد استجابة ناجحة في وضع النصف مفتوح",
                        breaker=self.name,
                    )
            elif self._state == CircuitState.CLOSED:
                self._failure_count = 0

    def record_failure(self) -> None:
        """تسجيل عملية فاشلة."""
        with self._lock:
            self._failure_count += 1
            self._last_failure_time = time.monotonic()

            if self._state == CircuitState.HALF_OPEN:
                self._transition_to(CircuitState.OPEN)
                logger.warning(
                    "قاطع الدائرة فتح بعد فشل في وضع النصف مفتوح",
                    breaker=self.name,
                )
            elif self._state == CircuitState.CLOSED:
                if self._failure_count >= self._config.failure_threshold:
                    self._transition_to(CircuitState.OPEN)
                    logger.warning(
                        "قاطع الدائرة فتح بعد تجاوز عتبة الفشل",
                        breaker=self.name,
                        failure_count=self._failure_count,
                        threshold=self._config.failure_threshold,
                    )

    def can_execute(self) -> bool:
        """تحديد ما إذا كان يمكن تنفيذ الطلب في الحالة الحالية."""
        with self._lock:
            self._evaluate_state()

            if self._state == CircuitState.CLOSED:
                return True

            if self._state == CircuitState.OPEN:
                return False

            # HALF_OPEN: السماح بعدد محدود من الطلبات
            if self._state == CircuitState.HALF_OPEN:
                return self._half_open_calls < self._config.half_open_max_calls

            return False

    def reset(self) -> None:
        """إعادة ضبط القاطع إلى الحالة الأولية يدوياً."""
        with self._lock:
            self._transition_to(CircuitState.CLOSED)
            self._failure_count = 0
            self._last_failure_time = None
            self._half_open_calls = 0
            logger.info("تم إعادة ضبط قاطع الدائرة يدوياً", breaker=self.name)

    def get_status(self) -> dict[str, Any]:
        """إرجاع حالة القاطع كم(dict) للمراقبة والتشخيص."""
        with self._lock:
            self._evaluate_state()
            return {
                "name": self.name,
                "state": self._state.value,
                "failure_count": self._failure_count,
                "failure_threshold": self._config.failure_threshold,
                "recovery_timeout": self._config.recovery_timeout,
                "last_failure_time": self._last_failure_time,
                "half_open_calls": self._half_open_calls,
                "half_open_max_calls": self._config.half_open_max_calls,
                "can_execute": self.can_execute(),
            }

    # ══════════════════════════════════════════════════════════════════════════════
    # واجهات الاستدعاء (context manager و decorator)
    # ══════════════════════════════════════════════════════════════════════════════

    class _CallResult:
        """حاوية لنتيجة الاستدعاء للسماح بالتعديل داخل context manager."""
        def __init__(self) -> None:
            self.value: Any = None
            self.exc: Optional[BaseException] = None

    def __call__(self, func: Callable) -> Callable:
        """الاستخدام كزخرفة (decorator) على الدالة."""
        @wraps(func)
        def wrapper(*args, **kwargs):
            return self.call(func, *args, **kwargs)
        return wrapper

    def call(self, func: Callable, *args, **kwargs) -> Any:
        """تنفيذ دالة عبر قاطع الدائرة مع حماية تلقائية."""
        if not self.can_execute():
            raise CircuitBreakerOpenError(
                f"قاطع الدائرة '{self.name}' في حالة {self.state.value} "
                f"— الطلب مرفوض"
            )

        try:
            result = func(*args, **kwargs)
            self.record_success()
            return result
        except Exception as exc:
            self.record_failure()
            raise

    def context(self) -> "_CircuitBreakerContext":
        """إرجاع سياق للاستخدام مع عبارة with."""
        return _CircuitBreakerContext(self)


class CircuitBreakerOpenError(Exception):
    """يُرفع عندما يكون القاطع في حالة OPEN ويُرفض الطلب."""
    pass


class _CircuitBreakerContext:
    """سياق قاطع الدائرة لاستخدامه مع عبارة with."""

    def __init__(self, breaker: CircuitBreaker) -> None:
        self._breaker = breaker
        self._result = breaker._CallResult()

    def __enter__(self) -> "_CircuitBreakerContext":
        if not self._breaker.can_execute():
            raise CircuitBreakerOpenError(
                f"قاطع الدائرة '{self._breaker.name}' في حالة {self._breaker.state.value} "
                f"— الطلب مرفوض"
            )
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> bool:
        if exc_val is not None:
            self._breaker.record_failure()
            return False  # عدم قمع الاستثناء
        self._breaker.record_success()
        return True


# ════════════════════════════════════════════════════════════════════════════════
# مثيلات جاهزة للاستخدام مباشرة
# ════════════════════════════════════════════════════════════════════════════════

def get_breaker(name: str = "default") -> CircuitBreaker:
    """إرجاع مثيل قاطع الدائرة باسم معين (سينجليتون لكل اسم)."""
    return CircuitBreaker(name)


# مثيل افتراضي للاستخدام العام
default_breaker = CircuitBreaker("default")

__all__ = [
    "CircuitBreaker",
    "CircuitBreakerConfig",
    "CircuitState",
    "CircuitBreakerOpenError",
    "get_breaker",
    "default_breaker",
]
