"""
src/infrastructure/client/fingerprint.py — P2-5: Device Fingerprint Binding
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
الغرض:
  تثبيت بصمة الجهاز الكاملة لكل حساب بوت بشكل دائم وثابت.
  كل حساب يحاكي هاتفاً أندرويد حقيقياً محدداً طوال جلساته.

🛡️ قاعدة أمنية حاسمة (من AGENTS.md):
  - يُمنع تماماً توليد بصمة جهاز عشوائية لكل جلسة (Random Fingerprinting)
  - يُمنع تبديل بصمة الجهاز بين الجلسات (Cross-Session Rotation)
  - كل حساب → بصمة جهاز واحدة ثابتة → تُشتق من device_id في accounts.json
  - عدم الالتزام بهذا يخلق تناقضاً بين:
      • بصمة TLS (OkHttp/Android — P2-3)
      • بيانات الحساب (token / userId)
      • بصمة الجهاز (device_id / User-Agent)
    وهذا التناقض يكشف البوت فوراً.

ما تحتويه البصمة:
  • User-Agent     — مشتق من العلامة التجارية والموديل (بصيغة OkHttp/Android)
  • device_id      — معرف الجهاز الفريد (مأخوذ من accounts.json)
  • brand/model    — العلامة التجارية والموديل
  • android_ver    — إصدار أندرويد (مشتق من OkHttp version)
  • gps_adid       — معرف إعلانات Google (يبقى ثابتاً)
  • lang/country   — إعدادات اللغة والبلد المرتبطة بالجهاز
  • sys_language    — لغة النظام
  • sim_country     — رمز بلد شريحة SIM
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""
from __future__ import annotations

import hashlib
import re
from dataclasses import dataclass, field
from typing import Dict, Optional

from config.settings import get
from src.utils.logger import logger


# ══════════════════════════════════════════════════════════════════════════════
# قاعدة بيانات User-Agent لأجهزة Android الشائعة المدعومة
# ══════════════════════════════════════════════════════════════════════════════

# هذه الأنماط مُستخرَجة من تحليل حركة المرور الحقيقية لتطبيق Niko Party.
# الصيغة الحقيقية التي يرسلها OkHttp: Dalvik/{version} (Linux; U; Android {ver}; {model} Build/{build})
# لكن التطبيق يُرسل فقط: okhttp/{version} في header User-Agent.
# الحقل الحساس هو User-Agent كما يظهر في الـ HTTP Header.

# خريطة: (brand_lower → User-Agent template)
# يمكن التوسع بأجهزة إضافية حسب الحاجة
_BRAND_UA_TEMPLATES: Dict[str, str] = {
    "samsung":  "okhttp/4.12.0",
    "xiaomi":   "okhttp/4.12.0",
    "redmi":    "okhttp/4.12.0",
    "poco":     "okhttp/4.12.0",
    "realme":   "okhttp/4.12.0",
    "oppo":     "okhttp/4.12.0",
    "vivo":     "okhttp/4.12.0",
    "huawei":   "okhttp/4.12.0",
    "honor":    "okhttp/4.12.0",
    "oneplus":  "okhttp/4.12.0",
    "google":   "okhttp/4.12.0",
    "motorola": "okhttp/4.12.0",
    "nokia":    "okhttp/4.12.0",
    "default":  "okhttp/4.12.0",   # احتياطي لأي جهاز آخر
}

# إصدار OkHttp الذي يستخدمه التطبيق (مُستخرَج من تحليل APK)
_OKHTTP_VERSION = get("fingerprint.okhttp_version", "4.12.0")

# إصدار أندرويد الافتراضي
_DEFAULT_ANDROID_VERSION = str(get("fingerprint.default_os_version", "13"))


# ══════════════════════════════════════════════════════════════════════════════
# نموذج بيانات بصمة الجهاز
# ══════════════════════════════════════════════════════════════════════════════

@dataclass(frozen=True)
class DeviceFingerprint:
    """
    بصمة جهاز أندرويد ثابتة وغير قابلة للتعديل لحساب واحد.
    frozen=True يمنع أي تعديل بعد الربط بالحساب.

    تُمثّل هذه البصمة "هوية الجهاز" الكاملة التي يُرسلها التطبيق
    لخوادم Niko Party في كل طلب API.
    """

    # معرف الجهاز الفريد (Android Device ID)
    device_id:        str

    # العلامة التجارية والموديل
    brand:            str
    model:            str

    # إصدار أندرويد
    android_version:  str

    # User-Agent كما يرسله OkHttp
    user_agent:       str

    # معرف إعلانات Google (ثابت لكل جهاز)
    gps_adid:         str

    # إعدادات اللغة والمنطقة
    lang:             str
    sys_language:     str
    sys_country_code: str
    sim_country_code: str
    isp_country_code: str

    # اسم البوت المرتبط بهذه البصمة (للتسجيل فقط)
    bot_name:         str = "unknown"

    @property
    def as_dict(self) -> Dict[str, str]:
        """
        تحويل البصمة إلى قاموس لاستخدامه مباشرة في بناء الحمولة API.

        Returns:
            قاموس يحتوي جميع حقول البصمة.
        """
        return {
            "device_id":        self.device_id,
            "brand":            self.brand,
            "model":            self.model,
            "android_version":  self.android_version,
            "user_agent":       self.user_agent,
            "gps_adid":         self.gps_adid,
            "lang":             self.lang,
            "sys_language":     self.sys_language,
            "sys_country_code": self.sys_country_code,
            "sim_country_code": self.sim_country_code,
            "isp_country_code": self.isp_country_code,
        }

    @property
    def fingerprint_hash(self) -> str:
        """
        بصمة رقمية مختصرة (SHA-256 أول 16 حرف) للتعريف السريع.
        تُستخدم في السجلات للتحقق من ثبات البصمة.
        """
        raw = f"{self.device_id}:{self.brand}:{self.model}:{self.user_agent}"
        return hashlib.sha256(raw.encode()).hexdigest()[:16]

    def __repr__(self) -> str:
        return (
            f"DeviceFingerprint("
            f"bot={self.bot_name!r}, "
            f"brand={self.brand!r}, "
            f"model={self.model!r}, "
            f"device_id={self.device_id[:8]}..., "
            f"hash={self.fingerprint_hash})"
        )


# ══════════════════════════════════════════════════════════════════════════════
# دوال بناء البصمة
# ══════════════════════════════════════════════════════════════════════════════

def _resolve_user_agent(brand: str, model: str, device_id: str) -> str:
    """
    تحديد User-Agent المناسب لبصمة الجهاز.

    الأولوية:
      1. النمط المحدد لهذه العلامة التجارية في _BRAND_UA_TEMPLATES
      2. النمط الافتراضي لـ OkHttp

    Args:
        brand:     العلامة التجارية (مثل "Samsung", "Xiaomi").
        model:     موديل الجهاز (مثل "SM-G998B").
        device_id: معرف الجهاز (يُستخدم كبذرة احتياطية).

    Returns:
        سلسلة User-Agent الكاملة.
    """
    brand_key = brand.lower().strip()
    return _BRAND_UA_TEMPLATES.get(brand_key, _BRAND_UA_TEMPLATES["default"])


def _derive_android_version(user_agent: str) -> str:
    """
    استخراج إصدار أندرويد من User-Agent أو استخدام الإعداد الافتراضي.

    Args:
        user_agent: سلسلة User-Agent.

    Returns:
        إصدار أندرويد كسلسلة نصية (مثل "13").
    """
    # محاولة استخراج الإصدار من صيغة "Android X.Y"
    match = re.search(r"Android\s+(\d+(?:\.\d+)?)", user_agent, re.IGNORECASE)
    if match:
        return match.group(1)
    return _DEFAULT_ANDROID_VERSION


def build_fingerprint_from_cfg(bot_name: str, device_cfg: dict) -> DeviceFingerprint:
    """
    بناء DeviceFingerprint من قاموس إعدادات الجهاز (من accounts.json).

    هذه هي الدالة الرئيسية التي تُستدعى عند إنشاء AsyncNikoClient.
    تضمن أن البصمة مشتقة حصراً من بيانات الجهاز المحفوظة في الحساب،
    وليست عشوائية أو مولَّدة بشكل ديناميكي.

    Args:
        bot_name:   اسم البوت (للتسجيل والتتبع).
        device_cfg: قاموس الجهاز من accounts.json (قسم "device").

    Returns:
        DeviceFingerprint ثابت وغير قابل للتعديل.
    """
    device_id  = str(device_cfg.get("device_id", f"dev_{bot_name}") or f"dev_{bot_name}")
    brand      = str(device_cfg.get("brand", "Samsung") or "Samsung")
    model      = str(device_cfg.get("model", "SM-G998B") or "SM-G998B")
    gps_adid   = str(device_cfg.get("gps_adid", "") or "")

    # اللغة والمنطقة (الافتراضي اليمن YE/ye لتوافق الخادم وشبكات الاتصال المحلية)
    lang             = str(device_cfg.get("lang", "ar") or "ar")
    sys_language     = str(device_cfg.get("sys_language", "ar") or "ar")
    sys_country_code = str(device_cfg.get("sys_country_code", "YE") or "YE")
    sim_country_code = str(device_cfg.get("sim_country_code", "ye") or "ye")
    isp_country_code = str(device_cfg.get("isp_country_code", "") or "")

    # User-Agent: الأولوية للحقل المحفوظ في الجهاز، وإلا نشتقه من العلامة التجارية
    saved_ua = str(device_cfg.get("user_agent", "") or "").strip()
    if saved_ua:
        user_agent = saved_ua
    else:
        user_agent = _resolve_user_agent(brand, model, device_id)

    # إصدار أندرويد
    android_version = _derive_android_version(user_agent)
    if not android_version or android_version == _DEFAULT_ANDROID_VERSION:
        android_version = str(device_cfg.get("android_version", _DEFAULT_ANDROID_VERSION) or _DEFAULT_ANDROID_VERSION)

    fingerprint = DeviceFingerprint(
        device_id        = device_id,
        brand            = brand,
        model            = model,
        android_version  = android_version,
        user_agent       = user_agent,
        gps_adid         = gps_adid,
        lang             = lang,
        sys_language     = sys_language,
        sys_country_code = sys_country_code,
        sim_country_code = sim_country_code,
        isp_country_code = isp_country_code,
        bot_name         = bot_name,
    )

    logger.debug(
        "DeviceFingerprint: تم بناء بصمة الجهاز",
        bot        = bot_name,
        brand      = brand,
        model      = model,
        device_id  = device_id[:8] + "...",
        hash       = fingerprint.fingerprint_hash,
        user_agent = user_agent,
    )

    return fingerprint


# ══════════════════════════════════════════════════════════════════════════════
# مدير بصمات الأجهزة
# ══════════════════════════════════════════════════════════════════════════════

class FingerprintManager:
    """
    مدير بصمات الأجهزة — Singleton يحتفظ بمخبأ ثابت لكل الحسابات.

    يضمن أن:
      1. كل حساب يحصل على بصمة جهاز واحدة ثابتة طوال دورة حياة البرنامج.
      2. لا يمكن تغيير البصمة بعد ربطها بحساب (Immutable Binding).
      3. يمكن التحقق في أي وقت من ثبات البصمة عبر fingerprint_hash.

    الاستخدام:
        fp_manager = FingerprintManager()
        fp = fp_manager.get("bot1", device_cfg)
        client.user_agent = fp.user_agent
    """

    def __init__(self) -> None:
        """تهيئة المدير بمخبأ فارغ."""
        self._cache: Dict[str, DeviceFingerprint] = {}
        self._binding_enabled: bool = bool(get("fingerprint.binding_enabled", True))

        if not self._binding_enabled:
            logger.warning(
                "FingerprintManager: ربط البصمة مُعطَّل — الحسابات قد تُكتشف",
                hint="فعّل fingerprint.binding_enabled في settings.yaml",
            )
        else:
            logger.debug("FingerprintManager: مدير بصمات الأجهزة جاهز")

    def get(self, bot_name: str, device_cfg: dict) -> DeviceFingerprint:
        """
        جلب بصمة الجهاز الثابتة للحساب المحدد.

        أول استدعاء: تُبنى البصمة وتُخزَّن في المخبأ.
        الاستدعاءات التالية: تُعاد نفس البصمة المُخزَّنة بدون إعادة حساب.

        🛡️ أمان: نفس الحساب يحصل دائماً على نفس البصمة (Immutable).

        Args:
            bot_name:   اسم البوت.
            device_cfg: قاموس الجهاز من accounts.json.

        Returns:
            DeviceFingerprint ثابت.
        """
        if bot_name in self._cache:
            return self._cache[bot_name]

        fingerprint = build_fingerprint_from_cfg(bot_name, device_cfg)
        self._cache[bot_name] = fingerprint

        logger.info(
            "FingerprintManager: تم ربط بصمة الجهاز بالحساب",
            bot       = bot_name,
            brand     = fingerprint.brand,
            model     = fingerprint.model,
            hash      = fingerprint.fingerprint_hash,
        )
        return fingerprint

    def is_bound(self, bot_name: str) -> bool:
        """هل تم ربط بصمة بالحساب المحدد؟"""
        return bot_name in self._cache

    def verify_consistency(self, bot_name: str, device_cfg: dict) -> bool:
        """
        التحقق من أن بصمة الجهاز المحفوظة تتطابق مع إعدادات الجهاز الحالية.
        يُستخدم للكشف عن أي تغيير غير مقصود في accounts.json.

        Args:
            bot_name:   اسم البوت.
            device_cfg: قاموس الجهاز الحالي.

        Returns:
            True إذا كانت البصمة متسقة، False عند وجود تعارض.
        """
        if bot_name not in self._cache:
            return True  # لم يُربط بعد — لا تعارض

        cached     = self._cache[bot_name]
        current_id = str(device_cfg.get("device_id", ""))

        if current_id and current_id != cached.device_id:
            logger.warning(
                "FingerprintManager: تعارض في device_id بين المخبأ والإعدادات الحالية!",
                bot         = bot_name,
                cached_id   = cached.device_id[:8] + "...",
                current_id  = current_id[:8] + "...",
                action      = "يتم الاحتفاظ بالبصمة المُخزَّنة (Sticky)",
            )
            return False

        return True

    def get_status_report(self) -> dict:
        """
        تقرير حالة بصمات الأجهزة المُدارة.

        Returns:
            قاموس يحتوي على معلومات الحالة الكاملة.
        """
        return {
            "binding_enabled":  self._binding_enabled,
            "total_bound":      len(self._cache),
            "bots":             [
                {
                    "name":       name,
                    "brand":      fp.brand,
                    "model":      fp.model,
                    "hash":       fp.fingerprint_hash,
                    "user_agent": fp.user_agent,
                }
                for name, fp in self._cache.items()
            ],
        }


# ══════════════════════════════════════════════════════════════════════════════
# مثيل افتراضي جاهز للاستخدام المباشر
# ══════════════════════════════════════════════════════════════════════════════

#: مدير بصمات الأجهزة — مثيل واحد مشترك بين جميع أجزاء التطبيق
fingerprint_manager = FingerprintManager()
