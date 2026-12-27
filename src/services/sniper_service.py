"""
src/services/sniper_service.py
محرك الاقتناص الذكي والكتائب المتزامنة — Consumer (Phase 3 — P3-5).
يستهلك الغرف المرشحة من طابور الأولويات (PriorityQueue)، يدير كتيبتين متزامنتين،
وينفذ اقتناص الحقائب مع كافة بروتوكولات الحماية والتخفي (Scout Probe, Pre-Follow, Gaussian Stagger).
"""

from __future__ import annotations

import asyncio
from collections import deque
import random
import time
from dataclasses import dataclass, field
from typing import Any, Optional, Set

from config.settings import get
from src.domain.account_pool import AccountPool
from src.domain.room import Packet, RoomCandidate
from src.infrastructure.client.base_client import AsyncNikoClient, IN_APP_ID_PRO
from src.infrastructure.client.tcp_warmup import TCPWarmupManager
from src.infrastructure.database.repositories import Earning, earnings_repo
from src.utils.logger import logger
from src.utils.timing import PrecisionTimer


# عبارات طبيعية ومتنوعة للحقائب التي تشترط إرسال رسالة (حسب السيرفر / المنطقة)
NATURAL_MESSAGES = [
    "مرحباً", "أهلاً بك", "كيف حالك", "سعيد بانضمامك",
    "مرحباً بكم جميعاً", "أهلاً بك في الجلسة", "مرحباً صديقي",
    "كيف الشباب", "صلو على الحبيب", "صلو ع النبي",
    "أنا جديد هنا", "أول مرة أنزل", "الله يخليك يا غالي",
    "شكراً لكم", "ربنا يوفقكم", "نورتوا الغرفة",
    "مساء الخير للجميع", "أحلى غرفة والله", "منورين يا حلوين",
    "كيفكم اليوم", "يا هلا ومرحبا", "تحياتي للجميع",
    "أجواء جميلة هنا", "بالتوفيق للجميع", "الله يسعدكم",
    "أهلاً بالجميع", "حياكم الله", "شرفتونا",
    "يسعد مساكم", "أحلى ناس هنا", "كلام جميل",
    "جمعة مباركة ع الجميع", "تسلموا يا غاليين", "غرفة رايقة جداً",
    "هلا والله بالكل", "طاب يومكم", "دمتم بخير",
    "ما شاء الله عليكم", "سهرة ممتعة للجميع", "يعطيكم العافية",
    "أطيب التحيات", "نورت يا غالي", "أهلاً وسهلاً بالكل",
    "ربي يحفظكم", "مساء الورد", "تحية طيبة للجميع",
    "كل التوفيق لكم", "أهلاً بالأصدقاء",
]

NATURAL_MESSAGES_IN = [
    "Hello everyone", "Hi friends", "Nice room", "Good luck",
    "Thank you", "Hey guys", "Hi all", "How are you",
    "Namaste", "Awesome room", "Hello", "Thanks a lot",
    "Nice vibes", "Good evening", "Happy to be here", "Great room",
    "Hey everyone", "Warm welcome all", "Lovely room", "Cheers everyone",
    "Hope you are well", "Good to see you all", "Super room", "Best wishes",
    "Hello friends", "Nice meeting you", "Enjoy the party", "Have a great time",
    "Cool vibes here", "Stay blessed", "Good day everyone", "Hey there",
    "So nice here", "Greetings everyone", "Keep smiling", "Wonderful session",
    "Much love all", "Glad to join", "Hi everyone here", "Great host",
    "Respect to all", "All the best", "Nice hangout", "Hello folks",
    "Sweet vibes", "Good energy here", "Thanks host", "Happy vibes only",
]


class MessageDiversityPicker:
    """
    مختار رسائل ذكي يمنع التكرار:
    - لا يكرر نفس الرسالة بين حسابين داخل نفس الغرفة.
    - لا يكرر نفس الرسالة لنفس الحساب في الغرف المتتالية.
    - لا يكرر آخر الرسائل المستخدمة في الغرف السابقة لنفس المنطقة.
    """

    def __init__(self, bot_history_size: int = 20, region_history_size: int = 24) -> None:
        self._bot_history_size = bot_history_size
        self._region_history_size = region_history_size
        self._bot_recent: dict[str, deque[str]] = {}
        self._region_recent: dict[str, deque[str]] = {
            "ar": deque(maxlen=region_history_size),
            "in": deque(maxlen=region_history_size),
        }

    @staticmethod
    def _region_for(client: AsyncNikoClient) -> str:
        is_india = (
            getattr(client, "app_id", "") == IN_APP_ID_PRO
            or str(getattr(client, "country_code", "")).upper() == "IN"
            or str(getattr(client, "lang", "")).lower() == "en"
        )
        return "in" if is_india else "ar"

    def pick(self, client: AsyncNikoClient, room_used: set[str]) -> str:
        """اختيار رسالة فريدة غير مكررة للغرفة والحساب والمنطقة."""
        region = self._region_for(client)
        pool = NATURAL_MESSAGES_IN if region == "in" else NATURAL_MESSAGES
        bot_hist = self._bot_recent.setdefault(client.name, deque(maxlen=self._bot_history_size))
        region_hist = self._region_recent[region]

        # 1. أفضل مرشح: غير مستخدم في الغرفة + غير مستخدم مؤخراً للبوت + غير مستخدم مؤخراً للمنطقة
        strict = [m for m in pool if m not in room_used and m not in bot_hist and m not in region_hist]
        if strict:
            chosen = random.choice(strict)
        else:
            # 2. بديل: غير مستخدم في الغرفة + غير مستخدم مؤخراً للبوت
            no_room_or_bot = [m for m in pool if m not in room_used and m not in bot_hist]
            if no_room_or_bot:
                chosen = random.choice(no_room_or_bot)
            else:
                # 3. بديل أخير: غير مستخدم في الغرفة على الأقل
                no_room = [m for m in pool if m not in room_used]
                chosen = random.choice(no_room) if no_room else random.choice(pool)

        room_used.add(chosen)
        bot_hist.append(chosen)
        region_hist.append(chosen)
        return chosen


def _pick_natural_message(client: AsyncNikoClient) -> str:
    """اختيار رسالة طبيعية مناسبة لمنطقة/سيرفر الحساب (للتوافق الخلفي)."""
    region = MessageDiversityPicker._region_for(client)
    return random.choice(NATURAL_MESSAGES_IN if region == "in" else NATURAL_MESSAGES)


def get_stagger_delay(rank: int, total: int = 14) -> float:
    """
    منحنى بياني طبيعي للنقر البشري (Gaussian Bell Curve Stagger)
    يوزع نقرات الحسابات بانسيابية ذكية تمنع استنفار جدار الحماية (WAF / Rate-Limiter)
    وتقضي على أخطاء 10054 وانقطاع الاتصال.
    """
    base = random.gauss(0.16, 0.03)
    base = max(0.11, min(0.26, base))
    step = random.gauss(0.16, 0.03)
    step = max(0.11, min(0.23, step))
    return base + (rank * step)


@dataclass
class ClaimResult:
    """نتيجة اقتناص حقيبة واحدة."""
    packet_id: str
    room_id: str
    total_coins: int = 0
    claimed_by: dict[str, int] = field(default_factory=dict)        # bot_name -> coins
    early_claimed_by: dict[str, int] = field(default_factory=dict)  # bot_name -> early-wave coins
    early_lead_s: float = 0.0
    doubled_coins: int = 0
    is_rain: bool = False
    duration_ms: float = 0.0


class SniperService:
    """
    محرك الاقتناص الذكي (Sniper Consumer):
    - يستهلك الغرف المرشحة من PriorityQueue.
    - يدعم تشغيل حتى كتيبتين متزامنتين (max_concurrent_rooms = 2) في غرفتين مستقلتين.
    - يتحكم بدخول وخروج الغرف بتمويه بشري غير متزامن.
    - ينفذ بروتوكول المستطلع الذكي (Scout Probe Protocol) لمنع الحظر في الشات المقفل.
    - ينفذ محرك المتابعة المسبقة (Pre-Follow Engine) لحسم السباق عند 0.0s.
    - ينفذ الاستلام المزدوج (Double Receive) لزيادة العوائد.
    - يسجل الأرباح فورياً في قاعدة بيانات SQLite عبر EarningRepository.
    """

    def __init__(
        self,
        queue: asyncio.PriorityQueue[RoomCandidate],
        pool: AccountPool,
        claimed_ids: Optional[Set[str]] = None,
        closed_rooms: Optional[Set[str]] = None,
        warmup_mgr: Optional[TCPWarmupManager] = None,
        timer: Optional[PrecisionTimer] = None,
        on_room_finished: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.queue = queue
        self.pool = pool
        self.claimed_ids = claimed_ids if claimed_ids is not None else set()
        self.closed_rooms = closed_rooms if closed_rooms is not None else set()
        self.warmup_mgr = warmup_mgr or TCPWarmupManager.get_default()
        self.timer = timer or PrecisionTimer.get_default()
        self.on_room_finished = on_room_finished

        # إعدادات الاقتناص
        self.max_concurrent_rooms = int(get("sniper.max_concurrent_rooms", 2))
        self.double_recv_enabled = bool(get("sniper.double_recv_enabled", True))
        self.double_recv_attempts = int(get("sniper.double_recv_attempts", 8))
        self.pre_follow_window_min = float(get("sniper.pre_follow_window_min", 7.0))
        self.pre_follow_window_max = float(get("sniper.pre_follow_window_max", 22.0))

        # إعدادات الاقتناص المبكر المتدرج المرن (Adaptive Split-Wave Early Claim)
        self.early_claim_enabled = bool(get("sniper.early_claim_enabled", True))
        self.early_claim_adaptive = bool(get("sniper.early_claim_adaptive", True))
        self.early_claim_ratio = max(0.0, min(1.0, float(get("sniper.early_claim_ratio", 0.50))))
        self.early_claim_max_bots = max(1, int(get("sniper.early_claim_max_bots", 5)))
        self.early_lead_min_s = max(0.0, float(get("sniper.early_claim_lead_min_s", 0.9)))
        self.early_lead_max_s = max(self.early_lead_min_s, float(get("sniper.early_claim_lead_max_s", 2.0)))
        self.early_claim_apply_to_rain = bool(get("sniper.early_claim_apply_to_rain", True))
        self.early_claim_rotate_bots = bool(get("sniper.early_claim_rotate_bots", True))
        self.early_claim_fair_rotation = bool(get("sniper.early_claim_fair_rotation", True))
        self.rain_pre_click_enabled = bool(get("sniper.rain_pre_click_enabled", True))
        self.rain_pre_click_lead_min_s = max(0.0, float(get("sniper.rain_pre_click_lead_min_s", 1.0)))
        self.rain_pre_click_lead_max_s = max(
            self.rain_pre_click_lead_min_s,
            float(get("sniper.rain_pre_click_lead_max_s", 2.0)),
        )

        # تتبع عدّاد المشاركات المبكرة لكل بوت لضمان التدوير العادل (Fair Rotation)
        self._early_claim_counts: dict[str, int] = {}

        # تتبع المهام المتزامنة
        self._running = False
        self._consume_task: Optional[asyncio.Task] = None
        self._active_rooms: dict[str, asyncio.Task] = {}  # room_id -> Task
        self._active_rain_tasks: set[asyncio.Task] = set() # مهام المطر الفوري الصاعق
        self._active_rain_rooms: set[str] = set()          # معرفات غرف المطر الجارية
        self._engaged_bots: dict[str, float] = {}          # bot_name -> timestamp (مع Watchdog لمنع التسريب)
        self._failed_attempts: dict[str, int] = {}         # packet_id -> عدد محاولات التخصيص الفاشلة
        self._msg_picker = MessageDiversityPicker()
        self._lock = asyncio.Lock()

        # ذاكرة المتابعات المحلية (bot_name -> set(sender_key))
        self._followed_anchors: dict[str, set[str]] = {}

        # تتبع آخر رصيد معروف لكل بوت لحساب ربح كل حقيبة مطر بدقة (Delta method)
        self._last_rain_balances: dict[str, int] = {}

        # إحصائيات
        self.total_claimed_coins = 0
        self.total_claimed_packets = 0
        self.total_doubled_coins = 0
        self.total_rain_packets = 0
        self.bot_earnings: dict[str, int] = {}

    def _get_engaged_set(self) -> set[str]:
        """إرجاع قائمة البوتات المشغولة حالياً مع تنظيف تلقائي لأي حجز تجاوز 25 ثانية (Watchdog)."""
        now = time.time()
        stale = [b for b, t in self._engaged_bots.items() if now - t > 25.0]
        for b in stale:
            del self._engaged_bots[b]
        return set(self._engaged_bots.keys())

    def _engage(self, bots: list[AsyncNikoClient]) -> None:
        """حجز حسابات الكتيبة مع ختم زمني للـ Watchdog."""
        now = time.time()
        for b in bots:
            self._engaged_bots[b.name] = now

    def _disengage(self, bots: list[AsyncNikoClient]) -> None:
        """تحرير حسابات الكتيبة بنظافة تامة."""
        for b in bots:
            self._engaged_bots.pop(b.name, None)

    # ── 1. دورة حياة الخدمة ──────────────────────────────────────────────────

    async def start(self) -> None:
        """بدء حلقة استهلاك الغرف والاقتناص."""
        if self._running:
            return

        self._running = True
        self._consume_task = asyncio.create_task(self._consume_loop(), name="sniper_consume_loop")
        logger.info(
            "SniperService: انطلق محرك الاقتناص الذكي",
            max_concurrent_rooms=self.max_concurrent_rooms,
            double_recv=self.double_recv_enabled,
        )

    async def stop(self) -> None:
        """إيقاف خدمة الاقتناص وانتظار إنهاء المهام الجارية."""
        if not self._running:
            return

        self._running = False
        if self._consume_task:
            self._consume_task.cancel()
            try:
                await self._consume_task
            except asyncio.CancelledError:
                pass
            self._consume_task = None

        # إلغاء كافة مهام الغرف الجارية
        if self._active_rooms:
            for task in self._active_rooms.values():
                task.cancel()
            await asyncio.gather(*self._active_rooms.values(), return_exceptions=True)
            self._active_rooms.clear()

        # إلغاء مهام المطر الجارية
        if self._active_rain_tasks:
            for task in list(self._active_rain_tasks):
                task.cancel()
            await asyncio.gather(*self._active_rain_tasks, return_exceptions=True)
            self._active_rain_tasks.clear()
            self._active_rain_rooms.clear()

        self._engaged_bots.clear()
        logger.info(
            "SniperService: تم إيقاف محرك الاقتناص بنجاح",
            total_packets=self.total_claimed_packets,
            total_coins=self.total_claimed_coins,
        )

    # ── 2. حلقة استهلاك الطابور والمسار السريع ──────────────────────────────

    def strike_rain_fast(self, candidate: RoomCandidate) -> None:
        """
        مسار الاقتناص الفوري الصاعق لمطر الكوينز (Fast-Path Rain Strike):
        - يتجاوز طابور الغرف العادية ولا يخضع لقيد max_concurrent_rooms.
        - ينطلق في أجزاء من الثانية (خلال 50ms) فور رصد المطر في الماسح.
        - يخصص الحسابات المتاحة فوراً وينفذ نقرات المطر مع التباعد البشري الآمن.
        """
        rid = candidate.room_id
        top_pkt = candidate.top_packet
        if not top_pkt or not top_pkt.is_rain:
            return

        pid = top_pkt.packet_id
        if pid in self.claimed_ids or rid in self._active_rain_rooms:
            return

        self.claimed_ids.add(pid)
        self._active_rain_rooms.add(rid)

        task = asyncio.create_task(
            self._process_rain_strike(candidate),
            name=f"sniper_rain_{rid}",
        )
        self._active_rain_tasks.add(task)
        task.add_done_callback(lambda t: self._cleanup_rain_task(rid, t))

    def _cleanup_rain_task(self, room_id: str, task: asyncio.Task) -> None:
        """تنظيف مهمة المطر وتحرير الغرفة."""
        self._active_rain_tasks.discard(task)
        self._active_rain_rooms.discard(room_id)
        if self.on_room_finished:
            try:
                self.on_room_finished(room_id)
            except Exception:
                pass

    async def _process_rain_strike(self, candidate: RoomCandidate) -> list[ClaimResult]:
        """معالجة اقتناص مطر الكوينز الفوري بأعلى كفاءة وأمان."""
        rid = candidate.room_id
        top_pkt = candidate.top_packet
        if not top_pkt:
            return []

        # تحديد حجم الكتيبة (14 بوتاً أو كل المتاح)
        squad_size = self.pool.determine_squad_size(amount=top_pkt.amount, is_rain=True)

        async with self._lock:
            busy = self._get_engaged_set()
            squad = self.pool.get_squad(
                size=squad_size,
                shuffle=True,
                exclude=busy,
            )
            # 🛡️ ضمان المطر الفوري: إذا كانت الحسابات محجوزة لغرف عادية، نستعير الحسابات النشطة فوراً بأعلى أولوية
            if (not squad or len(squad) < min(5, self.pool.active_count)) and self.pool.active_count > 0:
                logger.info("SniperService: تفعيل استعارة الحسابات لضمان اقتناص المطر فوراً بأعلى أولوية", room_id=rid)
                squad = self.pool.get_squad(
                    size=squad_size,
                    shuffle=True,
                    exclude=None,
                )
            self._engage(squad)

        if not squad:
            logger.warning("SniperService: لا توجد حسابات متاحة لضربة المطر", room_id=rid)
            return []

        results: list[ClaimResult] = []
        try:
            # دخول الغرفة بتمويه بشري سريع
            await self._enter_room(squad, rid, candidate.title)

            # إذا كان للمطر عداد تنازلي قبل النزول: ننتظر حتى آخر 1-2s قبل البداية ثم ننقر مبكراً
            if top_pkt.open_in > 0:
                fetch_time = candidate.discovered_at
                rem_rain = max(0.0, top_pkt.open_in - (time.time() - fetch_time))
                if self.rain_pre_click_enabled:
                    rain_lead = random.uniform(self.rain_pre_click_lead_min_s, self.rain_pre_click_lead_max_s)
                    if rem_rain > rain_lead:
                        logger.info(
                            "SniperService: انتظار النقر الاستباقي قبل نزول المطر",
                            room_id=rid,
                            rem_s=round(rem_rain, 2),
                            lead_s=round(rain_lead, 2),
                        )
                        await self.timer.wait_until_open(max(0.0, top_pkt.open_in - rain_lead), fetch_time=fetch_time)
                elif rem_rain > 0.05:
                    await self.timer.wait_until_open(top_pkt.open_in, fetch_time=fetch_time)

            # تنفيذ اقتناص المطر (فوري عند الصفر أو استباقي قبل النزول بـ 1-2s)
            res = await self._claim_packet(squad, top_pkt, rid)
            results.append(res)

            # فترة خروج طبيعية وسريعة
            await asyncio.sleep(0.3)

        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error("SniperService: خطأ أثناء اقتناص المطر", room_id=rid, error=str(e))
        finally:
            try:
                await self._leave_room(squad, rid)
            except Exception:
                pass
            finally:
                async with self._lock:
                    self._disengage(squad)

        return results

    async def _consume_loop(self) -> None:
        """حلقة استهلاك المرشحين وتوزيعهم على الكتيبتين بالتوازي."""
        try:
            while self._running:
                # ── فحص استباقي: إذا كان العنصر التالي في الطابور مطراً، نسحبه فوراً ──
                if not self.queue.empty():
                    top_candidate = self.queue._queue[0]
                    if top_candidate.top_packet and top_candidate.top_packet.is_rain:
                        try:
                            cand = await asyncio.wait_for(self.queue.get(), timeout=0.1)
                            self.strike_rain_fast(cand)
                            continue
                        except (asyncio.TimeoutError, asyncio.QueueEmpty):
                            pass

                # إذا وصلنا للحد الأقصى من الغرف المتزامنة (مثلاً 2)، ننتظر انتهاء واحدة منها
                while len(self._active_rooms) >= self.max_concurrent_rooms:
                    # أثناء الانتظار، إذا ظهر مطر في الطابور نسحبه ونقتنصه فوراً!
                    if not self.queue.empty():
                        top_candidate = self.queue._queue[0]
                        if top_candidate.top_packet and top_candidate.top_packet.is_rain:
                            try:
                                cand = await asyncio.wait_for(self.queue.get(), timeout=0.1)
                                self.strike_rain_fast(cand)
                                continue
                            except (asyncio.TimeoutError, asyncio.QueueEmpty):
                                pass

                    done, _ = await asyncio.wait(
                        self._active_rooms.values(),
                        return_when=asyncio.FIRST_COMPLETED,
                    )
                    async with self._lock:
                        finished_rooms = [
                            rid for rid, t in self._active_rooms.items() if t in done
                        ]
                        for rid in finished_rooms:
                            del self._active_rooms[rid]

                # سحب مرشح من طابور الأولويات
                try:
                    candidate = await asyncio.wait_for(self.queue.get(), timeout=1.0)
                except asyncio.TimeoutError:
                    continue

                # إذا كان المرشح المسحوب مطراً، إرساله للمسار السريع فوراً
                if candidate.top_packet and candidate.top_packet.is_rain:
                    self.strike_rain_fast(candidate)
                    continue

                rid = candidate.room_id
                # التحقق من عدم وجود الغرفة قيد المعالجة بالفعل
                if rid in self._active_rooms:
                    continue

                # التحقق من وجود حقائب مؤهلة لم تُستلم بعد
                eligible_packets = [p for p in candidate.packets if p.packet_id not in self.claimed_ids]
                if not eligible_packets:
                    continue

                # إطلاق مهمة اقتناص للغرفة
                async with self._lock:
                    task = asyncio.create_task(
                        self._process_room_wrapper(candidate),
                        name=f"sniper_room_{rid}",
                    )
                    self._active_rooms[rid] = task

        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error("SniperService: خطأ في حلقة الاستهلاك", error=str(e))
        finally:
            self._running = False

    async def _process_room_wrapper(self, candidate: RoomCandidate) -> list[ClaimResult]:
        """غلاف معالجة الغرفة لضمان تنظيف المهمة من _active_rooms وتحرير الغرفة في الماسح."""
        rid = candidate.room_id
        try:
            return await self.process_room(candidate)
        finally:
            async with self._lock:
                self._active_rooms.pop(rid, None)
            if self.on_room_finished:
                try:
                    self.on_room_finished(rid)
                except Exception:
                    pass

    # ── 3. معالجة الغرفة واقتناص حقائبها ──────────────────────────────────────

    async def process_room(self, candidate: RoomCandidate) -> list[ClaimResult]:
        """معالجة غرفة كاملة: تخصيص الكتيبة -> الدخول -> التدفئة -> الاقتناص -> الخروج."""
        rid = candidate.room_id
        top_pkt = candidate.top_packet
        if not top_pkt:
            return []

        # إذا كانت الحقيبة مطراً، تحويلها لمسار المطر السريع فوراً
        if top_pkt.is_rain:
            return await self._process_rain_strike(candidate)

        # ── تأخير تخصيص الكتيبة ودخول الغرفة إذا كان العداد بعيداً (> 10s) ──
        # هذا يمنع حجز البوتات في الغرفة دون داعٍ ويتركها متاحة تماماً لاقتناص أي أمطار تظهر
        elapsed_since_discover = time.time() - candidate.discovered_at
        rem_before_prep = max(0.0, top_pkt.open_in - elapsed_since_discover)
        if rem_before_prep > 10.0:
            await asyncio.sleep(rem_before_prep - 10.0)

        # تحديد حجم الكتيبة بحسب قيمة الحقيبة
        squad_size = self.pool.determine_squad_size(
            amount=top_pkt.amount,
            is_rain=top_pkt.is_rain,
        )

        async with self._lock:
            busy = self._get_engaged_set()
            squad = self.pool.get_squad(
                size=squad_size,
                shuffle=True,
                exclude=busy,
            )
            self._engage(squad)

        if not squad:
            pid = top_pkt.packet_id
            self._failed_attempts[pid] = self._failed_attempts.get(pid, 0) + 1
            if self._failed_attempts[pid] >= 2 or top_pkt.open_in <= 0.0:
                self.claimed_ids.add(pid)
                logger.info(
                    "SniperService: تم إغفال حقيبة منتهية أو متكررة التعذر لتفريغ الطابور",
                    room_id=rid,
                    packet_id=pid[:18],
                )
            else:
                logger.warning("SniperService: لا توجد حسابات كافية متاحة للكتيبة", room_id=rid)
            return []

        results: list[ClaimResult] = []
        try:
            # دخول الغرفة بتمويه بشري
            await self._enter_room(squad, rid, candidate.title)

            # معالجة حقائب الغرفة المؤهلة
            for packet in candidate.packets:
                if packet.packet_id in self.claimed_ids:
                    continue

                fetch_time = candidate.discovered_at
                now = time.time()
                elapsed = now - fetch_time
                rem_time = max(0.0, packet.open_in - elapsed)

                # محرك المتابعة المسبقة الهادئة
                if packet.is_follow and self.pre_follow_window_min <= rem_time <= self.pre_follow_window_max:
                    await self._pre_follow(squad, packet)

                # تدفئة اتصالات الشبكة قبل الفتح (وقبل الموجة المبكرة بـ 1s على الأقل)
                warmup_lead = max(
                    self.warmup_mgr.warmup_before_s,
                    (self.early_lead_max_s + 1.0) if self.early_claim_enabled else 0.0,
                )
                if rem_time > warmup_lead:
                    sleep_time = rem_time - warmup_lead
                    await asyncio.sleep(sleep_time)
                    await self.warmup_mgr.warmup_squad(squad)

                # تنفيذ الاقتناص: إما على موجتين (مبكرة في آخر 1-2s + طبيعية عند الصفر) أو موجة واحدة
                rem_after_warmup = max(0.0, packet.open_in - (time.time() - fetch_time))
                should_early_split = (
                    self.early_claim_enabled
                    and self.early_claim_ratio > 0.0
                    and (not packet.is_rain or self.early_claim_apply_to_rain)
                    and rem_after_warmup > 0.25
                )

                if should_early_split:
                    res = await self._claim_packet(
                        squad,
                        packet,
                        rid,
                        fetch_time=fetch_time,
                        use_early_split=True,
                    )
                else:
                    # الانتظار الدقيق للحظة الفتح عبر PrecisionTimer
                    await self.timer.wait_until_open(packet.open_in, fetch_time=fetch_time)
                    res = await self._claim_packet(squad, packet, rid)
                results.append(res)

                # فترة استرخاء طبيعية بعد الاستلام (Post-claim dwell)
                dwell = 0.5 if packet.is_rain else random.uniform(2.0, 3.5)
                await asyncio.sleep(dwell)

        except asyncio.CancelledError:
            pass
        except Exception as e:
            logger.error("SniperService: خطأ أثناء اقتناص الغرفة", room_id=rid, error=str(e))
        finally:
            try:
                # خروج نظيف لجميع حسابات الكتيبة
                await self._leave_room(squad, rid)
            except Exception:
                pass
            finally:
                async with self._lock:
                    self._disengage(squad)

        return results

    # ── 4. اقتناص حقيبة واحدة بكافة الشروط (مع دعم الموجتين المبكرة والطبيعية) ──

    def compute_early_claim_policy(
        self,
        squad_size: int,
        active_bots: Optional[int] = None,
    ) -> tuple[int, float, float]:
        """
        حساب سياسة الاقتناص المبكر المرنة بناءً على عدد البوتات الشغالة (active_bots)
        بحيث تأخذ الموجة الاستباقية نصف البوتات الشغالة مع سقف أمان يمنع استنزاف الحقيبة.

        Returns:
            (early_count, lead_min_s, lead_max_s)
        """
        if squad_size <= 0 or not self.early_claim_enabled or self.early_claim_ratio <= 0.0:
            return 0, self.early_lead_min_s, self.early_lead_max_s

        if squad_size == 1:
            lead_min = max(self.early_lead_min_s, 0.9)
            lead_max = min(self.early_lead_max_s, 1.5)
            return 1, lead_min, max(lead_min, lead_max)

        fleet = active_bots if active_bots is not None else max(squad_size, self.pool.active_count)

        if self.early_claim_adaptive:
            if fleet <= 3:
                lead_min, lead_max = 0.9, 1.6
            elif fleet <= 7:
                lead_min, lead_max = 1.0, 1.8
            elif fleet <= 10:
                lead_min, lead_max = 1.0, 2.0
            else:
                lead_min, lead_max = 1.1, 2.0

            lead_min = max(self.early_lead_min_s, min(lead_min, self.early_lead_max_s))
            lead_max = max(lead_min, min(lead_max, self.early_lead_max_s))
            early_count = max(1, min(squad_size - 1, self.early_claim_max_bots, squad_size // 2))
            return early_count, lead_min, lead_max

        ratio = self.early_claim_ratio
        effective_cap = self.early_claim_max_bots if self.early_claim_ratio < 1.0 else squad_size
        lead_min = self.early_lead_min_s
        lead_max = self.early_lead_max_s

        if ratio >= 1.0:
            return squad_size, lead_min, lead_max

        raw_count = int(round(squad_size * ratio))
        early_count = max(1, min(squad_size - 1, effective_cap, raw_count))
        return early_count, lead_min, lead_max

    def get_early_claim_summary(self, active_bots: Optional[int] = None) -> dict[str, Any]:
        """ملخص السياسة النشطة للاقتناص المبكر لعرضه في بانر المنسق والسجلات."""
        fleet = active_bots if active_bots is not None else self.pool.active_count
        early_count, lead_min, lead_max = self.compute_early_claim_policy(fleet, active_bots=fleet)
        return {
            "enabled": self.early_claim_enabled,
            "adaptive": self.early_claim_adaptive,
            "active_bots": fleet,
            "early_count": early_count,
            "normal_count": max(0, fleet - early_count),
            "lead_min_s": round(lead_min, 2),
            "lead_max_s": round(lead_max, 2),
            "fair_rotation": self.early_claim_fair_rotation,
            "rain_pre_click": self.rain_pre_click_enabled,
        }

    def _split_early_wave(
        self,
        squad: list[AsyncNikoClient],
    ) -> tuple[list[AsyncNikoClient], list[AsyncNikoClient]]:
        """
        تقسيم الكتيبة إلى موجتين بناءً على السياسة المرنة لعدد البوتات الشغالة:
        - early_squad: بوتات الموجة المبكرة (بتدوير عادل لضمان أخذ كل بوت نصيبه).
        - normal_squad: بقية الكتيبة تنطلق عند الصفر الطبيعي.
        """
        if not squad or not self.early_claim_enabled or self.early_claim_ratio <= 0.0:
            return [], list(squad)

        early_count, _, _ = self.compute_early_claim_policy(len(squad))
        if early_count <= 0:
            return [], list(squad)

        ordered = list(squad)
        if self.early_claim_fair_rotation and len(ordered) > 1:
            ordered.sort(key=lambda b: (self._early_claim_counts.get(b.name, 0), random.random()))
        elif self.early_claim_rotate_bots and len(ordered) > 1:
            random.shuffle(ordered)

        if early_count >= len(ordered):
            early_squad, normal_squad = ordered, []
        else:
            early_squad, normal_squad = ordered[:early_count], ordered[early_count:]

        for b in early_squad:
            self._early_claim_counts[b.name] = self._early_claim_counts.get(b.name, 0) + 1

        return early_squad, normal_squad

    async def _execute_claim_wave(
        self,
        wave_squad: list[AsyncNikoClient],
        packet: Packet,
        room_id: str,
        result: ClaimResult,
        exhausted_event: asyncio.Event,
        rain_clicks_sent: list[tuple[AsyncNikoClient, int]],
        room_used_messages: set[str],
        is_early_wave: bool = False,
        skip_scout_probe: bool = False,
    ) -> None:
        """تنفيذ موجة اقتناص واحدة (مبكرة أو طبيعية) لجميع أنواع الحقائب."""
        if not wave_squad or exhausted_event.is_set():
            return

        pid = packet.packet_id

        def _record_hit(bot_name: str, amount: int) -> None:
            result.claimed_by[bot_name] = result.claimed_by.get(bot_name, 0) + amount
            if is_early_wave:
                result.early_claimed_by[bot_name] = result.early_claimed_by.get(bot_name, 0) + amount
            result.total_coins += amount
            self._record_earning(bot_name, room_id, pid, amount)

        # ── أ) مطر الكوينز ──────────────────────────────────────────────────
        if packet.is_rain:
            async def _rain_worker(rank: int, acc: AsyncNikoClient) -> None:
                try:
                    stagger = get_stagger_delay(rank, len(wave_squad))
                    await asyncio.sleep(stagger)

                    # محاكاة نقرات بشرية كاملة للحقائب:
                    # إجمالي النقرات الخام 118-146، والنقرات الصحيحة (validClickNum) بنسبة 48%-52% (≈ 58-75 نقرة)
                    raw_clicks = random.randint(118, 146)
                    ratio = random.uniform(0.48, 0.52)
                    valid_clicks = max(58, int(raw_clicks * ratio))

                    r = await acc.submit_rain(room_id, pid, clicks=valid_clicks)
                    if r.ok():
                        rain_clicks_sent.append((acc, valid_clicks))
                        logger.info(
                            "SniperService: تم رفع نقرات المطر",
                            bot=acc.name,
                            room_id=room_id,
                            valid_clicks=valid_clicks,
                            raw_clicks=raw_clicks,
                            early_wave=is_early_wave,
                        )
                    else:
                        logger.warning("فشل نقر المطر", bot=acc.name, msg=r.message)
                except Exception as e:
                    logger.debug("SniperService: خطأ في نقر المطر للحساب", bot=acc.name, error=str(e))

            await asyncio.gather(*[_rain_worker(i, acc) for i, acc in enumerate(wave_squad)], return_exceptions=True)

        # ── ب) شرط إرسال رسالة (Scout Probe Protocol + تنويع الرسائل) ────────
        elif packet.is_message:
            if room_id in self.closed_rooms:
                logger.warning("SniperService: الشات مغلق مسبقاً — تم تخطي الحقيبة", room_id=room_id)
                return

            remaining_squad = wave_squad
            if not skip_scout_probe:
                scout = wave_squad[0]
                test_msg = self._msg_picker.pick(scout, room_used_messages)
                rm_test = await scout.send_room_message(room_id, test_msg)

                is_chat_closed = False
                msg_err_str = str(rm_test.message).lower()
                if not rm_test.ok():
                    if (
                        rm_test.code in (3015203, -100)
                        or "room public msg close" in msg_err_str
                        or "connectionreset" in msg_err_str
                        or "connection aborted" in msg_err_str
                        or "10054" in msg_err_str
                    ):
                        is_chat_closed = True

                if is_chat_closed:
                    self.closed_rooms.add(room_id)
                    exhausted_event.set()
                    logger.warning("SniperService: كشف مبكر — شات الغرفة مغلق، تم التخطي فوراً", room_id=room_id)
                    return

                await asyncio.sleep(random.uniform(0.12, 0.22))
                r_scout = await scout.receive_packet(pid, is_message_packet=True, public_msg_content=test_msg)
                if r_scout.ok() and isinstance(r_scout.data, dict):
                    amt = int(r_scout.data.get("amount", 0) or 0)
                    if amt > 0:
                        _record_hit(scout.name, amt)
                    else:
                        exhausted_event.set()
                elif r_scout.code in (30020101, 30020103, 3015200):
                    exhausted_event.set()

                remaining_squad = wave_squad[1:]

            if remaining_squad and not exhausted_event.is_set():
                async def _msg_and_claim(rank: int, acc: AsyncNikoClient) -> None:
                    try:
                        stagger = get_stagger_delay(rank, len(remaining_squad))
                        await asyncio.sleep(stagger)

                        if exhausted_event.is_set():
                            return

                        msg = self._msg_picker.pick(acc, room_used_messages)
                        rm = await acc.send_room_message(room_id, msg)
                        if not rm.ok():
                            return

                        await asyncio.sleep(random.uniform(0.12, 0.22))
                        if exhausted_event.is_set():
                            return

                        r = await acc.receive_packet(pid, is_message_packet=True, public_msg_content=msg)
                        if r.ok() and isinstance(r.data, dict):
                            amt = int(r.data.get("amount", 0) or 0)
                            if amt > 0:
                                _record_hit(acc.name, amt)
                            else:
                                exhausted_event.set()
                        else:
                            if r.code in (30020101, 30020103, 3015200) or r.code == -1:
                                exhausted_event.set()
                    except Exception as e:
                        logger.debug("SniperService: خطأ في إرسال رسالة واستلام حقيبة", bot=acc.name, error=str(e))

                await asyncio.gather(*[_msg_and_claim(i, acc) for i, acc in enumerate(remaining_squad)], return_exceptions=True)

        # ── ج) شرط المتابعة والشرط المباشر ───────────────────────────────────
        else:
            sender_key = f"{packet.sender_app_id}:{packet.sender_user_id}"

            async def _claim_worker(rank: int, acc: AsyncNikoClient) -> None:
                try:
                    stagger = get_stagger_delay(rank, len(wave_squad))
                    await asyncio.sleep(stagger)

                    if exhausted_event.is_set():
                        return

                    if packet.is_follow and packet.sender_app_id and packet.sender_user_id:
                        bot_follows = self._followed_anchors.setdefault(acc.name, set())
                        if sender_key not in bot_follows:
                            await acc.follow_anchor(packet.sender_app_id, packet.sender_user_id)
                            bot_follows.add(sender_key)
                            await asyncio.sleep(random.uniform(0.12, 0.20))

                    if exhausted_event.is_set():
                        return

                    r = await acc.receive_packet(pid, is_message_packet=False)
                    if r.ok() and isinstance(r.data, dict):
                        amt = int(r.data.get("amount", 0) or 0)
                        if amt > 0:
                            _record_hit(acc.name, amt)
                        else:
                            exhausted_event.set()
                    else:
                        if r.code == 3015200:
                            await asyncio.sleep(0.35)
                            r2 = await acc.receive_packet(pid, is_message_packet=False)
                            if r2.ok() and isinstance(r2.data, dict):
                                amt2 = int(r2.data.get("amount", 0) or 0)
                                if amt2 > 0:
                                    _record_hit(acc.name, amt2)
                                    return
                        exhausted_event.set()
                except Exception as e:
                    logger.debug("SniperService: خطأ في استلام الحقيبة", bot=acc.name, error=str(e))

            await asyncio.gather(*[_claim_worker(i, acc) for i, acc in enumerate(wave_squad)], return_exceptions=True)

    async def _claim_packet(
        self,
        squad: list[AsyncNikoClient],
        packet: Packet,
        room_id: str,
        fetch_time: Optional[float] = None,
        use_early_split: bool = False,
    ) -> ClaimResult:
        """اقتناص حقيبة واحدة وفق بروتوكولها المحدد مع دعم الموجتين المبكرة والطبيعية وحفظ الأرباح."""
        pid = packet.packet_id
        self.claimed_ids.add(pid)
        t_start = time.perf_counter()

        result = ClaimResult(
            packet_id=pid,
            room_id=room_id,
            is_rain=packet.is_rain,
        )

        exhausted_event = asyncio.Event()
        rain_clicks_sent: list[tuple[AsyncNikoClient, int]] = []
        room_used_messages: set[str] = set()

        if use_early_split:
            _, lead_min, lead_max = self.compute_early_claim_policy(len(squad))
            early_squad, normal_squad = self._split_early_wave(squad)
            lead_s = random.uniform(lead_min, lead_max)
            result.early_lead_s = round(lead_s, 3)

            if early_squad:
                early_target_open = max(0.0, packet.open_in - lead_s)
                await self.timer.wait_until_open(early_target_open, fetch_time=fetch_time)
                logger.info(
                    "SniperService: انطلاق الموجة المبكرة",
                    room_id=room_id,
                    packet_id=pid[:18],
                    early_bots=len(early_squad),
                    normal_bots=len(normal_squad),
                    lead_s=result.early_lead_s,
                )
                await self._execute_claim_wave(
                    early_squad,
                    packet,
                    room_id,
                    result,
                    exhausted_event,
                    rain_clicks_sent,
                    room_used_messages,
                    is_early_wave=True,
                    skip_scout_probe=False,
                )

            if normal_squad and not exhausted_event.is_set():
                await self.timer.wait_until_open(packet.open_in, fetch_time=fetch_time)
                await self._execute_claim_wave(
                    normal_squad,
                    packet,
                    room_id,
                    result,
                    exhausted_event,
                    rain_clicks_sent,
                    room_used_messages,
                    is_early_wave=False,
                    skip_scout_probe=bool(early_squad),
                )
        else:
            await self._execute_claim_wave(
                squad,
                packet,
                room_id,
                result,
                exhausted_event,
                rain_clicks_sent,
                room_used_messages,
                is_early_wave=False,
                skip_scout_probe=False,
            )

        if packet.is_rain:
            self.total_rain_packets += 1
            if rain_clicks_sent:
                asyncio.create_task(
                    self._background_rain_resolve(rain_clicks_sent, room_id, pid),
                    name=f"sniper_rain_resolve_{room_id}",
                )

        # ── الاستلام المزدوج (Double Receive — بعد الصفر فقط) ────────────────
        if self.double_recv_enabled and not exhausted_event.is_set() and squad and not packet.is_rain:
            primary = squad[0]
            doubled_amt = await self._double_receive(primary, pid, packet.is_message)
            if doubled_amt > 0:
                result.doubled_coins = doubled_amt
                result.total_coins += doubled_amt
                result.claimed_by[primary.name] = result.claimed_by.get(primary.name, 0) + doubled_amt
                self._record_earning(primary.name, room_id, pid, doubled_amt)
                self.total_doubled_coins += doubled_amt

        result.duration_ms = (time.perf_counter() - t_start) * 1000

        self.total_claimed_coins += result.total_coins
        if result.total_coins > 0:
            self.total_claimed_packets += 1

        logger.info(
            "SniperService: تم اقتناص الحقيبة",
            room_id=room_id,
            packet_id=pid[:18],
            coins=result.total_coins,
            early_coins=sum(result.early_claimed_by.values()),
            early_bots=len(result.early_claimed_by),
            early_lead_s=result.early_lead_s,
            doubled=result.doubled_coins,
            bots_count=len(result.claimed_by),
        )
        return result

    # ── 5. الاستعلام الخلفي لأرباح المطر، والاستلام المزدوج، والمتابعة المسبقة ──


    async def _background_rain_resolve(
        self,
        bot_clicks_sent: list[tuple[AsyncNikoClient, int]],
        room_id: str,
        packet_id: str,
    ) -> None:
        """
        مهمة استعلام خلفية منفصلة تماماً لأرباح مطر الكوينز:
        - تنتظر تسوية السيرفر (3.5s) دون تعطيل الرادار أو اقتناص أي غرفة أخرى.
        - مطابقة تطبيق أندرويد الأصلي: استعلام واحد فقط بعد انتهاء المدة (لا polling).
        - تعتمد Delta Method للتحقق من الأرباح عبر المحفظة عند غياب بيانات API.
        - تُحدِث bot_earnings و total_claimed_coins بشكل آمن.
        """
        try:
            await asyncio.sleep(3.5)
            total_won = 0

            async def _resolve_one(client: AsyncNikoClient, valid_clicks: int) -> None:
                nonlocal total_won
                coins_won = 0
                try:
                    r_res = await client.query_rain_result(room_id, packet_id)
                    if r_res.ok():
                        r_data = r_res.data
                        if isinstance(r_data, dict):
                            coins_won = int(r_data.get("receiveAmount") or r_data.get("amount") or 0)
                        elif isinstance(r_data, (int, float)):
                            coins_won = int(r_data)
                except Exception:
                    pass

                # فحص احتياطي بالمحفظة (Delta method) عند غياب استجابة API
                if coins_won == 0:
                    try:
                        bal_r = await client.get_balance()
                        if bal_r.ok() and isinstance(bal_r.data, dict):
                            cur_coin = int(bal_r.data.get("coinNum", 0) or 0)
                            prev_coin = self._last_rain_balances.get(client.name, cur_coin)
                            if cur_coin > prev_coin:
                                coins_won = cur_coin - prev_coin
                            # تحديث آخر رصيد معروف للبوت
                            self._last_rain_balances[client.name] = cur_coin
                    except Exception:
                        pass
                else:
                    # في حال أعاد السيرفر القيمة مباشرة، نحدّث آخر رصيد معروف أيضاً
                    self._last_rain_balances[client.name] = (
                        self._last_rain_balances.get(client.name, 0) + coins_won
                    )

                if coins_won > 0:
                    print(f"   💰 🎉 [{client.name}] ربح مطر غرفة {room_id}: +{coins_won:,} Coins!")
                    self.bot_earnings[client.name] = self.bot_earnings.get(client.name, 0) + coins_won
                    self.total_claimed_coins += coins_won
                    total_won += coins_won

            await asyncio.gather(
                *[_resolve_one(c, v) for c, v in bot_clicks_sent],
                return_exceptions=True,
            )

            if total_won > 0:
                print(f"🎉 🌧️ [غرفة {room_id}] إجمالي حصيلة المطر للأسطول: +{total_won:,} Coins\n")

        except Exception as e:
            logger.debug("SniperService._background_rain_resolve: خطأ في خلفية الاستعلام", error=str(e))

    async def _double_receive(self, client: AsyncNikoClient, packet_id: str, is_msg: bool) -> int:
        """محاولات استلام مزدوج سريعة لحصد حصص إضافية حتى نفاد الحقيبة."""
        total_doubled = 0
        for _ in range(self.double_recv_attempts):
            await asyncio.sleep(random.uniform(0.18, 0.30))
            r = await client.receive_packet(packet_id, is_message_packet=is_msg)
            if r.ok() and isinstance(r.data, dict):
                amt = int(r.data.get("amount", 0) or 0)
                if amt <= 0:
                    break
                total_doubled += amt
            else:
                break
        return total_doubled

    async def _pre_follow(self, squad: list[AsyncNikoClient], packet: Packet) -> None:
        """متابعة مسبقة هادئة للمذيع قبل لحظة الفتح لحسم السباق عند 0.0s."""
        s_appid = packet.sender_app_id
        s_uid = packet.sender_user_id
        if not s_appid or not s_uid:
            return

        key = f"{s_appid}:{s_uid}"

        async def _follow_worker(rank: int, acc: AsyncNikoClient):
            try:
                bot_follows = self._followed_anchors.setdefault(acc.name, set())
                if key not in bot_follows:
                    await asyncio.sleep(rank * random.uniform(0.18, 0.32))
                    rf = await acc.follow_anchor(s_appid, s_uid)
                    bot_follows.add(key)
                    if rf.ok():
                        logger.debug("SniperService: تمت المتابعة المسبقة الهادئة", bot=acc.name)
            except Exception as e:
                logger.debug("SniperService: خطأ أثناء المتابعة المسبقة", bot=acc.name, error=str(e))

        await asyncio.gather(*[_follow_worker(i, acc) for i, acc in enumerate(squad)], return_exceptions=True)

    # ── 6. إدارة دخول وخروج الغرف ───────────────────────────────────────────

    async def _enter_room(self, squad: list[AsyncNikoClient], room_id: str, title: str) -> None:
        """دخول الغرفة للكتيبة بفوارق زمنية بشرية طفيفة (40-80ms)."""
        async def _enter(rank: int, acc: AsyncNikoClient):
            try:
                if rank > 0:
                    await asyncio.sleep(rank * random.uniform(0.04, 0.08))
                await acc.enter_room(room_id)
            except Exception as e:
                logger.debug("SniperService: استثناء أثناء دخول الغرفة", bot=acc.name, error=str(e))

        await asyncio.gather(*[_enter(i, acc) for i, acc in enumerate(squad)], return_exceptions=True)
        logger.debug("SniperService: دخلت الكتيبة الغرفة", room_id=room_id, title=title, squad_size=len(squad))

    async def _leave_room(self, squad: list[AsyncNikoClient], room_id: str) -> None:
        """خروج الحسابات بفوارق زمنية غير متزامنة تحاكي البشر (60-140ms)."""
        async def _leave(rank: int, acc: AsyncNikoClient):
            try:
                if rank > 0:
                    await asyncio.sleep(rank * random.uniform(0.06, 0.14))
                await acc.leave_room(room_id)
            except Exception as e:
                logger.debug("SniperService: استثناء أثناء مغادرة الغرفة", bot=acc.name, error=str(e))

        await asyncio.gather(*[_leave(i, acc) for i, acc in enumerate(squad)], return_exceptions=True)
        logger.debug("SniperService: غادرت الكتيبة الغرفة", room_id=room_id)

    # ── 7. تسجيل الأرباح في قاعدة البيانات ──────────────────────────────────

    def _record_earning(self, bot_name: str, room_id: str, packet_id: str, amount: int) -> None:
        """حفظ الربح فورياً في SQLite وتحديث إحصائيات الجلسة."""
        self.bot_earnings[bot_name] = self.bot_earnings.get(bot_name, 0) + amount
        try:
            from src.services.alerts import TelegramAlertService
            TelegramAlertService.get_default().notify_lucky_bag_win(bot_name, room_id, amount)
        except Exception:
            pass
        try:
            earning = Earning(
                bot_name=bot_name,
                room_id=room_id,
                packet_id=packet_id,
                amount=amount,
                currency="coins",
                status="success",
            )
            earnings_repo.create(earning)
        except Exception as e:
            logger.warning("SniperService: تعذر تسجيل الربح في قاعدة البيانات", error=str(e))

    # ── 8. تقارير الأداء ─────────────────────────────────────────────────────

    def status_report(self) -> dict[str, Any]:
        """تقرير أداء السنايبر والأرباح المحققة."""
        return {
            "running": self._running,
            "active_rooms_count": len(self._active_rooms),
            "active_rain_count": len(self._active_rain_tasks),
            "engaged_bots_count": len(self._get_engaged_set()),
            "total_claimed_packets": self.total_claimed_packets,
            "total_claimed_coins": self.total_claimed_coins,
            "total_doubled_coins": self.total_doubled_coins,
            "total_rain_packets": self.total_rain_packets,
            "bot_earnings": dict(self.bot_earnings),
        }
