#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════════════╗
║   Niko Party — Lucky Bag Auto-Claimer v4                    ║
║   عامل الاقتناص المتخصص — يُشغَّل مستقلاً أو عبر المنسق   ║
╠══════════════════════════════════════════════════════════════╣
║  الاستخدام المستقل (بدون منسق):                            ║
║    python3 niko_lucky_bag.py 2104497                        ║
║    python3 niko_lucky_bag.py 2104497 3710727                ║
║    python3 niko_lucky_bag.py 2104497 --accounts bot1 bot2   ║
║                                                             ║
║  الاستخدام عبر المنسق (التوصية):                           ║
║    python3 run_coordinator_v4.py                            ║
╚══════════════════════════════════════════════════════════════╝
"""

import sys
import os
import json
import time
import random
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from typing import Optional

_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path:
    sys.path.insert(0, _HERE)

from niko_client import load_accounts, NikoClient, save_account_session, build_stagger_delays
from src.utils.logger import logger

# ─── إعدادات مكافحة الكشف والأمان (Anti-Detection / Stealth Settings) ────────
POLL_INTERVAL_BASE = 5.0    # القاعدة الأساسية لزمن المسح (ثواني)
HUMAN_MIN_REACTION = 0.18   # أدنى زمن استجابة بشرية (ثانية)
HUMAN_MAX_REACTION = 0.42   # أقصى زمن استجابة بشرية (ثانية)
ACCOUNT_STAGGER    = 0.10   # الفارق الزمني القصير بين البوتات (100ms) — سريع لكن آمن
DOUBLE_RECV        = True   # استلام مزدوج آمن
DOUBLE_ATTEMPTS    = 2      # محاولتان كحد أقصى لتجنب إثارة الشبهات
DOUBLE_DELAY_BASE  = 0.35   # مهلة بين المحاولتين
RAIN_MIN_CLICKS    = 50     # نقرات واقعية تحاكي ضغطات الأصابع البشرية
RAIN_MAX_CLICKS    = 75
POOL_SCAN_ALL      = True   # مسح كل حقائب الـ Pool
CLAIM_MSG_PKTS     = True   # استلام حقائب conditionType=2
COND_SKIP          = {3}    # شروط نتخطاها (3=هدية)


# ─── إحصائيات ────────────────────────────────────────────────────────────────
class Stats:
    def __init__(self):
        self._lock   = threading.Lock()
        self.claimed = 0
        self.doubled = 0
        self.rain    = 0
        self.coins   = 0
        self.start   = datetime.now()
        self.start_coins: Optional[int] = None

    def add(self, coins: int, kind: str = "claim"):
        with self._lock:
            self.coins += coins
            if kind == "claim":   self.claimed += 1
            elif kind == "double": self.doubled += 1
            elif kind == "rain":   self.rain += 1

    def summary(self, real_delta: int = 0) -> str:
        el = (datetime.now() - self.start).seconds
        h, r = divmod(el, 3600); m, s = divmod(r, 60)
        return (
            f"\n{'═'*58}\n"
            f"📊 ملخص الجلسة [{h:02d}:{m:02d}:{s:02d}]\n"
            f"   🎁 حقائب مستلمة : {self.claimed}\n"
            f"   ⚡ استلام مزدوج : {self.doubled}\n"
            f"   🌧️ ضربات مطر   : {self.rain}\n"
            f"   💰 إجمالي مُدَّعى: {self.coins:,} Coins\n"
            f"   📈 تغيير حقيقي : {real_delta:+,} Coins\n"
            f"{'═'*58}"
        )

STATS = Stats()


# ─── مساعدات ─────────────────────────────────────────────────────────────────
def ts(): return datetime.now().strftime("%H:%M:%S")

def log(msg: str, room: str = "", lvl: str = "·"):
    icons = {"OK":"✅","WARN":"⚠️ ","ERR":"❌","MONEY":"💰","WAIT":"⏳","STAY":"🔄"}
    ic = icons.get(lvl, lvl)
    r = f"[{room}] " if room else ""
    formatted = f"{r}{ic} {msg}"
    if lvl == "ERR":
        logger.error(formatted)
    elif lvl == "WARN":
        logger.warning(formatted)
    else:
        logger.info(formatted)


# ─── استلام حقيبة واحدة ──────────────────────────────────────────────────────
def claim_bag(accounts: list, pkt: dict, room_id: str, claimed_ids: set) -> int:
    """
    يستلم الحقيبة عبر كل الحسابات بنظام الفوارق الزمنية الذكي (Smart Stagger).
    المميزات الأمنية:
      • فوارق slot-based مُحسوبة مسبقاً — مضمونة لأي عدد بوتات (1–12+)
      • جيتر عشوائي ±20% لكل فاصل لمحاكاة أصابع بشرية مختلفة
      • نافذة كلية محدودة: ~400ms لـ3 بوتات، ~1500ms لـ12 بوت
      • استلام مزدوج مقنن (محاولتان كحد أقصى)
    """
    n           = len(accounts)
    pid            = pkt["id"]
    is_rain        = pkt.get("is_rain", False)
    is_follow      = pkt.get("is_follow", False)
    is_msg         = pkt.get("is_msg", False)
    cond           = pkt.get("cond", 0)
    sender_app_id  = pkt.get("sender_app_id", "")
    sender_user_id = pkt.get("sender_user_id", "")
    claimed_ids.add(pid)
    total = 0

    COND_LABEL = {0:"عام🟢", 1:"متابعة🔵", 2:"رسالة🟡", -1:"🌧️مطر"}
    log(f"CLAIM [{COND_LABEL.get(cond,'?')}] {pid[:22]} | {pkt.get('amount',0)} Coins | {n} بوت", room_id, "OK")

    # ── مطر الحقائب ──────────────────────────────────────────────────────────
    if is_rain:
        rain_duration = pkt.get("remain", 15)
        # البوتات تبدأ بفوارق صغيرة جداً — كلها تنتظر نهاية المطر معاً
        slots = build_stagger_delays(n, mode="rain")

        def _rain(idx: int, acc: NikoClient):
            time.sleep(slots[idx])
            # محاكاة واقعية: validClickNum ≈ 47% من إجمالي النقرات
            # (PocketRainView.java: setComboNumber — 50% عشوائية تُحتسب)
            total_clicks = random.randint(RAIN_MIN_CLICKS, RAIN_MAX_CLICKS)
            valid_clicks = max(10, int(total_clicks * random.uniform(0.42, 0.52)))

            # انتظار انتهاء مدة المطر أولاً (onFinish → uploadPacketRainValidCount)
            wait_secs = max(0, rain_duration) + random.uniform(0.3, 0.9)
            log(f"[{acc.name}] 🌧️ {total_clicks} نقرة ({valid_clicks} صحيحة) — انتظار {wait_secs:.1f}s", room_id, "WAIT")
            time.sleep(wait_secs)

            r = acc.submit_rain(room_id, pid, clicks=valid_clicks)
            if r.ok():
                log(f"[{acc.name}] 🌧️ أُرسلت ✅", room_id, "OK")
                STATS.add(0, "rain")
                time.sleep(random.uniform(0.8, 1.5))
                r2 = acc.query_rain_result(room_id, pid)
                if r2.ok() and r2.data:
                    c = (r2.data or {}).get("amount", 0)
                    if c:
                        log(f"[{acc.name}] 🌧️ نتيجة: +{c} Coins", room_id, "MONEY")
                        STATS.add(c, "claim")
                else:
                    log(f"[{acc.name}] 🌧️ لا نتيجة: {r2.message}", room_id, "WARN")
            else:
                log(f"[{acc.name}] 🌧️ فشل: {r.message}", room_id, "WARN")

        with ThreadPoolExecutor(max_workers=n) as ex:
            futs = [ex.submit(_rain, idx, acc) for idx, acc in enumerate(accounts)]
            for f in futs: f.result()
        return 0

    # ── conditionType=1: متابعة المرسل أولاً ─────────────────────────────────
    if is_follow and sender_app_id and sender_user_id:
        slots = build_stagger_delays(n, mode="follow")

        def _follow_claim(idx: int, acc: NikoClient):
            time.sleep(slots[idx])                               # slot مُحسوب مسبقاً
            rf = acc.follow_anchor(sender_app_id, sender_user_id)
            if rf.ok():
                log(f"[{acc.name}] 🔵 تابع ✅", room_id, "OK")
            else:
                log(f"[{acc.name}] 🔵 متابعة: {rf.message} ({rf.code})", room_id, "WARN")

            time.sleep(random.uniform(0.22, 0.45))               # مهلة قصيرة ثم فتح
            r = acc.receive_packet(pid, is_message_packet=False)
            if r.ok():
                amt = (r.data or {}).get("amount", 0)
                rn  = (r.data or {}).get("receivedNum", "?")
                tot = (r.data or {}).get("totalNum", "?")
                log(f"[{acc.name}] 🎉 +{amt} Coins ({rn}/{tot})", room_id, "MONEY")
                STATS.add(amt, "claim")
                return amt
            else:
                log(f"[{acc.name}] فشل: {r.message} ({r.code})", room_id, "WARN")
                return 0

        with ThreadPoolExecutor(max_workers=n) as ex:
            futs = [ex.submit(_follow_claim, idx, acc) for idx, acc in enumerate(accounts)]
            for f in futs:
                v = f.result()
                if v: total += v

        if DOUBLE_RECV and total > 0:
            for att in range(1, DOUBLE_ATTEMPTS + 1):
                time.sleep(DOUBLE_DELAY_BASE + random.uniform(0.05, 0.15))
                r = accounts[0].receive_packet(pid, is_message_packet=False)
                if r.ok():
                    amt = (r.data or {}).get("amount", 0)
                    log(f"[{accounts[0].name}] ⚡ مزدوج #{att}: +{amt}", room_id, "MONEY")
                    STATS.add(amt, "double"); total += amt
                else:
                    break
        return total

    # ── conditionType=2: إرسال رسالة أولاً ───────────────────────────────────
    if is_msg:
        # المصدر: PocketStateViewModel.java — extraUserInfo يُرسل فقط إذا publicMsg.length() > 0
        pub_msg = pkt.get("public_msg_content", "")
        fallback_msgs = ["❤️", "🎁", "مرحبا", "👋", "💫", "🌟", "🎉", "hi", "🔥", "كفو", "منورين"]
        slots = build_stagger_delays(n, mode="follow")

        def _msg_claim(idx: int, acc: NikoClient):
            time.sleep(slots[idx])                               # slot مُحسوب مسبقاً
            msg_to_send = pub_msg if pub_msg else random.choice(fallback_msgs)
            rm = acc.send_room_message(room_id, msg_to_send)
            if rm.ok():
                log(f"[{acc.name}] 🟡 رسالة ({msg_to_send}) ✅", room_id, "OK")
            else:
                log(f"[{acc.name}] 🟡 رسالة: {rm.message} ({rm.code})", room_id, "WARN")

            time.sleep(random.uniform(0.22, 0.45))               # مهلة قصيرة ثم فتح
            r = acc.receive_packet(pid, is_message_packet=True, public_msg_content=pub_msg)
            if r.ok():
                amt = (r.data or {}).get("amount", 0)
                rn  = (r.data or {}).get("receivedNum", "?")
                tot = (r.data or {}).get("totalNum", "?")
                log(f"[{acc.name}] 🎉 +{amt} Coins ({rn}/{tot})", room_id, "MONEY")
                STATS.add(amt, "claim")
                return amt
            else:
                log(f"[{acc.name}] فشل: {r.message} ({r.code})", room_id, "WARN")
                return 0

        with ThreadPoolExecutor(max_workers=n) as ex:
            futs = [ex.submit(_msg_claim, idx, acc) for idx, acc in enumerate(accounts)]
            for f in futs:
                v = f.result()
                if v: total += v

        if DOUBLE_RECV and total > 0:
            for att in range(1, DOUBLE_ATTEMPTS + 1):
                time.sleep(DOUBLE_DELAY_BASE + random.uniform(0.05, 0.15))
                r = accounts[0].receive_packet(pid, is_message_packet=True, public_msg_content=pub_msg)
                if r.ok():
                    amt = (r.data or {}).get("amount", 0)
                    log(f"[{accounts[0].name}] ⚡ مزدوج #{att}: +{amt}", room_id, "MONEY")
                    STATS.add(amt, "double"); total += amt
                else:
                    break
        return total

    # ── conditionType=0: استلام مباشر ────────────────────────────────────────
    slots = build_stagger_delays(n, mode="claim")

    def _direct_claim(idx: int, acc: NikoClient) -> int:
        time.sleep(slots[idx])                                   # slot مُحسوب مسبقاً
        r = acc.receive_packet(pid, is_message_packet=False)
        if r.ok():
            amt = (r.data or {}).get("amount", 0)
            rn  = (r.data or {}).get("receivedNum", "?")
            tot = (r.data or {}).get("totalNum", "?")
            log(f"[{acc.name}] 🎉 +{amt} Coins ({rn}/{tot})", room_id, "MONEY")
            STATS.add(amt, "claim")
            return amt
        else:
            log(f"[{acc.name}] فشل: {r.message} ({r.code})", room_id, "WARN")
            return 0

    with ThreadPoolExecutor(max_workers=n) as ex:
        futs = [ex.submit(_direct_claim, idx, acc) for idx, acc in enumerate(accounts)]
        for f in futs:
            v = f.result()
            if v: total += v

    if DOUBLE_RECV and total > 0:
        for att in range(1, DOUBLE_ATTEMPTS + 1):
            time.sleep(DOUBLE_DELAY_BASE + random.uniform(0.05, 0.15))
            r = accounts[0].receive_packet(pid, is_message_packet=False)
            if r.ok():
                amt = (r.data or {}).get("amount", 0)
                log(f"[{accounts[0].name}] ⚡ مزدوج #{att}: +{amt}", room_id, "MONEY")
                STATS.add(amt, "double"); total += amt
            else:
                break

    return total


# ─── مسح غرفة واحدة ──────────────────────────────────────────────────────────
def scan_room(acc: NikoClient, room_id: str, claimed_ids: set) -> list:
    """يعيد قائمة الحقائب الصالحة مرتبة بالعداد."""
    res = acc.query_ongoing_packets(room_id)
    if not res.ok():
        return []

    data  = res.data or {}
    bags  = []
    COND_LABEL = {0:"عام🟢", 1:"متابعة🔵", 2:"رسالة🟡", -1:"🌧️مطر"}

    def _parse(pkt: dict, is_rain: bool = False):
        pid  = pkt.get("redPacketId")
        if not pid or pid in claimed_ids:
            return
        if pkt.get("hasReceive"):
            return
        cond = -1 if is_rain else pkt.get("conditionType", 0)
        if cond in COND_SKIP:
            return

        wait    = pkt.get("redPacketWaitTime")
        open_in = float(wait if wait is not None else 0)
        if open_in < 0: open_in = 0.0

        # استخراج publicMsgContent من حقل extra (مطلوب لحقيبة conditionType=2)
        # المصدر: PacketBean.getPublicMsg() ← new JSONObject(extra).optString("publicMsgContent")
        public_msg_content = ""
        if cond == 2:
            try:
                extra_raw = pkt.get("extra", "{}")
                extra_data = json.loads(extra_raw) if isinstance(extra_raw, str) else (extra_raw or {})
                public_msg_content = str(extra_data.get("publicMsgContent", "") or "")
            except Exception:
                public_msg_content = ""

        bags.append({
            "id"               : pid,
            "open_in"          : open_in,
            "remain"           : float(pkt.get("redPacketRemainTime") or 600),
            "amount"           : pkt.get("redPacketAmount", 0),
            "cond"             : cond,
            "is_rain"          : is_rain,
            "is_follow"        : cond == 1,
            "is_msg"           : cond == 2,
            "sender_app_id"    : pkt.get("redPacketSendUserAppId", ""),
            "sender_user_id"   : pkt.get("redPacketSendUserId", ""),
            "public_msg_content": public_msg_content,
            "label"            : COND_LABEL.get(cond, f"cond={cond}"),
        })

    # الحقيبة النشطة
    if data.get("redPacket"):
        _parse(data["redPacket"])

    # قائمة الانتظار
    if POOL_SCAN_ALL:
        for pp in (data.get("redPacketPool") or []):
            _parse(pp)

    # المطر
    rain = data.get("redPacketRain")
    if rain and rain.get("redPacketId"):
        _parse(rain, is_rain=True)

    bags.sort(key=lambda b: b["open_in"])
    return bags


# ─── حلقة مراقبة غرفة (Adaptive Stealth Monitoring) ─────────────────────────
def monitor_room(accounts: list, room_id: str, claimed_ids: set):
    primary    = accounts[0]
    scan_count = 0

    log(f"بدء مراقبة الغرفة {room_id} | {len(accounts)} حساب(ات) [نظام التخفي نشط]", room_id, "OK")

    # دخول متدرج طبيعي لكل حساب
    for idx, acc in enumerate(accounts):
        if idx > 0:
            time.sleep(random.uniform(0.35, 0.70))
        r = acc.enter_room(room_id)
        log(f"[{acc.name}] {'✅ دخل' if r.ok() else '⚠️ ' + r.message}", room_id)
        save_account_session(acc.name, room_id=room_id)

    while True:
        try:
            scan_count += 1

            # محاكاة تشتت بشري طبيعي نادر (4% احتمالية تأخير خفيف لمحاكاة السلوك الإنساني)
            if random.random() < 0.04 and scan_count > 6:
                time.sleep(random.uniform(1.2, 2.5))

            bags = scan_room(primary, room_id, claimed_ids)

            if not bags:
                if scan_count % 6 == 0:
                    log(f"لا توجد حقائب | مسح #{scan_count}", room_id, "WAIT")
                # فحص تكيفي هادئ عند غياب الحقائب (5.5s - 9.0s)
                time.sleep(random.uniform(5.5, 9.0))
                continue

            top = bags[0]
            countdown = top["open_in"]
            log(f"أقرب حقيبة: عداد={countdown:.1f}s | {top['amount']}💰 {top['label']}", room_id)

            # معدل استعلام تكيفي (Adaptive Polling) حسب بُعد موعد فتح الحقيبة
            if countdown > 120.0:
                wait = random.uniform(14.0, 22.0)
                log(f"⏳ عداد طويل: فحص بعد {wait:.1f}s...", room_id, "WAIT")
                time.sleep(wait)
                continue
            elif countdown > 35.0:
                wait = random.uniform(6.5, 11.0)
                time.sleep(wait)
                continue
            elif countdown > 10.0:
                wait = random.uniform(3.0, 5.0)
                time.sleep(wait)
                continue
            elif countdown > 2.0:
                # اقتراب الموعد: انتظار دقيق حتى ما قبل الصفر بثانية
                wait = max(0.5, countdown - random.uniform(0.8, 1.3))
                time.sleep(wait)
                continue

            # الحقيبة جاهزة الآن أو خلال أقل من ثانيتين
            if countdown > 0:
                time.sleep(countdown)

            # وقت الاقتناص مع مراعاة رد الفعل البشري والتباعد
            log(f"⚡ CLAIM: {top['id'][:22]} | {top['amount']} Coins {top['label']}", room_id, "OK")
            claim_bag(accounts, top, room_id, claimed_ids)

            # استلام الحقائب الجاهزة الأخرى في نفس الغرفة بتباعد آمن
            for extra in bags[1:]:
                if extra["open_in"] <= 2.0 and extra["id"] not in claimed_ids:
                    time.sleep(random.uniform(0.3, 0.6))
                    log(f"⚡ EXTRA: {extra['id'][:22]}", room_id, "OK")
                    claim_bag(accounts, extra, room_id, claimed_ids)

            # راحة قصيرة بعد الاقتناص
            time.sleep(random.uniform(2.5, 4.0))

        except KeyboardInterrupt:
            raise
        except Exception as e:
            log(f"خطأ: {e}", room_id, "ERR")
            time.sleep(random.uniform(3.0, 6.0))


# ─── نقطة الدخول ─────────────────────────────────────────────────────────────
def main():
    args = sys.argv[1:]
    if not args or "--help" in args:
        print(__doc__)
        return

    room_ids, acc_names, in_acc = [], [], False
    for a in args:
        if a == "--accounts":  in_acc = True
        elif in_acc:           acc_names.append(a.lower())
        elif a.isdigit():      room_ids.append(a)
        else:                  acc_names.append(a.lower())

    if not room_ids:
        print("❌ حدد معرف غرفة واحدة على الأقل")
        return

    try:
        accounts = load_accounts(*acc_names) if acc_names else load_accounts()
        if isinstance(accounts, NikoClient):
            accounts = [accounts]
    except (FileNotFoundError, ValueError) as e:
        print(f"❌ {e}"); return

    if not accounts:
        print("❌ لا توجد حسابات"); return

    # ── رصيد البداية ──
    try:
        r = accounts[0].call("vivalive-account","v.ac.queryUserAllCurrencyBalances","queryUserAllCurrencyBalances")
        if r.ok() and r.data:
            STATS.start_coins = r.data.get("coinNum", 0)
    except Exception:
        pass

    print("╔" + "═"*58 + "╗")
    print("║   🎁 Niko Lucky Bag Auto-Claimer v4                   ║")
    print("╚" + "═"*58 + "╝")
    print(f"🕐 بدأ      : {ts()}")
    print(f"🔍 الغرف    : {', '.join(room_ids)}")
    print(f"👤 الحسابات : {[a.name for a in accounts]}")
    print(f"⏱  فترة مسح : تكيفية (Adaptive ~{POLL_INTERVAL_BASE}s)")
    print(f"⚡ مزدوج    : {'✅ ' + str(DOUBLE_ATTEMPTS) + ' مرات' if DOUBLE_RECV else '❌'}")
    if STATS.start_coins is not None:
        print(f"💰 رصيد بدء : {STATS.start_coins} Coins")
    print("─" * 60)
    print("Ctrl+C للإيقاف\n")

    claimed_ids: set = set()

    try:
        if len(room_ids) == 1:
            monitor_room(accounts, room_ids[0], claimed_ids)
        else:
            # غرف متعددة — خيوط موازية بـ claimed_ids مشترك
            threads = []
            for rid in room_ids:
                t = threading.Thread(
                    target=monitor_room,
                    args=(accounts, rid, claimed_ids),
                    daemon=True, name=f"room-{rid}"
                )
                t.start()
                threads.append(t)
                time.sleep(0.3)
            while any(t.is_alive() for t in threads):
                time.sleep(1)

    except KeyboardInterrupt:
        print("\n\n[*] إيقاف — جاري الخروج...")
        for acc in accounts:
            for rid in room_ids:
                acc.leave_room(rid)
                save_account_session(acc.name, room_id=None)

        real_delta = 0
        try:
            r = accounts[0].call("vivalive-account","v.ac.queryUserAllCurrencyBalances","queryUserAllCurrencyBalances")
            if r.ok() and r.data and STATS.start_coins is not None:
                real_delta = r.data.get("coinNum", 0) - STATS.start_coins
        except Exception:
            pass

        print(STATS.summary(real_delta))
        print("✅ تم الإيقاف.")


if __name__ == "__main__":
    main()
