"""
Unit tests for FastAPI Dashboard enhancements:
1. Auto-greeting removal in api_room_enter
2. Realistic human delays in group operations
3. Batch gift sending endpoint (/api/room/send_gift_batch)
4. Account health check endpoint (/api/accounts/health_check)
5. Static files routing configuration
"""
from __future__ import annotations

import unittest
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

from fastapi.testclient import TestClient
from starlette.routing import Mount

from niko_client import NikoResponse
from src.api.main import app
from src.api.routes.bots import _balances_cache, _cache_lock


class TestDashboardEnhancements(unittest.TestCase):
    def setUp(self) -> None:
        self.app = app
        self.client = TestClient(app)

    def test_static_url_path_configured(self) -> None:
        """Verify static folder and URL path are configured properly."""
        mount = next(
            route
            for route in self.app.routes
            if isinstance(route, Mount) and route.path == "/static"
        )
        self.assertEqual(mount.path, "/static")
        self.assertEqual(Path(mount.app.directory).name, "static")

    def test_api_room_enter_no_greeting(self) -> None:
        """Verify that enter_room does not call send_room_message."""
        mock_bot1 = MagicMock()
        mock_bot1.name = "bot1"
        mock_bot1.nickname = "BotOne"
        mock_bot1.enter_room.return_value = NikoResponse(
            {"code": 200, "success": True, "data": {}}
        )
        mock_bot1.notify_enter_room.return_value = NikoResponse(
            {"code": 200, "success": True}
        )

        mock_bot2 = MagicMock()
        mock_bot2.name = "bot2"
        mock_bot2.nickname = "BotTwo"
        mock_bot2.enter_room.return_value = NikoResponse(
            {"code": 200, "success": True, "data": {}}
        )
        mock_bot2.notify_enter_room.return_value = NikoResponse(
            {"code": 200, "success": True}
        )

        with (
            patch(
                "src.api.routes.rooms.load_accounts",
                return_value=[mock_bot1, mock_bot2],
            ),
            patch("src.api.routes.rooms.save_account_session"),
            patch(
                "src.api.routes.rooms.asyncio.sleep",
                new_callable=AsyncMock,
            ) as mock_sleep,
        ):
            resp = self.client.post(
                "/api/room/enter",
                json={
                    "room_id": "1001",
                    "accounts": ["bot1", "bot2"],
                    "send_greeting": True,
                },
            )

        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["success"])
        self.assertEqual(data["success_count"], 2)

        mock_bot1.send_room_message.assert_not_called()
        mock_bot2.send_room_message.assert_not_called()
        mock_bot1.enter_room.assert_called_once()
        mock_bot1.notify_enter_room.assert_called_once()
        mock_bot2.enter_room.assert_called_once()
        mock_bot2.notify_enter_room.assert_called_once()
        mock_sleep.assert_awaited()

    def test_api_room_leave_delays(self) -> None:
        """Verify api_room_leave spaces consecutive leaves."""
        mock_bot1 = MagicMock(name="bot1")
        mock_bot1.name = "bot1"
        mock_bot1.nickname = "Bot1"
        mock_bot2 = MagicMock(name="bot2")
        mock_bot2.name = "bot2"
        mock_bot2.nickname = "Bot2"

        with (
            patch(
                "src.api.routes.rooms.load_accounts",
                return_value=[mock_bot1, mock_bot2],
            ),
            patch("src.api.routes.rooms.save_account_session"),
            patch(
                "src.api.routes.rooms.asyncio.sleep",
                new_callable=AsyncMock,
            ) as mock_sleep,
        ):
            resp = self.client.post(
                "/api/room/leave",
                json={"room_id": "1001", "accounts": ["bot1", "bot2"]},
            )

        self.assertEqual(resp.status_code, 200)
        mock_sleep.assert_awaited()

    def test_api_room_take_mic_delays(self) -> None:
        """Verify api_room_take_mic spaces consecutive requests."""
        mock_bot1 = MagicMock()
        mock_bot1.name = "bot1"
        mock_bot1.nickname = "Bot1"
        mock_bot1.take_mic.return_value = NikoResponse(
            {"code": 200, "success": True}
        )
        mock_bot2 = MagicMock()
        mock_bot2.name = "bot2"
        mock_bot2.nickname = "Bot2"
        mock_bot2.take_mic.return_value = NikoResponse(
            {"code": 200, "success": True}
        )

        with (
            patch(
                "src.api.routes.rooms.load_accounts",
                return_value=[mock_bot1, mock_bot2],
            ),
            patch(
                "src.api.routes.rooms.asyncio.sleep",
                new_callable=AsyncMock,
            ) as mock_sleep,
        ):
            resp = self.client.post(
                "/api/room/take_mic",
                json={
                    "room_id": "1001",
                    "accounts": ["bot1", "bot2"],
                    "seat_no": 1,
                },
            )

        self.assertEqual(resp.status_code, 200)
        mock_sleep.assert_awaited()

    def test_api_room_leave_mic_delays(self) -> None:
        """Verify api_room_leave_mic spaces consecutive requests."""
        mock_bot1 = MagicMock()
        mock_bot1.name = "bot1"
        mock_bot1.nickname = "Bot1"
        mock_bot1.leave_mic.return_value = NikoResponse(
            {"code": 200, "success": True}
        )
        mock_bot2 = MagicMock()
        mock_bot2.name = "bot2"
        mock_bot2.nickname = "Bot2"
        mock_bot2.leave_mic.return_value = NikoResponse(
            {"code": 200, "success": True}
        )

        with (
            patch(
                "src.api.routes.rooms.load_accounts",
                return_value=[mock_bot1, mock_bot2],
            ),
            patch(
                "src.api.routes.rooms.asyncio.sleep",
                new_callable=AsyncMock,
            ) as mock_sleep,
        ):
            resp = self.client.post(
                "/api/room/leave_mic",
                json={
                    "room_id": "1001",
                    "accounts": ["bot1", "bot2"],
                    "seat_no": 1,
                },
            )

        self.assertEqual(resp.status_code, 200)
        mock_sleep.assert_awaited()

    def test_api_room_send_msg_delays(self) -> None:
        """Verify api_room_send_msg spaces consecutive messages."""
        mock_bot1 = MagicMock()
        mock_bot1.name = "bot1"
        mock_bot1.nickname = "Bot1"
        mock_bot1.send_room_message.return_value = NikoResponse(
            {"code": 200, "success": True}
        )
        mock_bot2 = MagicMock()
        mock_bot2.name = "bot2"
        mock_bot2.nickname = "Bot2"
        mock_bot2.send_room_message.return_value = NikoResponse(
            {"code": 200, "success": True}
        )

        with (
            patch(
                "src.api.routes.rooms.load_accounts",
                return_value=[mock_bot1, mock_bot2],
            ),
            patch(
                "src.api.routes.rooms.asyncio.sleep",
                new_callable=AsyncMock,
            ) as mock_sleep,
        ):
            resp = self.client.post(
                "/api/room/send_msg",
                json={
                    "room_id": "1001",
                    "accounts": ["bot1", "bot2"],
                    "content": "مرحبا",
                },
            )

        self.assertEqual(resp.status_code, 200)
        mock_sleep.assert_awaited()

    def test_api_balance_refresh_delays(self) -> None:
        """Verify api_balance_refresh spaces requests when target is 'all'."""
        mock_bot1 = MagicMock()
        mock_bot1.name = "bot1"
        mock_bot1.get_balance.return_value = NikoResponse(
            {
                "code": 200,
                "success": True,
                "data": {"coinNum": 100, "beanNum": 0, "gameCoinNum": 0},
            }
        )
        mock_bot2 = MagicMock()
        mock_bot2.name = "bot2"
        mock_bot2.get_balance.return_value = NikoResponse(
            {
                "code": 200,
                "success": True,
                "data": {"coinNum": 200, "beanNum": 0, "gameCoinNum": 0},
            }
        )

        with (
            patch(
                "src.api.routes.bots.load_accounts",
                return_value=[mock_bot1, mock_bot2],
            ),
            patch(
                "src.api.routes.bots.asyncio.sleep",
                new_callable=AsyncMock,
            ) as mock_sleep,
        ):
            resp = self.client.post("/api/balance/refresh", json={"bot": "all"})

        self.assertEqual(resp.status_code, 200)
        mock_sleep.assert_awaited()

    def test_api_room_send_gift_batch(self) -> None:
        """Verify batch gift sending, cache update, and results structure."""
        mock_client = MagicMock()
        mock_client.name = "bot1"
        mock_client.nickname = "BotOne"
        mock_client.send_gift.return_value = NikoResponse(
            {"code": 200, "success": True}
        )

        with _cache_lock:
            previous = _balances_cache.get("bot1")
            _balances_cache["bot1"] = {
                "coins": 500,
                "beans": 0,
                "game_coins": 0,
            }

        orders = [
            {
                "bot": "bot1",
                "goods_id": "1",
                "goods_name": "وردة",
                "goods_num": 2,
                "price": 10,
                "send_type": 2,
                "target_user_id": "u123",
                "target_app_id": "ar_niko",
                "target_name": "TargetUser",
                "receive_uids": [],
            },
            {
                "bot": "bot1",
                "goods_id": "2",
                "goods_name": "خاتم",
                "goods_num": 1,
                "price": 50,
                "send_type": 2,
                "target_user_id": "u123",
                "target_app_id": "ar_niko",
                "target_name": "TargetUser",
                "receive_uids": [],
            },
        ]

        try:
            with (
                patch(
                    "src.api.routes.rooms.get_default_sender_client",
                    return_value=mock_client,
                ),
                patch(
                    "src.api.routes.rooms.asyncio.sleep",
                    new_callable=AsyncMock,
                ) as mock_sleep,
            ):
                resp = self.client.post(
                    "/api/room/send_gift_batch",
                    json={
                        "room_id": "9999",
                        "orders": orders,
                        "delay_min": 1.0,
                        "delay_max": 2.0,
                    },
                )

            self.assertEqual(resp.status_code, 200)
            data = resp.json()
            self.assertTrue(data["success"])
            self.assertEqual(data["total"], 2)
            self.assertEqual(data["success_count"], 2)
            self.assertEqual(data["fail_count"], 0)
            self.assertEqual(len(data["results"]), 2)
            self.assertEqual(data["results"][0]["bot"], "bot1")

            with _cache_lock:
                self.assertEqual(_balances_cache["bot1"]["coins"], 430)

            mock_sleep.assert_awaited()
        finally:
            with _cache_lock:
                if previous is None:
                    _balances_cache.pop("bot1", None)
                else:
                    _balances_cache["bot1"] = previous

    def test_api_accounts_health_check(self) -> None:
        """Verify accounts health check for healthy and unhealthy accounts."""
        healthy_bot = MagicMock()
        healthy_bot.name = "bot_healthy"
        healthy_bot.enabled = True
        healthy_bot.get_balance.return_value = NikoResponse(
            {"code": 200, "success": True, "data": {}}
        )

        unhealthy_bot = MagicMock()
        unhealthy_bot.name = "bot_unhealthy"
        unhealthy_bot.enabled = True
        unhealthy_bot.get_balance.return_value = NikoResponse(
            {"code": -1, "success": False, "message": "token expired"}
        )

        with (
            patch(
                "src.api.routes.bots.load_accounts",
                return_value=[healthy_bot, unhealthy_bot],
            ),
            patch(
                "src.api.routes.bots.asyncio.sleep",
                new_callable=AsyncMock,
            ),
        ):
            resp = self.client.post("/api/accounts/health_check", json={})

        self.assertEqual(resp.status_code, 200)
        data = resp.json()
        self.assertTrue(data["success"])
        self.assertTrue(data["accounts"]["bot_healthy"]["valid"])
        self.assertEqual(data["accounts"]["bot_healthy"]["status"], "healthy")
        self.assertFalse(data["accounts"]["bot_unhealthy"]["valid"])
        self.assertEqual(
            data["accounts"]["bot_unhealthy"]["status"],
            "invalid_session",
        )

    def test_api_chat_search_user_supports_query_and_display_id(self) -> None:
        """Verify api_chat_search_user accepts query and display_id keys."""
        mock_client = MagicMock()
        mock_client.name = "bot1"
        mock_resolved = {
            "userId": "u123",
            "displayId": 593994233,
            "nickname": "TargetUser",
            "roomId": "",
        }

        with (
            patch(
                "src.api.routes.chat.get_default_sender_client",
                return_value=mock_client,
            ),
            patch(
                "src.api.routes.chat.resolve_target_user",
                return_value=mock_resolved,
            ) as mock_resolve,
        ):
            resp1 = self.client.post(
                "/api/chat/search_user",
                json={"query": "593994233", "bot": "bot1"},
            )
            self.assertEqual(resp1.status_code, 200)
            self.assertTrue(resp1.json()["success"])
            self.assertEqual(resp1.json()["user"]["displayId"], 593994233)
            mock_resolve.assert_called_with(mock_client, "593994233")

            resp2 = self.client.post(
                "/api/chat/search_user",
                json={"display_id": "593994233"},
            )
            self.assertEqual(resp2.status_code, 200)
            self.assertTrue(resp2.json()["success"])

            resp3 = self.client.post("/api/chat/search_user", json={})
            self.assertEqual(resp3.status_code, 400)
            self.assertFalse(resp3.json()["success"])


if __name__ == "__main__":
    unittest.main()
