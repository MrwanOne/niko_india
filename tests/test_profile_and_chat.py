"""
tests/test_profile_and_chat.py
اختبارات شاملة لميزات إدارة الحسابات والملف الشخصي (أنا / حسابي)،
وفحص الوكالة، وربط كود الدعوة، وإصلاح رسائل الدردشة الخاصة.
"""

from __future__ import annotations

import json
import os
import sys
import unittest
from unittest.mock import MagicMock, patch, AsyncMock

import pytest

# تأكد من المسار
_TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
_BASE_DIR = os.path.dirname(_TESTS_DIR)
if _BASE_DIR not in sys.path:
    sys.path.insert(0, _BASE_DIR)

from niko_client import NikoClient, NikoResponse
from src.infrastructure.client.base_client import AsyncNikoClient, AsyncNikoResponse
from src.infrastructure.database.db_manager import db_manager
from src.infrastructure.database.repositories import Account, AccountRepository


def _make_bot_cfg():
    return {
        "credentials": {
            "user_id": "user_1234567890",
            "token": "token_abcdef",
            "uid": 593669329,
            "app_id": "7c23cbdd-ed9c-4c57-903c-0c5ac87d6277"
        },
        "profile": {
            "nickname": "TestUser",
            "head_img": "https://example.com/old_avatar.png",
            "sex": 1,
            "level": 5,
            "display_id": 593669329
        }
    }


class TestProfileClientMethods(unittest.TestCase):
    """اختبار دوال الملف الشخصي والوكالة في NikoClient المباشر."""

    def setUp(self):
        self.client = NikoClient(name="test_bot", cfg=_make_bot_cfg())

    @patch.object(NikoClient, "call")
    def test_get_my_profile(self, mock_call):
        mock_call.return_value = NikoResponse({"code": 200, "success": True, "message": "ok", "data": {"userInfo": {"displayId": 593669329}}})
        res = self.client.get_my_profile()
        self.assertTrue(res.ok())
        mock_call.assert_called_once_with(
            "vivalive-aggregation",
            "v.ag.queryAggregationMyHomeV2",
            "queryAggregationMyHomeV2",
            {"categories": "0"}
        )

    @patch.object(NikoClient, "call")
    def test_update_user_profile(self, mock_call):
        mock_call.return_value = NikoResponse({"code": 200, "success": True, "message": "ok", "data": True})
        res = self.client.update_user_profile(
            nickname="NewName",
            sex=2,
            country_code="YE",
            profile="New Bio",
            birthday="2000-01-01"
        )
        self.assertTrue(res.ok())
        self.assertEqual(self.client.nickname, "NewName")
        self.assertEqual(self.client.sex, 2)
        mock_call.assert_called_once()
        args = mock_call.call_args[0]
        self.assertEqual(args[0], "user")
        self.assertEqual(args[1], "v.u.updateUser")
        self.assertEqual(args[3]["nickname"], "NewName")
        self.assertEqual(args[3]["sex"], 2)
        self.assertEqual(args[3]["countryCode"], "YE")
        self.assertEqual(args[3]["profile"], "New Bio")
        self.assertEqual(args[3]["birthday"], "2000-01-01")

    @patch.object(NikoClient, "call")
    def test_update_user_sex(self, mock_call):
        mock_call.return_value = NikoResponse({"code": 200, "success": True, "message": "ok", "data": True})
        # 0 = female, 1 = male
        res = self.client.update_user_sex(0)
        self.assertTrue(res.ok())
        self.assertEqual(self.client.sex, 0)
        mock_call.assert_called_once_with(
            "user",
            "v.u.updateUserSex",
            "updateUserSex",
            {"sex": 0}
        )

    @patch.object(NikoClient, "call")
    def test_update_avatar(self, mock_call):
        mock_call.return_value = NikoResponse({"code": 200, "success": True, "message": "ok", "data": True})
        new_url = "https://video.takaglobals.com/apps/default/20230831/headimg_3.png"
        res = self.client.update_avatar(new_url)
        self.assertTrue(res.ok())
        self.assertEqual(self.client.head_img, new_url)

    @patch.object(NikoClient, "call")
    def test_check_agency_bind(self, mock_call):
        mock_call.return_value = NikoResponse({"code": 200, "success": True, "message": "ok", "data": {"value": True, "nickname": "Top Agency"}})
        res = self.client.check_agency_bind()
        self.assertTrue(res.ok())
        args = mock_call.call_args[0]
        self.assertEqual(args[0], "vivalive-guild")
        self.assertEqual(args[1], "v.guild.checkBindAgency")

    @patch.object(NikoClient, "call")
    def test_query_agency_info(self, mock_call):
        mock_call.return_value = NikoResponse({"code": 200, "success": True, "message": "ok", "data": {"guildName": "Alpha", "displayId": "889901"}})
        res = self.client.query_agency_info("889901")
        self.assertTrue(res.ok())
        args = mock_call.call_args[0]
        self.assertEqual(args[0], "vivalive-guild")
        self.assertEqual(args[1], "v.g.queryAgency4H5")
        self.assertEqual(args[3]["agencyDisplayId"], "889901")

    @patch.object(NikoClient, "call")
    def test_apply_agency(self, mock_call):
        mock_call.return_value = NikoResponse({"code": 200, "success": True, "message": "ok", "data": True})
        res = self.client.apply_agency("889901", "+967770000000")
        self.assertTrue(res.ok())
        args = mock_call.call_args[0]
        self.assertEqual(args[0], "vivalive-guild")
        self.assertEqual(args[1], "v.g.applyGuild")
        self.assertEqual(args[3]["agencyDisplayId"], "889901")
        self.assertEqual(args[3]["whatsapp"], "+967770000000")

    @patch.object(NikoClient, "search_user")
    @patch.object(NikoClient, "call")
    def test_bind_invite_code(self, mock_call, mock_search):
        mock_search.return_value = NikoResponse({"code": 200, "success": True, "message": "ok", "data": {"userInfo": {"uid": 888999, "displayId": 888999}}})
        mock_call.return_value = NikoResponse({"code": 200, "success": True, "message": "ok", "data": True})

        res = self.client.bind_invite_code("888999")
        self.assertTrue(res.ok())
        args = mock_call.call_args[0]
        self.assertEqual(args[0], "vivalive-statistic")
        self.assertEqual(args[1], "v.statis.inviteBind")
        self.assertEqual(args[3]["inviterUid"], "888999")
        self.assertEqual(args[3]["inviteSource"], 1)


@pytest.mark.anyio
class TestAsyncProfileClientMethods:
    """اختبار دوال الملف الشخصي في العميل غير المتزامن AsyncNikoClient."""

    async def test_async_get_my_profile(self):
        client = AsyncNikoClient(name="test_async", cfg=_make_bot_cfg())
        with patch.object(client, "call", new_callable=AsyncMock) as mock_call:
            mock_call.return_value = AsyncNikoResponse({"code": 200, "success": True, "message": "ok", "data": {"userInfo": {}}})
            res = await client.get_my_profile()
            assert res.ok()
            mock_call.assert_called_once_with(
                "vivalive-aggregation", "v.ag.queryAggregationMyHomeV2", "queryAggregationMyHomeV2", {"categories": "0"}
            )

    async def test_async_update_user_profile(self):
        client = AsyncNikoClient(name="test_async", cfg=_make_bot_cfg())
        with patch.object(client, "call", new_callable=AsyncMock) as mock_call:
            mock_call.return_value = AsyncNikoResponse({"code": 200, "success": True, "message": "ok", "data": True})
            res = await client.update_user_profile(nickname="AsyncNick", sex=1, birthday="1999-05-15")
            assert res.ok()
            assert client.nickname == "AsyncNick"
            call_args = mock_call.call_args[0]
            assert call_args[3]["birthday"] == "1999-05-15"

    async def test_async_update_user_sex(self):
        client = AsyncNikoClient(name="test_async", cfg=_make_bot_cfg())
        with patch.object(client, "call", new_callable=AsyncMock) as mock_call:
            mock_call.return_value = AsyncNikoResponse({"code": 200, "success": True, "message": "ok", "data": True})
            res = await client.update_user_sex(0)
            assert res.ok()
            assert client.sex == 0
            mock_call.assert_called_once_with(
                "user", "v.u.updateUserSex", "updateUserSex", {"sex": 0}
            )


class TestDatabaseRepositoryExtensions(unittest.TestCase):
    """اختبار توسيع قاعدة البيانات SQLite لتخزين حقول الملف الشخصي والوكالة."""

    def setUp(self):
        self.repo = AccountRepository()
        self.bot_name = "test_profile_bot"
        # تنظيف أي حساب سابق
        with db_manager.transaction() as conn:
            conn.execute("DELETE FROM accounts WHERE bot_name = ?", (self.bot_name,))

    def tearDown(self):
        with db_manager.transaction() as conn:
            conn.execute("DELETE FROM accounts WHERE bot_name = ?", (self.bot_name,))

    def test_account_create_and_retrieve_with_profile_fields(self):
        acc = Account(
            bot_name=self.bot_name,
            username="user_test",
            user_id="uid_test_123",
            token="tok_123",
            nickname="SuperBot",
            head_img="https://example.com/avatar.png",
            display_id="593669329",
            invite_code="593669329",
            agency_id="889901",
            agency_name="Golden Star",
            gender=2,
            country_code="YE",
            signature="Testing clean bot",
            level=15,
            phone="771234567"
        )
        acc_id = self.repo.create(acc)
        self.assertGreater(acc_id, 0)

        retrieved = self.repo.get_by_bot_name(self.bot_name)
        self.assertIsNotNone(retrieved)
        self.assertEqual(retrieved.display_id, "593669329")
        self.assertEqual(retrieved.invite_code, "593669329")
        self.assertEqual(retrieved.agency_id, "889901")
        self.assertEqual(retrieved.agency_name, "Golden Star")
        self.assertEqual(retrieved.gender, 2)
        self.assertEqual(retrieved.country_code, "YE")
        self.assertEqual(retrieved.signature, "Testing clean bot")
        self.assertEqual(retrieved.level, 15)
        self.assertEqual(retrieved.phone, "771234567")

    def test_account_update_profile_fields(self):
        acc = Account(bot_name=self.bot_name, user_id="u1", token="t1")
        self.repo.create(acc)

        success = self.repo.update(self.bot_name, {
            "nickname": "UpdatedNick",
            "agency_id": "999888",
            "level": 20
        })
        self.assertTrue(success)

        retrieved = self.repo.get_by_bot_name(self.bot_name)
        self.assertEqual(retrieved.nickname, "UpdatedNick")
        self.assertEqual(retrieved.agency_id, "999888")
        self.assertEqual(retrieved.level, 20)


class TestNikoRegisterModule(unittest.TestCase):
    """اختبار منطق niko_register.py مع دعم الجنس والعمر."""

    @patch("niko_register._save_account")
    @patch.object(NikoClient, "update_user_sex")
    @patch.object(NikoClient, "update_user_profile")
    @patch.object(NikoClient, "call")
    def test_register_quick_with_gender_and_birthday(self, mock_call, mock_update_profile, mock_update_sex, mock_save):
        mock_call.return_value = NikoResponse({
            "code": 200,
            "success": True,
            "data": {
                "token": "tok_quick_123",
                "uid": 999111,
                "userId": "user_quick_123",
                "nickName": "ServerNick",
                "headImg": "https://example.com/h.png"
            }
        })
        mock_update_profile.return_value = NikoResponse({"code": 200, "success": True, "data": True})
        mock_update_sex.return_value = NikoResponse({"code": 200, "success": True, "data": True})

        from niko_register import register_quick
        res = register_quick(
            bot_name="bot_quick_test",
            nickname="CustomHero",
            gender=0,
            birthday="2002-05-20",
            country_code="YE"
        )
        self.assertTrue(res["success"])
        self.assertEqual(res["account"]["nickname"], "CustomHero")
        self.assertEqual(res["account"]["gender"], 0)
        self.assertEqual(res["account"]["country_code"], "YE")
        self.assertEqual(res["account"]["birthday"], "2002-05-20")
        mock_update_sex.assert_called_once_with(0)
        mock_update_profile.assert_called_once_with(
            nickname="CustomHero",
            country_code="YE",
            birthday="2002-05-20"
        )
        mock_save.assert_called_once()


if __name__ == "__main__":
    unittest.main()
