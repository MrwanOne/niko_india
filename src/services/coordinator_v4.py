"""
src/services/coordinator_v4.py
المنسق المركزي الموجه بالأحداث — Event-Driven Coordinator (Phase 3 — P3-7).
يربط بين أسطول الحسابات (AccountPool)، ماسح اللوبي المستمر (ScannerService)،
ومحرك الاقتناص الذكي (SniperService) مع الاستراحات الدورية والتقارير الشاملة.

تكامل SMEP (Phase SMEP):
  عند تفعيل proxies.mode: starlink_multiplexer في settings.yaml،
  يقوم المنسق تلقائياً بتشغيل StarlinkMultiProxyService وتوزيع منفذ
  محلي مستقل على كل حساب نشط قبل فتح جلسات HTTP.
"""

from __future__ import annotations

import asyncio
import json
import os
import signal
import sys
import time
from collections.abc import Callable
from datetime import datetime
from typing import Any, Optional

from config.settings import get
from src.domain.account_pool import AccountPool
from src.domain.room import RoomCandidate
from src.infrastructure.client.base_client import AsyncNikoClient, IN_APP_ID_PRO
from src.infrastructure.client.tcp_warmup import TCPWarmupManager
from src.infrastructure.socket.event_dispatcher import RealtimeEventDispatcher
from src.infrastructure.socket.socket_client import NikoSocketClient
from src.services.dashboard_bridge import DashboardEventBridge
from src.services.scanner_service import ScannerService
from src.services.sniper_service import SniperService
from src.utils.logger import logger
from src.utils.timing import PrecisionTimer

# SMEP: تحميل شرطي — يُفعَّل فقط إذا كان proxies.mode = starlink_multiplexer
try:
    from src.infrastructure.network.starlink_manager import StarlinkMultiProxyService as _SMEPService
    _SMEP_AVAILABLE = True
except ImportError:
    _SMEP_AVAILABLE = False


class CoordinatorV4:
    """
    المنسق المركزي الموجه بالأحداث (Niko Smart Coordinator v4):
    - معمارية متزامنة بالكامل مبنية على asyncio بدون ThreadPoolExecutor معطل.
    - يدير دورة حياة ScannerService (Producer) و SniperService (Consumer).
    - يراقب توقيت التشغيل الأقصى والاستراحات الدورية التلقائية.
    - يوفر إغلاقاً آمناً (Graceful Shutdown) عند استلام إشارة المقاطعة Ctrl+C.
    - يستخرج تقارير الأرصدة والأرباح الصافية لكل بوت في الأسطول.
    """

    def __init__(
        self,
        pool: Optional[AccountPool] = None,
        warmup_mgr: Optional[TCPWarmupManager] = None,
        timer: Optional[PrecisionTimer] = None,
        region: Optional[str] = None,
        smep_base_port: Optional[int] = None,
    ) -> None:
        self.pool = pool or AccountPool()
        self.warmup_mgr = warmup_mgr or TCPWarmupManager.get_default()
        self.timer = timer or PrecisionTimer.get_default()
        self.region: Optional[str] = region.strip().lower() if region else None
        self._smep_base_port_override: Optional[int] = smep_base_port

        self.queue: asyncio.PriorityQueue[RoomCandidate] = asyncio.PriorityQueue()
        self.claimed_ids: set[str] = set()
        self.closed_rooms: set[str] = set()

        self.scanner: Optional[ScannerService] = None
        self.sniper: Optional[SniperService] = None
        self.socket_dispatcher: Optional[RealtimeEventDispatcher] = None
        self.socket_client: Optional[NikoSocketClient] = None
        self._socket_task: Optional[asyncio.Task[None]] = None
        self.dashboard_bridge: Optional[DashboardEventBridge] = None

        # SMEP: محرك المنافذ المحلية (يُفعَّل تلقائياً عند proxies.mode=starlink_multiplexer)
        self._smep_service: Optional[Any] = None

        # إعدادات التشغيل
        self.max_runtime_h = int(get("coordinator.max_runtime_h", 8))
        self.rest_every_min = int(get("coordinator.rest_every_min", 90))
        self.rest_duration_min = int(get("coordinator.rest_duration_min", 5))

        # مسارات التخزين المؤقت الدائم (ملف منفصل لكل منطقة عند تحديد region)
        _here = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        default_closed = (
            os.path.join(_here, f"closed_chat_rooms_{self.region}.json")
            if self.region == "in"
            else get("paths.closed_rooms_file", os.path.join(_here, "closed_chat_rooms.json"))
        )
        self.closed_rooms_file = default_closed

        # حالات التشغيل والأرصدة
        self.running = False
        self.start_time: float = 0.0
        self.last_rest_time: float = 0.0
        self.start_balances: dict[str, int] = {}
        self.end_balances: dict[str, int] = {}

        self._load_persistent_caches()

    # ── 1. تحميل وحفظ الذاكرة الدائمة ────────────────────────────────────────

    def _load_persistent_caches(self) -> None:
        """تحميل قائمة الغرف المغلقة الشات من القرص لتفادي تكرار الأخطاء."""
        if os.path.exists(self.closed_rooms_file):
            try:
                with open(self.closed_rooms_file, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if isinstance(data, list):
                        self.closed_rooms.update(str(x) for x in data)
                    elif isinstance(data, dict):
                        self.closed_rooms.update(str(k) for k in data.keys())
                logger.info("CoordinatorV4: تم تحميل ذاكرة الغرف المغلقة", count=len(self.closed_rooms))
            except Exception as e:
                logger.warning("CoordinatorV4: تعذر قراءة ملف الغرف المغلقة", error=str(e))

    def _save_persistent_caches(self) -> None:
        """حفظ قائمة الغرف المغلقة الشات بشكل ذري آمن."""
        try:
            tmp = f"{self.closed_rooms_file}.tmp.{os.getpid()}"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(list(self.closed_rooms), f, ensure_ascii=False, indent=2)
            os.replace(tmp, self.closed_rooms_file)
        except Exception:
            pass

    # ── 2. التهيئة والتشغيل ──────────────────────────────────────────────────

    async def _maybe_start_smep(self) -> None:
        """تشغيل محرك SMEP تلقائياً وتوزيع منفذ محلي مستقل على كل حساب نشط.

        يُفعَّل فقط عند: proxies.mode = starlink_multiplexer في settings.yaml.
        لكل حساب نشط يُخصَّص منفذ فريد (base_port+1, base_port+2, ...) ويُسجَّل
        تلقائياً في proxy_manager ليلتقطه AsyncNikoClient عند فتح الجلسة.
        """
        if not _SMEP_AVAILABLE:
            return
        if str(get("proxies.mode", "sticky")).lower() != "starlink_multiplexer":
            return

        active_names = [c.name for c in self.pool.active_clients]
        if not active_names:
            return

        default_smep_port = 20950 if self.region == "in" else int(get("proxies.starlink_multiplexer.base_port", 20900))
        base_port: int = int(self._smep_base_port_override if self._smep_base_port_override is not None else default_smep_port)
        host: str = str(get("proxies.starlink_multiplexer.host", "127.0.0.1"))

        print("\n" + "─" * 60)
        print(f" 🛰️  SMEP: تشغيل محرك المنافذ المحلية التلقائي")
        print(f"    الحسابات النشطة: {len(active_names)} | المنافذ: {base_port+1} ← {base_port+len(active_names)}")
        print("─" * 60)

        self._smep_service = _SMEPService(
            base_port=base_port,
            num_ports=len(active_names),
            host=host,
        )
        try:
            result = await self._smep_service.initialize_and_start(bot_names=active_names)
            if result.get("status") == "active":
                bot_proxies = result.get("bot_proxies", {})
                for bot_name, proxy_url in bot_proxies.items():
                    print(f"    ✅ {bot_name:12s} → {proxy_url}")
                    # patch _proxy directly on the already-constructed client object
                    # (pool.load() runs before SMEP so clients start with _proxy=None)
                    client = self.pool.get_client(bot_name)
                    if client is not None:
                        client._proxy = proxy_url
                logger.info(
                    "CoordinatorV4 [SMEP]: تم توزيع المنافذ المحلية على الأسطول",
                    strategy=result.get("strategy"),
                    bots=len(active_names),
                )
            else:
                logger.warning("CoordinatorV4 [SMEP]: فشل تشغيل المحرك — سيتم العمل بدون منافذ محلية")
                self._smep_service = None
        except Exception as e:
            logger.warning("CoordinatorV4 [SMEP]: خطأ أثناء التشغيل — الاتصال المباشر سيُستخدم بدلاً منه", error=str(e))
            self._smep_service = None
        print("─" * 60 + "\n")

    async def setup(self, *bot_names: str) -> bool:
        """
        تهيئة الأسطول والخدمات:
        0. [SMEP] تشغيل محرك المنافذ المحلية وتوزيع منفذ على كل حساب تلقائياً
        1. تحميل الحسابات من accounts.json
        2. فتح جلسات HTTP ومحاكاة TLS
        3. استعلام أرصدة بداية الجلسة لكافة الحسابات
        4. تهيئة خدمات Scanner و Sniper ومراقب التوكنات
        """
        logger.info("CoordinatorV4: جاري تهيئة الأسطول والخدمات...")

        # 1. تحميل الحسابات
        await self.pool.load(None, *bot_names)
        if self.region in ("in", "ar"):
            for client in list(self.pool.active_clients):
                is_india = getattr(client, "app_id", "") == IN_APP_ID_PRO
                if self.region == "in" and not is_india:
                    self.pool._clients.pop(client.name, None)
                elif self.region == "ar" and is_india:
                    self.pool._clients.pop(client.name, None)
        if self.pool.active_count == 0:
            logger.error("CoordinatorV4: لا توجد حسابات نشطة أو مفعّلة للتشغيل", region=self.region)
            return False

        # 0. SMEP — تشغيل تلقائي إذا كان الوضع starlink_multiplexer
        await self._maybe_start_smep()

        # 2. فتح الجلسات
        await self.pool.open_all()

        # 3. جلب أرصدة البداية بالتوازي
        self.start_balances = await self.fetch_fleet_balances()

        # 4. اختيار عميل مستطلع للمسح (أول حساب نشط)
        scout_client = next(
            (c for c in self.pool.active_clients if c.token and not c.name.startswith("bot_test")),
            self.pool.active_clients[0]
        )

        # 5. تهيئة الماسح والسنايبر مع ربط مسار المطر السريع
        self.sniper = SniperService(
            queue=self.queue,
            pool=self.pool,
            claimed_ids=self.claimed_ids,
            closed_rooms=self.closed_rooms,
            warmup_mgr=self.warmup_mgr,
            timer=self.timer,
        )

        self.scanner = ScannerService(
            client=scout_client,
            queue=self.queue,
            claimed_ids=self.claimed_ids,
            closed_rooms=self.closed_rooms,
            on_rain_detected=self.sniper.strike_rain_fast,
        )

        self.sniper.on_room_finished = self.scanner.release_room

        # 6. بدء مراقب الصحة التلقائي في الخلفية
        await self.pool.start_health_monitor()

        # 7. جسر أحداث لوحة التحكم (M2.4) — بث أحداث السوكت اللحظية للوحة عبر HTTP
        if get("dashboard.bridge_enabled", False):
            self.dashboard_bridge = DashboardEventBridge(
                url=str(get("dashboard.url", "http://127.0.0.1:5050/api/events/publish")),
                enabled=True,
            )
            await self.dashboard_bridge.start()

        # 8. ربط موزع الأحداث اللحظية وعميل السوكت (Phase 4 — P4-2)
        if get("socket.enabled", True):
            self.socket_dispatcher = RealtimeEventDispatcher(
                on_instant_strike=self.sniper.strike_rain_fast,
                on_candidate_discovered=self._on_socket_candidate,
                on_packet_expired=self._on_socket_packet_expired,
                on_dashboard_event=self.dashboard_bridge.publish if self.dashboard_bridge else None,
            )
            scout = scout_client
            if scout and getattr(scout, "token", None) and getattr(scout, "user_id", None):
                socket_host = (
                    "s.nikoparty.com"
                    if getattr(scout, "app_id", "") == IN_APP_ID_PRO
                    else None
                )
                self.socket_client = NikoSocketClient(
                    bot_name=scout.name,
                    user_id=scout.user_id,
                    token=scout.token,
                    device_id=getattr(scout, "device_id", "default_android_device"),
                    app_id=getattr(scout, "app_id", None),
                    host=socket_host,
                    auto_reconnect=True,
                )
                self.socket_dispatcher.attach_to_client(self.socket_client)

        logger.info(
            "CoordinatorV4: اكتملت التهيئة بنجاح",
            active_bots=self.pool.active_count,
            start_total_coins=sum(self.start_balances.values()),
        )
        return True

    def _on_socket_candidate(self, candidate: RoomCandidate) -> None:
        """استقبال مرشح جديد من السوكت وإدراجه فوراً في طابور الأولوية."""
        try:
            self.queue.put_nowait(candidate)
        except Exception:
            pass

    def _on_socket_packet_expired(self, room_id: str, packet_id: str) -> None:
        """تعليم الحقيبة المنتهية من السوكت كمستلمة لمنع تكرار طلبها."""
        self.claimed_ids.add(packet_id)

    async def start(self) -> None:
        """بدء تشغيل الماسح والسنايبر وطباعة رسالة البداية."""
        if not self.scanner or not self.sniper:
            raise RuntimeError("يجب استدعاء setup() قبل start()")

        self.running = True
        self.start_time = time.time()
        self.last_rest_time = time.time()

        self._print_welcome_banner()

        # إطلاق السنايبر والماسح
        await self.sniper.start()
        await self.scanner.start()

        # إطلاق خدمة تنبيهات تيليجرام
        try:
            from src.services.alerts import TelegramAlertService
            await TelegramAlertService.get_default().start()
        except Exception:
            pass

        # إطلاق عميل السوكت الكشافة اللحظي إن وجد
        if self.socket_client:
            self._socket_task = asyncio.create_task(
                self.socket_client.connect(),
                name=f"coordinator-socket-{self.socket_client.bot_name}",
            )

    async def run(
        self,
        *bot_names: str,
        on_ready: Optional[Callable[[bool], None]] = None,
    ) -> bool:
        """
        الحلقة التنفيذية الرئيسية للمنسق:
        - تراقب وقت التشغيل الأقصى (max_runtime_h).
        - تدير الاستراحات الدورية (rest_every_min).
        - توفر إغلاقاً نظيفاً عند إشارة المقاطعة.
        - تعيد ``True`` بعد بدء ناجح و``False`` عند فشل التهيئة.
        """

        def _notify_ready(ready: bool) -> None:
            if on_ready is None:
                return
            try:
                on_ready(ready)
            except Exception as exc:  # pragma: no cover - callback process-control only
                logger.warning(
                    "CoordinatorV4: تعذر إشعار جاهزية العملية",
                    error=str(exc),
                )

        if not self.scanner or not self.sniper:
            ok = await self.setup(*bot_names)
            if not ok:
                _notify_ready(False)
                return False

        try:
            await self.start()
        except Exception:
            _notify_ready(False)
            raise
        _notify_ready(True)

        max_runtime_s = self.max_runtime_h * 3600
        rest_every_s = self.rest_every_min * 60
        rest_dur_s = self.rest_duration_min * 60

        try:
            last_sync_check = time.time()
            while self.running:
                now = time.time()
                elapsed = now - self.start_time

                # التحقق من سقف وقت التشغيل الأقصى
                if elapsed >= max_runtime_s:
                    logger.info("CoordinatorV4: تم بلوغ وقت التشغيل الأقصى المسموح — بدء الإيقاف")
                    break

                # التحقق من موعد الاستراحة الدورية
                if (now - self.last_rest_time) >= rest_every_s:
                    logger.info("CoordinatorV4: بدء فترة الاستراحة الدورية", duration_min=self.rest_duration_min)
                    await self.scanner.stop()
                    await asyncio.sleep(rest_dur_s)
                    self.last_rest_time = time.time()
                    logger.info("CoordinatorV4: انتهاء فترة الاستراحة — استئناف المسح")
                    await self.scanner.start()

                # ── كاشف الحسابات الجديدة التلقائي (Live Hot-Reload) كل 20 ثانية ──
                if (now - last_sync_check) >= 20.0:
                    last_sync_check = now
                    try:
                        new_bots = await self.pool.sync_new_accounts()
                        if new_bots:
                            new_clients = [self.pool.get_client(b) for b in new_bots if self.pool.get_client(b)]
                            new_bals = await self.fetch_fleet_balances(clients=new_clients)
                            self.start_balances.update(new_bals)
                            print(f"\n🎉 [انضمام حي] تم رصد وانضمام حسابات جديدة للأسطول: {new_bots}")
                            print(f"👥 إجمالي أسطول المنسق الحالي: {self.pool.active_count} بوت نشط\n")
                            logger.info("CoordinatorV4: تم ضم حسابات جديدة للأسطول ديناميكياً", new_bots=new_bots, total=self.pool.active_count)
                    except Exception as e:
                        logger.debug("CoordinatorV4: خطأ أثناء فحص الحسابات الجديدة", error=str(e))

                # نبضة متابعة كل 10 ثوانٍ
                await asyncio.sleep(10.0)

        except (asyncio.CancelledError, KeyboardInterrupt):
            print("\n🛑 تم استلام أمر الإيقاف (Ctrl+C) — جاري إيقاف الخدمات وحساب تقرير الأرباح الختامي...")
            logger.info("CoordinatorV4: استلام إشارة مقاطعة — جاري الإيقاف النظيف...")
        finally:
            await asyncio.shield(self.stop())
        return True

    async def stop(self) -> None:
        """إيقاف كافة الخدمات، حفظ البيانات، وجلب الأرصدة الختامية."""
        if not self.running and not self.scanner:
            return

        self.running = False
        logger.info("CoordinatorV4: جاري إيقاف الخدمات وحفظ الجلسات...")

        # 1. إيقاف المهام والمستهلكين والماسح أولاً لمنع طلبات جديدة
        if self._socket_task and not self._socket_task.done():
            self._socket_task.cancel()
        if self.socket_client:
            try:
                await asyncio.wait_for(self.socket_client.disconnect(), timeout=2.0)
            except Exception:
                pass
            self.socket_client = None

        if self.scanner:
            try:
                await asyncio.wait_for(self.scanner.stop(), timeout=3.0)
            except Exception:
                pass
        if self.sniper:
            try:
                await asyncio.wait_for(self.sniper.stop(), timeout=3.0)
            except Exception:
                pass

        try:
            await asyncio.wait_for(self.pool.stop_health_monitor(), timeout=2.0)
        except Exception:
            pass

        try:
            from src.services.alerts import TelegramAlertService
            await asyncio.wait_for(TelegramAlertService.get_default().stop(), timeout=2.0)
        except Exception:
            pass

        # إيقاف جسر أحداث لوحة التحكم (M2.4)
        if self.dashboard_bridge:
            try:
                await asyncio.wait_for(self.dashboard_bridge.close(), timeout=2.0)
            except Exception:
                pass
            self.dashboard_bridge = None

        # 2. جلب الأرصدة النهائية للأسطول بالتوازي قبل إغلاق الجلسات والمنافذ المحلية
        try:
            self.end_balances = await asyncio.wait_for(self.fetch_fleet_balances(), timeout=8.0)
        except Exception as e:
            logger.warning("CoordinatorV4: تعذر جلب بعض الأرصدة الختامية — استخدام آخر رصيد معروف", error=str(e))
            self.end_balances = dict(self.start_balances)

        # 3. إغلاق جلسات العملاء وحفظ حالتها في SQLite
        try:
            await asyncio.wait_for(self.pool.close_all(), timeout=5.0)
        except Exception:
            pass

        # 4. إيقاف محرك SMEP وتحرير المنافذ المحلية (بعد إغلاق جلسات العملاء)
        if self._smep_service is not None:
            try:
                await asyncio.wait_for(self._smep_service.stop(), timeout=3.0)
                logger.info("CoordinatorV4 [SMEP]: تم إيقاف محرك المنافذ المحلية وتحرير الموارد")
            except Exception as e:
                logger.warning("CoordinatorV4 [SMEP]: خطأ أثناء إيقاف المحرك", error=str(e))
            self._smep_service = None

        # 5. حفظ ذاكرة الغرف المغلقة
        self._save_persistent_caches()

        # 6. طباعة التقرير الشامل الختامي
        print(self.format_banner(self.end_balances))

    # ── 3. جلب الأرصدة والتقارير ─────────────────────────────────────────────

    async def fetch_fleet_balances(self, clients: Optional[list[AsyncNikoClient]] = None) -> dict[str, int]:
        """استعلام أرصدة الكوينز لكافة الحسابات بالتوازي في أجزاء من الثانية."""
        async def _get(client: AsyncNikoClient) -> tuple[str, int]:
            try:
                r = await asyncio.wait_for(client.get_balance(), timeout=4.0)
                if r.ok() and isinstance(r.data, dict):
                    return client.name, int(r.data.get("coinNum", 0) or 0)
            except Exception:
                pass
            return client.name, self.start_balances.get(client.name, 0)

        target_clients = clients if clients is not None else self.pool.active_clients
        tasks = [_get(c) for c in target_clients]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        balances: dict[str, int] = {}
        for res in results:
            if isinstance(res, tuple):
                balances[res[0]] = res[1]
        return balances

    def _print_welcome_banner(self) -> None:
        """طباعة شاشة الترحيب ببدء المنسق مع عرض تفصيلي لكافة الحسابات وأرصدتها المبدئية."""
        active_clients = self.pool.active_clients
        total_coins = sum(self.start_balances.values())

        def _sort_key(c: AsyncNikoClient) -> int:
            digits = "".join(filter(str.isdigit, c.name))
            return int(digits) if digits else 999

        sorted_clients = sorted(active_clients, key=_sort_key)

        print("\n" + "╔" + "═" * 70 + "╗")
        print("║   🤖 Niko Smart Coordinator v4 — النواة الموجهة بالأحداث (Event-Driven)  ║")
        print("╚" + "═" * 70 + "╝")
        print(f"👥 أسطول الحسابات المفعّلة للتشغيل ({len(sorted_clients)} حساب):")
        print("   " + "─" * 66)
        print(f"   {'#':<3} | {'البوت':<8} | {'الاسم المستعار':<16} | {'معرّف ID':<12} | {'رصيد البداية':<14}")
        print(f"   {'-'*3}-+-{'-'*8}-+-{'-'*16}-+-{'-'*12}-+-{'-'*14}")

        for idx, client in enumerate(sorted_clients, start=1):
            s_bal = self.start_balances.get(client.name, 0)
            nick = (client.nickname or client.name)[:15]
            uid_str = str(client.display_id or client.uid or "—")
            print(f"   {idx:<3} | {client.name:<8} | {nick:<16} | {uid_str:<12} | {s_bal:<10,d} 🪙")

        print("   " + "─" * 66)
        print(f"   💰 إجمالي رصيد الأسطول المبدئي : {total_coins:,} Coins")
        print("─" * 72)
        print(f"📡 صفحات المسح: {self.scanner.popular_pages} Popular + {self.scanner.explore_pages} Explore")
        print(f"⚡ كتائب متزامنة: غرفتان بالتوازي (Max Concurrent Rooms = 2)")
        print(f"🛡️ حماية الشبكة: تمويه غاوسي، تباعد بشري، ومتابعة مسبقة")
        print(f"⏱️ دقة التوقيت: مؤقت الميلي ثانية مع تعويض انزياح السيرفر Δt")
        if self.sniper and self.sniper.early_claim_enabled:
            ec = self.sniper.get_early_claim_summary(active_bots=len(sorted_clients))
            mode_lbl = "مرن تلقائياً" if ec["adaptive"] else "ثابت"
            rot_lbl = "تدوير عادل" if ec["fair_rotation"] else "عشوائي"
            rain_lbl = " + نقر مطر استباقي" if ec["rain_pre_click"] else ""
            print(
                f"🚀 الاقتناص المبكر ({mode_lbl}): {ec['early_count']}/{ec['active_bots']} بوت "
                f"قبل الصفر بـ {ec['lead_min_s']}–{ec['lead_max_s']}s ({rot_lbl}{rain_lbl})"
            )
        print("─" * 72)
        print("اضغط Ctrl+C للإيقاف النظيف وحفظ الجلسات وعرض تقرير الأرباح في أي وقت.\n")

    def format_banner(self, end_balances: Optional[dict[str, int]] = None) -> str:
        """توليد التقرير الشامل لنتائج الجلسة وأرباح كافة البوتات."""
        el = int(time.time() - self.start_time) if self.start_time > 0 else 0
        h, r = divmod(el, 3600)
        m, s = divmod(r, 60)

        sniper_stats = self.sniper.status_report() if self.sniper else {}
        scanner_stats = self.scanner.status_report() if self.scanner else {}

        claimed = sniper_stats.get("total_claimed_packets", 0)
        doubled = sniper_stats.get("total_doubled_coins", 0)
        rain_pkts = sniper_stats.get("total_rain_packets", 0)
        won_coins = sniper_stats.get("total_claimed_coins", 0)
        scanned_rooms = scanner_stats.get("total_rooms_found", 0)

        total_delta = 0
        if self.start_balances and end_balances:
            total_delta = sum(end_balances.values()) - sum(self.start_balances.values())
        total_profit = max(won_coins, total_delta if total_delta > 0 else 0)

        lines = [
            f"\n{'═'*72}",
            f"📊 إحصائيات منسق Niko v4 الشاملة (Fleet Summary)  [{h:02d}:{m:02d}:{s:02d}]",
            f"   📡 غرف مفحوصة   : {scanned_rooms}",
            f"   🎁 حقائب مستلمة : {claimed}",
            f"   ⚡ استلام مزدوج : {doubled:,} Coins",
            f"   🌧️ مطر الكوينز  : {rain_pkts} ضربات",
            f"   💰 إجمالي الأرباح : {total_profit:,} Coins",
            f"{'─'*72}",
        ]

        if self.start_balances and end_balances:
            lines.append("   📋 تقرير أرصدة وأرباح كافة الحسابات بالتفصيل:")
            lines.append(f"   {'#':<3} | {'البوت':<8} | {'الاسم المستعار':<16} | {'رصيد البداية':<13} | {'الرصيد الحالي':<13} | {'ربح الجلسة':<12}")
            lines.append(f"   {'-'*3}-+-{'-'*8}-+-{'-'*16}-+-{'-'*13}-+-{'-'*13}-+-{'-'*12}")

            total_start = 0
            total_end = 0

            def _sort_key(name: str) -> int:
                digits = "".join(filter(str.isdigit, name))
                return int(digits) if digits else 999

            for idx, bname in enumerate(sorted(self.start_balances.keys(), key=_sort_key), start=1):
                client = self.pool.get_client(bname)
                nick = ((client.nickname if client else bname) or bname)[:15]
                s_bal = self.start_balances.get(bname, 0)
                e_bal = end_balances.get(bname, s_bal)
                diff = e_bal - s_bal
                total_start += s_bal
                total_end += e_bal
                diff_str = f"+{diff:,}" if diff > 0 else (f"{diff:,}" if diff < 0 else "0")
                lines.append(f"   {idx:<3} | {bname:<8} | {nick:<16} | {s_bal:<13,d} | {e_bal:<13,d} | {diff_str} 💰")

            total_delta = total_end - total_start
            delta_str = f"+{total_delta:,}" if total_delta > 0 else (f"{total_delta:,}" if total_delta < 0 else "0")
            lines.append(f"   {'-'*3}-+-{'-'*8}-+-{'-'*16}-+-{'-'*13}-+-{'-'*13}-+-{'-'*12}")
            lines.append(f"   {'المجموع':<30} | {total_start:<13,d} | {total_end:<13,d} | {delta_str} 💰")
            if total_delta != won_coins and total_delta != 0:
                lines.insert(7, f"   📈 صافي نمو المحافظ : {delta_str} Coins (رصيد الأسطول الفعلي)")

        lines.append(f"{'═'*72}")
        return "\n".join(lines)
