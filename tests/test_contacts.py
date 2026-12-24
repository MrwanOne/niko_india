"""
tests/test_contacts.py — اختبارات دفتر جهات الاتصال المحلي.

تستخدم قاعدة SQLite مؤقتة داخل الذاكرة، لذلك لا تلمس بيانات التشغيل الفعلية.
"""

from __future__ import annotations

import sqlite3
from typing import Iterator

import pytest
from fastapi.testclient import TestClient

import src.api.routes.contacts as contacts_module
from src.api.main import app
from src.infrastructure.database import repositories as repositories_module
from src.infrastructure.database.db_manager import DatabaseManager
from src.infrastructure.database.repositories import LocalContact, LocalContactRepository


def _make_in_memory_database() -> DatabaseManager:
    """إنشاء مدير SQLite مؤقت دون المرور على نمط Singleton."""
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
def contact_repo(monkeypatch: pytest.MonkeyPatch) -> Iterator[LocalContactRepository]:
    """Repository معزول على قاعدة بيانات داخل الذاكرة."""
    database = _make_in_memory_database()
    repo = LocalContactRepository()
    monkeypatch.setattr(repositories_module, "db_manager", database)
    monkeypatch.setattr(contacts_module, "_contact_repo", repo)
    try:
        yield repo
    finally:
        database.close()


@pytest.fixture
def client(contact_repo: LocalContactRepository) -> Iterator[TestClient]:
    """TestClient يستخدم Repository المؤقت أثناء الاختبار."""
    test_client = TestClient(app)
    yield test_client
    test_client.close()


def _contact_payload(account_uid: str = "12345678") -> dict[str, object]:
    return {
        "account_uid": account_uid,
        "local_name": "صديقي أحمد",
        "note": "يفضّل التواصل مساءً",
        "app_nickname": "AhmedLive",
        "head_img": "https://example.com/avatar.png",
        "platform_uid": 593722018,
        "user_id": "user-123",
        "app_id": "app-test",
    }


# ─── Repository ─────────────────────────────────────────────────────────────


def test_local_contact_repository_create_get_update_delete(
    contact_repo: LocalContactRepository,
) -> None:
    contact = LocalContact(
        account_uid="900001",
        app_id="app-test",
        local_name="اسم محلي",
        note="ملاحظة",
        app_nickname="App Name",
    )

    contact_id = contact_repo.create(contact)
    assert contact_id > 0

    created = contact_repo.get_by_id(contact_id)
    assert created is not None
    assert created.account_uid == "900001"
    assert created.display_name == "اسم محلي"
    assert created.created_at is not None

    assert contact_repo.update(
        contact_id,
        {"local_name": "الاسم الجديد", "note": "ملاحظة معدلة"},
    )
    updated = contact_repo.get_by_id(contact_id)
    assert updated is not None
    assert updated.local_name == "الاسم الجديد"
    assert updated.note == "ملاحظة معدلة"
    assert updated.created_at == created.created_at

    assert contact_repo.delete(contact_id)
    assert contact_repo.get_by_id(contact_id) is None


def test_local_contact_repository_prevents_duplicate_account_uid(
    contact_repo: LocalContactRepository,
) -> None:
    contact_repo.create(
        LocalContact(account_uid="900002", app_id="app-test", local_name="الأول")
    )

    with pytest.raises(sqlite3.IntegrityError):
        contact_repo.create(
            LocalContact(account_uid="900002", app_id="app-test", local_name="الثاني")
        )


def test_local_contact_repository_searches_local_fields(
    contact_repo: LocalContactRepository,
) -> None:
    contact_repo.create(
        LocalContact(
            account_uid="900003",
            app_id="app-test",
            local_name="عميل مميز",
            note="يشارك كل يوم",
            app_nickname="VIP User",
        )
    )
    contact_repo.create(
        LocalContact(account_uid="900004", app_id="app-test", local_name="شخص عادي")
    )

    assert len(contact_repo.list_all("مميز")) == 1
    assert len(contact_repo.list_all("900004")) == 1
    assert len(contact_repo.list_all("كل يوم")) == 1
    assert len(contact_repo.list_all("")) == 2


# ─── API ────────────────────────────────────────────────────────────────────


def test_contacts_api_create_list_update_delete(client: TestClient) -> None:
    create_response = client.post("/api/contacts", json=_contact_payload())
    assert create_response.status_code == 201
    created = create_response.json()
    assert created["success"] is True
    assert created["contact"]["account_uid"] == "12345678"
    assert created["contact"]["display_name"] == "صديقي أحمد"

    contact_id = created["contact"]["id"]

    list_response = client.get("/api/contacts")
    assert list_response.status_code == 200
    assert len(list_response.json()["contacts"]) == 1

    update_response = client.put(
        f"/api/contacts/{contact_id}",
        json={"local_name": "أحمد المفضل", "note": "ملاحظة نهائية"},
    )
    assert update_response.status_code == 200
    assert update_response.json()["contact"]["local_name"] == "أحمد المفضل"
    assert update_response.json()["contact"]["note"] == "ملاحظة نهائية"

    delete_response = client.delete(f"/api/contacts/{contact_id}")
    assert delete_response.status_code == 200
    assert delete_response.json()["success"] is True
    assert client.get("/api/contacts").json()["contacts"] == []


def test_contacts_api_rejects_duplicate_account_uid(client: TestClient) -> None:
    first = client.post("/api/contacts", json=_contact_payload())
    assert first.status_code == 201

    duplicate = client.post("/api/contacts", json=_contact_payload())
    assert duplicate.status_code == 409
    assert duplicate.json()["success"] is False
    assert duplicate.json()["contact"]["id"] == first.json()["contact"]["id"]


def test_contacts_api_validates_account_uid(client: TestClient) -> None:
    response = client.post(
        "/api/contacts",
        json={"account_uid": "not-a-number", "local_name": "اختبار"},
    )
    assert response.status_code == 422


def test_contacts_api_returns_404_for_unknown_contact(client: TestClient) -> None:
    response = client.delete("/api/contacts/999999")
    assert response.status_code == 404
    assert response.json()["success"] is False


def test_contacts_api_search_filters_contacts(client: TestClient) -> None:
    client.post("/api/contacts", json=_contact_payload("111111"))
    client.post(
        "/api/contacts",
        json={
            "account_uid": "222222",
            "local_name": "صديق آخر",
            "note": "ملاحظة قابلة للبحث",
            "app_id": "app-test",
        },
    )

    response = client.get("/api/contacts", params={"search": "قابلة للبحث"})
    assert response.status_code == 200
    contacts = response.json()["contacts"]
    assert len(contacts) == 1
    assert contacts[0]["account_uid"] == "222222"


def test_dashboard_exposes_local_contacts_tab(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert 'id="tab-contacts"' in response.text
    assert "js/contacts.js" in response.text
    assert 'id="btn-save-local-contact"' in response.text
