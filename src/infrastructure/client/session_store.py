"""
src/infrastructure/client/session_store.py — P2-6: Session Persistence
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
حفظ واسترداد حالة جلسة كل بوت في SQLite (بدلاً من ملفات JSON المتقلبة).

ما تحفظه الجلسة:
  • token — رمز المصادقة الحالي
  • user_id — معرف المستخدم (string)
  • uid — معرف رقمي
  • app_id — هوية التطبيق
  • current_room_id — الغرفة المفتوحة حالياً (إن وجدت)
  • extra — أي بيانات إضافية (dict اختياري للتوسع مستقبلاً)

دورة الحياة:
  1. load(bot_name) → dict | None — استرداد عند بدء التشغيل
  2. save(bot_name, state_dict)   — حفظ عند الإغلاق النظيف
  3. delete(bot_name)             — حذف الجلسة (عند انتهاء صلاحية التوكن)

التكامل مع AsyncNikoClient:
  - open()  يستدعي load() لاسترداد آخر حالة محفوظة
  - close() يستدعي save() لحفظ الحالة الحالية
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
"""

from __future__ import annotations

import json
from datetime import datetime, timezone, timedelta
from typing import Any, Optional

from src.utils.logger import logger
from src.infrastructure.database.repositories import Session, session_repo


# ─── حقول الجلسة المُعرَّفة ────────────────────────────────────────────────

# مدة صلاحية الجلسة المحفوظة بالأيام (قابل للتخصيص من settings.yaml مستقبلاً)
_SESSION_TTL_DAYS: int = 30

# حقول إلزامية يجب أن تكون موجودة في dict الجلسة
_REQUIRED_FIELDS: tuple[str, ...] = ("token", "user_id", "uid")


def _now_iso() -> str:
    """يعيد الوقت الحالي بتنسيق ISO 8601 (UTC)."""
    return datetime.now(timezone.utc).isoformat()


def _expiry_iso(days: int = _SESSION_TTL_DAYS) -> str:
    """يحسب تاريخ انتهاء الصلاحية (now + days)."""
    return (datetime.now(timezone.utc) + timedelta(days=days)).isoformat()


def _is_expired(expires_at: Optional[str]) -> bool:
    """يتحقق إذا كانت الجلسة منتهية الصلاحية."""
    if not expires_at:
        return False  # لا تاريخ انتهاء = لا تنتهي
    try:
        exp = datetime.fromisoformat(expires_at)
        # ضمان أن الكائن timezone-aware
        if exp.tzinfo is None:
            exp = exp.replace(tzinfo=timezone.utc)
        return datetime.now(timezone.utc) > exp
    except (ValueError, TypeError):
        return False


# ─── SessionStore ───────────────────────────────────────────────────────────

class SessionStore:
    """
    مدير حفظ واسترداد جلسات البوتات في SQLite.

    يعمل كطبقة وسيطة بين AsyncNikoClient وSessionRepository،
    ويتعامل مع التسلسل (JSON) وفحص صلاحية الجلسات.

    Attributes:
        _repo: مستودع الجلسات المستخدم (SessionRepository).
    """

    def __init__(self) -> None:
        """تهيئة المتجر باستخدام session_repo المشترك."""
        self._repo = session_repo

    # ── القراءة ──────────────────────────────────────────────────────────────

    def load(self, bot_name: str) -> Optional[dict[str, Any]]:
        """
        استرداد حالة الجلسة المحفوظة لبوت معين من SQLite.

        يتحقق من صلاحية الجلسة قبل إعادتها — جلسات منتهية الصلاحية
        تُحذف تلقائياً وتُعاد None.

        Args:
            bot_name: اسم البوت (مفتاح البحث في جدول sessions).

        Returns:
            dict يحتوي على حالة الجلسة، أو None إذا لم توجد أو انتهت.
        """
        try:
            record = self._repo.get_by_bot_name(bot_name)
            if record is None:
                logger.debug(
                    "SessionStore: لا توجد جلسة محفوظة",
                    bot=bot_name,
                )
                return None

            # فحص انتهاء الصلاحية
            if _is_expired(record.expires_at):
                logger.info(
                    "SessionStore: جلسة منتهية الصلاحية — جارٍ الحذف",
                    bot=bot_name,
                    expired_at=record.expires_at,
                )
                self.delete(bot_name)
                return None

            # فك تسلسل JSON
            state = json.loads(record.session_data)
            if not isinstance(state, dict):
                logger.warning(
                    "SessionStore: بيانات الجلسة غير صالحة (ليست dict)",
                    bot=bot_name,
                )
                return None

            logger.info(
                "SessionStore: تم تحميل الجلسة",
                bot=bot_name,
                has_token=bool(state.get("token")),
                room_id=state.get("current_room_id"),
            )
            return state

        except json.JSONDecodeError as e:
            logger.error(
                "SessionStore: فشل تحليل JSON للجلسة",
                bot=bot_name,
                error=str(e),
            )
            return None
        except Exception as e:
            logger.error(
                "SessionStore: خطأ غير متوقع أثناء تحميل الجلسة",
                bot=bot_name,
                error=str(e),
            )
            return None

    # ── الكتابة ──────────────────────────────────────────────────────────────

    def save(
        self,
        bot_name: str,
        state: dict[str, Any],
        ttl_days: int = _SESSION_TTL_DAYS,
    ) -> bool:
        """
        حفظ حالة الجلسة الحالية للبوت في SQLite.

        يستخدم upsert — إدراج إذا لم توجد، تحديث إذا وجدت.
        الحالة تُسلسَل كـ JSON.

        Args:
            bot_name: اسم البوت.
            state:    قاموس حالة الجلسة (يجب أن يحتوي على token + user_id + uid).
            ttl_days: مدة صلاحية الجلسة بالأيام (افتراضي 30 يوماً).

        Returns:
            True عند النجاح، False عند الفشل.
        """
        # التحقق من الحقول الإلزامية
        missing = [f for f in _REQUIRED_FIELDS if not state.get(f)]
        if missing:
            logger.warning(
                "SessionStore: حقول إلزامية مفقودة — لن يتم الحفظ",
                bot=bot_name,
                missing=missing,
            )
            return False

        try:
            session_data = json.dumps(state, ensure_ascii=False)
            record = Session(
                bot_name=bot_name,
                session_data=session_data,
                expires_at=_expiry_iso(ttl_days),
            )
            self._repo.upsert(record)
            logger.info(
                "SessionStore: تم حفظ الجلسة",
                bot=bot_name,
                room_id=state.get("current_room_id"),
                expires_at=record.expires_at,
            )
            return True
        except Exception as e:
            logger.error(
                "SessionStore: فشل حفظ الجلسة",
                bot=bot_name,
                error=str(e),
            )
            return False

    # ── الحذف ────────────────────────────────────────────────────────────────

    def delete(self, bot_name: str) -> bool:
        """
        حذف جلسة البوت من SQLite.

        يُستخدم عند:
          • انتهاء صلاحية التوكن (HTTP 401)
          • طلب إعادة تسجيل الدخول يدوياً
          • جلسة فاسدة لا يمكن استخدامها

        Args:
            bot_name: اسم البوت.

        Returns:
            True إذا تم الحذف فعلاً، False إذا لم توجد الجلسة.
        """
        try:
            result = self._repo.delete(bot_name)
            if result:
                logger.info("SessionStore: تم حذف الجلسة", bot=bot_name)
            else:
                logger.debug("SessionStore: لا توجد جلسة للحذف", bot=bot_name)
            return result
        except Exception as e:
            logger.error(
                "SessionStore: فشل حذف الجلسة",
                bot=bot_name,
                error=str(e),
            )
            return False

    # ── مساعد: قراءة حقل واحد ────────────────────────────────────────────────

    def get_field(self, bot_name: str, field: str, default: Any = None) -> Any:
        """
        استرداد حقل محدد من جلسة البوت.

        مساعد لتجنب تحميل الجلسة كاملاً عند الحاجة لحقل واحد فقط.

        Args:
            bot_name: اسم البوت.
            field:    اسم الحقل المطلوب (مثل \"token\", \"current_room_id\").
            default:  القيمة الافتراضية إذا لم يوجد الحقل.

        Returns:
            قيمة الحقل أو default.
        """
        state = self.load(bot_name)
        if state is None:
            return default
        return state.get(field, default)

    def has_valid_session(self, bot_name: str) -> bool:
        """
        يتحقق إذا كان للبوت جلسة صالحة (غير منتهية وتحتوي على token).

        Args:
            bot_name: اسم البوت.

        Returns:
            True إذا توجد جلسة صالحة.
        """
        state = self.load(bot_name)
        return state is not None and bool(state.get("token"))


# ─── singleton مشترك للاستخدام العام ────────────────────────────────────────

session_store = SessionStore()
"""
SessionStore singleton — استورده في أي مكان تحتاج فيه لحفظ/تحميل الجلسات.

مثال:
    from src.infrastructure.client.session_store import session_store
    state = session_store.load(\"bot1\")
"""


# ─── دوال مساعدة على مستوى الموديول ─────────────────────────────────────────

def build_session_state(client: Any) -> dict[str, Any]:
    """
    يبني dict حالة الجلسة من كائن AsyncNikoClient.

    يُستخدم داخل close() لتجميع حالة البوت الحالية.

    Args:
        client: كائن AsyncNikoClient.

    Returns:
        dict يمثل حالة الجلسة القابلة للتسلسل.
    """
    return {
        "token":           client.token,
        "user_id":         client.user_id,
        "uid":             client.uid,
        "app_id":          client.app_id,
        "current_room_id": client.current_room_id,
        "nickname":        client.nickname,
        "head_img":        client.head_img,
        "country_code":    client.country_code,
        "sex":             client.sex,
        "display_id":      client.display_id,
        "saved_at":        _now_iso(),
    }


def restore_session_state(client: Any, state: dict[str, Any]) -> None:
    """
    يُطبّق dict حالة الجلسة على كائن AsyncNikoClient.

    يُستخدم داخل open() لاسترداد الحالة المحفوظة.
    يتجاهل الحقول غير المعروفة بأمان.

    Args:
        client: كائن AsyncNikoClient المراد تحديثه.
        state:  dict حالة الجلسة المُسترَد من SQLite.
    """
    if state.get("token"):
        client.token = str(state["token"])
    if state.get("user_id"):
        client.user_id = str(state["user_id"])
    if state.get("uid"):
        client.uid = int(state["uid"])
    if state.get("app_id"):
        client.app_id = str(state["app_id"])
    if state.get("current_room_id"):
        client.current_room_id = str(state["current_room_id"])
    if state.get("nickname"):
        client.nickname = str(state["nickname"])
    if state.get("head_img") is not None:
        client.head_img = str(state["head_img"])
    if state.get("country_code"):
        client.country_code = str(state["country_code"])
    if state.get("sex") is not None:
        client.sex = int(state["sex"])
    if state.get("display_id") is not None:
        client.display_id = int(state["display_id"])

    logger.info(
        "SessionStore: تم استرداد حالة الجلسة",
        bot=getattr(client, "name", "?"),
        token_ok=bool(client.token),
        room=client.current_room_id,
    )
