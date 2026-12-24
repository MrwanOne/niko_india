"""
tests/test_preparatory_fixes.py
اختبارات للتحقق من إصلاحات المرحلة التمهيدية:
1. مرجع FollowedAnchorRepository
2. دعم معاملات receive_packet في NikoClient
3. قراءة الإعدادات الجديدة (proxies و fingerprint)
"""

from __future__ import annotations

import unittest
from config.settings import settings
from src.infrastructure.database.db_manager import db_manager
from src.infrastructure.database.repositories import (
    FollowedAnchor,
    followed_anchor_repo,
)
from niko_client import NikoClient


class TestPreparatoryFixes(unittest.TestCase):
    def test_settings_has_proxies_and_fingerprint(self) -> None:
        self.assertIn("proxies", settings.data)
        self.assertIn("fingerprint", settings.data)
        self.assertIn(settings.get("proxies.mode"), ("sticky", "starlink_multiplexer"))
        self.assertTrue(settings.get("fingerprint.binding_enabled"))

    def test_followed_anchor_repository(self) -> None:
        from src.infrastructure.database.repositories import Account, account_repo
        test_bot = "test_bot_prep"
        test_anchor = "anchor_99999"

        # ضمان وجود الحساب لتلبية Foreign Key
        if not account_repo.get_by_bot_name(test_bot):
            account_repo.create(Account(bot_name=test_bot, username="test_u"))

        # تنظيف مبدئي
        followed_anchor_repo.remove(test_bot, test_anchor)
        self.assertFalse(followed_anchor_repo.exists(test_bot, test_anchor))

        # إنشاء متابعة
        anchor = FollowedAnchor(
            bot_name=test_bot,
            anchor_id=test_anchor,
            anchor_app_id="app_123",
        )
        row_id = followed_anchor_repo.create(anchor)
        self.assertGreater(row_id, 0)
        self.assertTrue(followed_anchor_repo.exists(test_bot, test_anchor))

        # جلب المتابعات للبوت
        anchors = followed_anchor_repo.get_by_bot(test_bot)
        self.assertTrue(any(a.anchor_id == test_anchor for a in anchors))

        # إزالة
        removed = followed_anchor_repo.remove(test_bot, test_anchor)
        self.assertTrue(removed)
        self.assertFalse(followed_anchor_repo.exists(test_bot, test_anchor))

        # تنظيف الحساب
        account_repo.delete(test_bot)

    def test_receive_packet_accepts_public_msg_content(self) -> None:
        # التحقق من أن توقيع receive_packet يقبل public_msg_content دون إثارة TypeError
        import inspect
        sig = inspect.signature(NikoClient.receive_packet)
        self.assertIn("public_msg_content", sig.parameters)


if __name__ == "__main__":
    unittest.main()
