"""
tests/test_session_store.py — P2-6: اختبارات Session Persistence
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
يختبر SessionStore ودوال build_session_state / restore_session_state.
يستخدم قاعدة بيانات مؤقتة (:memory:) لعزل الاختبارات.
"""

from __future__ import annotations

import json
import unittest
from datetime import datetime, timezone, timedelta
from unittest.mock import MagicMock, patch

from src.infrastructure.client.session_store import (
    SessionStore,
    session_store,
    build_session_state,
    restore_session_state,
    _is_expired,
    _expiry_iso,
    _now_iso,
)


# ─── بيانات اختبار مشتركة ────────────────────────────────────────────────────

BOT_NAME = "test_bot_p2_6"

VALID_STATE: dict = {
    "token":           "tok_abc123",
    "user_id":         "u_777",
    "uid":             777,
    "app_id":          "7c23cbdd-ed9c-4c57-903c-0c5ac87d6277",
    "current_room_id": "room_42",
    "nickname":        "TestBot",
    "head_img":        "https://img.example.com/avatar.png",
    "country_code":    "SA",
    "sex":             1,
    "display_id":      123456,
    "saved_at":        _now_iso(),
}


# ─── Mock لـ SessionRepository ────────────────────────────────────────────────

def _make_mock_repo(stored: dict | None = None) -> MagicMock:
    """ينشئ mock لـ SessionRepository مع قاموس داخلي وهمي."""
    repo = MagicMock()
    _store: dict[str, object] = {}

    def _get_by_bot_name(bot_name: str):
        from src.infrastructure.database.repositories import Session
        if bot_name in _store:
            return _store[bot_name]
        return None

    def _upsert(session_obj):
        _store[session_obj.bot_name] = session_obj
        return 1

    def _delete(bot_name: str) -> bool:
        if bot_name in _store:
            del _store[bot_name]
            return True
        return False

    # تهيئة مسبقة إذا طُلب
    if stored:
        from src.infrastructure.database.repositories import Session
        _store[BOT_NAME] = Session(
            bot_name=BOT_NAME,
            session_data=json.dumps(stored),
            expires_at=_expiry_iso(30),
        )

    repo.get_by_bot_name.side_effect = _get_by_bot_name
    repo.upsert.side_effect = _upsert
    repo.delete.side_effect = _delete
    return repo


# ════════════════════════════════════════════════════════════════════════════════
# اختبارات دوال المساعدة
# ════════════════════════════════════════════════════════════════════════════════

class TestHelperFunctions(unittest.TestCase):
    """اختبار دوال _is_expired / _expiry_iso / _now_iso."""

    def test_is_expired_with_past_date(self):
        past = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
        self.assertTrue(_is_expired(past))

    def test_is_expired_with_future_date(self):
        future = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()
        self.assertFalse(_is_expired(future))

    def test_is_expired_with_none(self):
        self.assertFalse(_is_expired(None))

    def test_is_expired_with_invalid_string(self):
        self.assertFalse(_is_expired("not-a-date"))

    def test_expiry_iso_returns_future(self):
        exp = _expiry_iso(30)
        dt = datetime.fromisoformat(exp)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        self.assertGreater(dt, datetime.now(timezone.utc))

    def test_now_iso_is_parseable(self):
        now = _now_iso()
        dt = datetime.fromisoformat(now)
        self.assertIsNotNone(dt)


# ════════════════════════════════════════════════════════════════════════════════
# اختبارات SessionStore.load()
# ════════════════════════════════════════════════════════════════════════════════

class TestSessionStoreLoad(unittest.TestCase):
    """اختبار تحميل الجلسة."""

    def setUp(self):
        self.store = SessionStore()

    def test_load_returns_none_when_no_session(self):
        self.store._repo = _make_mock_repo(stored=None)
        result = self.store.load(BOT_NAME)
        self.assertIsNone(result)

    def test_load_returns_state_when_valid_session_exists(self):
        self.store._repo = _make_mock_repo(stored=VALID_STATE)
        result = self.store.load(BOT_NAME)
        self.assertIsNotNone(result)
        self.assertEqual(result["token"], VALID_STATE["token"])
        self.assertEqual(result["user_id"], VALID_STATE["user_id"])

    def test_load_returns_all_fields(self):
        self.store._repo = _make_mock_repo(stored=VALID_STATE)
        result = self.store.load(BOT_NAME)
        for key in ("token", "user_id", "uid", "current_room_id", "nickname"):
            self.assertIn(key, result)

    def test_load_deletes_expired_session(self):
        """جلسة منتهية الصلاحية يجب أن تُحذف وتُعاد None."""
        from src.infrastructure.database.repositories import Session
        expired_session = Session(
            bot_name=BOT_NAME,
            session_data=json.dumps(VALID_STATE),
            expires_at=(datetime.now(timezone.utc) - timedelta(hours=1)).isoformat(),
        )
        # نستخدم MagicMock مستقلاً لنتحكم كاملاً في السلوك
        repo = MagicMock()
        repo.get_by_bot_name.return_value = expired_session
        repo.delete.return_value = True
        self.store._repo = repo

        result = self.store.load(BOT_NAME)
        self.assertIsNone(result)
        repo.delete.assert_called_once_with(BOT_NAME)

    def test_load_handles_invalid_json(self):
        """JSON فاسد يجب أن يُعيد None دون رفع استثناء."""
        self.store._repo = _make_mock_repo(stored=None)
        from src.infrastructure.database.repositories import Session
        bad_session = Session(
            bot_name=BOT_NAME,
            session_data="NOT_JSON",
            expires_at=_expiry_iso(30),
        )
        self.store._repo.get_by_bot_name.return_value = bad_session
        result = self.store.load(BOT_NAME)
        self.assertIsNone(result)

    def test_load_handles_non_dict_json(self):
        """JSON صالح لكن ليس dict (مثل list) يُعيد None."""
        self.store._repo = _make_mock_repo(stored=None)
        from src.infrastructure.database.repositories import Session
        list_session = Session(
            bot_name=BOT_NAME,
            session_data=json.dumps([1, 2, 3]),
            expires_at=_expiry_iso(30),
        )
        self.store._repo.get_by_bot_name.return_value = list_session
        result = self.store.load(BOT_NAME)
        self.assertIsNone(result)

    def test_load_handles_repo_exception(self):
        """استثناء في الـ repo لا يجب أن يُنهي البرنامج."""
        self.store._repo = MagicMock()
        self.store._repo.get_by_bot_name.side_effect = Exception("DB error")
        result = self.store.load(BOT_NAME)
        self.assertIsNone(result)


# ════════════════════════════════════════════════════════════════════════════════
# اختبارات SessionStore.save()
# ════════════════════════════════════════════════════════════════════════════════

class TestSessionStoreSave(unittest.TestCase):
    """اختبار حفظ الجلسة."""

    def setUp(self):
        self.store = SessionStore()
        self.store._repo = _make_mock_repo()

    def test_save_valid_state_returns_true(self):
        result = self.store.save(BOT_NAME, VALID_STATE)
        self.assertTrue(result)

    def test_save_calls_upsert(self):
        self.store.save(BOT_NAME, VALID_STATE)
        self.store._repo.upsert.assert_called_once()

    def test_save_with_missing_token_returns_false(self):
        state = {**VALID_STATE, "token": ""}
        result = self.store.save(BOT_NAME, state)
        self.assertFalse(result)
        self.store._repo.upsert.assert_not_called()

    def test_save_with_missing_user_id_returns_false(self):
        state = {**VALID_STATE, "user_id": ""}
        result = self.store.save(BOT_NAME, state)
        self.assertFalse(result)

    def test_save_with_missing_uid_returns_false(self):
        state = {**VALID_STATE, "uid": 0}
        result = self.store.save(BOT_NAME, state)
        self.assertFalse(result)

    def test_save_data_is_serializable_json(self):
        """التحقق من أن البيانات تُسلسَل كـ JSON صحيح."""
        self.store.save(BOT_NAME, VALID_STATE)
        call_args = self.store._repo.upsert.call_args[0][0]
        parsed = json.loads(call_args.session_data)
        self.assertEqual(parsed["token"], VALID_STATE["token"])

    def test_save_handles_repo_exception(self):
        """استثناء في upsert لا يجب أن يُنهي البرنامج."""
        self.store._repo.upsert.side_effect = Exception("DB write error")
        result = self.store.save(BOT_NAME, VALID_STATE)
        self.assertFalse(result)

    def test_save_sets_expiry_in_future(self):
        """expires_at يجب أن يكون في المستقبل."""
        self.store.save(BOT_NAME, VALID_STATE, ttl_days=7)
        call_args = self.store._repo.upsert.call_args[0][0]
        exp = datetime.fromisoformat(call_args.expires_at)
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        self.assertGreater(exp, datetime.now(timezone.utc))


# ════════════════════════════════════════════════════════════════════════════════
# اختبارات SessionStore.delete()
# ════════════════════════════════════════════════════════════════════════════════

class TestSessionStoreDelete(unittest.TestCase):
    """اختبار حذف الجلسة."""

    def setUp(self):
        self.store = SessionStore()

    def test_delete_existing_session_returns_true(self):
        self.store._repo = _make_mock_repo(stored=VALID_STATE)
        result = self.store.delete(BOT_NAME)
        self.assertTrue(result)

    def test_delete_nonexistent_session_returns_false(self):
        self.store._repo = _make_mock_repo(stored=None)
        result = self.store.delete(BOT_NAME)
        self.assertFalse(result)

    def test_delete_handles_exception(self):
        self.store._repo = MagicMock()
        self.store._repo.delete.side_effect = Exception("DB error")
        result = self.store.delete(BOT_NAME)
        self.assertFalse(result)


# ════════════════════════════════════════════════════════════════════════════════
# اختبارات SessionStore.get_field() و has_valid_session()
# ════════════════════════════════════════════════════════════════════════════════

class TestSessionStoreHelpers(unittest.TestCase):
    """اختبار الدوال المساعدة."""

    def setUp(self):
        self.store = SessionStore()

    def test_get_field_returns_correct_value(self):
        self.store._repo = _make_mock_repo(stored=VALID_STATE)
        result = self.store.get_field(BOT_NAME, "token")
        self.assertEqual(result, VALID_STATE["token"])

    def test_get_field_returns_default_when_not_found(self):
        self.store._repo = _make_mock_repo(stored=None)
        result = self.store.get_field(BOT_NAME, "token", default="NO_TOKEN")
        self.assertEqual(result, "NO_TOKEN")

    def test_get_field_returns_default_for_missing_key(self):
        self.store._repo = _make_mock_repo(stored=VALID_STATE)
        result = self.store.get_field(BOT_NAME, "nonexistent_key", default=42)
        self.assertEqual(result, 42)

    def test_has_valid_session_true_when_session_exists(self):
        self.store._repo = _make_mock_repo(stored=VALID_STATE)
        self.assertTrue(self.store.has_valid_session(BOT_NAME))

    def test_has_valid_session_false_when_no_session(self):
        self.store._repo = _make_mock_repo(stored=None)
        self.assertFalse(self.store.has_valid_session(BOT_NAME))

    def test_has_valid_session_false_when_token_empty(self):
        state_no_token = {**VALID_STATE, "token": ""}
        self.store._repo = _make_mock_repo(stored=state_no_token)
        # load ستنجح لكن has_valid_session تتحقق من token
        # نحتاج mock يعيد الـ dict مع token فارغ
        self.store._repo.get_by_bot_name.return_value = MagicMock(
            session_data=json.dumps(state_no_token),
            expires_at=_expiry_iso(30),
        )
        self.assertFalse(self.store.has_valid_session(BOT_NAME))


# ════════════════════════════════════════════════════════════════════════════════
# اختبارات build_session_state() و restore_session_state()
# ════════════════════════════════════════════════════════════════════════════════

class TestBuildRestoreState(unittest.TestCase):
    """اختبار دوال بناء واسترداد حالة الجلسة."""

    def _make_mock_client(self) -> MagicMock:
        """ينشئ كائن client وهمي بنفس واجهة AsyncNikoClient."""
        client = MagicMock()
        client.name            = BOT_NAME
        client.token           = VALID_STATE["token"]
        client.user_id         = VALID_STATE["user_id"]
        client.uid             = VALID_STATE["uid"]
        client.app_id          = VALID_STATE["app_id"]
        client.current_room_id = VALID_STATE["current_room_id"]
        client.nickname        = VALID_STATE["nickname"]
        client.head_img        = VALID_STATE["head_img"]
        client.country_code    = VALID_STATE["country_code"]
        client.sex             = VALID_STATE["sex"]
        client.display_id      = VALID_STATE["display_id"]
        return client

    def test_build_session_state_includes_required_fields(self):
        client = self._make_mock_client()
        state = build_session_state(client)
        for field in ("token", "user_id", "uid", "app_id", "current_room_id", "saved_at"):
            self.assertIn(field, state)

    def test_build_session_state_values_match_client(self):
        client = self._make_mock_client()
        state = build_session_state(client)
        self.assertEqual(state["token"], client.token)
        self.assertEqual(state["user_id"], client.user_id)
        self.assertEqual(state["uid"], client.uid)
        self.assertEqual(state["current_room_id"], client.current_room_id)

    def test_build_session_state_saved_at_is_recent(self):
        client = self._make_mock_client()
        state = build_session_state(client)
        saved = datetime.fromisoformat(state["saved_at"])
        if saved.tzinfo is None:
            saved = saved.replace(tzinfo=timezone.utc)
        diff = abs((datetime.now(timezone.utc) - saved).total_seconds())
        self.assertLess(diff, 5)  # أقل من 5 ثوانٍ

    def test_restore_session_state_updates_client_token(self):
        client = self._make_mock_client()
        client.token = "OLD_TOKEN"
        restore_session_state(client, {"token": "NEW_TOKEN", "user_id": "u1", "uid": 1})
        self.assertEqual(client.token, "NEW_TOKEN")

    def test_restore_session_state_skips_missing_fields(self):
        """الحقول المفقودة في state لا تُعيد تعيين قيم الكلاينت."""
        client = self._make_mock_client()
        original_room = client.current_room_id
        # state بدون current_room_id
        restore_session_state(client, {"token": "tok", "user_id": "u1", "uid": 1})
        # لا يتغير current_room_id لأن المفتاح غير موجود
        self.assertEqual(client.current_room_id, original_room)

    def test_restore_session_state_preserves_types(self):
        client = self._make_mock_client()
        restore_session_state(client, {
            "token":           "tok_new",
            "user_id":         "u_888",
            "uid":             888,
            "sex":             2,
            "display_id":      999999,
            "current_room_id": "room_99",
        })
        self.assertIsInstance(client.uid, int)
        self.assertIsInstance(client.sex, int)
        self.assertIsInstance(client.user_id, str)

    def test_roundtrip_build_then_restore(self):
        """build ثم restore يجب أن يعيد نفس القيم."""
        original = self._make_mock_client()
        state = build_session_state(original)

        restored = self._make_mock_client()
        restored.token           = "DIFFERENT"
        restored.current_room_id = None
        restore_session_state(restored, state)

        self.assertEqual(restored.token, original.token)
        self.assertEqual(restored.user_id, original.user_id)
        self.assertEqual(restored.current_room_id, original.current_room_id)


# ════════════════════════════════════════════════════════════════════════════════
# اختبار Singleton
# ════════════════════════════════════════════════════════════════════════════════

class TestSingleton(unittest.TestCase):
    """التحقق من أن session_store singleton متاح ومن النوع الصحيح."""

    def test_session_store_singleton_is_session_store_instance(self):
        self.assertIsInstance(session_store, SessionStore)

    def test_session_store_has_load_method(self):
        self.assertTrue(callable(session_store.load))

    def test_session_store_has_save_method(self):
        self.assertTrue(callable(session_store.save))

    def test_session_store_has_delete_method(self):
        self.assertTrue(callable(session_store.delete))


# ════════════════════════════════════════════════════════════════════════════════
# اختبار التكامل مع AsyncNikoClient
# ════════════════════════════════════════════════════════════════════════════════

class TestSessionIntegrationWithClient(unittest.IsolatedAsyncioTestCase):
    """
    اختبار تكامل SessionStore مع AsyncNikoClient
    عبر mock لـ open() وclose() — لا يتصل بشبكة حقيقية.
    """

    def _make_cfg(self) -> dict:
        return {
            "credentials": {
                "user_id": "u_test",
                "uid": 100,
                "token": "initial_tok",
                "app_id": "7c23cbdd",
            },
            "profile": {
                "nickname": "TestBot",
                "head_img": "",
                "country_code": "SA",
                "sex": 1,
                "display_id": 0,
            },
            "device": {
                "device_id": "device_abc",
                "brand": "Samsung",
                "model": "Galaxy S21",
                "lang": "ar",
                "sys_language": "ar",
                "sys_country_code": "SA",
                "sim_country_code": "SA",
                "isp_country_code": "SA",
                "gps_adid": "gps_xyz",
                "proxy": "",
            },
        }

    async def test_open_loads_saved_session(self):
        """open() يجب أن يستدعي session_store.load() ويطبق الحالة."""
        from src.infrastructure.client.base_client import AsyncNikoClient

        cfg = self._make_cfg()
        client = AsyncNikoClient(name="integration_bot", cfg=cfg)

        saved = {
            "token":           "saved_tok_xyz",
            "user_id":         "u_saved",
            "uid":             999,
            "app_id":          "app_saved",
            "current_room_id": "saved_room",
            "nickname":        "SavedBot",
            "head_img":        "",
            "country_code":    "SA",
            "sex":             1,
            "display_id":      0,
        }

        with patch("src.infrastructure.client.base_client.session_store") as mock_store:
            mock_store.load.return_value = saved
            # نُحاكي إنشاء الجلسة دون الاتصال بالشبكة
            with patch.object(client._tls_factory, "create_async_session", return_value=MagicMock()):
                await client.open()

            mock_store.load.assert_called_once_with("integration_bot")
            self.assertEqual(client.token, "saved_tok_xyz")
            self.assertEqual(client.user_id, "u_saved")
            self.assertEqual(client.current_room_id, "saved_room")

    async def test_close_saves_session_when_authenticated(self):
        """close() يجب أن يستدعي session_store.save() إذا كان token موجوداً."""
        from src.infrastructure.client.base_client import AsyncNikoClient

        cfg = self._make_cfg()
        client = AsyncNikoClient(name="integration_bot2", cfg=cfg)
        client._session = MagicMock()  # محاكاة جلسة مفتوحة
        client._backend = "requests"
        client.token   = "valid_token"
        client.user_id = "u_valid"

        with patch("src.infrastructure.client.base_client.session_store") as mock_store:
            mock_store.save.return_value = True
            await client.close()
            mock_store.save.assert_called_once()
            call_args = mock_store.save.call_args
            self.assertEqual(call_args[0][0], "integration_bot2")
            saved_state = call_args[0][1]
            self.assertEqual(saved_state["token"], "valid_token")

    async def test_close_skips_save_when_no_token(self):
        """close() يتجاهل الحفظ إذا كان token فارغاً."""
        from src.infrastructure.client.base_client import AsyncNikoClient

        cfg = self._make_cfg()
        client = AsyncNikoClient(name="integration_bot3", cfg=cfg)
        client._session = MagicMock()
        client._backend = "requests"
        client.token   = ""  # لا token
        client.user_id = ""

        with patch("src.infrastructure.client.base_client.session_store") as mock_store:
            await client.close()
            mock_store.save.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
