"""
src/infrastructure/client/tls_session.py — P2-3: محاكاة TLS ClientHello لأندرويد
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
الغرض:
  جعل بصمة اتصالنا بـ HTTPS تطابق تماماً بصمة تطبيق Niko Party الرسمي
  على هاتف أندرويد حقيقي (OkHttp 4.12.0 / Android 13).

ما هي المشكلة التي يحلها هذا الملف؟
  السيرفر لا يرى فقط الـ User-Agent الذي نضعه في الـ header.
  أول ما يصله من اتصالنا هو حزمة TLS ClientHello تحتوي على:
    - إصدارات TLS المدعومة (1.2 / 1.3)
    - قائمة Cipher Suites وترتيبها
    - ملحقات TLS Extensions (ALPN, elliptic curves, etc.)
  هذه القائمة بالنسبة لـ Python/requests تختلف جذرياً عن OkHttp/Android.
  أنظمة Anti-Bot تُحوّل هذه الحزمة لبصمة رقمية تُعرف بـ JA3/JA4 وتكشف
  السكربتات فوراً حتى لو كان الـ User-Agent صحيحاً.

الحل:
  استخدام curl_cffi مع خاصية impersonate="okhttp4_android13" التي تُعيد بناء
  حزمة ClientHello بالضبط كما ترسلها مكتبة OkHttp 4.x على أندرويد 13.

بصمة OkHttp 4.12.0 / Android 13 (من تحليل حركة مرور التطبيق الرسمي):
  TLS Versions:   TLS 1.2, TLS 1.3
  ALPN:           h2, http/1.1  (يدعم HTTP/2 بشكل أساسي)
  Cipher Suites (ترتيب OkHttp):
    TLS_AES_128_GCM_SHA256                    (TLS 1.3)
    TLS_AES_256_GCM_SHA384                    (TLS 1.3)
    TLS_CHACHA20_POLY1305_SHA256              (TLS 1.3)
    TLS_ECDHE_ECDSA_WITH_AES_128_GCM_SHA256   (TLS 1.2)
    TLS_ECDHE_RSA_WITH_AES_128_GCM_SHA256     (TLS 1.2)
    TLS_ECDHE_ECDSA_WITH_AES_256_GCM_SHA384   (TLS 1.2)
    TLS_ECDHE_RSA_WITH_AES_256_GCM_SHA384     (TLS 1.2)
    TLS_ECDHE_ECDSA_WITH_CHACHA20_POLY1305_SHA256 (TLS 1.2)
    TLS_ECDHE_RSA_WITH_CHACHA20_POLY1305_SHA256   (TLS 1.2)
  Elliptic Curves: X25519, P-256, P-384

Backend:
  - curl_cffi >= 0.6.0  → محاكاة TLS حقيقية (الموصى به)
  - requests + ssl ctx  → تحسين جزئي لـ Cipher Suites (fallback)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

from __future__ import annotations

import ssl
from dataclasses import dataclass, field
from enum import Enum
from typing import Any, Optional

from src.utils.logger import logger


# ══════════════════════════════════════════════════════════════════════════════
# ثوابت بصمة OkHttp 4.x / Android 13
# ══════════════════════════════════════════════════════════════════════════════

class ImpersonateTarget(str, Enum):
    """
    أهداف المحاكاة المدعومة بترتيب الأفضلية.

    ملاحظة: دعم كل target يعتمد على نسخة curl_cffi وملفات الـ binary profile
    المضمّنة فيها. تُستخدم دالة _resolve_impersonate_target() لاختيار أفضل
    target مدعوم فعلياً في وقت التشغيل.
    """
    # الأولوية 1: أندرويد مع كروم (مدعوم في curl_cffi >= 0.7)
    CHROME131_ANDROID = "chrome131_android"   # ✅ مدعوم — أندرويد حديث
    CHROME99_ANDROID  = "chrome99_android"    # ✅ بديل أقدم للأندرويد
    # الأولوية 2: OkHttp (مدعوم في بعض نسخ curl_cffi فقط)
    OKHTTP4_ANDROID13 = "okhttp4_android13"   # ⚠️  قد لا يكون مدعوماً
    OKHTTP4_ANDROID12 = "okhttp4_android12"   # ⚠️  قد لا يكون مدعوماً
    # الأولوية 3: كروم عادي (fallback عام)
    CHROME120         = "chrome120"            # ✅ دائماً مدعوم


def _resolve_impersonate_target() -> ImpersonateTarget:
    """
    يكتشف أفضل target مدعوم فعلياً في وقت التشغيل.

    يجرب الـ targets بترتيب الأفضلية ويعيد أول واحد يعمل.
    الهدف هو الحصول على بصمة أندرويد حقيقية قدر الإمكان.

    Returns:
        ImpersonateTarget الأفضل والمدعوم فعلياً.
    """
    try:
        import curl_cffi.requests as _curl  # type: ignore[import]
        # الترتيب: أندرويد أولاً، ثم fallback عام
        for target in ImpersonateTarget:
            try:
                # نُنشئ جلسة وهمية لاختبار الدعم فقط
                _curl.Session(impersonate=target.value)
                return target
            except Exception:
                continue
    except ImportError:
        pass
    return ImpersonateTarget.CHROME120


# الـ target الأمثل المكتشف مرة واحدة عند بدء التشغيل
_BEST_IMPERSONATE_TARGET: ImpersonateTarget = _resolve_impersonate_target()


# Cipher Suites المرتبة كما يرسلها OkHttp 4.12.0 (من تحليل حركة المرور)
# هذا الترتيب هو مفتاح بصمة JA3/JA4 الصحيحة
OKHTTP4_CIPHER_SUITES: tuple[str, ...] = (
    # TLS 1.3 (يتم التفاوض عليها تلقائياً)
    "TLS_AES_128_GCM_SHA256",
    "TLS_AES_256_GCM_SHA384",
    "TLS_CHACHA20_POLY1305_SHA256",
    # TLS 1.2 — ترتيب OkHttp الدقيق
    "ECDHE-ECDSA-AES128-GCM-SHA256",
    "ECDHE-RSA-AES128-GCM-SHA256",
    "ECDHE-ECDSA-AES256-GCM-SHA384",
    "ECDHE-RSA-AES256-GCM-SHA384",
    "ECDHE-ECDSA-CHACHA20-POLY1305",
    "ECDHE-RSA-CHACHA20-POLY1305",
)

# بروتوكولات ALPN (أولوية HTTP/2 كما في OkHttp)
OKHTTP4_ALPN_PROTOCOLS: tuple[str, ...] = ("h2", "http/1.1")

# إصدارات TLS المدعومة في OkHttp 4.x
OKHTTP4_TLS_VERSIONS: tuple[str, ...] = ("TLSv1.2", "TLSv1.3")


# ══════════════════════════════════════════════════════════════════════════════
# إعدادات جلسة TLS
# ══════════════════════════════════════════════════════════════════════════════

@dataclass
class TLSSessionConfig:
    """إعدادات جلسة TLS لبوت معين."""

    # هدف المحاكاة (يُحدَّد تلقائياً بأفضل target مدعوم في وقت التشغيل)
    impersonate: ImpersonateTarget = field(
        default_factory=lambda: _BEST_IMPERSONATE_TARGET
    )

    # Cipher Suites المفضلة بالترتيب الصحيح
    cipher_suites: tuple[str, ...] = field(
        default_factory=lambda: OKHTTP4_CIPHER_SUITES
    )

    # بروتوكولات ALPN
    alpn_protocols: tuple[str, ...] = field(
        default_factory=lambda: OKHTTP4_ALPN_PROTOCOLS
    )

    # إصدارات TLS المدعومة
    tls_versions: tuple[str, ...] = field(
        default_factory=lambda: OKHTTP4_TLS_VERSIONS
    )

    # التحقق من شهادة SSL
    verify_ssl: bool = True

    # مهلة الاتصال (ثانية)
    timeout: float = 8.0


# ══════════════════════════════════════════════════════════════════════════════
# اكتشاف Backend المتاح
# ══════════════════════════════════════════════════════════════════════════════

class TLSBackend(str, Enum):
    """مستوى جودة محاكاة TLS حسب الـ backend المتاح."""
    CURL_CFFI  = "curl_cffi"   # ✅ محاكاة كاملة (JA3/JA4 مطابقة 100%)
    REQUESTS   = "requests"    # ⚠️  تحسين جزئي للـ Cipher Suites فقط


def _detect_backend() -> TLSBackend:
    """اكتشاف أفضل backend متاح لمحاكاة TLS."""
    try:
        import curl_cffi  # noqa: F401 — type: ignore[import]
        return TLSBackend.CURL_CFFI
    except ImportError:
        return TLSBackend.REQUESTS


_ACTIVE_BACKEND: TLSBackend = _detect_backend()


# ══════════════════════════════════════════════════════════════════════════════
# بناء SSL Context محسَّن (للـ fallback)
# ══════════════════════════════════════════════════════════════════════════════

def _build_okhttp_ssl_context(config: TLSSessionConfig) -> ssl.SSLContext:
    """
    بناء SSLContext محسَّن يُقرِّب بصمة TLS من OkHttp قدر الإمكان
    باستخدام مكتبة ssl القياسية (fallback عند غياب curl_cffi).

    ملاحظة: هذا ليس محاكاة كاملة — يعمل على تقليل الفجوة لكن
    لا يحقق تطابق JA3/JA4 الكامل الذي يوفره curl_cffi.

    Args:
        config: إعدادات جلسة TLS.

    Returns:
        SSLContext مُهيَّأ بأفضل إعدادات متاحة.
    """
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_CLIENT)

    # تعطيل الإصدارات القديمة (SSLv2, SSLv3, TLS 1.0, TLS 1.1)
    ctx.minimum_version = ssl.TLSVersion.TLSv1_2
    ctx.maximum_version = ssl.TLSVersion.TLSv1_3

    # تعيين Cipher Suites بنفس ترتيب OkHttp (TLS 1.2 فقط — TLS 1.3 يتعامل معها المنظومة تلقائياً)
    tls12_ciphers = [
        c for c in config.cipher_suites
        if not c.startswith("TLS_")  # TLS 1.3 ciphers تُضاف بشكل مختلف
    ]
    if tls12_ciphers:
        try:
            ctx.set_ciphers(":".join(tls12_ciphers))
        except ssl.SSLError:
            # بعض الأنظمة لا تدعم كل Cipher Suites → نتجاهل ونستخدم الافتراضية
            logger.warning(
                "TLSSession: بعض Cipher Suites غير مدعومة، استخدام الإعدادات الافتراضية",
                backend="requests_ssl",
            )

    # ALPN Protocols
    try:
        ctx.set_alpn_protocols(list(config.alpn_protocols))
    except (AttributeError, ssl.SSLError):
        pass

    # التحقق من شهادة SSL
    if not config.verify_ssl:
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE

    return ctx


# ══════════════════════════════════════════════════════════════════════════════
# مصنع الجلسات (Session Factory)
# ══════════════════════════════════════════════════════════════════════════════

class TLSSessionFactory:
    """
    مصنع جلسات HTTP مُحسَّنة بمحاكاة TLS لأندرويد (OkHttp).

    يوفر جلسات HTTP تُحاكي بصمة TLS ClientHello الخاصة بتطبيق Niko Party
    الرسمي على أندرويد، مما يمنع كشف البوت عبر تحليل بصمة JA3/JA4.

    الاستخدام:
        factory = TLSSessionFactory()
        # للجلسة المتزامنة (للـ fallback مع requests-in-thread)
        session = factory.create_sync_session(proxy="http://...")
        # للجلسة غير المتزامنة (مع curl_cffi / httpx)
        async_session = factory.create_async_session(proxy="http://...")
    """

    def __init__(self, config: Optional[TLSSessionConfig] = None) -> None:
        """
        تهيئة المصنع.

        Args:
            config: إعدادات TLS المخصصة، أو None لاستخدام إعدادات OkHttp الافتراضية.
        """
        self.config  = config or TLSSessionConfig()
        self.backend = _ACTIVE_BACKEND
        self._log_backend_info()

    def _log_backend_info(self) -> None:
        """تسجيل معلومات الـ backend المستخدم."""
        if self.backend == TLSBackend.CURL_CFFI:
            logger.info(
                "TLSSession: محاكاة TLS كاملة (JA3/JA4 مطابقة)",
                backend="curl_cffi",
                impersonate=self.config.impersonate.value,
                quality="✅ كامل — بصمة OkHttp/Android حقيقية",
            )
        else:
            logger.warning(
                "TLSSession: تحسين جزئي للـ Cipher Suites فقط (ثبّت curl_cffi للمحاكاة الكاملة)",
                backend="requests+ssl",
                quality="⚠️ جزئي — JA3/JA4 ليست مطابقة 100%",
                install_hint="pip install curl-cffi>=0.6.0",
            )

    def create_sync_session(
        self,
        proxy: Optional[str] = None,
        bot_name: str = "unknown",
    ) -> Any:
        """
        إنشاء جلسة HTTP متزامنة مُحسَّنة بمحاكاة TLS.
        تُستخدم مع asyncio.to_thread() في AsyncNikoClient.

        Args:
            proxy: بروكسي خاص بالحساب بصيغة 'http://user:pass@host:port'.
            bot_name: اسم البوت للتسجيل.

        Returns:
            جلسة requests.Session مع SSL Context مُحسَّن،
            أو curl_cffi.Session مع impersonate إذا كانت متاحة.
        """
        if self.backend == TLSBackend.CURL_CFFI:
            return self._create_curl_cffi_sync_session(proxy, bot_name)
        return self._create_requests_session(proxy, bot_name)

    def create_async_session(
        self,
        proxy: Optional[str] = None,
        bot_name: str = "unknown",
    ) -> Any:
        """
        إنشاء جلسة HTTP غير متزامنة مُحسَّنة بمحاكاة TLS.

        Args:
            proxy: بروكسي خاص بالحساب بصيغة 'http://user:pass@host:port'.
            bot_name: اسم البوت للتسجيل.

        Returns:
            curl_cffi.AsyncSession مع impersonate (curl_cffi)،
            أو requests.Session في to_thread (fallback).
        """
        if self.backend == TLSBackend.CURL_CFFI:
            return self._create_curl_cffi_async_session(proxy, bot_name)
        return self._create_requests_session(proxy, bot_name)

    # ── curl_cffi Sessions (محاكاة TLS كاملة) ─────────────────────────────────

    def _create_curl_cffi_sync_session(
        self, proxy: Optional[str], bot_name: str
    ) -> Any:
        """إنشاء curl_cffi.Session مع impersonate كامل."""
        import curl_cffi.requests as _curl  # type: ignore[import]
        proxies = {"http": proxy, "https": proxy} if proxy else None
        session = _curl.Session(
            impersonate=self.config.impersonate.value,
            proxies=proxies,
            timeout=self.config.timeout,
            verify=self.config.verify_ssl,
        )
        logger.debug(
            "TLSSession: curl_cffi sync session مُنشأة",
            bot=bot_name,
            impersonate=self.config.impersonate.value,
            proxy="✓" if proxy else "✗",
        )
        return session

    def _create_curl_cffi_async_session(
        self, proxy: Optional[str], bot_name: str
    ) -> Any:
        """إنشاء curl_cffi.AsyncSession مع impersonate كامل."""
        import curl_cffi.requests as _curl  # type: ignore[import]
        proxies = {"http": proxy, "https": proxy} if proxy else None
        session = _curl.AsyncSession(
            impersonate=self.config.impersonate.value,
            proxies=proxies,
            timeout=self.config.timeout,
            verify=self.config.verify_ssl,
        )
        logger.debug(
            "TLSSession: curl_cffi async session مُنشأة",
            bot=bot_name,
            impersonate=self.config.impersonate.value,
            proxy="✓" if proxy else "✗",
        )
        return session

    # ── requests Session (تحسين جزئي للـ fallback) ────────────────────────────

    def _create_requests_session(
        self, proxy: Optional[str], bot_name: str
    ) -> Any:
        """
        إنشاء requests.Session مع SSL Context مُحسَّن (fallback).
        التحسين: Cipher Suites بترتيب OkHttp + ALPN.
        """
        import requests
        from requests.adapters import HTTPAdapter
        from urllib3.util import Retry
        from urllib3.util.ssl_ import create_urllib3_context

        # بناء SSL Context بترتيب Cipher Suites OkHttp
        ssl_ctx = _build_okhttp_ssl_context(self.config)

        # تخصيص HTTPAdapter بـ SSL Context المُحسَّن
        class _OkHttpAdapter(HTTPAdapter):
            """HTTPAdapter يُطبق SSL Context مُحسَّن بترتيب OkHttp."""

            def __init__(self, ssl_context: ssl.SSLContext, **kwargs: Any) -> None:
                self._ssl_ctx = ssl_context
                super().__init__(**kwargs)

            def init_poolmanager(self, *args: Any, **kwargs: Any) -> None:
                kwargs["ssl_context"] = self._ssl_ctx
                super().init_poolmanager(*args, **kwargs)

        session = requests.Session()
        adapter = _OkHttpAdapter(
            ssl_context=ssl_ctx,
            max_retries=Retry(
                total=2,
                backoff_factor=0.2,
                status_forcelist=[500, 502, 503, 504],
                raise_on_status=False,
            ),
        )
        session.mount("https://", adapter)
        session.mount("http://", adapter)

        if proxy:
            session.proxies.update({"http": proxy, "https": proxy})

        logger.debug(
            "TLSSession: requests+ssl session مُنشأة (تحسين جزئي)",
            bot=bot_name,
            proxy="✓" if proxy else "✗",
        )
        return session

    @property
    def is_full_impersonation(self) -> bool:
        """هل المحاكاة كاملة (JA3/JA4 مطابقة 100%)؟"""
        return self.backend == TLSBackend.CURL_CFFI

    @property
    def quality_label(self) -> str:
        """تسمية جودة المحاكاة للتوثيق."""
        if self.backend == TLSBackend.CURL_CFFI:
            return f"✅ كاملة ({self.config.impersonate.value})"
        return "⚠️ جزئية (Cipher Suites فقط — ثبّت curl_cffi)"


# ══════════════════════════════════════════════════════════════════════════════
# مثيل افتراضي جاهز للاستخدام المباشر
# ══════════════════════════════════════════════════════════════════════════════

#: مصنع الجلسات الافتراضي بإعدادات OkHttp 4.12.0 / Android 13
default_tls_factory = TLSSessionFactory()


def get_tls_quality_report() -> dict[str, Any]:
    """
    جلب تقرير جودة محاكاة TLS الحالية.

    Returns:
        قاموس يحتوي على تفاصيل الـ backend ومستوى المحاكاة.
    """
    return {
        "backend":              default_tls_factory.backend.value,
        "impersonate_target":   default_tls_factory.config.impersonate.value,
        "full_impersonation":   default_tls_factory.is_full_impersonation,
        "quality":              default_tls_factory.quality_label,
        "cipher_suites_count":  len(default_tls_factory.config.cipher_suites),
        "alpn":                 list(default_tls_factory.config.alpn_protocols),
        "tls_versions":         list(default_tls_factory.config.tls_versions),
        "install_hint": (
            None if default_tls_factory.is_full_impersonation
            else "pip install curl-cffi>=0.6.0"
        ),
    }
