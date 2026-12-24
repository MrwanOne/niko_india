# ⚡ المرجع الشامل لبروتوكول السوكت والأحداث اللحظية (Socket.IO & Realtime Events)
## Niko Party Realtime Binary Socket Protocol & Event Dispatcher Specification

> **الموقع:** `niko_clean/docs/socket_and_realtime_events_reference.md`  
> **الإصدار:** 2.0  
> **المصدر البرمجي:** مستخرج ومفحوص من كلاسات `com.socket.cn.*` و `com.niko.socket.NikoSocketReceiver` في كود التطبيق المفكك.

---

## 📌 الفهرس
1. [نظرة عامة وهندسة الاتصال الثنائي (Binary TCP Socket)](#1-نظرة-عامة-وهندسة-الاتصال-الثنائي)
2. [ثوابت الحزمة الثنائية وتشفير TEA (Binary Protocol Header & TEA Crypto)](#2-ثوابت-الحزمة-الثنائية-وتشفير-tea)
3. [دورة حياة الاتصال والمصافحة (Handshake & Heartbeat Lifecycle)](#3-دورة-حياة-الاتصال-والمصافحة)
4. [فهرس أكواد رسائل وأحداث الغرف الصوتية (Room Socket Event Codes)](#4-فهرس-أكواد-رسائل-وأحداث-الغرف-الصوتية)
5. [أحداث حقائب الحظ وأمطار الكوينز (Lucky Bags & Coin Rain Events)](#5-أحداث-حقائب-الحظ-وأمطار-الكوينز)
6. [نظام شات RongCloud IM الخارجي](#6-نظام-شات-rongcloud-im-الخارجي)
7. [كيفية اعتراض ومحاكاة الأحداث في بوتات Python](#7-كيفية-اعتراض-ومحاكاة-الأحداث-في-بوتات-python)

---

## 1. نظرة عامة وهندسة الاتصال الثنائي

يعتمد تطبيق **Niko Party** على نظامين متوازيين للاتصال اللحظي:
1. **بروتوكول ثنائي خاص (Custom Binary TCP/WSS):**
   - الرابط: `wss://s.nikomeet.com` أو اتصال TCP مباشر عبر المنفذ المعين.
   - المسؤول في الكود: كلاس [`com.socket.cn.LavSocket`](com.niko.party/decompiled/sources/com/socket/cn/LavSocket.java) وكلاس [`NikoSocketReceiver`](com.niko.party/decompiled/sources/com/niko/socket/NikoSocketReceiver.java).
   - الاستخدام: بث أحداث الغرف الصوتية، المقاعد، الهدايا، نزول الصناديق، وأمطار الكوينز.
2. **منظومة RongCloud IM (للمحادثات الفردية P2P):**
   - المعرّف: `AppKey = "8brlm7uf8yil3"`.
   - الاستخدام: الشات الخاص المباشر بين المستخدمين.

---

## 2. ثوابت الحزمة الثنائية وتشفير TEA

المصدر: كلاس [`com.socket.cn.ConstantsKt`](com.niko.party/decompiled/sources/com/socket/cn/ConstantsKt.java#L4-L20):

```java
public final class ConstantsKt {
    public static final int CODE_SUCCESS = 0;
    public static final int HEADER_BIT_CODE_AUTH = 1;                 // طلب المصادقة
    public static final int HEADER_BIT_CODE_AUTH_RESPONSE = 32769;    // رد المصادقة (0x8001)
    public static final int HEADER_BIT_CODE_PLUSE = 2;                // نبض القلب Pulse/Heartbeat
    public static final int HEADER_BIT_CODE_PLUSE_RESPONSE = 32770;   // رد نبض القلب (0x8002)
    public static final int HEADER_BIT_CODE_ORIENTATION = 5;          // توجيه المسار
    public static final int HEADER_BIT_CODE_ORIENTATION_RESPONSE = 32773;
    public static final int HEADER_BIT_CODE_PUSH_FROM_SERVER = 2457;  // أحداث البث من السيرفر (0x0999)
    public static final int HEADER_BIT_CODE_PUSH_RESPONSE = 35225;    // تأكيد استلام البث (0x8999)
    public static final int HEADER_BIT_START = 204;                   // بايت بداية الحزمة 0xCC
    public static final int HEADER_BIT_VERSION = 1;                   // إصدار البروتوكول
    public static final int HEADER_LENGTH = 15;                       // طول الترويسة الثابتة (15 بايت)
    public static final int TAIL_LENGTH = 2;                          // طول ذيل الحزمة (CRC16 = 2 بايت)
    public static final String TEA_KEY = "FB0E689B7A91AF66";          // مفتاح تشفير TEA الثابت
}
```

### بنية حزمة السوكت (Packet Binary Layout):
```
┌──────────────┬──────────────┬──────────────┬──────────────┬──────────────────┬──────────────┐
│ Start Byte   │ Version      │ Total Length │ OpCode       │ Encrypted Body   │ CRC16 Tail   │
│ 1 byte (0xCC)│ 1 byte (0x01)│ 4 bytes (int)│ 2 bytes (int)│ (Length-17 bytes)│ 2 bytes      │
└──────────────┴──────────────┴──────────────┴──────────────┴──────────────────┴──────────────┘
```

---

## 3. دورة حياة الاتصال والمصافحة

1. **المصافحة والمصادقة (Auth Handshake - OpCode 1):**
   - يرسل العميل حزمة `AuthMessage` تحتوي على `token`, `userId`, `appId`, `deviceId`.
   - يستجيب الخادم بـ `AuthResMessage` (OpCode 32769).
2. **نبض القلب الدوري (Pulse / Heartbeat - OpCode 2):**
   - يرسل العميل حزمة `PluseMessage` كل 15 إلى 30 ثانية لمنع انقطاع الاتصال (Keep-Alive).
   - يستجيب الخادم بـ `PluseResMessage` (OpCode 32770).
3. **استقبال البث اللحظي (Push Message - OpCode 2457):**
   - يدفع السيرفر حزم JSON مشفرة بـ TEA؛ يتم فك التشفير واستخراج كود الرسالة الداخلي `msgType`.

---

## 4. فهرس أكواد رسائل وأحداث الغرف الصوتية

تم استخراج هذه الأكواد والكلاسات بدقة من الدالة `roomSocketReceiver()` في [`NikoSocketReceiver.java:588-750`](com.niko.party/decompiled/sources/com/niko/socket/NikoSocketReceiver.java#L588-L750):

| كود الحدث (`msgType`) | اسم الكلاس في جافا | وصف الحدث |
|---|---|---|
| `2201` | `EnterRoomMsg` | إشعار دخول مستخدم جديد إلى الغرفة الصوتية |
| `2301` | `RoomOnlineUserChangeMsg` | تحديث عدد المتواجدين الفعلي في الغرفة |
| `2302` | `RoomSeatMsgInfo` | **تحديث حالة مقاعد المايك** (صعود/نزول/حجز المقاعد 1-8) |
| `2304` | `RoomLiveChatMessage` | رسالة شات مباشر داخل الغرفة |
| `2307` | `RoomGuideFlowMsg` | إرشادات ورسائل تدفق الغرفة الترحيبية |
| `2308` | `SendGiftGuideMsg` | تلميحات توجيه إرسال الهدايا للمستخدمين |
| `2310` | `RoomAnnouncementMsg` | تحديث إعلان الغرفة الرسمي |
| `2311` | `RoomUserIdentityChange` | تعديل رتبة وصلاحية المستخدم (أدمن، مالك، عضو عادي) |
| `2313` | `RoomThemeMsg` | تغيير ثيم وخلفية الغرفة الصوتية |
| `2314` | `RoomCalStateMessage` | حالة جولة الحسابات والنقاط في الغرفة |
| `2315` | `RoomCalPointsMessage` | تحديث نقاط المضيف والمايكات |
| `2326` | `RoomCleanMsg` | أمر تنظيف شات الغرفة ومسح الرسائل القديمة |
| `2327` | `RoomSeatModeMsg` | تغيير وضع الصعود للمايك (صعود حر أو بطلب موافقة) |
| `2329` | `RoomSeatApplyMsg` | طلب مستخدم الصعود إلى مقعد مايك معين |
| `2338` | `RoomPublicMsg` | رسالة عامة من النظام في شات الغرفة |
| `2400` | `SocketLiveSendGift` | **حدث إرسال هدية وبثها** لجميع المتواجدين مع تفاصيل الهدية والكمية |
| `2415` | `SocketRewardComboBean` | أحداث مضاعفة الهدايا والكومبو المتتالي |
| `103041035` | `RoomFollowMsg` | إشعار قيام مستخدم بمتابعة مضيف الغرفة |
| `2321..2324` | `RoomPkInfo` / `RoomPkInviteMsg` | أحداث تحديات الـ PK والتنافس بين الغرف |
| `103041011` | `RoomPkStartMsg` | بدء العد التنازلي لجولة الـ PK |

---

## 5. أحداث حقائب الحظ وأمطار الكوينز

هذه هي الأحداث الأكثر حساسية وأهمية لمشروع البوتات واقتناص العملات:

| كود الحدث | اسم الكلاس | الوصف والأثر التشغيلي |
|---|---|---|
| `3015027` | `RoomPocketAddMsg` | **إطلاق حقيبة حظ جديدة في الغرفة:** يحتوي على معرّف الحقيبة `redPacketId` ووقت بدء العد التنازلي وقيمة الجائزة بالذهب. |
| `3015024` | `RoomPocketStartMsg` | **بدء العد التنازلي النهائي:** تنبيه للعميل ببدء الثواني الأخيرة قبل إتاحة الفتح. |
| `3015025` | `RoomPocketEndMsg` | **انتهاء الحقيبة:** تم سحب كامل محتويات الحقيبة أو انتهاء مهلتها. |
| `3015028` | `RoomPocketPublicMsg` | **إعلان الفائزين:** إرسال ملخص بالعملات التي ربحها كل مستخدم في الشات. |
| `3015039` | `RoomPocketRainResultMsg` | **نتائج أمطار الكوينز (Coin Rain Result):** يحتوي على معرف دفعة المطر وكمية العملات المسحوبة. |

---

## 6. نظام شات RongCloud IM الخارجي

تعتمد المحادثات الفردية الخاصة (P2P Private Chat) على منصة **RongCloud**:
- **مفتاح المنصة:** `appKey = "8brlm7uf8yil3"`.
- **آلية الربط:**
  1. يستدعي العميل دالة `api/chat/im_token` لجلب التوكن الخاص بالحساب من خادم Niko.
  2. يقوم المتصفح أو التطبيق بالاتصال بمكتبة `RongIMLib.init({appkey: "8brlm7uf8yil3"})`.
  3. استدعاء `RongIMLib.connect(imToken)`.
  4. استقبال الرسائل اللحظية عبر الحدث `RongIMLib.Events.MESSAGES`.

---

## 7. كيفية اعتراض ومحاكاة الأحداث في بوتات Python

في بيئة البوتات عالية الأداء (`niko_clean/`):
- في Phase 3، يعتمد محرك `ScannerService` على الاستعلام السريع عبر الـ HTTP Polling بمزامنة ميكروثانية (`timing.py`)، مع إمكانية ربط مقبس WSS ثنائي لفك تشفير حزم TEA عبر مفتاح `FB0E689B7A91AF66` للاستماع المباشر دون الحاجة لطلب السيرفر دورياً.
- هذا يتيح اكتشاف نزول حقائب الحظ فور وصول الحزمة `3015027` في أقل من **5 ميلي ثانية**.
