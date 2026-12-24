# 🏛️ دليل المعمارية المتقدمة وتحسين الأداء الفائق (Advanced Architecture & Performance Guide)
> **مشروع Niko Clean — الدليل المعماري الشامل والتحليلي للارتقاء بالنظام إلى منصة أسطول برمجية متقدمة (High-Concurrency & Industrial Bot Platform)**

---

## 📌 الفهرس
1. [المقدمة والرؤية المعمارية](#1-المقدمة-والرؤية-المعمارية)
2. [تقييم ونقد تحليلي للتوصيات السابقة (`docs/recommendations.md`)](#2-تقييم-ونقد-تحليلي-للتوصيات-السابقة-docsrecommendationsmd)
3. [المعمارية الجديدة المقترحة: النواة المفصولة الموجهة بالأحداث (Event-Driven Architecture)](#3-المعمارية-الجديدة-المقترحة-النواة-المفصولة-الموجهة-بالأحداث-event-driven-architecture)
4. [تحسينات الأداء الفائق والسرعة دون الميلي ثانية (Sub-Millisecond Sniping)](#4-تحسينات-الأداء-الفائق-والسرعة-دون-الميلي-ثانية-sub-millisecond-sniping)
5. [أمان الشبكة وهندسة التخفي المتقدمة (Anti-Detection & Stealth Engineering)](#5-أمان-الشبكة-وهندسة-التخفي-المتقدمة-anti-detection--stealth-engineering)
6. [معمارية تخزين البيانات والتزامن (SQLite WAL Storage & State Management)](#6-معمارية-تخزين-البيانات-والتزامن-sqlite-wal-storage--state-management)
7. [المرونة واستعادة الأخطاء الذاتية (Self-Healing & Circuit Breakers)](#7-المرونة-واستعادة-الأخطاء-الذاتية-self-healing--circuit-breakers)
8. [تحديث لوحة التحكم والمراقبة اللحظية (Modern Dashboard & Telemetry)](#8-تحديث-لوحة-التحكم-والمراقبة-اللحظية-modern-dashboard--telemetry)
9. [خطة الانتقال المرحلية المفصلة (Step-by-Step Migration Roadmap)](#9-خطة-الانتقال-المرحلية-المفصلة-step-by-step-migration-roadmap)
10. [مصفوفة المقارنة الفنية (قبل التحسين vs. بعد التحسين)](#10-مصفوفة-المقارنة-الفنية-قبل-التحسين-vs-بعد-التحسين)

---

## 1. المقدمة والرؤية المعمارية

يمتلك مشروع **Niko Clean** نواة قوية ومختبرة ميدانياً في مجالات التشفير (AES/MD5)، محاكاة بروتوكول التطبيق، وتكتيكات الاستلام مثل (Gaussian Staggering) ومداورة الكتائب الذكية.

إلا أن التحول من "سكربتات أتمتة تشغيلية" إلى **"منصة أسطول متزامنة فائقة الأداء (Industrial-Grade High-Concurrency Platform)"** يتطلب معالجة قيود جوهرية:
- **الارتباط المتسلسل (Linear Blocking):** السكربت الحالي إما يمسح اللوبي أو ينتظر في غرفة؛ لا يمكنه مراقبة غرفتين في وقت واحد.
- **تشتت التخزين ومخاطر التسابق (Race Conditions):** الاعتماد على ملفات JSON متعددة يُعرض البيانات للتلف أثناء الكتابة المتزامنة.
- **تكلفة التشفير مع الـ Async:** تنفيذ تشفير AES-ECB داخل حلقة أحداث غير متزامنة دون عزل يُحدث تجميداً للـ Event Loop.
- **انزياح توقيت السيرفر (Server Clock Drift):** الاعتماد على ساعة الجهاز المحلي يؤدي لأخطاء استباق الفتح (`3015200`) أو فوات الفرصة.

---

## 2. تقييم ونقد تحليلي للتوصيات السابقة (`docs/recommendations.md`)

وثيقة `recommendations.md` وضعت الأساس السليم لتحديد المشاكل، لكنها تحتاج إلى تدقيق وتعميق فني لتجنب الوقوع في فخاخ معمارية خفية:

### نقاط القوة في التوصيات السابقة ✅
1. **فصل الطبقات (Layer Separation):** خطوة ممتازة لإنهاء التداخل بين `niko_coordinator.py` و `niko_client.py`.
2. **استبدال ملفات JSON بقاعدة بيانات:** ضرورة حتمية لحماية الجلسات والأرباح ومنع انهيار ملفات التكوين.
3. **نقل الإعدادات لملف خارجي (`config.yaml`):** يسهل التعديل الديناميكي دون المساس بالكود البرمجي.
4. **الانتقال للبرمجة غير المتزامنة (`asyncio`):** يقلل استهلاك الذاكرة بشكل هائل مقارنة بـ `ThreadPoolExecutor`.

### الثغرات والملاحظات الفنية الواجب تصحيحها ⚠️
| النقطة المقترحة في `recommendations.md` | الخطر الفني غير المنظور | الحل المعماري الأفضل |
| :--- | :--- | :--- |
| **الانتقال المباشر لـ `aiohttp`** | كل استدعاء API يتطلب تشفير AES-128 وتوليد MD5. في الـ Event Loop، العمليات الرياضية (CPU-Bound) تجمد الحلقة المليئة بالطلبات الشبكية، مما يسبب تذبذباً وتأخيراً في لحظة الاقتناص الحرجة. | عزل التشفير أو استخدام مكتبات معالجة سريعة (C-extensions)، واستخدام `httpx` مع HTTP/2 أو `curl_cffi` لتخطي بصمة TLS. |
| **تجاهل بصمة TLS (JA3/JA4 Fingerprint)** | التحول إلى `aiohttp` العادي يكشف البوت بسهولة بواسطة أنظمة WAF الحديثة (مثل Cloudflare أو فلاتر Niko) بسبب بصمة مكتبة بايثون في حزمة ClientHello. | استخدام `curl_cffi` لمحاكاة بصمة متصفح أندرويد الحقيقي أو مكتبة OkHttp بدقة 100%. |
| **تحميل الكسول (Lazy Loading) للحسابات** | الحسابات عبارة عن كائنات صغيرة في الذاكرة (بضعة كيلوبايتات)، لذا المشكلة الحقيقية ليست حجم الحسابات في الذاكرة بل **Connection Pooling** ومشاركة اتصالات TCP. | التركيز على **TCP Connection Pooling & HTTP Keep-Alive** وإعادة استخدام جلسات SSL بدلاً من إعادة التفاوض في كل طلب. |
| **هيكل المجلدات التقليدي (`src/api`, `src/core`)** | لا يوفر حلاً لفك الارتباط بين استكشاف الغرف (Scanning) وتنفيذ الاقتناص (Sniping). | تطبيق نمط **Producer-Consumer / Event-Driven Architecture** عبر طوابير أولوية (Priority Queues). |
| **اقتراح PostgreSQL** | مبالغة برمجية ترفع تكلفة البنية التحتية وتعقيد الإعداد في بيئات العمل الفردية أو السيرفرات الصغيرة. | **SQLite بنمط WAL (Write-Ahead Logging)**: خفيف، صفري التثبيت، ذو أداء فائق بملايين القراءات في الثانية دون قفل الكتابة. |

---

## 3. المعمارية الجديدة المقترحة: النواة المفصولة الموجهة بالأحداث (Event-Driven Architecture)

### 3.1 فصل مهام الاستكشاف (Scanner) عن الاقتناص (Sniper)
بدلاً من الدورة الخطية الحالية (مسح -> فحص -> نوم -> قفز):
- **محرك الاستكشاف (Lobby Discovery Worker):** يمسح اللوبي باستمرار في الخلفية بتردد متكيف، ويكتشف الغرف والحقائب الجديدة.
- **محرك رصد الغرف الواعدة (Room Watcher Engine):** يبقى متصلاً بالغرف ذات العدادات القريبة عبر جلسات خفيفة.
- **محرك اقتناص الأسطول (Fleet Sniping Dispatcher):** يستلم أوامر الاقتناص اللحظية ويوزع الحسابات في أجزاء من الميلي ثانية.

```mermaid
flowchart TD
    subgraph DiscoveryLayer["طبقة الاستكشاف المستمر (Scanner)"]
        LobbyScanner["Lobby Scanner Worker (Popular & Explore)"]
        RoomInspector["Concurrent Room Inspector"]
        LobbyScanner -->|قائمة الغرف المرشحة| RoomInspector
    end

    subgraph EventCore["قلب الأحداث وطابور الأولويات (Core Event Bus)"]
        PriorityQueue["Priority Event Queue (HeapQ / Asyncio PriorityQueue)"]
        StateStore[("SQLite WAL State & Session Store")]
        RoomInspector -->|BagDiscoveredEvent| PriorityQueue
    end

    subgraph DispatcherLayer["طبقة التوجيه والاقتناص (Dispatcher & Snipers)"]
        Scheduler["Adaptive Execution Scheduler"]
        SquadManager["Squad & Bot Allocator (كتائب ديناميكية)"]
        PriorityQueue --> Scheduler
        Scheduler --> SquadManager
    end

    subgraph NetworkMesh["طبقة الشبكة والتخفي (Network & Proxy Mesh)"]
        Bot1["Bot 1 (Dedicated Proxy + TLS Profile)"]
        Bot2["Bot 2 (Dedicated Proxy + TLS Profile)"]
        BotN["Bot N (Dedicated Proxy + TLS Profile)"]
        SquadManager --> Bot1
        SquadManager --> Bot2
        SquadManager --> BotN
    end

    Bot1 -.->|نتائج وأرباح| StateStore
    Bot2 -.->|نتائج وأرباح| StateStore
    BotN -.->|نتائج وأرباح| StateStore
```

### 3.2 هيكلية المشروع الحديثة (Modular Domain-Driven Layout)
```text
niko_project/
├── config/
│   ├── settings.yaml            # إعدادات النظام، التوقيت، الفواصل، والحدود
│   └── proxies.yaml             # شبكة البروكسيات المخصصة
├── src/
│   ├── domain/                  # كيانات النطاق وقواعد العمل (Entities)
│   │   ├── account.py           # نموذج الحساب والخصائص
│   │   ├── room.py              # بيانات الغرفة والحقائب
│   │   └── packet.py            # أنواع الحقائب وشروطها
│   ├── infrastructure/          # طبقة الاتصال والتقنية
│   │   ├── client/              # عميل HTTP مع تشفير ودعم TLS
│   │   │   ├── base_client.py
│   │   │   ├── crypto.py        # تشفير AES-ECB / MD5 فائق السرعة
│   │   │   └── tls_session.py   # جلسات curl_cffi / httpx مع محاكاة الأندرويد
│   │   ├── database/            # قاعدة بيانات SQLite مع نظام الهجرة
│   │   │   ├── db_manager.py
│   │   │   └── repositories.py  # استعلامات الحسابات والأرباح
│   │   └── proxies/             # نظام تدوير وفحص البروكسيات
│   │       └── rotator.py
│   ├── services/                # خدمات الأعمال
│   │   ├── scanner_service.py   # مسح اللوبي الموسع والمستمر
│   │   ├── sniper_service.py    # محرك الاقتناص الذكي وفوارق التوقيت
│   │   ├── auth_service.py      # إدارة OTP وتسجيل الدخول التلقائي
│   │   └── notification/        # تنبيهات تيليجرام وWebhooks
│   ├── api/                     # واجهة برمجية للوحة التحكم (FastAPI)
│   │   ├── main.py              # تطبيق ASGI وسيرفر WebSockets
│   │   └── routes/              # نقاط التحكم بالبوتات والحسابات
│   └── utils/                   # أدوات عامة
│       ├── clock_sync.py        # مزامنة توقيت السيرفر بالملي ثانية
│       └── logger.py            # تسجيل مهيكل (JSON / Rich Console)
├── dashboard_ui/                # واجهة ويب تفاعلية حديثة
├── tests/                       # اختبارات الوحدة والتكامل
├── run_coordinator.py           # نقطة التشغيل الرئيسية للمنسق
└── run_dashboard.py             # نقطة تشغيل واجهة الويب
```

---

## 4. تحسينات الأداء الفائق والسرعة دون الميلي ثانية (Sub-Millisecond Sniping)

### 4.1 مزامنة توقيت السيرفر (Adaptive Server Time Synchronization - $\Delta t$)
أحد أهم أسباب فشل البوتات (إما بكود `3015200` لم تبدأ بعد، أو نفاد الحقيبة قبل الضغط) هو **انزياح توقيت الجهاز المحلي عن سيرفر Niko**.

**الحل:** محرك مزامنة NTP مصغر:
1. يقرأ المحرك هيدر `Date` القادم في استجابات HTTP ويحسب وقت الرحلة ($\text{RTT}$):
   $$\Delta t = T_{\text{server}} - (T_{\text{client\_recv}} - \frac{\text{RTT}}{2})$$
2. يتم تحديث $\Delta t$ بمتوسط أسي متحرك (Exponential Moving Average - EMA).
3. عند قدوم حقيبة بـ `open_in = 10.0s`: يُطلق الطلب عند لحظة:
   $$T_{\text{trigger}} = T_{\text{target}} - \frac{\text{RTT}}{2} + \epsilon$$
   حيث $\epsilon$ هامش أمان متكيف (من 15ms إلى 40ms)، مما يضمن وصول الطلب للسيرفر في الميلي ثانية الأولى لفتح الحقيبة!

### 4.2 خط أنابيب الاتصال الفوري (Connection Warm-up & HTTP/2 Pipelining)
- **تدفئة الاتصال (TCP Warm-up):** قبل فتح الحقيبة بـ 3 ثوانٍ، يقوم البوت بإرسال طلب خفيف (Ping/Heartbeat) لضمان أن اتصال TCP ومصافحة TLS جاهزة ومفتوحة بنسبة 100% دون تأخير تفاوض جديد.
- **HTTP/2 Multiplexing:** إرسال طلبات متعددة عبر اتصال TCP واحد دون انتظار، مما يقلل زمن الاستجابة إلى أدنى حد ممكن.

### 4.3 فصل التشفير عن مسار المعالجة الشبكية (Offloaded Crypto Pipeline)
- تشفير AES وفك التشفير يُنفذان باستخدام C-level extensions في مكتبة `cryptography` وتجنب أي عمليات تحويل نصوص زائدة أو JSON serializations مكررة.
- تجهيز الـ Payload المشفر مسبقاً قبل موعد الفتح بأجزاء من الثانية، ليكون الطلب جاهزاً للإرسال بضغطة زر لحظية (Zero-Latency Dispatch).

---

## 5. أمان الشبكة وهندسة التخفي المتقدمة (Anti-Detection & Stealth Engineering)

### 5.1 تجاوز بصمة TLS (JA3/JA4 Spoofing)
سيرفرات الحماية تكشف بسهولة لغة Python عبر تسلسل الـ Ciphers والـ Extensions في الـ TLS Client Hello.
- استبدال عميل الشبكة بـ **`curl_cffi`** المضبوط على محاكاة مكتبة `OkHttp/4.9` أو `Chrome 120+ Android`.
- تطابق كامل في هيدرات HTTP (مثل `Accept-Encoding`, `Sec-Ch-Ua`, `User-Agent`) بما يتطابق تماماً مع أجهزة أندرويد حقيقية.

### 5.2 شبكة البروكسيات المتسقة (Sticky Session Proxy Mesh)
- **المبدأ الذهبي:** **بوت واحد = عنوان IP ثابت ومستقر طوال مدة الجلسة (Sticky IP).**
- توزيع البوتات الـ 14 على شبكة من بروكسيات الموبايل (4G/LTE) أو السكنية (Residential)، حيث يرتبط كل بوت ببروكسي ثابت لا يتغير إلا مع تجديد الجلسة، مما يجعل نشاط البوتات يبدو وكأنه صادر من 14 مستخدماً حقيقياً من مدن مختلفة بشبكات منفصلة.
- مراقبة تلقائية لصحة البروكسي (Proxy Health Check) وعزل أي بروكسي يتعرض لبطء أو حظر فجائي.

### 5.3 تدوير بصمات الأجهزة الواقعية (Hardware Fingerprint Matrix)
بدلاً من أرقام عشوائية، بناء مصفوفة بصمات لأجهزة أندرويد شائعة (Samsung S23, Xiaomi 13, Pixel 7) تحتوي على:
- `device_id` متسق مع طراز الشاشة والمعالج.
- `sysLanguage`, `sysCountryCode`, `simCountryCode` متطابقة جغرافياً مع IP البروكسي المخصص للبوت.

---

## 6. معمارية تخزين البيانات والتزامن (SQLite WAL Storage & State Management)

### 6.1 لماذا SQLite مع نمط WAL هو الخيار المثالي؟
- **صفر تبعات تشغيل:** لا يحتاج لتشغيل خادم مستقل كـ Postgres أو MySQL.
- **وضع WAL (Write-Ahead Logging):** يسمح بالقراءة المتزامنة لعدة خيوط أو عمليات (مثل لوحة التحكم والمنسق) دون أن تحجب القراءة عمليات الكتابة.
- **معاملات ذرية (ACID Transactions):** يستحيل فقدان أو تلف بيانات الحسابات والجلسات حتى لو انقطع التيار الكهربائي فجأة.

### 6.2 مخطط قاعدة البيانات المقترح (Database Schema)

```sql
-- جدول الحسابات الرئيسي
CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT UNIQUE NOT NULL,
    phone TEXT,
    uid TEXT,
    user_id TEXT,
    app_id TEXT,
    token TEXT,
    device_id TEXT,
    proxy_url TEXT,
    is_active INTEGER DEFAULT 1,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- جدول جلسات الغرف الحالية
CREATE TABLE IF NOT EXISTS sessions (
    bot_name TEXT PRIMARY KEY,
    current_room_id TEXT,
    current_room_title TEXT,
    last_action TEXT,
    last_seen TIMESTAMP,
    FOREIGN KEY(bot_name) REFERENCES accounts(name) ON DELETE CASCADE
);

-- جدول سجلات الاستلام وتاريخ الأرباح
CREATE TABLE IF NOT EXISTS claim_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    packet_id TEXT NOT NULL,
    room_id TEXT NOT NULL,
    room_title TEXT,
    bot_name TEXT NOT NULL,
    amount INTEGER NOT NULL,
    condition_type INTEGER,
    is_double INTEGER DEFAULT 0,
    is_rain INTEGER DEFAULT 0,
    claimed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

-- جدول الذاكرة الدائمة (حظر الشات والمتابعات السابقة)
CREATE TABLE IF NOT EXISTS room_blacklist (
    room_id TEXT PRIMARY KEY,
    reason TEXT NOT NULL,
    added_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE IF NOT EXISTS anchor_follows (
    bot_name TEXT NOT NULL,
    anchor_key TEXT NOT NULL,
    followed_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(bot_name, anchor_key)
);
```

---

## 7. المرونة واستعادة الأخطاء الذاتية (Self-Healing & Circuit Breakers)

### 7.1 نمط قاطع الدائرة (Circuit Breaker Pattern)
لمنع إرسال مئات الطلبات عند حدوث خلل في خوادم Niko أو قطع الاتصال:
```
[حالة طبيعية Closed] ──(5 أخطاء متتالية 10054)──> [قاطع مفتوح Open: تجميد 60 ثانية]
         ▲                                                     │
         │                                                     ▼
 [استقرار ونجاح] <──(محاولة استكشافية ناجحة)── [نصف مفتوح Half-Open]
```

### 7.2 التجديد التلقائي للتوكن (Auto Token Recovery)
عند استلام كود انتهاء صلاحية التوكن (`3001` أو ما شابه):
1. عزل الحساب فوراً وإيقافه مؤقتاً في طابور الاقتناص.
2. تشغيل خدمة استعادة الحساب تلقائياً (إما عبر مسار تسجيل الزائر السريع Guest Login أو تنبيه تيليجرام لطلب OTP).
3. استئناف تشغيل البوت بسلاسة دون الحاجة لإعادة تشغيل المنسق بالكامل.

---

## 8. تحديث لوحة التحكم والمراقبة اللحظية (Modern Dashboard & Telemetry)

### 8.1 استبدال Flask بـ FastAPI + WebSockets
- **التخلص التام من استدعاءات `subprocess.Popen` وأنابيب الأوامر المعرضة للتجميد.**
- تشغيل المنسق كخدمة داخلية مدارة برمجياً بواسطة الـ Async Task Manager.
- بث مباشر لبيانات الغرف المكتشفة، الأرباح، وسجلات البوتات لحظة بلحظة عبر WebSockets دون الحاجة لعمل Polling دوري من المتصفح.

### 8.2 نظام القياس عن بعد (Telemetry & Metrics)
توفير نقطة نهاية `/metrics` متوافقة مع Prometheus لرصد:
- معدل نجاح الاقتناص في الزمن الحقيقي (Success Claim Rate %).
- زمن استجابة الـ API لكل بروكسي ومزود خدمة (HTTP Latency P95 / P99).
- صافي الأرباح بالساعة لكل حساب ولكامل الأسطول.

---

## 9. خطة الانتقال المرحلية المفصلة (Step-by-Step Migration Roadmap)

لضمان انتقال سلس **دون توقف العمليات الحالية (Zero-Downtime Migration)**، تُقسم الخطة إلى 5 مراحل متتالية:

```mermaid
flowchart LR
    P1["المرحلة 1: التأسيس وقاعدة البيانات (أسبوع 1)"]
    P2["المرحلة 2: محرك الاتصال والبروكسيات (أسبوع 2)"]
    P3["المرحلة 3: المنسق الموجه بالأحداث (أسبوع 3)"]
    P4["المرحلة 4: لوحة التحكم المحدثة (أسبوع 4)"]
    P5["المرحلة 5: اختبارات الضغط والأتمتة (أسبوع 5)"]

    P1 --> P2 --> P3 --> P4 --> P5
```

### 🔹 المرحلة 1: التأسيس، الإعدادات، وقاعدة البيانات (الأسبوع الأول)
* [ ] إنشاء ملف الإعدادات المركزي `config/settings.yaml` لنقل كافة الثوابت من الأكواد.
* [ ] بناء طبقة التخزين `SQLite WAL` وتصدير ونقل البيانات من `accounts.json` و `sessions/*.json` إليها بنجاح.
* [ ] توحيد نظام الـ Logging باستخدام صيغة مهيكلة (Structured JSON Logging).
* [ ] بناء وحدة مزامنة التوقيت `clock_sync.py` لحساب انزياح توقيت السيرفر ($\Delta t$).

### 🔹 المرحلة 2: محرك الاتصال غير المتزامن وحماية الشبكة (الأسبوع الثاني)
* [ ] تطوير العميل غير المتزامن `AsyncNikoClient` باستخدام `curl_cffi` / `httpx`.
* [ ] عزل طبقة التشفير لضمان عدم حجب حلقة الأحداث (Async Event Loop).
* [ ] دمج مصفوفة البروكسيات الثابتة (Sticky Proxies) لكل حساب وتطبيق فحص الصحة الدوري.
* [ ] محاكاة بصمة أندرويد الحقيقية وتوليد بصمات أجهزة فريدة لكل بوت.

### 🔹 المرحلة 3: المنسق الموجه بالأحداث وفصل المهام (الأسبوع الثالث)
* [ ] فصل محرك مسح اللوبي (Lobby Scanner) ليعمل في حلقة مستقلة مستمرة.
* [ ] إنشاء طابور الأولويات الموزع (Async Priority Queue).
* [ ] إعادة كتابة منطق الاقتناص (Sniper Dispatcher) للاستفادة من مزامنة الميلي ثانية وتدفئة اتصالات TCP.
* [ ] دعم العمل المتوازي للأسطول: إمكانية اقتناص غرفتين نشطتين في نفس اللحظة عبر كتيبتين مستقلتين.

### 🔹 المرحلة 4: لوحة التحكم العصرية (FastAPI + WebSockets) (الأسبوع الرابع)
* [ ] بناء تطبيق FastAPI خلفي يوفر واجهات RESTful سريعة.
* [ ] إنشاء قنوات WebSocket لبث سجلات التشغيل الحية والأرصدة دون إعادة تحميل الصفحة.
* [ ] تحديث واجهة الويب لتدعم التحكم الديناميكي بإعدادات المنسق وتشغيل/إيقاف البوتات فردياً وجماعياً.
* [ ] تفعيل نظام التنبيهات الفورية عبر بوت تيليجرام (أرباح كبرى، استراحة، تنبيهات حظر أو أخطاء).

### 🔹 المرحلة 5: الاختبارات الموسعة وضبط الأداء والتشغيل الآلي (الأسبوع الخامس)
* [ ] اختبارات محاكاة محلية (Dry-Run Test Suite) لفحص الاستجابة دون استهلاك رصيد أو المخاطرة بحسابات حقيقية.
* [ ] اختبارات الإجهاد (Stress Testing) للتأكد من قدرة النظام على إدارة 30+ بوتاً متزامناً بأقل من 1% من استهلاك المعالج.
* [ ] كتابة ملفات التثبيت السريع وحزم Docker / Systemd للتشغيل كخدمة خلفية مستقرة 24/7.

---

## 10. مصفوفة المقارنة الفنية (قبل التحسين vs. بعد التحسين)

| المعيار | النظام الحالي (Current State) | النظام المستهدف بعد المعمارية الجديدة |
| :--- | :--- | :--- |
| **نمط المعالجة والتزامن** | خيوط متزامنة (`ThreadPoolExecutor`) مع أقفال وحجب للـ I/O | معالجة غير متزامنة فائقة السرعة (`asyncio`) بنواة أحداث موجهة |
| **دقة توقيت الاقتناص** | ساعة الجهاز المحلي + تأخير عشوائي تقريبي (0.35s) | مزامنة دقيقة مع توقيت السيرفر بالملي ثانية ($\Delta t$) مع تدفئة TCP |
| **تعدد الغرف في نفس الوقت** | غير ممكن (الأسطول بأكمله محبوس في غرفة واحدة) | ممكن بالكامل (توزيع مرن للكتائب لاقتناص غرف متعددة في آن واحد) |
| **تخزين الحالة والجلسات** | ملفات JSON متعددة معرضة لتعارض الكتابة وتلف الملفات | قاعدة بيانات SQLite بنمط WAL ومعاملات ذرية آمنة 100% |
| **التخفي وبصمة الشبكة** | بصمة Python Requests واضحة + اشتراك الحسابات في IP واحد | محاكاة أندرويد حقيقية عبر `curl_cffi` + بروكسي مخصص لكل بوت |
| **التكيف مع انقطاع الشبكة** | توقف البوتات مؤقتاً بتسجيل خطأ في الطرفية | قاطع دائرة ذكي (Circuit Breaker) + إعادة المحاولة بانتظام تكيفي |
| **لوحة التحكم والتواصل** | Flask مع تشغيل عمليات فرعية عبر `Popen` وأنابيب نصوص | FastAPI خفيف وسريع مع WebSockets للبث الحي المباشر |
| **استهلاك موارد النظام** | استهلاك متصاعد للذاكرة والمعالج مع زيادة عدد البوتات | استهلاك منخفض وثابت للذاكرة (أقل من 150MB للأسطول بالكامل) |

---

## 💡 الخلاصة التنفيذية

الانتقال إلى هذه المعمارية المتقدمة ينقل المشروع من مجرد أداة تجريبية إلى **منظومة اقتناص مؤتمتة عالية الكفاءة والحصانة**، تحقق أعلى عائد ممكن من الكوينز مع تخفيض استهلاك الموارد إلى حده الأدنى والقضاء تماماً على أخطاء التسابق وفقدان الاتصال.
