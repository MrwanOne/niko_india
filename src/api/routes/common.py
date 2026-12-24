"""
src/api/routes/common.py — أدوات مشتركة لقراءة وكتابة accounts.json.

تُستخدم من قِبل مسارات البوتات (bots.py) والتسجيل (register.py) بدلاً من
تكرار نفس الدوال في كل وحدة مسارات.
"""

from __future__ import annotations

import json
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from niko_client import ACCOUNTS_FILE
from src.utils.logger import logger


def get_accounts_raw() -> dict:
    """قراءة ملف accounts.json خاماً وإعادته كقاموس موحّد الشكل.

    يعيد دائماً قاموساً يحوي مفتاح ``accounts``؛ وعند غياب الملف أو
    فساد تنسيقه يعيد ``{"accounts": {}}`` مع تسجيل الخطأ في السجل.
    """
    if not os.path.exists(ACCOUNTS_FILE):
        return {"accounts": {}}
    try:
        with open(ACCOUNTS_FILE, "r", encoding="utf-8") as f:
            data = json.load(f)
        if "accounts" in data:
            return data
        return {"accounts": data}
    except Exception as e:
        logger.error(f"خطأ في قراءة accounts.json: {e}")
        return {"accounts": {}}


def suggest_next_bot_name(raw: dict) -> str:
    """Suggest the next conventional ``botN`` name from account data."""
    accounts = raw.get("accounts", {}) if isinstance(raw, dict) else {}
    if not isinstance(accounts, dict):
        accounts = {}

    existing_numbers = [
        int(name[3:])
        for name in accounts
        if name.startswith("bot") and name[3:].isdigit()
    ]
    if not existing_numbers:
        return f"bot{len(accounts) + 1}"
    for candidate in range(1, max(existing_numbers) + 2):
        if candidate not in existing_numbers:
            return f"bot{candidate}"
    return f"bot{max(existing_numbers) + 1}"


def save_accounts_raw(data: dict) -> None:
    """حفظ قاموس الحسابات إلى accounts.json بكتابة ذرّية آمنة.

    تتم الكتابة أولاً في ملف مؤقت ثم استبداله (os.replace) لتجنّب
    إتلاف الملف عند انقطاع العملية في منتصف الكتابة.
    """
    tmp = f"{ACCOUNTS_FILE}.tmp.{os.getpid()}"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp, ACCOUNTS_FILE)
