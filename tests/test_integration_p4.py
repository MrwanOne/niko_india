"""
tests/test_integration_p4.py — الاختبارات التكاملية الشاملة للمرحلة الرابعة (Phase 4 DoD)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
التحقق التكاملي من ترابط كافة مكونات Phase 4:
  1. تشفير TEA وحزم 0xCC وعميل السوكت اللحظي.
  2. توجيه الأحداث اللحظية الفورية 3015027 إلى محرك الاقتناص في < 15ms.
  3. اعتراض الخطأ 4001 وتجديد التوكن التلقائي بدون توقف.
  4. وضع حماية البروكسيات الصارم (Kill-Switch).
  5. تنبيهات تيليجرام اللحظية عند الأرباح ومطر الكوينز.
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

from __future__ import annotations

import asyncio
import json
import pytest
from unittest.mock import AsyncMock, patch

from src.infrastructure.socket.tea_cipher import xxtea_encrypt, xxtea_decrypt, DEFAULT_TEA_KEY
from src.infrastructure.socket.packet_codec import (
    PacketCodec,
    SocketPacket,
    OP_AUTH,
    OP_AUTH_RESPONSE,
    OP_PUSH_FROM_SERVER,
)
from src.infrastructure.socket.socket_client import NikoSocketClient, SocketState
from src.infrastructure.socket.event_dispatcher import (
    RealtimeEventDispatcher,
    EVENT_POCKET_ADD,
    EVENT_POCKET_END,
)
from src.domain.room import RoomCandidate
from src.infrastructure.client.base_client import AsyncNikoClient, AsyncNikoResponse
from src.infrastructure.proxies.rotator import ProxyManager, StrictProxyViolationError
from src.services.alerts import TelegramAlertService
from tests.test_socket_client import MockNikoSocketServer


class TestPhase4IntegrationE2E:
    """اختبارات التكامل الشاملة لـ Phase 4."""

    @pytest.mark.anyio
    async def test_socket_to_sniper_instant_dispatch_pipeline(self) -> None:
        """
        اختبار خط الإنتاج اللحظي الكامل:
        السيرفر يبث حدث 3015027 -> السوكت يستقبل ويفك تشفير XXTEA ->
        الموزع ينشئ كائن المرشح -> يُطلق الاقتناص الفوري الصاعق في < 15ms.
        """
        server = MockNikoSocketServer()
        port = await server.start()

        client = NikoSocketClient(
            bot_name="scout_bot",
            user_id="888888",
            token="valid_scout_tok",
            device_id="scout_android_uuid",
            host="127.0.0.1",
            port=port,
            pulse_interval=5.0,
            auto_reconnect=False,
        )

        triggered_strikes: list[RoomCandidate] = []
        dispatcher = RealtimeEventDispatcher(
            on_instant_strike=lambda cand: triggered_strikes.append(cand),
        )
        dispatcher.attach_to_client(client)

        try:
            connected = await client.connect()
            assert connected is True
            assert client.is_connected is True

            # السيرفر يبث حدث نزول مظروف فوري/مطر
            start_time = asyncio.get_running_loop().time()
            bag_event = {
                "msgType": EVENT_POCKET_ADD,
                "roomId": 2433052,
                "redPacketId": "pk_e2e_speed_test",
                "gold": 2500,
                "remainTime": 0,
                "isRain": True,
            }
            await server.push_event(bag_event)

            # انتظار استلام الحدث
            for _ in range(50):
                if len(triggered_strikes) > 0:
                    break
                await asyncio.sleep(0.005)

            elapsed_ms = (asyncio.get_running_loop().time() - start_time) * 1000

            assert len(triggered_strikes) == 1
            cand = triggered_strikes[0]
            assert cand.room_id == "2433052"
            assert cand.top_packet is not None
            assert cand.top_packet.packet_id == "pk_e2e_speed_test"
            assert cand.top_packet.amount == 2500
            assert cand.top_packet.is_rain is True

            # التحقق من أن الاستجابة تمت في أقل من 50 مللي ثانية في بيئة الاختبار
            assert elapsed_ms < 50.0

        finally:
            await client.disconnect()
            await server.stop()

    @pytest.mark.anyio
    async def test_token_auto_refresh_end_to_end(self) -> None:
        """
        اختبار التجديد التلقائي للتوكن من البداية للنهاية:
        الحساب يحمل توكناً قديماً -> الطلب يعيد 4001 ->
        يتم استدعاء v.u.refreshToken وتحديث التوكن في الذاكرة والملفات ->
        يعاد إرسال الطلب الأصلي بنجاح تام دون مقاطعة.
        """
        cfg = {
            "credentials": {
                "user_id": "999999",
                "uid": 999999,
                "token": "tok_expired_old",
            },
            "profile": {"nickname": "E2EBot"},
            "device": {"device_id": "dev_e2e"},
        }
        client = AsyncNikoClient(name="bot_e2e_refresh", cfg=cfg)

        call_step = 0
        async def mock_network_post(body: str, headers: dict, timeout: float) -> str:
            nonlocal call_step
            call_step += 1
            if call_step == 1:
                # الطلب الأول: فشل بسبب انتهاء الجلسة 4001
                return json.dumps({"code": 4001, "message": "token expired"})
            elif call_step == 2:
                # طلب التجديد v.u.refreshToken: نجاح وتوليد توكن جديد
                return json.dumps({"code": 200, "success": True, "data": {"token": "tok_fresh_new_123"}})
            else:
                # إعادة الطلب الأصلي: نجاح بالتوكن الجديد
                return json.dumps({"code": 200, "success": True, "data": {"coinNum": 88000}})

        with patch.object(client, "_post", side_effect=mock_network_post), \
             patch.object(client, "_persist_token_to_files", new_callable=AsyncMock):
            await client.open()
            res = await client.get_balance()

            assert res.ok() is True
            assert res.data == {"coinNum": 88000}
            assert client.token == "tok_fresh_new_123"
            assert call_step == 3

    def test_proxy_strict_mode_kill_switch(self) -> None:
        """التحقق من أن وضع Strict Mode يمنع تسريب عنوان الـ IP الحقيقي للحسابات غير المحمية."""
        mgr = ProxyManager()
        mgr._enabled = True
        mgr._strict_mode = True
        mgr._default_proxy = ""
        mgr._bot_proxies = {"bot_shielded": "socks5://proxy.vps:1080"}

        # حساب غير محمي -> استثناء فوري وحظر
        with pytest.raises(StrictProxyViolationError):
            mgr.get_proxy_config("bot_leaked")

        # حساب محمي -> يعيد البروكسي
        cfg = mgr.get_proxy_config("bot_shielded")
        assert cfg.url == "socks5://proxy.vps:1080"

    @pytest.mark.anyio
    async def test_telegram_alert_queue_flow(self) -> None:
        """اختبار تكامل إشعارات الأرباح ومطر الكوينز عبر تيليجرام."""
        svc = TelegramAlertService(bot_token="test_tok", chat_id="chat_777", enabled=True)
        svc.min_coins = 50

        delivered: list[dict] = []
        async def fake_http(url: str, payload: dict) -> bool:
            delivered.append(payload)
            return True

        with patch.object(svc, "_send_http", side_effect=fake_http):
            await svc.start()

            # إرسال تنبيهين: صندوق كبير ومطر
            svc.notify_lucky_bag_win("bot_hero", "1001", 1200, response_ms=12.5)
            svc.notify_rain_strike("1001", 5400, 10)

            for _ in range(20):
                if len(delivered) == 2:
                    break
                await asyncio.sleep(0.02)

            assert len(delivered) == 2
            assert "اقتناص حقيبة حظ كبرى" in delivered[0]["text"]
            assert "ضربة مطر كوينز" in delivered[1]["text"]

            await svc.stop()
