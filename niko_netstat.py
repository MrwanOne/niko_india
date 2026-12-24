#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
نيكو — مراقب استهلاك الشبكة لكل نوع طلب API
الاستخدام: python3 niko_netstat.py
"""
import sys, os, time, threading, json
from concurrent.futures import ThreadPoolExecutor, as_completed
_HERE = os.path.dirname(os.path.abspath(__file__))
if _HERE not in sys.path: sys.path.insert(0, _HERE)

from niko_client import NikoClient, load_accounts
from config.settings import get
from src.domain.room import RoomCandidate
import requests

# ─── اعتراض طلبات requests لقياس الحجم ──────────────────────────────────────
_lock    = threading.Lock()
_stats   = {}   # {method_name: {"count": N, "sent_bytes": N, "recv_bytes": N, "total_ms": N}}

_orig_post = requests.Session.post

def _patched_post(self, url, data=None, **kwargs):
    t0 = time.time()
    resp = _orig_post(self, url, data=data, **kwargs)
    ms   = (time.time() - t0) * 1000

    # اقرأ اسم الـ method من الـ header المُشفَّر (غير مقروء) → استخدم URL أو data size
    sent = len(data) if isinstance(data, (str, bytes)) else 0
    recv = len(resp.content)

    # محاولة تحديد نوع الطلب من حجم البيانات (تقريبي)
    label = f"sent={sent}B"

    with _lock:
        key = label
        if key not in _stats:
            _stats[key] = {"count": 0, "sent": 0, "recv": 0, "ms": 0}
        _stats[key]["count"] += 1
        _stats[key]["sent"]  += sent
        _stats[key]["recv"]  += recv
        _stats[key]["ms"]    += ms

    return resp

requests.Session.post = _patched_post

# ─── قياس محدد لكل نوع استدعاء ──────────────────────────────────────────────
_call_stats = {}  # {method_name: {...}}
_orig_call  = NikoClient.call

def _patched_call(self, module, app_id, method, params=None, timeout=8.0):
    t0   = time.time()
    resp = _orig_call(self, module, app_id, method, params, timeout)
    ms   = (time.time() - t0) * 1000

    with _lock:
        if method not in _call_stats:
            _call_stats[method] = {"count": 0, "ok": 0, "fail": 0, "ms_total": 0, "ms_max": 0}
        s = _call_stats[method]
        s["count"]    += 1
        s["ms_total"] += ms
        s["ms_max"]    = max(s["ms_max"], ms)
        if resp.ok():
            s["ok"] += 1
        else:
            s["fail"] += 1
    return resp

NikoClient.call = _patched_call

# ─── طباعة التقرير ──────────────────────────────────────────────────────────
def print_report():
    print("\n" + "═"*72)
    print("📊 تقرير استهلاك الشبكة — كل استدعاء API")
    print("═"*72)
    print(f"{'الطلب':<45} {'عدد':>5} {'ناجح':>5} {'فشل':>5} {'متوسط':>8} {'أقصى':>8}")
    print("─"*72)

    rows = sorted(_call_stats.items(), key=lambda x: x[1]["count"], reverse=True)
    total_calls = sum(v["count"] for v in _call_stats.values())

    for method, s in rows:
        avg = s["ms_total"] / s["count"] if s["count"] else 0
        print(f"  {method:<43} {s['count']:>5} {s['ok']:>5} {s['fail']:>5} {avg:>7.0f}ms {s['ms_max']:>7.0f}ms")

    print("─"*72)
    print(f"  {'الإجمالي':<43} {total_calls:>5}")
    print("═"*72)

# ─── مسح متوافق مع Monitor ───────────────────────────────────────────────────
def fetch_lobby_rooms(acc: NikoClient) -> list[dict]:
    """Fetch candidate rooms through the current synchronous client API."""
    page_size = int(get("coordinator.lobby_page_size", 20))
    pages = int(get("coordinator.lobby_pages", 12))

    def _popular(page: int) -> list[dict]:
        response = acc.query_popular_rooms(page_no=page, page_size=page_size)
        if not response.ok():
            return []
        items = response.items or (response.data if isinstance(response.data, list) else [])
        return [
            room
            for room in items
            if room.get("hasRedPacket")
            and not room.get("needPassword")
            and not room.get("password")
        ]

    def _explore(page: int) -> list[dict]:
        try:
            response = acc.query_explore_rooms(page_no=page, page_size=page_size)
        except Exception:
            return []
        if not response.ok():
            return []
        items = response.items or (response.data if isinstance(response.data, list) else [])
        return [
            room
            for room in items
            if room.get("hasRedPacket")
            and not room.get("needPassword")
            and not room.get("password")
        ]

    rooms: list[dict] = []
    with ThreadPoolExecutor(max_workers=pages + 2) as executor:
        futures = [executor.submit(_popular, page) for page in range(1, pages + 1)]
        futures.extend(executor.submit(_explore, page) for page in (1, 2))
        for future in as_completed(futures):
            rooms.extend(future.result())

    unique: list[dict] = []
    seen: set[str] = set()
    for room in rooms:
        room_id = str(room.get("roomId", ""))
        if room_id and room_id not in seen:
            seen.add(room_id)
            unique.append(room)
    return unique


def load_closed_rooms() -> set[str]:
    """Load rooms whose public chat is known to be closed."""
    configured_path = str(get("paths.closed_rooms_file", "closed_chat_rooms.json"))
    path = (
        configured_path
        if os.path.isabs(configured_path)
        else os.path.join(_HERE, configured_path)
    )
    try:
        with open(path, "r", encoding="utf-8") as handle:
            raw = json.load(handle)
    except (OSError, ValueError, TypeError):
        return set()
    if isinstance(raw, list):
        return {str(room_id) for room_id in raw}
    if isinstance(raw, dict):
        return {str(room_id) for room_id in raw.keys()}
    return set()


def inspect_room(
    acc: NikoClient,
    room: dict,
    claimed_ids: set[str],
    closed_rooms: set[str] | None = None,
) -> RoomCandidate | None:
    """Build a modern RoomCandidate from one room response."""
    response = acc.query_ongoing_packets(str(room.get("roomId", "")))
    if not response.ok():
        return None
    return RoomCandidate.from_api_response(
        room,
        response.data or {},
        claimed_ids,
        closed_rooms=closed_rooms or set(),
    )


# ─── محاكاة دورة مسح واحدة ──────────────────────────────────────────────────
def run_one_scan(acc: NikoClient):
    print("🔍 جاري مسح اللوبي...")
    t0    = time.time()
    rooms = fetch_lobby_rooms(acc)
    t1    = time.time()
    print(f"   ✅ وجدت {len(rooms)} غرفة مرشحة في {(t1-t0)*1000:.0f}ms")

    print(f"🔍 فحص الحقائب ({len(rooms)} غرفة)...")
    claimed = set()
    closed_rooms = load_closed_rooms()
    cands = []
    t2 = time.time()
    with ThreadPoolExecutor(max_workers=8) as ex:
        futs = {
            ex.submit(inspect_room, acc, r, claimed, closed_rooms): r
            for r in rooms
        }
        for f in as_completed(futs):
            c = f.result()
            if c: cands.append(c)
    t3 = time.time()
    print(f"   ✅ وجدت {len(cands)} غرفة بها حقائب في {(t3-t2)*1000:.0f}ms")

    print_report()
    total_sent = sum(v["sent"] for v in _stats.values())
    total_recv = sum(v["recv"] for v in _stats.values())
    total_ms   = t3 - t0
    print(f"\n📡 إجمالي البيانات المُرسَلة : {total_sent/1024:.1f} KB")
    print(f"📡 إجمالي البيانات المُستلمة: {total_recv/1024:.1f} KB")
    print(f"⏱  الوقت الإجمالي للدورة    : {total_ms:.2f}s")
    total_calls = sum(v["count"] for v in _call_stats.values())
    print(f"🌐 إجمالي طلبات API          : {total_calls}")
    if total_ms > 0:
        print(f"⚡ معدل الطلبات              : {total_calls/total_ms:.1f} طلب/ثانية")


if __name__ == "__main__":
    try:
        acc = load_accounts()
        if isinstance(acc, list): acc = acc[0]
    except Exception as e:
        print(f"❌ {e}"); sys.exit(1)

    print(f"👤 الحساب: {acc.name} | {acc.nickname}")
    print("─"*72)
    run_one_scan(acc)
