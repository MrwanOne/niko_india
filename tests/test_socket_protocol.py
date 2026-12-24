"""
tests/test_socket_protocol.py — اختبارات إطار حزم بروتوكول السوكت
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
التحقق من صحة تشفير وتجميع وفك وتدفق حزم السوكت الثنائية لنظام Niko Party.
"""

from __future__ import annotations

import json
import pytest

from src.infrastructure.socket.packet_codec import (
    PacketCodec,
    PacketStreamDecoder,
    SocketPacket,
    IncompletePacketError,
    InvalidPacketError,
    OP_AUTH,
    OP_AUTH_RESPONSE,
    OP_PULSE,
    OP_PULSE_RESPONSE,
    OP_PUSH_FROM_SERVER,
    HEADER_LENGTH,
    TAIL_LENGTH,
    MAGIC_BYTE_1,
    MAGIC_BYTE_2,
)


class TestPacketCodec:
    """اختبارات ترميز وفك إطارات الحزم الثنائية."""

    def setup_method(self) -> None:
        self.codec = PacketCodec()

    def test_encode_decode_auth_packet(self) -> None:
        """اختبار حزمة المصادقة (Code 1) — نص صريح بدون تشفير TEA."""
        auth_payload = {
            "token": "test_token_12345",
            "userId": "721151018276",
            "appId": "7c23cbdd-ed9c-4c57-903c-0c5ac87d6277",
            "deviceId": "android_dev_999",
        }
        encoded = self.codec.encode(OP_AUTH, auth_payload, seq_id=1)

        # التحقق من بايتات البداية
        assert encoded[0] == MAGIC_BYTE_1
        assert encoded[1] == MAGIC_BYTE_2

        # التحقق من أن الطول الكلي = 15 + طول الحمولة + 2
        payload_bytes = json.dumps(auth_payload, separators=(",", ":")).encode("utf-8")
        assert len(encoded) == HEADER_LENGTH + len(payload_bytes) + TAIL_LENGTH

        # فك الحزمة
        packet, consumed = self.codec.decode(encoded)
        assert consumed == len(encoded)
        assert packet.code == OP_AUTH
        assert packet.seq_id == 1
        assert packet.json_data == auth_payload

    def test_encode_decode_pulse_packet(self) -> None:
        """اختبار حزمة نبض القلب الدوري (Pulse Code 2) وفك تشفيرها."""
        pulse_data = {"timestamp": 1731600000}
        encoded = self.codec.encode(OP_PULSE, pulse_data, seq_id=42)

        packet, consumed = self.codec.decode(encoded)
        assert consumed == len(encoded)
        assert packet.code == OP_PULSE
        assert packet.seq_id == 42
        assert packet.json_data == pulse_data

    def test_encode_decode_push_event(self) -> None:
        """اختبار حزمة بث حدث السيرفر (Push Code 2457) مثل نزول صندوق الحظ."""
        push_event = {
            "msgType": 3015027,
            "roomId": 2433052,
            "redPacketId": "pk_fortune_888",
            "gold": 1000,
            "remainTime": 30,
        }
        encoded = self.codec.encode(OP_PUSH_FROM_SERVER, push_event, seq_id=100)

        packet, consumed = self.codec.decode(encoded)
        assert consumed == len(encoded)
        assert packet.code == OP_PUSH_FROM_SERVER
        assert packet.msg_type == 3015027
        assert packet.json_data == push_event

    def test_incomplete_packet_raises_error(self) -> None:
        """اختبار رمي استثناء IncompletePacketError عند استلام حزمة مجزأة."""
        payload = {"test": "data"}
        encoded = self.codec.encode(OP_PULSE, payload)

        # محاولة فك نصف الحزمة فقط
        with pytest.raises(IncompletePacketError) as exc_info:
            self.codec.decode(encoded[:10])
        assert exc_info.value.needed >= 15

        with pytest.raises(IncompletePacketError) as exc_info:
            self.codec.decode(encoded[:len(encoded) - 2])
        assert exc_info.value.needed == len(encoded)

    def test_corrupted_magic_raises_error(self) -> None:
        """اختبار رمي استثناء InvalidPacketError عند وجود بايتات بداية غير متطابقة."""
        corrupted = b"\xAA\xBB" + b"\x00" * 20
        with pytest.raises(InvalidPacketError):
            self.codec.decode(corrupted)

    def test_crc_verification(self) -> None:
        """اختبار التحقق من صحة CRC16."""
        encoded = self.codec.encode(OP_PULSE, {"ping": 1})
        packet, _ = self.codec.decode(encoded, verify_crc=True)
        assert packet.crc > 0

    def test_crc_table_matches_decompiled_reference(self) -> None:
        """اختبار انحدار: جدول CRC يجب أن يطابق جدول CRC16Util.smali حرفياً."""
        from src.infrastructure.socket.packet_codec import _CRC16_TABLE, calculate_crc16

        # القيم الأولى المستخرجة من fill-array-data في CRC16Util.smali
        assert _CRC16_TABLE[1:6] == [0x1189, 0x2312, 0x329B, 0x4624, 0x57AD]
        assert len(_CRC16_TABLE) == 256
        # الخوارزمية: LSB-first مع init 0xFFFF ومتممة نهائية (توافق CRC16/X-25)
        assert calculate_crc16(b"123456789") == 0x906E

    def test_decode_real_server_frame_without_crc_tail(self) -> None:
        """اختبار انحدار: إطار الخادم الوارد بلا ذيل CRC (Length = ترويسة + حمولة).

        الإطار الحقيقي ملتقط مباشرة من s.nikomeet.com:8888 كرد مصادقة
        (رمز 32769 = OP_AUTH_RESPONSE) ويتضمن نص JSON صريحاً بلا تشفير.
        """
        raw = bytes.fromhex(
            "cccc00000052"   # Magic + Length = 82 (15 + 67، بلا ذيل CRC)
            "018001"         # Version + Code 32769 (رد المصادقة)
            "000100000000"   # SeqId 1 + حشو 4 بايت
            "7b22636f6465223a322c22656e63727970744b6579223a2242313736443930374546453833373334222c226572724d7367223a22746f6b656e20696e76616c6964227d"
        )
        packet, consumed = self.codec.decode(raw)
        assert consumed == len(raw) == 82
        assert packet.code == OP_AUTH_RESPONSE
        assert packet.json_data == {
            "code": 2,
            "encryptKey": "B176D907EFE83734",
            "errMsg": "token invalid",
        }


class TestPacketStreamDecoder:
    """اختبارات محلل التدفق المستمر ومقاومة تجزئة حزم TCP."""

    def test_stream_single_packet(self) -> None:
        stream = PacketStreamDecoder()
        codec = PacketCodec()
        encoded = codec.encode(OP_PULSE, {"heartbeat": True}, seq_id=1)

        stream.feed(encoded)
        packet = stream.pop()
        assert packet is not None
        assert packet.code == OP_PULSE
        assert packet.json_data == {"heartbeat": True}

        # لا توجد حزم متبقية
        assert stream.pop() is None

    def test_stream_fragmented_delivery(self) -> None:
        """اختبار تسليم حزمة مقسمة على عدة أجزاء عبر مقبس TCP."""
        stream = PacketStreamDecoder()
        codec = PacketCodec()
        encoded = codec.encode(OP_AUTH, {"user": "bot1"}, seq_id=5)

        # تقسيم الحزمة إلى 3 أجزاء
        part1 = encoded[:5]
        part2 = encoded[5:15]
        part3 = encoded[15:]

        stream.feed(part1)
        assert stream.pop() is None  # لم تكتمل بعد

        stream.feed(part2)
        assert stream.pop() is None  # لم تكتمل بعد

        stream.feed(part3)
        packet = stream.pop()  # اكتملت الآن!
        assert packet is not None
        assert packet.code == OP_AUTH
        assert packet.json_data == {"user": "bot1"}

    def test_stream_multiple_packets_in_one_chunk(self) -> None:
        """اختبار استلام حزمتين معاً في دفعة واحدة من TCP."""
        stream = PacketStreamDecoder()
        codec = PacketCodec()
        pkt1 = codec.encode(OP_PULSE, {"id": 1}, seq_id=1)
        pkt2 = codec.encode(OP_PULSE, {"id": 2}, seq_id=2)

        stream.feed(pkt1 + pkt2)

        res1 = stream.pop()
        assert res1 is not None and res1.json_data == {"id": 1}

        res2 = stream.pop()
        assert res2 is not None and res2.json_data == {"id": 2}

        assert stream.pop() is None

    def test_stream_skips_leading_garbage_bytes(self) -> None:
        """اختبار قدرة المحلل على تجاوز بايتات تالفة أو ضوضاء شبكة في البداية."""
        stream = PacketStreamDecoder()
        codec = PacketCodec()
        encoded = codec.encode(OP_PULSE, {"ok": True})
        garbage = b"\x01\x02\x03\x04\xFF\xFE"

        stream.feed(garbage + encoded)
        packet = stream.pop()
        assert packet is not None
        assert packet.json_data == {"ok": True}
