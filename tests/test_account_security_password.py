"""
tests/test_account_security_password.py — اختبارات وحدة لنقاط أمان الحساب وكلمة المرور والدخول بالـ ID.
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from src.api.main import app


client = TestClient(app)


def _mock_resp(ok: bool = True, code: int = 200, message: str = "ok", data=None):
    r = MagicMock()
    r.ok.return_value = ok
    r.code = code
    r.message = message
    r.data = data
    return r


def test_login_password_validation():
    res = client.post("/api/login_password", json={"account_id": "", "password": ""})
    assert res.status_code == 400
    assert res.json()["success"] is False


def test_login_password_success():
    fake_res = {
        "success": True,
        "code": 200,
        "message": "ok",
        "account": {"name": "bot5", "uid": "610520969", "nickname": "Aarav"},
    }
    with patch("src.api.routes.register.login_with_password_detailed", return_value=fake_res) as mock_fn:
        res = client.post(
            "/api/login_password",
            json={"account_id": "610520969", "password": "MySecret123", "bot_name": "bot5"},
        )
        assert res.status_code == 200
        body = res.json()
        assert body["success"] is True
        assert body["account"]["uid"] == "610520969"
        mock_fn.assert_called_once_with(
            account_id="610520969",
            password="MySecret123",
            bot_name="bot5",
            app_name="niko_in",
            country_code="IN",
        )


def test_security_send_otp_and_bind_phone():
    mock_client = MagicMock()
    mock_client.name = "bot1"
    mock_client.uid = 610520969
    mock_client.send_security_otp.return_value = _mock_resp(True, 200, "sent")
    mock_client.bind_phone.return_value = _mock_resp(True, 200, "bound")

    with patch("src.api.routes.profile.get_default_sender_client", return_value=mock_client), \
         patch("src.api.routes.profile.get_accounts_raw", return_value={"accounts": {}}), \
         patch("src.api.routes.profile.save_accounts_raw"), \
         patch("src.api.routes.profile._session_file", return_value="/tmp/nonexistent_test_bot1.json"):
        r1 = client.post("/api/profile/security/send_otp", json={"bot": "bot1", "phone": "9876543210", "zone": "91"})
        assert r1.status_code == 200
        assert r1.json()["success"] is True
        mock_client.send_security_otp.assert_called_once_with("9876543210", "91", 2)

        r2 = client.post(
            "/api/profile/security/bind_phone",
            json={"bot": "bot1", "phone": "9876543210", "zone": "91", "verify_code": "123456"},
        )
        assert r2.status_code == 200
        assert r2.json()["success"] is True
        mock_client.bind_phone.assert_called_once_with("9876543210", "91", "123456")


def test_security_set_password_and_status():
    mock_client = MagicMock()
    mock_client.name = "bot1"
    mock_client.uid = 610520969
    mock_client.change_account_password.return_value = _mock_resp(True, 200, "changed")
    mock_client.update_pwd_status.return_value = _mock_resp(True, 200, "updated")

    with patch("src.api.routes.profile.get_default_sender_client", return_value=mock_client):
        # كلمة مرور قصيرة تُرفض
        bad = client.post("/api/profile/security/set_password", json={"bot": "bot1", "verify_code": "1234", "new_pwd": "123"})
        assert bad.status_code == 400

        ok = client.post(
            "/api/profile/security/set_password",
            json={"bot": "bot1", "verify_code": "123456", "new_pwd": "IndiaPass123", "enable_pwd_login": True},
        )
        assert ok.status_code == 200
        data = ok.json()
        assert data["success"] is True
        assert data["pwd_login_enabled"] is True
        mock_client.change_account_password.assert_called_once_with("123456", "IndiaPass123")
        mock_client.update_pwd_status.assert_called_once_with(1)

        st = client.post("/api/profile/security/pwd_status", json={"bot": "bot1", "status": 0})
        assert st.status_code == 200
        assert st.json()["status"] == 0


def test_agency_official_links():
    mock_client = MagicMock()
    mock_client.name = "bot1"
    mock_client.uid = 610520969
    mock_client.get_app_config.return_value = {
        "anchor_agency_apply": "https://video.nikoparty.com/web/niko/bcb25a25/#/become-agency/host-apply",
        "link_my_agency": "https://video.nikoparty.com/web/niko/a055abd7/#/relationship-bind/join-agency-suc",
    }
    mock_client.build_authenticated_h5_url.side_effect = lambda u: f"{u}?uid=610520969&token=TEST"

    with patch("src.api.routes.profile.get_default_sender_client", return_value=mock_client):
        res = client.get("/api/profile/agency/links?bot=bot1")
        assert res.status_code == 200
        body = res.json()
        assert body["success"] is True
        assert "become-agency/host-apply" in body["links"]["become_agency"]
        assert "join-agency-suc" in body["links"]["change_agency"]
        assert "token=TEST" in body["links"]["become_agency"]
