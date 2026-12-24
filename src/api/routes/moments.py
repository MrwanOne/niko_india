"""
src/api/routes/moments.py — نقاط التحكم بنشر ومشاركة المنشورات (Moments).

الميزات:
1. POST /moments/publish — نشر منشور جديد بالصورة أو صورة مع نص (يرفض المنشورات النصية فقط تماماً كما في التطبيق).
2. GET  /moments/list    — استعراض المنشورات الخاصة بالبوت المحدد مع بيانات التفاعل والإعجابات.
3. POST /moments/delete  — حذف منشور للحساب.
4. POST /moments/like    — الإعجاب بمنشور محدد.
"""

from __future__ import annotations

import asyncio
import os
import sys
import time
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, File, Form, Request, UploadFile
from fastapi.responses import JSONResponse

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(_HERE)))
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from niko_chat import get_default_sender_client
from src.api.routes.logs import log_event
from src.api.routes.profile import format_niko_error, _sanitize_filename
from src.utils.logger import logger
from src.utils.s3_uploader import upload_media_to_niko_s3

router = APIRouter(tags=["moments"])


@router.post("/moments/publish")
async def api_moments_publish(
    request: Request,
    bot: str = Form(""),
    content: Optional[str] = Form(""),
    file: Optional[UploadFile] = File(None),
) -> Dict[str, Any]:
    """
    نشر ومشاركة منشور جديد للبوت المحدد في Niko Party / Taka.
    القاعدة الصارمة: يجب إرفاق صورة واحدة على الأقل — السيرفر لا يقبل نصاً فقط.
    """
    bot_name = str(bot or "").strip() or None
    post_text = str(content or "").strip()

    # 1. التحقق الصارم من وجود الصورة
    if file is None or not file.filename:
        return JSONResponse(
            status_code=400,
            content={
                "success": False,
                "message": "لا يقبل السيرفر منشوراً نصياً فقط. يجب اختيار وإرفاق صورة واحدة على الأقل للمنشور تماماً كما في التطبيق.",
            },
        )

    filename = _sanitize_filename(file.filename)
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "jpg"
    if ext not in ["jpg", "jpeg", "png", "webp"]:
        return JSONResponse(
            status_code=400,
            content={"success": False, "message": "صيغة الصورة غير مدعومة. يرجى اختيار ملف JPG أو PNG أو WebP."},
        )

    try:
        client = await asyncio.to_thread(get_default_sender_client, bot_name)
        log_event(f"📸 بدء تجهيز ونشر منشور جديد للحساب [{client.name}]...")
        logger.info(f"📸 بدء تجهيز ونشر منشور جديد للحساب [{client.name}]...")

        image_bytes = await file.read()
        if not image_bytes or len(image_bytes) < 100:
            return JSONResponse(
                status_code=400,
                content={"success": False, "message": "ملف الصورة فارغ أو تالف. يرجى اختيار صورة صالحة."},
            )

        # 2. حفظ محلي للنسخ الاحتياطي في مجلد static/uploads/moments/
        moments_dir = os.path.join(_ROOT, "static", "uploads", "moments")
        safe_name = f"moment_{client.name}_{int(time.time() * 1000)}.{ext}"
        local_path = os.path.join(moments_dir, safe_name)

        def save_locally() -> None:
            os.makedirs(moments_dir, exist_ok=True)
            with open(local_path, "wb") as f_out:
                f_out.write(image_bytes)

        await asyncio.to_thread(save_locally)

        # 3. الرفع إلى سحابة Niko AWS S3 عبر توقيع SigV4
        s3_ok, access_url, s3_err = await asyncio.to_thread(
            upload_media_to_niko_s3,
            client,
            image_bytes,
            safe_name,
            "41",
            30,
        )

        if not s3_ok or not access_url:
            log_event(f"❌ فشل رفع صورة المنشور إلى سحابة Niko: {s3_err}")
            return JSONResponse(
                status_code=400,
                content={"success": False, "message": f"فشل رفع صورة المنشور إلى السحابة: {s3_err}"},
            )

        log_event(f"☁️ تم رفع صورة المنشور إلى سحابة Niko بنجاح: {access_url}")

        # 4. إرسال طلب إنشاء المنشور الرسمي v.re.createMoment
        resp = await asyncio.to_thread(
            client.create_moment,
            content=post_text,
            images=[access_url],
            pic_size=[{"width": 800, "height": 800}],
        )

        if resp.ok():
            log_event(f"✅ تم نشر المنشور بنجاح للحساب [{client.name}].")
            logger.info(f"✅ تم نشر المنشور بنجاح للحساب [{client.name}].")
            moment_id = resp.data.get("momentId") if isinstance(resp.data, dict) else ""
            return {
                "success": True,
                "message": "تم نشر ومشاركة المنشور بنجاح في التطبيق!",
                "moment_id": moment_id,
                "data": resp.data,
                "image_url": access_url,
                "content": post_text,
            }
        else:
            err = format_niko_error(resp.code, resp.message)
            log_event(f"❌ فشل نشر المنشور للحساب [{client.name}]: {err}")
            return JSONResponse(
                status_code=400,
                content={"success": False, "message": err, "code": resp.code},
            )

    except Exception as e:
        log_event(f"❌ خطأ غير متوقع أثناء نشر المنشور: {e}")
        logger.error(f"❌ خطأ غير متوقع أثناء نشر المنشور: {e}")
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})


@router.get("/moments/publish")
async def api_moments_publish_get() -> Dict[str, Any]:
    """توجيه GET /api/moments/publish لمعلومات النشر أو توضيح الطريقة (405)."""
    return JSONResponse(
        status_code=405,
        content={"success": False, "message": "طريقة الطلب غير مسموحة. يرجى استخدام POST لرفع ونشر المنشور."},
    )


@router.get("/moments/list")
async def api_moments_list(request: Request) -> Dict[str, Any]:
    """
    جلب منشورات البوت المحدد من خوادم التطبيق v.re.queryMyMoment
    """
    bot_name = str(request.query_params.get("bot", "")).strip() or None
    page = int(request.query_params.get("page", 1))
    page_size = int(request.query_params.get("page_size", 20))

    try:
        client = await asyncio.to_thread(get_default_sender_client, bot_name)
        log_event(f"📖 جلب منشورات الحساب [{client.name}] (صفحة: {page})...")

        resp = await asyncio.to_thread(client.query_my_moments, page_no=page, page_size=page_size)
        if resp.ok():
            if isinstance(resp.data, list):
                moments_raw = resp.data
            elif isinstance(resp.data, dict):
                moments_raw = resp.data.get("list") or resp.data.get("momentList") or []
            else:
                moments_raw = []
            formatted_list = []
            for m in moments_raw:
                if not isinstance(m, dict):
                    continue
                moment_id = str(m.get("momentId") or "")
                content_str = str(m.get("content") or "")
                pictures = m.get("pictureList") or []
                if isinstance(pictures, str):
                    import json
                    try:
                        pictures = json.loads(pictures)
                    except Exception:
                        pictures = [pictures]
                elif not isinstance(pictures, list):
                    pictures = []

                gmt_create = m.get("gmtCreateTime") or 0
                time_str = ""
                if gmt_create:
                    try:
                        # تحويل التوقيت إلى نص مفهوم
                        t_sec = int(gmt_create) / 1000 if int(gmt_create) > 1e11 else int(gmt_create)
                        time_str = time.strftime("%Y-%m-%d %H:%M", time.localtime(t_sec))
                    except Exception:
                        time_str = str(gmt_create)

                formatted_list.append({
                    "moment_id": moment_id,
                    "content": content_str,
                    "pictures": pictures,
                    "like_num": int(m.get("likeNum") or 0),
                    "created_at": time_str,
                    "user_id": str(m.get("userId") or client.user_id),
                })

            return {
                "success": True,
                "bot": client.name,
                "moments": formatted_list,
                "total": len(formatted_list),
            }
        else:
            err = format_niko_error(resp.code, resp.message)
            return JSONResponse(status_code=400, content={"success": False, "message": err, "code": resp.code})
    except Exception as e:
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})


@router.post("/moments/delete")
async def api_moments_delete(request: Request) -> Dict[str, Any]:
    """
    حذف منشور للحساب v.re.deleteMoment
    """
    payload = await request.json() if request.headers.get("content-type", "").startswith("application/json") else {}
    data = payload or {}
    bot_name = str(data.get("bot", "")).strip() or None
    moment_id = str(data.get("moment_id", "")).strip()

    if not moment_id:
        return JSONResponse(status_code=400, content={"success": False, "message": "معرف المنشور moment_id مطلوب"})

    try:
        client = await asyncio.to_thread(get_default_sender_client, bot_name)
        log_event(f"🗑️ حذف المنشور [{moment_id}] للحساب [{client.name}]...")

        resp = await asyncio.to_thread(client.delete_moment, moment_id)
        if resp.ok():
            log_event(f"✅ تم حذف المنشور [{moment_id}] بنجاح.")
            return {"success": True, "message": "تم حذف المنشور بنجاح", "moment_id": moment_id}
        else:
            err = format_niko_error(resp.code, resp.message)
            return JSONResponse(status_code=400, content={"success": False, "message": err, "code": resp.code})
    except Exception as e:
        return JSONResponse(status_code=500, content={"success": False, "message": str(e)})
