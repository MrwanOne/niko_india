"""
src/utils/s3_uploader.py — محرك الرفع السحابي المتوافق مع بروتوكول AWS S3 SigV4.

يتولى رفع الصور وملفات الوسائط (الصور الشخصية، صور المنشورات) إلى سحابة Niko Party / Taka
باستخدام توقيع AWS Signature Version 4 (HMAC-SHA256) بدون الاعتماد على مكتبات خارجية ثقيلة.
"""

from __future__ import annotations

import datetime
import hashlib
import hmac
import os
import time
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlparse

import requests
from src.utils.logger import logger


def _sign(key: bytes, msg: str) -> bytes:
    """حساب HMAC-SHA256 لمفتاح ورسالة نصية."""
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).digest()


def _get_signature_key(secret_key: str, date_stamp: str, region_name: str, service_name: str) -> bytes:
    """اشتقاق مفتاح التوقيع وفق معايير AWS SigV4."""
    k_date = _sign(("AWS4" + secret_key).encode("utf-8"), date_stamp)
    k_region = _sign(k_date, region_name)
    k_service = _sign(k_region, service_name)
    k_signing = _sign(k_service, "aws4_request")
    return k_signing


def sign_s3_put_request(
    bucket: str,
    region: str,
    file_path: str,
    access_key: str,
    secret_key: str,
    session_token: str,
    data: bytes,
    content_type: str = "image/jpeg",
    upload_host: Optional[str] = None,
) -> Tuple[str, Dict[str, str]]:
    """
    بناء ترويسات ورابط طلب S3 PUT موقّع بـ AWS Signature Version 4.

    Args:
        bucket: اسم الحاوية (Bucket name).
        region: اسم المنطقة (مثل ap-southeast-1).
        file_path: مسار الملف داخل الحاوية (filePath).
        access_key: مفتاح الوصول المؤقت من STS.
        secret_key: المفتاح السري المؤقت من STS.
        session_token: توكن الجلسة المؤقتة من STS (x-amz-security-token).
        data: محتوى الملف كـ bytes.
        content_type: نوع الوسائط (MIME type).
        upload_host: رابط الخادم المستهدف إن وجد (اختياري).

    Returns:
        (endpoint_url, headers_dict)
    """
    clean_file_path = file_path.lstrip("/")

    # تحديد المضيف المستهدف (Host) ونمط الرابط والمسار القانوني في توقيع AWS SigV4
    # إذا كان اسم الحاوية يحتوي نقاطاً (مثل video.nikomeet.com)، فإن شهادات wildcard الخاصة بـ SSL
    # تتطلب استخدام نمط المسار Path-Style (s3.{region}.amazonaws.com/{bucket}/{path}):
    if "." in bucket:
        host = f"s3.{region}.amazonaws.com"
        endpoint = f"https://{host}/{bucket}/{clean_file_path}"
        canonical_uri = f"/{bucket}/{clean_file_path}"
    elif upload_host and "s3-accelerate" in upload_host:
        host = f"{bucket}.s3-accelerate.amazonaws.com"
        endpoint = f"https://{host}/{clean_file_path}"
        canonical_uri = f"/{clean_file_path}"
    elif upload_host:
        parsed = urlparse(upload_host)
        host = parsed.netloc or f"{bucket}.s3.{region}.amazonaws.com"
        endpoint = f"https://{host}/{clean_file_path}"
        canonical_uri = f"/{clean_file_path}"
    else:
        host = f"{bucket}.s3.{region}.amazonaws.com"
        endpoint = f"https://{host}/{clean_file_path}"
        canonical_uri = f"/{clean_file_path}"

    now = datetime.datetime.now(datetime.timezone.utc)
    amz_date = now.strftime("%Y%m%dT%H%M%SZ")
    date_stamp = now.strftime("%Y%m%d")
    payload_hash = hashlib.sha256(data).hexdigest()

    # الترويسات المطلوبة في التوقيع
    headers_to_sign = {
        "content-type": content_type,
        "host": host,
        "x-amz-content-sha256": payload_hash,
        "x-amz-date": amz_date,
    }
    if session_token:
        headers_to_sign["x-amz-security-token"] = session_token

    # ترتيب الترويسات وبناء Canonical Headers
    sorted_header_keys = sorted(headers_to_sign.keys())
    canonical_headers = "".join([f"{k}:{headers_to_sign[k]}\n" for k in sorted_header_keys])
    signed_headers = ";".join(sorted_header_keys)

    canonical_querystring = ""
    canonical_request = f"PUT\n{canonical_uri}\n{canonical_querystring}\n{canonical_headers}\n{signed_headers}\n{payload_hash}"

    algorithm = "AWS4-HMAC-SHA256"
    credential_scope = f"{date_stamp}/{region}/s3/aws4_request"
    string_to_sign = f"{algorithm}\n{amz_date}\n{credential_scope}\n{hashlib.sha256(canonical_request.encode('utf-8')).hexdigest()}"

    signing_key = _get_signature_key(secret_key, date_stamp, region, "s3")
    signature = hmac.new(signing_key, string_to_sign.encode("utf-8"), hashlib.sha256).hexdigest()

    auth_header = (
        f"{algorithm} Credential={access_key}/{credential_scope}, "
        f"SignedHeaders={signed_headers}, Signature={signature}"
    )

    final_headers = {
        "Content-Type": content_type,
        "Host": host,
        "x-amz-date": amz_date,
        "x-amz-content-sha256": payload_hash,
        "Authorization": auth_header,
    }
    if session_token:
        final_headers["x-amz-security-token"] = session_token

    return endpoint, final_headers


def upload_media_to_niko_s3(
    client: Any,
    file_bytes: bytes,
    filename: str,
    product_id: str = "41",
    timeout: int = 25,
) -> Tuple[bool, str, str]:
    """
    رفع ملف وسائط إلى سحابة Niko / Taka بخطوتين متكاملتين:
    1. طلب بيانات تصريح الرفع (STS) من خادم Niko عبر v.ms.upload.
    2. توقيع ورفع الملف مباشرة إلى AWS S3 بتوقيع SigV4 رسمي.

    Args:
        client: عميل NikoClient.
        file_bytes: محتوى الملف.
        filename: اسم الملف الأصلي (لتحديد الصيغة والامتداد).
        product_id: معرّف المنتج ("41" للإنتاج / "5" لـ QA).
        timeout: مهلة رفع الملف بالثواني.

    Returns:
        (نجاح_العملية: bool, رابط_الـCDN: str, رسالة_الخطأ: str)
    """
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else "jpg"
    mime_map = {
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "png": "image/png",
        "webp": "image/webp",
        "mp4": "video/mp4",
    }
    content_type = mime_map.get(ext, "image/jpeg")
    remote_filename = f"{client.user_id}_{int(time.time() * 1000)}.{ext}"

    try:
        # 1. الاستعلام عن بيانات تصريح الرفع السحابي (STS) من خوادم التطبيق
        # تجربة المعرفات المعتمدة في التطبيق: "41" (الإنتاج الرسمي)، "5" (بيئة التطوير)، "304" (الهند)
        pids_to_try = [str(product_id)] if product_id else []
        for candidate in ["41", "5", "304", "310"]:
            if candidate not in pids_to_try:
                pids_to_try.append(candidate)

        oss_res = None
        oss_data = None
        for pid in pids_to_try:
            res = client.call(
                "vivalive-ms",
                "v.ms.upload",
                "upload",
                {
                    "fileName": remote_filename,
                    "productId": str(pid),
                },
            )
            if res and res.ok() and isinstance(res.data, dict) and res.data.get("accessKey"):
                oss_res = res
                oss_data = res.data
                break
            else:
                oss_res = res

        if not oss_res or not oss_res.ok() or not isinstance(oss_data, dict):
            err_msg = getattr(oss_res, "message", "") or "فشل الحصول على تصريح الرفع السحابي من السيرفر"
            logger.error(f"❌ خطأ v.ms.upload: {err_msg}")
            return False, "", err_msg

        bucket = oss_data.get("bucket", "")
        file_path = oss_data.get("filePath", "")
        access_key = oss_data.get("accessKey", "")
        access_secret = oss_data.get("accessSecret", "")
        security_token = oss_data.get("securityToken", "")
        region = oss_data.get("region", "ap-southeast-1")
        upload_host = oss_data.get("uploadHost")
        access_url = oss_data.get("accessUrl", "")

        if not bucket or not file_path or not access_url:
            return False, "", "استجابة تصريح الرفع السحابي تفتقد الحقول الأساسية (bucket/filePath/accessUrl)"

        # 2. بناء الطلب الموقّع بـ AWS SigV4
        endpoint, headers = sign_s3_put_request(
            bucket=bucket,
            region=region,
            file_path=file_path,
            access_key=access_key,
            secret_key=access_secret,
            session_token=security_token,
            data=file_bytes,
            content_type=content_type,
            upload_host=upload_host,
        )

        # 3. إرسال ملف الصورة إلى S3
        resp = requests.put(endpoint, data=file_bytes, headers=headers, timeout=timeout)
        if resp.status_code in (200, 204):
            logger.info(f"☁️ تم رفع الملف إلى S3 بنجاح عبر SigV4: {access_url}")
            return True, access_url, ""

        # إذا فشل النمط الأول في الحاويات ذات النقاط، نجرب النمط البديل
        if "." in bucket:
            alt_host = f"{bucket}.s3.{region}.amazonaws.com"
            endpoint_alt = f"https://{alt_host}/{file_path.lstrip('/')}"
            headers_alt = dict(headers)
            headers_alt["Host"] = alt_host
            try:
                resp_alt = requests.put(endpoint_alt, data=file_bytes, headers=headers_alt, timeout=timeout)
                if resp_alt.status_code in (200, 204):
                    logger.info(f"☁️ تم رفع الملف إلى S3 بنجاح عبر SigV4 (النمط البديل): {access_url}")
                    return True, access_url, ""
            except Exception:
                pass

        err_text = resp.text[:200] if resp.text else ""
        err_msg = f"فشل رفع الملف إلى AWS S3 (كود: {resp.status_code}) — {err_text}"
        logger.error(f"❌ خطأ S3 PUT: {err_msg}")
        return False, "", err_msg

    except Exception as exc:
        err_msg = f"استثناء أثناء رفع الملف إلى السحابة: {exc}"
        logger.error(f"❌ {err_msg}")
        return False, "", err_msg
