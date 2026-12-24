"""
tests/test_moments_and_profile_fixes.py — اختبارات شاملة لإصلاحات الملف الشخصي وتحديد الجنس وتوقيع S3 ونشر اللحظات (Moments).
"""
from __future__ import annotations

import os
import sys
from io import BytesIO
from typing import Any, Dict
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

# تأكد من المسار
_TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
_BASE_DIR = os.path.dirname(_TESTS_DIR)
if _BASE_DIR not in sys.path:
    sys.path.insert(0, _BASE_DIR)

from src.api.main import app
from src.utils.s3_uploader import (
    _get_signature_key,
    _sign,
    sign_s3_put_request,
    upload_media_to_niko_s3,
)
from niko_client import NikoClient
from src.infrastructure.client.base_client import AsyncNikoClient


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def _resp(ok: bool = True, data: Any = None, code: int = 200, message: str = "ok") -> MagicMock:
    r = MagicMock()
    r.ok.return_value = ok
    r.data = data
    r.code = code
    r.message = message
    return r


# ==============================================================================
# 1. اختبارات توقيع AWS SigV4 ورفع S3 (S3 Uploader Tests)
# ==============================================================================
class TestS3Uploader:
    def test_sign_hmac_sha256_output(self):
        """التحقق من صحة توقيع HMAC-SHA256 الثنائي."""
        key = b"secret_key"
        msg = "hello world"
        sig = _sign(key, msg)
        assert isinstance(sig, bytes)
        assert len(sig) == 32

    def test_get_signature_key_derivation(self):
        """التحقق من اشتقاق مفتاح توقيع SigV4 متعدد الخطوات."""
        k = _get_signature_key("secret", "20261122", "us-east-1", "s3")
        assert isinstance(k, bytes)
        assert len(k) == 32

    def test_sign_s3_put_request_headers(self):
        """التحقق من توليد ترويسات AWS SigV4 كاملة ومطابقة للمواصفات."""
        url, headers = sign_s3_put_request(
            bucket="niko-media",
            region="us-east-1",
            file_path="uploads/moment/20261122/test.jpg",
            access_key="ASIA_TEST_KEY",
            secret_key="SECRET_TEST_KEY",
            session_token="TOKEN_ABC_123",
            data=b"\xff\xd8\xff\xe0test_image_bytes",
            content_type="image/jpeg",
        )

        assert "https://" in url
        assert "Host" in headers
        assert "x-amz-date" in headers
        assert "x-amz-security-token" in headers
        assert headers["x-amz-security-token"] == "TOKEN_ABC_123"
        assert "x-amz-content-sha256" in headers
        assert "Authorization" in headers
        assert headers["Authorization"].startswith("AWS4-HMAC-SHA256 Credential=ASIA_TEST_KEY/")
        assert "SignedHeaders=" in headers["Authorization"]
        assert "Signature=" in headers["Authorization"]

    def test_sign_s3_put_request_dotted_bucket_path_style(self):
        """التحقق من اعتماد نمط المسار Path-Style عند احتواء اسم الحاوية على نقاط لتفادي أخطاء شهادة SSL."""
        url, headers = sign_s3_put_request(
            bucket="video.nikomeet.com",
            region="ap-southeast-1",
            file_path="41/20261122/test.jpg",
            access_key="ASIA_TEST_KEY",
            secret_key="SECRET_TEST_KEY",
            session_token="TOKEN_ABC_123",
            data=b"\xff\xd8\xff\xe0test_image_bytes",
            content_type="image/jpeg",
        )

        assert url == "https://s3.ap-southeast-1.amazonaws.com/video.nikomeet.com/41/20261122/test.jpg"
        assert headers["Host"] == "s3.ap-southeast-1.amazonaws.com"
        assert headers["x-amz-security-token"] == "TOKEN_ABC_123"
        assert "AWS4-HMAC-SHA256" in headers["Authorization"]

    def test_upload_media_to_niko_s3_success(self):
        """التحقق من نجاح رفع الوسائط إلى S3 عبر اعتماد STS واستجابة 200."""
        mock_client = MagicMock()
        mock_client.user_id = "u12345"
        mock_client.call.return_value = _resp(
            ok=True,
            data={
                "accessKey": "AKIA_FAKE",
                "accessSecret": "SECRET_FAKE",
                "securityToken": "TOKEN_FAKE",
                "bucket": "niko-bucket",
                "filePath": "uploads/images/test.jpg",
                "accessUrl": "https://cdn.nikoparty.com/uploads/images/test.jpg",
                "uploadHost": "niko-bucket.s3.us-east-1.amazonaws.com",
                "region": "us-east-1",
            },
        )

        with patch("requests.put") as mock_put:
            mock_put.return_value.status_code = 200

            success, url, msg = upload_media_to_niko_s3(
                mock_client,
                b"fake_image_bytes",
                filename="test.jpg",
            )

            assert success is True
            assert url == "https://cdn.nikoparty.com/uploads/images/test.jpg"

    def test_upload_media_to_niko_s3_failure(self):
        """التحقق من معالجة الفشل عند رفض S3 الرفع (HTTP 403)."""
        mock_client = MagicMock()
        mock_client.user_id = "u12345"
        mock_client.call.return_value = _resp(
            ok=True,
            data={
                "accessKey": "AKIA_FAKE",
                "accessSecret": "SECRET_FAKE",
                "securityToken": "TOKEN_FAKE",
                "bucket": "niko-bucket",
                "uploadHost": "niko-bucket.s3.us-east-1.amazonaws.com",
                "filePath": "uploads/images/test.jpg",
                "accessUrl": "https://cdn.nikoparty.com/uploads/images/test.jpg",
                "region": "us-east-1",
            },
        )

        with patch("requests.put") as mock_put:
            mock_put.return_value.status_code = 403
            mock_put.return_value.text = "Forbidden"

            success, url, msg = upload_media_to_niko_s3(
                mock_client,
                b"fake_image_bytes",
                filename="test.jpg",
            )

            assert success is False
            assert url == ""


# ==============================================================================
# 2. اختبارات توحيد الجنس (Gender Resolution Tests)
# ==============================================================================
class TestGenderResolution:
    def test_niko_client_female_sex_values(self):
        """التحقق من أن قيم الجنس الأنثوي (0, 2, '0', '2', 'female') تُفسر كلها كأنثى (0)."""
        female_inputs = [0, 2, "0", "2", "female"]
        for val in female_inputs:
            c = NikoClient(
                name="test_female",
                cfg={"profile": {"sex": val}},
            )
            assert c.sex == 0, f"Failed for sex input: {val}"

    def test_niko_client_female_gender_fallback(self):
        """التحقق من استخراج الجنس من حقل gender عند غياب sex."""
        c = NikoClient(
            name="test_female_gender",
            cfg={"profile": {"gender": 2}},
        )
        assert c.sex == 0

    def test_niko_client_male_sex_values(self):
        """التحقق من أن قيم الجنس الذكري (1, '1', 'male') والافتراضي تُفسر كذكر (1)."""
        male_inputs = [1, "1", "male"]
        for val in male_inputs:
            c = NikoClient(
                name="test_male",
                cfg={"profile": {"sex": val}},
            )
            assert c.sex == 1, f"Failed for sex input: {val}"

        # الافتراضي عند غياب الجنس
        c_default = NikoClient(name="test_def", cfg={"profile": {}})
        assert c_default.sex == 1

    def test_async_niko_client_female_resolution(self):
        """التحقق من توحيد الجنس في عميل AsyncNikoClient."""
        cfg_female = {
            "credentials": {"user_id": "u1", "token": "tok1", "uid": 12345},
            "profile": {"sex": 2, "nickname": "Soso"},
        }
        client_async = AsyncNikoClient("bot11", cfg_female)
        assert client_async.sex == 0

    @pytest.mark.asyncio
    async def test_api_stats_female_detection(self):
        """التحقق من أن api_stats تُرجع sex=0 للحسابات الإناث ذات sex=2 أو gender=2."""
        from src.api.routes.bots import api_stats

        mock_raw = {
            "accounts": {
                "bot_female_1": {
                    "enabled": True,
                    "label": "أنثى 1",
                    "profile": {"sex": 2, "nickname": "سوسو"},
                    "credentials": {"uid": 111},
                },
                "bot_female_2": {
                    "enabled": True,
                    "label": "أنثى 2",
                    "profile": {"gender": 2, "nickname": "قمر"},
                    "credentials": {"uid": 222},
                },
                "bot_male_1": {
                    "enabled": True,
                    "label": "ذكر 1",
                    "profile": {"sex": 1, "nickname": "أحمد"},
                    "credentials": {"uid": 333},
                },
            }
        }

        with patch("src.api.routes.bots._get_accounts_raw", return_value=mock_raw):
            res = await api_stats()
            accounts = {a["name"]: a for a in res.get("accounts", [])}

            assert accounts["bot_female_1"]["sex"] == 0
            assert accounts["bot_female_2"]["sex"] == 0
            assert accounts["bot_male_1"]["sex"] == 1


# ==============================================================================
# 3. اختبارات تبويبة اللحظات ونشر المنشورات (Moments Tab & Endpoints)
# ==============================================================================
class TestMomentsEndpoints:
    def test_publish_moment_requires_image(self, client: TestClient):
        """التحقق من رفض المنشورات النصية الصرفة برمز 400 ورسالة عربية توضيحية."""
        resp = client.post(
            "/api/moments/publish",
            data={"bot": "bot1", "content": "هذا منشور بدون صورة"},
        )
        assert resp.status_code == 400
        data = resp.json()
        assert data["success"] is False
        assert "صورة" in data["message"]

    def test_publish_moment_success_with_image_and_text(self, client: TestClient):
        """التحقق من نجاح نشر منشور يحتوي على صورة ونص معاً."""
        mock_niko_client = MagicMock()
        mock_niko_client.name = "bot1"
        mock_niko_client.create_moment.return_value = _resp(
            ok=True,
            data={"momentId": "mom_12345", "content": "يوم جميل"},
        )

        with patch("src.api.routes.moments.get_default_sender_client", return_value=mock_niko_client), \
             patch("src.api.routes.moments.upload_media_to_niko_s3", return_value=(True, "https://cdn.niko.com/moment_1.jpg", "ok")):

            fake_image = BytesIO(b"\xff\xd8\xff\xe0" + b"X" * 200)
            resp = client.post(
                "/api/moments/publish",
                data={"bot": "bot1", "content": "يوم جميل"},
                files={"file": ("test.jpg", fake_image, "image/jpeg")},
            )

            assert resp.status_code == 200
            data = resp.json()
            assert data["success"] is True
            assert data["moment_id"] == "mom_12345"
            assert data["image_url"] == "https://cdn.niko.com/moment_1.jpg"

    def test_publish_moment_image_only_allowed(self, client: TestClient):
        """التحقق من قبول المنشور المكوّن من صورة فقط بدون نص."""
        mock_niko_client = MagicMock()
        mock_niko_client.name = "bot1"
        mock_niko_client.create_moment.return_value = _resp(
            ok=True,
            data={"momentId": "mom_67890"},
        )

        with patch("src.api.routes.moments.get_default_sender_client", return_value=mock_niko_client), \
             patch("src.api.routes.moments.upload_media_to_niko_s3", return_value=(True, "https://cdn.niko.com/moment_2.jpg", "ok")):

            fake_image = BytesIO(b"\xff\xd8\xff\xe0" + b"X" * 200)
            resp = client.post(
                "/api/moments/publish",
                data={"bot": "bot1", "content": ""},
                files={"file": ("test.jpg", fake_image, "image/jpeg")},
            )

            assert resp.status_code == 200
            data = resp.json()
            assert data["success"] is True
            assert data["moment_id"] == "mom_67890"

    def test_list_moments_success(self, client: TestClient):
        """التحقق من جلب قائمة منشورات الحساب المحدد."""
        mock_niko_client = MagicMock()
        mock_niko_client.name = "bot1"
        mock_niko_client.query_my_moments.return_value = _resp(
            ok=True,
            data={"list": [{"momentId": "m1", "content": "منشور 1", "pictureList": ["url1"]}]},
        )

        with patch("src.api.routes.moments.get_default_sender_client", return_value=mock_niko_client):
            resp = client.get("/api/moments/list?bot=bot1")
            assert resp.status_code == 200
            data = resp.json()
            assert data["success"] is True
            assert len(data["moments"]) == 1
            assert data["moments"][0]["moment_id"] == "m1"

    def test_delete_moment_success(self, client: TestClient):
        """التحقق من نجاح حذف منشور."""
        mock_niko_client = MagicMock()
        mock_niko_client.name = "bot1"
        mock_niko_client.delete_moment.return_value = _resp(ok=True)

        with patch("src.api.routes.moments.get_default_sender_client", return_value=mock_niko_client):
            resp = client.post(
                "/api/moments/delete",
                json={"bot": "bot1", "moment_id": "m1"},
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["success"] is True
            assert data["moment_id"] == "m1"

    def test_delete_moment_missing_params(self, client: TestClient):
        """التحقق من رفض حذف منشور عند غياب moment_id."""
        resp = client.post("/api/moments/delete", json={"bot": "bot1"})
        assert resp.status_code == 400
        data = resp.json()
        assert data["success"] is False


# ==============================================================================
# 4. اختبارات رفع وتحديث الصورة الشخصية (Avatar Upload Fix)
# ==============================================================================
class TestAvatarUploadFix:
    def test_upload_avatar_s3_failure_rejected(self, client: TestClient):
        """التحقق من أن فشل رفع الصورة إلى S3 يُرجع خطأ ولا يحدث الصورة محلياً."""
        mock_niko_client = MagicMock()
        mock_niko_client.name = "bot1"

        with patch("src.api.routes.profile.get_default_sender_client", return_value=mock_niko_client), \
             patch("src.api.routes.profile.upload_media_to_niko_s3", return_value=(False, "", "upload failed")):

            fake_img = BytesIO(b"\xff\xd8\xff\xe0" + b"Y" * 200)
            resp = client.post(
                "/api/profile/upload_avatar",
                data={"bot": "bot1"},
                files={"file": ("avatar.jpg", fake_img, "image/jpeg")},
            )

            assert resp.status_code == 400
            data = resp.json()
            assert data["success"] is False
            assert "فشل رفع الصورة إلى سحابة Niko" in data["message"]

    def test_upload_avatar_s3_success_updates_profile(self, client: TestClient):
        """التحقق من نجاح تحديث الصورة عندما ينجح رفع S3 وينجح استدعاء السيرفر."""
        mock_niko_client = MagicMock()
        mock_niko_client.name = "bot1"
        mock_niko_client.update_avatar.return_value = _resp(ok=True)

        with patch("src.api.routes.profile.get_default_sender_client", return_value=mock_niko_client), \
             patch("src.api.routes.profile.upload_media_to_niko_s3", return_value=(True, "https://cdn.niko.com/avatars/new_avatar.jpg", "ok")), \
             patch("src.api.routes.profile.get_accounts_raw", return_value={"accounts": {}}), \
             patch("src.api.routes.profile.save_accounts_raw"), \
             patch("src.api.routes.profile._repo_update"):

            fake_img = BytesIO(b"\xff\xd8\xff\xe0" + b"Y" * 200)
            resp = client.post(
                "/api/profile/upload_avatar",
                data={"bot": "bot1"},
                files={"file": ("avatar.jpg", fake_img, "image/jpeg")},
            )

            assert resp.status_code == 200
            data = resp.json()
            assert data["success"] is True
            assert data["head_img"] == "https://cdn.niko.com/avatars/new_avatar.jpg"
            mock_niko_client.update_avatar.assert_called_once_with("https://cdn.niko.com/avatars/new_avatar.jpg")
