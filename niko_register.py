#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════════════════════════════╗
║          niko_register.py — تسجيل حسابات Niko Party تلقائياً               ║
║                                                                              ║
║  المبدأ:                                                                     ║
║    1. إرسال OTP إلى رقم الهاتف  ← sendMessageCode                           ║
║    2. إدخال رمز OTP              ← thirdAuth (accountType=2)                 ║
║    3. حفظ التوكن في accounts.json تلقائياً                                   ║
║                                                                              ║
║  أنواع تسجيل الدخول المدعومة (من NikoLoginActivity.java):                   ║
║    type=7  → Quick Login (تسجيل فوري بدون هاتف أو OTP — الأسرع لإنشاء بوتات) ║
║    type=5  → هاتف + OTP  (لتسجيل حساب برقم هاتف محدد)                        ║
║    type=4  → Google OAuth                                                    ║
║    type=10 → تسجيل بكلمة مرور (NikoAccountLoginActivity)                    ║
║                                                                              ║
║  الاستخدام:                                                                  ║
║    # 1. تسجيل فوري وسريع بدون أي هاتف أو OTP:                                ║
║    python3 niko_register.py quick                                            ║
║    python3 niko_register.py quick bot6                                       ║
║                                                                              ║
║    # 2. تسجيل برقم هاتف:                                                     ║
║    python3 niko_register.py send 512345678 966                               ║
║    python3 niko_register.py verify 512345678 966 123456 bot5                 ║
║                                                                              ║
║    # 3. عرض الحسابات الحالية:                                                ║
║    python3 niko_register.py list                                              ║
║                                                                              ║
║  أرقام وهمية مدفوعة (خدمات OTP مجانية/رخيصة):                              ║
║    • sms-activate.org                                                        ║
║    • 5sim.net                                                                ║
║    • smspva.com                                                              ║
║    • onlinesim.io                                                            ║
╚══════════════════════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import sys
import json
import os
import hashlib
import time
import random
import requests
import uuid

# ─── استيراد مكتبة Niko الموحدة ─────────────────────────────────────────────
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from niko_client import (
    NikoClient, load_accounts,
    ACCOUNTS_FILE, SESSIONS_DIR,
    _session_file, save_account_full,
    API_BASE_URL,
    AR_APP_ID_PRO, IN_APP_ID_PRO,
    BODY_SECRET, BODY_KEY, APP_KEY, HEADER_APP_KEY,
    _aes_encrypt, _sign,
)

# ─── ثوابت تسجيل الدخول (مشروع الهند — Niko Party India & Taka Lite) ─────────
NIKO_IN_PACKAGE_APP_ID = IN_APP_ID_PRO
NIKO_IN_APP_SECRET_KEY = "S5o0L7oaBIMXhcA8P21A3cL6tLd4vOl57acL3bpA1rm0j5H0hvtSNuj1uF9BtNEW"
NIKO_IN_PACKAGE_NAME   = "com.niko.party"
NIKO_IN_BASE_URL       = "https://api.nikoparty.com/"

NIKO_PACKAGE_APP_ID = NIKO_IN_PACKAGE_APP_ID
NIKO_APP_SECRET_KEY = NIKO_IN_APP_SECRET_KEY
NIKO_PACKAGE_NAME   = NIKO_IN_PACKAGE_NAME
NIKO_BASE_URL       = NIKO_IN_BASE_URL

TAKALITE_PACKAGE_APP_ID = "82d5a44d-354d-4075-9f9c-e78f83816cd6"
TAKALITE_APP_SECRET_KEY = "Y0seb21BVj9215j4J1gA5EoMGPl98dkPbT1GhpK3LO5Jp00exHj1J7yBpqPQt19q"
TAKALITE_PACKAGE_NAME   = "com.takalite.kyhwk"
TAKALITE_BASE_URL       = "https://api.takalite.me/"

# القيم الافتراضية (سيرفر الهند حصراً)
PACKAGE_APP_ID = NIKO_IN_PACKAGE_APP_ID
APP_SECRET_KEY = NIKO_IN_APP_SECRET_KEY

SEND_CODE_SIGN = hashlib.md5(
    (PACKAGE_APP_ID + APP_SECRET_KEY).encode()
).hexdigest().upper()


def _get_app_config(app_name: str = "niko_in") -> dict:
    """إرجاع إعدادات وثوابت التطبيق المحدد (الافتراضي: Niko Party India)"""
    normalized = str(app_name).strip().lower()
    if normalized == "takalite":
        pkg_id = TAKALITE_PACKAGE_APP_ID
        sec_key = TAKALITE_APP_SECRET_KEY
        pkg_name = TAKALITE_PACKAGE_NAME
        base_url = TAKALITE_BASE_URL
        canonical = "takalite"
        label = "Taka Lite"
        default_country = "IN"
        default_lang = "en"
    else:
        pkg_id = NIKO_IN_PACKAGE_APP_ID
        sec_key = NIKO_IN_APP_SECRET_KEY
        pkg_name = NIKO_IN_PACKAGE_NAME
        base_url = NIKO_IN_BASE_URL
        canonical = "niko_in"
        label = "Niko Party (India)"
        default_country = "IN"
        default_lang = "en"

    sign = hashlib.md5((pkg_id + sec_key).encode()).hexdigest().upper()
    return {
        "app_name": canonical,
        "app_id": pkg_id,
        "app_secret": sec_key,
        "package_name": pkg_name,
        "base_url": base_url,
        "sign": sign,
        "label": label,
        "default_country": default_country,
        "default_lang": default_lang,
    }

# نوع الحساب:
ACCOUNT_TYPE_PHONE = 5    # Phone + SMS OTP (من NikoLoginVerifyCodeActivity.java)
ACCOUNT_TYPE_GOOGLE = 4   # Google OAuth
ACCOUNT_TYPE_QUICK = 7    # Quick Login (تسجيل دخول سريع بدون هاتف/OTP)
ACCOUNT_TYPE_PASS = 10    # كلمة مرور

# fromSource لـ sendMessageCode (سبب إرسال الكود)
FROM_SOURCE_LOGIN = 0     # تسجيل دخول / تسجيل


def _md5_upper(s: str) -> str:
    """MD5 بأحرف كبيرة (نفس CommonExtensionKt.md5 مع true)"""
    return hashlib.md5(s.encode()).hexdigest().upper()


def _random_device_info() -> dict:
    """
    توليد بصمة هاتف أندرويد حقيقية ومقبولة لسيرفر Niko:
    (Brand, Model, Android Version, Android ID, GPS ADID)
    """
    pool = [
        {"brand": "Samsung", "model": "SM-S918B", "marketing": "Galaxy S23 Ultra", "android_version": "14"},
        {"brand": "Samsung", "model": "SM-A546B", "marketing": "Galaxy A54 5G", "android_version": "13"},
        {"brand": "Samsung", "model": "SM-G998B", "marketing": "Galaxy S21 Ultra", "android_version": "13"},
        {"brand": "Xiaomi",  "model": "24115RA8EG", "marketing": "Redmi Note 13", "android_version": "14"},
        {"brand": "Xiaomi",  "model": "23049PCD8G", "marketing": "POCO F5", "android_version": "14"},
        {"brand": "Infinix", "model": "X6833B", "marketing": "Infinix Note 30", "android_version": "13"},
        {"brand": "OPPO",    "model": "CPH2525", "marketing": "OPPO Reno 10", "android_version": "13"},
        {"brand": "Realme",  "model": "RMX3771", "marketing": "Realme 11 Pro+", "android_version": "14"},
        {"brand": "Vivo",    "model": "V2250", "marketing": "Vivo V27", "android_version": "13"},
        {"brand": "Google",  "model": "Pixel 7 Pro", "marketing": "Google Pixel 7 Pro", "android_version": "14"},
    ]
    chosen = dict(random.choice(pool))
    chosen["device_id"] = _random_android_id()
    chosen["gps_adid"] = str(uuid.uuid4())
    # نمط خادم Niko الفعلي: Build.BRAND + " " + Build.MODEL
    chosen["device_model"] = f"{chosen['brand']} {chosen['model']}"
    return chosen


def _random_device_model() -> str:
    """جهاز عشوائي (اسم الموديل)"""
    return _random_device_info()["device_model"]


def _random_android_id() -> str:
    """معرّف جهاز عشوائي (android id style)"""
    return "".join(random.choices("0123456789abcdef", k=16))


def _build_login_body(
    access_token: str,
    account_type: int,
    phone: str = "",
    zone: str = "",
    otp_code: str = "",
) -> dict:
    """
    بناء جسم طلب thirdAuth
    مطابق لـ NikoLoginAo constructor من NikoLoginAo.java

    الحقول المطلوبة:
      accountType, sign, countryCode, accessToken
    """
    # sign لـ thirdAuth = MD5(packageAppId + appSecretKey)  (نفس sendMessageCode sign)
    sign = SEND_CODE_SIGN

    # اشتقاق رمز الدولة من رقم المنطقة (zone)
    # zone مثل "966" ← countryCode = "SA"
    # للبساطة نستخدم "SA" افتراضياً
    country_code_map = {
        "966": "SA", "967": "YE", "971": "AE", "965": "KW", "968": "OM",
        "973": "BH", "974": "QA", "212": "MA", "213": "DZ",
        "20":  "EG", "218": "LY", "216": "TN", "1": "US",
        "44":  "GB", "91": "IN", "92": "PK", "880": "BD",
    }
    country_code = country_code_map.get(zone.lstrip("+"), "IN")

    body = {
        "accountType": account_type,
        "sign": sign,
        "countryCode": country_code,
        "countryCodeSource": {
            "simCode": country_code.lower(),
            "ispCode": "",
            "timeZoneCode": "Asia/Kolkata",
            "ipCode": ""
        },
        "deviceModel": _random_device_model(),
        "multiLang": "en",
        "aaid": _random_android_id(),
        "phoneState": "0",
        "accountId": "",
        "undeleteAccount": False,
        "packageAppId": PACKAGE_APP_ID,
    }

    # حقول خاصة بنوع الحساب
    if account_type == ACCOUNT_TYPE_PHONE:
        body["accessToken"] = otp_code    # رمز OTP هو accessToken للهاتف
        body["phone"] = phone
        body["zone"] = zone
    elif account_type == ACCOUNT_TYPE_GOOGLE:
        body["accessToken"] = access_token
    elif account_type == ACCOUNT_TYPE_QUICK:
        body["accessToken"] = "quick login"  # حرفياً من الكود
    elif account_type == ACCOUNT_TYPE_PASS:
        body["accessToken"] = access_token

    return body


def send_otp_detailed(phone: str, zone: str) -> dict:
    """
    إرسال رمز OTP إلى الهاتف مع إرجاع تقرير مفصل (success, message, code)
    """
    print(f"\n📱 إرسال OTP إلى {zone}-{phone} ...")
    print(f"   sign = {SEND_CODE_SIGN}")

    client = NikoClient(name="reg_temp", cfg={"credentials": {"app_id": PACKAGE_APP_ID}})
    payload = {
        "sign": SEND_CODE_SIGN,
        "phone": phone,
        "zone": zone,
        "fromSource": FROM_SOURCE_LOGIN,
    }

    try:
        resp = client.call(module="user", app_id="v.u.sendMessage", method="sendMessage", params=payload)
        print(f"   كود الاستجابة: {resp.code}, الرسالة: {resp.message}")
        ok = resp.ok() or resp.code == 200
        msg = resp.message or ("تم إرسال رمز التحقق بنجاح" if ok else "فشل إرسال رمز التحقق")
        return {
            "success": ok,
            "code": resp.code,
            "message": msg,
            "raw": resp._raw
        }
    except Exception as e:
        print(f"❌ خطأ في الاتصال: {e}")
        return {
            "success": False,
            "code": -1,
            "message": f"خطأ في الاتصال بالسيرفر: {str(e)}",
            "raw": None
        }


def send_otp(phone: str, zone: str) -> bool:
    """
    إرسال رمز OTP إلى الهاتف (ترجع True/False للتوافق مع سطر الأوامر)
    """
    res = send_otp_detailed(phone, zone)
    return res["success"]


def verify_otp_and_login_detailed(
    phone: str,
    zone: str,
    otp_code: str,
    bot_name: str,
    nickname: Optional[str] = None,
    gender: Optional[int] = 1,
    birthday: Optional[str] = None,
    invite_code: Optional[str] = None,
) -> dict:
    """
    التحقق من OTP وتسجيل الدخول مع تقرير مفصل للوحة التحكم والـ API
    """
    print(f"\n🔐 التحقق من OTP للهاتف {zone}-{phone} (البوت: {bot_name}) ...")

    client = NikoClient(name="reg_temp", cfg={"credentials": {"app_id": PACKAGE_APP_ID}})
    body = _build_login_body(
        access_token="",
        account_type=ACCOUNT_TYPE_PHONE,
        phone=phone,
        zone=zone,
        otp_code=otp_code,
    )

    try:
        resp = client.call(module="user", app_id="v.u.thirdAuth", method="thirdAuth", params=body)
        print(f"   كود الاستجابة: {resp.code}, الرسالة: {resp.message}")

        if resp.ok() or resp.code == 200:
            data = resp.data if isinstance(resp.data, dict) else {}
            raw_user_info = data.get("userInfo")
            user_info = raw_user_info if isinstance(raw_user_info, dict) else {}
            token = data.get("token") or user_info.get("token")
            uid = data.get("uid") or user_info.get("id") or user_info.get("displayId") or user_info.get("uid")
            user_id = data.get("userId") or user_info.get("userId", "")
            server_nickname = user_info.get("nickname") or data.get("nickName") or bot_name
            final_nickname = str(nickname).strip() if nickname else server_nickname

            if token and uid:
                invite_bind_ok = None
                invite_bind_msg = ""
                # إذا طلب المستخدم تحديث الاسم أو الجنس أو تاريخ الميلاد أو ربط رمز دعوة
                if nickname or gender is not None or birthday or invite_code:
                    try:
                        auth_client = NikoClient(name=bot_name, cfg={
                            "credentials": {
                                "app_id": PACKAGE_APP_ID,
                                "token": token,
                                "uid": int(uid),
                                "user_id": str(user_id),
                            },
                            "profile": {
                                "nickname": final_nickname,
                                "head_img": "",
                            }
                        })
                        if nickname or gender is not None or birthday:
                            niko_sex = 0 if gender in (0, 2, "0", "2", "female") else 1
                            auth_client.update_user_sex(niko_sex)
                            auth_client.update_user_profile(
                                nickname=final_nickname if nickname else None,
                                birthday=birthday,
                            )
                        if invite_code and str(invite_code).strip():
                            inv_resp = auth_client.bind_invite_code(str(invite_code).strip())
                            invite_bind_ok = bool(inv_resp.ok() or inv_resp.code == 200)
                            invite_bind_msg = inv_resp.message or ("تم ربط رمز الدعوة بنجاح" if invite_bind_ok else "تعذر ربط رمز الدعوة")
                    except Exception as e:
                        print(f"   ⚠️ تعذر تحديث بيانات البروفايل/الدعوة فورياً: {e}")

                account_data = {
                    "name":     bot_name,
                    "uid":      str(uid),
                    "user_id":  str(user_id),
                    "token":    token,
                    "nickname": final_nickname,
                    "gender":   gender if gender is not None else 1,
                    "birthday": birthday or "",
                    "phone":    phone,
                    "zone":     zone,
                    "enabled":  True,
                }
                _save_account(account_data)
                print(f"\n✅ تم إنشاء الحساب بنجاح!")
                print(f"   الاسم:    {final_nickname}")
                print(f"   UID:      {uid}")
                print(f"   UserID:   {user_id}")
                print(f"   Token:    {token}")
                print(f"   Bot:      {bot_name}")
                print(f"   الجلسة:   sessions/{bot_name}.json")
                result_dict = {
                    "success": True,
                    "code": resp.code,
                    "message": "تم تأكيد الرمز وتسجيل الحساب بنجاح!",
                    "account": account_data
                }
                if invite_bind_ok is not None:
                    result_dict["invite_bind_ok"] = invite_bind_ok
                    result_dict["invite_bind_message"] = invite_bind_msg
                return result_dict
            else:
                print(f"❌ لم يتم العثور على token/uid في الاستجابة")
                return {
                    "success": False,
                    "code": resp.code,
                    "message": "استجابة غير مكتملة من السيرفر (لم يتم العثور على التوكن أو UID)",
                    "account": None
                }
        else:
            print(f"❌ فشل تسجيل الدخول: {resp._raw}")
            err_msg = resp.message or "رمز التحقق غير صحيح أو انتهت صلاحيته"
            return {
                "success": False,
                "code": resp.code,
                "message": err_msg,
                "account": None
            }
    except Exception as e:
        print(f"❌ خطأ في الاتصال: {e}")
        return {
            "success": False,
            "code": -1,
            "message": f"خطأ أثناء الاتصال: {str(e)}",
            "account": None
        }


def verify_otp_and_login(
    phone: str,
    zone: str,
    otp_code: str,
    bot_name: str,
) -> dict | None:
    """
    التحقق من OTP وتسجيل الدخول — ترجع بيانات الحساب إذا نجح (للتوافق مع سطر الأوامر)
    """
    res = verify_otp_and_login_detailed(phone, zone, otp_code, bot_name)
    return res.get("account")


def _next_bot_name() -> str:
    """استنتاج اسم البوت التالي تلقائياً مثل bot6 أو bot7"""
    existing = set()
    if os.path.exists(ACCOUNTS_FILE):
        try:
            with open(ACCOUNTS_FILE, "r", encoding="utf-8") as f:
                d = json.load(f)
                existing = set(d.get("accounts", {}).keys())
        except Exception:
            pass
    i = 1
    while f"bot{i}" in existing:
        i += 1
    return f"bot{i}"


def register_quick(
    bot_name: str = "",
    nickname: Optional[str] = None,
    gender: Optional[int] = 1,
    birthday: Optional[str] = None,
    country_code: str = "IN",
    app_name: str = "niko_in",
    invite_code: Optional[str] = None,
) -> dict:
    """
    إنشاء حساب جديد فوراً وبشكل رسمي عبر Quick Login (accountType=7)
    مع إمكانية تحديد الجنس وتاريخ الميلاد والاسم المستعار واختيار الدولة والتطبيق (Niko أو Taka Lite).
    """
    if not bot_name:
        bot_name = _next_bot_name()
    bot_name = bot_name.lower().strip()

    app_cfg = _get_app_config(app_name)
    pkg_app_id = app_cfg["app_id"]
    pkg_sign = app_cfg["sign"]
    base_url = app_cfg["base_url"]

    # تحويل الجنس لمعيار Niko الرسمي: 0 = أنثى (Female)، 1 = ذكر (Male)
    niko_sex = 0 if gender in (0, 2, "0", "2", "female") else 1

    country_code = (country_code or app_cfg.get("default_country", "IN")).upper().strip() or "IN"
    c_lower = country_code.lower()
    lang_code = app_cfg.get("default_lang", "en")
    time_zones = {
        "IN": "Asia/Kolkata",
        "PK": "Asia/Karachi",
        "BD": "Asia/Dhaka",
        "NP": "Asia/Kathmandu",
        "LK": "Asia/Colombo",
        "AE": "Asia/Dubai",
        "SA": "Asia/Riyadh",
        "GB": "Europe/London",
        "US": "America/New_York",
    }
    tz = time_zones.get(country_code, "Asia/Kolkata")

    print(f"\n⚡ إنشاء حساب جديد عبر Quick Login لـ [{app_cfg['label']}] (البوت: {bot_name}, الدولة: {country_code}, الجنس: {'أنثى 👧' if niko_sex == 0 else 'ذكر 👦'}) ...")

    dev_info = _random_device_info()
    dev_id = dev_info["device_id"]
    gps_adid = dev_info["gps_adid"]
    dev_model = dev_info["device_model"]
    brand = dev_info["brand"]
    android_ver = dev_info["android_version"]

    client = NikoClient(name="reg_temp", cfg={
        "app_name": app_cfg["app_name"],
        "credentials": {"app_id": pkg_app_id},
        "device": {
            "device_id": dev_id,
            "gps_adid": gps_adid,
            "brand": brand,
            "model": dev_model,
            "android_version": android_ver,
            "lang": lang_code,
            "sys_language": lang_code,
            "sys_country_code": country_code,
            "sim_country_code": c_lower,
        }
    }, base_url=base_url)

    body = {
        "accountType": ACCOUNT_TYPE_QUICK,
        "accessToken": "quick login",
        "sign": pkg_sign,
        "countryCode": country_code,
        "countryCodeSource": {
            "simCode": c_lower,
            "ispCode": "",
            "timeZoneCode": tz,
            "ipCode": ""
        },
        "deviceModel": dev_model,
        "multiLang": lang_code,
        "aaid": dev_id,
        "phoneState": "0",
        "accountId": "",
        "undeleteAccount": False,
        "packageAppId": pkg_app_id,
    }

    try:
        resp = client.call(module="user", app_id="v.u.thirdAuth", method="thirdAuth", params=body)
        print(f"   كود الاستجابة: {resp.code}, الرسالة: {resp.message}")

        if resp.ok() or resp.code == 200:
            data = resp.data if isinstance(resp.data, dict) else {}
            user_info = data.get("userInfo") or {}
            token = data.get("token") or user_info.get("token")
            uid = data.get("uid") or user_info.get("id") or user_info.get("displayId") or user_info.get("uid")
            user_id = data.get("userId") or user_info.get("userId", "")
            # الاسم المعين تلقائياً من سيرفر Niko
            server_nickname = str(user_info.get("nickname") or data.get("nickName") or "").strip()
            final_nickname = str(nickname).strip() if nickname else (server_nickname if server_nickname else bot_name)
            head_img = str(user_info.get("headImg") or "").strip()

            if token and uid:
                invite_bind_ok = None
                invite_bind_msg = ""
                # تحديث بيانات البروفايل (الجنس، الاسم، البلد، تاريخ الميلاد) وربط رمز الدعوة إن وُجد
                try:
                    auth_client = NikoClient(name=bot_name, cfg={
                        "app_name": app_cfg["app_name"],
                        "credentials": {
                            "app_id": pkg_app_id,
                            "token": token,
                            "uid": int(uid),
                            "user_id": str(user_id),
                        },
                        "profile": {
                            "nickname": final_nickname,
                            "head_img": head_img,
                            "sex": niko_sex,
                            "country_code": country_code,
                        },
                        "device": {
                            "device_id": dev_id,
                            "brand": brand,
                            "model": dev_model,
                            "android_version": android_ver,
                            "lang": lang_code,
                            "sys_language": lang_code,
                            "sys_country_code": country_code,
                            "sim_country_code": c_lower,
                            "gps_adid": gps_adid,
                        }
                    }, base_url=base_url)

                    # 1. تعيين الجنس رسمياً في خوادم Niko عبر updateUserSex
                    auth_client.update_user_sex(niko_sex)

                    # 2. تحديث الاسم والبلد وتاريخ الميلاد
                    auth_client.update_user_profile(
                        nickname=final_nickname if nickname else None,
                        country_code=country_code,
                        birthday=birthday,
                    )

                    # 3. ربط رمز دعوة الصديق فور إنشاء الحساب إن وُجد
                    if invite_code and str(invite_code).strip():
                        inv_resp = auth_client.bind_invite_code(str(invite_code).strip())
                        invite_bind_ok = bool(inv_resp.ok() or inv_resp.code == 200)
                        invite_bind_msg = inv_resp.message or ("تم ربط رمز الدعوة بنجاح" if invite_bind_ok else "تعذر ربط رمز الدعوة")
                except Exception as e:
                    print(f"   ⚠️ تعذر تحديث بيانات البروفايل/الدعوة فورياً: {e}")

                account_data = {
                    "name":             bot_name,
                    "uid":              str(uid),
                    "user_id":          str(user_id),
                    "token":            token,
                    "nickname":         final_nickname,
                    "head_img":         head_img,
                    "gender":           niko_sex,
                    "country_code":     country_code,
                    "lang":             lang_code,
                    "birthday":         birthday or "",
                    "app_name":         app_cfg["app_name"],
                    "app_id":           pkg_app_id,
                    "package_name":     app_cfg["package_name"],
                    "phone":            "",
                    "zone":             "",
                    "enabled":          True,
                    "device_id":        dev_id,
                    "brand":            brand,
                    "device_model":     dev_model,
                    "android_version":  android_ver,
                    "gps_adid":         gps_adid,
                }
                _save_account(account_data)
                print(f"\n🎉 تم إنشاء الحساب بنجاح عبر Quick Login!")
                print(f"   الاسم:    {nickname}")
                print(f"   UID:      {uid}")
                print(f"   UserID:   {user_id}")
                print(f"   Token:    {token}")
                print(f"   Bot:      {bot_name}")
                print(f"   الجلسة:   sessions/{bot_name}.json")
                result_dict = {
                    "success": True,
                    "code": resp.code,
                    "message": "تم إنشاء الحساب بنجاح عبر Quick Login!",
                    "account": account_data
                }
                if invite_bind_ok is not None:
                    result_dict["invite_bind_ok"] = invite_bind_ok
                    result_dict["invite_bind_message"] = invite_bind_msg
                return result_dict
            else:
                print(f"❌ لم يتم العثور على token/uid في الاستجابة")
                return {
                    "success": False,
                    "code": resp.code,
                    "message": "استجابة غير مكتملة من السيرفر",
                    "account": None
                }
        else:
            print(f"❌ فشل تسجيل Quick Login: {resp._raw}")
            err_msg = resp.message or "فشل Quick Login"
            if resp.code == 30010862:
                err_msg = "تم بلوغ الحد الأقصى المسموح به لإنشاء حسابات الزوار السريعة من هذا العنوان مؤقتاً (كود السيرفر: 30010862). يرجى المحاولة لاحقاً أو استخدام خيار التسجيل برقم الهاتف."
            return {
                "success": False,
                "code": resp.code,
                "message": err_msg,
                "account": None
            }
    except Exception as e:
        print(f"❌ خطأ في الاتصال: {e}")
        return {
            "success": False,
            "code": -1,
            "message": str(e),
            "account": None
        }


def try_quick_login() -> dict | None:
    """للتوافق — ينفذ register_quick"""
    res = register_quick()
    return res.get("account")


def login_with_password_detailed(
    account_id: str,
    password: str,
    bot_name: str = "",
    app_name: str = "niko_in",
    country_code: str = "IN",
) -> dict:
    """
    تسجيل الدخول بحساب قائم باستخدام معرّف الحساب (ID / UID) وكلمة المرور (accountType=10)
    وحفظ الجلسة والتوكن في accounts.json و sessions/<bot>.json و SQLite.
    المصدر: NikoAccountLoginActivity.java & NikoLoginViewModel.java (accountType=10)
    """
    clean_account_id = str(account_id or "").strip()
    clean_password = str(password or "").strip()
    if not clean_account_id or not clean_password:
        return {
            "success": False,
            "code": -2,
            "message": "يرجى إدخال معرّف الحساب (ID) وكلمة المرور",
            "account": None,
        }

    if not bot_name:
        bot_name = _next_bot_name()
    bot_name = bot_name.lower().strip()

    app_cfg = _get_app_config(app_name)
    pkg_app_id = app_cfg["app_id"]
    pkg_sign = app_cfg["sign"]
    base_url = app_cfg["base_url"]
    c_code = (country_code or app_cfg.get("default_country", "IN")).upper().strip() or "IN"
    c_lower = c_code.lower()
    lang_code = app_cfg.get("default_lang", "en")

    dev_info = _random_device_info()
    dev_id = dev_info["device_id"]
    gps_adid = dev_info["gps_adid"]
    dev_model = dev_info["device_model"]
    brand = dev_info["brand"]
    android_ver = dev_info["android_version"]

    client = NikoClient(name="reg_temp", cfg={
        "app_name": app_cfg["app_name"],
        "credentials": {"app_id": pkg_app_id},
        "device": {
            "device_id": dev_id,
            "gps_adid": gps_adid,
            "brand": brand,
            "model": dev_model,
            "android_version": android_ver,
            "lang": lang_code,
            "sys_language": lang_code,
            "sys_country_code": c_code,
            "sim_country_code": c_lower,
        }
    }, base_url=base_url)

    body = {
        "accountType": ACCOUNT_TYPE_PASS,
        "accessToken": clean_password,
        "accountId": clean_account_id,
        "sign": pkg_sign,
        "countryCode": c_code,
        "countryCodeSource": {
            "simCode": c_lower,
            "ispCode": "",
            "timeZoneCode": "Asia/Kolkata",
            "ipCode": "",
        },
        "deviceModel": dev_model,
        "multiLang": lang_code,
        "aaid": dev_id,
        "phoneState": "0",
        "undeleteAccount": False,
        "packageAppId": pkg_app_id,
    }

    try:
        resp = client.call(module="user", app_id="v.u.thirdAuth", method="thirdAuth", params=body)
        if resp.ok() or resp.code == 200:
            data = resp.data if isinstance(resp.data, dict) else {}
            user_info = data.get("userInfo") or {}
            token = data.get("token") or user_info.get("token")
            uid = data.get("uid") or user_info.get("id") or user_info.get("displayId") or user_info.get("uid") or clean_account_id
            user_id = data.get("userId") or user_info.get("userId", "")
            nickname = str(user_info.get("nickname") or data.get("nickName") or bot_name).strip()
            head_img = str(user_info.get("headImg") or "").strip()
            raw_sex = user_info.get("sex")
            niko_sex = 0 if raw_sex in (0, 2, "0", "2") else 1

            if token and uid:
                account_data = {
                    "name": bot_name,
                    "uid": str(uid),
                    "user_id": str(user_id),
                    "token": token,
                    "nickname": nickname,
                    "head_img": head_img,
                    "gender": niko_sex,
                    "country_code": str(user_info.get("countryCode") or c_code).upper(),
                    "lang": lang_code,
                    "birthday": str(user_info.get("birthday") or ""),
                    "app_name": app_cfg["app_name"],
                    "app_id": pkg_app_id,
                    "package_name": app_cfg["package_name"],
                    "phone": str(user_info.get("phone") or user_info.get("mobileNumber") or ""),
                    "zone": str(user_info.get("zone") or user_info.get("mobileZone") or ""),
                    "enabled": True,
                    "device_id": dev_id,
                    "brand": brand,
                    "device_model": dev_model,
                    "android_version": android_ver,
                    "gps_adid": gps_adid,
                }
                _save_account(account_data)
                return {
                    "success": True,
                    "code": resp.code,
                    "message": "تم تسجيل الدخول بالـ ID وكلمة المرور وحفظ الحساب بنجاح!",
                    "account": account_data,
                }
            return {
                "success": False,
                "code": resp.code,
                "message": "استجابة غير مكتملة من السيرفر (لا يوجد token/uid)",
                "account": None,
            }
        return {
            "success": False,
            "code": resp.code,
            "message": resp.message or "فشل تسجيل الدخول — تأكد من معرّف الحساب وكلمة المرور",
            "account": None,
        }
    except Exception as e:
        return {
            "success": False,
            "code": -1,
            "message": f"خطأ في الاتصال بالسيرفر: {str(e)}",
            "account": None,
        }


def _save_account(account_data: dict):
    """
    حفظ حساب جديد بملفين:

    1. accounts.json  ← credentials فقط (uid, token, app_id)
    2. sessions/<bot>.json  ← بيانات الجلسة الكاملة (profile, device, session)

    هذا يجعل كل بوت له ملفه المستقل الذي يتحدث تلقائياً.
    """
    bot_name = account_data["name"].lower()
    device_id = account_data.get("device_id") or _random_android_id()
    device_model = account_data.get("device_model") or _random_device_model()
    gps_adid = account_data.get("gps_adid") or str(uuid.uuid4())
    if account_data.get("phone"):
        notes_str = f"تسجيل بالهاتف {account_data.get('zone','')}-{account_data.get('phone','')}"
    else:
        notes_str = "تسجيل فوري عبر Quick Login"

    # ── 1. تحديث accounts.json (credentials فقط) ──────────────────────────────
    root = {}
    if os.path.exists(ACCOUNTS_FILE):
        try:
            with open(ACCOUNTS_FILE, "r", encoding="utf-8") as f:
                root = json.load(f)
        except Exception:
            root = {}

    if "accounts" not in root:
        root["_comment"] = "ملف بيانات حسابات Niko Party"
        root["_version"] = 2
        root["_app"]     = "com.niko.party"
        root["_api_base"] = API_BASE_URL
        root["accounts"] = {}

    target_app_id = account_data.get("app_id") or PACKAGE_APP_ID
    if account_data.get("app_name"):
        target_app_name = account_data["app_name"]
    elif target_app_id == TAKALITE_PACKAGE_APP_ID:
        target_app_name = "takalite"
    elif target_app_id == NIKO_IN_PACKAGE_APP_ID:
        target_app_name = "niko_in"
    else:
        target_app_name = "niko"

    saved_country = str(account_data.get("country_code") or ("IN" if target_app_name == "niko_in" else "SA")).upper()
    saved_lang = str(account_data.get("lang") or ("en" if target_app_name == "niko_in" or saved_country == "IN" else "ar")).lower()

    root["accounts"][bot_name] = {
        "enabled": True,
        "app_name": target_app_name,
        "label":   account_data.get("nickname", bot_name),
        "credentials": {
            "user_id": account_data.get("user_id", ""),
            "uid":     int(account_data["uid"]),
            "token":   account_data["token"],
            "app_id":  target_app_id,
            "app_name": target_app_name,
        },
        "profile": {
            "nickname": account_data.get("nickname", bot_name),
            "head_img": account_data.get("head_img", ""),
            "gender":   account_data.get("gender", 1),
            "birthday": account_data.get("birthday", ""),
            "country_code": saved_country,
        },
        "device": {
            "device_id": device_id,
            "brand": account_data.get("brand", "Samsung"),
            "model": device_model,
            "android_version": account_data.get("android_version", "14"),
            "lang": saved_lang,
            "sys_language": saved_lang,
            "sys_country_code": saved_country,
            "sim_country_code": saved_country.lower(),
            "gps_adid": gps_adid,
        },
        "session": {
            "notes": notes_str,
        },
    }
    if account_data.get("phone"):
        root["accounts"][bot_name]["credentials"]["phone"] = account_data["phone"]
        root["accounts"][bot_name]["credentials"]["zone"]  = account_data["zone"]

    with open(ACCOUNTS_FILE, "w", encoding="utf-8") as f:
        json.dump(root, f, ensure_ascii=False, indent=2)
    print(f"   📋 تم تسجيل الحساب في accounts.json")

    # ── 2. إنشاء ملف الجلسة المستقل:  sessions/<bot>.json ───────────────────
    save_account_full(
        name        = bot_name,
        credentials = {
            "user_id": account_data.get("user_id", ""),
            "uid":     int(account_data["uid"]),
            "token":   account_data["token"],
            "app_id":  target_app_id,
            "app_name": target_app_name,
            "phone":   account_data.get("phone", ""),
            "zone":    account_data.get("zone", ""),
        },
        profile = {
            "nickname": account_data.get("nickname", bot_name),
            "head_img": account_data.get("head_img", ""),
            "gender":   account_data.get("gender", 1),
            "birthday": account_data.get("birthday", ""),
            "country_code": saved_country,
        },
        device = {
            "device_id":       device_id,
            "brand":           account_data.get("brand", "Samsung"),
            "model":           device_model,
            "android_version": account_data.get("android_version", "14"),
            "lang":            saved_lang,
            "sys_language":    saved_lang,
            "sys_country_code": saved_country,
            "sim_country_code": saved_country.lower(),
            "gps_adid":        gps_adid,
        },
        notes = notes_str,
    )
    sess_path = _session_file(bot_name)
    print(f"   💾 تم إنشاء ملف الجلسة: sessions/{bot_name}.json")

    # ── 3. مزامنة مع قاعدة بيانات SQLite إن وجدت ──────────────────────────────
    try:
        from src.infrastructure.database.repositories import AccountRepository, Account
        repo = AccountRepository()
        acc_entity = Account(
            bot_name=bot_name,
            username=bot_name,
            user_id=str(account_data.get("user_id", "")),
            token=account_data.get("token", ""),
            app_id=target_app_id,
            device_id=device_id,
            nickname=account_data.get("nickname", bot_name),
            head_img=account_data.get("head_img", ""),
            display_id=str(account_data.get("uid", "")),
            gender=int(account_data.get("gender", 1)),
            phone=account_data.get("phone", None),
        )
        existing = repo.get_by_bot_name(bot_name)
        if existing:
            repo.update(bot_name, {
                "user_id": acc_entity.user_id,
                "token": acc_entity.token,
                "app_id": acc_entity.app_id,
                "nickname": acc_entity.nickname,
                "head_img": acc_entity.head_img,
                "display_id": acc_entity.display_id,
                "gender": acc_entity.gender,
                "phone": acc_entity.phone,
            })
        else:
            repo.create(acc_entity)
        print(f"   🗄️ تم مزامنة الحساب مع قاعدة بيانات SQLite")
    except Exception:
        pass


def list_accounts():
    """عرض الحسابات الحالية مع حالة ملف الجلسة لكل بوت"""
    if not os.path.exists(ACCOUNTS_FILE):
        print("❌ لا يوجد ملف accounts.json")
        return

    with open(ACCOUNTS_FILE, "r", encoding="utf-8") as f:
        root = json.load(f)

    accounts = root.get("accounts", root)
    accounts = {k: v for k, v in accounts.items()
                if isinstance(v, dict) and not k.startswith("_")}

    # جمع ملفات الجلسات الموجودة
    sess_files = set()
    if os.path.isdir(SESSIONS_DIR):
        sess_files = {f.replace(".json", "") for f in os.listdir(SESSIONS_DIR) if f.endswith(".json")}

    print(f"\n{'═'*62}")
    print(f"  الحسابات ({len(accounts)}) + ملفات الجلسات في sessions/")
    print(f"{'═'*62}")
    for name, info in accounts.items():
        status   = "✅" if info.get("enabled", True) else "❌"
        creds    = info.get("credentials", info)
        uid      = creds.get("uid", "?")
        label    = info.get("label", name)
        has_sess = "📄" if name in sess_files else "  "
        phone_str = ""
        if creds.get("phone"):
            phone_str = f"  📱{creds.get('zone','')}-{creds.get('phone','')}"
        # التحقق من الهاتف وآخر دخول من ملف الجلسة إن وُجد
        last_in = ""
        if name in sess_files:
            try:
                sp = os.path.join(SESSIONS_DIR, f"{name}.json")
                with open(sp, "r", encoding="utf-8") as sf:
                    sd = json.load(sf)
                ll = sd.get("session", {}).get("last_login", "")
                if ll:
                    last_in = "  🕐 " + ll[11:19]  # HH:MM:SS فقط
                s_creds = sd.get("credentials", {})
                if not phone_str and s_creds.get("phone"):
                    phone_str = f"  📱{s_creds.get('zone','')}-{s_creds.get('phone','')}"
            except Exception:
                pass
        print(f"  {status} {has_sess} {name:10} uid={str(uid):14}({label}){phone_str}{last_in}")

    print(f"{'═'*62}")
    print(f"  📁 sessions/ : {len(sess_files)} ملف → " +
          ", ".join(sorted(sess_files)) if sess_files else "  📁 sessions/ : فارغ")
    print(f"{'═'*62}\n")


def _print_guide():
    """دليل استخدام شامل"""
    print("""
╔══════════════════════════════════════════════════════════════════╗
║           دليل تسجيل حسابات Niko Party الجديدة                  ║
╠══════════════════════════════════════════════════════════════════╣
║                                                                  ║
║  المتطلبات:                                                      ║
║    • رقم هاتف يمكنه استقبال SMS                                  ║
║    • يمكن شراء أرقام مؤقتة من:                                   ║
║      - https://sms-activate.org  (رخيص جداً ~0.1$)              ║
║      - https://5sim.net                                          ║
║      - https://onlinesim.io                                      ║
║      - https://smspva.com                                        ║
║                                                                  ║
║  الخطوات:                                                        ║
║                                                                  ║
║  1) إرسال OTP:                                                   ║
║     python3 niko_register.py send 966XXXXXXXXX 966               ║
║     (الرقم بدون +، رمز الدولة 966 للسعودية)                     ║
║                                                                  ║
║  2) بعد استلام OTP (رمز 4-6 أرقام):                             ║
║     python3 niko_register.py verify 966XXXXXXXXX 966 123456 bot5 ║
║                                                                  ║
║  3) تسجيل سريع وفوري (بدون هاتف ولا OTP):                         ║
║     python3 niko_register.py quick                               ║
║     python3 niko_register.py quick bot6                          ║
║                                                                  ║
║  4) عرض الحسابات:                                                ║
║     python3 niko_register.py list                                ║
║                                                                  ║
║  أمثلة على أرقام لدول شائعة في Niko:                            ║
║    السعودية: zone=966  phone=5XXXXXXXX                           ║
║    الإمارات: zone=971  phone=5XXXXXXXX                           ║
║    مصر:      zone=20   phone=1XXXXXXXXX                          ║
║    الكويت:   zone=965  phone=XXXXXXXX                            ║
║    الهند:    zone=91   phone=XXXXXXXXXX                          ║
║                                                                  ║
╚══════════════════════════════════════════════════════════════════╝
""")


# ─── واجهة سطر الأوامر ───────────────────────────────────────────────────────
if __name__ == "__main__":
    args = sys.argv[1:]

    if not args or args[0] in ("-h", "--help", "help"):
        _print_guide()
        sys.exit(0)

    cmd = args[0].lower()

    # ── إرسال OTP ─────────────────────────────────────────────────────────────
    if cmd == "send":
        if len(args) < 3:
            print("الاستخدام: python3 niko_register.py send <phone> <zone>")
            print("مثال:      python3 niko_register.py send 512345678 966")
            print("أو:        python3 niko_register.py send 714756811 967")
            sys.exit(1)
        raw_phone = args[1].lstrip("+")
        zone      = args[2].lstrip("+")
        # تنظيف: إذا أدخل المستخدم الرقم مسبوقاً برمز الدولة (مثلاً 966512345678)
        if raw_phone.startswith(zone) and len(raw_phone) > len(zone):
            phone = raw_phone[len(zone):]
        else:
            phone = raw_phone

        success = send_otp(phone, zone)
        if success:
            print(f"\n✅ تم إرسال OTP إلى (+{zone}) {phone}")
            print(f"   انتظر الرسالة ثم نفّذ:")
            print(f"   python3 niko_register.py verify {phone} {zone} <OTP> bot5")
        else:
            print(f"\n❌ فشل إرسال OTP — تأكد من صحة الرقم ومزود الخدمة")

    # ── التحقق من OTP وإنشاء الحساب ──────────────────────────────────────────
    elif cmd == "verify":
        if len(args) < 5:
            print("الاستخدام: python3 niko_register.py verify <phone> <zone> <otp> <bot_name>")
            print("مثال:      python3 niko_register.py verify 512345678 966 123456 bot5")
            sys.exit(1)
        raw_phone = args[1].lstrip("+")
        zone      = args[2].lstrip("+")
        if raw_phone.startswith(zone) and len(raw_phone) > len(zone):
            phone = raw_phone[len(zone):]
        else:
            phone = raw_phone
        otp      = args[3]
        bot_name = args[4].lower()
        result = verify_otp_and_login(phone, zone, otp, bot_name)
        if result:
            print(f"\n🎉 الحساب '{bot_name}' جاهز للاستخدام!")
            print(f"   شغّل السكربت الآن:")
            print(f"   python3 run_coordinator_v4.py {bot_name}")
        else:
            print(f"\n❌ فشل إنشاء الحساب — تحقق من رمز OTP")

    # ── Quick Login (تسجيل فوري بدون هاتف أو OTP) ────────────────────────────
    elif cmd == "quick":
        target_bot = args[1].lower() if len(args) > 1 else ""
        res = register_quick(target_bot)
        if res.get("success"):
            bname = res["account"]["name"]
            print(f"\n🎉 الحساب '{bname}' جاهز للاستخدام مباشرة!")
            print(f"   لتشغيله مع منسق الغرف:")
            print(f"   python3 run_coordinator_v4.py {bname}")
        else:
            print(f"\n❌ فشل Quick Login: {res.get('message')}")

    # ── عرض الحسابات ──────────────────────────────────────────────────────────
    elif cmd == "list":
        list_accounts()

    # ── أمر غير معروف ─────────────────────────────────────────────────────────
    else:
        print(f"❌ أمر غير معروف: '{cmd}'")
        print("الأوامر المتاحة: send | verify | quick | list | help")
        sys.exit(1)
