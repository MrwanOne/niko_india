"""
src/infrastructure/client/base_client.py — P2-1: AsyncNikoClient
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
العميل غير المتزامن الموحد لبروتوكول Niko Party.
يستبدل requests.Session() المتزامن بـ asyncio + asyncio.to_thread()
مع دعم كامل لـ:
  • curl_cffi (التوصية — TLS fingerprint صحيح لأندرويد)
  • httpx (بديل ثانوي)
  • requests في asyncio.to_thread (fallback عند غياب الأولين)

هيكل الاستدعاء:
  client = AsyncNikoClient(name="bot1", cfg={...})
  async with client:
      resp = await client.call("vivalive-activity", "v.acti...", "...", params)
      if resp.ok():
          print(resp.data)

التشفير (CPU-bound) يعمل في asyncio.to_thread() دائماً لمنع تجميد event loop.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

from __future__ import annotations

import asyncio
import json
import os
import time
from typing import Any, Optional

from config.settings import get
from src.utils.logger import logger
from src.utils.clock_sync import clock_sync
from src.utils.circuit_breaker import CircuitBreaker, CircuitBreakerOpenError
from src.infrastructure.client.crypto import (
    aes_encrypt,
    aes_decrypt,
    build_encrypted_headers,
)
from src.infrastructure.client.tls_session import (
    TLSSessionFactory,
    TLSSessionConfig,
    ImpersonateTarget,
    _BEST_IMPERSONATE_TARGET,
)
from src.infrastructure.proxies.rotator import proxy_manager, ProxyConfig
from src.infrastructure.client.fingerprint import fingerprint_manager, DeviceFingerprint
from src.infrastructure.client.session_store import (
    session_store,
    build_session_state,
    restore_session_state,
)

# ─── اكتشاف مكتبة HTTP المتاحة ──────────────────────────────────────────────
# الأولوية: curl_cffi > httpx > requests-in-thread (fallback)
_HTTP_BACKEND: str = "requests"  # يُحدَّث أدناه

try:
    import curl_cffi.requests as _curl_requests  # type: ignore[import]
    _HTTP_BACKEND = "curl_cffi"
    logger.info("HTTP backend: curl_cffi (TLS fingerprint مفعّل)")
except ImportError:
    try:
        import httpx as _httpx  # type: ignore[import]
        _HTTP_BACKEND = "httpx"
        logger.info("HTTP backend: httpx (async)")
    except ImportError:
        import requests as _requests_fallback
        logger.warning(
            "HTTP backend: requests-in-thread (fallback — ثبّت curl_cffi للأداء الأمثل)",
            hint="pip install curl-cffi>=0.6.0",
        )

# ─── ثوابت بروتوكول Niko Party ───────────────────────────────────────────────
API_BASE_URL   = get("api.base_url",         "https://api.nikomeet.com/")
API_INDIA_URL  = get("api.india_url",        "https://api.nikoparty.com/")
PUBLIC_KEY     = get("crypto.public_key",    "A9LAMhY/PHA9tcPC")
BODY_SECRET    = get("crypto.body_secret",   "58df15b922e44225")
BODY_KEY       = get("crypto.body_key",      "62294dd9")
APP_KEY        = get("crypto.app_key",       "12001401")
HEADER_APP_KEY = get("crypto.header_app_key","vivalive")
RTC_TYPE       = get("crypto.rtc_type",      "dubbo")
PRODUCT_ID     = get("crypto.product_id",    "310")
AR_APP_ID_PRO  = get("crypto.ar_app_id_pro", "7c23cbdd-ed9c-4c57-903c-0c5ac87d6277")
IN_APP_ID_PRO  = get("crypto.in_app_id_pro", "d11e50d1-a444-4d10-a215-e7e7bb25fda1")
_DEFAULT_TIMEOUT = float(get("api.timeout",  8.0))
_MAX_RETRIES     = int(get("api.max_retries", 2))
_BACKOFF_FACTOR  = float(get("api.backoff_factor", 0.2))


# ─── استجابة موحدة ───────────────────────────────────────────────────────────

class AsyncNikoResponse:
    """
    غلاف موحد لاستجابة NikoApiResult من الخادم.
    يوفر نفس واجهة NikoResponse في niko_client.py للتوافق مع الكود الموجود.
    """

    def __init__(self, raw: Any) -> None:
        self._raw = raw
        parsed = raw

        if isinstance(raw, str):
            try:
                p = json.loads(raw)
                if isinstance(p, dict):
                    parsed = p
            except Exception:
                pass

        if isinstance(parsed, dict):
            self.code    = int(parsed.get("code", -1))
            self.success = bool(parsed.get("success", False)) and self.code == 200
            self.message = str(parsed.get("message", ""))
            self.data    = parsed.get("data")
            self.items   = parsed.get("items") or []
            self.total   = int(parsed.get("totalCount", 0))
        else:
            self.code    = -1
            self.success = False
            self.message = f"استجابة غير متوقعة من السيرفر (النوع: {type(raw).__name__})"
            self.data    = raw
            self.items   = []
            self.total   = 0

    def ok(self) -> bool:
        """هل الاستجابة ناجحة (code=200 و success=True)؟"""
        return self.success

    def __repr__(self) -> str:
        return f"AsyncNikoResponse(code={self.code}, success={self.success}, msg={self.message!r})"


# ─── الحساب واحدة بناء الحمولة ──────────────────────────────────────────────

def _make_base_params(client: "AsyncNikoClient") -> dict[str, str]:
    """بناء baseParams الثابتة لحساب معين."""
    return {
        "appId":          client.app_id,
        "packageAppId":   "",
        "appKey":         APP_KEY,
        "lang":           client.lang,
        "device":         client.device_id,
        "debug":          "false",
        "openVpn":        "false",
        "phoneState":     "0",
        "sysLanguage":    client.sys_language,
        "sysCountryCode": client.sys_country_code,
        "simCountryCode": client.sim_country_code,
        "ispCountryCode": client.isp_country_code,
        "gps_adid":       "",
        "lat":            "",
        "lng":            "",
    }


def _make_user_auth(client: "AsyncNikoClient") -> dict[str, str]:
    """بناء userAuth لحساب معين."""
    return {
        "appId":  client.app_id,
        "device": client.device_id,
        "userId": client.user_id,
        "token":  client.token,
    }


def _make_business(client: "AsyncNikoClient", extra: dict) -> dict:
    """بناء business dict مدمجاً مع المعاملات الإضافية للطلب."""
    base = {
        "productId":    PRODUCT_ID,
        "appKey":       APP_KEY,
        "deviceId":     client.device_id,
        "device":       client.device_id,
        "packageAppId": "",
        "lang":         client.lang,
        "appId":        client.app_id,
        "userId":       client.user_id,
        "uid":          client.uid,
    }
    base.update(extra)
    return base


def _build_payload_sync(
    client: "AsyncNikoClient",
    module: str,
    app_id: str,
    method: str,
    extra: dict,
) -> tuple[str, str, dict[str, str]]:
    """
    بناء وتشفير حمولة الطلب كاملاً (تشغيل متزامن — يُستدعى عبر to_thread).
    يعيد: (encrypted_body, timestamp, headers)
    """
    timestamp = str(int(time.time() * 1000))

    payload_obj = {
        "baseParams": _make_base_params(client),
        "business":   _make_business(client, extra),
        "userAuth":   _make_user_auth(client),
    }
    payload_str    = json.dumps(payload_obj, ensure_ascii=False)
    encrypted_body = aes_encrypt(BODY_SECRET, payload_str)

    headers = build_encrypted_headers(
        module=module,
        method=method,
        app_id=app_id,
        public_key=PUBLIC_KEY,
        body_key=BODY_KEY,
        header_app_key=HEADER_APP_KEY,
        rtc_type=RTC_TYPE,
        timestamp=timestamp,
        encrypted_body=encrypted_body,
        user_agent=client.user_agent,
    )
    return encrypted_body, timestamp, headers


def _decrypt_response_sync(raw_text: str) -> Any:
    """
    فك تشفير استجابة API (تشغيل متزامن — يُستدعى عبر to_thread).
    يعيد البيانات المُحلَّلة أو يرفع ValueError عند الفشل.
    """
    decrypted = aes_decrypt(BODY_SECRET, raw_text)
    return json.loads(decrypted)


# ─── العميل غير المتزامن الرئيسي ─────────────────────────────────────────────

class AsyncNikoClient:
    """
    عميل Niko Party غير المتزامن (Phase 2 — P2-1).

    يوفر جميع استدعاءات API المتاحة في NikoClient المتزامن، لكن
    باستخدام asyncio مما يسمح بتشغيل عشرات البوتات بشكل متوازٍ حقيقي
    دون حجز خيوط CPU أثناء انتظار استجابات الشبكة.

    الاستخدام:
        client = AsyncNikoClient(name="bot1", cfg=account_cfg)
        async with client:
            resp = await client.call("module", "appId", "method", params)

    أو بدون context manager:
        client = AsyncNikoClient(name="bot1", cfg=account_cfg)
        await client.open()
        resp = await client.call(...)
        await client.close()
    """

    def __init__(
        self,
        name: str,
        cfg: dict,
        base_url: str = API_BASE_URL,
        proxy: Optional[str] = None,
    ) -> None:
        """
        تهيئة العميل غير المتزامن.

        Args:
            name:     اسم البوت (مثل "bot1").
            cfg:      قاموس إعدادات الحساب من accounts.json.
            base_url: عنوان الخادم الأساسي.
            proxy:    بروكسي خاص بهذا الحساب — إذا تُرك None يُجلب تلقائياً
                      من ProxyManager حسب اسم البوت (P2-4 Sticky IP).
        """
        self.name     = name
        self._cfg     = cfg

        # بيانات الاعتماد (تُقرأ مبكراً لتحديد السيرفر الإقليمي تلقائياً)
        creds = cfg.get("credentials", {})
        self.user_id = str(creds.get("user_id", ""))
        self.uid     = int(creds.get("uid", 0))
        self.token   = str(creds.get("token", ""))
        self.app_id  = str(creds.get("app_id", AR_APP_ID_PRO))

        if base_url == API_BASE_URL and self.app_id == IN_APP_ID_PRO:
            self.base_url = API_INDIA_URL
        else:
            self.base_url = base_url

        # P2-4: تحديد البروكسي الثابت للحساب عبر ProxyManager
        # الأولوية: proxy المُمرَّر صراحةً → proxy في cfg → ProxyManager → None
        if proxy is not None:
            # مُمرَّر صراحةً من المستدعي
            self._proxy: Optional[str] = proxy or None
        else:
            # جلب من cfg أولاً (تعريف مباشر في accounts.json)
            cfg_proxy = str(cfg.get("proxy", "") or cfg.get("device", {}).get("proxy", "") or "").strip()
            if cfg_proxy:
                self._proxy = cfg_proxy
                # تسجيل في ProxyManager للاتساق
                proxy_manager.register_proxy(name, cfg_proxy)
            else:
                # الرجوع لـ ProxyManager (settings.yaml)
                self._proxy = proxy_manager.get_proxy_url(name)

        # الملف الشخصي
        profile = cfg.get("profile", {})
        self.nickname     = str(profile.get("nickname", name))
        self.head_img     = str(profile.get("head_img", ""))
        self.country_code = str(profile.get("country_code", "YE"))
        raw_sex = profile.get("sex") if profile.get("sex") is not None else profile.get("gender")
        if raw_sex is None:
            raw_sex = cfg.get("gender") or cfg.get("sex")
        self.sex          = 0 if raw_sex in (0, 2, "0", "2", "female") else 1
        self.display_id   = int(profile.get("display_id", 0))

        # P2-5: بصمة الجهاز الثابتة (Device Fingerprint Binding)
        # تُبنى مرة واحدة من accounts.json وتبقى ثابتة طوال دورة حياة البوت
        device = cfg.get("device", {})
        self._fingerprint: DeviceFingerprint = fingerprint_manager.get(name, device)

        # حقول الجهاز مشتقة مباشرة من البصمة (ثابتة — لا تتغير أبداً)
        self.device_id        = self._fingerprint.device_id
        self.lang             = self._fingerprint.lang
        self.sys_language     = self._fingerprint.sys_language
        self.sys_country_code = self._fingerprint.sys_country_code
        self.sim_country_code = self._fingerprint.sim_country_code
        self.isp_country_code = self._fingerprint.isp_country_code
        self.user_agent       = self._fingerprint.user_agent

        # حالة الجلسة
        self.current_room_id: Optional[str] = cfg.get("session", {}).get("room_id")

        # Circuit Breaker خاص بهذا البوت
        self._breaker = CircuitBreaker(name=f"async_{name}")

        # مصنع جلسات TLS (P2-3) — محاكاة بصمة OkHttp/Android
        self._tls_factory = TLSSessionFactory(
            TLSSessionConfig(
                impersonate=_BEST_IMPERSONATE_TARGET,
                timeout=_DEFAULT_TIMEOUT,
            )
        )

        # جلسة HTTP (تُنشأ في open())
        self._session: Any = None
        self._backend: str = _HTTP_BACKEND
        self._lock = asyncio.Lock()
        self._refresh_lock = asyncio.Lock()
        self._last_token_refresh: float = 0.0

    # ── إدارة دورة حياة الجلسة ──────────────────────────────────────────────

    async def open(self) -> None:
        """فتح جلسة HTTP غير المتزامنة مع محاكاة TLS (P2-3) واسترداد الجلسة (P2-6)."""
        async with self._lock:
            if self._session is not None:
                return  # الجلسة مفتوحة بالفعل

            # P2-3: استخدام TLSSessionFactory لإنشاء الجلسة بالبصمة الصحيحة
            if self._backend == "curl_cffi":
                # curl_cffi: محاكاة TLS كاملة عبر TLSSessionFactory
                self._session = self._tls_factory.create_async_session(
                    proxy=self._proxy,
                    bot_name=self.name,
                )
            elif self._backend == "httpx":
                proxies = {"http://": self._proxy, "https://": self._proxy} if self._proxy else None
                self._session = _httpx.AsyncClient(  # type: ignore[name-defined]
                    proxies=proxies,
                    timeout=_httpx.Timeout(_DEFAULT_TIMEOUT),  # type: ignore[name-defined]
                    http2=True,
                )
            else:
                # requests-in-thread fallback: TLSSessionFactory تُضيف SSL Context مُحسَّن
                self._session = self._tls_factory.create_sync_session(
                    proxy=self._proxy,
                    bot_name=self.name,
                )

            logger.info(
                "AsyncNikoClient: جلسة HTTP مفتوحة",
                bot=self.name,
                backend=self._backend,
                tls_quality=self._tls_factory.quality_label,
                proxy="✓" if self._proxy else "✗",
            )

            # P2-6: استرداد حالة الجلسة المحفوظة من SQLite
            saved_state = session_store.load(self.name)
            if saved_state:
                restore_session_state(self, saved_state)
            else:
                logger.debug(
                    "AsyncNikoClient: لا توجد جلسة محفوظة — سيبدأ بحالة جديدة",
                    bot=self.name,
                )

    async def close(self) -> None:
        """إغلاق جلسة HTTP، حفظ الحالة في SQLite (P2-6)، وتحرير الموارد."""
        async with self._lock:
            if self._session is None:
                return

            # P2-6: حفظ حالة الجلسة في SQLite قبل الإغلاق
            if self.token and self.user_id:
                state = build_session_state(self)
                session_store.save(self.name, state)
            else:
                logger.debug(
                    "AsyncNikoClient: تخطي حفظ الجلسة — بيانات المصادقة مفقودة",
                    bot=self.name,
                )

            try:
                if self._backend == "curl_cffi":
                    await self._session.close()
                elif self._backend == "httpx":
                    await self._session.aclose()
                else:
                    self._session.close()
            except Exception as e:
                logger.warning("خطأ أثناء إغلاق الجلسة", bot=self.name, error=str(e))
            finally:
                self._session = None
                logger.info("AsyncNikoClient: جلسة HTTP مغلقة وحالتها محفوظة", bot=self.name)

    async def __aenter__(self) -> "AsyncNikoClient":
        await self.open()
        return self

    async def __aexit__(self, *_: Any) -> None:
        await self.close()

    # ── الدالة المركزية للاتصال بـ API ───────────────────────────────────────

    async def call(
        self,
        module:  str,
        app_id:  str,
        method:  str,
        params:  Optional[dict] = None,
        timeout: float = _DEFAULT_TIMEOUT,
        _is_refresh: bool = False,
    ) -> AsyncNikoResponse:
        """
        الدالة المركزية لجميع استدعاءات API — نسخة غير متزامنة.
        جميع الأخطاء تُعالج بشكل موحد ولا تُنهي الكوروتين أبداً.
        التشفير يعمل في asyncio.to_thread() لمنع تجميد event loop.

        Args:
            module:  قيمة header:module  (مثل "vivalive-activity").
            app_id:  قيمة header:appId   (مثل "v.acti.receiveRoomRedPacket").
            method:  قيمة header:method  (مثل "receiveRoomRedPacket").
            params:  بيانات إضافية تُدمج في business{}.
            timeout: مهلة الاتصال بالثانية.

        Returns:
            AsyncNikoResponse يحتوي على نتيجة الطلب.
        """
        if self._session is None:
            await self.open()

        extra = params or {}
        token_before_call = self.token

        # ── P2-2: التشفير في خيط منفصل (CPU-bound) ──────────────────────────
        try:
            encrypted_body, _ts, headers = await asyncio.to_thread(
                _build_payload_sync, self, module, app_id, method, extra
            )
        except Exception as enc_err:
            logger.error("فشل تشفير الحمولة", bot=self.name, method=method, error=str(enc_err))
            return AsyncNikoResponse({"code": -10, "success": False, "message": f"فشل التشفير: {enc_err}"})

        # ── إرسال الطلب مع حماية circuit breaker ──────────────────────────────
        last_error: Optional[Exception] = None

        for attempt in range(_MAX_RETRIES + 1):
            try:
                if not self._breaker.can_execute():
                    logger.warning(
                        "قاطع الدائرة مفتوح — رفض الطلب",
                        bot=self.name, module=module, method=method,
                        state=self._breaker.state.value,
                    )
                    return AsyncNikoResponse({
                        "code": -3, "success": False,
                        "message": f"قاطع الدائرة '{self._breaker.name}' مفتوح",
                    })

                raw_text = await self._post(encrypted_body, headers, timeout)

                # ── P2-2: فك التشفير في خيط منفصل (CPU-bound) ───────────────
                try:
                    parsed = await asyncio.to_thread(_decrypt_response_sync, raw_text)
                    self._breaker.record_success()

                    # P4-3: اعتراض كود الخطأ 4001 وتجديد التوكن تلقائياً
                    if isinstance(parsed, dict) and parsed.get("code") == 4001 and not _is_refresh:
                        logger.warning(
                            "⚠️ كود 4001: الجلسة منتهية — محاولة التجديد التلقائي الفوري",
                            bot=self.name,
                            method=method,
                        )
                        async with self._refresh_lock:
                            if self.token != token_before_call:
                                logger.info("تم تجديد التوكن بواسطة طلب متزامن آخر، إعادة المحاولة...", bot=self.name)
                                return await self.call(module, app_id, method, params, timeout, _is_refresh=True)

                            refreshed = await self.refresh_token()
                            if refreshed:
                                logger.info("إعادة إرسال الطلب الأصلي بعد نجاح التجديد التلقائي ⚡", bot=self.name, method=method)
                                return await self.call(module, app_id, method, params, timeout, _is_refresh=True)

                    return AsyncNikoResponse(parsed)
                except (ValueError, Exception) as dec_err:
                    logger.warning(
                        "فشل فك تشفير استجابة API — محاولة JSON مباشر",
                        bot=self.name, method=method, error=str(dec_err),
                        raw_preview=raw_text[:200],
                    )
                    # محاولة تحليل الاستجابة كـ JSON مباشر (استجابات الخطأ غير المشفرة)
                    try:
                        parsed = json.loads(raw_text)
                        self._breaker.record_success()

                        if isinstance(parsed, dict) and parsed.get("code") == 4001 and not _is_refresh:
                            logger.warning(
                                "⚠️ كود 4001: الجلسة منتهية (JSON صريح) — محاولة التجديد التلقائي الفوري",
                                bot=self.name,
                                method=method,
                            )
                            async with self._refresh_lock:
                                if self.token != token_before_call:
                                    return await self.call(module, app_id, method, params, timeout, _is_refresh=True)
                                refreshed = await self.refresh_token()
                                if refreshed:
                                    return await self.call(module, app_id, method, params, timeout, _is_refresh=True)

                        return AsyncNikoResponse(parsed)
                    except Exception:
                        return AsyncNikoResponse({
                            "code": -2, "success": False,
                            "message": f"فشل تحليل الاستجابة: {dec_err}",
                        })

            except CircuitBreakerOpenError:
                return AsyncNikoResponse({
                    "code": -3, "success": False,
                    "message": f"قاطع الدائرة '{self._breaker.name}' مفتوح",
                })

            except Exception as conn_err:
                last_error = conn_err
                # لا نسجّل الفشل داخل كل retry — ننتظر نفاذ جميع المحاولات
                # (تسجيل فشل واحد فقط لكل طلب، وليس لكل محاولة retry)
                logger.error(
                    "خطأ اتصال في استدعاء API",
                    bot=self.name, module=module, method=method,
                    attempt=attempt + 1, max_retries=_MAX_RETRIES + 1,
                    error=str(conn_err),
                )
                if attempt < _MAX_RETRIES:
                    await asyncio.sleep(_BACKOFF_FACTOR * (attempt + 1))
                    continue

        # نفدت جميع المحاولات — سجّل فشلاً واحداً فقط في القاطع
        if last_error is not None:
            self._breaker.record_failure()

        return AsyncNikoResponse({
            "code": -4, "success": False,
            "message": f"فشل الاتصال بعد {_MAX_RETRIES + 1} محاولة: {last_error}",
        })
    async def _post(self, body: str, headers: dict[str, str], timeout: float) -> str:
        """
        إرسال طلب POST الفعلي عبر backend المتاح.
        يُحدِّث clock_sync من رأس Date في الاستجابة.

        Args:
            body: جسم الطلب المشفر.
            headers: رؤوس HTTP.
            timeout: مهلة الاتصال.

        Returns:
            نص الاستجابة الخام.
        """
        if self._backend == "curl_cffi":
            resp = await self._session.post(self.base_url, data=body, headers=headers, timeout=timeout)
            self._sync_clock(resp.headers.get("Date"))
            return resp.text

        elif self._backend == "httpx":
            resp = await self._session.post(self.base_url, content=body.encode(), headers=headers, timeout=timeout)
            self._sync_clock(resp.headers.get("Date"))
            return resp.text

        else:
            # requests في asyncio.to_thread (fallback)
            def _do_post() -> str:
                r = self._session.post(self.base_url, data=body, headers=headers, timeout=timeout)
                self._sync_clock(r.headers.get("Date"))
                return r.text
            return await asyncio.to_thread(_do_post)

    @staticmethod
    def _sync_clock(date_header: Optional[str]) -> None:
        """تحديث مزامنة الساعة من رأس Date في استجابة HTTP."""
        if date_header:
            try:
                clock_sync.update_from_response(date_header)
            except Exception:
                pass

    # ── P4-3: التجديد التلقائي للتوكن (Auto Token Refresh) ───────────────────

    async def refresh_token(self) -> bool:
        """
        تجديد توكن المصادقة للجلسة المنتهية (P4-3 Auto Token Refresh).
        الميثود في أندرويد: ApiUser.refreshToken (v.u.refreshToken).
        """
        logger.info("AsyncNikoClient: محاولة استدعاء refreshToken...", bot=self.name)
        try:
            resp = await self.call(
                module="vivalive-user",
                app_id="v.u.refreshToken",
                method="refreshToken",
                params={},
                _is_refresh=True,
            )
            if not resp.ok():
                logger.warning(
                    "AsyncNikoClient: فشل تجديد التوكن من السيرفر",
                    bot=self.name,
                    code=resp.code,
                    msg=resp.message,
                )
                return False

            new_token = None
            if isinstance(resp.data, dict):
                new_token = resp.data.get("token") or resp.data.get("accessToken")
            elif isinstance(resp.data, str):
                new_token = resp.data

            if not new_token:
                logger.warning("AsyncNikoClient: استجابة refreshToken خالية من التوكن", bot=self.name)
                return False

            old_token = self.token
            self.token = str(new_token)
            self._last_token_refresh = time.time()

            # 1. تحديث SQLite
            def _update_db() -> None:
                try:
                    from src.infrastructure.database.repositories import AccountRepository, SessionRepository
                    AccountRepository().update(self.name, {"token": self.token})
                    SessionRepository().update(self.name, {"token": self.token})
                except Exception as db_err:
                    logger.debug("تعذر تحديث التوكن في SQLite", bot=self.name, error=str(db_err))

            await asyncio.to_thread(_update_db)

            # 2. تحديث SessionStore
            try:
                state = build_session_state(self)
                session_store.save(self.name, state)
            except Exception as s_err:
                logger.debug("تعذر حفظ الجلسة في session_store", bot=self.name, error=str(s_err))

            # 3. حفظ في accounts.json وملفات الجلسات
            await self._persist_token_to_files(self.token)

            logger.info(
                f"AsyncNikoClient [{self.name}]: ✅ تم تجديد التوكن بنجاح! "
                f"({old_token[:6]}... -> {self.token[:6]}...)"
            )
            return True
        except Exception as e:
            logger.error("AsyncNikoClient: استثناء أثناء تجديد التوكن", bot=self.name, error=str(e))
            return False

    async def _persist_token_to_files(self, new_token: str) -> None:
        """تحديث التوكن الجديد في accounts.json وملف الجلسة بصورة متزامنة وآمنة."""
        def _sync() -> None:
            # تحديث ملف accounts.json
            acc_path = get("paths.accounts_file", "accounts.json")
            if os.path.exists(acc_path):
                try:
                    with open(acc_path, "r", encoding="utf-8") as f:
                        data = json.load(f)
                    updated = False
                    if isinstance(data, list):
                        for acc in data:
                            if acc.get("name") == self.name:
                                acc.setdefault("credentials", {})["token"] = new_token
                                updated = True
                    elif isinstance(data, dict):
                        accs = data.get("accounts", [])
                        for acc in accs:
                            if acc.get("name") == self.name:
                                acc.setdefault("credentials", {})["token"] = new_token
                                updated = True
                    if updated:
                        with open(acc_path, "w", encoding="utf-8") as f:
                            json.dump(data, f, indent=2, ensure_ascii=False)
                except Exception as fe:
                    logger.debug("تعذر تحديث accounts.json", bot=self.name, error=str(fe))

            # تحديث ملف sessions/{name}.json
            sess_dir = get("paths.sessions_dir", "sessions")
            sess_file = os.path.join(sess_dir, f"{self.name}.json")
            if os.path.exists(sess_file):
                try:
                    with open(sess_file, "r", encoding="utf-8") as f:
                        sdata = json.load(f)
                    if isinstance(sdata, dict):
                        sdata["token"] = new_token
                        with open(sess_file, "w", encoding="utf-8") as f:
                            json.dump(sdata, f, indent=2, ensure_ascii=False)
                except Exception as se:
                    logger.debug("تعذر تحديث ملف الجلسة", bot=self.name, error=str(se))

        await asyncio.to_thread(_sync)

    # ── دوال API: غرف ────────────────────────────────────────────────────────

    async def get_popular_rooms(self, page: int = 1, page_size: int = 20) -> AsyncNikoResponse:
        """جلب قائمة الغرف الشائعة — queryPopularRoomInfoList (vivalive-voice-room)."""
        return await self.call(
            "vivalive-voice-room", "v.v.r.queryPopularRoomInfoList", "queryPopularRoomInfoList",
            {"pageNo": page, "pageSize": page_size, "queryFlag": 0, "filter": {}},
        )

    async def get_explore_rooms(self, page: int = 1, page_size: int = 20) -> AsyncNikoResponse:
        """جلب قائمة غرف الاستكشاف — queryExploreRoomInfoList (vivalive-voice-room)."""
        return await self.call(
            "vivalive-voice-room", "v.v.r.queryExploreRoomInfoList", "queryExploreRoomInfoList",
            {"pageNo": page, "pageSize": page_size},
        )

    async def enter_room(self, room_id: str, password: str = "") -> AsyncNikoResponse:
        """
        دخول الغرفة الصوتية — enterRoom (vivalive-voice-room).
        يُحوِّل room_id إلى cname بإضافة '_1' إذا لم يحتوِ على '_'.
        """
        cname = str(room_id)
        if "_" not in cname:
            cname = f"{cname}_1"
        self.current_room_id = str(room_id)
        return await self.call(
            "vivalive-voice-room", "v.v.r.enterRoom", "enterRoom",
            {"cname": cname, "password": password},
        )

    async def leave_room(self, room_id: Optional[str] = None) -> AsyncNikoResponse:
        """
        الخروج النظيف من الغرفة — leaveRoom (vivalive-voice-room).
        إذا لم يُمرَّر room_id يُستخدم current_room_id.
        """
        target = room_id or self.current_room_id
        if not target:
            return AsyncNikoResponse({"code": 200, "success": True, "message": "not in room"})
        cname = str(target)
        if "_" not in cname:
            cname = f"{cname}_1"
        resp = await self.call(
            "vivalive-voice-room", "v.v.r.leaveRoom", "leaveRoom",
            {"cname": cname},
        )
        self.current_room_id = None
        return resp

    async def get_room_info(self, room_id: str) -> AsyncNikoResponse:
        """جلب معلومات غرفة — queryRoomInfo (vivalive-voice-room)."""
        clean_room_id = str(room_id).split("_")[0]
        return await self.call(
            "vivalive-voice-room", "v.v.r.queryRoomInfo", "queryRoomInfo",
            {"roomId": clean_room_id},
        )

    async def query_room_seats(self, room_id: str) -> AsyncNikoResponse:
        """جلب قائمة مقاعد الغرفة وحالة الميكروفونات — queryRoomSeatInfoList (vivalive-voice-room)."""
        clean_room_id = str(room_id).split("_")[0]
        return await self.call(
            "vivalive-voice-room", "v.v.r.queryRoomSeatInfoList", "queryRoomSeatInfoList",
            {"roomId": clean_room_id},
        )

    async def take_mic(
        self,
        room_id: str,
        order_no: int = 1,
        auto_fallback_apply: bool = True,
    ) -> AsyncNikoResponse:
        """
        الصعود إلى المايك وحجز المقعد الصوتي الشاغر — updateSeatInfo (eventType=2001).
        المصدر: RoomSeatInfoKt.java line 24 & NikoRoomViewModel.java line 2362
        لا يتم إرسال targetAppId و targetUserId عند أخذ مقعد شاغر مطابقاً للأندرويد.
        إذا كانت الغرفة في وضع التطبيق/الإشرافي (كود 103041079)، يتم التحويل تلقائياً لطلب صعود (apply_mic 2011).
        """
        clean_room_id = str(room_id).split("_")[0]
        payload = {
            "eventType": 2001,
            "orderNo": int(order_no),
            "roomId": clean_room_id,
        }
        res = await self.call("vivalive-voice-room", "v.v.r.updateSeatInfo", "updateSeatInfo", payload)
        if not res.ok() and res.code == 103041079 and auto_fallback_apply:
            logger.info(f"[{self.name}] الغرفة في وضع التطبيق — تحويل تلقائي لطلب صعود المايك (apply_mic)...")
            return await self.apply_mic(clean_room_id)
        return res

    async def apply_mic(self, room_id: str) -> AsyncNikoResponse:
        """
        تقديم طلب صعود إلى قائمة انتظار المايك للغرف الإشرافية/المقفلة — updateSeatInfo (eventType=2011).
        المصدر: RoomSeatInfoKt.java line 29 & ApplySeatViewModel.java line 241
        """
        clean_room_id = str(room_id).split("_")[0]
        payload = {
            "eventType": 2011,
            "orderNo": 0,
            "roomId": clean_room_id,
        }
        return await self.call("vivalive-voice-room", "v.v.r.updateSeatInfo", "updateSeatInfo", payload)

    async def cancel_apply_mic(self, room_id: str) -> AsyncNikoResponse:
        """
        إلغاء طلب صعود المايك من قائمة الانتظار — updateSeatInfo (eventType=2012).
        المصدر: RoomSeatInfoKt.java line 30
        """
        clean_room_id = str(room_id).split("_")[0]
        payload = {
            "eventType": 2012,
            "orderNo": 0,
            "roomId": clean_room_id,
        }
        return await self.call("vivalive-voice-room", "v.v.r.updateSeatInfo", "updateSeatInfo", payload)

    async def leave_mic(self, room_id: str, order_no: int = 1) -> AsyncNikoResponse:
        """
        النزول من المايك وترك المقعد الصوتي — updateSeatInfo (eventType=2002).
        المصدر: RoomSeatInfoKt.java line 25 & RoomSeatHelper.java line 87
        """
        clean_room_id = str(room_id).split("_")[0]
        payload = {
            "eventType": 2002,
            "orderNo": int(order_no),
            "roomId": clean_room_id,
        }
        return await self.call("vivalive-voice-room", "v.v.r.updateSeatInfo", "updateSeatInfo", payload)

    async def send_gift(
        self,
        goods_id: Union[str, int] = "19123",
        goods_num: int = 1,
        price: Union[str, int] = 40,
        room_id: str = "",
        send_type: int = 0,
        target_user_id: str = "",
        target_app_id: str = AR_APP_ID_PRO,
        target_name: str = "",
        receive_uids: Optional[list] = None,
    ) -> AsyncNikoResponse:
        """
        إرسال هدية في الغرفة الصوتية أو الدردشة — sendGiftVc (vivalive-order).
        المصدر: NikoAppGiftView.java lines 1063-1200
        send_type: 0 (الكل في الغرفة)، 1 (كل المايكات)، 2 (مستلم محدد)، 3 (مقاعد محددة)
        """
        clean_room_id = str(room_id or "").split("_")[0]
        payload: dict[str, Any] = {
            "userId": str(self.user_id),
            "senderNickName": str(self.nickname or self.name),
            "goodsId": str(goods_id),
            "goodsNum": str(goods_num),
            "price": str(price),
            "sendType": int(send_type),
            "roomId": clean_room_id,
            "genderFlag": int(getattr(self, "sex", 1)),
            "identification": 0,
            "isFromBag": False,
        }

        # cname يُرسل فقط في هدايا الدردشة الخاصة (IM) وليس في هدايا الغرف الصوتية
        if not clean_room_id and room_id:
            cname = str(room_id)
            if "_" not in cname:
                cname = f"{cname}_1"
            payload["cname"] = cname

        if send_type == 2:
            payload["receiverUserId"] = str(target_user_id or "")
            payload["receiverAppId"] = str(target_app_id or AR_APP_ID_PRO)
            payload["receiverNickName"] = str(target_name or "")
        elif receive_uids and isinstance(receive_uids, list):
            payload["receiveUids"] = [int(u) for u in receive_uids if str(u).isdigit() or isinstance(u, int)]

        return await self.call("vivalive-order", "v.o.sendGiftVc", "sendGiftVc", payload)

    # ── دوال API: الحقائب (Red Packets) ──────────────────────────────────────

    async def query_packet_config(self, room_id: str) -> AsyncNikoResponse:
        """جلب إعدادات وعداد الحقيبة المحظوظة في الغرفة."""
        return await self.call(
            "vivalive-activity", "v.acti.queryRoomRedPacketConfig",
            "queryRoomRedPacketConfig", {"roomId": str(room_id)},
        )

    async def query_ongoing_packets(self, room_id: str) -> AsyncNikoResponse:
        """
        الاستعلام عن الحقائب النشطة وقائمة الانتظار في الغرفة.
        يعيد: {redPacket, redPacketPool, redPacketRain}
        — queryOngoingRoomRedPacket (vivalive-activity).
        """
        return await self.call(
            "vivalive-activity", "v.acti.queryOngoingRoomRedPacket", "queryOngoingRoomRedPacket",
            {"roomId": str(room_id)},
        )

    async def receive_packet(
        self,
        red_packet_id: str,
        is_message_packet: bool = False,
        public_msg_content: Optional[str] = None,
    ) -> AsyncNikoResponse:
        """
        استلام الحقيبة المحظوظة (receiveRoomRedPacket).

        Args:
            red_packet_id: معرف الحقيبة.
            is_message_packet: هل تشترط الحقيبة إرسال رسالة (conditionType=2)؟
            public_msg_content: محتوى الرسالة المطلوبة (للحقائب من نوع message).
        """
        import json as _json
        params: dict = {"redPacketId": str(red_packet_id)}
        if is_message_packet:
            params["extraUserInfo"] = _json.dumps(self._extra_user_info(), ensure_ascii=False)
            if public_msg_content:
                params["publicMsgContent"] = str(public_msg_content)
        return await self.call(
            "vivalive-activity", "v.acti.receiveRoomRedPacket",
            "receiveRoomRedPacket", params,
        )

    async def submit_rain(
        self,
        room_id: str,
        red_packet_id: str,
        clicks: int = 55,
    ) -> AsyncNikoResponse:
        """إرسال نتيجة المطر المحظوظ (submitRoomRedPacketRainData)."""
        return await self.call(
            "vivalive-activity", "v.acti.submitRoomRedPacketRainData",
            "submitRoomRedPacketRainData",
            {"roomId": str(room_id), "redPacketId": str(red_packet_id), "validClickNum": clicks},
        )

    async def query_rain_result(
        self,
        room_id: str,
        red_packet_id: str,
    ) -> AsyncNikoResponse:
        """الاستعلام عن نتيجة المطر المحظوظ — queryUserRedPacketRainReceiveResult (vivalive-activity)."""
        return await self.call(
            "vivalive-activity", "v.acti.queryUserRedPacketRainReceiveResult",
            "queryUserRedPacketRainReceiveResult",
            {"roomId": str(room_id), "redPacketId": str(red_packet_id)},
        )

    async def query_packet_record(
        self,
        page_no: int = 1,
        page_size: int = 10,
    ) -> AsyncNikoResponse:
        """سجل الحقائب المستلمة — queryUserReceiveRecord (vivalive-activity)."""
        return await self.call(
            "vivalive-activity", "v.acti.queryUserReceiveRecord",
            "queryUserReceiveRecord",
            {"pageNo": page_no, "pageSize": page_size},
        )

    # ── دوال API: الحساب والرصيد ─────────────────────────────────────────────

    async def get_balance(self) -> AsyncNikoResponse:
        """جلب جميع أرصدة الحساب (ذهب، فاصوليا، عملات ألعاب) — queryUserAllCurrencyBalances."""
        return await self.call(
            "vivalive-account", "v.ac.queryUserAllCurrencyBalances", "queryUserAllCurrencyBalances", {},
        )

    async def send_room_message(self, room_id: str, content: str, content_type: int = 1) -> AsyncNikoResponse:
        """إرسال رسالة في الشات العام للغرفة — sendMsg (vivalive-voice-room)."""
        return await self.call(
            "vivalive-voice-room", "v.v.r.sendMsg", "sendMsg",
            {"roomId": str(room_id), "content": str(content), "contentType": content_type},
        )

    async def follow_anchor(self, anchor_app_id: str, anchor_user_id: str) -> AsyncNikoResponse:
        """
        متابعة مذيع — followAnchor (vivalive-anchor).
        يُستخدم لاستيفاء شرط conditionType=1 قبل استلام الحقيبة.
        """
        return await self.call(
            "vivalive-anchor", "v.a.followAnchor", "followAnchor",
            {"anchorAppId": str(anchor_app_id), "anchorUserId": str(anchor_user_id)},
        )

    async def notify_online(self, online: int = 2) -> AsyncNikoResponse:
        """
        إشعار السيرفر بحالة الاتصال (متصل أونلاين / غير متصل)
        المصدر: ApiAnchor.java (v.a.anchorNotifyOnOrOffLine)
        online: 2 = متصل (Online)، 1 = غير متصل / خامل
        """
        return await self.call(
            "vivalive-anchor",
            "v.a.anchorNotifyOnOrOffLine",
            "anchorNotifyOnOrOffLine",
            {"online": int(online)},
        )

    # ── دوال API: إدارة الحساب والملف الشخصي والوكالة (Profile & Agency) ──────

    async def get_my_profile(self) -> AsyncNikoResponse:
        """
        جلب بيانات الحساب الشاملة (الملف الشخصي، الأرصدة، المستويات، والوكالة)
        المصدر: ApiAggregation.java (queryAggregationMyHomeV2)
        """
        return await self.call(
            "vivalive-aggregation",
            "v.ag.queryAggregationMyHomeV2",
            "queryAggregationMyHomeV2",
            {"categories": "0"}
        )

    async def get_account_security_info(self) -> AsyncNikoResponse:
        """
        جلب معلومات أمان الحساب (الهاتف المرتبط، كود الدولة، حالة الحساب)
        المصدر: ApiUser.java (queryUserAccountInfo)
        """
        return await self.call(
            "user",
            "v.u.queryUserAccountInfo",
            "queryUserAccountInfo",
            {}
        )

    async def update_user_profile(
        self,
        nickname: Optional[str] = None,
        head_img: Optional[str] = None,
        sex: Optional[int] = None,
        country_code: Optional[str] = None,
        profile: Optional[str] = None,
        birthday: Optional[str] = None,
    ) -> AsyncNikoResponse:
        """
        تحديث بيانات الملف الشخصي (الاسم، الصورة، الجنس، الدولة، النبذة، تاريخ الميلاد)
        المصدر: ApiUser.java (updateUser)
        """
        payload: dict[str, Any] = {"userId": self.user_id}
        if nickname is not None:
            payload["nickname"] = nickname
        if head_img is not None:
            payload["headImg"] = head_img
        if sex is not None:
            payload["sex"] = int(sex)
        if country_code is not None:
            payload["countryCode"] = country_code
        if profile is not None:
            payload["profile"] = profile
        if birthday is not None:
            payload["birthday"] = birthday

        resp = await self.call(
            "user",
            "v.u.updateUser",
            "updateUser",
            payload
        )
        if resp.ok():
            if nickname:
                self.nickname = nickname
            if head_img:
                self.head_img = head_img
            if sex is not None:
                self.sex = int(sex)
        return resp

    async def update_user_sex(self, sex: int) -> AsyncNikoResponse:
        """
        تحديث جنس المستخدم رسمياً في Niko (0 = أنثى، 1 = ذكر)
        المصدر: ApiUser.java (updateUserSex: module=user, appId=v.u.updateUserSex, method=updateUserSex)
        """
        resp = await self.call(
            "user",
            "v.u.updateUserSex",
            "updateUserSex",
            {"sex": int(sex)}
        )
        if resp.ok():
            self.sex = int(sex)
        return resp

    async def update_avatar(self, head_img: str) -> AsyncNikoResponse:
        """
        تحديث الصورة الشخصية للحساب
        المصدر: ApiUser.java (updateUserAvatar)
        """
        resp = await self.call(
            "user",
            "v.u.updateUser",
            "updateUser",
            {
                "userId": self.user_id,
                "headImg": head_img,
                "verifyHeadImg": False,
                "changeHeadImg2UnVerify": True
            }
        )
        if resp.ok():
            self.head_img = head_img
        return resp

    async def check_agency_bind(self) -> AsyncNikoResponse:
        """
        فحص هل الحساب مرتبط بوكالة مسبقاً وجلب بياناتها
        المصدر: ApiGuild / checkBindAgency
        """
        return await self.call(
            "vivalive-guild",
            "v.guild.checkBindAgency",
            "checkBindAgency",
            {"userId": self.user_id, "uid": str(self.uid or "")}
        )

    async def query_agency_info(self, agency_id: str) -> AsyncNikoResponse:
        """
        الاستعلام عن بيانات الوكالة قبل الانضمام إليها
        المصدر: ApiGuild / queryAgency4H5
        """
        return await self.call(
            "vivalive-guild",
            "v.g.queryAgency4H5",
            "queryAgency4H5",
            {"agencyDisplayId": str(agency_id).strip()}
        )

    async def apply_agency(self, agency_id: str, whatsapp: str = "") -> AsyncNikoResponse:
        """
        تقديم طلب الانضمام إلى وكالة
        المصدر: ApiGuild / applyGuild
        """
        return await self.call(
            "vivalive-guild",
            "v.g.applyGuild",
            "applyGuild",
            {
                "agencyDisplayId": str(agency_id).strip(),
                "agencyUid": "",
                "whatsapp": whatsapp.strip(),
                "userId": self.user_id,
                "uid": str(self.uid or ""),
                "fromKyc": False,
                "bdDisplayId": ""
            }
        )

    async def bind_invite_code(self, invite_code: str) -> AsyncNikoResponse:
        """
        ربط كود دعوة بالحساب الحالي
        المصدر: ApiAnchor (searchUser) + ApiStatistic (inviteBind)
        """
        clean_code = str(invite_code).strip()
        search_res = await self.search_user(clean_code)
        if not search_res.ok() or not search_res.data:
            return AsyncNikoResponse({"code": 404, "success": False, "message": "رمز الدعوة غير صحيح أو لم يتم العثور على الحساب", "data": None})

        data = search_res.data
        target_info = data.get("userInfo") if isinstance(data, dict) and "userInfo" in data else data
        inviter_uid = str(target_info.get("uid") or target_info.get("id") or clean_code)

        return await self.call(
            "vivalive-statistic",
            "v.statis.inviteBind",
            "inviteBind",
            {
                "inviterUid": inviter_uid,
                "inviteSource": 1
            }
        )

    # ── منشورات الحساب واللحظات (Moments & Posts) ─────────────────────────
    async def create_moment(
        self,
        content: str = "",
        images: Optional[List[str]] = None,
        pic_size: Optional[List[Dict[str, Any]]] = None,
    ) -> AsyncNikoResponse:
        """
        نشر ومشاركة منشور جديد للحساب (صورة أو صورة مع نص)
        المصدر: ApiRelation.java (v.re.createMoment / createMoment)
        المتطلب الأساسي: لا يقبل المنشور نصاً فقط، يجب توفر صورة واحدة على الأقل.
        """
        img_list = images or []
        if not img_list:
            return AsyncNikoResponse({
                "code": 1000001,
                "success": False,
                "message": "لا يمكن نشر منشور بدون صورة، يرجى اختيار صورة واحدة على الأقل",
                "data": None,
            })

        sizes = pic_size or [{"width": 800, "height": 800} for _ in img_list]
        payload = {
            "userId": self.user_id,
            "content": str(content or "").strip(),
            "images": json.dumps(img_list, ensure_ascii=False),
            "picSize": json.dumps(sizes, ensure_ascii=False),
            "openLocationFlag": False,
            "video": "",
            "mvDuration": 0,
        }
        return await self.call(
            "vivalive-relation",
            "v.re.createMoment",
            "createMoment",
            payload,
        )

    async def query_my_moments(self, page_no: int = 1, page_size: int = 20) -> AsyncNikoResponse:
        """الاستعلام عن منشورات الحساب الحالي"""
        return await self.call(
            "vivalive-relation",
            "v.re.queryMyMoment",
            "queryMyMoment",
            {
                "userId": self.user_id,
                "pageNo": int(page_no),
                "pageSize": int(page_size),
            },
        )

    async def delete_moment(self, moment_id: str) -> AsyncNikoResponse:
        """حذف منشور للحساب الحالي"""
        return await self.call(
            "vivalive-relation",
            "v.re.deleteMoment",
            "deleteMoment",
            {
                "userId": self.user_id,
                "momentId": str(moment_id).strip(),
            },
        )

    async def like_moment(self, moment_id: str) -> AsyncNikoResponse:
        """الإعجاب بمنشور"""
        return await self.call(
            "vivalive-relation",
            "v.re.likeMoment",
            "likeMoment",
            {
                "userId": self.user_id,
                "momentId": str(moment_id).strip(),
            },
        )

    async def cancel_like_moment(self, moment_id: str) -> AsyncNikoResponse:
        """إلغاء الإعجاب بمنشور"""
        return await self.call(
            "vivalive-relation",
            "v.re.cancelLike",
            "cancelLike",
            {
                "userId": self.user_id,
                "momentId": str(moment_id).strip(),
            },
        )

    # ── دوال مساعدة ──────────────────────────────────────────────────────────

    def _extra_user_info(self) -> dict:
        """معلومات المستخدم الإضافية لحقائب الرسائل."""
        return {
            "userId":      self.user_id,
            "nickname":    self.nickname,
            "headImg":     self.head_img,
            "sex":         self.sex,
            "countryCode": self.country_code,
            "displayId":   self.display_id,
        }

    def __repr__(self) -> str:
        return f"AsyncNikoClient(name={self.name!r}, uid={self.uid}, backend={self._backend!r})"
