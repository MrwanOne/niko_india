"""
tests/test_gift_balance_update.py — اختبارات تحديث الرصيد بعد إرسال الهدايا (Issue #52).
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from niko_client import NikoResponse
from src.api.main import app
from src.api.routes.bots import (
    _balances_cache,
    _cache_lock,
    deduct_bot_coins_cache,
    fetch_and_cache_bot_balance,
    update_bot_balance_cache,
)


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def test_update_bot_balance_cache_and_deduct() -> None:
    """اختبار دوال تحديث وخصم الرصيد في الكاش الداخلي."""
    with _cache_lock:
        _balances_cache.pop("test_bot_52", None)

    updated = update_bot_balance_cache("test_bot_52", coins=1000, beans=200)
    assert updated["coins"] == 1000
    assert updated["beans"] == 200

    remaining = deduct_bot_coins_cache("test_bot_52", amount=150)
    assert remaining == 850

    with _cache_lock:
        assert _balances_cache["test_bot_52"]["coins"] == 850
        _balances_cache.pop("test_bot_52", None)


def test_fetch_and_cache_bot_balance_success() -> None:
    """اختبار استعلام الرصيد من السيرفر وحفظه في الكاش."""
    mock_client = MagicMock()
    mock_client.name = "test_bot_52"
    mock_resp = MagicMock()
    mock_resp.ok.return_value = True
    mock_resp.data = {"coinNum": 3500, "beanNum": 120, "gameCoinNum": 50}
    mock_client.get_balance.return_value = mock_resp

    with _cache_lock:
        _balances_cache.pop("test_bot_52", None)

    res = fetch_and_cache_bot_balance(mock_client)
    assert res is not None
    assert res["success"] is True
    assert res["coins"] == 3500
    assert res["beans"] == 120

    with _cache_lock:
        assert _balances_cache["test_bot_52"]["coins"] == 3500
        _balances_cache.pop("test_bot_52", None)


def test_api_chat_send_gift_updates_balance_from_response(client: TestClient) -> None:
    """اختبار إعادة new_coins وتحديث الكاش عندما يعيد السيرفر الرصيد في الاستجابة."""
    mock_client = MagicMock()
    mock_client.name = "bot1"
    mock_client.nickname = "BotOne"

    # السيرفر يعيد coinNum في الاستجابة
    send_resp = NikoResponse({"code": 200, "success": True, "data": {"coinNum": 890}})
    mock_client.send_gift.return_value = send_resp

    with _cache_lock:
        _balances_cache["bot1"] = {"coins": 1000, "beans": 0, "game_coins": 0}

    with patch("src.api.routes.chat.get_default_sender_client", return_value=mock_client):
        resp = client.post(
            "/api/chat/send_gift",
            json={
                "bot": "bot1",
                "target_user_id": "target123",
                "goods_id": "1",
                "goods_name": "وردة",
                "goods_num": 1,
                "price": 10,
            },
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["new_coins"] == 890

    with _cache_lock:
        assert _balances_cache["bot1"]["coins"] == 890


def test_api_chat_send_gift_fetches_fresh_balance(client: TestClient) -> None:
    """اختبار جلب الرصيد الحقيقي من السيرفر عند غياب الرصيد في استجابة sendGift."""
    mock_client = MagicMock()
    mock_client.name = "bot1"
    mock_client.nickname = "BotOne"

    # استجابة sendGift لا تحوي الرصيد
    send_resp = NikoResponse({"code": 200, "success": True, "data": {}})
    mock_client.send_gift.return_value = send_resp

    # get_balance يعيد الرصيد المحدث
    bal_resp = NikoResponse({
        "code": 200,
        "success": True,
        "data": {"coinNum": 940, "beanNum": 10, "gameCoinNum": 0},
    })
    mock_client.get_balance.return_value = bal_resp

    with _cache_lock:
        _balances_cache["bot1"] = {"coins": 1000, "beans": 0, "game_coins": 0}

    with patch("src.api.routes.chat.get_default_sender_client", return_value=mock_client):
        resp = client.post(
            "/api/chat/send_gift",
            json={
                "bot": "bot1",
                "target_user_id": "target123",
                "goods_id": "1",
                "goods_name": "وردة",
                "goods_num": 6,
                "price": 10,
            },
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["new_coins"] == 940

    with _cache_lock:
        assert _balances_cache["bot1"]["coins"] == 940


def test_api_chat_send_gift_fallback_deduction(client: TestClient) -> None:
    """اختبار الخصم التلقائي من الكاش عند تعذر استعلام الرصيد من السيرفر."""
    mock_client = MagicMock()
    mock_client.name = "bot1"
    mock_client.nickname = "BotOne"

    send_resp = NikoResponse({"code": 200, "success": True, "data": {}})
    mock_client.send_gift.return_value = send_resp

    # محاكاة فشل get_balance
    mock_client.get_balance.side_effect = Exception("Connection timeout")

    with _cache_lock:
        _balances_cache["bot1"] = {"coins": 500, "beans": 0, "game_coins": 0}

    with patch("src.api.routes.chat.get_default_sender_client", return_value=mock_client):
        resp = client.post(
            "/api/chat/send_gift",
            json={
                "bot": "bot1",
                "target_user_id": "target123",
                "goods_id": "1",
                "goods_name": "تاج",
                "goods_num": 1,
                "price": 80,
            },
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["new_coins"] == 420  # 500 - 80 = 420

    with _cache_lock:
        assert _balances_cache["bot1"]["coins"] == 420


def test_api_room_send_gift_batch_results_include_new_coins(client: TestClient) -> None:
    """اختبار تضمين new_coins في نتائج إرسال الهدايا بالدفعة وتحديث الكاش."""
    mock_client = MagicMock()
    mock_client.name = "bot1"
    mock_client.nickname = "BotOne"
    mock_client.send_gift.return_value = NikoResponse({"code": 200, "success": True})
    mock_client.get_balance.return_value = NikoResponse({
        "code": 200,
        "success": True,
        "data": {"coinNum": 450, "beanNum": 0, "gameCoinNum": 0},
    })

    with _cache_lock:
        _balances_cache["bot1"] = {"coins": 500, "beans": 0, "game_coins": 0}

    with (
        patch("src.api.routes.rooms.get_default_sender_client", return_value=mock_client),
        patch("src.api.routes.rooms.asyncio.sleep", new_callable=AsyncMock),
    ):
        resp = client.post(
            "/api/room/send_gift_batch",
            json={
                "room_id": "12345",
                "orders": [
                    {
                        "bot": "bot1",
                        "goods_id": "1",
                        "goods_name": "وردة",
                        "goods_num": 5,
                        "price": 10,
                        "send_type": 2,
                        "target_user_id": "u999",
                    }
                ],
            },
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert len(data["results"]) == 1
    assert data["results"][0]["new_coins"] == 450  # 500 - 50 = 450

    with _cache_lock:
        assert _balances_cache["bot1"]["coins"] == 450
