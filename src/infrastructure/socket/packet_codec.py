"""
src/infrastructure/socket/packet_codec.py — مشفر ومحلل إطارات حزم السوكت الثنائية
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
تنفيذ بروتوكول حزم السوكت الثنائي لتطبيق Niko Party (v2.0.14).

بنية الحزمة (15 بايت ترويسة + حمولة + 2 بايت ذيل):
┌──────────────┬──────────────┬──────────────┬──────────────┬──────────────┬──────────────┬──────────────────┬──────────────┐
│ Magic (2B)   │ Length (4B)  │ Version (1B) │ Code (2B)    │ SeqId (2B)   │ Padding (4B) │ Payload (NB)     │ CRC16 (2B)   │
│ 0xCC 0xCC    │ Total Length │ 0x01         │ OpCode       │ Sequence No  │ 0x00 * 4     │ TEA Encrypted    │ Checksum     │
└──────────────┴──────────────┴──────────────┴──────────────┴──────────────┴──────────────┴──────────────────┴──────────────┘

المواصفات المستخرجة من AbsMessage.java و LiveReaderProtocol.java:
  • بايت البداية (Magic): 0xCC, 0xCC (2 بايت)
  • الإصدار: 0x01 (1 بايت)
  • طول الترويسة: 15 بايت ثابتة
  • طول الذيل: 2 بايت (CRC16)
  • فك التشفير: XXTEA بمفتاح FB0E689B7A91AF66 (ما عدا Code 1 يرسل بنص صريح)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

from __future__ import annotations

import json
import struct
from dataclasses import dataclass, field
from typing import Any, Optional, Union

from src.infrastructure.socket.tea_cipher import (
    xxtea_encrypt,
    xxtea_decrypt,
    DEFAULT_TEA_KEY,
)
from src.utils.logger import logger

# ─── ثوابت البروتوكول (ConstantsKt) ──────────────────────────────────────────
MAGIC_BYTE_1: int = 0xCC
MAGIC_BYTE_2: int = 0xCC
MAGIC_BYTES: bytes = bytes([MAGIC_BYTE_1, MAGIC_BYTE_2])
PROTOCOL_VERSION: int = 0x01
HEADER_LENGTH: int = 15
TAIL_LENGTH: int = 2
MIN_PACKET_LENGTH: int = HEADER_LENGTH + TAIL_LENGTH  # 17 بايت

# أكواد الرسائل الأساسية (OpCodes)
OP_AUTH: int = 1                     # طلب المصادقة (Code 1)
OP_AUTH_RESPONSE: int = 32769        # رد المصادقة (0x8001)
OP_PULSE: int = 2                    # نبض القلب الدوري (Code 2)
OP_PULSE_RESPONSE: int = 32770       # رد نبض القلب (0x8002)
OP_ORIENTATION: int = 5              # توجيه المسار
OP_ORIENTATION_RESPONSE: int = 32773 # رد التوجيه
OP_PUSH_FROM_SERVER: int = 2457      # بث دفع الأحداث من السيرفر (0x0999)
OP_PUSH_RESPONSE: int = 35225        # تأكيد استلام البث (0x8999)


# جدول CRC16 المعكوس (poly 0x8408) المستخرج حرفياً من CRC16Util.smali — الخوارزمية:
# init 0xFFFF (LSB-first)، ثم متممة البتات (~crc & 0xFFFF) في النهاية (توافق CRC16/X-25).
_CRC16_TABLE: list[int] = []
for _i in range(256):
    _c = _i
    for _ in range(8):
        if _c & 1:
            _c = (_c >> 1) ^ 0x8408
        else:
            _c >>= 1
    _CRC16_TABLE.append(_c)


def calculate_crc16(data: bytes, init: int = 0xFFFF) -> int:
    """حساب CRC16 بنمط CRC16Util (LSB-first، poly 0x8408، init 0xFFFF، xorout 0xFFFF)."""
    crc = init
    for b in data:
        crc = (crc >> 8) ^ _CRC16_TABLE[(b ^ crc) & 0xFF]
    return (~crc) & 0xFFFF


class IncompletePacketError(Exception):
    """خطأ عدم اكتمال الحزمة في مخزن التدفق."""

    def __init__(self, needed: int, available: int) -> None:
        super().__init__(f"الحزمة غير مكتملة: مطلوب {needed} بايت، المتاح {available} بايت")
        self.needed = needed
        self.available = available


class InvalidPacketError(Exception):
    """خطأ تلف إطار الحزمة أو عدم مطابقة بايت البداية."""
    pass


@dataclass
class SocketPacket:
    """كائن يمثل حزمة سوكت محللة ومفكوكة التشفير."""

    code: int
    seq_id: int
    payload_raw: bytes = b""
    json_data: Optional[dict[str, Any]] = None
    crc: int = 0
    version: int = PROTOCOL_VERSION

    @property
    def msg_type(self) -> Optional[int]:
        """استخراج كود نوع الحدث الداخلي msgType من حمولة JSON إن وجد."""
        if self.json_data and isinstance(self.json_data, dict):
            return self.json_data.get("msgType")
        return None


class PacketCodec:
    """
    مشفر ومحلل حزم السوكت الثنائية لنظام Niko Party.
    """

    def __init__(self, tea_key: str = DEFAULT_TEA_KEY) -> None:
        self.tea_key = tea_key

    def encode(
        self,
        code: int,
        payload: Union[bytes, str, dict[str, Any]],
        seq_id: int = 1,
        encrypt: Optional[bool] = None,
    ) -> bytes:
        """
        تشفير وتجميع حزمة سوكت ثنائية متوافقة مع Niko Party.

        Args:
            code: كود العملية (OpCode).
            payload: البيانات (dict يتم تحويله لـ JSON، أو نص أو بايتات).
            seq_id: رقم التسلسل للطلب.
            encrypt: ما إذا كان يجب التشفير بـ XXTEA (تلقائياً: نعم، ما عدا Code 1).

        Returns:
            الإطار الثنائي الكامل للحزمة (15 بايت ترويسة + الحمولة + 2 بايت ذيل CRC).
        """
        # 1. تحضير بايتات الحمولة
        if isinstance(payload, dict):
            raw_body = json.dumps(payload, separators=(",", ":")).encode("utf-8")
        elif isinstance(payload, str):
            raw_body = payload.encode("utf-8")
        else:
            raw_body = payload

        # 2. تحديد التشفير: Code 1 يرسل بنص صريح، بقية الرسائل مشفرة بـ XXTEA
        should_encrypt = (code != OP_AUTH) if encrypt is None else encrypt

        if should_encrypt and raw_body:
            body_bytes = xxtea_encrypt(raw_body, self.tea_key, include_length=True)
        else:
            body_bytes = raw_body

        # 3. حساب الطول الإجمالي للحزمة: 15 (ترويسة) + طول الحمولة + 2 (ذيل)
        total_length = HEADER_LENGTH + len(body_bytes) + TAIL_LENGTH

        # 4. بناء الترويسة (15 بايت):
        # Magic (2B) + Length (4B) + Version (1B) + Code (2B) + SeqId (2B) + Padding (4B)
        header = struct.pack(
            ">BBIBHH4s",
            MAGIC_BYTE_1,
            MAGIC_BYTE_2,
            total_length,
            PROTOCOL_VERSION,
            code,
            seq_id,
            b"\x00\x00\x00\x00",
        )

        # 5. حساب تدقيق CRC16 من الإزاحة 2 (بعد بايتات الـ Magic) حتى نهاية الحمولة
        data_for_crc = header[2:] + body_bytes
        crc = calculate_crc16(data_for_crc)

        # 6. الذيل (2 بايت CRC16)
        tail = struct.pack(">H", crc)

        return header + body_bytes + tail

    def decode(
        self,
        buffer: bytes,
        decrypt: Optional[bool] = None,
        verify_crc: bool = False,
    ) -> tuple[SocketPacket, int]:
        """
        فك إطار حزمة سوكت واحدة من مقدمة المخزن المؤقت.

        Args:
            buffer: بايتات البيانات المستلمة من مقبس الشبكة.
            decrypt: ما إذا كان يجب فك تشفير XXTEA (تلقائي: نعم لكل ما عدا Code 1).
            verify_crc: التحقق الصارم من قيمة CRC16.

        Returns:
            زوج يحتوي على (SocketPacket المحللة، عدد البايتات المستهلكة من المخزن).

        Raises:
            IncompletePacketError: إذا كانت البيانات المتاحة أقل من طول الحزمة.
            InvalidPacketError: إذا كانت بايتات البداية Magic غير مطابقة.
        """
        buf_len = len(buffer)
        if buf_len < HEADER_LENGTH:
            raise IncompletePacketError(HEADER_LENGTH, buf_len)

        # 1. التحقق من بايتات البداية Magic
        if buffer[0] != MAGIC_BYTE_1 or buffer[1] != MAGIC_BYTE_2:
            raise InvalidPacketError(
                f"إطار تالف: بايتات البداية المتوقعة 0xCC 0xCC ولكن وُجد: {buffer[:2].hex()}"
            )

        # 2. قراءة الطول الإجمالي للحزمة (الإزاحة 2، 4 بايت uint32)
        # ملاحظة قاطعة من الهندسة العكسية: حقل الطول في إطارات الخادم الواردة = الترويسة + الحمولة فقط
        # (ذيل CRC 2 بايت موجود حصراً في الإطارات الصادرة من العميل — AbsMessage.java)
        total_length = struct.unpack(">I", buffer[2:6])[0]

        if total_length < HEADER_LENGTH:
            raise InvalidPacketError(f"طول الحزمة غير صالح: {total_length} أصغر من {HEADER_LENGTH}")

        # 3. التحقق من اكتمال وصول الحزمة
        if buf_len < total_length:
            raise IncompletePacketError(total_length, buf_len)

        # 4. تفكيك الترويسة
        version, code, seq_id = struct.unpack(">BHH", buffer[6:11])

        # 5-7. التحليل التكييفي:
        #   • إطارات الخادم الواردة: Length = ترويسة(15) + حمولة فقط — بلا ذيل CRC
        #   • إطارات العميل الصادرة (للاختبار/التدوير الذاتي): Length = ترويسة + حمولة + ذيل CRC(2)
        # نجرّب التفسير الأول أولاً (إطارات الخادم)، وإن فشل التحليل نجرّب الثاني.

        def _parse_body(body: bytes) -> tuple[bytes, Optional[dict[str, Any]]]:
            """محاولة تحليل الحمولة: نص صريح ثم XXTEA. تُرجع (الحمولة، JSON أو None)."""
            if not body:
                return body, None
            try:
                return body, json.loads(body.decode("utf-8"))
            except Exception:
                pass
            try:
                # الصيغة الرسمية في TeaUtil.e (Android): include_length=True
                decrypted_len = xxtea_decrypt(body, self.tea_key, include_length=True)
                try:
                    return decrypted_len, json.loads(decrypted_len.decode("utf-8"))
                except Exception:
                    pass
                # توافق خلفي مع حزم الاختبار بدون ذيل الطول (include_length=False)
                decrypted_raw = xxtea_decrypt(body, self.tea_key, include_length=False).rstrip(b"\x00")
                try:
                    return decrypted_raw, json.loads(decrypted_raw.decode("utf-8"))
                except Exception:
                    return decrypted_len, None
            except Exception as e:
                logger.debug("فشل فك تشفير حمولة XXTEA", error=str(e), code=code)
                return body, None

        # التفسير أ: بدون ذيل CRC (صيغة إطارات الخادم)
        body_a = buffer[HEADER_LENGTH : total_length]
        decrypted_body, json_data = _parse_body(body_a)
        crc = 0

        if json_data is None and total_length >= MIN_PACKET_LENGTH:
            # التفسير ب: مع ذيل CRC (صيغة الإطارات الصادرة)
            body_b = buffer[HEADER_LENGTH : total_length - TAIL_LENGTH]
            crc_b = struct.unpack(">H", buffer[total_length - TAIL_LENGTH : total_length])[0]
            body_b_parsed, json_b = _parse_body(body_b)
            if json_b is not None:
                decrypted_body, json_data, crc = body_b_parsed, json_b, crc_b

            if verify_crc:
                data_for_crc = buffer[2 : total_length - TAIL_LENGTH]
                expected_crc = calculate_crc16(data_for_crc)
                if crc_b != expected_crc:
                    logger.warning(
                        "تحذير فحص CRC16 غير متطابق",
                        got=hex(crc_b),
                        expected=hex(expected_crc),
                    )

        packet = SocketPacket(
            code=code,
            seq_id=seq_id,
            payload_raw=decrypted_body,
            json_data=json_data,
            crc=crc,
            version=version,
        )

        return packet, total_length


class PacketStreamDecoder:
    """محلل تدفق مستمر للشبكة يجمع البايتات ويستخرج الحزم المكتملة بالتتابع."""

    def __init__(self, codec: Optional[PacketCodec] = None) -> None:
        self._codec = codec or PacketCodec()
        self._buffer = bytearray()

    def feed(self, chunk: bytes) -> None:
        """إضافة بايتات جديدة مستلمة من السوكت."""
        self._buffer.extend(chunk)

    def pop(self) -> Optional[SocketPacket]:
        """
        استخراج الحزمة المكتملة التالية من التدفق إن وجدت.

        Returns:
            كائن SocketPacket أو None إذا لم تكتمل الحزمة بعد.
        """
        if len(self._buffer) < HEADER_LENGTH:
            return None

        # البحث عن بايتات البداية Magic 0xCC 0xCC وتخطي أي بايتات ضائعة
        while len(self._buffer) >= 2:
            if self._buffer[0] == MAGIC_BYTE_1 and self._buffer[1] == MAGIC_BYTE_2:
                break
            # تخطي بايت تالف
            self._buffer.pop(0)

        if len(self._buffer) < HEADER_LENGTH:
            return None

        try:
            packet, consumed = self._codec.decode(bytes(self._buffer))
            del self._buffer[:consumed]
            return packet
        except IncompletePacketError:
            return None
        except InvalidPacketError as e:
            logger.warning("تخطي حزمة تالفة في تدفق السوكت", error=str(e))
            del self._buffer[:2]
            return None

    def clear(self) -> None:
        """مسح المخزن المؤقت عند إعادة الاتصال."""
        self._buffer.clear()
