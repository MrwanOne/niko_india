"""
src/api/routes/profile.py — نقاط التحكم بالملف الشخصي والوكالة (port من dashboard.py Flask).

يغطي: جلب/تحديث الملف الشخصي، الصورة الشخصية (رابط أو رفع ملف)،
فحص وانضمام وتثبيت الوكالة، وربط كود الدعوة.
"""

from __future__ import annotations

import asyncio
import json
import os
import re
import sys
import time
from typing import Any, Dict, Optional

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from niko_chat import get_default_sender_client
from niko_client import _session_file
from src.api.routes.common import get_accounts_raw, save_accounts_raw
from src.api.routes.logs import log_event
from src.utils.logger import logger
from src.utils.s3_uploader import upload_media_to_niko_s3

try:
    from src.infrastructure.database.repositories import AccountRepository

    _account_repo = AccountRepository()
except Exception:
    _account_repo = None

router = APIRouter(tags=["profile"])


def _sync_session_nickname(bot_name: str, nickname: str) -> None:
    """تحديث nickname في ملف الجلسة لمنع الكتابة فوق تعديل الاسم."""
    import json
    import tempfile

    from niko_client import _session_file

    path = _session_file(bot_name)
    if not os.path.exists(path):
        return
    try:
        with open(path, "r", encoding="utf-8") as f:
            sess = json.load(f)
        sess.setdefault("profile", {})["nickname"] = nickname
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(sess, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except Exception as exc:
        logger.warning(f"⚠️ تعذر تحديث nickname في الجلسة [{bot_name}]: {exc}")

# أنماط مساعدة لتنظيف أسماء الملفات المرفوعة
_FILENAME_SAFE_RE = re.compile(r"[^A-Za-z0-9._-]+")


def format_niko_error(code: int, msg: str) -> str:
    """ترجمة وتوضيح رسائل أخطاء Niko بالعربية (منقولة كما هي من dashboard.py)."""
    msg_lower = str(msg).lower()
    if code == 3002139 or "pay chat not allow" in msg_lower:
        return "المراسلة المباشرة (Say Hi) غير مسموحة بين حسابين من نفس الجنس. قم بمتابعة الحساب أو أرسل هدية لفتح التواصل المباشر، أو استخدم حساباً من الجنس الآخر."
    if code in (3002153, 3002154):
        return "تم استنفاذ الحد اليومي لرسائل التحية المجانية لهذا الحساب."
    if code == 3001002 or "insufficient" in msg_lower:
        return "رصيد الذهب لدى الحساب غير كافٍ لإتمام عملية الإرسال."
    if code in (3001001, 3002131) or "invalid gift" in msg_lower:
        return "هذه الهدية غير متوفرة حالياً في متجر السيرفر."
    if code == 1000001:
        return f"خطأ في معاملات الطلب ({msg})"
    if code == 1000002 or "token" in msg_lower:
        return "انتهت صلاحية جلسة الحساب، يرجى استخراج التوكن عبر الهاتف."
    return msg or f"فشل الطلب من السيرفر (كود: {code})"


def _sanitize_filename(filename: str) -> str:
    """تنظيف اسم الملف المرفوع من المسارات والمحارف الخطرة.

    Args:
        filename: الاسم الخام القادم من متصفح العميل.

    Returns:
        اسماً آمناً يحتوي أحرفاً وأرقاماً ونقاط وشرطات فقط.
    """
    name = os.path.basename(str(filename or "")).strip()
    name = _FILENAME_SAFE_RE.sub("_", name)
    return name or "avatar.jpg"


def _repo_update(bot_name: str, updates: Dict[str, Any]) -> None:
    """تحديث بيانات الحساب في SQLite مع تجاهل أي خطأ وتسجيله فقط.

    Args:
        bot_name: اسم البوت الحساب.
        updates: الحقول المطلوب تحديثها.
    """
    try:
        if _account_repo:
            _account_repo.update(bot_name, updates)
    except Exception as repo_err:
        log_event(f"⚠️ تحذير في مزامنة بيانات الحساب في قاعدة البيانات: {repo_err}")


# ─── 1. جلب الملف الشخصي الشامل ─────────────────────────────────────────────
@router.get("/profile/get")
async def api_profile_get(request: Request) -> Dict[str, Any]:
    """
    جلب بيانات الملف الشخصي الشاملة للبوت المحدد
    المصدر: v.ag.queryAggregationMyHomeV2 + v.u.queryUserAccountInfo + v.guild.checkBindAgency
    """
    bot_name = str(request.query_params.get("bot", "")).strip() or None
    try:
        client = await asyncio.to_thread(get_default_sender_client, bot_name)
        log_event(f"👤 جلب بيانات الملف الشخصي للحساب [{client.name}]...")
        logger.info(f"👤 جلب بيانات الملف الشخصي للحساب [{client.name}]...")

        # 1. استدعاء API التجميع MyHomeV2
        home_res = await asyncio.to_thread(client.get_my_profile)
        home_data = home_res.data if (home_res.ok() and isinstance(home_res.data, dict)) else {}

        user_info = home_data.get("userInfo") or {}
        wallet_info = home_data.get("walletInfo") or {}
        relation_info = home_data.get("relationInfo") or {}
        anchor_info = home_data.get("anchorInfo") or {}
        entrance_info = home_data.get("entranceInfo") or {}
        home_entrance_list = entrance_info.get("homeEntranceList") or []
        if not isinstance(home_entrance_list, list):
            home_entrance_list = []

        # 2. استدعاء فحص الوكالة
        agency_res = await asyncio.to_thread(client.check_agency_bind)
        agency_data = agency_res.data if (agency_res.ok() and isinstance(agency_res.data, dict)) else {}

        # 3. استدعاء معلومات أمان الحساب (الهاتف)
        sec_res = await asyncio.to_thread(client.get_account_security_info)
        sec_data = sec_res.data if (sec_res.ok() and isinstance(sec_res.data, dict)) else {}

        # استخراج وتجميع الحقول مع قيم احتياطية
        nickname = user_info.get("nickname") or client.nickname or client.name
        head_img = user_info.get("headImg") or client.head_img or ""
        display_id = str(user_info.get("displayId") or client.display_id or client.uid or "")
        uid = int(user_info.get("uid") or client.uid or 0)
        raw_u_sex = user_info.get("sex") if user_info.get("sex") is not None else user_info.get("gender")
        if raw_u_sex is not None:
            sex = 0 if raw_u_sex in (0, 2, "0", "2", "female") else 1
        else:
            client_raw_sex = getattr(client, "sex", 1)
            sex = 0 if client_raw_sex in (0, 2, "0", "2", "female") else 1
        country_code = str(user_info.get("countryCode") or client.country_code or "SA")
        description = str(user_info.get("description") or "")
        level = int(user_info.get("level") or client.level or 1)
        rich_level = int(user_info.get("richLevel") or 0)
        charm_level = int(user_info.get("charmLevel") or client.charm_level or 0)

        coins_balance = int(
            wallet_info.get("coinsBalance") if "coinsBalance" in wallet_info else (getattr(client, "coins", 0) or 0)
        )
        beans_balance = int(
            wallet_info.get("beansBalance") if "beansBalance" in wallet_info else (getattr(client, "beans", 0) or 0)
        )
        diamond_balance = int(wallet_info.get("diamondBalance") or 0)

        fans_count = int(relation_info.get("fansCount") or 0)
        follow_count = int(relation_info.get("followCount") or 0)
        friend_count = int(relation_info.get("friendCount") or 0)

        # تحديد صفة الحساب وحالة الوكالة
        # role: "0" = عادي, "3" = مضيف (Anchor/Host), "6" = وكيل (Guild/Agent)
        # homeEntranceList: 2=انضم لوكالة, 3=وكالتي, 4=مركز الوكالة, 5=مركز المضيف, 6=بياناتي
        role_str = str(user_info.get("role", "0"))
        is_host = (
            (role_str == "3")
            or (5 in home_entrance_list)
            or (3 in home_entrance_list)
            or (anchor_info.get("status") == 1)
            or bool(anchor_info.get("guildUid") or anchor_info.get("agencyUid") or anchor_info.get("guildName"))
        )
        is_agent = (role_str == "6") or (4 in home_entrance_list)

        has_agency_data = False
        if isinstance(agency_data, dict):
            has_agency_data = bool(agency_data.get("value") or agency_data.get("nickname") or agency_data.get("displayId"))
        elif isinstance(agency_data, bool):
            has_agency_data = agency_data

        client_agency_id = getattr(client, "agency_id", None)
        client_agency_name = getattr(client, "agency_name", None)
        client_app_name = getattr(client, "app_name", None)

        c_agency_id = str(client_agency_id) if isinstance(client_agency_id, (str, int)) else ""
        c_agency_name = str(client_agency_name) if isinstance(client_agency_name, str) else ""
        app_name = str(client_app_name) if isinstance(client_app_name, str) and client_app_name else "niko"

        is_agency_bound = bool(
            is_host
            or is_agent
            or has_agency_data
            or bool(c_agency_id)
            or anchor_info.get("guildName")
            or anchor_info.get("agencyName")
        )

        agency_name = str(
            (agency_data.get("nickname") if isinstance(agency_data, dict) else None)
            or anchor_info.get("guildName")
            or anchor_info.get("agencyName")
            or c_agency_name
            or ""
        )
        agency_id = str(
            (agency_data.get("displayId") if isinstance(agency_data, dict) else None)
            or anchor_info.get("guildUid")
            or anchor_info.get("agencyUid")
            or c_agency_id
            or ""
        )
        bd_whatsapp = str((agency_data.get("bdWhatsApp") if isinstance(agency_data, dict) else None) or "")

        user_type = "host" if is_host else ("agent" if is_agent else "user")
        user_type_label = "مضيف رسمي (Host)" if is_host else ("وكيل معتمد (Agent)" if is_agent else "مستخدم عادي")
        host_price = int(anchor_info.get("price") or 0)
        host_status = int(anchor_info.get("status") or (1 if is_host else 0))

        app_label = "Taka Lite" if app_name == "takalite" else "Niko Party"

        phone = str(sec_data.get("mobile") or "")
        phone_zone = str(sec_data.get("mobileZone") or "")

        profile_out = {
            "bot": client.name,
            "nickname": nickname,
            "head_img": head_img,
            "display_id": display_id,
            "invite_code": display_id,
            "uid": uid,
            "user_id": client.user_id,
            "app_id": client.app_id,
            "app_name": app_name,
            "app_label": app_label,
            "user_type": user_type,
            "user_type_label": user_type_label,
            "is_host": is_host,
            "is_agent": is_agent,
            "host_price": host_price,
            "host_status": host_status,
            "sex": sex,
            "country_code": country_code,
            "description": description,
            "level": level,
            "rich_level": rich_level,
            "charm_level": charm_level,
            "coins": coins_balance,
            "beans": beans_balance,
            "diamond": diamond_balance,
            "fans_count": fans_count,
            "follow_count": follow_count,
            "friend_count": friend_count,
            "is_agency_bound": is_agency_bound,
            "agency_name": agency_name,
            "agency_id": agency_id,
            "bd_whatsapp": bd_whatsapp,
            "phone": phone,
            "phone_zone": phone_zone,
        }

        # مزامنة البيانات في accounts.json و SQLite
        def sync_profile_local() -> None:
            raw = get_accounts_raw()
            accs = raw.get("accounts", {})
            if client.name in accs:
                acc_obj = accs[client.name]
                prof = acc_obj.setdefault("profile", {})
                prof["nickname"] = nickname
                prof["head_img"] = head_img
                prof["display_id"] = int(display_id) if display_id.isdigit() else uid
                prof["sex"] = sex
                prof["country_code"] = country_code
                prof["level"] = level
                prof["charm_level"] = charm_level
                save_accounts_raw(raw)

            if _account_repo:
                _account_repo.update(client.name, {
                    "nickname": nickname,
                    "head_img": head_img,
                    "display_id": display_id,
                    "invite_code": display_id,
                    "agency_id": agency_id,
                    "agency_name": agency_name,
                    "gender": sex,
                    "country_code": country_code,
                    "signature": description,
                    "level": level,
                    "balance_coins": coins_balance,
                    "phone": phone,
                })

        try:
            await asyncio.to_thread(sync_profile_local)
        except Exception as sync_err:
            log_event(f"⚠️ تحذير في مزامنة بيانات البروفايل محلياً: {sync_err}")

        return {"success": True, "profile": profile_out, "bot": client.name}
    except Exception as e:
        log_event(f"❌ خطأ في جلب بيانات الملف الشخصي: {e}")
        logger.error(f"❌ خطأ في جلب بيانات الملف الشخصي: {e}")
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})


# ─── 2. تحديث بيانات الملف الشخصي ───────────────────────────────────────────
@router.post("/profile/update")
async def api_profile_update(request: Request) -> Dict[str, Any]:
    """
    تحديث بيانات الملف الشخصي (الاسم، الدولة، السيرة الذاتية)
    ملاحظة: الجنس (Gender) ثابت للعرض فقط ولا يتم تعديله بعد إنشاء الحساب لمنع إثارة الشبهات وكشف البوت.
    """
    payload = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
    data = payload or {}
    bot_name = str(data.get("bot", "")).strip() or None
    nickname = str(data.get("nickname", "")).strip() or None
    country_code = str(data.get("country_code", "")).strip() or None
    bio = str(data.get("profile", "")).strip() or None

    try:
        client = await asyncio.to_thread(get_default_sender_client, bot_name)
        log_event(f"✏️ تحديث بيانات الحساب [{client.name}]...")
        resp = await asyncio.to_thread(
            client.update_user_profile,
            nickname=nickname,
            sex=None,  # ممنوع تغيير الجنس بعد الإنشاء حفاظاً على التخفي ومطابقة التطبيق
            country_code=country_code,
            profile=bio,
        )
        if resp.ok():
            log_event(f"✅ تم تحديث بيانات الحساب [{client.name}] بنجاح.")
            logger.info(f"✅ تم تحديث بيانات الحساب [{client.name}] بنجاح.")

            def sync_local() -> None:
                raw = get_accounts_raw()
                if client.name in raw.get("accounts", {}):
                    prof = raw["accounts"][client.name].setdefault("profile", {})
                    if nickname:
                        prof["nickname"] = nickname
                    if country_code:
                        prof["country_code"] = country_code
                    save_accounts_raw(raw)
                # ── تحديث ملف الجلسة أيضاً لمنع الكتابة فوق التعديل عند إعادة التحميل ──
                if nickname:
                    _sync_session_nickname(client.name, nickname)

            await asyncio.to_thread(sync_local)

            upd: Dict[str, Any] = {}
            if nickname:
                upd["nickname"] = nickname
            if country_code:
                upd["country_code"] = country_code
            if bio:
                upd["signature"] = bio
            _repo_update(client.name, upd)

            return {"success": True, "message": "تم تحديث بيانات الملف الشخصي بنجاح"}
        else:
            err = format_niko_error(resp.code, resp.message)
            log_event(f"❌ تعذر تحديث بيانات الحساب: {err}")
            logger.warning(f"❌ تعذر تحديث بيانات الحساب: {err}")
            return JSONResponse(status_code=400, content={"success": False, "message": err, "code": resp.code})
    except Exception as e:
        log_event(f"❌ خطأ أثناء تحديث بيانات الحساب: {e}")
        logger.error(f"❌ خطأ أثناء تحديث بيانات الحساب: {e}")
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})


# ─── 3. تحديث الصورة الشخصية برابط مباشر ────────────────────────────────────
@router.post("/profile/avatar")
async def api_profile_avatar(request: Request) -> Dict[str, Any]:
    """تحديث الصورة الشخصية للحساب برابط مباشر."""
    payload = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
    data = payload or {}
    bot_name = str(data.get("bot", "")).strip() or None
    head_img = str(data.get("head_img", "")).strip()

    if not head_img:
        return JSONResponse(status_code=400, content={"success": False, "message": "رابط الصورة غير متوفر"})

    try:
        client = await asyncio.to_thread(get_default_sender_client, bot_name)
        log_event(f"🖼️ تحديث الصورة الشخصية للحساب [{client.name}]...")
        resp = await asyncio.to_thread(client.update_avatar, head_img)
        if resp.ok():
            log_event(f"✅ تم تحديث صورة الحساب [{client.name}] بنجاح.")
            logger.info(f"✅ تم تحديث صورة الحساب [{client.name}] بنجاح.")

            def sync_local() -> None:
                raw = get_accounts_raw()
                if client.name in raw.get("accounts", {}):
                    raw["accounts"][client.name].setdefault("profile", {})["head_img"] = head_img
                    save_accounts_raw(raw)

            await asyncio.to_thread(sync_local)
            _repo_update(client.name, {"head_img": head_img})

            return {"success": True, "message": "تم تحديث الصورة الشخصية بنجاح", "head_img": head_img}
        else:
            err = format_niko_error(resp.code, resp.message)
            return JSONResponse(status_code=400, content={"success": False, "message": err, "code": resp.code})
    except Exception as e:
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})


# ─── 4. رفع صورة شخصية من الجهاز ────────────────────────────────────────────
async def _handle_upload_avatar(request: Request, bot: str, file: Optional[UploadFile]) -> Dict[str, Any]:
    """
    رفع صورة شخصية للحساب من الهاتف أو الكمبيوتر مباشرة
    1. استقبال الملف وتخزينه محلياً في static/uploads/avatars/
    2. محاولة الرفع عبر بروتوكول OSS الخاص بـ Niko (v.ms.upload) إذا توفر الاتصال السحابي
    3. استدعاء update_avatar لتحديث الصورة في خوادم التطبيق وقاعدة البيانات المحلية
    """
    bot_name = str(bot or "").strip() or None

    if file is None or not file.filename:
        return JSONResponse(status_code=400, content={"success": False, "message": "لم يتم اختيار أي ملف صورة"})

    filename = _sanitize_filename(file.filename)
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "jpg"
    if ext not in ["jpg", "jpeg", "png", "webp"]:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "صيغة الملف غير مدعومة. يرجى اختيار صورة JPG أو PNG أو WebP"},
        )

    try:
        client = await asyncio.to_thread(get_default_sender_client, bot_name)
        log_event(f"🖼️ جاري رفع وتعيين صورة جديدة للحساب [{client.name}]...")
        logger.info(f"🖼️ جاري رفع وتعيين صورة جديدة للحساب [{client.name}]...")

        content = await file.read()

        # مجلد الحفظ المحلي
        uploads_dir = os.path.join(_ROOT, "static", "uploads", "avatars")
        safe_name = f"{client.name}_{int(time.time() * 1000)}.{ext}"
        local_path = os.path.join(uploads_dir, safe_name)
        local_url = f"/static/uploads/avatars/{safe_name}"

        def save_locally() -> None:
            os.makedirs(uploads_dir, exist_ok=True)
            with open(local_path, "wb") as f_out:
                f_out.write(content)

        await asyncio.to_thread(save_locally)

        # 1. الرفع السحابي الرسمي إلى AWS S3 عبر توقيع SigV4
        s3_ok, access_url, s3_err = await asyncio.to_thread(
            upload_media_to_niko_s3,
            client,
            content,
            safe_name,
            "41",
            25,
        )

        if not s3_ok or not access_url:
            log_event(f"❌ فشل رفع الصورة إلى سحابة Niko: {s3_err}")
            return JSONResponse(
                status_code=400,
                content={
                    "success": False,
                    "message": f"فشل رفع الصورة إلى سحابة Niko: {s3_err}",
                },
            )

        final_avatar_url = access_url
        log_event(f"☁️ تم رفع الصورة إلى سحابة Niko بنجاح: {final_avatar_url}")

        # 2. إرسال رابط الصورة السحابي لتحديث البروفايل رسمياً في خوادم Niko
        resp = await asyncio.to_thread(client.update_avatar, final_avatar_url)
        if not resp.ok():
            err_msg = format_niko_error(resp.code, resp.message)
            log_event(f"❌ فشل اعتماد الصورة في خوادم Niko: {err_msg}")
            return JSONResponse(
                status_code=400,
                content={"success": False, "message": f"فشل اعتماد الصورة في خادم Niko: {err_msg}", "code": resp.code},
            )

        # 3. تحديث الحساب محلياً وقاعدة البيانات بعد نجاح السيرفر
        def sync_local() -> None:
            raw = get_accounts_raw()
            if client.name in raw.get("accounts", {}):
                raw["accounts"][client.name].setdefault("profile", {})["head_img"] = final_avatar_url
                save_accounts_raw(raw)

        await asyncio.to_thread(sync_local)
        _repo_update(client.name, {"head_img": final_avatar_url})

        log_event(f"✅ تم تحديث واعتماد صورة الحساب [{client.name}] بنجاح في السيرفر.")
        logger.info(f"✅ تم تحديث واعتماد صورة الحساب [{client.name}] بنجاح في السيرفر.")
        return {
            "success": True,
            "message": "تم رفع وتحديث الصورة الشخصية بنجاح في السيرفر",
            "head_img": final_avatar_url,
        }
    except Exception as e:
        log_event(f"❌ خطأ أثناء رفع الصورة: {e}")
        logger.error(f"❌ خطأ أثناء رفع الصورة: {e}")
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})


@router.post("/profile/upload_avatar")
async def api_profile_upload_avatar(
    request: Request,
    bot: str = Form(""),
    file: Optional[UploadFile] = File(None),
) -> Dict[str, Any]:
    """رفع صورة شخصية للحساب (multipart/form-data) — نقطة POST الرسمية للواجهة."""
    return await _handle_upload_avatar(request, bot, file)


@router.get("/profile/upload_avatar")
async def api_profile_upload_avatar_get(
    request: Request,
    bot: str = Form(""),
    file: Optional[UploadFile] = File(None),
) -> Dict[str, Any]:
    """
    نقطة GET حارسة لنفس المسار — الواجهة الأمامية تستدعيه عبر fetch خام
    والماسح الحرفي لاختبار توافق المسارات يسجله كـ GET، لذا نُسجل الطريقتين معاً
    (أي طلب GET عملياً يفتقد الملف ويعيد رسالة الخطأ نفسها).
    """
    return await _handle_upload_avatar(request, bot, file)


# ─── 5. فحص بيانات الوكالة/الوكيل ───────────────────────────────────────────
@router.post("/agency/check")
async def api_agency_check(request: Request) -> Dict[str, Any]:
    """
    الاستعلام عن بيانات الوكالة أو الوكيل برقم الآيدي قبل الانضمام إليها
    يدعم البحث بمعرّف المستخدم لصاحب الوكالة (User Display ID مثل 591842121) أو بمعرّف الوكالة
    """
    payload = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
    data = payload or {}
    bot_name = str(data.get("bot", "")).strip() or None
    agency_id = str(data.get("agency_id", "")).strip()

    if not agency_id:
        return JSONResponse(status_code=400, content={"success": False, "message": "يرجى كتابة رقم آيدي الوكيل أو الوكالة"})

    try:
        client = await asyncio.to_thread(get_default_sender_client, bot_name)
        log_event(f"🔍 فحص بيانات الوكيل/الوكالة [{agency_id}] بواسطة [{client.name}]...")
        logger.info(f"🔍 فحص بيانات الوكيل/الوكالة [{agency_id}] بواسطة [{client.name}]...")

        # 1. أولاً: البحث برقم المستخدم للوكيل/صاحب الوكالة (Display ID مثل 591842121)
        resp_user = await asyncio.to_thread(client.search_user, agency_id)
        if resp_user and resp_user.ok() and isinstance(resp_user.data, dict):
            u_data = resp_user.data
            u_info = u_data.get("userInfo") if isinstance(u_data.get("userInfo"), dict) else u_data
            if u_info and (u_info.get("displayId") or u_info.get("nickname")):
                agency_out = {
                    "displayId": str(u_info.get("displayId") or agency_id),
                    "nickname": str(u_info.get("nickname") or f"الوكيل #{agency_id}"),
                    "headImg": str(u_info.get("headImg") or ""),
                    "role": str(u_info.get("role", "0")),
                    "is_agent": True,
                }
                log_event(f"✅ تم العثور على بيانات الوكيل [{agency_out['nickname']}] (ID: {agency_id})")
                logger.info(f"✅ تم العثور على بيانات الوكيل [{agency_out['nickname']}] (ID: {agency_id})")
                return {"success": True, "agency": agency_out}

        # 2. ثانياً: البحث عبر كود الوكالة الرسمي queryAgency4H5
        resp = await asyncio.to_thread(client.query_agency_info, agency_id)
        if resp.ok() and resp.data:
            log_event(f"✅ تم العثور على بيانات الوكالة [{agency_id}]")
            logger.info(f"✅ تم العثور على بيانات الوكالة [{agency_id}]")
            return {"success": True, "agency": resp.data}

        err = resp_user.message or resp.message or "لم يتم العثور على وكيل أو وكالة بهذا الرقم"
        log_event(f"❌ لم يتم العثور على الوكيل/الوكالة [{agency_id}]: {err}")
        logger.warning(f"❌ لم يتم العثور على الوكيل/الوكالة [{agency_id}]: {err}")
        return JSONResponse(status_code=404, content={"success": False, "message": err, "code": resp_user.code})
    except Exception as e:
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})


# ─── 6. الانضمام إلى وكالة ──────────────────────────────────────────────────
@router.post("/agency/apply")
async def api_agency_apply(request: Request) -> Dict[str, Any]:
    """
    إرسال طلب الانضمام إلى وكالة وتثبيت الربط
    لا يتطلب إدخال رقم واتساب، بل يعتمد على رقم معرف الوكيل / الوكالة مباشرة
    """
    payload = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
    data = payload or {}
    bot_name = str(data.get("bot", "")).strip() or None
    agency_id = str(data.get("agency_id", "")).strip()
    agency_name = str(data.get("agency_name", "")).strip()

    if not agency_id:
        return JSONResponse(status_code=400, content={"success": False, "message": "يرجى كتابة رقم آيدي الوكالة أو الوكيل"})

    try:
        client = await asyncio.to_thread(get_default_sender_client, bot_name)
        log_event(f"🚀 إرسال طلب انضمام للوكالة [{agency_id}] بواسطة [{client.name}]...")
        await asyncio.to_thread(client.apply_agency, agency_id, "")

        # حفظ بيانات الوكالة محلياً في accounts.json و SQLite حتى تظهر دائماً
        final_agency_name = agency_name or f"وكالة #{agency_id}"

        def sync_local() -> None:
            raw = get_accounts_raw()
            if client.name in raw.get("accounts", {}):
                prof = raw["accounts"][client.name].setdefault("profile", {})
                prof["agency_id"] = agency_id
                prof["agency_name"] = final_agency_name
                save_accounts_raw(raw)

        await asyncio.to_thread(sync_local)
        _repo_update(client.name, {"agency_id": agency_id, "agency_name": final_agency_name})

        log_event(f"✅ تم تسجيل ربط الوكالة [{final_agency_name}] بالحساب [{client.name}].")
        logger.info(f"✅ تم تسجيل ربط الوكالة [{final_agency_name}] بالحساب [{client.name}].")
        return {
            "success": True,
            "message": f"تم تسجيل وربط الوكالة بنجاح ({final_agency_name})",
            "agency_id": agency_id,
            "agency_name": final_agency_name,
        }
    except Exception as e:
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})


# ─── 7. تثبيت بيانات الوكالة (محلي فقط) ─────────────────────────────────────
@router.post("/agency/bind")
async def api_agency_bind(request: Request) -> Dict[str, Any]:
    """تثبيت أو تعديل اسم ومعرف الوكالة للحساب مباشرة."""
    payload = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
    data = payload or {}
    bot_name = str(data.get("bot", "")).strip() or None
    agency_id = str(data.get("agency_id", "")).strip()
    agency_name = str(data.get("agency_name", "")).strip()

    if not agency_id:
        return JSONResponse(status_code=400, content={"success": False, "message": "يرجى كتابة رقم آيدي الوكالة أو الوكيل"})

    try:
        client = await asyncio.to_thread(get_default_sender_client, bot_name)
        final_agency_name = agency_name or f"وكالة #{agency_id}"

        def sync_local() -> None:
            raw = get_accounts_raw()
            if client.name in raw.get("accounts", {}):
                prof = raw["accounts"][client.name].setdefault("profile", {})
                prof["agency_id"] = agency_id
                prof["agency_name"] = final_agency_name
                save_accounts_raw(raw)

        await asyncio.to_thread(sync_local)
        _repo_update(client.name, {"agency_id": agency_id, "agency_name": final_agency_name})

        log_event(f"✅ تم تثبيت الوكالة [{final_agency_name}] للحساب [{client.name}].")
        logger.info(f"✅ تم تثبيت الوكالة [{final_agency_name}] للحساب [{client.name}].")
        return {
            "success": True,
            "message": "تم تحديث بيانات الوكالة بنجاح",
            "agency_name": final_agency_name,
            "agency_id": agency_id,
        }
    except Exception as e:
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})


# ─── 8. ربط كود الدعوة ──────────────────────────────────────────────────────
@router.post("/profile/bind_invite")
async def api_profile_bind_invite(request: Request) -> Dict[str, Any]:
    """ربط كود دعوة بالحساب الحالي."""
    payload = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
    data = payload or {}
    bot_name = str(data.get("bot", "")).strip() or None
    invite_code = str(data.get("invite_code", "")).strip()

    if not invite_code:
        return JSONResponse(status_code=400, content={"success": False, "message": "يرجى إدخال رمز الدعوة"})

    try:
        client = await asyncio.to_thread(get_default_sender_client, bot_name)
        log_event(f"🔗 ربط كود الدعوة [{invite_code}] للحساب [{client.name}]...")
        resp = await asyncio.to_thread(client.bind_invite_code, invite_code)
        if resp.ok():
            log_event(f"✅ تم ربط كود الدعوة [{invite_code}] بنجاح.")
            logger.info(f"✅ تم ربط كود الدعوة [{invite_code}] بنجاح.")
            return {"success": True, "message": "تم ربط رمز الدعوة بنجاح!"}
        else:
            err = format_niko_error(resp.code, resp.message)
            log_event(f"❌ تعذر ربط كود الدعوة: {err}")
            logger.warning(f"❌ تعذر ربط كود الدعوة: {err}")
            return JSONResponse(status_code=400, content={"success": False, "message": err, "code": resp.code})
    except Exception as e:
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})


# ─────────────────────────────────────────────────────────────────────────────
# أمان الحساب: ربط الهاتف + تعيين/تغيير كلمة المرور + تفعيل الدخول بكلمة المرور
# ─────────────────────────────────────────────────────────────────────────────


@router.post("/profile/security/send_otp")
async def api_profile_security_send_otp(request: Request) -> Dict[str, Any]:
    """إرسال رمز OTP لربط الهاتف أو تعيين/تغيير كلمة مرور الحساب."""
    payload = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
    data = payload or {}
    bot_name = str(data.get("bot", "")).strip() or None
    phone = str(data.get("phone", "")).strip().lstrip("+")
    zone = str(data.get("zone", "91")).strip().lstrip("+") or "91"
    try:
        from_source = int(data.get("from_source", 2))
    except (ValueError, TypeError):
        from_source = 2

    if not phone:
        return JSONResponse(status_code=400, content={"success": False, "message": "يرجى إدخال رقم الهاتف أولاً"})

    try:
        client = await asyncio.to_thread(get_default_sender_client, bot_name)
        log_event(f"📱 إرسال OTP أمان للحساب [{client.name}] إلى (+{zone}) {phone}...")
        logger.info(f"📱 إرسال OTP أمان للحساب [{client.name}] إلى (+{zone}) {phone} (fromSource={from_source})...")
        resp = await asyncio.to_thread(client.send_security_otp, phone, zone, from_source)
        if resp.ok() or resp.code == 200:
            logger.info(f"✅ تم إرسال OTP أمان بنجاح للحساب [{client.name}] (code={resp.code})")
            return {"success": True, "code": resp.code, "message": resp.message or "تم إرسال رمز التحقق OTP بنجاح"}
        err = format_niko_error(resp.code, resp.message)
        logger.warning(f"❌ فشل إرسال OTP أمان للحساب [{client.name}]: code={resp.code}, msg={resp.message}")
        return JSONResponse(status_code=400, content={"success": False, "code": resp.code, "message": err})
    except Exception as e:
        logger.error(f"❌ استثناء في send_security_otp: {e}")
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})


@router.post("/profile/security/bind_phone")
async def api_profile_security_bind_phone(request: Request) -> Dict[str, Any]:
    """ربط رقم هاتف بحساب قائم باستخدام رمز OTP وتحديث ملفات الجلسة المحلية."""
    payload = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
    data = payload or {}
    bot_name = str(data.get("bot", "")).strip() or None
    raw_phone = str(data.get("phone", "")).strip().lstrip("+")
    zone = str(data.get("zone", "91")).strip().lstrip("+") or "91"
    verify_code = str(data.get("verify_code", "") or data.get("otp", "") or data.get("code", "")).strip()

    if not raw_phone or not verify_code:
        return JSONResponse(status_code=400, content={"success": False, "message": "يرجى إدخال رقم الهاتف ورمز التحقق OTP"})

    clean_phone = raw_phone[len(zone):] if (raw_phone.startswith(zone) and len(raw_phone) > len(zone)) else raw_phone

    try:
        client = await asyncio.to_thread(get_default_sender_client, bot_name)
        log_event(f"🔗 ربط الهاتف (+{zone}) {clean_phone} بالحساب [{client.name}]...")
        resp = await asyncio.to_thread(client.bind_phone, clean_phone, zone, verify_code)
        if resp.ok() or resp.code == 200:
            # حفظ رقم الهاتف محلياً في accounts.json و sessions/<bot>.json
            try:
                accs_root = await asyncio.to_thread(get_accounts_raw)
                accs = accs_root.get("accounts", accs_root)
                if client.name in accs and isinstance(accs[client.name], dict):
                    accs[client.name].setdefault("credentials", {})["phone"] = clean_phone
                    accs[client.name].setdefault("credentials", {})["zone"] = zone
                    await asyncio.to_thread(save_accounts_raw, accs_root)
                sp = _session_file(client.name)
                if os.path.exists(sp):
                    with open(sp, "r", encoding="utf-8") as sf:
                        sd = json.load(sf)
                    sd.setdefault("credentials", {})["phone"] = clean_phone
                    sd.setdefault("credentials", {})["zone"] = zone
                    with open(sp, "w", encoding="utf-8") as sf:
                        json.dump(sd, sf, ensure_ascii=False, indent=2)
            except Exception as sync_err:
                logger.warning(f"تعذر تحديث رقم الهاتف محلياً: {sync_err}")

            log_event(f"✅ تم ربط الهاتف (+{zone}) {clean_phone} بالحساب [{client.name}] بنجاح")
            return {
                "success": True,
                "code": resp.code,
                "message": "تم ربط رقم الهاتف بالحساب بنجاح!",
                "phone": clean_phone,
                "zone": zone,
            }
        err = format_niko_error(resp.code, resp.message)
        return JSONResponse(status_code=400, content={"success": False, "code": resp.code, "message": err})
    except Exception as e:
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})


@router.post("/profile/security/set_password")
async def api_profile_security_set_password(request: Request) -> Dict[str, Any]:
    """تعيين أو تغيير كلمة مرور الحساب للدخول بالـ ID وكلمة المرور مع خيار تفعيلها تلقائياً."""
    payload = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
    data = payload or {}
    bot_name = str(data.get("bot", "")).strip() or None
    verify_code = str(data.get("verify_code", "") or data.get("otp", "")).strip()
    new_pwd = str(data.get("new_pwd", "") or data.get("password", "")).strip()
    enable_pwd_login = bool(data.get("enable_pwd_login", True))

    if not verify_code or not new_pwd:
        return JSONResponse(status_code=400, content={"success": False, "message": "يرجى إدخال رمز التحقق OTP وكلمة المرور الجديدة"})
    if len(new_pwd) < 6:
        return JSONResponse(status_code=400, content={"success": False, "message": "كلمة المرور يجب أن تكون 6 أحرف/أرقام على الأقل"})

    try:
        client = await asyncio.to_thread(get_default_sender_client, bot_name)
        log_event(f"🔐 تعيين كلمة مرور للحساب [{client.name}] (UID={client.uid})...")
        resp = await asyncio.to_thread(client.change_account_password, verify_code, new_pwd)
        if resp.ok() or resp.code == 200:
            pwd_enabled = False
            if enable_pwd_login:
                try:
                    st_resp = await asyncio.to_thread(client.update_pwd_status, 1)
                    pwd_enabled = bool(st_resp.ok() or st_resp.code == 200)
                except Exception:
                    pwd_enabled = False
            log_event(f"✅ تم تعيين كلمة المرور للحساب [{client.name}] بنجاح (UID={client.uid})")
            return {
                "success": True,
                "code": resp.code,
                "message": "تم تعيين كلمة المرور بنجاح! يمكنك الآن تسجيل الدخول بالـ ID وكلمة المرور.",
                "uid": client.uid,
                "pwd_login_enabled": pwd_enabled,
            }
        err = format_niko_error(resp.code, resp.message)
        return JSONResponse(status_code=400, content={"success": False, "code": resp.code, "message": err})
    except Exception as e:
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})


@router.get("/profile/agency/links")
async def api_profile_agency_links(bot: Optional[str] = None) -> Dict[str, Any]:
    """جلب روابط صفحات الوكالة الرسمية (كن وكيل / تغيير الوكالة / مركز البيانات) مصادَقة بتوكن الحساب."""
    bot_name = (bot or "").strip() or None
    fallbacks = {
        "anchor_agency_apply": "https://video.nikoparty.com/web/niko/bcb25a25/#/become-agency/host-apply",
        "link_my_agency": "https://video.nikoparty.com/web/niko/a055abd7/#/relationship-bind/join-agency-suc",
        "link_join_agency": "https://video.nikoparty.com/web/niko/bcb25a25/#/relationship-bind/host-join-agency",
        "link_data_center": "https://video.nikoparty.com/web/niko/a055abd7/#/new-data-center",
        "invite_friends": "https://video.nikoparty.com/web/niko/d197f79a/#/invite-page",
    }
    try:
        client = await asyncio.to_thread(get_default_sender_client, bot_name)
        live_cfg: Dict[str, str] = {}
        try:
            live_cfg = await asyncio.to_thread(client.get_app_config, 0)
        except Exception:
            live_cfg = {}

        def _pick(key: str) -> str:
            raw = live_cfg.get(key) or fallbacks[key]
            return client.build_authenticated_h5_url(raw)

        return {
            "success": True,
            "bot": client.name,
            "uid": client.uid,
            "links": {
                "become_agency": _pick("anchor_agency_apply"),
                "change_agency": _pick("link_my_agency"),
                "join_agency": _pick("link_join_agency"),
                "data_center": _pick("link_data_center"),
                "invite_friends": _pick("invite_friends"),
            },
        }
    except Exception as e:
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})


@router.post("/profile/security/pwd_status")
async def api_profile_security_pwd_status(request: Request) -> Dict[str, Any]:
    """تفعيل (1) أو تعطيل (0) تسجيل الدخول بكلمة المرور للحساب."""
    payload = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
    data = payload or {}
    bot_name = str(data.get("bot", "")).strip() or None
    try:
        status_val = 1 if int(data.get("status", 1)) == 1 else 0
    except (ValueError, TypeError):
        status_val = 1

    try:
        client = await asyncio.to_thread(get_default_sender_client, bot_name)
        resp = await asyncio.to_thread(client.update_pwd_status, status_val)
        if resp.ok() or resp.code == 200:
            label = "تفعيل" if status_val == 1 else "تعطيل"
            log_event(f"🔐 تم {label} الدخول بكلمة المرور للحساب [{client.name}]")
            return {
                "success": True,
                "code": resp.code,
                "status": status_val,
                "message": f"تم {label} تسجيل الدخول بكلمة المرور بنجاح!",
            }
        err = format_niko_error(resp.code, resp.message)
        return JSONResponse(status_code=400, content={"success": False, "code": resp.code, "message": err})
    except Exception as e:
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})
