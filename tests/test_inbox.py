"""
tests/test_inbox.py — اختبارات صندوق الرسائل الخاصة (Inbox & Private Messages).

تستخدم قاعدة SQLite مؤقتة داخل الذاكرة لعزل الاختبارات تماماً عن بيانات التشغيل.
"""

from __future__ import annotations

import sqlite3
from typing import Iterator

import pytest
from fastapi.testclient import TestClient

import src.api.routes.chat as chat_module
from src.api.main import app
from src.infrastructure.database import repositories as repositories_module
from src.infrastructure.database.db_manager import DatabaseManager
from src.infrastructure.database.repositories import (
    MAX_MESSAGES_PER_CONVERSATION,
    PrivateMessage,
    PrivateMessageRepository,
)


def _make_in_memory_database() -> DatabaseManager:
    """إنشاء مدير SQLite مؤقت داخل الذاكرة للاختبارات المعزولة."""
    database = object.__new__(DatabaseManager)
    database._db_path = ":memory:"
    database._connection = sqlite3.connect(
        ":memory:",
        timeout=30.0,
        isolation_level=None,
        check_same_thread=False,
    )
    database._connection.row_factory = sqlite3.Row
    database._apply_pragmas()
    database._initialize_schema()
    database._initialized = True
    return database


@pytest.fixture
def inbox_repo(monkeypatch: pytest.MonkeyPatch) -> Iterator[PrivateMessageRepository]:
    """Repository معزول على قاعدة بيانات داخل الذاكرة."""
    database = _make_in_memory_database()
    repo = PrivateMessageRepository()
    monkeypatch.setattr(repositories_module, "db_manager", database)
    monkeypatch.setattr(chat_module, "private_message_repo", repo)
    try:
        yield repo
    finally:
        database.close()


@pytest.fixture
def client(inbox_repo: PrivateMessageRepository) -> Iterator[TestClient]:
    """TestClient يستخدم Repository المؤقت أثناء الاختبار."""
    test_client = TestClient(app)
    yield test_client
    test_client.close()


# ══════════════════════════════════════════════════════════════════════════════
# 1. اختبارات Repository
# ══════════════════════════════════════════════════════════════════════════════

def test_save_and_retrieve_messages(inbox_repo: PrivateMessageRepository):
    """التحقق من حفظ واسترجاع الرسائل الخاصة بشكل تسلسلي صحيح."""
    msg1 = PrivateMessage(
        bot_name="Bot-A",
        direction="in",
        target_uid="user123",
        target_nick="أحمد",
        content="مرحبا بوت",
        is_read=False,
    )
    msg2 = PrivateMessage(
        bot_name="Bot-A",
        direction="out",
        target_uid="user123",
        target_nick="أحمد",
        content="أهلاً بك أحمد",
        is_read=True,
    )
    id1 = inbox_repo.save(msg1)
    id2 = inbox_repo.save(msg2)

    assert id1 > 0
    assert id2 > id1

    # استرجاع رسائل المحادثة
    messages = inbox_repo.get_messages("Bot-A", "user123")
    assert len(messages) == 2
    assert messages[0].content == "مرحبا بوت"
    assert messages[0].direction == "in"
    assert messages[1].content == "أهلاً بك أحمد"
    assert messages[1].direction == "out"


def test_get_conversations_aggregation(inbox_repo: PrivateMessageRepository):
    """التحقق من تجميع قائمة المحادثات وحساب غير المقروء وآخر رسالة."""
    inbox_repo.save(PrivateMessage(
        bot_name="Bot-A",
        direction="in",
        target_uid="user1",
        target_nick="مستخدم 1",
        content="رسالة 1",
        is_read=False,
    ))
    inbox_repo.save(PrivateMessage(
        bot_name="Bot-A",
        direction="in",
        target_uid="user1",
        target_nick="مستخدم 1",
        content="رسالة 2",
        is_read=False,
    ))
    inbox_repo.save(PrivateMessage(
        bot_name="Bot-A",
        direction="out",
        target_uid="user2",
        target_nick="مستخدم 2",
        content="رسالة صادرة فقط",
        is_read=True,
    ))

    convs = inbox_repo.get_conversations("Bot-A")
    assert len(convs) == 2

    c1 = next(c for c in convs if c["target_uid"] == "user1")
    assert c1["unread_count"] == 2
    assert c1["last_content"] == "رسالة 2"

    c2 = next(c for c in convs if c["target_uid"] == "user2")
    assert c2["unread_count"] == 0
    assert c2["last_direction"] == "out"


def test_mark_read(inbox_repo: PrivateMessageRepository):
    """التحقق من تعليم المحادثة كمقروءة وتحديث عداد غير المقروء."""
    inbox_repo.save(PrivateMessage(
        bot_name="Bot-A",
        direction="in",
        target_uid="user1",
        content="رسالة غير مقروءة",
        is_read=False,
    ))
    assert inbox_repo.get_unread_count("Bot-A") == 1

    updated = inbox_repo.mark_read("Bot-A", "user1")
    assert updated == 1
    assert inbox_repo.get_unread_count("Bot-A") == 0


def test_max_messages_cap(inbox_repo: PrivateMessageRepository):
    """التحقق من احترام الحد الأقصى للمحادثة وحذف الأقدم تلقائياً."""
    # ضبط حد صغير للاختبار
    repositories_module.MAX_MESSAGES_PER_CONVERSATION = 5
    try:
        for i in range(8):
            inbox_repo.save(PrivateMessage(
                bot_name="Bot-Cap",
                direction="in",
                target_uid="target-cap",
                content=f"msg-{i}",
            ))

        msgs = inbox_repo.get_messages("Bot-Cap", "target-cap")
        assert len(msgs) == 5
        # يجب أن تبقى آخر 5 رسائل (3, 4, 5, 6, 7)
        assert msgs[0].content == "msg-3"
        assert msgs[-1].content == "msg-7"
    finally:
        repositories_module.MAX_MESSAGES_PER_CONVERSATION = MAX_MESSAGES_PER_CONVERSATION


# ══════════════════════════════════════════════════════════════════════════════
# 2. اختبارات نقاط API
# ══════════════════════════════════════════════════════════════════════════════

def test_api_inbox_receive_and_conversations(client: TestClient, inbox_repo: PrivateMessageRepository):
    """اختبار نقطة استقبال الرسائل ثم استرجاع قائمة المحادثات عبر API."""
    payload = {
        "bot": "Bot-1",
        "from_uid": "998877",
        "from_nick": "فهد",
        "from_avatar": "https://example.com/fahad.jpg",
        "content": "سلام عليكم",
        "msg_type": "text",
    }
    resp = client.post("/api/chat/inbox/receive", json=payload)
    assert resp.status_code == 200
    assert resp.json()["success"] is True

    # التحقق من ظهور المحادثة
    res_convs = client.get("/api/chat/inbox/conversations?bot=Bot-1")
    assert res_convs.status_code == 200
    data = res_convs.json()
    assert data["success"] is True
    assert len(data["conversations"]) == 1
    assert data["conversations"][0]["target_uid"] == "998877"
    assert data["conversations"][0]["target_nick"] == "فهد"
    assert data["conversations"][0]["unread_count"] == 1

    # اختبار إرسال رسالة صادرة عبر receive (لحفظ رسائل RongCloud المباشرة)
    out_payload = {
        "bot": "Bot-1",
        "direction": "out",
        "from_uid": "998877",
        "from_nick": "فهد",
        "content": "وعليكم السلام يا فهد",
        "msg_type": "text",
    }
    resp_out = client.post("/api/chat/inbox/receive", json=out_payload)
    assert resp_out.status_code == 200
    assert resp_out.json()["success"] is True

    # التحقق من رسائل المحادثة
    res_msgs = client.get("/api/chat/inbox/messages?bot=Bot-1&uid=998877")
    assert res_msgs.status_code == 200
    msgs = res_msgs.json()["messages"]
    assert len(msgs) == 2
    assert msgs[0]["direction"] == "in"
    assert msgs[1]["direction"] == "out"
    assert msgs[1]["content"] == "وعليكم السلام يا فهد"


def test_api_inbox_messages_and_mark_read(client: TestClient, inbox_repo: PrivateMessageRepository):
    """اختبار استرجاع رسائل المحادثة وتعليمها كمقروءة عبر API."""
    # إرسال رسالتين
    client.post("/api/chat/inbox/receive", json={
        "bot": "Bot-1",
        "from_uid": "112233",
        "content": "رسالة 1",
    })
    client.post("/api/chat/inbox/receive", json={
        "bot": "Bot-1",
        "from_uid": "112233",
        "content": "رسالة 2",
    })

    # جلب الرسائل
    res = client.get("/api/chat/inbox/messages?bot=Bot-1&uid=112233")
    assert res.status_code == 200
    data = res.json()
    assert data["success"] is True
    assert len(data["messages"]) == 2

    # تعليم كمقروء
    res_read = client.post("/api/chat/inbox/mark_read", json={"bot": "Bot-1", "uid": "112233"})
    assert res_read.status_code == 200
    assert res_read.json()["updated"] == 2

    # التحقق أن غير المقروء أصبح 0
    res_convs = client.get("/api/chat/inbox/conversations?bot=Bot-1")
    assert res_convs.json()["conversations"][0]["unread_count"] == 0


def test_api_chat_presence(client: TestClient, monkeypatch: pytest.MonkeyPatch):
    """اختبار نقطة تحديث التواجد أونلاين /api/chat/presence."""
    from unittest.mock import MagicMock
    from src.infrastructure.client.base_client import AsyncNikoResponse

    mock_client = MagicMock()
    mock_resp = MagicMock()
    mock_resp.ok.return_value = True
    mock_resp.code = 0
    mock_resp.message = "success"
    mock_client.call.return_value = mock_resp

    monkeypatch.setattr(chat_module, "get_default_sender_client", lambda name: mock_client)

    resp = client.post("/api/chat/presence", json={"bot": "Bot-1", "online": 2})
    assert resp.status_code == 200
    assert resp.json()["success"] is True
    mock_client.call.assert_called_once_with(
        "vivalive-anchor",
        "v.a.anchorNotifyOnOrOffLine",
        "anchorNotifyOnOrOffLine",
        {"online": 2},
    )
