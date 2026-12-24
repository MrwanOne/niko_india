"""
src/services/scanner_service.py
خدمة مسح اللوبي المستمرة في الخلفية — Producer (Phase 3 — P3-4).
تمسح صفحات اللوبي بالتوازي (Popular + Explore)، تفحص الغرف ذات الحقائب،
وتغذي طابور الأولويات (asyncio.PriorityQueue) لخدمة الاقتناص (SniperService).
"""

from __future__ import annotations

import asyncio
import time
from typing import Any, Callable, Optional, Set

from config.settings import get
from src.domain.room import RoomCandidate
from src.infrastructure.client.base_client import AsyncNikoClient
from src.utils.logger import logger


class ScannerService:
    """
    خدمة مسح اللوبي المستمرة (Lobby Scanner Producer):
    - تعمل كـ asyncio.Task مستمر في الخلفية دون تعطيل الاقتناص.
    - تمسح صفحات Popular و Explore بالتوازي عبر asyncio.gather.
    - تفحص تفاصيل الحقائب للغرف التي تحمل علامة hasRedPacket بالتوازي عبر asyncio.Semaphore.
    - تحول البيانات إلى كائنات RoomCandidate مؤهلة ومرتبة بحسب الأولوية والقيمة.
    - تودع المرشحين في asyncio.PriorityQueue لتمكين السنايبر من استهلاكها فوراً.
    - وتيرة مسح تكيفية ذكية (Adaptive Interval):
        * سريعة (interval_fast = 3s): عند وجود حقائب على وشك الفتح (< 30s).
        * عادية (interval_normal = 8s): عند وجود حقائب متوسطة المدى.
        * هادئة (interval_idle = 20s): عند خلو اللوبي من الحقائب.
    """

    def __init__(
        self,
        client: AsyncNikoClient,
        queue: asyncio.PriorityQueue[RoomCandidate],
        claimed_ids: Optional[Set[str]] = None,
        closed_rooms: Optional[Set[str]] = None,
        on_candidate_found: Optional[Callable[[RoomCandidate], None]] = None,
        on_rain_detected: Optional[Callable[[RoomCandidate], None]] = None,
    ) -> None:
        self.client = client
        self.queue = queue
        self.claimed_ids = claimed_ids if claimed_ids is not None else set()
        self.closed_rooms = closed_rooms if closed_rooms is not None else set()
        self.on_candidate_found = on_candidate_found
        self.on_rain_detected = on_rain_detected

        # إعدادات المسح من settings.yaml
        self.popular_pages = int(get("scanner.popular_pages", 12))
        self.explore_pages = int(get("scanner.explore_pages", 2))
        self.page_size = int(get("scanner.page_size", 20))
        self.inspect_concurrency = int(get("scanner.inspect_concurrency", 20))
        self.max_candidates = int(get("scanner.max_candidates", 50))
        self.max_queue_wait_s = float(get("scanner.max_queue_wait_s", 45.0))

        # الغرف المودعة حالياً في الطابور لمنع التكرار وانسداد الطابور
        self._enqueued_rooms: set[str] = set()

        # فترات المسح التكيفي
        self.interval_fast = float(get("scanner.interval_fast", 3.0))
        self.interval_normal = float(get("scanner.interval_normal", 8.0))
        self.interval_idle = float(get("scanner.interval_idle", 20.0))

        # حالة التشغيل
        self._running = False
        self._task: Optional[asyncio.Task] = None
        self._semaphore = asyncio.Semaphore(self.inspect_concurrency)

        # إحصائيات المراقبة
        self.cycles_count = 0
        self.total_rooms_found = 0
        self.total_candidates_found = 0
        self.last_scan_duration_ms = 0.0
        self.last_scan_time = 0.0
        self.last_candidates_count = 0

    # ── 1. إدارة دورة حياة الخدمة ───────────────────────────────────────────

    async def start(self) -> None:
        """بدء حلقة المسح المستمرة في الخلفية."""
        if self._running:
            return

        self._running = True
        self._task = asyncio.create_task(self._scan_loop(), name="scanner_service_loop")
        logger.info(
            "ScannerService: انطلقت خدمة المسح المستمرة في الخلفية",
            scout=self.client.name,
            popular_pages=self.popular_pages,
            explore_pages=self.explore_pages,
        )

    async def stop(self) -> None:
        """إيقاف خدمة المسح بنظافة."""
        if not self._running:
            return

        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
            self._task = None

        logger.info("ScannerService: تم إيقاف خدمة المسح بنجاح", total_cycles=self.cycles_count)

    # ── 2. حلقة المسح المستمرة ───────────────────────────────────────────────

    async def _scan_loop(self) -> None:
        """الحلقة الرئيسية التي تنفذ دورات المسح وتتكيف مع فترات الانتظار."""
        try:
            while self._running:
                candidates = await self.scan_once()
                interval = self._calculate_adaptive_interval(candidates)

                logger.debug(
                    "ScannerService: انتظار الدورة التالية",
                    interval_s=interval,
                    candidates_count=len(candidates),
                )
                await asyncio.sleep(interval)
        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error("ScannerService: خطأ غير متوقع في حلقة المسح", error=str(e))
        finally:
            self._running = False

    # ── 3. دورة مسح واحدة ────────────────────────────────────────────────────

    async def scan_once(self) -> list[RoomCandidate]:
        """
        تنفيذ دورة مسح واحدة كاملة:
        1. مسح صفحات Popular و Explore بالتوازي.
        2. فلترة وتصفية الغرف ذات الحقائب النشطة.
        3. فحص تفاصيل الحقائب عبر query_ongoing_packets بالتوازي.
        4. تحويل النتائج إلى RoomCandidate وإيداعها في الطابور.
        """
        t0 = time.perf_counter()
        self.cycles_count += 1
        self.last_scan_time = time.time()

        # خطوة أ: جلب الغرف ذات الحقائب من اللوبي بالتوازي
        candidate_rooms = await self._fetch_lobby_rooms()
        self.total_rooms_found += len(candidate_rooms)

        if not candidate_rooms:
            self.last_scan_duration_ms = (time.perf_counter() - t0) * 1000
            self.last_candidates_count = 0
            return []

        # خطوة ب: فحص حقائب كل غرفة بالتوازي عبر Semaphore
        candidates = await self._inspect_candidate_rooms(candidate_rooms)

        # خطوة ج: الفرز والترتيب وإيداع المرشحين في PriorityQueue
        candidates.sort()  # يعتمد على priority (الأقل قيمة = الأعلى أولوية)

        for candidate in candidates:
            rid = candidate.room_id
            is_rain = any(p.is_rain for p in candidate.packets)

            # منع تكرار نفس الغرفة في الطابور
            if rid in self._enqueued_rooms:
                continue

            # تصفية الحقائب البعيدة: لا نضع في الطابور إلا الحقائب القريبة (<= 45s) أو المطر فوراً
            if not is_rain and candidate.open_in > self.max_queue_wait_s:
                continue

            # المطر يدخل دائماً دون أي عائق، والحقائب العادية إذا لم يمتلئ الطابور
            if is_rain or self.queue.qsize() < self.max_candidates:
                await self.queue.put(candidate)
                self._enqueued_rooms.add(rid)

            if self.on_candidate_found:
                try:
                    self.on_candidate_found(candidate)
                except Exception:
                    pass

        self.last_scan_duration_ms = (time.perf_counter() - t0) * 1000
        self.last_candidates_count = len(candidates)
        self.total_candidates_found += len(candidates)

        # عرض ملخص للمستخدم في الطرفية لأقرب الغرف
        if candidates:
            cond_icons = {0: "عام🟢", 1: "متابعة🔵", 2: "رسالة🟡", -1: "🌧️مطر"}
            print(f"📡 مسح #{self.cycles_count} | وُجدت {len(candidate_rooms)} غرفة | {len(candidates)} مؤهلة (الطابور: {self.queue.qsize()})")
            for c in candidates[:3]:
                top = c.top_packet
                lbl = cond_icons.get(top.condition, "🎁")
                print(f"   📍 [{c.room_id}] {c.title[:20]:20s} | عداد={top.open_in:5.1f}s | {top.amount}💰 {lbl}")

        logger.info(
            "ScannerService: اكتملت دورة المسح",
            cycle=self.cycles_count,
            rooms_scanned=len(candidate_rooms),
            candidates_found=len(candidates),
            duration_ms=round(self.last_scan_duration_ms, 1),
            queue_size=self.queue.qsize(),
        )
        return candidates

    def release_room(self, room_id: str) -> None:
        """تحرير الغرفة من قائمة الانتظار للسماح بجدولتها لاحقاً إن لزم."""
        self._enqueued_rooms.discard(str(room_id))

    # ── 4. مسح اللوبي الموسع بالتوازي ────────────────────────────────────────

    async def _fetch_lobby_rooms(self) -> list[dict[str, Any]]:
        """مسح صفحات Popular و Explore بالتوازي عبر asyncio.gather واستخراج الغرف المؤهلة."""
        async def _fetch_pop_page(page: int) -> list[dict[str, Any]]:
            try:
                res = await self.client.get_popular_rooms(page=page, page_size=self.page_size)
                if not res.ok():
                    return []
                items = res.items or (res.data if isinstance(res.data, list) else [])
                return [
                    r for r in items
                    if isinstance(r, dict) and r.get("hasRedPacket") and not r.get("needPassword") and not r.get("password")
                ]
            except Exception as e:
                logger.debug("فشل جلب صفحة popular", page=page, error=str(e))
                return []

        async def _fetch_exp_page(page: int) -> list[dict[str, Any]]:
            try:
                res = await self.client.get_explore_rooms(page=page, page_size=self.page_size)
                if not res.ok():
                    return []
                items = res.items or (res.data if isinstance(res.data, list) else [])
                return [
                    r for r in items
                    if isinstance(r, dict) and r.get("hasRedPacket") and not r.get("needPassword") and not r.get("password")
                ]
            except Exception as e:
                logger.debug("فشل جلب صفحة explore", page=page, error=str(e))
                return []

        # إطلاق مهام جلب Popular و Explore دفعة واحدة بالتوازي
        tasks = [
            *[_fetch_pop_page(p) for p in range(1, self.popular_pages + 1)],
            *[_fetch_exp_page(p) for p in range(1, self.explore_pages + 1)],
        ]
        pages_results = await asyncio.gather(*tasks, return_exceptions=True)

        # تجميع وإزالة المكررات بناءً على roomId
        seen_ids: set[str] = set()
        unique_rooms: list[dict[str, Any]] = []

        for res in pages_results:
            if isinstance(res, list):
                for room in res:
                    rid = str(room.get("roomId", ""))
                    if rid and rid not in seen_ids:
                        seen_ids.add(rid)
                        unique_rooms.append(room)

        return unique_rooms

    # ── 5. فحص تفاصيل الحقائب بالتوازي ───────────────────────────────────────

    async def _inspect_candidate_rooms(self, rooms: list[dict[str, Any]]) -> list[RoomCandidate]:
        """فحص حقائب الغرف بالتوازي مع تقييد التزامن بـ Semaphore."""
        async def _inspect_one(room: dict[str, Any]) -> Optional[RoomCandidate]:
            rid = str(room.get("roomId", ""))
            if not rid:
                return None

            async with self._semaphore:
                try:
                    res = await self.client.query_ongoing_packets(rid)
                    if not res.ok() or not isinstance(res.data, dict):
                        return None

                    candidate = RoomCandidate.from_api_response(
                        room=room,
                        ongoing_data=res.data,
                        claimed_ids=self.claimed_ids,
                        closed_rooms=self.closed_rooms,
                    )
                    # 💥 تنبيه فوري صاعق عند رصد مطر كوينز نشط (Zero-Latency Instant Rain Strike)
                    if candidate and any(p.is_rain and p.packet_id not in self.claimed_ids for p in candidate.packets):
                        self._enqueued_rooms.add(rid)
                        if self.on_rain_detected:
                            try:
                                self.on_rain_detected(candidate)
                            except Exception as e:
                                logger.error("ScannerService: خطأ في تنبيه المطر الفوري", error=str(e))

                    return candidate
                except Exception as e:
                    logger.debug("خطأ أثناء فحص غرفة", room_id=rid, error=str(e))
                    return None

        tasks = [_inspect_one(r) for r in rooms]
        results = await asyncio.gather(*tasks, return_exceptions=True)

        valid_candidates: list[RoomCandidate] = [
            c for c in results if isinstance(c, RoomCandidate) and c.packets
        ]
        return valid_candidates

    # ── 6. حساب فترة الانتظار التكيفية ────────────────────────────────────────

    def _calculate_adaptive_interval(self, candidates: list[RoomCandidate]) -> float:
        """
        حساب سرعة الدورة التالية تكيفياً:
        - إذا كان هناك مطر أو حقيبة تفتح خلال أقل من 30 ثانية -> وضع المسح السريع (3s).
        - إذا كانت هناك حقائب تفتح خلال 30 إلى 120 ثانية -> وضع المسح العادي (8s).
        - إذا كانت الحقائب بعيدة أو لا توجد حقائب -> وضع الخمول (20s).
        """
        if not candidates:
            return self.interval_idle

        top_cand = candidates[0]
        # إذا كان هناك مطر، نسارع بالمسح لرصد أي مطر إضافي
        if any(p.is_rain for p in top_cand.packets):
            return self.interval_fast

        shortest_open = top_cand.open_in
        if shortest_open < 30.0:
            return self.interval_fast
        elif shortest_open < 120.0:
            return self.interval_normal
        else:
            return self.interval_idle

    # ── 7. التقارير والإحصائيات ───────────────────────────────────────────────

    def status_report(self) -> dict[str, Any]:
        """تقرير بحالة خدمة المسح وأدائها."""
        return {
            "running": self._running,
            "cycles_count": self.cycles_count,
            "total_rooms_found": self.total_rooms_found,
            "total_candidates_found": self.total_candidates_found,
            "last_scan_duration_ms": round(self.last_scan_duration_ms, 1),
            "last_candidates_count": self.last_candidates_count,
            "queue_current_size": self.queue.qsize(),
        }
