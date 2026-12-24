"""
tests/test_api_routes.py — اختبارات نقاط FastAPI للوحة التحكم (Phase 5 M2/M3).

يختبر مسارات FastAPI المنقولة من Flask (dashboard.py) باستخدام TestClient
والتmock للعميل (niko_client) لتجنب طلبات الشبكة الفعلية.
"""
from __future__ import annotations

from typing import Any, Dict
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from src.api.main import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture(autouse=True)
def _reset_process_state():
    """Keep Dashboard-owned process globals isolated between API tests."""
    from src.api.routes import process as process_module

    with process_module._proc_lock:
        process_module._active_process = None
        process_module._active_proc_type = None
        process_module._last_process_type = None
        process_module._last_exit_code = None
    yield
    with process_module._proc_lock:
        process_module._active_process = None
        process_module._active_proc_type = None
        process_module._last_process_type = None
        process_module._last_exit_code = None


@pytest.fixture(autouse=True)
def _no_sleep():
    """إلغاء تفعيل time.sleep globally لمنع حظر حلقة الأحداث أثناء الاختبار."""
    with patch("time.sleep"):
        yield


def _make_client(ok: bool = True) -> MagicMock:
    """عميل NikoClient mothballed مع استجابة get_balance."""
    c = MagicMock()
    c.name = "bot1"
    c.nickname = "BotOne"
    resp = MagicMock()
    resp.ok.return_value = ok
    resp.data = {"coinNum": 100, "beanNum": 10, "gameCoinNum": 0}
    resp.message = ""
    resp.code = 200
    c.get_balance.return_value = resp
    return c


# ─── Stats & Bots ──────────────────────────────────────────────────────────

def test_api_stats(client: TestClient) -> None:
    with patch(
        "src.api.routes.bots._get_accounts_raw", return_value={"accounts": {}}
    ):
        resp = client.get("/api/stats")
    assert resp.status_code == 200
    data = resp.json()
    assert data == {
        "success": True,
        "total_bots": 0,
        "enabled_bots": 0,
        "total_gold": 0,
        "total_beans": 0,
        "total_game_coins": 0,
        "accounts": [],
        "suggested_bot_name": "bot1",
        "process_status": {
            "success": True,
            "running": False,
            "type": None,
            "pid": None,
            "returncode": None,
            "scope": "dashboard",
        },
    }


def test_api_balance_refresh_all(client: TestClient) -> None:
    mock_client = _make_client(ok=True)
    with patch(
        "src.api.routes.bots.load_accounts", return_value=[mock_client]
    ):
        resp = client.post("/api/balance/refresh", json={"bot": "all"})
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert "bot1" in data["results"]


def test_api_toggle_account(client: TestClient) -> None:
    with patch(
        "src.api.routes.bots._get_accounts_raw",
        return_value={"accounts": {"bot1": {"enabled": True}}},
    ), patch("src.api.routes.bots._save_accounts_raw"):
        resp = client.post(
            "/api/accounts/toggle", json={"bot": "bot1", "enabled": False}
        )
    assert resp.status_code == 200
    assert resp.json()["success"] is True
    assert resp.json()["enabled"] is False


def test_api_delete_account(client: TestClient) -> None:
    with patch(
        "src.api.routes.bots._get_accounts_raw",
        return_value={"accounts": {"bot1": {"enabled": True}}},
    ), patch("src.api.routes.bots._save_accounts_raw"):
        resp = client.post("/api/accounts/delete", json={"bot": "bot1"})
    assert resp.status_code == 200
    assert resp.json()["success"] is True


def test_api_accounts_health_check(client: TestClient) -> None:
    mock_client = _make_client(ok=True)
    with patch(
        "src.api.routes.bots.load_accounts", return_value=[mock_client]
    ):
        resp = client.post("/api/accounts/health_check", json={"bot": ""})
    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["accounts"]["bot1"]["valid"] is True


# ─── Rooms ─────────────────────────────────────────────────────────────────

def test_api_room_search(client: TestClient) -> None:
    mock_client = MagicMock()
    mock_client.name = "bot1"
    mock_client.nickname = "BotOne"
    resp = MagicMock()
    resp.ok.return_value = True
    resp.data = {
        "roomId": "2433052",
        "title": "غرفة تجريبية",
        "onlineNumber": 120,
        "uid": 593994233,
        "hasRedPacket": False,
    }
    mock_client.search_room.return_value = resp
    with patch(
        "src.api.routes.rooms.get_default_sender_client", return_value=mock_client
    ):
        r = client.post("/api/room/search", json={"query": "2433052"})
    assert r.status_code == 200
    assert r.json()["success"] is True


def test_api_room_popular(client: TestClient) -> None:
    mock_client = MagicMock()
    resp = MagicMock()
    resp.ok.return_value = True
    resp.data = [
        {
            "roomId": "1001",
            "title": "غرفة 1",
            "onlineNumber": 50,
            "hasRedPacket": False,
        }
    ]
    mock_client.query_popular_rooms.return_value = resp
    with patch(
        "src.api.routes.rooms.get_default_sender_client", return_value=mock_client
    ):
        r = client.get("/api/room/popular")
    assert r.status_code == 200
    assert r.json()["success"] is True
    assert len(r.json()["rooms"]) == 1


def test_api_room_enter(client: TestClient) -> None:
    mock_client = _make_client(ok=True)
    mock_client.enter_room.return_value.ok.return_value = True
    with patch(
        "src.api.routes.rooms.load_accounts", return_value=[mock_client]
    ), patch("src.api.routes.rooms.save_account_session"):
        r = client.post(
            "/api/room/enter",
            json={"room_id": "2433052", "accounts": ["bot1"]},
        )
    assert r.status_code == 200
    assert r.json()["success"] is True


def test_api_room_leave(client: TestClient) -> None:
    mock_client = _make_client(ok=True)
    mock_client.leave_room.return_value = True
    with patch(
        "src.api.routes.rooms.load_accounts", return_value=[mock_client]
    ), patch("src.api.routes.rooms.save_account_session"):
        r = client.post("/api/room/leave", json={"room_id": "2433052"})
    assert r.status_code == 200
    assert r.json()["success"] is True


def test_api_room_send_msg(client: TestClient) -> None:
    mock_client = _make_client(ok=True)
    mock_client.send_room_message.return_value.ok.return_value = True
    with patch(
        "src.api.routes.rooms.load_accounts", return_value=[mock_client]
    ):
        r = client.post(
            "/api/room/send_msg",
            json={"room_id": "2433052", "content": "مرحبا", "accounts": ["bot1"]},
        )
    assert r.status_code == 200
    assert r.json()["success"] is True


def test_api_room_seats(client: TestClient) -> None:
    mock_client = _make_client(ok=True)
    mock_client.query_room_seats.return_value.ok.return_value = True
    mock_client.query_room_seats.return_value.data = [
        {"orderNo": 1, "status": 1, "userId": "u1", "userName": "أحمد", "uid": 1}
    ]
    with patch(
        "src.api.routes.rooms.get_default_sender_client", return_value=mock_client
    ):
        r = client.get("/api/room/seats?room_id=2433052")
    assert r.status_code == 200
    assert r.json()["success"] is True
    assert len(r.json()["seats"]) == 1


def test_api_room_take_mic(client: TestClient) -> None:
    mock_client = _make_client(ok=True)
    mock_client.take_mic.return_value.ok.return_value = True
    with patch(
        "src.api.routes.rooms.load_accounts", return_value=[mock_client]
    ):
        r = client.post(
            "/api/room/take_mic",
            json={"room_id": "2433052", "seat_no": 1, "accounts": ["bot1"]},
        )
    assert r.status_code == 200
    assert r.json()["success"] is True


def test_api_room_leave_mic(client: TestClient) -> None:
    mock_client = _make_client(ok=True)
    mock_client.leave_mic.return_value.ok.return_value = True
    with patch(
        "src.api.routes.rooms.load_accounts", return_value=[mock_client]
    ):
        r = client.post(
            "/api/room/leave_mic",
            json={"room_id": "2433052", "seat_no": 1, "accounts": ["bot1"]},
        )
    assert r.status_code == 200
    assert r.json()["success"] is True


def test_api_room_send_gift_batch(client: TestClient) -> None:
    mock_client = _make_client(ok=True)
    mock_client.send_gift.return_value.ok.return_value = True
    mock_client.send_gift.return_value.code = 200
    with patch(
        "src.api.routes.rooms.get_default_sender_client", return_value=mock_client
    ):
        r = client.post(
            "/api/room/send_gift_batch",
            json={
                "room_id": "2433052",
                "orders": [
                    {
                        "bot": "bot1",
                        "goods_id": "1",
                        "goods_name": "وردة",
                        "goods_num": 1,
                        "price": 10,
                        "send_type": 2,
                        "target_user_id": "u123",
                        "target_app_id": "ar_niko",
                        "target_name": "المستلم",
                    }
                ],
            },
        )
    assert r.status_code == 200
    data = r.json()
    assert data["success"] is True
    assert data["success_count"] == 1


# ─── Register ──────────────────────────────────────────────────────────────

def test_api_quick_register(client: TestClient) -> None:
    with patch(
        "src.api.routes.register.register_quick",
        return_value={"success": True, "account": {"name": "bot1", "uid": 1}},
    ):
        r = client.post("/api/quick_register", json={"bot_name": "bot1"})
    assert r.status_code == 200
    assert r.json()["success"] is True


def test_api_send_otp(client: TestClient) -> None:
    with patch(
        "src.api.routes.register.send_otp_detailed",
        return_value={"success": True, "message": "تم الإرسال"},
    ):
        r = client.post("/api/send_otp", json={"phone": "5551234", "zone": "20"})
    assert r.status_code == 200
    assert r.json()["success"] is True


def test_api_verify_otp(client: TestClient) -> None:
    with patch(
        "src.api.routes.register.verify_otp_and_login_detailed",
        return_value={"success": True, "account": {"name": "bot1"}},
    ):
        r = client.post(
            "/api/verify_otp",
            json={"phone": "5551234", "zone": "20", "otp": "123456"},
        )
    assert r.status_code == 200
    assert r.json()["success"] is True


# ─── Extractor ─────────────────────────────────────────────────────────────

def test_api_extract_token(client: TestClient) -> None:
    with patch(
        "src.api.routes.extractor.subprocess.run",
        return_value=MagicMock(
            returncode=0,
            stdout="تم استخراج التوكن بنجاح Token: ABC123",
            stderr="",
        ),
    ):
        r = client.post("/api/extract_token", json={})
    assert r.status_code == 200
    assert r.json()["success"] is True


# ─── Process ───────────────────────────────────────────────────────────────

def test_api_process_start_stop(client: TestClient) -> None:
    with patch("src.api.routes.process.subprocess.Popen") as mock_popen:
        mock_proc = MagicMock()
        mock_proc.poll.return_value = None
        mock_proc.pid = 1234
        mock_proc.returncode = -15
        mock_proc.stdout = iter(["NIKO_COORDINATOR_STATUS=READY\n"])
        mock_popen.return_value = mock_proc

        r = client.post("/api/process/start", json={"type": "coordinator"})
        assert r.status_code == 200
        assert r.json()["success"] is True
        assert r.json()["type"] == "المنسق العام (Coordinator V4)"

        command = mock_popen.call_args.args[0]
        assert command[-1].endswith("run_coordinator_v4.py")
        assert all("niko_coordinator.py" not in str(part) for part in command)

        duplicate = client.post("/api/process/start", json={"type": "coordinator"})
        assert duplicate.status_code == 400
        assert mock_popen.call_count == 1

        r = client.post("/api/process/stop")
        assert r.status_code == 200
        assert r.json()["success"] is True

        r = client.get("/api/process/status")
        assert r.status_code == 200
        status = r.json()
        assert status["running"] is False
        assert status["scope"] == "dashboard"
        assert status["returncode"] == -15


def test_api_process_start_reports_failed_setup(client: TestClient) -> None:
    """فشل تهيئة Coordinator يجب أن يرجع خطأ واضحاً لا نجاحاً مضللاً."""
    with patch("src.api.routes.process.subprocess.Popen") as mock_popen:
        mock_proc = MagicMock()
        mock_proc.pid = 4321
        mock_proc.poll.return_value = 1
        mock_proc.wait.return_value = 1
        mock_proc.stdout = iter(["NIKO_COORDINATOR_STATUS=FAILED\n"])
        mock_popen.return_value = mock_proc

        response = client.post("/api/process/start", json={"type": "coordinator"})

    assert response.status_code == 500
    body = response.json()
    assert body["success"] is False
    assert "تهيئة Coordinator V4" in body["message"]
    assert body["returncode"] == 1

    status = client.get("/api/process/status").json()
    assert status["running"] is False
    assert status["returncode"] == 1


# ─── Logs & Events ─────────────────────────────────────────────────────────

def test_api_logs(client: TestClient) -> None:
    r = client.get("/api/logs")
    assert r.status_code == 200
    assert r.json()["success"] is True
    assert "logs" in r.json()
    assert r.json()["is_running"] is False
    assert r.json()["process_type"] is None


def test_api_publish_event(client: TestClient) -> None:
    r = client.post(
        "/api/events/publish",
        json={"type": "test_event", "data": {"foo": "bar"}},
    )
    assert r.status_code == 200
    assert r.json()["success"] is True
