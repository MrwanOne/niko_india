"""
src/infrastructure/socket/socket_client.py — عميل السوكت الثنائي اللحظي لـ Niko Party
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
عميل TCP Socket غير متزامن يتعامل مع بروتوكول 0xCC وخوارزمية XXTEA.
يدير دورة حياة الاتصال، المصادقة اللحظية، نبضات القلب (Heartbeat)،
واستقبال أحداث البث المباشر (Lucky Bags, Coin Rain, Room Events) بزمن استجابة < 15ms.

المسؤول في كود أندرويد: NikoSocketClientManager.java و LavSocket.java.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

from __future__ import annotations

import asyncio
import enum
import json
import random
import time
from typing import Any, Callable, Coroutine, Optional, Union

from config.settings import get
from src.infrastructure.socket.packet_codec import (
    PacketCodec,
    PacketStreamDecoder,
    SocketPacket,
    OP_AUTH,
    OP_AUTH_RESPONSE,
    OP_PULSE,
    OP_PULSE_RESPONSE,
    OP_PUSH_FROM_SERVER,
    OP_PUSH_RESPONSE,
)
from src.utils.logger import logger


class SocketState(enum.Enum):
    """حالات اتصال السوكت."""
    DISCONNECTED = "DISCONNECTED"
    CONNECTING = "CONNECTING"
    AUTHENTICATING = "AUTHENTICATING"
    CONNECTED = "CONNECTED"
    RECONNECTING = "RECONNECTING"
    CLOSED = "CLOSED"


# نوع معالج الأحداث
EventHandler = Callable[[SocketPacket], Union[None, Coroutine[Any, Any, None]]]


class NikoSocketClient:
    """
    عميل اتصال السوكت الثنائي اللحظي لنظام Niko Party.
    """

    def __init__(
        self,
        bot_name: str,
        user_id: str,
        token: str,
        device_id: str,
        app_id: Optional[str] = None,
        host: Optional[str] = None,
        port: Optional[int] = None,
        pulse_interval: Optional[float] = None,
        auto_reconnect: bool = True,
    ) -> None:
        self.bot_name = bot_name
        self.user_id = str(user_id)
        self.token = str(token)
        self.device_id = str(device_id)
        self.app_id = app_id or get("crypto.in_app_id_pro", "d11e50d1-a444-4d10-a215-e7e7bb25fda1")

        # إعدادات الشبكة
        self.host = host or get("socket.host", "s.nikoparty.com")
        self.port = int(port or get("socket.port", 8888))
        self.pulse_interval = float(pulse_interval or get("socket.pulse_interval_s", 20.0))
        self.auto_reconnect = auto_reconnect
        self.auth_timeout = float(get("socket.auth_timeout_s", 8.0))

        # التشفير والمحلل
        self._codec = PacketCodec()
        self._decoder = PacketStreamDecoder(self._codec)

        # إدارة الاتصال والحالة
        self.state: SocketState = SocketState.DISCONNECTED
        self._reader: Optional[asyncio.StreamReader] = None
        self._writer: Optional[asyncio.StreamWriter] = None
        self._seq_id: int = 0
        self._session_encrypt_key: Optional[str] = None
        self._auth_future: Optional[asyncio.Future[bool]] = None
        self._last_pulse_time: float = 0.0
        self._last_pulse_ack: float = 0.0

        # المهام الخلفية
        self._rx_task: Optional[asyncio.Task[None]] = None
        self._pulse_task: Optional[asyncio.Task[None]] = None
        self._reconnect_task: Optional[asyncio.Task[None]] = None
        self._closed: bool = False

        # معالجات الأحداث: {msg_type: [handler, ...]} و معالجات عامة لجميع الأحداث
        self._event_handlers: dict[int, list[EventHandler]] = {}
        self._wildcard_handlers: list[EventHandler] = []

    def on(self, msg_type: int, handler: EventHandler) -> None:
        """تسجيل معالج لحدث معين (مثل 3015027 لنزول الصندوق)."""
        if msg_type not in self._event_handlers:
            self._event_handlers[msg_type] = []
        self._event_handlers[msg_type].append(handler)

    def on_any(self, handler: EventHandler) -> None:
        """تسجيل معالج عام يستقبل كافة أحداث البث PUSH_FROM_SERVER."""
        self._wildcard_handlers.append(handler)

    @property
    def is_connected(self) -> bool:
        """هل العميل متصل ومصادق بنجاح."""
        return self.state == SocketState.CONNECTED and self._writer is not None

    async def connect(self) -> bool:
        """
        تأسيس اتصال السوكت وإجراء المصادقة (Auth Handshake).

        Returns:
            True إذا تمت المصادقة بنجاح، و False إذا فشلت.
        """
        if self._closed:
            return False

        self.state = SocketState.CONNECTING
        logger.info(
            f"NikoSocketClient [{self.bot_name}]: جاري الاتصال بـ {self.host}:{self.port}..."
        )

        try:
            self._reader, self._writer = await asyncio.wait_for(
                asyncio.open_connection(self.host, self.port),
                timeout=10.0,
            )
            self._decoder.clear()
            # إعادة المفتاح الافتراضي قبل المصادقة (مفتاح الجلسة القديم لم يعد صالحاً)
            self._codec.tea_key = self._codec.__class__().tea_key
            self.state = SocketState.AUTHENTICATING

            # تشغيل مهمة القراءة في الخلفية للاستماع إلى الردود
            if self._rx_task and not self._rx_task.done():
                self._rx_task.cancel()
            self._rx_task = asyncio.create_task(self._read_loop(), name=f"socket-rx-{self.bot_name}")

            # إرسال حزمة المصادقة (Code 1)
            auth_ok = await self._authenticate()
            if auth_ok:
                self.state = SocketState.CONNECTED
                self._last_pulse_ack = time.time()
                # تشغيل مهمة نبض القلب الدورية
                if self._pulse_task and not self._pulse_task.done():
                    self._pulse_task.cancel()
                self._pulse_task = asyncio.create_task(self._pulse_loop(), name=f"socket-pulse-{self.bot_name}")
                logger.info(f"NikoSocketClient [{self.bot_name}]: تم الاتصال والمصادقة بنجاح ⚡")
                return True
            else:
                logger.warning(f"NikoSocketClient [{self.bot_name}]: فشلت المصادقة مع خادم السوكت")
                await self._disconnect_internal()
                return False

        except Exception as e:
            logger.warning(
                f"NikoSocketClient [{self.bot_name}]: تعذر الاتصال بـ {self.host}:{self.port}",
                error=str(e),
            )
            await self._disconnect_internal()
            if self.auto_reconnect and not self._closed:
                self._schedule_reconnect()
            return False

    async def _authenticate(self) -> bool:
        """إرسال حزمة المصادقة وانتظار الرد OP_AUTH_RESPONSE."""
        loop = asyncio.get_running_loop()
        self._auth_future = loop.create_future()

        auth_payload = {
            "appId": self.app_id,
            "userId": self.user_id,
            "token": self.token,
            "appKey": get("crypto.app_key", "12001401"),
        }

        await self._send_packet(OP_AUTH, auth_payload)

        try:
            res = await asyncio.wait_for(self._auth_future, timeout=self.auth_timeout)
            return res
        except asyncio.TimeoutError:
            logger.warning(f"NikoSocketClient [{self.bot_name}]: انتهت مهلة رد المصادقة")
            return False
        finally:
            self._auth_future = None

    async def _send_packet(
        self,
        code: int,
        payload: Union[bytes, str, dict[str, Any]],
        encrypt: Optional[bool] = None,
    ) -> bool:
        """تجميع وإرسال حزمة عبر مقبس TCP."""
        if not self._writer or self._writer.is_closing():
            return False

        try:
            self._seq_id = (self._seq_id + 1) & 0xFFFF
            frame = self._codec.encode(code, payload, seq_id=self._seq_id, encrypt=encrypt)
            self._writer.write(frame)
            await self._writer.drain()
            return True
        except Exception as e:
            logger.debug(f"NikoSocketClient [{self.bot_name}]: خطأ أثناء إرسال الحزمة", error=str(e))
            return False

    async def _read_loop(self) -> None:
        """حلقة استقبال البايتات وفك حزم السوكت المستمرة."""
        assert self._reader is not None

        try:
            while not self._closed and self.state != SocketState.CLOSED:
                data = await self._reader.read(4096)
                if not data:
                    logger.info(f"NikoSocketClient [{self.bot_name}]: انقطع اتصال السيرفر (EOF)")
                    break

                self._decoder.feed(data)

                # استخراج كافة الحزم المكتملة المتوفرة في المخزن
                while True:
                    packet = self._decoder.pop()
                    if packet is None:
                        break
                    await self._handle_packet(packet)

        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.debug(f"NikoSocketClient [{self.bot_name}]: استثناء في حلقة القراءة", error=str(e))
        finally:
            if not self._closed:
                await self._disconnect_internal()
                if self.auto_reconnect:
                    self._schedule_reconnect()

    async def _handle_packet(self, packet: SocketPacket) -> None:
        """معالجة وتوزيع الحزمة المستلمة بناءً على كود العملية."""
        # 1. رد المصادقة (OP_AUTH_RESPONSE: 32769) — يصل بنص صريح
        if packet.code == OP_AUTH_RESPONSE:
            is_ok = True
            if packet.json_data and isinstance(packet.json_data, dict):
                auth_code = packet.json_data.get("code", 0)
                is_ok = (auth_code == 0)
                # عند النجاح يرسل السيرفر مفتاح جلسة يستبدل مفتاح TEA الافتراضي
                # لكل الرسائل اللاحقة (نبض، بث، تأكيد) — مطابق لـ AbsMessage.setsEncryKey
                encrypt_key = packet.json_data.get("encryptKey")
                if is_ok and encrypt_key:
                    self._session_encrypt_key = str(encrypt_key)
                    self._codec.tea_key = self._session_encrypt_key
                elif not is_ok:
                    logger.warning(
                        f"NikoSocketClient [{self.bot_name}]: رفض السيرفر المصادقة",
                        auth_code=auth_code,
                        err_msg=packet.json_data.get("errMsg"),
                    )
            if self._auth_future and not self._auth_future.done():
                self._auth_future.set_result(is_ok)
            return

        # 2. رد نبض القلب (OP_PULSE_RESPONSE: 32770)
        if packet.code == OP_PULSE_RESPONSE:
            self._last_pulse_ack = time.time()
            return

        # 3. أحداث البث من السيرفر (OP_PUSH_FROM_SERVER: 2457)
        if packet.code == OP_PUSH_FROM_SERVER:
            # إرسال تأكيد استلام البث OP_PUSH_RESPONSE (35225) — الصيغة الرسمية {"msgId": ...}
            push_msg_id = ""
            if packet.json_data and isinstance(packet.json_data, dict):
                push_msg_id = str(packet.json_data.get("msgId", ""))
            asyncio.create_task(self._send_packet(OP_PUSH_RESPONSE, {"msgId": push_msg_id}))

            # توزيع الحدث للمعالجات المسجلة
            msg_type = packet.msg_type
            handlers_to_call: list[EventHandler] = []

            if msg_type is not None and msg_type in self._event_handlers:
                handlers_to_call.extend(self._event_handlers[msg_type])
            handlers_to_call.extend(self._wildcard_handlers)

            for handler in handlers_to_call:
                try:
                    res = handler(packet)
                    if asyncio.iscoroutine(res):
                        asyncio.create_task(res)
                except Exception as e:
                    logger.error(
                        f"NikoSocketClient [{self.bot_name}]: خطأ في معالج الحدث {msg_type}",
                        error=str(e),
                    )

    async def _pulse_loop(self) -> None:
        """حلقة نبض القلب الدورية (Pulse / Heartbeat Keep-Alive)."""
        try:
            while self.is_connected:
                await asyncio.sleep(self.pulse_interval)
                now = time.time()

                # التحقق من انقطاع الردود (Timeout بعد غياب 3 نبضات متتالية)
                if now - self._last_pulse_ack > (self.pulse_interval * 3):
                    logger.warning(
                        f"NikoSocketClient [{self.bot_name}]: انقطاع نبض القلب لم يتلق رداً، جاري إعادة الاتصال..."
                    )
                    break

                self._last_pulse_time = now
                # صيغة PluseMessage الرسمية: appId + userId + appKey (+ lat/lng فارغة)
                pulse_data = {
                    "appId": self.app_id,
                    "userId": self.user_id,
                    "appKey": get("crypto.app_key", "12001401"),
                    "lat": "",
                    "lng": "",
                }
                await self._send_packet(OP_PULSE, pulse_data)

        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.debug(f"NikoSocketClient [{self.bot_name}]: خطأ في حلقة النبض", error=str(e))
        finally:
            if self.is_connected and not self._closed:
                await self._disconnect_internal()
                if self.auto_reconnect:
                    self._schedule_reconnect()

    def _schedule_reconnect(self) -> None:
        """جدولة إعادة الاتصال بأسلوب التراجع الأسي (Exponential Backoff)."""
        if self._reconnect_task and not self._reconnect_task.done():
            return

        self.state = SocketState.RECONNECTING
        self._reconnect_task = asyncio.create_task(self._reconnect_worker(), name=f"socket-recon-{self.bot_name}")

    async def _reconnect_worker(self) -> None:
        """مهمة إعادة الاتصال التلقائي."""
        delay = float(get("socket.reconnect_delay_s", 3.0))
        max_delay = float(get("socket.max_reconnect_delay_s", 30.0))

        while not self._closed and not self.is_connected:
            jitter = random.uniform(0.1, 0.5)
            wait_time = min(delay + jitter, max_delay)
            logger.info(
                f"NikoSocketClient [{self.bot_name}]: إعادة الاتصال بعد {wait_time:.1f} ثانية..."
            )
            await asyncio.sleep(wait_time)

            if self._closed:
                break

            success = await self.connect()
            if success:
                logger.info(f"NikoSocketClient [{self.bot_name}]: تمت إعادة الاتصال بنجاح!")
                break

            delay = min(delay * 1.5, max_delay)

    async def _disconnect_internal(self) -> None:
        """إغلاق الموارد الداخلية دون تعليم العميل كـ closed نهائياً."""
        self.state = SocketState.DISCONNECTED
        if self._writer:
            try:
                self._writer.close()
                await self._writer.wait_closed()
            except Exception:
                pass
            self._writer = None
            self._reader = None

        if self._pulse_task and not self._pulse_task.done():
            self._pulse_task.cancel()
            self._pulse_task = None

    async def disconnect(self) -> None:
        """إغلاق العميل بشكل كامل ونهائي."""
        self._closed = True
        self.state = SocketState.CLOSED

        if self._reconnect_task and not self._reconnect_task.done():
            self._reconnect_task.cancel()
        if self._rx_task and not self._rx_task.done():
            self._rx_task.cancel()
        if self._pulse_task and not self._pulse_task.done():
            self._pulse_task.cancel()

        await self._disconnect_internal()
        logger.info(f"NikoSocketClient [{self.bot_name}]: تم إغلاق السوكت بشكل نظيف")

    async def __aenter__(self) -> NikoSocketClient:
        await self.connect()
        return self

    async def __aexit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        await self.disconnect()
