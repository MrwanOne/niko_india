"""
src/api/routes/contacts.py — دفتر جهات الاتصال المحلي المشترك.

توفر هذه النقاط CRUD محلياً بالكامل على SQLite. لا تُرسل الملاحظات أو
الأسماء المحلية إلى خادم Niko، ولا تُنفّذ أي عمليات شبكة أثناء إدارة القائمة.
"""

from __future__ import annotations

import sqlite3
from typing import Annotated, Any

from fastapi import APIRouter, Path, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, field_validator

from config.settings import settings
from niko_client import AR_APP_ID_PRO
from src.api.routes.logs import log_event
from src.infrastructure.database.repositories import LocalContact, LocalContactRepository
from src.utils.logger import logger

router = APIRouter(tags=["contacts"])

# حدود قابلة للضبط من config/settings.yaml ومتغيرات البيئة NIKO_CONTACTS__*
_MAX_ACCOUNT_UID_LENGTH = int(settings.get("contacts.max_account_uid_length", 32))
_MAX_LOCAL_NAME_LENGTH = int(settings.get("contacts.max_local_name_length", 80))
_MAX_NOTE_LENGTH = int(settings.get("contacts.max_note_length", 500))
_MAX_APP_NICKNAME_LENGTH = int(settings.get("contacts.max_app_nickname_length", 120))
_MAX_HEAD_IMG_LENGTH = int(settings.get("contacts.max_head_img_length", 2048))
_MAX_USER_ID_LENGTH = int(settings.get("contacts.max_user_id_length", 128))
_MAX_APP_ID_LENGTH = int(settings.get("contacts.max_app_id_length", 128))
_MAX_SEARCH_LENGTH = int(settings.get("contacts.max_search_length", 100))

_contact_repo = LocalContactRepository()


class ContactCreateRequest(BaseModel):
    """بيانات إنشاء جهة اتصال محلية."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    account_uid: str = Field(min_length=1, max_length=_MAX_ACCOUNT_UID_LENGTH)
    local_name: str = Field(default="", max_length=_MAX_LOCAL_NAME_LENGTH)
    note: str = Field(default="", max_length=_MAX_NOTE_LENGTH)
    app_nickname: str = Field(default="", max_length=_MAX_APP_NICKNAME_LENGTH)
    head_img: str = Field(default="", max_length=_MAX_HEAD_IMG_LENGTH)
    platform_uid: int | None = Field(default=None, ge=0)
    user_id: str = Field(default="", max_length=_MAX_USER_ID_LENGTH)
    app_id: str = Field(default="", max_length=_MAX_APP_ID_LENGTH)

    @field_validator("account_uid")
    @classmethod
    def validate_account_uid(cls, value: str) -> str:
        """قبول رقم الحساب الرقمي فقط وتوحيد صيغته."""
        normalized = value.strip()
        if not normalized.isdigit():
            raise ValueError("رقم الحساب يجب أن يحتوي على أرقام فقط")
        return normalized

    @field_validator("head_img")
    @classmethod
    def validate_head_img(cls, value: str) -> str:
        """السماح فقط بروابط HTTP(S) الآمنة للصور المخزنة محلياً."""
        normalized = value.strip()
        if normalized and not normalized.startswith(("http://", "https://")):
            raise ValueError("رابط الصورة يجب أن يبدأ بـ http:// أو https://")
        return normalized


class ContactUpdateRequest(BaseModel):
    """الحقول القابلة للتعديل بعد إنشاء جهة الاتصال."""

    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    local_name: str | None = Field(default=None, max_length=_MAX_LOCAL_NAME_LENGTH)
    note: str | None = Field(default=None, max_length=_MAX_NOTE_LENGTH)
    app_nickname: str | None = Field(default=None, max_length=_MAX_APP_NICKNAME_LENGTH)
    head_img: str | None = Field(default=None, max_length=_MAX_HEAD_IMG_LENGTH)
    platform_uid: int | None = Field(default=None, ge=0)
    user_id: str | None = Field(default=None, max_length=_MAX_USER_ID_LENGTH)
    app_id: str | None = Field(default=None, max_length=_MAX_APP_ID_LENGTH)

    @field_validator("head_img")
    @classmethod
    def validate_head_img(cls, value: str | None) -> str | None:
        """التحقق من رابط الصورة عند التحديث."""
        if value is None:
            return None
        normalized = value.strip()
        if normalized and not normalized.startswith(("http://", "https://")):
            raise ValueError("رابط الصورة يجب أن يبدأ بـ http:// أو https://")
        return normalized


class ContactOut(BaseModel):
    """الشكل العام لجهة الاتصال في استجابات API."""

    id: int
    account_uid: str
    platform_uid: int | None
    user_id: str
    app_id: str
    local_name: str
    note: str
    app_nickname: str
    head_img: str
    display_name: str
    created_at: str | None
    updated_at: str | None


class ContactListResponse(BaseModel):
    success: bool
    contacts: list[ContactOut]


class ContactMutationResponse(BaseModel):
    success: bool
    message: str
    contact: ContactOut


class ContactDeleteResponse(BaseModel):
    success: bool
    message: str


def _error_response(
    status_code: int,
    message: str,
    **extra: Any,
) -> JSONResponse:
    """إنشاء خطأ متسق مع بقية واجهات لوحة التحكم."""
    payload: dict[str, Any] = {"success": False, "message": message}
    payload.update(extra)
    return JSONResponse(status_code=status_code, content=payload)


def _normalize_app_id(app_id: str | None) -> str:
    """تحديد معرف التطبيق عند عدم وجوده في الطلب."""
    normalized = str(app_id or "").strip()
    return normalized or AR_APP_ID_PRO


@router.get("/contacts", response_model=ContactListResponse)
def api_contacts_list(
    search: Annotated[str, Query(max_length=_MAX_SEARCH_LENGTH)] = "",
) -> dict[str, Any]:
    """جلب جهات الاتصال المحلية، مع بحث حرفي داخل البيانات المخزنة."""
    try:
        contacts = _contact_repo.list_all(search=search)
        return {
            "success": True,
            "contacts": [contact.to_dict() for contact in contacts],
        }
    except Exception as exc:
        logger.exception("خطأ أثناء جلب جهات الاتصال المحلية")
        return _error_response(500, f"تعذر جلب جهات الاتصال: {exc}")  # type: ignore[return-value]


@router.post("/contacts", response_model=ContactMutationResponse, status_code=201)
def api_contact_create(payload: ContactCreateRequest) -> dict[str, Any]:
    """إضافة جهة اتصال محلية جديدة."""
    app_id = _normalize_app_id(payload.app_id)
    existing = _contact_repo.get_by_account_uid(payload.account_uid, app_id)
    if existing is not None:
        return _error_response(  # type: ignore[return-value]
            409,
            "جهة الاتصال بهذا رقم الحساب موجودة بالفعل",
            contact=existing.to_dict(),
        )

    contact = LocalContact(
        account_uid=payload.account_uid,
        platform_uid=payload.platform_uid,
        user_id=payload.user_id,
        app_id=app_id,
        local_name=payload.local_name,
        note=payload.note,
        app_nickname=payload.app_nickname,
        head_img=payload.head_img,
    )

    try:
        contact_id = _contact_repo.create(contact)
        created = _contact_repo.get_by_id(contact_id)
        if created is None:
            return _error_response(500, "تمت الإضافة لكن تعذر قراءة السجل الجديد")  # type: ignore[return-value]

        message = f"تمت إضافة جهة الاتصال [{created.display_name}] محلياً"
        log_event(f"📇 {message}")
        logger.info(message)
        return {
            "success": True,
            "message": message,
            "contact": created.to_dict(),
        }
    except sqlite3.IntegrityError:
        logger.warning(f"محاولة إضافة جهة اتصال محلية مكررة: {payload.account_uid}")
        return _error_response(409, "جهة الاتصال برقم الحساب هذا موجودة بالفعل")  # type: ignore[return-value]
    except Exception as exc:
        logger.exception("خطأ أثناء إضافة جهة اتصال محلية")
        return _error_response(500, f"تعذر إضافة جهة الاتصال: {exc}")  # type: ignore[return-value]


@router.put("/contacts/{contact_id}", response_model=ContactMutationResponse)
def api_contact_update(
    contact_id: Annotated[int, Path(gt=0)],
    payload: ContactUpdateRequest,
) -> dict[str, Any]:
    """تعديل الاسم المحلي والملاحظة والبيانات التقنية المحفوظة."""
    try:
        existing = _contact_repo.get_by_id(contact_id)
        if existing is None:
            return _error_response(404, "جهة الاتصال غير موجودة")  # type: ignore[return-value]

        updates = payload.model_dump(exclude_unset=True)
        for key in ("local_name", "note", "app_nickname", "head_img", "user_id"):
            if key in updates and updates[key] is None:
                updates[key] = ""
        if "app_id" in updates:
            updates["app_id"] = _normalize_app_id(updates["app_id"])

        if updates and not _contact_repo.update(contact_id, updates):
            return _error_response(409, "تعذر تحديث جهة الاتصال")  # type: ignore[return-value]

        updated = _contact_repo.get_by_id(contact_id)
        if updated is None:
            return _error_response(404, "جهة الاتصال غير موجودة بعد التحديث")  # type: ignore[return-value]

        message = f"تم تحديث جهة الاتصال [{updated.display_name}]"
        log_event(f"✏️ {message}")
        logger.info(message)
        return {
            "success": True,
            "message": message,
            "contact": updated.to_dict(),
        }
    except sqlite3.IntegrityError:
        logger.warning(f"محاولة تحديث جهة اتصال إلى UID مكرر: {contact_id}")
        return _error_response(409, "يوجد بالفعل جهة اتصال برقم الحساب هذا في التطبيق نفسه")  # type: ignore[return-value]
    except Exception as exc:
        logger.exception("خطأ أثناء تحديث جهة اتصال محلية")
        return _error_response(500, f"تعذر تحديث جهة الاتصال: {exc}")  # type: ignore[return-value]


@router.delete("/contacts/{contact_id}", response_model=ContactDeleteResponse)
def api_contact_delete(
    contact_id: Annotated[int, Path(gt=0)],
) -> dict[str, Any]:
    """حذف جهة اتصال محلية."""
    try:
        existing = _contact_repo.get_by_id(contact_id)
        if existing is None:
            return _error_response(404, "جهة الاتصال غير موجودة")  # type: ignore[return-value]

        if not _contact_repo.delete(contact_id):
            return _error_response(409, "تعذر حذف جهة الاتصال")  # type: ignore[return-value]

        message = f"تم حذف جهة الاتصال [{existing.display_name}]"
        log_event(f"🗑️ {message}")
        logger.info(message)
        return {
            "success": True,
            "message": message,
        }
    except Exception as exc:
        logger.exception("خطأ أثناء حذف جهة اتصال محلية")
        return _error_response(500, f"تعذر حذف جهة الاتصال: {exc}")  # type: ignore[return-value]
