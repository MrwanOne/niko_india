"""
src/domain/account_pool.py
إدارة أسطول الحسابات وتوزيع الكتائب الذكية (Phase 3 — P3-1).
يوفر تخصيصاً ديناميكياً للكتائب، عزلاً آمناً للحسابات المتعثرة، وإدارة متزامنة للجلسات.
"""

from __future__ import annotations

import asyncio
import json
import os
import random
from typing import Any, Optional

from config.settings import get
from src.infrastructure.client.base_client import AsyncNikoClient
from src.infrastructure.client.session_store import session_store, restore_session_state
from src.utils.logger import logger


class AccountPool:
    """
    مدير أسطول الحسابات (Account Pool).
    يدير كائنات AsyncNikoClient بالكامل:
    - تحميل الحسابات وتكوينها
    - اختيار الكتائب بحسب قيمة الحقيبة (Dynamic Squad Sizing)
    - عزل الحسابات المنتهية أو المحظورة تلقائياً
    - فتح وإغلاق الجلسات بشكل جماعي آمن
    """

    def __init__(self) -> None:
        self._clients: dict[str, AsyncNikoClient] = {}
        self._isolated: dict[str, str] = {}  # bot_name -> سبب العزل
        self._configs: dict[str, dict] = {}
        self._selected_names: set[str] = set()  # الحسابات المحددة صراحة في سطر الأوامر إن وجدت
        self._lock = asyncio.Lock()

    # ── التحميل والتهيئة ─────────────────────────────────────────────────────

    async def load(
        self,
        accounts_file: Optional[str] = None,
        *bot_names: str,
    ) -> None:
        """
        تحميل الحسابات من ملف accounts.json وتهيئة عملاء AsyncNikoClient.

        Args:
            accounts_file: مسار ملف الحسابات (افتراضياً من settings.yaml).
            *bot_names: أسماء حسابات معينة لاقتصار التحميل عليها (اختياري).
        """
        path = accounts_file or get("paths.accounts_file", "accounts.json")
        if not os.path.isabs(path):
            # البحث بالنسبة للمجلد الجذري للمشروع
            project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            path = os.path.join(project_root, path)

        if not os.path.exists(path):
            raise FileNotFoundError(f"ملف الحسابات غير موجود: {path}")

        def _read_file() -> dict:
            with open(path, "r", encoding="utf-8") as f:
                return json.load(f)

        data = await asyncio.to_thread(_read_file)
        raw_accounts = data.get("accounts", {})

        selected_names = set(a.lower() for a in bot_names if a.strip())
        self._selected_names = selected_names

        async with self._lock:
            self._clients.clear()
            self._isolated.clear()
            self._configs.clear()

            for name, cfg in raw_accounts.items():
                name_lower = name.lower()
                if selected_names and name_lower not in selected_names:
                    continue

                if not cfg.get("enabled", True):
                    continue

                self._configs[name] = cfg
                client = AsyncNikoClient(name=name, cfg=cfg)
                self._clients[name] = client

            logger.info(
                "AccountPool: تم تحميل الحسابات بنجاح",
                total=len(self._clients),
                bots=list(self._clients.keys()),
            )

        # مزامنة الحسابات النشطة مع جدول accounts في SQLite لمنع أي خطأ Foreign Key
        def _sync_accounts_to_db():
            from src.infrastructure.database.db_manager import db_manager
            with db_manager.transaction() as conn:
                for bname, c in self._clients.items():
                    conn.execute(
                        """
                        INSERT INTO accounts (bot_name, user_id, token, app_id, device_id, is_active)
                        VALUES (?, ?, ?, ?, ?, 1)
                        ON CONFLICT(bot_name) DO UPDATE SET
                            user_id=excluded.user_id,
                            token=excluded.token,
                            app_id=excluded.app_id,
                            device_id=excluded.device_id,
                            is_active=1,
                            updated_at=datetime('now')
                        """,
                        (bname, getattr(c, "uid", ""), getattr(c, "token", ""), getattr(c, "app_id", ""), getattr(c, "device_id", "")),
                    )
        try:
            await asyncio.to_thread(_sync_accounts_to_db)
        except Exception as e:
            logger.debug("AccountPool: تعذر مزامنة الحسابات في SQLite", error=str(e))

    async def sync_new_accounts(self, accounts_file: Optional[str] = None) -> list[str]:
        """
        فحص ملف accounts.json وضم أي حسابات جديدة للأسطول تلقائياً أثناء التشغيل (Live Hot-Reload).

        Returns:
            list[str]: أسماء البوتات الجديدة التي تم ضمها للأسطول بنجاح.
        """
        path = accounts_file or get("paths.accounts_file", "accounts.json")
        if not os.path.isabs(path):
            project_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
            path = os.path.join(project_root, path)

        if not os.path.exists(path):
            return []

        def _read_file() -> dict:
            try:
                with open(path, "r", encoding="utf-8") as f:
                    return json.load(f)
            except Exception:
                return {}

        data = await asyncio.to_thread(_read_file)
        raw_accounts = data.get("accounts", {})
        if not raw_accounts:
            return []

        # إذا قام المستخدم بتحديد حسابات معينة صراحة في سطر الأوامر (CLI Whitelist):
        # يقتصر العمل حصرياً على ما حدده ولا يتم ضم بقية الحسابات غير المختارة
        if self._selected_names:
            return []

        new_clients: dict[str, AsyncNikoClient] = {}
        disabled_names: list[str] = []

        async with self._lock:
            for name, cfg in raw_accounts.items():
                name_lower = name.lower()
                if name_lower.startswith("bot_test"):
                    continue

                is_enabled = cfg.get("enabled", True)
                if is_enabled:
                    if name not in self._clients:
                        c = AsyncNikoClient(name=name, cfg=cfg)
                        new_clients[name] = c
                        self._configs[name] = cfg
                else:
                    if name in self._clients:
                        disabled_names.append(name)

            for dname in disabled_names:
                c = self._clients.pop(dname, None)
                self._configs.pop(dname, None)
                if c:
                    asyncio.create_task(c.close())
                logger.info("AccountPool: تم استبعاد حساب معطل من الأسطول", bot=dname)

            for n, c in new_clients.items():
                self._clients[n] = c

        if not new_clients:
            return []

        open_tasks = [c.open() for c in new_clients.values()]
        await asyncio.gather(*open_tasks, return_exceptions=True)

        def _sync_new_to_db():
            from src.infrastructure.database.db_manager import db_manager
            with db_manager.transaction() as conn:
                for bname, c in new_clients.items():
                    conn.execute(
                        """
                        INSERT INTO accounts (bot_name, user_id, token, app_id, device_id, is_active)
                        VALUES (?, ?, ?, ?, ?, 1)
                        ON CONFLICT(bot_name) DO UPDATE SET
                            user_id=excluded.user_id,
                            token=excluded.token,
                            app_id=excluded.app_id,
                            device_id=excluded.device_id,
                            is_active=1,
                            updated_at=datetime('now')
                        """,
                        (bname, getattr(c, "uid", ""), getattr(c, "token", ""), getattr(c, "app_id", ""), getattr(c, "device_id", "")),
                    )
        try:
            await asyncio.to_thread(_sync_new_to_db)
        except Exception as e:
            logger.debug("AccountPool: تعذر مزامنة الحسابات الجديدة في SQLite", error=str(e))

        logger.info(
            "AccountPool: تم رصد وضم حسابات جديدة للأسطول تلقائياً (Hot-Reload)",
            new_bots=list(new_clients.keys()),
            total=len(self._clients),
        )
        return list(new_clients.keys())

    # ── إدارة دورة حياة الجلسات ──────────────────────────────────────────────

    async def open_all(self) -> None:
        """فتح جلسات HTTP لجميع الحسابات النشطة بالتوازي."""
        async with self._lock:
            tasks = [client.open() for client in self._clients.values()]
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
                logger.info("AccountPool: تم فتح جميع جلسات الأسطول", count=len(tasks))

    async def close_all(self) -> None:
        """إغلاق جميع الجلسات وحفظ حالتها في SQLite بالتوازي."""
        async with self._lock:
            tasks = [client.close() for client in self._clients.values()]
            if tasks:
                await asyncio.gather(*tasks, return_exceptions=True)
                logger.info("AccountPool: تم إغلاق جميع جلسات الأسطول وحفظ حالتها", count=len(tasks))

    # ── تخصيص الكتائب وتحديد الحجم ───────────────────────────────────────────

    def get_squad(
        self,
        size: int,
        shuffle: bool = True,
        exclude: Optional[set[str]] = None,
    ) -> list[AsyncNikoClient]:
        """
        تخصيص كتيبة من الحسابات النشطة (غير المعزولة).

        Args:
            size: حجم الكتيبة المطلوب.
            shuffle: هل يتم خلط الترتيب عشوائياً (لمنع تصدر نفس الحساب دائماً)؟
            exclude: أسماء حسابات مستثناة مؤقتاً (مثلاً: حسابات تعمل في غرفة أخرى).
        """
        excluded = exclude or set()
        available = [
            client for name, client in self._clients.items()
            if name not in self._isolated and name not in excluded
        ]

        if not available:
            return []

        target_size = min(size, len(available))
        if shuffle:
            selected = random.sample(available, target_size)
        else:
            selected = available[:target_size]

        return selected

    def determine_squad_size(self, amount: int, is_rain: bool = False) -> int:
        """
        تحديد حجم الكتيبة الذكي بناءً على قيمة الحقيبة لتجنب كشف البوتات (Dynamic Squad Sizing):
        - مطر الكوينز أو حقائب ضخمة (>= 2000): القوة الكاملة (14 بوتاً).
        - حقائب متوسطة (500 إلى 1500): كتيبة متوسطة (7 إلى 8 بوتات).
        - حقائب خفيفة (< 500): كتيبة خفيفة (5 إلى 7 بوتات).
        """
        active_count = self.active_count
        if active_count == 0:
            return 0

        # جلب الإعدادات من settings.yaml
        small_size  = int(get("sniper.squad_size_small", 5))
        medium_size = int(get("sniper.squad_size_medium", 8))
        full_size   = int(get("sniper.squad_size_full", 14))

        if is_rain or amount >= 2000 or active_count <= 8:
            return min(full_size, active_count)

        if amount < 500:
            size = random.randint(small_size, min(small_size + 2, active_count))
            return min(size, active_count)

        if amount <= 1500:
            size = random.randint(min(medium_size - 1, active_count), min(medium_size, active_count))
            return min(size, active_count)

        return min(full_size, active_count)

    # ── عزل وإعادة تفعيل الحسابات ───────────────────────────────────────────

    def isolate(self, bot_name: str, reason: str) -> None:
        """عزل حساب متعثر أو منتهي الصلاحية لمنع استخدامه في الكتائب."""
        if bot_name in self._clients:
            self._isolated[bot_name] = reason
            logger.warning(
                "AccountPool: تم عزل الحساب",
                bot=bot_name,
                reason=reason,
                remaining_active=self.active_count,
            )

    def reactivate(self, bot_name: str) -> bool:
        """إلغاء عزل حساب بعد معالجة المشكلة أو تجديد الجلسة."""
        if bot_name in self._isolated:
            del self._isolated[bot_name]
            logger.info("AccountPool: تمت إعادة تنشيط الحساب", bot=bot_name)
            return True
        return False

    def is_isolated(self, bot_name: str) -> bool:
        """هل الحساب معزول حالياً؟"""
        return bot_name in self._isolated

    def get_client(self, bot_name: str) -> Optional[AsyncNikoClient]:
        """جلب عميل محدد بالاسم."""
        return self._clients.get(bot_name)

    # ── الخصائص والتقارير ────────────────────────────────────────────────────

    @property
    def active_clients(self) -> list[AsyncNikoClient]:
        """قائمة بجميع الحسابات النشطة (غير المعزولة)."""
        return [c for name, c in self._clients.items() if name not in self._isolated]

    @property
    def isolated_clients(self) -> dict[str, str]:
        """قاموس بأسماء الحسابات المعزولة وأسباب عزلها."""
        return dict(self._isolated)

    @property
    def total_count(self) -> int:
        """إجمالي عدد الحسابات المحملة."""
        return len(self._clients)

    @property
    def active_count(self) -> int:
        """عدد الحسابات المتاحة للاقتناص حالياً."""
        return len(self._clients) - len(self._isolated)

    def status_report(self) -> dict[str, Any]:
        """تقرير بحالة الأسطول والبروكسيات المستخدمة ومراقب الصحة."""
        return {
            "total": self.total_count,
            "active": self.active_count,
            "isolated": self.isolated_clients,
            "health_monitor_running": getattr(self, "_health_monitor_running", False),
            "bots": [
                {
                    "name": name,
                    "uid": c.uid,
                    "status": "isolated" if name in self._isolated else "active",
                    "reason": self._isolated.get(name, ""),
                    "proxy": bool(c._proxy),
                }
                for name, c in self._clients.items()
            ],
        }

    # ── الفحص الصحي والاسترداد التلقائي للتوكنات (P3-6) ──────────────────────

    async def check_bot_health(self, bot_name: str) -> dict[str, Any]:
        """
        فحص صحة حساب محدد:
        - استدعاء get_balance() للتحقق من صلاحية التوكن والاتصال.
        - إذا انتهت صلاحية التوكن أو فشل الطلب بكود 401، يتم عزل الحساب تلقائياً.
        - إذا نجح الفحص وكان الحساب معزولاً بسبب تلف مؤقت، تتم إعادة تنشيطه.
        """
        client = self._clients.get(bot_name)
        if not client:
            return {"status": "not_found", "bot": bot_name}

        isolate_on_fail = bool(get("token_recovery.isolate_on_failure", True))

        try:
            if client._session is None:
                await client.open()

            resp = await client.get_balance()
            if resp.ok():
                # إذا كان معزولاً لسبب صحي، أعد تنشيطه
                if self.is_isolated(bot_name) and self._isolated[bot_name] in ("token_expired", "health_failed", "unhealthy"):
                    self.reactivate(bot_name)
                coins = int((resp.data or {}).get("coinNum", 0) or 0)
                return {"status": "healthy", "bot": bot_name, "code": resp.code, "coins": coins}

            msg_lower = str(resp.message).lower()
            if resp.code in (401, 10001, 3000000) or "token" in msg_lower or "expire" in msg_lower or "auth" in msg_lower:
                reason = "token_expired"
            elif client._breaker.is_open:
                reason = "breaker_open"
            else:
                reason = "unhealthy"

            if isolate_on_fail:
                self.isolate(bot_name, reason=reason)

            return {"status": reason, "bot": bot_name, "code": resp.code, "message": resp.message}

        except Exception as e:
            logger.warning("AccountPool: استثناء أثناء فحص صحة الحساب", bot=bot_name, error=str(e))
            if isolate_on_fail:
                self.isolate(bot_name, reason="health_exception")
            return {"status": "exception", "bot": bot_name, "error": str(e)}

    async def health_check_all(self) -> dict[str, dict[str, Any]]:
        """فحص صحة جميع حسابات الأسطول بالتوازي عبر asyncio.gather."""
        async with self._lock:
            bot_names = list(self._clients.keys())

        tasks = [self.check_bot_health(name) for name in bot_names]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        health_map: dict[str, dict[str, Any]] = {}
        for name, res in zip(bot_names, results):
            if isinstance(res, dict):
                health_map[name] = res
            else:
                health_map[name] = {"status": "exception", "bot": name, "error": str(res)}

        healthy_count = sum(1 for v in health_map.values() if v.get("status") == "healthy")
        logger.info(
            "AccountPool: اكتمل الفحص الصحي للأسطول",
            total=len(bot_names),
            healthy=healthy_count,
            isolated=len(self._isolated),
        )
        return health_map

    async def attempt_token_recovery(self, bot_name: str) -> bool:
        """
        محاولة استرداد جلسة وتوكن الحساب المعزول تلقائياً من SQLite:
        1. تحميل آخر حالة جلسة محفوظة من SQLite عبر session_store.
        2. تطبيق الجلسة على عميل البوت.
        3. اختبار الاتصال عبر get_balance().
        4. إذا نجح -> إعادة تنشيط الحساب فوراً.
        """
        client = self._clients.get(bot_name)
        if not client:
            return False

        saved_state = session_store.load(bot_name)
        if not saved_state:
            logger.debug("AccountPool: لا توجد جلسة محفوظة في SQLite للاسترداد", bot=bot_name)
            return False

        try:
            restore_session_state(client, saved_state)
            resp = await client.get_balance()
            if resp.ok():
                self.reactivate(bot_name)
                logger.info(
                    "AccountPool: تم استرداد جلسة الحساب بنجاح من SQLite وإعادة تنشيطه",
                    bot=bot_name,
                )
                return True
            else:
                logger.warning(
                    "AccountPool: فشل اختبار الجلسة المستردة من SQLite",
                    bot=bot_name,
                    code=resp.code,
                )
                return False
        except Exception as e:
            logger.warning("AccountPool: خطأ أثناء استرداد الجلسة", bot=bot_name, error=str(e))
            return False

    # ── مراقب الصحة في الخلفية (Background Monitor) ──────────────────────────

    async def start_health_monitor(self, interval_min: Optional[int] = None) -> None:
        """بدء مهمة المراقبة الصحية والفحص الدوري في الخلفية."""
        if getattr(self, "_health_task", None) is not None:
            return

        interval = interval_min or int(get("token_recovery.check_interval_min", 30))
        self._health_monitor_running = True
        self._health_task = asyncio.create_task(
            self._health_monitor_loop(interval * 60),
            name="account_health_monitor_loop",
        )
        logger.info("AccountPool: انطلق مراقب الصحة في الخلفية", interval_min=interval)

    async def stop_health_monitor(self) -> None:
        """إيقاف مراقب الصحة في الخلفية."""
        self._health_monitor_running = False
        health_task = getattr(self, "_health_task", None)
        if health_task is not None:
            health_task.cancel()
            try:
                await health_task
            except asyncio.CancelledError:
                pass
            self._health_task = None
            logger.info("AccountPool: تم إيقاف مراقب الصحة في الخلفية")

    async def _health_monitor_loop(self, interval_seconds: float) -> None:
        """حلقة المراقبة الدورية: فحص صحة الجميع ومحاولة استرداد الحسابات المعزولة."""
        try:
            while getattr(self, "_health_monitor_running", False):
                await asyncio.sleep(interval_seconds)
                # 1. فحص صحة الجميع
                await self.health_check_all()

                # 2. محاولة استرداد أي حسابات معزولة بسبب التوكن
                isolated_expired = [
                    name for name, reason in self._isolated.items()
                    if reason in ("token_expired", "unhealthy")
                ]
                for name in isolated_expired:
                    await self.attempt_token_recovery(name)

        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error("AccountPool: خطأ في حلقة مراقب الصحة", error=str(e))

