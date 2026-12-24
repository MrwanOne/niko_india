"""
src/infrastructure/socket/tea_cipher.py — Corrected Block TEA (XXTEA) Cipher
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
تنفيذ خوارزمية XXTEA (Corrected Block Tiny Encryption Algorithm) في بايثون
النقية دون الاعتماد على مكتبات C خارجية لضمان التوافقية والأمان عبر المنصات.

المواصفات المستخرجة من الهندسة العكسية (com.socket.cn.utils.TeaUtil):
  • الثابت الرياضي: DELTA = 0x9E3779B9
  • المفتاح الثابت: "FB0E689B7A91AF66" (16 بايت = 4 كلمات uint32)
  • حجم كتلة التشفير: كتل 32-bit (uint32 Little-Endian)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

from __future__ import annotations

import struct
from typing import Union

# الثابت الرياضي لـ TEA / XXTEA
DELTA: int = 0x9E3779B9
MASK32: int = 0xFFFFFFFF

# المفتاح الثابت المستخرج من Smali (ConstantsKt.TEA_KEY)
DEFAULT_TEA_KEY: str = "FB0E689B7A91AF66"


def _bytes_to_uint32_array(data: bytes, include_length: bool = False) -> list[int]:
    """تحويل بايتات إلى مصفوفة أعداد صحيحة 32-bit (Little-Endian)."""
    length = len(data)
    # عدد الكلمات اللازمة لتغطية البيانات
    n = (length + 3) // 4
    if include_length:
        result = [0] * (n + 1)
        result[n] = length
    else:
        result = [0] * max(n, 2)  # ضمان وجود كلمتين على الأقل لـ XXTEA

    for i in range(length):
        result[i >> 2] |= data[i] << ((i & 3) << 3)

    return result


def _uint32_array_to_bytes(data: list[int], include_length: bool = False) -> bytes:
    """تحويل مصفوفة أعداد 32-bit إلى بايتات (Little-Endian)."""
    n = len(data)
    if n == 0:
        return b""

    if include_length:
        length = data[-1]
        m = n - 1
        # التحقق من صحة الطول المخزن
        if length < 0 or length > m * 4:
            length = m * 4
    else:
        m = n
        length = m * 4

    out = bytearray(m * 4)
    for i in range(m):
        val = data[i] & MASK32
        out[i * 4] = val & 0xFF
        out[i * 4 + 1] = (val >> 8) & 0xFF
        out[i * 4 + 2] = (val >> 16) & 0xFF
        out[i * 4 + 3] = (val >> 24) & 0xFF

    return bytes(out[:length])


def _fix_key(key: Union[bytes, str]) -> list[int]:
    """تحويل المفتاح إلى مصفوفة 4 كلمات 32-bit."""
    if isinstance(key, str):
        key = key.encode("utf-8")
    k = _bytes_to_uint32_array(key, include_length=False)
    if len(k) < 4:
        k.extend([0] * (4 - len(k)))
    return k[:4]


def xxtea_encrypt(data: bytes, key: Union[bytes, str] = DEFAULT_TEA_KEY, include_length: bool = False) -> bytes:
    """
    تشفير بايتات باستخدام خوارزمية XXTEA.

    Args:
        data: البيانات المراد تشفيرها.
        key: مفتاح التشفير (16 بايت أو نص).
        include_length: ما إذا كان يجب تضمين طول البيانات في نهاية المصفوفة.

    Returns:
        البايتات المشفرة.
    """
    if not data:
        return b""

    v = _bytes_to_uint32_array(data, include_length=include_length)
    k = _fix_key(key)
    n = len(v)

    if n < 2:
        return data

    z = v[n - 1]
    y = v[0]
    q = 6 + 52 // n
    total_sum = 0

    while q > 0:
        total_sum = (total_sum + DELTA) & MASK32
        e = (total_sum >> 2) & 3
        for p in range(n):
            y = v[(p + 1) % n]
            mx = (((z >> 5 ^ (y << 2) & MASK32) + ((y >> 3 ^ (z << 4) & MASK32))) & MASK32) ^ (
                ((total_sum ^ y) + (k[(p & 3) ^ e] ^ z)) & MASK32
            )
            v[p] = (v[p] + mx) & MASK32
            z = v[p]
        q -= 1

    return _uint32_array_to_bytes(v, include_length=False)


def xxtea_decrypt(data: bytes, key: Union[bytes, str] = DEFAULT_TEA_KEY, include_length: bool = False) -> bytes:
    """
    فك تشفير بايتات باستخدام خوارزمية XXTEA.

    Args:
        data: البيانات المشفرة.
        key: مفتاح التشفير.
        include_length: ما إذا كان الطول الأصلي مضمناً في نهاية المصفوفة.

    Returns:
        البيانات الأصلية بعد فك التشفير.
    """
    if not data:
        return b""

    v = _bytes_to_uint32_array(data, include_length=False)
    k = _fix_key(key)
    n = len(v)

    if n < 2:
        return data

    z = v[n - 1]
    y = v[0]
    q = 6 + 52 // n
    total_sum = (q * DELTA) & MASK32

    while total_sum != 0:
        e = (total_sum >> 2) & 3
        for p in range(n - 1, -1, -1):
            z = v[(p - 1 + n) % n]
            mx = (((z >> 5 ^ (y << 2) & MASK32) + ((y >> 3 ^ (z << 4) & MASK32))) & MASK32) ^ (
                ((total_sum ^ y) + (k[(p & 3) ^ e] ^ z)) & MASK32
            )
            v[p] = (v[p] - mx) & MASK32
            y = v[p]
        total_sum = (total_sum - DELTA) & MASK32

    return _uint32_array_to_bytes(v, include_length=include_length)
