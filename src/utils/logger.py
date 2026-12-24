"""
src/utils/logger.py
نظام تسجيل موحد (Structured Logging) يحل محل print في جميع وحدات المشروع.
يدعم 출력 إلى وحدة التحكم وملف السجلات مع تدوير تلقائي.
"""

from __future__ import annotations

import json
import logging
import logging.handlers
import os
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

# محاولة استيراد الإعدادات الخارجية
try:
    from config.settings import get as _config_get
except Exception:  # pragma: no cover
    _config_get = None


def _resolve_log_path() -> str:
    """تحديد مسار ملف السجل من الإعدادات أو متغير البيئة أو القيمة الافتراضية."""
    if _config_get is not None:
        path = _config_get("logging.file", None)
        if path:
            return str(path)

    env_path = os.environ.get("NIKO_LOGGING__FILE")
    if env_path:
        return env_path

    return os.environ.get("NIKO_LOG_FILE", "logs/niko_clean.log")


def _resolve_log_level() -> int:
    """تحديد مستوى السجل من الإعدادات أو متغير البيئة أو القيمة الافتراضية (INFO)."""
    level_name = "INFO"
    if _config_get is not None:
        val = _config_get("logging.level", None)
        if val:
            level_name = str(val)
    env_val = os.environ.get("NIKO_LOGGING__LEVEL")
    if env_val:
        level_name = env_val
    return getattr(logging, level_name.upper(), logging.INFO)


class JsonFormatter(logging.Formatter):
    """منسق سجلات بصيغة JSON منظمة."""

    def format(self, record: logging.LogRecord) -> str:
        log_entry: dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }

        # إضافة الاستثناء إن وجد
        if record.exc_info:
            log_entry["exception"] = self.formatException(record.exc_info)

        # إضافة الحقول الإضافية المارة عبر extra=
        for key, value in record.__dict__.items():
            if key not in {
                "name", "msg", "args", "levelname", "levelno", "pathname",
                "filename", "module", "exc_info", "exc_text", "stack_info",
                "lineno", "funcName", "created", "msecs", "relativeCreated",
                "thread", "threadName", "processName", "process", "getMessage",
            }:
                log_entry[key] = value

        return json.dumps(log_entry, ensure_ascii=False)


class Logger:
    """
    حاملعدادات التسجيل 싱글تون.
    يوفر دوال logging موحدة تُستخدم في جميع أنحاء المشروع.
    """

    _instance: Optional["Logger"] = None
    _logger: Optional[logging.Logger] = None
    _initialized: bool = False

    def __new__(cls) -> "Logger":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self) -> None:
        if self._initialized:
            return
        self._setup()
        self._initialized = True

    def _setup(self) -> None:
        log_path = _resolve_log_path()
        log_level = _resolve_log_level()

        # التأكد من وجود مجلد السجلات
        log_dir = Path(log_path).parent
        if str(log_dir) and not log_dir.exists():
            log_dir.mkdir(parents=True, exist_ok=True)

        self._logger = logging.getLogger("niko_clean")
        self._logger.setLevel(log_level)
        self._logger.propagate = False  # منع التكرار مع الجذر

        # إزالة المعالجات القديمة إن وجدت (لإعادة الضبط الآمنة)
        self._logger.handlers.clear()

        # معالج وحدة التحكم (Console) — بصيغة مقروءة للبشر في التطوير
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(log_level)
        console_formatter = logging.Formatter(
            "%(asctime)s [%(levelname)s] %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        console_handler.setFormatter(console_formatter)
        self._logger.addHandler(console_handler)

        # معالج الملف (File) — بصيغة JSON منظمة مع تدوير تلقائي
        try:
            file_handler = logging.handlers.RotatingFileHandler(
                log_path,
                maxBytes=10 * 1024 * 1024,  # 10 ميجابايت لكل ملف
                backupCount=5,                # الاحتفاظ بآخر 5 ملفات
                encoding="utf-8",
            )
            file_handler.setLevel(log_level)
            file_handler.setFormatter(JsonFormatter())
            self._logger.addHandler(file_handler)
        except Exception:
            # إذا فشل إنشاء الملف، نستمر مع وحدة التحكم فقط
            pass

    def debug(self, message: str, **kwargs: Any) -> None:
        self._logger.debug(message, extra=self._filter_extra(kwargs))

    def info(self, message: str, **kwargs: Any) -> None:
        self._logger.info(message, extra=self._filter_extra(kwargs))

    def warning(self, message: str, **kwargs: Any) -> None:
        self._logger.warning(message, extra=self._filter_extra(kwargs))

    def error(self, message: str, **kwargs: Any) -> None:
        self._logger.error(message, extra=self._filter_extra(kwargs))

    def critical(self, message: str, **kwargs: Any) -> None:
        self._logger.critical(message, extra=self._filter_extra(kwargs))

    def exception(self, message: str, **kwargs: Any) -> None:
        """تسجيل خطأ مع تتبع الاستثناء (يُستخدم داخل except blocks)."""
        self._logger.exception(message, extra=self._filter_extra(kwargs))

    @staticmethod
    def _filter_extra(kwargs: dict[str, Any]) -> dict[str, Any]:
        """تصفية مفاتيح LogRecord المحجوزة التي لا يمكن تجاوزها عبر extra=."""
        reserved = {
            "name", "msg", "args", "levelname", "levelno", "pathname",
            "filename", "module", "exc_info", "exc_text", "stack_info",
            "lineno", "funcName", "created", "msecs", "relativeCreated",
            "thread", "threadName", "processName", "process", "getMessage",
            "taskName",
        }
        return {k: v for k, v in kwargs.items() if k not in reserved}

    @property
    def logger(self) -> logging.Logger:
        return self._logger  # type: ignore[return-value]


# Instance عامة تُستخدم في جميع أنحاء المشروع
logger = Logger()

# دوال مساعدة مباشرة للتوافق السريع مع الكود الحالي
def debug(message: str, **kwargs: Any) -> None:
    logger.debug(message, **kwargs)


def info(message: str, **kwargs: Any) -> None:
    logger.info(message, **kwargs)


def warning(message: str, **kwargs: Any) -> None:
    logger.warning(message, **kwargs)


def error(message: str, **kwargs: Any) -> None:
    logger.error(message, **kwargs)


def critical(message: str, **kwargs: Any) -> None:
    logger.critical(message, **kwargs)


def exception(message: str, **kwargs: Any) -> None:
    logger.exception(message, **kwargs)
