"""
tests/test_profile_fastapi.py — اختبارات نقاط الملف الشخصي والوكالة في FastAPI.

نقل اختبارات TestDashboardProfileEndpoints الاثني عشر من Flask (dashboard.py الميت)
إلى fastapi.testclient ضد src.api.main.app، مع إضافات لمسارات الأخطاء (400) ومرادف code.
نمط الـ mock مطابق لـ test_api_routes.py: نُرقّع أهداف الوحدة src.api.routes.profile نفسها.
"""
from __future__ import annotations

import os
import sys
from datetime import datetime
from io import BytesIO
from typing import Any, Dict, Optional
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

# تأكد من المسار
_TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
_BASE_DIR = os.path.dirname(_TESTS_DIR)
if _BASE_DIR not in sys.path:
    sys.path.insert(0, _BASE_DIR)

from src.api.main import app

_PROFILE_NS = "src.api.routes.profile"
_REGISTER_NS = "src.api.routes.register"


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture(autouse=True)
def _no_sleep():
    """إلغاء تفعيل time.sleep عالمياً لمنع حظر حلقة الأحداث أثناء الاختبار."""
    with patch("time.sleep"):
        yield


def _resp(ok: bool = True, data: Any = None, code: int = 200, message: str = "ok") -> MagicMock:
    """استجابة NikoResponse مُزلّفة تحاكي واجهة resp.ok()/resp.code/resp.message/resp.data."""
    r = MagicMock()
    r.ok.return_value = ok
    r.data = data
    r.code = code
    r.message = message
    return r


def _make_niko_client() -> MagicMock:
    """عميل NikoClient مُزلّف بكل الخصائص العددية النصية الصريحة (لتجنب MagicMock في الحسابات)."""
    c = MagicMock()
    c.name = "bot1"
    c.user_id = "u123"
    c.app_id = "app123"
    c.uid = 593669329
    c.nickname = "Compton"
    c.head_img = "https://example.com/img.png"
    c.sex = 1
    c.coins = 5000
    c.beans = 100
    c.display_id = "593669329"
    c.country_code = "SA"
    c.level = 5
    c.charm_level = 3
    return c


def _patch_profile_env(mock_client: MagicMock, repo: Optional[MagicMock] = None):
    """ترقيعة موحدة: العميل + مصدر accounts.json + مستودع SQLite في نطاق profile."""
    repo_mock = repo if repo is not None else MagicMock()
    ctx = patch(_PROFILE_NS + ".get_default_sender_client", return_value=mock_client)
    ctx2 = patch(_PROFILE_NS + ".get_accounts_raw", return_value={"accounts": {"bot1": {}}})
    ctx3 = patch(_PROFILE_NS + ".save_accounts_raw")
    ctx4 = patch(_PROFILE_NS + "._account_repo", repo_mock)
    return ctx, ctx2, ctx3, ctx4


# ─── جلب الملف الشخصي ────────────────────────────────────────────────────────

def test_api_profile_get_success(client: TestClient) -> None:
    """جلب الملف الشخصي العادي: تجميع الحقول من التطبيق + المزامنة المحلية."""
    mock_client = _make_niko_client()
    mock_client.get_my_profile.return_value = _resp(data={
        "userInfo": {
            "nickname": "Compton",
            "displayId": 593669329,
            "uid": 593669329,
            "headImg": "https://example.com/img.png",
            "level": 5,
            "sex": 1,
            "countryCode": "SA",
            "description": "Party Bot",
        },
        "walletInfo": {"coinsBalance": 5000, "beansBalance": 100},
        "relationInfo": {"fansCount": 12, "followCount": 34},
    })
    mock_client.check_agency_bind.return_value = _resp(data={
        "value": True,
        "nickname": "Elite Agency",
        "displayId": "889901",
    })
    mock_client.get_account_security_info.return_value = _resp(data={
        "mobile": "555123456",
        "mobileZone": "+966",
    })

    ctx1, ctx2, ctx3, ctx4 = _patch_profile_env(mock_client)
    with ctx1, ctx2, ctx3, ctx4:
        resp = client.get("/api/profile/get?bot=bot1")

    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    prof = data["profile"]
    assert prof["nickname"] == "Compton"
    assert prof["display_id"] == "593669329"
    assert prof["invite_code"] == "593669329"
    assert prof["agency_name"] == "Elite Agency"
    assert prof["coins"] == 5000
    assert prof["phone"] == "555123456"
    assert prof["phone_zone"] == "+966"


def test_api_profile_get_host_anchor(client: TestClient) -> None:
    """كشف صفة المضيف (Host): role=3 + anchorInfo + مركز المضيف في homeEntranceList."""
    mock_client = _make_niko_client()
    mock_client.app_name = "takalite"
    mock_client.sex = 2
    mock_client.coins = 2000
    mock_client.beans = 85000
    mock_client.get_my_profile.return_value = _resp(data={
        "userInfo": {
            "role": "3",  # Anchor / Host
            "nickname": "HostBot",
            "displayId": 593669329,
            "uid": 593669329,
            "sex": 2,
        },
        "anchorInfo": {
            "status": 1,
            "price": 60,
            "guildName": "Diamond Agency",
            "guildUid": "778899",
        },
        "entranceInfo": {
            "homeEntranceList": [3, 5, 6],  # 5 = مركز المضيف
        },
        "walletInfo": {"coinsBalance": 2000, "beansBalance": 85000},
    })
    mock_client.check_agency_bind.return_value = _resp(data=True)
    mock_client.get_account_security_info.return_value = _resp(data={})

    ctx1, ctx2, ctx3, ctx4 = _patch_profile_env(mock_client)
    with ctx1, ctx2, ctx3, ctx4:
        resp = client.get("/api/profile/get?bot=bot1")

    assert resp.status_code == 200
    prof = resp.json()["profile"]
    assert prof["is_host"] is True
    assert prof["is_agency_bound"] is True
    assert prof["user_type"] == "host"
    assert prof["agency_name"] == "Diamond Agency"
    assert prof["agency_id"] == "778899"
    assert prof["host_price"] == 60
    assert prof["app_name"] == "takalite"
    assert prof["app_label"] == "Taka Lite"


# ─── تحديث بيانات الملف الشخصي ───────────────────────────────────────────────

def test_api_profile_update_never_sends_sex(client: TestClient) -> None:
    """تحديث البيانات: الجنس (sex) ممنوع إرساله للسيرفر إطلاقاً حتى لو أرسلته الواجهة (حماية التخفي)."""
    mock_client = _make_niko_client()
    mock_client.update_user_profile.return_value = _resp(data=True)

    ctx1, ctx2, ctx3, ctx4 = _patch_profile_env(mock_client)
    with ctx1, ctx2, ctx3, ctx4:
        resp = client.post("/api/profile/update", json={
            "bot": "bot1",
            "nickname": "NewNick",
            "sex": 2,  # الواجهة قد ترسله — يجب أن يُتجاهل
            "country_code": "YE",
            "profile": "Hello world",
        })

    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    mock_client.update_user_profile.assert_called_once_with(
        nickname="NewNick",
        sex=None,  # دائماً None — لا تعديل جنس بعد الإنشاء
        country_code="YE",
        profile="Hello world",
    )


# ─── الصورة الشخصية (رابط مباشر) ─────────────────────────────────────────────

def test_api_profile_avatar(client: TestClient) -> None:
    """تحديث الصورة الشخصية برابط مباشر."""
    mock_client = _make_niko_client()
    mock_client.update_avatar.return_value = _resp(data=True)

    ctx1, ctx2, ctx3, ctx4 = _patch_profile_env(mock_client)
    with ctx1, ctx2, ctx3, ctx4:
        resp = client.post("/api/profile/avatar", json={
            "bot": "bot1",
            "head_img": "https://video.takaglobals.com/apps/default/20230831/headimg_5.png",
        })

    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    mock_client.update_avatar.assert_called_once_with(
        "https://video.takaglobals.com/apps/default/20230831/headimg_5.png"
    )


def test_api_profile_avatar_missing_link(client: TestClient) -> None:
    """رفض الطلب برمز 400 عند غياب رابط الصورة."""
    resp = client.post("/api/profile/avatar", json={"bot": "bot1", "head_img": ""})
    assert resp.status_code == 400
    assert resp.json()["success"] is False


# ─── رفع صورة شخصية (multipart) ──────────────────────────────────────────────

def test_api_profile_upload_avatar(client: TestClient) -> None:
    """رفع ملف من الجهاز: رفع سحابي S3 عبر SigV4 وتحديث الصورة رسمياً في السيرفر."""
    mock_client = _make_niko_client()
    mock_client.update_avatar.return_value = _resp(data=True)

    ctx1, ctx2, ctx3, ctx4 = _patch_profile_env(mock_client)
    with ctx1, ctx2, ctx3, ctx4, patch(
        _PROFILE_NS + ".upload_media_to_niko_s3",
        return_value=(True, "https://cdn.nikoparty.com/avatars/new_img.jpg", "ok"),
    ):
        resp = client.post(
            "/api/profile/upload_avatar",
            files={"file": ("avatar.jpg", BytesIO(b"\xff\xd8\xff\xe0" + b"X" * 150), "image/jpeg")},
            data={"bot": "bot1"},
        )

    assert resp.status_code == 200
    res_data = resp.json()
    assert res_data["success"] is True
    assert res_data["head_img"] == "https://cdn.nikoparty.com/avatars/new_img.jpg"
    mock_client.update_avatar.assert_called_once_with("https://cdn.nikoparty.com/avatars/new_img.jpg")


def test_api_profile_upload_avatar_s3_failure(client: TestClient) -> None:
    """رفع ملف من الجهاز: فشل رفع S3 برمز خطأ 400 لحماية الصورة من الانتكاس المحلي."""
    mock_client = _make_niko_client()
    ctx1, ctx2, ctx3, ctx4 = _patch_profile_env(mock_client)
    with ctx1, ctx2, ctx3, ctx4, patch(
        _PROFILE_NS + ".upload_media_to_niko_s3",
        return_value=(False, "", "upload rejected"),
    ):
        resp = client.post(
            "/api/profile/upload_avatar",
            files={"file": ("avatar.jpg", BytesIO(b"\xff\xd8\xff\xe0" + b"X" * 150), "image/jpeg")},
            data={"bot": "bot1"},
        )

    assert resp.status_code == 400
    res_data = resp.json()
    assert res_data["success"] is False
    assert "فشل رفع الصورة إلى سحابة Niko" in res_data["message"]


def test_api_profile_upload_avatar_rejects_gif(client: TestClient) -> None:
    """رفض صيغ الملفات غير المدعومة (GIF) برمز 400 قبل أي استدعاء للسيرفر."""
    resp = client.post(
        "/api/profile/upload_avatar",
        files={"file": ("avatar.gif", BytesIO(b"GIF89a"), "image/gif")},
        data={"bot": "bot1"},
    )
    assert resp.status_code == 400
    assert resp.json()["success"] is False


# ─── فحص الوكالة ─────────────────────────────────────────────────────────────

def test_api_agency_check_via_query_agency(client: TestClient) -> None:
    """الفحص بمعرّف الوكالة: فشل بحث المستخدم → queryAgency4H5 يرجع بيانات الوكالة."""
    mock_client = _make_niko_client()
    mock_client.search_user.return_value = _resp(ok=False, code=-1, message="not found")
    mock_client.query_agency_info.return_value = _resp(data={
        "guildName": "Top Agency",
        "displayId": "889901",
    })

    ctx1, ctx2, ctx3, ctx4 = _patch_profile_env(mock_client)
    with ctx1, ctx2, ctx3, ctx4:
        resp = client.post("/api/agency/check", json={"bot": "bot1", "agency_id": "889901"})

    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["agency"]["guildName"] == "Top Agency"


def test_api_agency_check_with_agent_user_id(client: TestClient) -> None:
    """الفحص بمعرّف مستخدم الوكيل (Display ID): search_user يُستدعى أولاً ويرجع بياناته."""
    mock_client = _make_niko_client()
    mock_client.search_user.return_value = _resp(data={
        "userInfo": {
            "displayId": 591842121,
            "nickname": "Agent Leader",
            "headImg": "https://example.com/agent.png",
        },
    })
    mock_client.query_agency_info.return_value = _resp(ok=False, code=-1, message="unused")

    ctx1, ctx2, ctx3, ctx4 = _patch_profile_env(mock_client)
    with ctx1, ctx2, ctx3, ctx4:
        resp = client.post("/api/agency/check", json={"bot": "bot1", "agency_id": "591842121"})

    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["agency"]["nickname"] == "Agent Leader"
    assert data["agency"]["displayId"] == "591842121"
    mock_client.search_user.assert_called_once_with("591842121")


def test_api_agency_check_empty_id(client: TestClient) -> None:
    """رفض الفحص برمز 400 عند فراغ معرّف الوكيل/الوكالة."""
    resp = client.post("/api/agency/check", json={"bot": "bot1", "agency_id": "  "})
    assert resp.status_code == 400
    assert resp.json()["success"] is False


# ─── الانضمام وتثبيت الوكالة ─────────────────────────────────────────────────

def test_api_agency_apply(client: TestClient) -> None:
    """طلب الانضمام: apply_agency(agency_id, whatsapp='') + حفظ محلي."""
    mock_client = _make_niko_client()
    mock_client.apply_agency.return_value = _resp(data=True)

    ctx1, ctx2, ctx3, ctx4 = _patch_profile_env(mock_client)
    with ctx1, ctx2, ctx3, ctx4:
        resp = client.post("/api/agency/apply", json={
            "bot": "bot1",
            "agency_id": "889901",
            "agency_name": "Sky Agency",
        })

    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["agency_id"] == "889901"
    mock_client.apply_agency.assert_called_once_with("889901", "")


def test_api_agency_bind_local_only(client: TestClient) -> None:
    """التثبيت المحلي فقط: لا يوجد أي استدعاء للسيرفر (apply_agency/search_user غير مستدعاة)."""
    mock_client = _make_niko_client()

    ctx1, ctx2, ctx3, ctx4 = _patch_profile_env(mock_client)
    with ctx1, ctx2, ctx3, ctx4:
        resp = client.post("/api/agency/bind", json={
            "bot": "bot1",
            "agency_id": "591842121",
            "agency_name": "Sky Agency",
        })

    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    assert data["agency_name"] == "Sky Agency"
    mock_client.apply_agency.assert_not_called()
    mock_client.search_user.assert_not_called()


# ─── ربط كود الدعوة ──────────────────────────────────────────────────────────

def test_api_profile_bind_invite(client: TestClient) -> None:
    """ربط كود دعوة بالحساب."""
    mock_client = _make_niko_client()
    mock_client.bind_invite_code.return_value = _resp(data=True)

    ctx1, ctx2, ctx3, ctx4 = _patch_profile_env(mock_client)
    with ctx1, ctx2, ctx3, ctx4:
        resp = client.post("/api/profile/bind_invite", json={
            "bot": "bot1",
            "invite_code": "593669329",
        })

    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    mock_client.bind_invite_code.assert_called_once_with("593669329")


def test_api_profile_bind_invite_missing(client: TestClient) -> None:
    """رفض الربط برمز 400 عند فراغ كود الدعوة."""
    resp = client.post("/api/profile/bind_invite", json={"bot": "bot1", "invite_code": ""})
    assert resp.status_code == 400
    assert resp.json()["success"] is False


# ─── التسجيل: تمرير الجنس والعمر والتطبيق ────────────────────────────────────

def test_api_quick_register_with_gender_and_age(client: TestClient) -> None:
    """التسجيل السريع: تمرير nickname/gender/age→birthday/country_code/app_name إلى register_quick."""
    with patch(_REGISTER_NS + ".register_quick") as mock_reg, patch(
        _REGISTER_NS + ".load_accounts"
    ) as mock_load:
        mock_reg.return_value = {
            "success": True,
            "account": {
                "name": "bot99",
                "uid": "12345",
                "nickname": "Champion",
                "gender": 2,
            },
        }
        mock_load.return_value = MagicMock()

        resp = client.post("/api/quick_register", json={
            "bot_name": "bot99",
            "nickname": "Champion",
            "gender": 0,
            "age": 25,
            "country_code": "YE",
        })

    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    mock_reg.assert_called_once()
    kwargs = mock_reg.call_args[1]
    assert kwargs["bot_name"] == "bot99"
    assert kwargs["nickname"] == "Champion"
    assert kwargs["gender"] == 0
    assert kwargs["country_code"] == "YE"
    expected_birthday = f"{datetime.now().year - 25}-01-01"
    assert kwargs["birthday"] == expected_birthday
    assert kwargs["app_name"] == "niko_in"  # القيمة الافتراضية في مشروع الهند


def test_api_verify_otp_with_gender_and_age(client: TestClient) -> None:
    """التحقق من OTP: تمرير كامل المعاملات الجديدة مع حساب birthday من age."""
    with patch(_REGISTER_NS + ".verify_otp_and_login_detailed") as mock_verify:
        mock_verify.return_value = {
            "success": True,
            "account": {
                "name": "bot88",
                "uid": "67890",
                "nickname": "Hero",
                "gender": 1,
            },
        }

        resp = client.post("/api/verify_otp", json={
            "phone": "512345678",
            "zone": "966",
            "otp": "123456",
            "bot_name": "bot88",
            "nickname": "Hero",
            "gender": 1,
            "age": 20,
        })

    assert resp.status_code == 200
    data = resp.json()
    assert data["success"] is True
    mock_verify.assert_called_once()
    kwargs = mock_verify.call_args[1]
    assert kwargs["phone"] == "512345678"
    assert kwargs["zone"] == "966"
    assert kwargs["otp_code"] == "123456"
    assert kwargs["bot_name"] == "bot88"
    assert kwargs["nickname"] == "Hero"
    assert kwargs["gender"] == 1
    assert kwargs["birthday"] == f"{datetime.now().year - 20}-01-01"


def test_api_verify_otp_accepts_code_alias(client: TestClient) -> None:
    """قبول "code" كاسم بديل لـ "otp" (توافق خلفي مع الواجهة القديمة)."""
    with patch(_REGISTER_NS + ".verify_otp_and_login_detailed") as mock_verify:
        mock_verify.return_value = {"success": True, "account": {"name": "bot77"}}

        resp = client.post("/api/verify_otp", json={
            "phone": "512345678",
            "zone": "966",
            "code": "654321",  # بدون مفتاح otp إطلاقاً
            "bot_name": "bot77",
        })

    assert resp.status_code == 200
    assert resp.json()["success"] is True
    kwargs = mock_verify.call_args[1]
    assert kwargs["otp_code"] == "654321"
