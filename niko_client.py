#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════════════════════╗
║         niko_client.py — مكتبة Niko Party المركزية الموحدة          ║
║      المرجع الوحيد للاتصال بالخادم لجميع سكربتات المشروع           ║
╠══════════════════════════════════════════════════════════════════════╣
║  الاستخدام:                                                         ║
║                                                                     ║
║  from niko_client import NikoClient, load_accounts                  ║
║                                                                     ║
║  # تحميل حساب واحد بالاسم                                          ║
║  acc = load_accounts("bot1")                                        ║
║  acc.enter_room("12345")                                            ║
║                                                                     ║
║  # تحميل جميع الحسابات الممكّنة                                     ║
║  accounts = load_accounts()        # list                           ║
║  accounts = load_accounts("bot1")  # NikoClient واحد               ║
║  accounts = load_accounts("bot1", "bot2")  # list من اثنين         ║
╚══════════════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import json
import os
import hashlib
import base64
import time
import random
import threading
import requests
from requests.adapters import HTTPAdapter
from urllib3.util import Retry
from datetime import datetime, timezone
from typing import Optional, Union, Any
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives import padding as sym_padding

# ─── إعدادات النظام من config/settings.yaml ──────────────────────────────────
from config.settings import settings, get
from src.utils.clock_sync import clock_sync
from src.utils.circuit_breaker import CircuitBreaker, CircuitBreakerOpenError
from src.utils.logger import logger

_HERE         = os.path.dirname(os.path.abspath(__file__))
ACCOUNTS_FILE = get("paths.accounts_file", os.path.join(_HERE, "accounts.json"))
SESSIONS_DIR  = get("paths.sessions_dir", os.path.join(_HERE, "sessions"))  # مجلد ملفات الجلسات الفردية


def _session_file(bot_name: str) -> str:
    """مسار ملف الجلسة الخاص بالبوت:  sessions/bot5.json"""
    os.makedirs(SESSIONS_DIR, exist_ok=True)
    return os.path.join(SESSIONS_DIR, f"{bot_name.lower()}.json")


def _load_session(bot_name: str) -> dict:
    """تحميل ملف الجلسة الخاص بالبوت (أو dict فارغ لو لا يوجد)"""
    path = _session_file(bot_name)
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {}

# ─── ثوابت بروتوكول Niko Party (مشروع الهند — api.nikoparty.com حصراً) ───────
API_BASE_URL   = get("api.base_url", "https://api.nikoparty.com/")
API_INDIA_URL  = get("api.india_url", "https://api.nikoparty.com/")

PUBLIC_KEY     = get("crypto.public_key", "A9LAMhY/PHA9tcPC")
BODY_SECRET    = get("crypto.body_secret", "58df15b922e44225")
BODY_KEY       = get("crypto.body_key", "62294dd9")
APP_KEY        = get("crypto.app_key", "12001401")
HEADER_APP_KEY = get("crypto.header_app_key", "vivalive")
RTC_TYPE       = get("crypto.rtc_type", "dubbo")
PRODUCT_ID     = get("crypto.product_id", "310")
IN_APP_ID_PRO  = get("crypto.in_app_id_pro", "d11e50d1-a444-4d10-a215-e7e7bb25fda1")
AR_APP_ID_PRO  = IN_APP_ID_PRO  # في مشروع الهند: المعرف الافتراضي هو الهند حصراً

# ─── ثوابت التطبيقات المدعومة (Niko Party India & Taka Lite) ──────────────────
NIKO_PACKAGE_NAME   = "com.niko.party"
NIKO_APP_ID         = IN_APP_ID_PRO
NIKO_APP_SECRET     = "S5o0L7oaBIMXhcA8P21A3cL6tLd4vOl57acL3bpA1rm0j5H0hvtSNuj1uF9BtNEW"
NIKO_API_BASE_URL   = "https://api.nikoparty.com/"

TAKALITE_PACKAGE_NAME = "com.takalite.kyhwk"
TAKALITE_APP_ID       = "82d5a44d-354d-4075-9f9c-e78f83816cd6"
TAKALITE_APP_SECRET   = "Y0seb21BVj9215j4J1gA5EoMGPl98dkPbT1GhpK3LO5Jp00exHj1J7yBpqPQt19q"
TAKALITE_API_BASE_URL = "https://api.takalite.me/"


# ─── طبقة التشفير (AES ECB + MD5 Sign) ──────────────────────────────────────
def _aes_encrypt(key: str, plaintext: str) -> str:
    """AES-128-ECB / PKCS5Padding encrypt (encryptByAES in AesUtils.java)"""
    k = key.encode("utf-8")
    padder = sym_padding.PKCS7(128).padder()
    data = padder.update(plaintext.encode("utf-8")) + padder.finalize()
    cipher = Cipher(algorithms.AES(k), modes.ECB())
    enc = cipher.encryptor()
    ct = enc.update(data) + enc.finalize()
    return base64.b64encode(ct).decode("utf-8").replace("\r", "").replace("\n", "")


def _aes_decrypt(key: str, ciphertext_b64: str) -> str:
    """AES-128-ECB / PKCS5Padding decrypt (decryptByAES in AesUtils.java)"""
    k = key.encode("utf-8")
    ct = base64.b64decode(ciphertext_b64)
    cipher = Cipher(algorithms.AES(k), modes.ECB())
    dec = cipher.decryptor()
    padded = dec.update(ct) + dec.finalize()
    unpadder = sym_padding.PKCS7(128).unpadder()
    return (unpadder.update(padded) + unpadder.finalize()).decode("utf-8")


def _sign(method: str, module: str, timestamp: str, encrypted_body: str) -> str:
    """
    MD5 sign — دالة getSign في NikoRequestInterceptor.java:
      content{body}method{method}module{enc_module}rpcType{rpc}timestamp{ts}{appKey}
    """
    encrypted_module = _aes_encrypt(PUBLIC_KEY, module)
    raw = (
        f"content{encrypted_body}"
        f"method{method}"
        f"module{encrypted_module}"
        f"rpcType{RTC_TYPE}"
        f"timestamp{timestamp}"
        f"{HEADER_APP_KEY}"
    )
    return hashlib.md5(raw.encode("utf-8")).hexdigest().upper()


def _update_clock_sync(resp) -> None:
    """
    استخراج رأس Date من استجابة HTTP وتحديث مزامنة الساعة (clock_sync).
    يُستدعى في كل استجابة ناجحة من NikoClient.call للحفاظ على Δt محدثاً.
    """
    try:
        date_header = resp.headers.get("Date")
        if date_header:
            clock_sync.update_from_response(date_header)
    except Exception:
        pass  # لا يُنهي السكربت عند فشل تحديث الساعة


# ─── طبقة الاستجابة ─────────────────────────────────────────────────────────
class NikoResponse:
    """غلاف موحد لاستجابة NikoApiResult من الخادم"""
    def __init__(self, raw: Any):
        # حفظ الاستجابة الأصلية (dict, str, list, ...) للتشخيص
        self._raw = raw

        # إذا كانت الاستجابة نصاً، نحاول تحويلها لـ JSON dict
        parsed = raw
        if isinstance(raw, str):
            try:
                p = json.loads(raw)
                if isinstance(p, dict):
                    parsed = p
            except Exception:
                pass

        if isinstance(parsed, dict):
            self.code      = int(parsed.get("code", -1))
            self.success   = bool(parsed.get("success", False)) and self.code == 200
            self.message   = str(parsed.get("message", ""))
            self.data      = parsed.get("data")
            self.items     = parsed.get("items") or []
            self.total     = int(parsed.get("totalCount", 0))
        else:
            # الخادم أعاد استجابة غير معرّفة (string/list/None) بدلاً من قاموس
            self.code      = -1
            self.success   = False
            self.message   = f"استجابة غير متوقعة من السيرفر (النوع: {type(raw).__name__})"
            self.data      = raw
            self.items     = []
            self.total     = 0

    def ok(self) -> bool:
        return self.success

    def __repr__(self) -> str:
        return f"NikoResponse(code={self.code}, success={self.success}, message={self.message!r})"

    def to_dict(self) -> dict:
        return self._raw


# ─── عميل الحساب الفردي NikoClient ──────────────────────────────────────────
class NikoClient:
    """
    يمثّل حساباً واحداً في تطبيق Niko Party ويوفر جميع عمليات API
    الضرورية كطبقة موحدة تُستخدم بواسطة أي سكربت في المشروع.
    """

    def __init__(self, name: str, cfg: dict, base_url: str = API_BASE_URL):
        self.name     = name
        self._cfg     = cfg
        self.base_url = base_url

        # بيانات الاعتماد (credentials)
        creds = cfg.get("credentials", {})
        self.user_id = str(creds.get("user_id", ""))
        self.uid     = int(creds.get("uid", 0))
        self.token   = str(creds.get("token", ""))
        self.app_id  = str(creds.get("app_id", AR_APP_ID_PRO))
        self.app_name = str(cfg.get("app_name") or creds.get("app_name") or ("takalite" if self.app_id == TAKALITE_APP_ID else "niko"))
        if self.app_name == "takalite" and base_url == API_BASE_URL:
            self.base_url = TAKALITE_API_BASE_URL

        # بيانات الملف الشخصي (profile)
        profile = cfg.get("profile", {})
        self.nickname    = str(profile.get("nickname", name))
        self.head_img    = str(profile.get("head_img", ""))
        self.role        = str(profile.get("role", "0"))
        self.level       = int(profile.get("level", 1))
        self.charm_level = int(profile.get("charm_level", 0))
        self.rich_level  = int(profile.get("rich_level", 0))
        self.country_code = str(profile.get("country_code", "SA"))
        raw_sex = profile.get("sex") if profile.get("sex") is not None else profile.get("gender")
        if raw_sex is None:
            raw_sex = cfg.get("gender") or cfg.get("sex")
        self.sex         = 0 if raw_sex in (0, 2, "0", "2", "female") else 1
        self.display_id  = int(profile.get("display_id", 0))
        self.agency_id   = str(profile.get("agency_id", ""))
        self.agency_name = str(profile.get("agency_name", ""))

        # بيانات الجهاز (device)
        device = cfg.get("device", {})
        self.device_id       = str(device.get("device_id", f"dev_{name}_{self.uid}"))
        self.lang            = str(device.get("lang", "ar"))
        self.sys_language    = str(device.get("sys_language", "ar"))
        self.sys_country_code = str(device.get("sys_country_code", "SA"))
        self.sim_country_code = str(device.get("sim_country_code", "sa"))
        self.isp_country_code = str(device.get("isp_country_code", "sa"))

        # حالة الجلسة الحالية
        self.current_room_id: Optional[str] = cfg.get("session", {}).get("room_id")

        # قاطع دائرة مستقل لكل حساب (بدلاً من default_breaker المشترك)
        # يمنع انتشار أخطاء حساب واحد إلى باقي الحسابات
        self._breaker = CircuitBreaker(name=f"client_{name}")

        self._session = requests.Session()
        adapter = HTTPAdapter(
            pool_connections=int(get("api.pool_connections", 25)),
            pool_maxsize=int(get("api.pool_maxsize", 25)),
            max_retries=Retry(
                total=int(get("api.max_retries", 2)),
                backoff_factor=float(get("api.backoff_factor", 0.2)),
                status_forcelist=get("api.status_forcelist", [500, 502, 503, 504]),
                raise_on_status=False
            )
        )
        self._session.mount("https://", adapter)
        self._session.mount("http://", adapter)

    # ── بناء الطلبات ──────────────────────────────────────────────────────────
    def _build_payload(self, module: str, app_id: str, method: str, extra: dict) -> tuple[str, str, dict]:
        """
        يبني جسم الطلب الثلاثي (baseParams + business + userAuth)
        ويشفره ويحسب التوقيع.
        يعيد: (encrypted_body, timestamp, headers_dict)
        """
        timestamp = str(int(time.time() * 1000))

        base_params = {
            "appId"        : self.app_id,
            "packageAppId" : "",
            "appKey"       : APP_KEY,
            "lang"         : self.lang,
            "device"       : self.device_id,
            "debug"        : "false",
            "openVpn"      : "false",
            "phoneState"   : "0",
            "sysLanguage"  : self.sys_language,
            "sysCountryCode": self.sys_country_code,
            "simCountryCode": self.sim_country_code,
            "ispCountryCode": self.isp_country_code,
            "gps_adid"     : "",
            "lat"          : "",
            "lng"          : ""
        }

        user_auth = {
            "appId"  : self.app_id,
            "device" : self.device_id,
            "userId" : self.user_id,
            "token"  : self.token
        }

        business = {
            "productId"   : PRODUCT_ID,
            "appKey"      : APP_KEY,
            "deviceId"    : self.device_id,
            "device"      : self.device_id,
            "packageAppId": "",
            "lang"        : self.lang,
            "appId"       : self.app_id,
            "userId"      : self.user_id,
            "uid"         : self.uid
        }
        business.update(extra)

        payload_str    = json.dumps({"baseParams": base_params, "business": business, "userAuth": user_auth}, ensure_ascii=False)
        encrypted_body = _aes_encrypt(BODY_SECRET, payload_str)
        sig            = _sign(method, module, timestamp, encrypted_body)

        headers = {
            "Content-Type" : "application/json; charset=UTF-8",
            "appKey"       : HEADER_APP_KEY,
            "rpcType"      : RTC_TYPE,
            "timestamp"    : timestamp,
            "appVersion"   : "1",
            "publicKey"    : PUBLIC_KEY,
            "module"       : _aes_encrypt(PUBLIC_KEY, module),
            "method"       : _aes_encrypt(PUBLIC_KEY, method),
            "appId"        : _aes_encrypt(PUBLIC_KEY, app_id),
            "secretKey"    : BODY_KEY,
            "sign"         : sig,
            "User-Agent"   : "okhttp/4.12.0"
        }

        return encrypted_body, timestamp, headers

    def call(
        self,
        module   : str,
        app_id   : str,
        method   : str,
        params   : dict  = None,
        timeout  : float = float(get("api.timeout", 8.0))
    ) -> NikoResponse:
        """
        الدالة المركزية لجميع استدعاءات API.
        جميع الأخطاء تُعالج بشكل موحد ولا تُنهي السكربت أبداً.
        تُحمى الاستدعاءات بقاطع الدائرة (circuit breaker).

        المعاملات:
          module  — قيمة header:module  (مثل "vivalive-activity")
          app_id  — قيمة header:appId   (مثل "v.acti.receiveRoomRedPacket")
          method  — قيمة header:method  (مثل "receiveRoomRedPacket")
          params  — بيانات إضافية تُدمج في business{}
          timeout — مهلة الاتصال بالثانية
        """
        extra = params or {}
        encrypted_body, _ts, headers = self._build_payload(module, app_id, method, extra)

        breaker = self._breaker

        def _attempt() -> NikoResponse:
            """محاولة واحدة للطلب مع تحديث الساعة ومعالجة الأخطاء."""
            resp = self._session.post(self.base_url, data=encrypted_body, headers=headers, timeout=timeout)
            _update_clock_sync(resp)
            raw_text = resp.text
            try:
                decrypted = _aes_decrypt(BODY_SECRET, raw_text)
                return NikoResponse(json.loads(decrypted))
            except Exception as decrypt_err:
                logger.warning(
                    "فشل فك تشفير أو تحليل استجابة API",
                    module=module,
                    method=method,
                    error=str(decrypt_err),
                    raw_preview=raw_text[:200],
                )
                # محاولة تحليل الاستجابة كنص عادي (غير مشفر) كخطوة احتياطية
                try:
                    return NikoResponse(resp.json())
                except Exception:
                    return NikoResponse({
                        "code": -2,
                        "success": False,
                        "message": f"فشل تحليل الاستجابة: {str(decrypt_err)}"
                    })

        max_retries = int(get("api.max_retries", 2))
        last_error: Optional[Exception] = None

        for attempt in range(max_retries + 1):
            try:
                if not breaker.can_execute():
                    logger.warning(
                        "قاطع الدائرة مفتوح، رفض الطلب",
                        module=module,
                        method=method,
                        breaker_state=breaker.state.value,
                    )
                    return NikoResponse({
                        "code": -3,
                        "success": False,
                        "message": f"قاطع الدائرة '{breaker.name}' في حالة {breaker.state.value}"
                    })

                response = breaker.call(_attempt)
                return response

            except CircuitBreakerOpenError:
                # القاطع فُتح أثناء المحاولة، رفض الطلب
                return NikoResponse({
                    "code": -3,
                    "success": False,
                    "message": f"قاطع الدائرة '{breaker.name}' مفتوح"
                })

            except (requests.exceptions.ConnectionError,
                    requests.exceptions.Timeout,
                    requests.exceptions.RequestException) as conn_err:
                last_error = conn_err
                # لا نسجّل الفشل هنا — ننتظر نفاذ الـ retries أولاً
                logger.error(
                    "خطأ اتصال في استدعاء API",
                    module=module,
                    method=method,
                    attempt=attempt + 1,
                    max_retries=max_retries + 1,
                    error=str(conn_err),
                )
                if attempt < max_retries:
                    time.sleep(float(get("api.backoff_factor", 0.5)) * (attempt + 1))
                    continue
                # نفدت جميع المحاولات — سجّل فشلاً واحداً فقط في القاطع
                breaker.record_failure()
                return NikoResponse({
                    "code": -4,
                    "success": False,
                    "message": f"فشل الاتصال بعد {max_retries + 1} محاولة: {str(conn_err)}"
                })

            except Exception as e:
                last_error = e
                # لا نسجّل الفشل هنا — ننتظر نفاذ الـ retries أولاً
                logger.exception(
                    "خطأ غير متوقع في استدعاء API",
                    module=module,
                    method=method,
                    attempt=attempt + 1,
                    error=str(e),
                )
                if attempt < max_retries:
                    time.sleep(float(get("api.backoff_factor", 0.5)) * (attempt + 1))
                    continue
                # نفدت جميع المحاولات — سجّل فشلاً واحداً فقط في القاطع
                breaker.record_failure()
                return NikoResponse({
                    "code": -5,
                    "success": False,
                    "message": f"خطأ غير متوقع: {str(e)}"
                })

        # في حال نفذت جميع المحاولات بدون返回
        return NikoResponse({
            "code": -6,
            "success": False,
            "message": f"نفدت جميع المحاولات ({max_retries + 1}). آخر خطأ: {str(last_error) if last_error else 'غير معروف'}"
        })

    # ─────────────────────────────────────────────────────────────────────────
    # ── خدمات الغرف (Voice Room) ─────────────────────────────────────────────
    # ─────────────────────────────────────────────────────────────────────────

    def enter_room(self, room_id: str, password: str = "", simulate_human: bool = True) -> NikoResponse:
        """دخول الغرفة الصوتية مع محاكاة السلوك البشري لتطبيق الأندرويد — enterRoom (vivalive-voice-room)"""
        if simulate_human:
            time.sleep(random.uniform(
                float(get("client.simulate_human_enter_min", 0.3)),
                float(get("client.simulate_human_enter_max", 0.55))
            ))
        cname = str(room_id)
        if "_" not in cname:
            cname = f"{cname}_1"
        res = self.call("vivalive-voice-room", "v.v.r.enterRoom", "enterRoom",
                        {"cname": cname, "password": password})
        if res.ok():
            self.current_room_id = room_id
            if simulate_human:
                time.sleep(random.uniform(
                    float(get("client.simulate_human_after_enter_min", 0.25)),
                    float(get("client.simulate_human_after_enter_max", 0.45))
                ))
        return res

    def leave_room(self, room_id: str = None) -> NikoResponse:
        """الخروج النظيف من الغرفة — leaveRoom (vivalive-voice-room)"""
        target = room_id or self.current_room_id
        if not target:
            return NikoResponse({"code": 200, "success": True, "message": "not in room"})
        cname = str(target)
        if "_" not in cname:
            cname = f"{cname}_1"
        res = self.call("vivalive-voice-room", "v.v.r.leaveRoom", "leaveRoom",
                        {"cname": cname})
        self.current_room_id = None
        return res

    def query_room_info(self, room_id: str) -> NikoResponse:
        """الاستعلام عن معلومات الغرفة — queryRoomInfo"""
        return self.call("vivalive-voice-room", "v.v.r.queryRoomInfo", "queryRoomInfo",
                         {"roomId": str(room_id)})

    def search_room(self, query: str) -> NikoResponse:
        """
        البحث عن غرفة بواسطة رقم الغرفة (roomId) أو معرّف العرض (displayId).
        يجرب الطرق التالية بالترتيب:
        1. searchRoom (مباشر برقم الغرفة والمعرف)
        2. searchUserAndRoom (بحث شامل بالمعرف أو برقم الغرفة)
        3. queryRoomInfo (استعلام تفاصيل الغرفة مباشرة)
        """
        q = str(query).strip()
        if not q:
            return NikoResponse({"code": 400, "success": False, "message": "يرجى إدخال رقم الغرفة للبحث"})

        # 1. البحث المباشر عبر searchRoom
        res = self.call(
            "vivalive-voice-room",
            "v.v.r.searchRoom",
            "searchRoom",
            {"roomId": q, "displayId": q}
        )
        if res.ok() and res.data and isinstance(res.data, dict) and (res.data.get("roomId") or res.data.get("title")):
            return res

        # 2. البحث الشامل عبر searchUserAndRoom (يعيد بيانات الغرفة والمستخدم)
        res_sr = self.call(
            "vivalive-voice-room",
            "v.v.r.searchUserAndRoom",
            "searchUserAndRoom",
            {"searchId": q, "needFollowInfo": True}
        )
        if res_sr.ok() and isinstance(res_sr.data, dict):
            room_info = res_sr.data.get("roomInfo")
            if room_info and isinstance(room_info, dict) and (room_info.get("roomId") or room_info.get("title")):
                return NikoResponse({
                    "code": 200,
                    "success": True,
                    "data": room_info,
                    "message": "success"
                })

        # 3. الاستعلام المباشر عبر queryRoomInfo
        res_info = self.query_room_info(q)
        if res_info.ok() and res_info.data and isinstance(res_info.data, dict) and (res_info.data.get("roomId") or res_info.data.get("title")):
            return res_info

        # إن لم يُعثر على شيء
        return res if res.ok() else (res_sr if res_sr.ok() else res_info)

    def query_popular_rooms(self, page_no: int = 1, page_size: int = int(get("api.page_size", 20))) -> NikoResponse:
        """جلب قائمة الغرف الشائعة — queryPopularRoomInfoList"""
        return self.call("vivalive-voice-room", "v.v.r.queryPopularRoomInfoList", "queryPopularRoomInfoList",
                         {"pageNo": page_no, "pageSize": page_size, "queryFlag": 0, "filter": {}})

    def query_explore_rooms(self, page_no: int = 1, page_size: int = int(get("api.page_size", 20))) -> NikoResponse:
        """جلب قائمة الغرف الاستكشافية — queryExploreRoomInfoList"""
        return self.call("vivalive-voice-room", "v.v.r.queryExploreRoomInfoList", "queryExploreRoomInfoList",
                         {"pageNo": page_no, "pageSize": page_size})

    def query_new_rooms(self, page_no: int = 1, page_size: int = int(get("api.page_size", 20))) -> NikoResponse:
        """جلب قائمة الغرف الجديدة — queryNewRoomInfoList"""
        return self.call("vivalive-voice-room", "v.v.r.queryNewRoomInfoList", "queryNewRoomInfoList",
                         {"pageNo": page_no, "pageSize": page_size})

    def send_room_message(self, room_id: str, content: str, content_type: int = 0) -> NikoResponse:
        """
        إرسال رسالة في الشات العام للغرفة — sendMsg (vivalive-voice-room)
        المصدر: NikoRoomViewModel.java line 2040 & RoomChatKt.java
        يتطلب السيرفر حقل msg كـ JSON يحتوي تفاصيل المستخدم ورقم الغرفة والرسالة.
        """
        clean_room_id = str(room_id).split("_")[0]
        user_info_obj = {
            "appId": self.app_id or AR_APP_ID_PRO,
            "senderAppId": self.app_id or AR_APP_ID_PRO,
            "senderUserId": self.user_id,
            "userId": self.user_id,
            "uid": int(self.uid or 0),
            "roomId": clean_room_id,
            "userName": self.nickname or self.name,
            "avater": self.head_img or "https://video.takaglobals.com/apps/default/20230831/headimg_4.png",
            "charmLevel": int(self.charm_level or 0),
            "senderRole": str(self.role or "0"),
            "userGrade": int(self.level or 1),
            "genderFlag": int(self.sex or 1),
            "identification": 0,
            "content": str(content),
            "contentType": content_type,
            "msgType": 1
        }
        msg_str = json.dumps(user_info_obj, ensure_ascii=False)
        return self.call("vivalive-voice-room", "v.v.r.sendMsg", "sendMsg",
                         {"roomId": clean_room_id, "msg": msg_str, "contentType": content_type})

    def notify_enter_room(self, room_id: str, host_user_id: str = "", host_app_id: str = "") -> NikoResponse:
        """
        إشعار الغرفة والمضيف بدخول المستخدم — notifyFollowUserEnterRoom (vivalive-voice-room)
        المصدر: NikoRoomViewModel.java line 751
        """
        clean_room_id = str(room_id).split("_")[0]
        return self.call("vivalive-voice-room", "v.v.r.notifyFollowUserEnterRoom", "notifyFollowUserEnterRoom",
                         {
                             "roomId": clean_room_id,
                             "followAppId": str(host_app_id or self.app_id or AR_APP_ID_PRO),
                             "followUserId": str(host_user_id or "")
                         })

    def query_room_seats(self, room_id: str) -> NikoResponse:
        """
        جلب قائمة مقاعد الغرفة وحالة الميكروفونات — queryRoomSeatInfoList (vivalive-voice-room)
        المصدر: ApiRoom.java line 553
        """
        clean_room_id = str(room_id).split("_")[0]
        return self.call("vivalive-voice-room", "v.v.r.queryRoomSeatInfoList", "queryRoomSeatInfoList",
                         {"roomId": clean_room_id})

    def take_mic(self, room_id: str, order_no: int = 1, simulate_human: bool = True, auto_fallback_apply: bool = True) -> NikoResponse:
        """
        الصعود إلى المايك وحجز المقعد الصوتي الشاغر مع محاكاة التأخير البشري — updateSeatInfo (eventType=2001).
        المصدر: RoomSeatInfoKt.java line 24 & NikoRoomViewModel.java line 2362
        ملاحظة: لا يتم إرسال targetAppId و targetUserId عند الصعود لمقعد شاغر مطابقاً للأندرويد.
        إذا كانت الغرفة في وضع التطبيق/الإشرافي (كود 103041079)، يتم التحويل تلقائياً لطلب صعود (apply_mic 2011).
        """
        if simulate_human:
            time.sleep(random.uniform(0.35, 0.65))
        clean_room_id = str(room_id).split("_")[0]
        payload = {
            "eventType": 2001,
            "orderNo": int(order_no),
            "roomId": clean_room_id,
        }
        res = self.call("vivalive-voice-room", "v.v.r.updateSeatInfo", "updateSeatInfo", payload)
        # إذا كانت الغرفة بطلب إشرافي (Apply Mode)، تحويل تلقائي لطلب الصعود
        if not res.ok() and res.code == 103041079 and auto_fallback_apply:
            logger.info(f"[{self.name}] الغرفة في وضع التطبيق — جاري تقديم طلب صعود المايك (apply_mic)...")
            return self.apply_mic(clean_room_id, simulate_human=False)
        return res

    def apply_mic(self, room_id: str, simulate_human: bool = True) -> NikoResponse:
        """
        تقديم طلب صعود إلى قائمة انتظار المايك للغرف الإشرافية/المقفلة — updateSeatInfo (eventType=2011).
        المصدر: RoomSeatInfoKt.java line 29 & ApplySeatViewModel.java line 241
        """
        if simulate_human:
            time.sleep(random.uniform(0.3, 0.6))
        clean_room_id = str(room_id).split("_")[0]
        payload = {
            "eventType": 2011,
            "orderNo": 0,
            "roomId": clean_room_id,
        }
        return self.call("vivalive-voice-room", "v.v.r.updateSeatInfo", "updateSeatInfo", payload)

    def cancel_apply_mic(self, room_id: str, simulate_human: bool = True) -> NikoResponse:
        """
        إلغاء طلب صعود المايك من قائمة الانتظار — updateSeatInfo (eventType=2012).
        المصدر: RoomSeatInfoKt.java line 30
        """
        if simulate_human:
            time.sleep(random.uniform(0.2, 0.4))
        clean_room_id = str(room_id).split("_")[0]
        payload = {
            "eventType": 2012,
            "orderNo": 0,
            "roomId": clean_room_id,
        }
        return self.call("vivalive-voice-room", "v.v.r.updateSeatInfo", "updateSeatInfo", payload)

    def leave_mic(self, room_id: str, order_no: int = 1, simulate_human: bool = True) -> NikoResponse:
        """
        النزول من المايك وترك المقعد الصوتي مع محاكاة التأخير البشري — updateSeatInfo (eventType=2002).
        المصدر: RoomSeatInfoKt.java line 25 & RoomSeatHelper.java line 87
        """
        if simulate_human:
            time.sleep(random.uniform(0.25, 0.5))
        clean_room_id = str(room_id).split("_")[0]
        payload = {
            "eventType": 2002,
            "orderNo": int(order_no),
            "roomId": clean_room_id,
        }
        return self.call("vivalive-voice-room", "v.v.r.updateSeatInfo", "updateSeatInfo", payload)

    def query_room_members(self, room_id: str, page_no: int = 1, page_size: int = 20) -> NikoResponse:
        """
        جلب قائمة المتواجدين في الغرفة — queryOnlineRoomUserList (vivalive-voice-room)
        المصدر: ApiRoom.java line 509
        """
        clean_room_id = str(room_id).split("_")[0]
        return self.call("vivalive-voice-room", "v.v.r.queryOnlineRoomUserList", "queryOnlineRoomUserList",
                         {"roomId": clean_room_id, "pageNo": page_no, "pageSize": page_size})

    def get_im_token(self) -> NikoResponse:
        """
        طلب توكن المحادثات الفورية (RongCloud IM Token)
        المصدر: ApiMessage.java (addImUser)
        """
        return self.call(
            "vivalive-message",
            "v.video.message.MessageService.addImUser",
            "addImUser",
            {
                "userId": self.user_id,
                "nickName": self.nickname or self.name,
                "headImg": self.head_img or "https://video.takaglobals.com/apps/default/20230831/headimg_4.png"
            }
        )

    # ─────────────────────────────────────────────────────────────────────────
    # ── خدمات الحقائب المحظوظة (Red Packet / Lucky Bag) ─────────────────────
    # ─────────────────────────────────────────────────────────────────────────

    def query_ongoing_packets(self, room_id: str) -> NikoResponse:
        """
        الاستعلام عن الحقائب النشطة وقائمة الانتظار في الغرفة.
        يعيد: {redPacket, redPacketPool, redPacketRain}
        — queryOngoingRoomRedPacket (vivalive-activity)
        """
        return self.call("vivalive-activity", "v.acti.queryOngoingRoomRedPacket", "queryOngoingRoomRedPacket",
                         {"roomId": str(room_id)})

    def receive_packet(self, red_packet_id: str, is_message_packet: bool = False, public_msg_content: Optional[str] = None) -> NikoResponse:
        """
        فتح واستلام الحقيبة المحظوظة — receiveRoomRedPacket.
        إذا كانت الحقيبة تتطلب رسالة (conditionType=2) يتم تمرير extraUserInfo تلقائياً.
        """
        params: dict = {"redPacketId": str(red_packet_id)}
        if is_message_packet:
            params["extraUserInfo"] = json.dumps(self._extra_user_info(), ensure_ascii=False)
            if public_msg_content:
                params["publicMsgContent"] = str(public_msg_content)
        return self.call("vivalive-activity", "v.acti.receiveRoomRedPacket", "receiveRoomRedPacket", params)

    def submit_rain(self, room_id: str, red_packet_id: str, clicks: int = int(get("client.submit_rain_default_clicks", 55))) -> NikoResponse:
        """
        إرسال نتيجة المطر المحظوظ — submitRoomRedPacketRainData.
        clicks = عدد النقرات الصحيحة المُرسلة (validClickNum).
        """
        return self.call("vivalive-activity", "v.acti.submitRoomRedPacketRainData", "submitRoomRedPacketRainData",
                         {"roomId": str(room_id), "redPacketId": str(red_packet_id), "validClickNum": clicks})

    def query_rain_result(self, room_id: str, red_packet_id: str) -> NikoResponse:
        """الاستعلام عن نتيجة المطر المحظوظ — queryUserRedPacketRainReceiveResult"""
        return self.call("vivalive-activity", "v.acti.queryUserRedPacketRainReceiveResult", "queryUserRedPacketRainReceiveResult",
                         {"roomId": str(room_id), "redPacketId": str(red_packet_id)})

    def query_packet_record(self, page_no: int = 1, page_size: int = int(get("api.page_size_packet_record", 10))) -> NikoResponse:
        """سجل الحقائب المستلمة — queryUserReceiveRecord"""
        return self.call("vivalive-activity", "v.acti.queryUserReceiveRecord", "queryUserReceiveRecord",
                         {"pageNo": page_no, "pageSize": page_size})

    def query_packet_config(self) -> NikoResponse:
        """إعدادات الحقائب للغرفة — queryRoomRedPacketConfig"""
        return self.call("vivalive-activity", "v.acti.queryRoomRedPacketConfig", "queryRoomRedPacketConfig", {})

    # ─────────────────────────────────────────────────────────────────────────
    # ── خدمات المتابعة (Follow / Unfollow) ───────────────────────────────────
    # ─────────────────────────────────────────────────────────────────────────

    def follow_anchor(self, anchor_app_id: str, anchor_user_id: str) -> NikoResponse:
        """
        متابعة مستخدم (مضيف غرفة) — followAnchor (vivalive-anchor)
        يُستخدم لاستيفاء شرط conditionType=1 قبل استلام الحقيبة.
        anchor_app_id  — appId الخاص بصاحب الحقيبة
        anchor_user_id — userId الخاص بصاحب الحقيبة
        """
        return self.call(
            "vivalive-anchor",
            "v.a.followAnchor",
            "followAnchor",
            {"anchorAppId": str(anchor_app_id), "anchorUserId": str(anchor_user_id)}
        )

    def unfollow_anchor(self, anchor_app_id: str, anchor_user_id: str) -> NikoResponse:
        """إلغاء متابعة مستخدم — unfollowUser (vivalive-anchor)"""
        return self.call(
            "vivalive-anchor",
            "v.a.followAnchor",
            "unfollowUser",
            {"anchorAppId": str(anchor_app_id), "anchorUserId": str(anchor_user_id)}
        )

    # ─────────────────────────────────────────────────────────────────────────
    # ── خدمات المستخدم والمحفظة ──────────────────────────────────────────────
    # ─────────────────────────────────────────────────────────────────────────

    def get_balance(self) -> NikoResponse:
        """جلب جميع أرصدة الحساب (ذهب، فاصوليا، عملات ألعاب) — queryUserAllCurrencyBalances"""
        return self.call("vivalive-account", "v.ac.queryUserAllCurrencyBalances", "queryUserAllCurrencyBalances", {})

    def refresh_gold(self) -> NikoResponse:
        """تحديث رصيد العملة (الذهب) — refreshUserGold"""
        return self.call("vivalive-user", "v.u.refreshUserGold", "refreshUserGold", {})

    def query_account_info(self) -> NikoResponse:
        """جلب معلومات الحساب المفصلة (رقم الهاتف، الإيميل، كلمة المرور) — queryUserAccountInfo"""
        return self.call("user", "v.u.queryUserAccountInfo", "queryUserAccountInfo", {})

    # ─────────────────────────────────────────────────────────────────────────
    # ── خدمات الدردشة والهدايا (Chat & Gifts) ─────────────────────────────────
    # ─────────────────────────────────────────────────────────────────────────

    def search_user(self, display_id: Union[str, int]) -> NikoResponse:
        """
        البحث عن مستخدم برقم حسابه (Display ID / UID)
        1. البحث الشامل searchUserAndRoom (يعيد بيانات الحساب والغرفة إن كان متواجداً بها)
        2. البحث عبر searchUser (vivalive-anchor)
        3. البحث الاحتياطي عبر queryUserSimple (user)
        """
        sid = str(display_id).strip()

        # 1. البحث الشامل عبر searchUserAndRoom
        res_sr = self.call(
            "vivalive-voice-room",
            "v.v.r.searchUserAndRoom",
            "searchUserAndRoom",
            {"searchId": sid, "needFollowInfo": True}
        )
        if res_sr.ok() and isinstance(res_sr.data, dict) and res_sr.data.get("userInfo"):
            return res_sr

        # 2. البحث عبر vivalive-anchor
        res = self.call(
            "vivalive-anchor",
            "v.a.searchUser",
            "searchUser",
            {"displayId": sid}
        )
        if res.ok() and res.data:
            return res

        # 3. البحث الاحتياطي عبر user.queryUserSimple
        res_simple = self.call(
            "user",
            "v.u.queryUserSimple",
            "queryUserSimple",
            {"targetUid": sid}
        )
        if res_simple.ok() and res_simple.data:
            return res_simple

        return res_sr if res_sr.ok() else res

    def unlock_chat(self, target_user_id: str, target_app_id: str = AR_APP_ID_PRO) -> NikoResponse:
        """فتح قيد المحادثة مع المستخدم — unlockChatLimit (vivalive-order)"""
        return self.call(
            "vivalive-order",
            "v.o.unlockChatLimit",
            "unlockChatLimit",
            {
                "userId": self.user_id,
                "targetAppId": str(target_app_id or AR_APP_ID_PRO),
                "targetUserId": str(target_user_id)
            }
        )

    def set_custom_greet(self, content: str) -> NikoResponse:
        """تسجيل نص الرسالة كرسالة تحية للحساب — createCustomMessage (vivalive-order)"""
        return self.call(
            "vivalive-order",
            "v.o.createCustomMessage",
            "createCustomMessage",
            {
                "content": str(content),
                "contentType": 1,
                "userId": self.user_id,
                "isGreetMessage": 1
            }
        )

    def send_chat_message(
        self,
        target_user_id: str,
        content: str,
        target_app_id: str = AR_APP_ID_PRO,
        live_id: str = "",
        content_type: int = 1,
        room_id: str = ""
    ) -> NikoResponse:
        """
        إرسال رسالة دردشة خاصة إلى مستخدم آخر:
        - إذا كان في غرفة صوتية (room_id) يتم إرسالها إلى شات الغرفة عبر sendMsg.
        - في المحادثات الفردية، يتم تعيين نص الرسالة ثم إرسالها عبر بروتوكول التحية والمراسلة المعتمد (sendGreetMessage).
        """
        if room_id:
            return self.send_room_message(room_id, content, content_type)

        # 1. تعيين نص الرسالة المخصصة للحساب
        if content:
            try:
                self.set_custom_greet(content)
            except Exception:
                pass

        # 2. إرسال الرسالة عبر sendGreetMessage
        res = self.send_greet(target_user_id, target_app_id, pay_overlimit=False)
        return res

    def send_greet(
        self,
        target_user_id: str,
        target_app_id: str = AR_APP_ID_PRO,
        pay_overlimit: bool = False
    ) -> NikoResponse:
        """
        إلقاء التحية ومراسلة المستخدم (Say Hi) — sendGreetMessage (vivalive-order)
        """
        payload = {
            "userId": self.user_id,
            "targetAppId": str(target_app_id or AR_APP_ID_PRO),
            "targetUserId": str(target_user_id),
            "payOverlimit": bool(pay_overlimit)
        }
        return self.call("vivalive-order", "v.o.sendGreetMessage", "sendGreetMessage", payload)

    def query_gifts(self, lang: str = "ar", tabs: str = "1,4,5,6") -> NikoResponse:
        """
        جلب قائمة الهدايا والكتالوج المتاح — queryTabGoods (goods)
        """
        return self.call(
            "goods",
            "v.g.queryTabGoods",
            "queryTabGoods",
            {
                "goodsSecondCategory": 0,
                "tabs": tabs,
                "lang": lang
            }
        )

    def send_gift(
        self,
        target_user_id: str = "",
        goods_id: Union[str, int] = "1",
        goods_num: int = int(get("client.send_gift_goods_num", 1)),
        price: Union[str, int] = int(get("client.send_gift_price", 10)),
        target_app_id: str = AR_APP_ID_PRO,
        target_name: str = "",
        room_id: str = "",
        send_type: int = int(get("client.send_gift_type", 2)),
        receive_uids: list = None,
        simulate_human: bool = False
    ) -> NikoResponse:
        """
        إرسال هدية إلى مستخدم أو لعدة أشخاص في المايكات أو للكل في الغرفة — sendGiftVc (vivalive-order)
        المصدر: NikoAppGiftView.java lines 1121-1162
        send_type:
          0 = الكل في الغرفة (All in Room)
          1 = جميع الجالسين على المايك (All on Mic)
          2 = مستخدم فردي محدد (Single Recipient)
          3 = قائمة بمستخدمين محددين على المايكات (Multi-selected UIDs)
        """
        if simulate_human:
            time.sleep(random.uniform(0.15, 0.35))

        clean_room_id = str(room_id or "").split("_")[0]
        payload = {
            "userId": str(self.user_id),
            "senderNickName": str(self.nickname or self.name),
            "goodsId": str(goods_id),
            "goodsNum": str(goods_num),
            "price": str(price),
            "sendType": int(send_type),
            "roomId": clean_room_id,
            "genderFlag": int(getattr(self, "sex", 1)),
            "identification": 0,
            "isFromBag": False
        }

        # cname يُرسل فقط في هدايا الدردشة الخاصة (IM) وليس في هدايا الغرف الصوتية
        # المصدر: NikoAppGiftView.java lines 1181-1186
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

        return self.call("vivalive-order", "v.o.sendGiftVc", "sendGiftVc", payload)

    def follow_user(self, target_app_id: str, target_user_id: str) -> NikoResponse:
        """
        متابعة مستخدم أو مذيع — followAnchor (vivalive-anchor)
        """
        payload = {
            "anchorAppId": str(target_app_id or AR_APP_ID_PRO),
            "anchorUserId": str(target_user_id)
        }
        return self.call("vivalive-anchor", "v.a.followAnchor", "followAnchor", payload)

    def unfollow_user(self, target_app_id: str, target_user_id: str) -> NikoResponse:
        """
        إلغاء متابعة مستخدم — unFollowAnchor (vivalive-anchor)
        """
        payload = {
            "anchorAppId": str(target_app_id or AR_APP_ID_PRO),
            "anchorUserId": str(target_user_id)
        }
        return self.call("vivalive-anchor", "v.a.unFollowAnchor", "unFollowAnchor", payload)

    def notify_online(self, online: int = 2) -> NikoResponse:
        """
        إشعار السيرفر بحالة الاتصال (متصل أونلاين / غير متصل)
        المصدر: ApiAnchor.java (v.a.anchorNotifyOnOrOffLine)
        online: 2 = متصل (Online)، 1 = غير متصل / خامل
        """
        return self.call(
            "vivalive-anchor",
            "v.a.anchorNotifyOnOrOffLine",
            "anchorNotifyOnOrOffLine",
            {"online": int(online)},
        )

    def get_user_home(self, target_app_id: str, target_user_id: str) -> NikoResponse:
        """
        جلب البروفايل وحالة المتابعة والعلاقة — queryAggregationUserHomeV2 (vivalive-aggregation)
        """
        payload = {
            "targetAppId": str(target_app_id or AR_APP_ID_PRO),
            "targetUserId": str(target_user_id),
            "categories": "anchorInfo,targetUserInfo,isFollowed,userFollowInfo"
        }
        return self.call("vivalive-aggregation", "v.ag.queryAggregationUserHomeV2", "queryAggregationUserHomeV2", payload)

    def check_is_friend(self, target_uid: int) -> bool:
        """
        التحقق مما إذا كان المستخدم صديقاً متبادلاً (Mutual Friend)
        """
        try:
            res = self.call("vivalive-aggregation", "v.ag.queryAnchorFollowers", "queryAnchorFollowers", {
                "pageNo": 1,
                "pageSize": int(get("api.page_size_friend", 50))
            })
            if res.ok() and isinstance(res.data, list):
                for f in res.data:
                    if int(f.get("uid") or 0) == int(target_uid):
                        return bool(f.get("friends", False))
        except Exception:
            pass
        return False

    # ─────────────────────────────────────────────────────────────────────────
    # ── أدوات مساعدة ─────────────────────────────────────────────────────────
    # ─────────────────────────────────────────────────────────────────────────

    def _extra_user_info(self) -> dict:
        """
        بيانات بروفايل المستخدم المُرفقة مع بعض طلبات الحقائب
        — createRoomPocketExtraUserInfo() في RoomPocketKt.java
        """
        return {
            "senderRole"   : self.role,
            "userId"       : self.user_id,
            "userName"     : self.nickname,
            "avater"       : self.head_img,
            "senderAppId"  : self.app_id,
            "senderUserId" : self.user_id,
            "uid"          : self.uid,
            "identification": 0,
            "charmLevel"   : self.charm_level,
            "userGrade"    : self.level
        }

    # ─── إدارة الحساب والملف الشخصي والوكالة (Profile & Agency) ─────────────
    def get_my_profile(self) -> NikoResponse:
        """
        جلب بيانات الحساب الشاملة (الملف الشخصي، الأرصدة، المستويات، والوكالة)
        المصدر: ApiAggregation.java (queryAggregationMyHomeV2)
        """
        return self.call(
            "vivalive-aggregation",
            "v.ag.queryAggregationMyHomeV2",
            "queryAggregationMyHomeV2",
            {"categories": "0"}
        )

    def get_account_security_info(self) -> NikoResponse:
        """
        جلب معلومات أمان الحساب (الهاتف المرتبط، كود الدولة، حالة الحساب)
        المصدر: ApiUser.java (queryUserAccountInfo)
        """
        return self.call(
            "user",
            "v.u.queryUserAccountInfo",
            "queryUserAccountInfo",
            {}
        )

    def update_user_profile(
        self,
        nickname: Optional[str] = None,
        head_img: Optional[str] = None,
        sex: Optional[int] = None,
        country_code: Optional[str] = None,
        profile: Optional[str] = None,
        birthday: Optional[str] = None,
    ) -> NikoResponse:
        """
        تحديث بيانات الملف الشخصي (الاسم، الصورة، الجنس، الدولة، النبذة، تاريخ الميلاد)
        المصدر: ApiUser.java (updateUser)
        """
        payload: Dict[str, Any] = {"userId": self.user_id}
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

        resp = self.call(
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

    def update_user_sex(self, sex: int) -> NikoResponse:
        """
        تحديث جنس المستخدم رسمياً في Niko (0 = أنثى، 1 = ذكر)
        المصدر: ApiUser.java (updateUserSex: module=user, appId=v.u.updateUserSex, method=updateUserSex)
        """
        resp = self.call(
            "user",
            "v.u.updateUserSex",
            "updateUserSex",
            {"sex": int(sex)}
        )
        if resp.ok():
            self.sex = int(sex)
        return resp

    def update_avatar(self, head_img: str) -> NikoResponse:
        """
        تحديث الصورة الشخصية للحساب
        المصدر: ApiUser.java (updateUserAvatar)
        """
        resp = self.call(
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

    def _security_sign(self) -> str:
        """حساب توقيع طلبات الأمان (sendMessage / bindingPhone): MD5(packageAppId + appSecret)."""
        if self.app_id == TAKALITE_APP_ID:
            pkg_id, secret = TAKALITE_APP_ID, TAKALITE_APP_SECRET
        else:
            pkg_id, secret = self.app_id or NIKO_APP_ID, NIKO_APP_SECRET
        return hashlib.md5((pkg_id + secret).encode("utf-8")).hexdigest().upper()

    def send_security_otp(self, phone: str, zone: str, from_source: int = 2) -> NikoResponse:
        """
        إرسال رمز تحقق OTP لعمليات الأمان (ربط الهاتف أو تعيين/تغيير كلمة المرور).
        المصدر: ApiUser.java (sendMessageCode) و NikoAccountInfoViewModel.java (fromSource=2)
        """
        clean_zone = str(zone).strip().lstrip("+")
        raw_phone = str(phone).strip().lstrip("+")
        clean_phone = raw_phone[len(clean_zone):] if (clean_zone and raw_phone.startswith(clean_zone) and len(raw_phone) > len(clean_zone)) else raw_phone
        return self.call(
            "user",
            "v.u.sendMessage",
            "sendMessage",
            {
                "sign": self._security_sign(),
                "phone": clean_phone,
                "zone": clean_zone,
                "fromSource": int(from_source),
            },
        )

    def bind_phone(self, phone: str, zone: str, verify_code: str) -> NikoResponse:
        """
        ربط رقم هاتف بحساب قائم باستخدام رمز OTP.
        المصدر: ApiUser.java (bindingPhone: module=user, appId=v.u.bindingPhone, method=bindingPhone)
        """
        clean_zone = str(zone).strip().lstrip("+")
        raw_phone = str(phone).strip().lstrip("+")
        clean_phone = raw_phone[len(clean_zone):] if (clean_zone and raw_phone.startswith(clean_zone) and len(raw_phone) > len(clean_zone)) else raw_phone
        return self.call(
            "user",
            "v.u.bindingPhone",
            "bindingPhone",
            {
                "sign": self._security_sign(),
                "code": str(verify_code).strip(),
                "phone": clean_phone,
                "zone": clean_zone,
            },
        )

    def change_account_password(self, verify_code: str, new_pwd: str) -> NikoResponse:
        """
        تعيين أو تغيير كلمة مرور الحساب للدخول بالـ ID وكلمة المرور.
        المصدر: ApiUser.java (changeAccountPassword: module=user, appId=v.u.changeAccountPassword)
        """
        return self.call(
            "user",
            "v.u.changeAccountPassword",
            "changeAccountPassword",
            {
                "verifyCode": str(verify_code).strip(),
                "newPwd": str(new_pwd).strip(),
            },
        )

    def update_pwd_status(self, status: int = 1) -> NikoResponse:
        """
        تفعيل (1) أو تعطيل (0) تسجيل الدخول بكلمة المرور للحساب.
        المصدر: ApiUser.java (updatePwdStatus: module=user, appId=v.u.updatePwdStatus)
        """
        return self.call(
            "user",
            "v.u.updatePwdStatus",
            "updatePwdStatus",
            {"status": int(status)},
        )

    def get_app_config(self, biz: int = 0) -> dict[str, str]:
        """جلب إعدادات وروابط H5 الرسمية من السيرفر — v.ms.config (vivalive-ms)."""
        resp = self.call("vivalive-ms", "v.ms.config", "config", {"biz": int(biz)})
        cfg_map: dict[str, str] = {}
        if resp.ok() and isinstance(resp.data, list):
            for item in resp.data:
                if isinstance(item, dict):
                    k = str(item.get("key") or item.get("configKey") or "").strip()
                    v = str(item.get("value") or item.get("configValue") or "").strip()
                    if k:
                        cfg_map[k] = v
        return cfg_map

    def build_authenticated_h5_url(self, url: str, role: int = 0) -> str:
        """
        بناء رابط صفحة H5 رسمية مصادَق بتوكن الحساب الحالي.
        المصدر: NikoWebUrlConfigKt.java (getRealUrlNiko)
        """
        from urllib.parse import quote

        clean_url = str(url or "").strip()
        if not clean_url or not clean_url.startswith("http"):
            return ""
        sep = "&" if "?" in clean_url else "?"
        app_id = self.app_id or IN_APP_ID_PRO
        lang = getattr(self, "lang", "en") or "en"
        qs = (
            f"appId={quote(str(app_id), safe='')}"
            f"&packageAppId={quote(str(app_id), safe='')}"
            f"&uid={quote(str(self.uid or ''), safe='')}"
            f"&userId={quote(str(self.user_id or ''), safe='')}"
            f"&token={quote(str(self.token or ''), safe='')}"
            f"&role={int(role)}"
            f"&language={quote(str(lang), safe='')}"
            f"&lang={quote(str(lang), safe='')}"
            f"&appVersion={quote(str(APP_KEY), safe='')}"
        )
        return f"{clean_url}{sep}{qs}"

    def check_agency_bind(self) -> NikoResponse:
        """
        فحص هل الحساب مرتبط بوكالة مسبقاً وجلب بياناتها
        المصدر: ApiGuild / checkBindAgency
        """
        return self.call(
            "vivalive-guild",
            "v.guild.checkBindAgency",
            "checkBindAgency",
            {"userId": self.user_id, "uid": str(self.uid or "")}
        )

    def query_agency_info(self, agency_id: str) -> NikoResponse:
        """
        الاستعلام عن بيانات الوكالة قبل الانضمام إليها
        المصدر: ApiGuild / queryAgency4H5
        """
        return self.call(
            "vivalive-guild",
            "v.g.queryAgency4H5",
            "queryAgency4H5",
            {"agencyDisplayId": str(agency_id).strip()}
        )

    def apply_agency(self, agency_id: str, whatsapp: str = "") -> NikoResponse:
        """
        تقديم طلب الانضمام إلى وكالة
        المصدر: ApiGuild / applyGuild
        """
        return self.call(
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

    def bind_invite_code(self, invite_code: str) -> NikoResponse:
        """
        ربط كود دعوة بالحساب الحالي
        المصدر: ApiAnchor (searchUser) + ApiStatistic (inviteBind)
        """
        clean_code = str(invite_code).strip()
        search_res = self.search_user(clean_code)
        if not search_res.ok() or not search_res.data:
            return NikoResponse({"code": 404, "success": False, "message": "رمز الدعوة غير صحيح أو لم يتم العثور على الحساب", "data": None})

        data = search_res.data
        target_info = data.get("userInfo") if isinstance(data, dict) and "userInfo" in data else data
        inviter_uid = str(target_info.get("uid") or target_info.get("id") or clean_code)

        return self.call(
            "vivalive-statistic",
            "v.statis.inviteBind",
            "inviteBind",
            {
                "inviterUid": inviter_uid,
                "inviteSource": 1
            }
        )

    # ─── منشورات الحساب واللحظات (Moments & Posts) ─────────────────────────
    def create_moment(
        self,
        content: str = "",
        images: Optional[List[str]] = None,
        pic_size: Optional[List[Dict[str, Any]]] = None,
    ) -> NikoResponse:
        """
        نشر ومشاركة منشور جديد للحساب (صورة أو صورة مع نص)
        المصدر: ApiRelation.java (v.re.createMoment / createMoment)
        المتطلب الأساسي: لا يقبل المنشور نصاً فقط، يجب توفر صورة واحدة على الأقل.
        """
        img_list = images or []
        if not img_list:
            return NikoResponse({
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
        return self.call(
            "vivalive-relation",
            "v.re.createMoment",
            "createMoment",
            payload,
        )

    def query_my_moments(self, page_no: int = 1, page_size: int = 20) -> NikoResponse:
        """
        الاستعلام عن منشورات الحساب الحالي
        المصدر: ApiRelation.java (v.re.queryMyMoment / queryMyMoment)
        """
        return self.call(
            "vivalive-relation",
            "v.re.queryMyMoment",
            "queryMyMoment",
            {
                "userId": self.user_id,
                "pageNo": int(page_no),
                "pageSize": int(page_size),
            },
        )

    def delete_moment(self, moment_id: str) -> NikoResponse:
        """
        حذف منشور للحساب الحالي
        المصدر: ApiRelation.java (v.re.deleteMoment / deleteMoment)
        """
        return self.call(
            "vivalive-relation",
            "v.re.deleteMoment",
            "deleteMoment",
            {
                "userId": self.user_id,
                "momentId": str(moment_id).strip(),
            },
        )

    def like_moment(self, moment_id: str) -> NikoResponse:
        """الإعجاب بمنشور (likeMoment)"""
        return self.call(
            "vivalive-relation",
            "v.re.likeMoment",
            "likeMoment",
            {
                "userId": self.user_id,
                "momentId": str(moment_id).strip(),
            },
        )

    def cancel_like_moment(self, moment_id: str) -> NikoResponse:
        """إلغاء الإعجاب بمنشور (cancelLike)"""
        return self.call(
            "vivalive-relation",
            "v.re.cancelLike",
            "cancelLike",
            {
                "userId": self.user_id,
                "momentId": str(moment_id).strip(),
            },
        )

    def is_ready(self) -> bool:
        """هل الحساب مكتمل البيانات وجاهز للاستخدام؟"""
        return bool(self.user_id and self.token and self.uid > 0)

    def summary(self) -> str:
        status = "✅ جاهز" if self.is_ready() else "❌ غير مكتمل"
        return (
            f"[{self.name}] {status} | "
            f"UID={self.uid} | "
            f"UserID={self.user_id[:8]}... | "
            f"Nickname={self.nickname} | "
            f"Room={self.current_room_id or 'لا شيء'}"
        )

    def __repr__(self) -> str:
        return f"NikoClient(name={self.name!r}, uid={self.uid}, ready={self.is_ready()})"


# ─── نظام الفوارق الزمنية الذكي (Smart Stagger System) ───────────────────────
def build_stagger_delays(n_bots: int, mode: str = "claim") -> list:
    """
    يبني قائمة تأخيرات مُحسوبة مسبقاً لكل البوتات بشكل آمن وطبيعي.
    """
    if n_bots <= 0:
        return []
    if n_bots == 1:
        return [random.uniform(0.08, 0.16)]

    if n_bots <= 3:    base_gap = 0.130
    elif n_bots <= 5:  base_gap = 0.115
    elif n_bots <= 7:  base_gap = 0.110
    elif n_bots <= 9:  base_gap = 0.105
    else:              base_gap = 0.100

    MIN_GAP    = float(get("client.min_gap", 0.075))
    JITTER_PCT = float(get("client.jitter_pct", 0.20))

    delays = []
    current = random.uniform(0.07, 0.15)
    delays.append(current)

    for i in range(1, n_bots):
        jitter = random.uniform(-JITTER_PCT * base_gap, JITTER_PCT * base_gap)
        gap    = max(MIN_GAP, base_gap + jitter)
        current += gap
        delays.append(current)

    return delays


# ─── تحميل الحسابات من accounts.json ────────────────────────────────────────
def load_accounts(
    *names: str,
    only_enabled: bool = True,
    accounts_file: str = ACCOUNTS_FILE
) -> Union["NikoClient", list["NikoClient"]]:
    """
    تحميل حسابات Niko Party من accounts.json.

    الاستخدام:
      load_accounts()               → list بجميع الحسابات الممكّنة
      load_accounts("bot1")         → NikoClient مفرد
      load_accounts("bot1","bot2")  → list من اثنين
      load_accounts(only_enabled=False)  → كل الحسابات بمن فيهم المعطلة

    يرفع FileNotFoundError إذا لم يجد accounts.json.
    يرفع ValueError إذا لم يجد الاسم المطلوب.
    """
    if not os.path.exists(accounts_file):
        raise FileNotFoundError(
            f"لم يتم العثور على ملف الحسابات: {accounts_file}\n"
            "قم بإنشائه أو تشغيل: python3 niko_client.py --init"
        )

    with open(accounts_file, "r", encoding="utf-8") as f:
        data = json.load(f)

    raw_accounts: dict = data.get("accounts", data)  # backward compat
    base_url = data.get("_api_base", API_BASE_URL)

    def _build(n: str, cfg: dict) -> NikoClient:
        merged = dict(cfg)
        sess = _load_session(n)
        if sess:
            for k in ("credentials", "profile", "device", "session"):
                if k in sess and isinstance(sess[k], dict):
                    merged[k] = {**merged.get(k, {}), **sess[k]}
        is_india = merged.get("credentials", {}).get("app_id") == IN_APP_ID_PRO
        url = API_INDIA_URL if is_india else base_url
        return NikoClient(name=n, cfg=merged, base_url=url)

    # طُلب بالاسم
    if names:
        result = []
        for n in names:
            if n not in raw_accounts:
                raise ValueError(f"الحساب '{n}' غير موجود في {accounts_file}. المتاح: {list(raw_accounts.keys())}")
            result.append(_build(n, raw_accounts[n]))
        return result[0] if len(result) == 1 else result

    # بدون تحديد اسم → كل الحسابات (الممكّنة فقط إن طُلب)
    result = []
    for n, cfg in raw_accounts.items():
        if n.startswith("_"):
            continue
        if only_enabled and not cfg.get("enabled", True):
            continue
        result.append(_build(n, cfg))

    return result


# قفل لحماية ملف accounts.json من تعارض الخيوط المتزامنة (Race Conditions)
_SESSION_FILE_LOCK = threading.Lock()

# ─── تحديث بيانات الجلسة في accounts.json ─────────────────────────────────
def save_account_session(
    name: str,
    room_id: Optional[str] = None,
    notes: str = "",
    accounts_file: str = ACCOUNTS_FILE
) -> None:
    """تحديث بيانات الجلسة (آخر دخول للغرفة، ملاحظات) في accounts.json بأمان ضد تعارض الخيوط"""
    with _SESSION_FILE_LOCK:
        try:
            if not os.path.exists(accounts_file):
                return

            data = None
            # محاولة القراءة مع إعادة المحاولة لتفادي القراءة أثناء التحديث
            for attempt in range(5):
                try:
                    with open(accounts_file, "r", encoding="utf-8") as f:
                        raw = f.read().strip()
                        if raw:
                            data = json.loads(raw)
                            break
                except Exception:
                    time.sleep(0.04)

            if not data or not isinstance(data, dict):
                return

            accs = data.get("accounts", data)
            if name not in accs:
                return

            accs[name].setdefault("session", {})
            now = datetime.now(timezone.utc).isoformat()
            accs[name]["session"]["last_login"] = now
            if room_id is not None:
                accs[name]["session"]["room_id"] = room_id
            if notes:
                accs[name]["session"]["notes"] = notes

            # كتابة ذرية (Atomic Write) باستخدام ملف مؤقت لمنع إفراغ الملف أثناء القراءة
            tmp_path = f"{accounts_file}.tmp.{os.getpid()}"
            with open(tmp_path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            os.replace(tmp_path, accounts_file)
        except Exception:
            pass


def save_account_full(
    name: str,
    credentials: Optional[dict] = None,
    profile: Optional[dict] = None,
    device: Optional[dict] = None,
    room_id: Optional[str] = None,
    notes: str = "",
) -> None:
    """
    حفظ بيانات كاملة (credentials + profile + device + session)
    في ملف الجلسة المنفرد: sessions/<name>.json
    يُستدعى من niko_register.py عند إنشاء حساب جديد.
    """
    path = _session_file(name)
    existing: dict = {}
    if os.path.exists(path):
        try:
            with open(path, "r", encoding="utf-8") as f:
                existing = json.load(f)
        except Exception:
            existing = {}

    now = datetime.now(timezone.utc).isoformat()
    existing["account_name"] = name
    existing["saved_at"]     = now

    if credentials:
        existing["credentials"] = {**existing.get("credentials", {}), **credentials}
    if profile:
        existing["profile"] = {**existing.get("profile", {}), **profile}
    if device:
        existing["device"] = {**existing.get("device", {}), **device}

    sess = existing.get("session", {})
    sess["last_login"] = now
    if room_id is not None:
        sess["room_id"] = str(room_id)
    if notes:
        sess["notes"] = notes
    existing["session"] = sess

    with open(path, "w", encoding="utf-8") as f:
        json.dump(existing, f, ensure_ascii=False, indent=2)


# ─── واجهة سطر الأوامر للاختبار ─────────────────────────────────────────────
if __name__ == "__main__":
    import sys

    if "--init" in sys.argv:
        # إنشاء accounts.json نموذجي
        sample = {
            "_comment" : "ملف بيانات حسابات Niko Party",
            "_version" : 2,
            "_app"     : "com.niko.party",
            "_api_base": "https://api.nikoparty.com/",
            "accounts" : {
                "bot1": {
                    "enabled": True,
                    "label"  : "الحساب الأول",
                    "credentials": {
                        "user_id": "PUT_USER_ID_HERE",
                        "uid"    : 0,
                        "token"  : "PUT_TOKEN_HERE",
                        "app_id" : AR_APP_ID_PRO
                    },
                    "profile": {
                        "nickname": "Bot1", "head_img": "", "role": "0",
                        "level": 1, "charm_level": 0, "rich_level": 0,
                        "country_code": "SA", "sex": 1, "display_id": 0
                    },
                    "device": {
                        "device_id": "PUT_DEVICE_ID_HERE",
                        "lang": "ar", "sys_language": "ar",
                        "sys_country_code": "SA", "sim_country_code": "sa",
                        "isp_country_code": "sa"
                    },
                    "session": {"last_login": None, "expires_at": None, "room_id": None, "notes": ""}
                }
            }
        }
        with open(ACCOUNTS_FILE, "w", encoding="utf-8") as fp:
            json.dump(sample, fp, ensure_ascii=False, indent=2)
        print(f"✅ تم إنشاء {ACCOUNTS_FILE}")

    elif "--list" in sys.argv:
        try:
            accs = load_accounts(only_enabled=False)
            print(f"\n📋 الحسابات المُعرَّفة ({len(accs)}):")
            for a in accs:
                print(" ", a.summary())
        except FileNotFoundError as e:
            print(f"❌ {e}")

    elif "--balance" in sys.argv:
        try:
            accs = load_accounts(only_enabled=True)
            print(f"\n💰 فحص أرصدة الحسابات ({len(accs)} حساب):\n")
            total_coins = 0
            for a in accs:
                resp = a.get_balance()
                if resp.ok() and isinstance(resp.data, dict):
                    c = resp.data.get("coinNum", 0)
                    b = resp.data.get("beanNum", 0)
                    g = resp.data.get("gameCoinNum", 0)
                    total_coins += c
                    print(f"  🤖 {a.name:6} ({a.nickname:10}) | 🪙 الذهب: {c:>7,} | 🫘 الماس/فاصوليا: {b:>5,} | 🎮 ألعاب: {g:>4,}")
                else:
                    print(f"  ❌ {a.name:6} ({a.nickname:10}) | تعذر جلب الرصيد: {resp.message}")
            print(f"\n  💵 إجمالي الذهب لجميع البوتات: {total_coins:,} عملة ذهبية\n")
        except Exception as e:
            print(f"❌ {e}")

    elif "--test" in sys.argv and len(sys.argv) > 2:
        name = sys.argv[sys.argv.index("--test") + 1]
        try:
            acc = load_accounts(name)
            print(f"\n🔍 اختبار الحساب: {acc.summary()}")
            if not acc.is_ready():
                print("⚠️  الحساب غير مكتمل — يُرجى ملء user_id و token و uid في accounts.json")
            else:
                print("📡 جاري اختبار الاتصال (جلب إعدادات الحقائب)...")
                r = acc.query_packet_config()
                print(f"   النتيجة: {r}")
        except (FileNotFoundError, ValueError) as e:
            print(f"❌ {e}")

    else:
        print(__doc__)
        print("\nالاستخدام المباشر:")
        print("  python3 niko_client.py --init          # إنشاء accounts.json نموذجي")
        print("  python3 niko_client.py --list          # عرض جميع الحسابات")
        print("  python3 niko_client.py --balance       # فحص أرصدة جميع الحسابات الحالية")
        print("  python3 niko_client.py --test bot1     # اختبار حساب معين")
