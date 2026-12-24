"""
src/api/routes/bots.py — نقاط التحكم بالبوتات والأرصدة (port من dashboard.py Flask).
"""

from __future__ import annotations

import asyncio
import os
import random
import sys
import threading
import time
from datetime import datetime
from typing import Any, Dict, Optional

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from niko_client import AR_APP_ID_PRO, NikoClient, load_accounts
from niko_register import NIKO_PACKAGE_APP_ID, TAKALITE_PACKAGE_APP_ID, _save_account
from src.api.routes.common import get_accounts_raw, save_accounts_raw, suggest_next_bot_name
from src.api.routes.logs import log_event
from src.utils.logger import logger

# أسماء راجعة للخلف (back-compatible aliases) حتى تبقى الـ patches في
# الاختبارات (`src.api.routes.bots._get_accounts_raw`) وعلى `_save_accounts_raw` عاملة.
_get_accounts_raw = get_accounts_raw
_save_accounts_raw = save_accounts_raw

router = APIRouter(tags=["bots"])

_cache_lock = threading.Lock()
_balances_cache: Dict[str, Dict[str, Any]] = {}


def update_bot_balance_cache(
    bot_name: str,
    coins: int,
    beans: Optional[int] = None,
    game_coins: Optional[int] = None,
) -> Dict[str, Any]:
    """تحديث رصيد البوت في الكاش الداخلي وإرجاع البيانات المحدثة."""
    with _cache_lock:
        cached = _balances_cache.setdefault(
            bot_name,
            {
                "coins": 0,
                "beans": 0,
                "game_coins": 0,
            },
        )
        cached["coins"] = max(0, int(coins))
        if beans is not None:
            cached["beans"] = int(beans)
        if game_coins is not None:
            cached["game_coins"] = int(game_coins)
        cached["time"] = time.time()
        cached["time_str"] = time.strftime("%H:%M:%S")
        return dict(cached)


def deduct_bot_coins_cache(bot_name: str, amount: int) -> Optional[int]:
    """خصم مبلغ من رصيد العملات في الكاش عند إرسال هدية كإجراء احتياطي."""
    with _cache_lock:
        cached = _balances_cache.get(bot_name)
        if cached and "coins" in cached:
            cached["coins"] = max(0, int(cached["coins"]) - int(amount))
            cached["time"] = time.time()
            cached["time_str"] = time.strftime("%H:%M:%S")
            return cached["coins"]
    return None


def fetch_and_cache_bot_balance(client: NikoClient) -> Optional[Dict[str, Any]]:
    """جلب الرصيد الحقيقي من خادم Niko وتحديث الكاش الداخلي فوراً."""
    try:
        r = client.get_balance()
        if r.ok() and isinstance(r.data, dict):
            coins = int(r.data.get("coinNum", 0))
            beans = int(r.data.get("beanNum", 0))
            game_coins = int(r.data.get("gameCoinNum", 0))
            with _cache_lock:
                _balances_cache[client.name] = {
                    "coins": coins,
                    "beans": beans,
                    "game_coins": game_coins,
                    "time": time.time(),
                    "time_str": time.strftime("%H:%M:%S"),
                }
            return {
                "success": True,
                "coins": coins,
                "beans": beans,
                "game_coins": game_coins,
            }
        else:
            return {"success": False, "message": getattr(r, "message", "فشل جلب الرصيد")}
    except Exception as e:
        logger.debug(f"فشل جلب الرصيد المباشر للحساب {getattr(client, 'name', '')}: {e}")
        return {"success": False, "message": str(e)}


@router.get("/stats")
async def api_stats() -> Dict[str, Any]:
    """جلب إحصائيات الحسابات والأرصدة المحفوظة."""
    raw = await asyncio.to_thread(_get_accounts_raw)
    accs = raw.get("accounts", {})

    total_bots = len(accs)
    enabled_bots = sum(1 for a in accs.values() if a.get("enabled", True))

    items = []
    total_gold = 0
    total_beans = 0
    total_game_coins = 0

    with _cache_lock:
        for name, cfg in sorted(accs.items()):
            creds = cfg.get("credentials", {})
            profile = cfg.get("profile", {})
            session = cfg.get("session", {})

            cached_bal = _balances_cache.get(name, {})
            c = cached_bal.get("coins", 0)
            b = cached_bal.get("beans", 0)
            g = cached_bal.get("game_coins", 0)

            total_gold += c
            total_beans += b
            total_game_coins += g

            items.append({
                "name": name,
                "label": cfg.get("label", name),
                "nickname": profile.get("nickname") or cfg.get("label", name),
                "uid": creds.get("uid", 0),
                "user_id": creds.get("user_id", ""),
                "enabled": cfg.get("enabled", True),
                "level": profile.get("level", 1),
                "head_img": profile.get("head_img", ""),
                "phone": creds.get("phone", ""),
                "zone": creds.get("zone", ""),
                "room_id": session.get("room_id", ""),
                "last_login": session.get("last_login", ""),
                "coins": c,
                "beans": b,
                "game_coins": g,
                "sex": 0 if (profile.get("sex") in (0, 2, "0", "2", "female") or profile.get("gender") in (0, 2, "0", "2", "female") or cfg.get("gender") in (0, 2, "0", "2", "female") or cfg.get("sex") in (0, 2, "0", "2", "female")) else 1,
                "has_cached_balance": name in _balances_cache,
                "balance_time": cached_bal.get("time_str", ""),
            })

    from src.api.routes.process import get_process_status

    return {
        "success": True,
        "total_bots": total_bots,
        "enabled_bots": enabled_bots,
        "total_gold": total_gold,
        "total_beans": total_beans,
        "total_game_coins": total_game_coins,
        "accounts": items,
        "suggested_bot_name": suggest_next_bot_name(raw),
        "process_status": get_process_status(),
    }


@router.post("/balance/refresh")
async def api_balance_refresh(request: Request) -> Dict[str, Any]:
    """تحديث أرصدة الحسابات من السيرفر."""
    payload = await request.json()
    target = payload.get("bot", "all")

    def fetch_one(client: NikoClient) -> dict:
        res = fetch_and_cache_bot_balance(client)
        if res and res.get("success"):
            return res
        return {"success": False, "message": (res or {}).get("message", "فشل جلب الرصيد")}

    try:
        if target == "all":
            clients = await asyncio.to_thread(load_accounts, only_enabled=True)
            if not isinstance(clients, list):
                clients = [clients]
            results = {}
            for idx, c in enumerate(clients):
                if idx > 0:
                    await asyncio.sleep(random.uniform(2.0, 4.0))
                results[c.name] = await asyncio.to_thread(fetch_one, c)
            log_event(f"تم تحديث أرصدة {len(clients)} حساب بنجاح.")
            logger.info(f"تم تحديث أرصدة {len(clients)} حساب بنجاح.")
            return {"success": True, "results": results}
        else:
            client = await asyncio.to_thread(load_accounts, target)
            res = await asyncio.to_thread(fetch_one, client)
            log_event(f"تم تحديث رصيد الحساب {target}: ذهب={res.get('coins', 0)}")
            logger.info(f"تم تحديث رصيد الحساب {target}: ذهب={res.get('coins', 0)}")
            return {"success": res["success"], "data": res}
    except Exception as e:
        log_event(f"فشل تحديث الأرصدة: {e}")
        logger.error(f"فشل تحديث الأرصدة: {e}")
        return JSONResponse(status_code=400, content={"success": False, "message": str(e)})


@router.post("/accounts/toggle")
async def api_toggle_account(request: Request) -> Dict[str, Any]:
    """تفعيل أو تعطيل حساب محدد في accounts.json."""
    payload = await request.json()
    bot_name = str(payload.get("bot", "")).strip().lower()
    enabled = bool(payload.get("enabled", True))

    raw = await asyncio.to_thread(_get_accounts_raw)
    accs = raw.get("accounts", {})
    if bot_name not in accs:
        return JSONResponse(status_code=404, content={"success": False, "message": f"الحساب {bot_name} غير موجود"})

    accs[bot_name]["enabled"] = enabled
    raw["accounts"] = accs
    await asyncio.to_thread(_save_accounts_raw, raw)

    status_str = "تفعيل" if enabled else "تعطيل"
    log_event(f"تم {status_str} الحساب: {bot_name}")
    logger.info(f"تم {status_str} الحساب: {bot_name}")
    return {"success": True, "bot": bot_name, "enabled": enabled}


@router.post("/accounts/delete")
async def api_delete_account(request: Request) -> Dict[str, Any]:
    """حذف حساب من accounts.json."""
    payload = await request.json()
    bot_name = str(payload.get("bot", "")).strip().lower()

    raw = await asyncio.to_thread(_get_accounts_raw)
    accs = raw.get("accounts", {})
    if bot_name not in accs:
        return JSONResponse(status_code=404, content={"success": False, "message": f"الحساب {bot_name} غير موجود"})

    del accs[bot_name]
    raw["accounts"] = accs
    await asyncio.to_thread(_save_accounts_raw, raw)

    # حذف الحساب من قاعدة بيانات SQLite إذا كان مسجلاً فيها
    try:
        from src.infrastructure.database.repositories import AccountRepository
        await asyncio.to_thread(AccountRepository().delete, bot_name)
    except Exception as db_e:
        logger.debug(f"تعذر حذف الحساب {bot_name} من SQLite: {db_e}")

    with _cache_lock:
        _balances_cache.pop(bot_name, None)

    log_event(f"تم حذف الحساب: {bot_name}")
    logger.info(f"تم حذف الحساب: {bot_name}")
    return {"success": True, "bot": bot_name}


@router.post("/accounts/bind")
async def api_bind_account(request: Request) -> Dict[str, Any]:
    """
    ربط وإضافة حساب موجود إلى لوحة التحكم عبر المعرف الداخلي (User ID) والتوكن.
    يتحقق من صحة الجلسة لدى خادم Niko ويستخرج UID والصورة والاسم والرصيد تلقائياً.
    """
    payload = await request.json()
    user_id = str(payload.get("user_id", "")).strip()
    token = str(payload.get("token", "")).strip()
    bot_name = str(payload.get("bot_name", "")).strip().lower()
    app_name = str(payload.get("app_name", "niko")).strip().lower()
    raw_uid = payload.get("uid")
    notes = str(payload.get("notes", "")).strip() or "ربط يدوي بالمعرف الداخلي"

    if not user_id:
        return JSONResponse(status_code=400, content={"success": False, "message": "المعرف الداخلي للحساب (User ID) مطلوب"})
    if not token:
        return JSONResponse(status_code=400, content={"success": False, "message": "رمز التوكن (Token) مطلوب"})

    target_app_id = TAKALITE_PACKAGE_APP_ID if app_name == "takalite" else NIKO_PACKAGE_APP_ID
    target_app_name = "takalite" if app_name == "takalite" else "niko"

    raw = await asyncio.to_thread(_get_accounts_raw)
    accs = raw.get("accounts", {})

    if not bot_name:
        bot_name = suggest_next_bot_name(raw)
    elif bot_name in accs and not payload.get("overwrite", False):
        return JSONResponse(
            status_code=409,
            content={"success": False, "message": f"اسم الحساب [{bot_name}] مسجل مسبقاً. اختر اسماً آخر أو فعّل خيار الاستبدال."},
        )

    clean_uid = int(raw_uid) if raw_uid and str(raw_uid).isdigit() else 0

    temp_cfg = {
        "credentials": {
            "user_id": user_id,
            "token": token,
            "app_id": target_app_id,
            "uid": clean_uid,
        }
    }
    temp_client = NikoClient(name=bot_name, cfg=temp_cfg)

    # 1. التحقق من صلاحية الجلسة وسريان التوكن وجلب الأرصدة
    bal_resp = await asyncio.to_thread(temp_client.get_balance)
    if not bal_resp.ok():
        err_msg = getattr(bal_resp, "message", None) or "التوكن غير صالح أو انتهت صلاحيته"
        logger.warning(f"فشل التحقق من جلسة الحساب [{bot_name}]: {err_msg}")
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": f"فشل التحقق من الجلسة: {err_msg}"},
        )

    bal_data = bal_resp.data if isinstance(bal_resp.data, dict) else {}
    coins = int(bal_data.get("coinNum", 0))
    beans = int(bal_data.get("beanNum", 0))
    game_coins = int(bal_data.get("gameCoinNum", 0))

    # 2. استعلام تفاصيل البروفايل لاستخراج UID والاسم والبيانات الشخصية
    target_info: Dict[str, Any] = {}
    try:
        home_resp = await asyncio.to_thread(temp_client.get_user_home, target_app_id, user_id)
        if home_resp.ok() and isinstance(home_resp.data, dict):
            target_info = home_resp.data.get("targetUserInfo") or home_resp.data.get("myUserInfo") or {}
    except Exception as e:
        logger.debug(f"تعذر جلب user_home للحساب [{bot_name}]: {e}")

    discovered_uid = target_info.get("uid") or target_info.get("displayId")
    if not discovered_uid and clean_uid:
        discovered_uid = clean_uid

    if not discovered_uid or not target_info.get("nickName"):
        try:
            acc_info_resp = await asyncio.to_thread(temp_client.query_account_info)
            if acc_info_resp.ok() and isinstance(acc_info_resp.data, dict):
                discovered_uid = discovered_uid or acc_info_resp.data.get("displayId") or acc_info_resp.data.get("accountId")
                if not target_info.get("nickName"):
                    target_info["nickName"] = acc_info_resp.data.get("nickname")
                if not target_info.get("headImg"):
                    target_info["headImg"] = acc_info_resp.data.get("headImg")
        except Exception as e:
            logger.debug(f"تعذر جلب query_account_info للحساب [{bot_name}]: {e}")

    final_uid = int(discovered_uid) if discovered_uid and str(discovered_uid).isdigit() else clean_uid
    nickname = target_info.get("nickName") or target_info.get("nickname") or payload.get("nickname") or bot_name
    head_img = target_info.get("headImg") or ""
    gender = target_info.get("sex", 1)
    age = target_info.get("age", 20)
    current_year = datetime.now().year
    birthday = f"{current_year - age}-01-01" if age else ""

    account_data = {
        "name": bot_name,
        "uid": final_uid,
        "user_id": user_id,
        "token": token,
        "nickname": nickname,
        "gender": gender,
        "birthday": birthday,
        "app_id": target_app_id,
        "app_name": target_app_name,
        "head_img": head_img,
        "enabled": True,
        "notes": notes,
    }

    await asyncio.to_thread(_save_account, account_data)

    update_bot_balance_cache(bot_name, coins=coins, beans=beans, game_coins=game_coins)

    log_event(f"🎉 تم ربط الحساب [{bot_name}] بنجاح! UID={final_uid} | الاسم={nickname} | الذهب={coins}")
    logger.info(f"🎉 تم ربط الحساب [{bot_name}] بنجاح! UID={final_uid} | الاسم={nickname}")

    return {
        "success": True,
        "message": f"تم ربط الحساب [{nickname}] بنجاح!",
        "bot": bot_name,
        "account": {
            "name": bot_name,
            "uid": final_uid,
            "user_id": user_id,
            "nickname": nickname,
            "head_img": head_img,
            "coins": coins,
            "beans": beans,
            "game_coins": game_coins,
            "enabled": True,
        },
    }


@router.post("/accounts/health_check")
async def api_accounts_health_check(request: Request) -> Dict[str, Any]:
    """فحص صحة الجلسة والتوكن لحساب أو لجميع الحسابات المفعلة."""
    payload = await request.json()
    bot_target = str(payload.get("bot", "")).strip()

    all_accounts = await asyncio.to_thread(load_accounts)
    if not all_accounts:
        return JSONResponse(status_code=400, content={"success": False, "message": "لا توجد حسابات محملة", "accounts": {}})

    if bot_target and bot_target != "all":
        target_clients = [c for c in all_accounts if c.name == bot_target]
        if not target_clients:
            return JSONResponse(status_code=404, content={"success": False, "message": f"الحساب {bot_target} غير موجود", "accounts": {}})
    else:
        target_clients = [c for c in all_accounts if getattr(c, "enabled", True)]

    results: Dict[str, Dict[str, Any]] = {}
    for idx, client in enumerate(target_clients):
        if idx > 0:
            await asyncio.sleep(random.uniform(0.5, 1.2))
        try:
            r = await asyncio.to_thread(client.get_balance)
            if r.ok():
                results[client.name] = {
                    "valid": True,
                    "status": "healthy",
                    "message": "الجلسة صالحة والتوكن فعال",
                }
            else:
                results[client.name] = {
                    "valid": False,
                    "status": "invalid_session",
                    "message": r.message or "فشل التحقق من الجلسة",
                }
        except Exception as e:
            results[client.name] = {
                "valid": False,
                "status": "error",
                "message": str(e),
            }

    return {"success": True, "accounts": results}



@router.post("/accounts/sync_nicknames")
async def api_sync_nicknames() -> Dict[str, Any]:
    """جلب أسماء الحسابات الحديثة من السيرفر وتحديثها محلياً."""
    import json
    import os

    from niko_client import _session_file

    try:
        clients = await asyncio.to_thread(load_accounts, only_enabled=True)
        if not isinstance(clients, list):
            clients = [clients]

        updated: Dict[str, str] = {}
        errors: Dict[str, str] = {}

        for client in clients:
            try:
                resp = await asyncio.to_thread(client.get_my_profile)
                if resp and resp.ok():
                    data = resp.data() or {}
                    user_info = data.get("userInfo") or data.get("user_info") or data
                    nickname = str(user_info.get("nickname") or user_info.get("nickName") or "").strip()
                    if not nickname:
                        continue

                    # تحديث accounts.json
                    raw = await asyncio.to_thread(_get_accounts_raw)
                    if client.name in raw.get("accounts", {}):
                        raw["accounts"][client.name].setdefault("profile", {})["nickname"] = nickname
                        await asyncio.to_thread(_save_accounts_raw, raw)

                    # تحديث ملف الجلسة (كتابة ذرية)
                    sess_path = _session_file(client.name)
                    if os.path.exists(sess_path):
                        try:
                            with open(sess_path, "r", encoding="utf-8") as f:
                                sess = json.load(f)
                            sess.setdefault("profile", {})["nickname"] = nickname
                            tmp = sess_path + ".tmp"
                            with open(tmp, "w", encoding="utf-8") as f:
                                json.dump(sess, f, ensure_ascii=False, indent=2)
                            os.replace(tmp, sess_path)
                        except Exception as sess_err:
                            logger.warning(f"⚠️ تعذر تحديث جلسة {client.name}: {sess_err}")

                    # تحديث SQLite
                    try:
                        from src.infrastructure.database.repositories import AccountRepository
                        await asyncio.to_thread(AccountRepository().update, client.name, {"nickname": nickname})
                    except Exception as db_err:
                        logger.warning(f"⚠️ تعذر تحديث DB nickname لـ {client.name}: {db_err}")

                    updated[client.name] = nickname
                    logger.info(f"✅ sync nickname [{client.name}] → {nickname}")
            except Exception as e:
                errors[client.name] = str(e)
                logger.warning(f"⚠️ فشل sync nickname للحساب [{client.name}]: {e}")

        return {
            "success": True,
            "updated": updated,
            "errors": errors,
            "message": f"تم تحديث {len(updated)} حساب",
        }
    except Exception as e:
        logger.error(f"❌ خطأ في sync_nicknames: {e}")
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})
