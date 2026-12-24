"""
src/infrastructure/client/crypto.py — P2-2: عزل التشفير (AES/MD5)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
جميع عمليات التشفير والتوقيع المرتبطة ببروتوكول Niko Party معزولة هنا.
تُستدعى دائماً عبر asyncio.to_thread() لمنع تجميد حلقة الأحداث (event loop)
لأن عمليات AES/MD5 هي CPU-bound وليست I/O-bound.

الخوارزميات:
  - AES-128-ECB / PKCS5Padding  (encryptByAES / decryptByAES في AesUtils.java)
  - MD5 للتوقيع الرقمي لكل طلب (getSign في NikoRequestInterceptor.java)

ملاحظة: لا تُنفّذ هذه الدوال مباشرةً من الكود الحالي، بل عبر to_thread():
  encrypted = await asyncio.to_thread(aes_encrypt, key, plaintext)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

from __future__ import annotations

import base64
import hashlib

from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives import padding as sym_padding

from src.utils.logger import logger


def aes_encrypt(key: str, plaintext: str) -> str:
    """
    تشفير AES-128-ECB / PKCS5Padding.
    مكافئ لدالة encryptByAES() في AesUtils.java.

    Args:
        key: مفتاح التشفير (16 بايت UTF-8).
        plaintext: النص الصريح للتشفير.

    Returns:
        النص المشفر بترميز Base64.
    """
    k = key.encode("utf-8")
    padder = sym_padding.PKCS7(128).padder()
    data = padder.update(plaintext.encode("utf-8")) + padder.finalize()
    cipher = Cipher(algorithms.AES(k), modes.ECB())
    enc = cipher.encryptor()
    ct = enc.update(data) + enc.finalize()
    return base64.b64encode(ct).decode("utf-8").replace("\r", "").replace("\n", "")


def aes_decrypt(key: str, ciphertext_b64: str) -> str:
    """
    فك تشفير AES-128-ECB / PKCS5Padding.
    مكافئ لدالة decryptByAES() في AesUtils.java.

    Args:
        key: مفتاح التشفير (16 بايت UTF-8).
        ciphertext_b64: النص المشفر بترميز Base64.

    Returns:
        النص الصريح بعد فك التشفير.

    Raises:
        ValueError: إذا فشل فك التشفير.
    """
    k = key.encode("utf-8")
    try:
        ct = base64.b64decode(ciphertext_b64)
        cipher = Cipher(algorithms.AES(k), modes.ECB())
        dec = cipher.decryptor()
        padded = dec.update(ct) + dec.finalize()
        unpadder = sym_padding.PKCS7(128).unpadder()
        return (unpadder.update(padded) + unpadder.finalize()).decode("utf-8")
    except Exception as e:
        raise ValueError(f"فشل فك تشفير AES: {e}") from e


def sign_request(
    method: str,
    module: str,
    timestamp: str,
    encrypted_body: str,
    public_key: str,
    rtc_type: str,
    header_app_key: str,
) -> str:
    """
    حساب التوقيع الرقمي MD5 لكل طلب API.
    مكافئ لدالة getSign() في NikoRequestInterceptor.java.

    الصيغة:
        content{body}method{method}module{enc_module}rpcType{rpc}timestamp{ts}{appKey}

    Args:
        method: اسم الدالة (مثل receiveRoomRedPacket).
        module: اسم الوحدة (مثل vivalive-activity).
        timestamp: الطابع الزمني بالميللي ثانية (string).
        encrypted_body: جسم الطلب المشفر بـ AES.
        public_key: مفتاح تشفير الوحدة.
        rtc_type: نوع بروتوكول الاتصال (dubbo).
        header_app_key: مفتاح التطبيق في الرأس (vivalive).

    Returns:
        التوقيع MD5 بحروف كبيرة (HEX).
    """
    encrypted_module = aes_encrypt(public_key, module)
    raw = (
        f"content{encrypted_body}"
        f"method{method}"
        f"module{encrypted_module}"
        f"rpcType{rtc_type}"
        f"timestamp{timestamp}"
        f"{header_app_key}"
    )
    return hashlib.md5(raw.encode("utf-8")).hexdigest().upper()


def build_encrypted_headers(
    module: str,
    method: str,
    app_id: str,
    public_key: str,
    body_key: str,
    header_app_key: str,
    rtc_type: str,
    timestamp: str,
    encrypted_body: str,
    user_agent: str = "okhttp/4.12.0",
) -> dict[str, str]:
    """
    بناء رؤوس HTTP المشفرة لكل طلب API.
    يُستدعى عبر asyncio.to_thread() لمنع تجميد حلقة الأحداث.

    Args:
        module: اسم الوحدة (غير مشفر).
        method: اسم الدالة (غير مشفر).
        app_id: معرف التطبيق (غير مشفر).
        public_key: مفتاح التشفير العام.
        body_key: مفتاح جسم الطلب.
        header_app_key: مفتاح التطبيق للرأس.
        rtc_type: نوع بروتوكول الاتصال.
        timestamp: الطابع الزمني بالميللي ثانية.
        encrypted_body: جسم الطلب المشفر.
        user_agent: User-Agent المستخدم (يتغير بحسب الحساب في P2-5).

    Returns:
        قاموس رؤوس HTTP جاهز للإرسال.
    """
    sig = sign_request(
        method=method,
        module=module,
        timestamp=timestamp,
        encrypted_body=encrypted_body,
        public_key=public_key,
        rtc_type=rtc_type,
        header_app_key=header_app_key,
    )
    return {
        "Content-Type": "application/json; charset=UTF-8",
        "appKey":       header_app_key,
        "rpcType":      rtc_type,
        "timestamp":    timestamp,
        "appVersion":   "1",
        "publicKey":    public_key,
        "module":       aes_encrypt(public_key, module),
        "method":       aes_encrypt(public_key, method),
        "appId":        aes_encrypt(public_key, app_id),
        "secretKey":    body_key,
        "sign":         sig,
        "User-Agent":   user_agent,
    }
