"""
src/api/routes/register.py — نقاط التسجيل السريع والهاتف (port من dashboard.py Flask).
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
from datetime import datetime
from typing import Any, Dict

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from niko_register import (
    send_otp_detailed,
    verify_otp_and_login_detailed,
    register_quick,
    login_with_password_detailed,
)
from niko_client import load_accounts, ACCOUNTS_FILE
from src.api.routes.common import get_accounts_raw, save_accounts_raw
from src.api.routes.logs import log_event
from src.utils.logger import logger

# أسماء راجعة للخلف (back-compatible aliases) حتى تبقى أي patches قديمة
# على `_get_accounts_raw` / `_save_accounts_raw` في هذه الوحدة عاملة.
_get_accounts_raw = get_accounts_raw
_save_accounts_raw = save_accounts_raw

router = APIRouter(tags=["register"])


def _suggest_next_bot_name() -> str:
    if not os.path.exists(ACCOUNTS_FILE):
        return "bot1"
    try:
        with open(ACCOUNTS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        accs = data.get("accounts", {})
        existing_nums = []
        for k in accs.keys():
            if k.startswith("bot") and k[3:].isdigit():
                existing_nums.append(int(k[3:]))
        if not existing_nums:
            return f"bot{len(accs) + 1}"
        for i in range(1, max(existing_nums) + 2):
            if i not in existing_nums:
                return f"bot{i}"
        return f"bot{max(existing_nums) + 1}"
    except Exception:
        return "bot1"


@router.post("/quick_register")
async def api_quick_register(request: Request) -> Dict[str, Any]:
    """إنشاء حساب جديد فورياً عبر Quick Login (بدون هاتف ولا OTP) مع دعم تخصيص الجنس والاسم والعمر واختيار التطبيق (Niko أو Taka Lite)."""
    payload = await request.json()
    bot_name = str(payload.get("bot_name", "")).strip().lower()
    nickname = str(payload.get("nickname", "")).strip() or None
    app_name = str(payload.get("app_name", "niko_in")).strip().lower()
    if app_name not in ("niko_in", "india", "in", "takalite", "niko"):
        app_name = "niko_in"
    if app_name in ("niko", "india", "in"):
        app_name = "niko_in"

    country_code = str(payload.get("country_code", "IN")).strip().upper() or "IN"

    # استخراج الجنس (0 أو 2 = أنثى، 1 = ذكر)
    gender_val = payload.get("gender")
    try:
        gender = int(gender_val) if gender_val is not None else 1
    except (ValueError, TypeError):
        gender = 1

    # استخراج العمر / تاريخ الميلاد (مفتاح birthday له الأولوية، وإلا يُحسب من age)
    age_val = payload.get("age")
    birthday = payload.get("birthday")
    if not birthday and age_val is not None:
        try:
            current_year = datetime.now().year
            birth_year = current_year - int(age_val)
            birthday = f"{birth_year}-01-01"
        except (ValueError, TypeError):
            birthday = None

    if not bot_name:
        bot_name = await asyncio.to_thread(_suggest_next_bot_name)

    gender_label = "أنثى 👧" if gender in (0, 2) else "ذكر 👦"
    app_label = "Taka Lite 🌟" if app_name == "takalite" else "Niko Party 🎪"
    log_event(f"⚡ بدء التسجيل السريع / كزائر للبوت '{bot_name}' على [{app_label}] (دولة: {country_code}, جنس: {gender_label}, اسم: {nickname or 'تلقائي'}, تاريخ ميلاد: {birthday or 'افتراضي'}) ...")
    logger.info(f"⚡ بدء التسجيل السريع / كزائر للبوت '{bot_name}' على [{app_label}] (دولة: {country_code}, جنس: {gender_label}, اسم: {nickname or 'تلقائي'}, تاريخ ميلاد: {birthday or 'افتراضي'}) ...")
    invite_code = str(payload.get("invite_code", "")).strip() or None
    reg_kwargs: Dict[str, Any] = {
        "bot_name": bot_name,
        "nickname": nickname,
        "gender": gender,
        "birthday": birthday,
        "country_code": country_code,
        "app_name": app_name,
    }
    if invite_code:
        reg_kwargs["invite_code"] = invite_code

    res = await asyncio.to_thread(register_quick, **reg_kwargs)

    if res.get("success"):
        acc = res.get("account", {})
        log_event(f"🎉 تم إنشاء الحساب السريع بنجاح! Bot={acc.get('name')} | UID={acc.get('uid')} | Nickname={acc.get('nickname')}")
        logger.info(f"🎉 تم إنشاء الحساب السريع بنجاح! Bot={acc.get('name')} | UID={acc.get('uid')} | Nickname={acc.get('nickname')}")
        try:
            c = await asyncio.to_thread(load_accounts, bot_name)
            bal_resp = await asyncio.to_thread(c.get_balance)
            if bal_resp.ok() and isinstance(bal_resp.data, dict):
                pass  # balance cached elsewhere
        except Exception:
            pass
    else:
        log_event(f"❌ فشل التسجيل السريع: {res.get('message')}")
        logger.warning(f"❌ فشل التسجيل السريع: {res.get('message')}")

    return res


@router.post("/send_otp")
async def api_send_otp(request: Request) -> Dict[str, Any]:
    """إرسال رمز OTP إلى الهاتف المحدد."""
    payload = await request.json()
    raw_phone = str(payload.get("phone", "")).strip().lstrip("+")
    zone = str(payload.get("zone", "")).strip().lstrip("+")

    if not raw_phone or not zone:
        return JSONResponse(status_code=400, content={"success": False, "message": "يرجى إدخال رقم الهاتف ورمز الدولة بشكل صحيح"})

    if raw_phone.startswith(zone) and len(raw_phone) > len(zone):
        phone = raw_phone[len(zone):]
    else:
        phone = raw_phone

    log_event(f"طلب إرسال OTP إلى (+{zone}) {phone} ...")
    logger.info(f"طلب إرسال OTP إلى (+{zone}) {phone} ...")
    result = await asyncio.to_thread(send_otp_detailed, phone=phone, zone=zone)
    log_event(f"نتيجة إرسال OTP: {result.get('message')} (كود: {result.get('code')})")
    logger.info(f"نتيجة إرسال OTP: {result.get('message')} (كود: {result.get('code')})")

    return result


@router.post("/verify_otp")
async def api_verify_otp(request: Request) -> Dict[str, Any]:
    """التحقق من كود OTP وتسجيل الحساب الجديد وحفظه مع دعم الجنس والاسم والعمر."""
    payload = await request.json()
    raw_phone = str(payload.get("phone", "")).strip().lstrip("+")
    zone = str(payload.get("zone", "")).strip().lstrip("+")
    # قبول "code" كاسم بديل (alias) لـ "otp"
    otp_code = str(payload.get("otp", "") or payload.get("code", "")).strip()
    bot_name = str(payload.get("bot_name", "")).strip().lower()
    nickname = str(payload.get("nickname", "")).strip() or None

    # استخراج الجنس (1 = ذكر، 2 = أنثى)
    gender_val = payload.get("gender")
    try:
        gender = int(gender_val) if gender_val is not None else 1
    except (ValueError, TypeError):
        gender = 1

    # استخراج العمر / تاريخ الميلاد (مفتاح birthday له الأولوية، وإلا يُحسب من age)
    age_val = payload.get("age")
    birthday = payload.get("birthday")
    if not birthday and age_val is not None:
        try:
            current_year = datetime.now().year
            birth_year = current_year - int(age_val)
            birthday = f"{birth_year}-01-01"
        except (ValueError, TypeError):
            birthday = None

    if not raw_phone or not zone or not otp_code:
        return JSONResponse(status_code=400, content={"success": False, "message": "جميع الحقول (الرقم، رمز الدولة، رمز التحقق) مطلوبة"})

    if not bot_name:
        bot_name = await asyncio.to_thread(_suggest_next_bot_name)

    if raw_phone.startswith(zone) and len(raw_phone) > len(zone):
        phone = raw_phone[len(zone):]
    else:
        phone = raw_phone

    gender_label = "ذكر 👦" if gender == 1 else "أنثى 👧"
    log_event(f"التحقق من OTP ({otp_code}) للبوت '{bot_name}' (جنس: {gender_label}, اسم: {nickname or 'تلقائي'}) ...")
    logger.info(f"التحقق من OTP ({otp_code}) للبوت '{bot_name}' (جنس: {gender_label}, اسم: {nickname or 'تلقائي'}) ...")
    invite_code = str(payload.get("invite_code", "")).strip() or None
    verify_kwargs: Dict[str, Any] = {
        "phone": phone,
        "zone": zone,
        "otp_code": otp_code,
        "bot_name": bot_name,
        "nickname": nickname,
        "gender": gender,
        "birthday": birthday,
    }
    if invite_code:
        verify_kwargs["invite_code"] = invite_code

    res = await asyncio.to_thread(verify_otp_and_login_detailed, **verify_kwargs)

    if res.get("success"):
        acc = res.get("account", {})
        log_event(f"🎉 تم تسجيل الحساب بنجاح! UID={acc.get('uid')} | Nickname={acc.get('nickname')}")
        logger.info(f"🎉 تم تسجيل الحساب بنجاح! UID={acc.get('uid')} | Nickname={acc.get('nickname')}")

    return res


@router.post("/login_password")
async def api_login_password(request: Request) -> Dict[str, Any]:
    """تسجيل الدخول إلى حساب قائم باستخدام معرّف الحساب (ID / UID) وكلمة المرور (accountType=10)."""
    payload = await request.json()
    account_id = str(payload.get("account_id", "") or payload.get("uid", "")).strip()
    password = str(payload.get("password", "")).strip()
    bot_name = str(payload.get("bot_name", "")).strip().lower()
    app_name = str(payload.get("app_name", "niko_in")).strip().lower()
    if app_name not in ("niko_in", "takalite"):
        app_name = "niko_in"
    country_code = str(payload.get("country_code", "IN")).strip().upper() or "IN"

    if not account_id or not password:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "يرجى إدخال معرّف الحساب (ID) وكلمة المرور"},
        )

    if not bot_name:
        bot_name = await asyncio.to_thread(_suggest_next_bot_name)

    log_event(f"🔑 محاولة تسجيل الدخول بالـ ID ({account_id}) وكلمة المرور للبوت '{bot_name}'...")
    logger.info(f"🔑 محاولة تسجيل الدخول بالـ ID ({account_id}) وكلمة المرور للبوت '{bot_name}'...")
    res = await asyncio.to_thread(
        login_with_password_detailed,
        account_id=account_id,
        password=password,
        bot_name=bot_name,
        app_name=app_name,
        country_code=country_code,
    )

    if res.get("success"):
        acc = res.get("account", {})
        log_event(f"🎉 تم تسجيل الدخول بنجاح! Bot={acc.get('name')} | UID={acc.get('uid')} | Nickname={acc.get('nickname')}")
        logger.info(f"🎉 تم تسجيل الدخول بنجاح! Bot={acc.get('name')} | UID={acc.get('uid')} | Nickname={acc.get('nickname')}")
    else:
        log_event(f"❌ فشل تسجيل الدخول بكلمة المرور: {res.get('message')}")
        logger.warning(f"❌ فشل تسجيل الدخول بكلمة المرور: {res.get('message')}")

    return res
