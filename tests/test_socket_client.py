"""
tests/test_socket_client.py — اختبارات عميل السوكت الثنائي اللحظي
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
اختبار دورة حياة اتصال NikoSocketClient والمصادقة والنبض وتلقي الأحداث
باستخدام خادم اختبار TCP محلي غير متزامن (Mock Socket Server).
"""

from __future__ import annotations

import asyncio
import json
import pytest
from typing import Any

from src.infrastructure.socket.packet_codec import (
    PacketCodec,
    PacketStreamDecoder,
    OP_AUTH,
    OP_AUTH_RESPONSE,
    OP_PULSE,
    OP_PULSE_RESPONSE,
    OP_PUSH_FROM_SERVER,
    OP_PUSH_RESPONSE,
)
from src.infrastructure.socket.socket_client import (
    NikoSocketClient,
    SocketState,
)


class MockNikoSocketServer:
    """خادم TCP محاكي لبروتوكول Niko Party لاختبار العميل محلياً."""

    def __init__(self, host: str = "127.0.0.1", port: int = 0) -> None:
        self.host = host
        self.port = port
        self.server: Optional[asyncio.Server] = None
        self.codec = PacketCodec()
        self.received_packets: list[Any] = []
        self.active_writer: Optional[asyncio.StreamWriter] = None
        self._auth_success: bool = True

    async def start(self) -> int:
        self.server = await asyncio.start_server(self._handle_client, self.host, self.port)
        sockets = self.server.sockets
        assert sockets is not None and len(sockets) > 0
        self.port = sockets[0].getsockname()[1]
        return self.port

    async def _handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        self.active_writer = writer
        stream = PacketStreamDecoder(self.codec)

        try:
            while True:
                data = await reader.read(1024)
                if not data:
                    break
                stream.feed(data)
                while True:
                    pkt = stream.pop()
                    if pkt is None:
                        break
                    self.received_packets.append(pkt)

                    # معالجة طلب المصادقة Code 1
                    if pkt.code == OP_AUTH:
                        resp_data = {"code": 0 if self._auth_success else 4001, "msg": "ok"}
                        resp_frame = self.codec.encode(OP_AUTH_RESPONSE, resp_data, seq_id=pkt.seq_id)
                        writer.write(resp_frame)
                        await writer.drain()

                    # معالجة طلب نبض القلب Code 2
                    elif pkt.code == OP_PULSE:
                        resp_data = {"code": 0, "msg": "pong"}
                        resp_frame = self.codec.encode(OP_PULSE_RESPONSE, resp_data, seq_id=pkt.seq_id)
                        writer.write(resp_frame)
                        await writer.drain()

        except Exception:
            pass
        finally:
            self.active_writer = None
            # إغلاق جانب الخادم إلزامياً — بايثون 3.12+ يجعل Server.wait_closed()
            # ينتظر إغلاق كل الترانسبورتات وإلا يعلق الاختبار للأبد
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass

    async def push_event(self, event_data: dict[str, Any]) -> None:
        """بث حدث لحظي من السيرفر إلى العميل المتصل."""
        if self.active_writer:
            frame = self.codec.encode(OP_PUSH_FROM_SERVER, event_data, seq_id=999)
            self.active_writer.write(frame)
            await self.active_writer.drain()

    async def stop(self) -> None:
        if self.server:
            self.server.close()
            await self.server.wait_closed()


class TestNikoSocketClient:
    """اختبارات عميل NikoSocketClient مع الخادم المحلي."""

    @pytest.mark.anyio
    async def test_connect_and_authenticate(self) -> None:
        """اختبار تأسيس الاتصال والمصادقة الناجحة."""
        server = MockNikoSocketServer()
        port = await server.start()

        client = NikoSocketClient(
            bot_name="bot_test_socket",
            user_id="12345678",
            token="test_jwt_token",
            device_id="test_device_uuid",
            host="127.0.0.1",
            port=port,
            pulse_interval=1.0,
            auto_reconnect=False,
        )

        try:
            connected = await client.connect()
            assert connected is True
            assert client.is_connected is True
            assert client.state == SocketState.CONNECTED

            # التحقق من أن السيرفر استلم حزمة المصادقة
            assert len(server.received_packets) >= 1
            auth_pkt = server.received_packets[0]
            assert auth_pkt.code == OP_AUTH
            assert auth_pkt.json_data["userId"] == "12345678"
            assert auth_pkt.json_data["token"] == "test_jwt_token"

        finally:
            await client.disconnect()
            await server.stop()

    @pytest.mark.anyio
    async def test_pulse_heartbeat(self) -> None:
        """اختبار إرسال نبضات القلب الدورية وتحديث حالة النبض."""
        server = MockNikoSocketServer()
        port = await server.start()

        client = NikoSocketClient(
            bot_name="bot_pulse",
            user_id="1111",
            token="tok",
            device_id="dev",
            host="127.0.0.1",
            port=port,
            pulse_interval=0.2,  # نبضة سريعة للاختبار
            auto_reconnect=False,
        )

        try:
            await client.connect()
            # انتظار دورتين للنبض
            await asyncio.sleep(0.55)

            # يجب أن يكون السيرفر قد استلم حزمة Auth وحزم Pulse
            pulse_packets = [p for p in server.received_packets if p.code == OP_PULSE]
            assert len(pulse_packets) >= 2

        finally:
            await client.disconnect()
            await server.stop()

    @pytest.mark.anyio
    async def test_receive_push_events(self) -> None:
        """اختبار استلام أحداث البث المباشر (مثل نزول صندوق 3015027)."""
        server = MockNikoSocketServer()
        port = await server.start()

        client = NikoSocketClient(
            bot_name="bot_listener",
            user_id="2222",
            token="tok",
            device_id="dev",
            host="127.0.0.1",
            port=port,
            pulse_interval=5.0,
            auto_reconnect=False,
        )

        received_events: list[Any] = []
        lucky_bag_events: list[Any] = []

        # تسجيل معالج مخصص لحدث نزول الصناديق 3015027
        client.on(3015027, lambda pkt: lucky_bag_events.append(pkt.json_data))
        # تسجيل معالج عام
        client.on_any(lambda pkt: received_events.append(pkt))

        try:
            await client.connect()

            # محاكاة قيام السيرفر ببث حدث نزول صندوق في الغرفة 2433052
            bag_event = {
                "msgType": 3015027,
                "roomId": 2433052,
                "redPacketId": "pk_realtime_instant",
                "gold": 500,
                "remainTime": 0,
            }
            await server.push_event(bag_event)
            await asyncio.sleep(0.1)

            # التحقق من وصول الحدث للمعالج المخصص والمعالج العام
            assert len(lucky_bag_events) == 1
            assert lucky_bag_events[0]["redPacketId"] == "pk_realtime_instant"
            assert len(received_events) == 1

        finally:
            await client.disconnect()
            await server.stop()

    @pytest.mark.anyio
    async def test_failed_auth_rejection(self) -> None:
        """اختبار رفض المصادقة من السيرفر وتغيير حالة العميل."""
        server = MockNikoSocketServer()
        server._auth_success = False  # رفض المصادقة
        port = await server.start()

        client = NikoSocketClient(
            bot_name="bot_rejected",
            user_id="9999",
            token="bad_token",
            device_id="dev",
            host="127.0.0.1",
            port=port,
            pulse_interval=5.0,
            auto_reconnect=False,
        )

        try:
            connected = await client.connect()
            assert connected is False
            assert client.is_connected is False

        finally:
            await client.disconnect()
            await server.stop()
