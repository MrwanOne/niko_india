"""
tests/test_bind_account.py — اختبارات ميزة ربط وإضافة حساب بالمعرف الداخلي والتوكن.
"""
from __future__ import annotations

from typing import Any, Dict
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from niko_client import NikoResponse
from src.api.main import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def test_bind_account_missing_user_id(client: TestClient) -> None:
    """التحقق من رفض الطلب إذا كان user_id مفقوداً."""
    resp = client.post(
        "/api/accounts/bind",
        json={"user_id": "", "token": "test_tok"},
    )
    assert resp.status_code == 400
    data = resp.json()
    assert data["success"] is False
    assert "User ID" in data["message"]


def test_bind_account_missing_token(client: TestClient) -> None:
    """التحقق من رفض الطلب إذا كان token مفقوداً."""
    resp = client.post(
        "/api/accounts/bind",
        json={"user_id": "123456", "token": ""},
    )
    assert resp.status_code == 400
    data = resp.json()
    assert data["success"] is False
    assert "Token" in data["message"]


def test_bind_account_duplicate_name(client: TestClient) -> None:
    """التحقق من رفض الطلب إذا كان اسم البوت مسجلاً مسبقاً وبدون خيار overwrite."""
    fake_raw = {
        "accounts": {
            "bot1": {"credentials": {"user_id": "999", "token": "tok1"}}
        }
    }
    with patch("src.api.routes.bots._get_accounts_raw", return_value=fake_raw):
        resp = client.post(
            "/api/accounts/bind",
            json={
                "user_id": "123456",
                "token": "test_tok",
                "bot_name": "bot1",
                "overwrite": False,
            },
        )
    assert resp.status_code == 409
    data = resp.json()
    assert data["success"] is False
    assert "مسجل مسبقاً" in data["message"]


def test_bind_account_invalid_token(client: TestClient) -> None:
    """التحقق من فشل العملية إذا رفض السيرفر التوكن."""
    mock_resp = NikoResponse({"code": 4001, "message": "token expired", "data": None})
    mock_client = MagicMock()
    mock_client.get_balance.return_value = mock_resp

    fake_raw = {"accounts": {}}
    with (
        patch("src.api.routes.bots._get_accounts_raw", return_value=fake_raw),
        patch("src.api.routes.bots.NikoClient", return_value=mock_client),
    ):
        resp = client.post(
            "/api/accounts/bind",
            json={
                "user_id": "100437287386081372532",
                "token": "invalid_tok",
                "bot_name": "bot_new",
            },
        )

    assert resp.status_code == 400
    data = resp.json()
    assert data["success"] is False
    assert "فشل التحقق من الجلسة" in data["message"]


def test_bind_account_success(client: TestClient) -> None:
    """اختبار نجاح ربط واستيراد الحساب وجلب بياناته وحفظه."""
    mock_bal = NikoResponse({
        "code": 200,
        "success": True,
        "data": {
            "coinNum": 50000,
            "beanNum": 1200,
            "gameCoinNum": 50,
        },
    })
    mock_home = NikoResponse({
        "code": 200,
        "success": True,
        "data": {
            "targetUserInfo": {
                "uid": 591872835,
                "displayId": 591872835,
                "nickName": "Mem",
                "headImg": "https://example.com/avatar.jpg",
                "sex": 1,
                "age": 22,
                "countryCode": "ye",
            }
        },
    })

    mock_client = MagicMock()
    mock_client.get_balance.return_value = mock_bal
    mock_client.get_user_home.return_value = mock_home

    fake_raw = {"accounts": {}}
    saved_accounts = []

    def fake_save_account(acc_data: dict):
        saved_accounts.append(acc_data)

    with (
        patch("src.api.routes.bots._get_accounts_raw", return_value=fake_raw),
        patch("src.api.routes.bots.NikoClient", return_value=mock_client),
        patch("src.api.routes.bots._save_account", side_effect=fake_save_account),
    ):
        resp = client.post(
            "/api/accounts/bind",
            json={
                "user_id": "100437287386081372532",
                "token": "valid_token_xyz",
                "bot_name": "bot_imported",
                "app_name": "niko",
            },
        )

    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["bot"] == "bot_imported"
    assert data["account"]["nickname"] == "Mem"
    assert data["account"]["uid"] == 591872835
    assert data["account"]["coins"] == 50000
    assert data["account"]["beans"] == 1200

    # التأكد من استدعاء حفظ الحساب
    assert len(saved_accounts) == 1
    saved = saved_accounts[0]
    assert saved["name"] == "bot_imported"
    assert saved["user_id"] == "100437287386081372532"
    assert saved["token"] == "valid_token_xyz"
    assert saved["uid"] == 591872835
    assert saved["nickname"] == "Mem"
    assert saved["head_img"] == "https://example.com/avatar.jpg"
