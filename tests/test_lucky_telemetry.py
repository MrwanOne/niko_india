"""اختبارات وحدة لمحرك مراقبة وتحليل تخزين هدايا الحظ (Lucky Pool Telemetry)."""

from __future__ import annotations

import csv
import json
from pathlib import Path

from src.services.lucky_telemetry import (
    BigHitSnapshot,
    LUCKY_TYPE_GREEN,
    LUCKY_TYPE_NORMAL,
    LUCKY_TYPE_YELLOW,
    LuckyGiftEvent,
    LuckyPoolTelemetryTracker,
    LuckyTelemetryStore,
    RoomPoolState,
    parse_lucky_gift_type,
)


def test_parse_lucky_gift_type_variants() -> None:
    """التحقق من تصنيف هدايا الحظ: خضراء (0)، صفراء (1)، وعادية (-1)."""
    assert parse_lucky_gift_type('{"luckyGiftType": 0}') == LUCKY_TYPE_GREEN
    assert parse_lucky_gift_type('{"luckyGiftType": 1}') == LUCKY_TYPE_YELLOW
    assert parse_lucky_gift_type({"luckyGiftType": 1}) == LUCKY_TYPE_YELLOW
    assert parse_lucky_gift_type('{"other": 99}') == LUCKY_TYPE_NORMAL
    assert parse_lucky_gift_type("invalid-json") == LUCKY_TYPE_NORMAL
    assert parse_lucky_gift_type(None) == LUCKY_TYPE_NORMAL


def test_yellow_storage_then_green_big_hit_flow(tmp_path: Path) -> None:
    """
    محاكاة السيناريو الواقعي:
      1. إرسال هدايا صفراء (بط / ورد أصفر) تتراكم وتُطلق تنبيه الغرفة الساخنة.
      2. إرسال هدية خضراء (مروحة) لعدة مستلمين وتخرج 500x.
      3. التحقق من دقة اللقطة قبل التصفير وحساب التهدئة عند ضربة ثانية.
    """
    db_file = tmp_path / "lucky_test.db"
    store = LuckyTelemetryStore(db_path=str(db_file))

    hot_alerts: list[RoomPoolState] = []
    big_hits: list[BigHitSnapshot] = []

    tracker = LuckyPoolTelemetryTracker(
        store=store,
        big_hit_multiplier=100,
        hot_room_yellow_threshold=50_000,
        on_hot_room=hot_alerts.append,
        on_big_hit=big_hits.append,
    )

    # 1. هدية عادية يتم تجاهلها
    normal = tracker.process_gift_dict(
        {
            "roomId": "2104497",
            "goodsId": 1001,
            "goodsName": "Normal Rose",
            "goodsNum": 1,
            "goodsExtra": "{}",
            "totalPrice": 1000,
            "totalRebate": 0,
            "totalTime": 0,
        },
        timestamp=1000.0,
    )
    assert normal is None
    assert tracker.normal_gifts_ignored == 1

    # 2. هدايا صفراء (تخزين): 100,000 إنفاق، 40,000 استرداد => صافي تخزين 60,000 (>= 50,000)
    yellow_ev = tracker.process_gift_dict(
        {
            "roomId": "2104497",
            "senderUserId": "u1",
            "senderNickName": "PlayerA",
            "goodsId": 2001,
            "goodsName": "Yellow Duck",
            "goodsNum": 99,
            "goodsExtra": json.dumps({"luckyGiftType": 1}),
            "totalPrice": 100_000,
            "totalRebate": 40_000,
            "totalTime": 0,
            "multiplier": 0,
            "receiverNameList": ["Mic1", "Mic2"],
            "sendType": 3,
        },
        timestamp=1010.0,
    )
    assert isinstance(yellow_ev, LuckyGiftEvent)
    assert yellow_ev.is_yellow
    assert yellow_ev.receiver_count == 2
    assert len(hot_alerts) == 1
    assert hot_alerts[0].yellow_stored_since_last_big_hit == 60_000

    # 3. هدية خضراء (مروحة) تضرب 500x وتسترد 250,000 كوينز
    green_hit1 = tracker.process_gift_dict(
        {
            "roomId": "2104497",
            "senderUserId": "u2",
            "senderNickName": "Hunter",
            "goodsId": 3002,
            "goodsName": "Fan",
            "goodsNum": 20,
            "goodsExtra": json.dumps({"luckyGiftType": 0}),
            "totalPrice": 20_000,
            "totalRebate": 250_000,
            "totalTime": 500,
            "multiplier": 500,
            "biggest": True,
            "receiverNameList": ["Mic1", "Mic2", "Mic3", "Mic4"],
            "sendType": 1,
        },
        timestamp=1050.0,
    )
    assert green_hit1 is not None and green_hit1.is_green
    assert len(big_hits) == 1
    snap1 = big_hits[0]
    assert snap1.effective_multiplier == 500
    assert snap1.room_yellow_since_last_hit_stored == 60_000
    assert snap1.room_since_last_hit_stored == 60_000
    assert snap1.seconds_since_last_room_hit is None
    assert snap1.seconds_since_last_gift_hit is None

    # بعد الضربة الكبرى يجب أن يتصفر عداد ما بعد الضربة الكبرى وتنبيه السخونة
    room_state = tracker.rooms["2104497"]
    assert room_state.yellow_stored_since_last_big_hit == 0
    assert room_state.hot_alert_triggered is False

    # 4. ضربة كبرى ثانية لنفس الهدية بعد 45 ثانية
    tracker.process_gift_dict(
        {
            "roomId": "2104497",
            "senderUserId": "u2",
            "senderNickName": "Hunter",
            "goodsId": 3002,
            "goodsName": "Fan",
            "goodsNum": 10,
            "goodsExtra": json.dumps({"luckyGiftType": 0}),
            "totalPrice": 10_000,
            "totalRebate": 100_000,
            "totalTime": 1000,
            "multiplier": 1000,
            "receiverNameList": ["Mic1"],
        },
        timestamp=1095.0,
    )
    assert len(big_hits) == 2
    assert big_hits[1].seconds_since_last_room_hit == 45.0
    assert big_hits[1].seconds_since_last_gift_hit == 45.0

    # 5. حدث كومبو 2415
    combo = tracker.process_combo_dict(
        {
            "roomId": "2104497",
            "userId": "u2",
            "nickname": "Hunter",
            "giftId": "3002",
            "giftNum": 30,
            "bonus": 350_000,
        },
        timestamp=1100.0,
    )
    assert combo.bonus == 350_000
    assert tracker.combo_events_count == 1

    # 6. التحقق من التقرير التحليلي وتصدير CSV
    report = store.generate_analysis_report()
    assert report["overview"]["total_events"] == 3
    assert report["overview"]["yellow_net_stored"] == 60_000
    assert report["overview"]["max_multiplier"] == 1000
    assert report["tiers"]["500x_plus"]["count"] == 2
    assert report["tiers"]["1000x_plus"]["count"] == 1
    assert report["tiers"]["500x_plus"]["avg_gift_cooldown_s"] == 45.0

    csv_path = tmp_path / "big_hits.csv"
    exported = store.export_big_hits_csv(str(csv_path))
    assert exported == 2
    with open(csv_path, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    assert len(rows) == 2
    assert rows[0]["effective_multiplier"] == "500"
    assert rows[1]["effective_multiplier"] == "1000"


def test_wrapped_push_message_envelope() -> None:
    """التحقق من فك تغليف PushMessage الرسمي (حقل content كنص JSON داخل 2457)."""
    inner = {
        "roomId": "37364458",
        "senderUserId": "u9",
        "senderNickName": "Tester",
        "goodsId": 2005,
        "goodsName": "Yellow Duck",
        "goodsNum": 10,
        "goodsExtra": json.dumps({"luckyGiftType": 1}),
        "totalPrice": 1000,
        "totalRebate": 200,
        "totalTime": 0,
    }
    envelope = {
        "msgId": "abc-123",
        "msgType": 2400,
        "content": json.dumps(inner),
    }
    seen: list[LuckyGiftEvent] = []
    tracker = LuckyPoolTelemetryTracker(on_lucky_gift=lambda ev, _room: seen.append(ev))
    ev = tracker.process_gift_dict(envelope)
    assert ev is not None
    assert ev.room_id == "37364458"
    assert ev.is_yellow
    assert ev.total_price == 1000
    assert ev.total_rebate == 200
    assert len(seen) == 1
    assert tracker.rooms["37364458"].yellow_stored_since_last_big_hit == 800

