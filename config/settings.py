"""
config/settings.py — تحميل إعدادات النظام من settings.yaml
يدعم override عبر متغيرات البيئة (prefix: NIKO_)
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, Optional

try:
    import yaml
except ImportError:  # pragma: no cover
    yaml = None


class Settings:
    """حاملة الإعداداتシングلتون تُقرأ من ملف YAML مرة واحدة عند التحميل."""

    _instance: Optional["Settings"] = None
    _data: Dict[str, Any] = {}
    _loaded: bool = False

    def __new__(cls) -> "Settings":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __init__(self) -> None:
        if self._loaded:
            return
        self._load()
        self._loaded = True

    def _load(self) -> None:
        base_dir = Path(__file__).resolve().parent.parent
        settings_path = base_dir / "config" / "settings.yaml"

        if yaml is None:
            raise RuntimeError(
                "PyYAML غير مثبت. شغّل: pip install pyyaml"
            )

        if not settings_path.exists():
            raise FileNotFoundError(f"ملف الإعدادات غير موجود: {settings_path}")

        with open(settings_path, "r", encoding="utf-8") as f:
            self._data = yaml.safe_load(f) or {}

        self._apply_env_overrides()

    def _apply_env_overrides(self) -> None:
        """تطبيق متغيرات البيئة ك overrides على الإعدادات (prefix: NIKO_)
        النمط: NIKO_SECTION__KEY=value  (مثال: NIKO_API__TIMEOUT=15)"""
        prefix = "NIKO_"
        sep = "__"
        for key, value in os.environ.items():
            if not key.startswith(prefix):
                continue
            remainder = key[len(prefix):]
            if sep not in remainder:
                continue
            path_parts = remainder.split(sep)
            # تحويل إلى أحرف صغيرة لتطابق مفاتيح YAML
            path_parts = [p.lower() for p in path_parts]
            self._set_nested(self._data, path_parts, value)

    @staticmethod
    def _set_nested(data: Dict[str, Any], parts: list[str], value: Any) -> None:
        cur = data
        for part in parts[:-1]:
            cur = cur.setdefault(part, {})
        cur[parts[-1]] = value

    def get(self, dotted_key: str, default: Any = None) -> Any:
        """جلب قيمة بمفتاح منقوط مثل 'api.timeout' أو 'coordinator.lobby_pages'"""
        cur: Any = self._data
        for part in dotted_key.split("."):
            if not isinstance(cur, dict) or part not in cur:
                return default
            cur = cur[part]
        return cur

    def __getitem__(self, dotted_key: str) -> Any:
        val = self.get(dotted_key)
        if val is None:
            raise KeyError(f"إعداد غير موجود: {dotted_key}")
        return val

    def __contains__(self, dotted_key: str) -> bool:
        return self.get(dotted_key) is not None

    @property
    def data(self) -> Dict[str, Any]:
        return self._data

    def reload(self) -> None:
        """إعادة تحميل الإعدادات من القرص (للإعدادات الديناميكية)"""
        self._loaded = False
        self._data = {}
        self.__init__()


# Instance عامة تُستخدم في جميع أنحاء المشروع
settings = Settings()

# دوال مساعدة للتوافق مع الكود الحالي
def get(key: str, default: Any = None) -> Any:
    return settings.get(key, default)
