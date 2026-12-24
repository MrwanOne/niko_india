"""
tests/test_tea_cipher.py — اختبارات وحدة تشفير XXTEA
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
التحقق من صحة ومطابقة خوارزمية XXTEA بمفتاح السوكت الصلب.
"""

from __future__ import annotations

import json
import pytest

from src.infrastructure.socket.tea_cipher import (
    xxtea_encrypt,
    xxtea_decrypt,
    DEFAULT_TEA_KEY,
)


class TestXXTEACipher:
    """اختبارات خوارزمية تشفير وفك تشفير XXTEA."""

    def test_encrypt_decrypt_roundtrip(self) -> None:
        """اختبار أن التشفير وفك التشفير يعيدان البيانات الأصلية تماماً."""
        sample_text = "Hello Niko Party Socket World!"
        data = sample_text.encode("utf-8")
        encrypted = xxtea_encrypt(data, DEFAULT_TEA_KEY)

        assert encrypted != data
        assert len(encrypted) >= len(data)

        decrypted = xxtea_decrypt(encrypted, DEFAULT_TEA_KEY)
        # عند إزالة أصفار الحشو في النهاية إن وجدت
        assert decrypted.rstrip(b"\x00") == data

    def test_encrypt_decrypt_json_payload(self) -> None:
        """اختبار تشفير وفك تشفير حمولة JSON نموذجية لأحداث السوكت."""
        payload = {
            "msgType": 3015027,
            "roomId": 2433052,
            "redPacketId": "pk_test_12345",
            "gold": 500,
            "remainTime": 15,
        }
        json_bytes = json.dumps(payload).encode("utf-8")
        encrypted = xxtea_encrypt(json_bytes, DEFAULT_TEA_KEY)
        decrypted = xxtea_decrypt(encrypted, DEFAULT_TEA_KEY).rstrip(b"\x00")

        recovered_json = json.loads(decrypted.decode("utf-8"))
        assert recovered_json == payload

    def test_custom_key(self) -> None:
        """اختبار التشفير بمفتاح مخصص والتحقق من فشل فك التشفير بمفتاح خاطئ."""
        data = b"Secret Niko Room Data 123456"
        key1 = "1234567890ABCDEF"
        key2 = "FEDCBA0987654321"

        encrypted = xxtea_encrypt(data, key1)
        wrong_decrypted = xxtea_decrypt(encrypted, key2)
        assert wrong_decrypted != data

        correct_decrypted = xxtea_decrypt(encrypted, key1).rstrip(b"\x00")
        assert correct_decrypted == data

    def test_empty_data(self) -> None:
        """اختبار البيانات الفارغة."""
        assert xxtea_encrypt(b"") == b""
        assert xxtea_decrypt(b"") == b""

    def test_various_lengths(self) -> None:
        """اختبار أطوال بيانات مختلفة لتغطية محاذاة البايتات (1 إلى 100 بايت)."""
        for length in [1, 2, 3, 4, 7, 8, 15, 16, 31, 32, 64, 127, 256]:
            data = b"X" * length
            encrypted = xxtea_encrypt(data)
            decrypted = xxtea_decrypt(encrypted).rstrip(b"\x00")
            assert decrypted == data

    def test_unicode_arabic_payload(self) -> None:
        """اختبار محتوى باللغة العربية (نصوص شات وغرف)."""
        arabic_text = "مرحباً بك في غرفة نيكو بارتي! مبروك الفوز بالصندوق"
        data = arabic_text.encode("utf-8")
        encrypted = xxtea_encrypt(data)
        decrypted = xxtea_decrypt(encrypted).rstrip(b"\x00")
        assert decrypted.decode("utf-8") == arabic_text
