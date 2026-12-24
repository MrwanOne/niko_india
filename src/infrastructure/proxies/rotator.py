"""
src/infrastructure/proxies/rotator.py — P2-4: Sticky IP Proxy Manager
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
الغرض:
  إدارة بروكسي ثابت (Sticky IP) مخصص لكل حساب/بوت بشكل منفصل.
  كل حساب يحتفظ ببروكسيه الخاص طوال جلسته دون مشاركة أو تدوير.

🛡️ قاعدة أمنية حاسمة (من AGENTS.md):
  - يُمنع تماماً تدوير البروكسي بين الحسابات (Cross-Account Rotation)
  - يُمنع تغيير البروكسي أثناء الجلسة الواحدة (In-Session Rotation)
  - كل حساب → بروكسي واحد ثابت → لا يتغير أبداً
  - عدم الالتزام بهذا يُفسد بصمة الحساب ويكشف البوت للسيرفر

هيكل البروكسي المدعوم:
  - صيغة URL: http://user:pass@host:port  أو  socks5://host:port
  - بدون بروكسي: None أو ""  → اتصال مباشر

مصدر الإعدادات (config/settings.yaml):
  proxies:
    enabled: true
    mode: "sticky"
    default_proxy: ""          # بروكسي افتراضي لمن ليس لديه بروكسي خاص
    bot_proxies:               # بروكسي خاص لكل بوت (اختياري)
      bot1: "http://u:p@host:port"
      bot2: "http://u:p@host2:port"

الاستخدام:
  manager = ProxyManager()
  proxy = manager.get_proxy("bot1")   # → "http://u:p@host:port"
  report = manager.get_status_report()
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Dict, Optional
from urllib.parse import urlparse

from config.settings import get
from src.utils.logger import logger


# ══════════════════════════════════════════════════════════════════════════════
# نموذج بيانات البروكسي
# ══════════════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class ProxyConfig:
    """
    تمثيل غير قابل للتغيير لإعدادات بروكسي حساب واحد.
    frozen=True لضمان عدم تعديل البروكسي بعد ربطه بالحساب.
    """

    # عنوان البروكسي الكامل (URL)، أو None للاتصال المباشر
    url: Optional[str]

    # اسم الحساب المرتبط بهذا البروكسي (للتسجيل فقط)
    bot_name: str = "unknown"

    def __post_init__(self) -> None:
        """التحقق من صحة عنوان البروكسي عند الإنشاء."""
        if self.url:
            _validate_proxy_url(self.url, self.bot_name)

    @property
    def is_direct(self) -> bool:
        """هل الاتصال مباشر (بدون بروكسي)؟"""
        return not self.url

    @property
    def as_requests_dict(self) -> Optional[Dict[str, str]]:
        """
        تحويل البروكسي إلى الصيغة المطلوبة بمكتبة requests / curl_cffi.

        Returns:
            قاموس {"http": url, "https": url} أو None للاتصال المباشر.
        """
        if not self.url:
            return None
        return {"http": self.url, "https": self.url}

    @property
    def masked_url(self) -> str:
        """
        عرض آمن لعنوان البروكسي بإخفاء كلمة المرور.
        مثال: http://user:****@host:port
        """
        if not self.url:
            return "بدون بروكسي (اتصال مباشر)"
        try:
            parsed = urlparse(self.url)
            if parsed.password:
                return self.url.replace(f":{parsed.password}@", ":****@")
        except Exception:
            pass
        return self.url

    def __repr__(self) -> str:
        return f"ProxyConfig(bot={self.bot_name!r}, proxy={self.masked_url!r})"


# ══════════════════════════════════════════════════════════════════════════════
# دوال التحقق
# ══════════════════════════════════════════════════════════════════════════════

# الأنماط المدعومة لعناوين البروكسي
_SUPPORTED_SCHEMES = {"http", "https", "socks5", "socks5h", "socks4"}

def _validate_proxy_url(url: str, bot_name: str = "unknown") -> None:
    """
    التحقق من صحة عنوان البروكسي من حيث الصيغة والبروتوكول.

    Args:
        url:      عنوان البروكسي المُراد التحقق منه.
        bot_name: اسم البوت (لتحسين رسائل الخطأ في السجلات).

    Raises:
        ValueError: إذا كانت الصيغة أو البروتوكول غير صحيح.
    """
    if not url or not url.strip():
        return  # فارغ → اتصال مباشر، مقبول

    try:
        parsed = urlparse(url.strip())
    except Exception as exc:
        raise ValueError(
            f"عنوان البروكسي للحساب '{bot_name}' غير قابل للتحليل: {url!r} — {exc}"
        ) from exc

    if parsed.scheme not in _SUPPORTED_SCHEMES:
        raise ValueError(
            f"بروتوكول البروكسي '{parsed.scheme}' غير مدعوم للحساب '{bot_name}'. "
            f"المدعوم: {sorted(_SUPPORTED_SCHEMES)}"
        )

    if not parsed.hostname:
        raise ValueError(
            f"عنوان البروكسي للحساب '{bot_name}' لا يحتوي على اسم مضيف: {url!r}"
        )

    if parsed.port and not (1 <= parsed.port <= 65535):
        raise ValueError(
            f"رقم منفذ البروكسي '{parsed.port}' للحساب '{bot_name}' خارج النطاق المسموح (1-65535)"
        )


# ══════════════════════════════════════════════════════════════════════════════
# مدير البروكسيات الرئيسي
# ══════════════════════════════════════════════════════════════════════════════

class StrictProxyViolationError(RuntimeError):
    """خطأ منع الاتصال المباشر عند تفعيل وضع البروكسي الصارم (Kill-Switch)."""
    pass


class ProxyManager:
    """
    مدير بروكسيات Sticky IP — بروكسي ثابت لكل حساب.

    يقرأ الإعدادات من config/settings.yaml (قسم proxies) ويوفر
    واجهة موحدة لجلب بروكسي كل حساب. مُصمَّم لمنع أي تدوير أو
    مشاركة بين الحسابات (Anti-Detection).

    🛡️ قاعدة أمنية: كل حساب → بروكسي واحد → يبقى ثابتاً طوال الجلسة.

    الاستخدام:
        manager = ProxyManager()
        proxy_cfg = manager.get_proxy_config("bot1")
        client = AsyncNikoClient("bot1", cfg, proxy=proxy_cfg.url)
    """

    def __init__(self) -> None:
        """تهيئة المدير وقراءة الإعدادات من settings.yaml."""
        self._enabled:       bool             = bool(get("proxies.enabled", False))
        self._mode:          str              = str(get("proxies.mode", "sticky"))
        self._strict_mode:   bool             = bool(get("proxies.strict_mode", False))
        self._default_proxy: str              = str(get("proxies.default_proxy", "") or "")
        self._bot_proxies:   Dict[str, str]   = dict(get("proxies.bot_proxies", {}) or {})

        # خريطة (bot_name → ProxyConfig) — تُبنى مرة واحدة عند التهيئة
        self._proxy_cache: Dict[str, ProxyConfig] = {}

        self._log_startup_info()

    # ── واجهة عامة ────────────────────────────────────────────────────────────

    def get_proxy_config(self, bot_name: str) -> ProxyConfig:
        """
        جلب إعدادات البروكسي الثابت للحساب المحدد.

        الأولوية:
          1. بروكسي خاص بالبوت في settings.yaml → proxies.bot_proxies
          2. البروكسي الافتراضي في settings.yaml → proxies.default_proxy
          3. اتصال مباشر إذا كانت البروكسيات مُعطَّلة أو لا يوجد إعداد

        🛡️ أمان: نفس الحساب يحصل دائماً على نفس البروكسي (Sticky).

        Args:
            bot_name: اسم البوت/الحساب.

        Returns:
            ProxyConfig ثابت وغير قابل للتغيير لهذا الحساب.
        """
        # مخبأ — حساب سبق تهيئته يُعاد مباشرة بدون حساب ثانٍ
        if bot_name in self._proxy_cache:
            return self._proxy_cache[bot_name]

        proxy_url = self._resolve_proxy_url(bot_name)
        config = ProxyConfig(url=proxy_url or None, bot_name=bot_name)
        self._proxy_cache[bot_name] = config

        logger.debug(
            "ProxyManager: تم ربط البروكسي بالحساب",
            bot=bot_name,
            proxy=config.masked_url,
            mode="sticky",
        )
        return config

    def get_proxy_url(self, bot_name: str) -> Optional[str]:
        """
        اختصار لجلب URL البروكسي مباشرة (بدون ProxyConfig wrapper).

        Args:
            bot_name: اسم البوت.

        Returns:
            عنوان البروكسي أو None للاتصال المباشر.
        """
        return self.get_proxy_config(bot_name).url

    def is_enabled(self) -> bool:
        """هل نظام البروكسيات مُفعَّل؟"""
        return self._enabled

    def has_proxy(self, bot_name: str) -> bool:
        """هل للحساب المحدد بروكسي مخصص أو افتراضي؟"""
        return bool(self.get_proxy_url(bot_name))

    def register_proxy(self, bot_name: str, proxy_url: str) -> ProxyConfig:
        """
        تسجيل بروكسي جديد لحساب بشكل برمجي (من accounts.json مثلاً).
        يُستخدم عند تحميل الحسابات في وقت التشغيل.

        🛡️ ملاحظة: بمجرد التسجيل لا يمكن تغيير البروكسي لنفس الحساب
                    (محاولة التسجيل مجدداً تُسجَّل كتحذير وتُتجاهل).

        Args:
            bot_name:  اسم الحساب.
            proxy_url: عنوان البروكسي الكامل.

        Returns:
            ProxyConfig المُسجَّل (سواء كان جديداً أو موجوداً).
        """
        if bot_name in self._proxy_cache:
            existing = self._proxy_cache[bot_name]
            if existing.url != (proxy_url or None):
                logger.warning(
                    "ProxyManager: محاولة تغيير البروكسي المُسجَّل — مرفوض (Sticky IP)",
                    bot=bot_name,
                    existing=existing.masked_url,
                    attempted=ProxyConfig(url=proxy_url or None, bot_name=bot_name).masked_url,
                )
            return existing

        # التحقق من الصيغة قبل الحفظ
        try:
            _validate_proxy_url(proxy_url, bot_name)
        except ValueError as exc:
            logger.error(
                "ProxyManager: عنوان بروكسي غير صالح — الحساب سيعمل بدون بروكسي",
                bot=bot_name,
                error=str(exc),
            )
            proxy_url = ""

        config = ProxyConfig(url=proxy_url or None, bot_name=bot_name)
        self._proxy_cache[bot_name] = config
        logger.info(
            "ProxyManager: تم تسجيل بروكسي الحساب",
            bot=bot_name,
            proxy=config.masked_url,
        )
        return config

    def force_register_proxy(self, bot_name: str, proxy_url: str) -> ProxyConfig:
        """تسجيل (أو تحديث) بروكسي الحساب بشكل إجباري — مخصص لـ SMEP فقط.

        على عكس register_proxy()، يستبدل أي تسجيل سابق بدون تحذير.
        يُستخدم حصراً من StarlinkMultiProxyService لضمان انتقال سلس
        من الاتصال المباشر إلى المنافذ المحلية.
        """
        try:
            _validate_proxy_url(proxy_url, bot_name)
        except ValueError as exc:
            logger.error(
                "ProxyManager [SMEP]: عنوان منفذ محلي غير صالح",
                bot=bot_name,
                error=str(exc),
            )
            return ProxyConfig(url=None, bot_name=bot_name)

        config = ProxyConfig(url=proxy_url or None, bot_name=bot_name)
        self._proxy_cache[bot_name] = config
        logger.info(
            "ProxyManager [SMEP]: تم تخصيص منفذ محلي للحساب",
            bot=bot_name,
            proxy=config.masked_url,
        )
        return config

    def get_status_report(self) -> dict:
        """
        تقرير حالة نظام البروكسيات (للتشخيص والمراقبة).

        Returns:
            قاموس يحتوي على معلومات الحالة الكاملة.
        """
        bots_with_proxy  = [b for b, c in self._proxy_cache.items() if not c.is_direct]
        bots_direct      = [b for b, c in self._proxy_cache.items() if c.is_direct]
        configured_bots  = list(self._bot_proxies.keys())

        return {
            "enabled":          self._enabled,
            "mode":             self._mode,
            "has_default":      bool(self._default_proxy),
            "configured_bots":  configured_bots,
            "cached_bots":      len(self._proxy_cache),
            "bots_with_proxy":  bots_with_proxy,
            "bots_direct":      bots_direct,
            "coverage_pct": (
                round(len(bots_with_proxy) / len(self._proxy_cache) * 100, 1)
                if self._proxy_cache else 0.0
            ),
        }

    # ── منطق داخلي ───────────────────────────────────────────────────────────

    def _resolve_proxy_url(self, bot_name: str) -> str:
        """
        حل عنوان البروكسي للحساب بالأولوية المحددة.

        أولوية الحل:
          1. إعدادات مُعطَّلة → اتصال مباشر دائماً
          2. بروكسي خاص بالبوت في bot_proxies
          3. بروكسي افتراضي في default_proxy
          4. اتصال مباشر (فارغ)

        Args:
            bot_name: اسم البوت.

        Returns:
            عنوان البروكسي أو سلسلة فارغة للاتصال المباشر.
        """
        if not self._enabled:
            return ""

        # 1. بروكسي خاص بهذا البوت
        bot_proxy = self._bot_proxies.get(bot_name, "").strip()
        if bot_proxy:
            return bot_proxy

        # 2. بروكسي افتراضي
        if self._default_proxy.strip():
            return self._default_proxy.strip()

        # 3. إذا كان وضع الحماية الصارم (Strict Mode / Kill-Switch) مفعلاً
        if self._strict_mode:
            raise StrictProxyViolationError(
                f"تم تفعيل strict_mode وحظر الاتصال المباشر: الحساب '{bot_name}' ليس لديه بروكسي مخصص!"
            )

        # 4. اتصال مباشر
        return ""

    @staticmethod
    async def check_proxy_health(proxy_url: str, timeout: float = 6.0) -> tuple[bool, float, str]:
        """
        فحص استقرار وصحة البروكسي وقياس زمن الاستجابة (Latency Test).

        Args:
            proxy_url: عنوان البروكسي المطلوب اختباره.
            timeout: مهلة الاتصال بالثواني.

        Returns:
            (is_healthy, latency_ms, message_or_error)
        """
        import time
        import asyncio

        start = time.perf_counter()
        try:
            # محاولة استخدام curl_cffi أو httpx
            try:
                import curl_cffi.requests as c_req
                resp = await asyncio.to_thread(
                    c_req.get,
                    "https://api.nikoparty.com/",
                    proxies={"http": proxy_url, "https": proxy_url},
                    timeout=timeout,
                )
                latency = (time.perf_counter() - start) * 1000
                return True, round(latency, 1), f"HTTP {resp.status_code} OK"
            except ImportError:
                import httpx
                async with httpx.AsyncClient(proxy=proxy_url, timeout=timeout) as client:
                    resp = await client.get("https://api.nikoparty.com/")
                    latency = (time.perf_counter() - start) * 1000
                    return True, round(latency, 1), f"HTTP {resp.status_code} OK"
        except Exception as e:
            latency = (time.perf_counter() - start) * 1000
            return False, round(latency, 1), str(e)

    def _log_startup_info(self) -> None:
        """تسجيل معلومات تهيئة نظام البروكسيات عند البدء."""
        if not self._enabled:
            logger.info(
                "ProxyManager: البروكسيات مُعطَّلة — جميع الحسابات تتصل مباشرة",
                hint="فعّل proxies.enabled في settings.yaml لاستخدام البروكسيات",
            )
            return

        logger.info(
            "ProxyManager: نظام البروكسيات مُهيَّأ",
            mode=self._mode,
            has_default=bool(self._default_proxy),
            configured_accounts=len(self._bot_proxies),
        )

        # starlink_multiplexer يُعامَل كـ sticky — كل حساب يحصل على منفذ ثابت مخصص
        # لذا لا نُصدر تحذيراً كاذباً لهذا الوضع
        _safe_modes = {"sticky", "starlink_multiplexer"}
        if self._mode not in _safe_modes:
            logger.warning(
                "ProxyManager: الوضع المحدد غير 'sticky' — قد يُخاطر بكشف البوتات",
                mode=self._mode,
                recommended="sticky",
            )


# ══════════════════════════════════════════════════════════════════════════════
# مثيل افتراضي جاهز للاستخدام المباشر
# ══════════════════════════════════════════════════════════════════════════════

#: مدير البروكسيات الافتراضي — مشترك بين جميع أجزاء التطبيق
proxy_manager = ProxyManager()


def get_proxy_for_bot(bot_name: str) -> Optional[str]:
    """
    دالة مساعدة للحصول على بروكسي الحساب مباشرة.

    Args:
        bot_name: اسم البوت/الحساب.

    Returns:
        عنوان البروكسي أو None للاتصال المباشر.
    """
    return proxy_manager.get_proxy_url(bot_name)
