# التوثيق المعماري الشامل لكود بايثون والخدمات والأنظمة الفرعية (Niko Party Clean Architecture)

> **المصادقة والتحقق الفني:** تم إعداد هذا التوثيق بناءً على الفحص المصدري المباشر وقراءة الشيفرات البرمجية وفحص التواقيع الحسابية ومطابقة مسارات التنفيذ الفعلية في مستودع `niko_clean`. جميع الملفات والفئات والتوابع وأرقام الأسطر المذكورة هنا موثقة ومطابقة 100% للواقع البرمجي.

---

## فهرس المحتويات
1. [نظرة عامة على المعمارية ونموذج الطبقات (Architectural Overview & Layering)](#1-نظرة-عامة-على-المعمارية-ونموذج-الطبقات-architectural-overview--layering)
2. [طبقة العميل والشبكة: العميل المتزامن وغير المتزامن (Client Layer: Sync & Async)](#2-طبقة-العميل-والشبكة-العميل-المتزامن-وغير-المتزامن-client-layer-sync--async)
   - [2.1 العميل المتزامن الأصلي (`niko_client.py`)](#21-العميل-المتزامن-الأصلي-niko_clientpy)
   - [2.2 العميل غير المتزامن المتقدم (`src/infrastructure/client/base_client.py`)](#22-العميل-غير-المتزامن-المتقدم-srcinfrastructureclientbase_clientpy)
   - [2.3 محاكاة البصمة الشبكية لنظام أندرويد (`src/infrastructure/client/tls_session.py`)](#23-محاكاة-البصمة-الشبكية-لنظام-أندرويد-srcinfrastructureclienttls_sessionpy)
   - [2.4 إدارة الوكلاء وعزل عناوين IP الثابتة (`src/infrastructure/proxies/rotator.py`)](#24-إدارة-الوكلاء-وعزل-عناوين-ip-الثابتة-srcinfrastructureproxiesrotatorpy)
   - [2.5 ربط بصمة الجهاز الثابتة (`src/infrastructure/client/fingerprint.py`)](#25-ربط-بصمة-الجهاز-الثابتة-srcinfrastructureclientfingerprintpy)
   - [2.6 استمرارية الجلسات في SQLite (`src/infrastructure/client/session_store.py`)](#26-استمرارية-الجلسات-في-sqlite-srcinfrastructureclientsession_storepy)
   - [2.7 مدير تدفئة اتصالات الشبكة (`src/infrastructure/client/tcp_warmup.py`)](#27-مدير-تدفئة-اتصالات-الشبكة-srcinfrastructureclienttcp_warmuppy)
3. [طبقة النطاق وإدارة الكيانات (Domain Layer)](#3-طبقة-النطاق-وإدارة-الكيانات-domain-layer)
   - [3.1 مجمع وإدارة دورة حياة الحسابات (`src/domain/account_pool.py`)](#31-مجمع-وإدارة-دورة-حياة-الحسابات-srcdomainaccount_poolpy)
   - [3.2 نماذج الغرف والحقائب المحظوظة (`src/domain/room.py`)](#32-نماذج-الغرف-والحقائب-المحظوظة-srcdomainroompy)
4. [المحرك التنفيذي وخدمات الجيل الثالث (Engine & Services: Phase 3 Core)](#4-المحرك-التنفيذي-وخدمات-الجيل-الثالث-engine--services-phase-3-core)
   - [4.1 خدمة المسح المستمر للوبي (`src/services/scanner_service.py` - Producer)](#41-خدمة-المسح-المستمر-للوبي-srcservicesscanner_servicepy---producer)
   - [4.2 خدمة الاقتناص الذكي والكتائب المتزامنة (`src/services/sniper_service.py` - Consumer)](#42-خدمة-الاقتناص-الذكي-والكتائب-المتزامنة-srcservicessniper_servicepy---consumer)
   - [4.3 مزامنة التوقيت الدقيقة بالمللي ثانية (`src/utils/timing.py`)](#43-مزامنة-التوقيت-الدقيقة-بالمللي-ثانية-srcutilstimingpy)
   - [4.4 المنسق الرئيسي الموجه بالأحداث (`src/services/coordinator_v4.py` & `run_coordinator_v4.py`)](#44-المنسق-الرئيسي-الموجه-بالأحداث-srcservicescoordinator_v4py--run_coordinator_v4py)
   - [4.5 مراقبة صحة التوكنات والاسترداد الذاتي (`tests/test_token_recovery.py`)](#45-مراقبة-صحة-التوكنات-والاسترداد-الذاتي-teststest_token_recoverypy)
5. [لوحة التحكم ونظام الهواتف الافتراضية (Web Dashboard & Phone Panel System)](#5-لوحة-التحكم-ونظام-الهواتف-الافتراضية-web-dashboard--phone-panel-system)
   - [5.1 بنية خادم الويب والواجهات البرمجية (`src/api/main.py`)](#51-بنية-خادم-الويب-والواجهات-البرمجية-srcapimainpy)
   - [5.2 بنية الواجهة الأمامية المعيارية (`static/js/`, `static/css/`)](#52-بنية-الواجهة-الأمامية-المعيارية-staticjs-staticcss)
   - [5.3 محاكي لوحات الهواتف المستقلة (`static/js/phone-panel.js`)](#53-محاكي-لوحات-الهواتف-المستقلة-staticjsphone-paneljs)
   - [5.4 آلة حالة الغرفة والإفصاح التدريجي (Progressive Disclosure)](#54-آلة-حالة-الغرفة-والإفصاح-التدريجي-progressive-disclosure)
6. [طبقة قاعدة البيانات ونمط المستودع (Database Layer & Repository Pattern)](#6-طبقة-قاعدة-البيانات-ونمط-المستودع-database-layer--repository-pattern)
   - [6.1 مدير الاتصال ونمط SQLite WAL (`src/infrastructure/database/db_manager.py`)](#61-مدير-الاتصال-ونمط-sqlite-wal-srcinfrastructuredatabasedb_managerpy)
   - [6.2 المستودعات وعزل الاستعلامات (`src/infrastructure/database/repositories.py`)](#62-المستودعات-وعزل-الاستعلامات-srcinfrastructuredatabaserepositoriespy)
7. [هيكل الإعدادات ونظام التكوين الموحد (`config/settings.yaml` & `config/settings.py`)](#7-هيكل-الإعدادات-ونظام-التكوين-الموحد-configsettingsyaml--configsettingspy)

---

## 1. نظرة عامة على المعمارية ونموذج الطبقات (Architectural Overview & Layering)

يعتمد مشروع `niko_clean` معمارية برمجية صارمة ومستوحاة من مبادئ **المعمارية النظيفة (Clean Architecture / Hexagonal Architecture)**، تهدف إلى فصل قواعد العمل الأساسية (Business Rules) عن التفاصيل التقنية الخاصة بالشبكات، وقواعد البيانات، وواجهات المستخدم.

```mermaid
flowchart TD
    subgraph UI_CLI ["1. طبقة الواجهة والتنفيذ (UI / CLI)"]
        DASH["لوحة التحكم FastAPI\n(src/api/main.py + run_dashboard.py)"]
        CLI_V4["المنسق الموجه بالأحداث\n(run_coordinator_v4.py)"]
        CLI_TOOLS["أدوات CLI المساعدة\n(niko_lucky_bag.py, niko_chat.py)"]
    end

    subgraph SERVICES ["2. طبقة المحركات والخدمات (Services Layer)"]
        COORD["CoordinatorV4\n(src/services/coordinator_v4.py)"]
        SCANNER["ScannerService (Producer)\n(src/services/scanner_service.py)"]
        SNIPER["SniperService (Consumer)\n(src/services/sniper_service.py)"]
        QUEUE[("asyncio.PriorityQueue\n[RoomCandidate]")]
    end

    subgraph DOMAIN ["3. طبقة النطاق وقواعد العمل (Domain Layer)"]
        POOL["AccountPool\n(src/domain/account_pool.py)"]
        ROOM_MODELS["Packet & RoomCandidate\n(src/domain/room.py)"]
    end

    subgraph INFRASTRUCTURE ["4. طبقة البنية التحتية والشبكة (Infrastructure / Client)"]
        ASYNC_CLIENT["AsyncNikoClient\n(src/infrastructure/client/base_client.py)"]
        TLS["TLSSessionFactory (JA3/JA4)\n(src/infrastructure/client/tls_session.py)"]
        PROXY["ProxyManager (Sticky IP)\n(src/infrastructure/proxies/rotator.py)"]
        FP["FingerprintManager\n(src/infrastructure/client/fingerprint.py)"]
        SESS_STORE["SessionStore\n(src/infrastructure/client/session_store.py)"]
        WARMUP["TCPWarmupManager\n(src/infrastructure/client/tcp_warmup.py)"]
        CRYPTO["عزل التشفير (to_thread)\n(src/infrastructure/client/crypto.py)"]
    end

    subgraph DATABASE ["5. طبقة قاعدة البيانات (Persistence / Database)"]
        DB_MGR["DatabaseManager (SQLite WAL)\n(src/infrastructure/database/db_manager.py)"]
        REPOS["Repositories (Account, Session, Earnings, ClosedRooms)\n(src/infrastructure/database/repositories.py)"]
    end

    subgraph UTILS ["6. الأدوات المساعدة والمشتركة (Cross-Cutting Utils)"]
        LOGGER["Structured JSON Logger\n(src/utils/logger.py)"]
        CIRCUIT["CircuitBreaker\n(src/utils/circuit_breaker.py)"]
        CLOCK["ClockSync\n(src/utils/clock_sync.py)"]
        TIMER["PrecisionTimer\n(src/utils/timing.py)"]
    end

    %% Flow Connections
    UI_CLI --> SERVICES
    UI_CLI --> DOMAIN
    SERVICES --> DOMAIN
    SERVICES --> INFRASTRUCTURE
    SERVICES --> UTILS
    DOMAIN --> INFRASTRUCTURE
    INFRASTRUCTURE --> DATABASE
    INFRASTRUCTURE --> UTILS
    DATABASE --> UTILS
```

### مقارنة نماذج التزامن (Concurrency Models)
يحتوي النظام على نموذجين متوازيين من بيئات التنفيذ:
1. **النموذج المتزامن التقليدي (Sync Concurrency)**:
   - ما زال متاحاً في `niko_client.py` لأدوات CLI المتزامنة.
   - لم يعد محرك المنسق أو خادم اللوحة؛ `niko_coordinator.py` و`dashboard.py` غلافا توافق فقط.
   - يعتمد على مكتبة `requests` ومجمعات الخيوط `concurrent.futures.ThreadPoolExecutor`.
   - **العيوب**: استهلاك مرتفع للذاكرة، كلفة تبديل السياق (Context Switching)، وتجميد مسار التنفيذ عند إرسال طلبات مكثفة لعشرات البوتات.
2. **النموذج غير المتزامن الموجه بالأحداث (Async Event-Driven Architecture)**:
   - تم بناؤه بالكامل في المرحلة الثالثة (`src/services/` و `src/infrastructure/client/`).
   - يعتمد على `asyncio` بالكامل بالاقتران مع `curl_cffi` (أو محاكاة الخيوط المخصصة `requests-in-thread` عند غياب الحزمة).
   - **الميزة الاستثنائية**: تشغيل أسطول كامل من البوتات (14+ بوتاً) عبر حلقة أحداث واحدة (Single Event Loop)، مع عزل عمليات التشفير الثقيلة (CPU-bound) في مسارات خيطية مستقلة عبر `asyncio.to_thread` لضمان عدم إعاقة توقيت الميكروثانية.

---

## 2. طبقة العميل والشبكة: العميل المتزامن وغير المتزامن (Client Layer: Sync & Async)

### 2.1 العميل المتزامن الأصلي (`niko_client.py`)
الملف المركزي التقليدي في جذر المشروع [niko_client.py](com.niko.party/niko_clean/niko_client.py).

#### الفئات والتوابع الأساسية:
- **`class NikoResponse`** (الأسطر 137–178):
  - غلاف موحد لفك وتحليل كائن `NikoApiResult` الوارد من الخادم.
  - الحقول: `code: int`, `success: bool`, `message: str`, `data: Any`, `items: list`, `total: int`.
  - التابع `ok() -> bool`: يعيد `True` فقط إذا كان `success == True` و `code == 200`.
- **`class NikoClient`** (الأسطر 180–1290):
  - يمثل اتصال حساب واحد.
  - التهيئة `__init__(name: str, cfg: dict, base_url: str = API_BASE_URL)`:
    - تحميل الاعتمادات `user_id`, `uid`, `token`, `app_id`.
    - تهيئة `requests.Session` وتثبيت `HTTPAdapter` مع استراتيجية إعادة المحاولة `urllib3.util.Retry` (الأسطر 222–235) بحسب إعدادات `api.pool_connections` و `api.pool_maxsize` (25 اتصال لكل مجمع).
- **بناء الحمولة والتشفير والتوقيع**:
  - `_build_payload(module: str, app_id: str, method: str, extra: dict) -> tuple[str, str, dict]` (الأسطر 237–302):
    1. تجميع القواميس الثلاثية: `baseParams` (بيانات الجهاز واللغة والبلد)، `business` (معرفات المنتج ومحتوى الطلب الإضافي)، و `userAuth` (المعرف والتوكن).
    2. التشفير عبر `_aes_encrypt(BODY_SECRET, payload_str)` باستخدام خوارزمية **AES-128-ECB** مع حشو **PKCS7** (الأسطر 84–93).
    3. حساب التوقيع عبر `_sign(method, module, timestamp, encrypted_body)` (الأسطر 106–120):
       $$\text{Signature} = \text{MD5}\Big(\text{content}\{body\} + \text{method}\{method\} + \text{module}\{\text{enc\_module}\} + \text{rpcType}\{rpc\} + \text{timestamp}\{ts\} + \{header\_app\_key\}\Big).\text{upper}()$$
    4. بناء ترويسات HTTP المشفرة (`module`, `method`, `appId` مشفرة جميعها باستخدام `PUBLIC_KEY`).
- **تنفيذ الطلب والحماية**:
  - `call(module, app_id, method, params=None, timeout=8.0) -> NikoResponse` (الأسطر 304–398):
    - محمي بقاطع الدائرة العام `default_breaker` (من `src/utils/circuit_breaker.py`).
    - التقاط ترويسة `Date` وتمريرها فوراً إلى `_update_clock_sync(resp)` لحساب انزياح الساعة ($\Delta t$).
    - فك التشفير عبر `_aes_decrypt(BODY_SECRET, raw_text)` مع الرجوع الاحتياطي لـ JSON المباشر عند استلام استجابات الخطأ غير المشفرة.

---

### 2.2 العميل غير المتزامن المتقدم (`src/infrastructure/client/base_client.py`)
يمثل قلب معمارية Phase 2 & 3 في [base_client.py](com.niko.party/niko_clean/src/infrastructure/client/base_client.py).

#### هندسة عزل التشفير (Crypto Thread Isolation - P2-2):
تعتبر عمليات التشفير وفك التشفير ووسم التوقيع (AES-128 / MD5) عمليات تستهلك المعالج (CPU-bound). في البيئات غير المتزامنة، تشغيل هذه الدوال مباشرة على حلقة الأحداث يتسبب في تجميد مؤقت (Lag) يُفقد السنايبر ميزته الزمنية.
لذلك تم فصلها في دوال مستقلة تُنفذ خارج مسار الأحداث عبر `asyncio.to_thread`:
```python
# الأسطر 448-452 في base_client.py
encrypted_body, _ts, headers = await asyncio.to_thread(
    _build_payload_sync, self, module, app_id, method, extra
)
...
# الأسطر 474-477 في base_client.py
parsed = await asyncio.to_thread(_decrypt_response_sync, raw_text)
```

#### بنية `AsyncNikoClient`:
- **التهيئة (`__init__`)** (الأسطر 249–333):
  - ربط البروكسي الثابت عبر `ProxyManager` المخصص (P2-4).
  - تثبيت بصمة الجهاز الثابتة عبر `FingerprintManager` (P2-5).
  - إنشاء قاطع دائرة منفصل خاص بكل بوت `self._breaker = CircuitBreaker(name=f"async_{name}")`.
  - ربط مصنع الجلسات `TLSSessionFactory` (P2-3).
- **دورة حياة الجلسة (`open` & `close`)** (الأسطر 336–408):
  - `await client.open()`: إنشاء جلسة الاتصال بناءً على الـ Backend المكتشف (`curl_cffi` أو `httpx` أو `requests-in-thread`)، واسترجاع حالة الجلسة المحفوظة تلقائياً من SQLite عبر `session_store.load(self.name)`.
  - `await client.close()`: حفظ حالة الجلسة والتوكن الحالي في قاعدة بيانات SQLite عبر `session_store.save(self.name, state)` ثم إغلاق مقابس الشبكة.
- **العمليات المدعومة غير المتزامنة**:
  - `get_balance()`, `get_popular_rooms()`, `get_explore_rooms()`, `query_ongoing_packets(room_id)`
  - `enter_room(room_id)`, `leave_room(room_id)`, `send_room_message(room_id, content)`
  - `follow_anchor(anchor_app_id, anchor_user_id)`
  - `receive_packet(red_packet_id, is_message_packet, public_msg_content)`
  - `submit_rain(room_id, red_packet_id, clicks)`
  - `query_rain_result(room_id, red_packet_id)`

---

### 2.3 محاكاة البصمة الشبكية لنظام أندرويد (`src/infrastructure/client/tls_session.py`)
ملف [tls_session.py](com.niko.party/niko_clean/src/infrastructure/client/tls_session.py) يحل مشكلة كشف البوتات عبر تحليل بصمة حزمة **TLS ClientHello** (JA3/JA4 Fingerprinting).

```mermaid
sequenceDiagram
    participant Bot as AsyncNikoClient
    participant Factory as TLSSessionFactory
    participant Backend as curl_cffi / OpenSSL
    participant Server as خوادم Niko (WAF/Anti-Bot)

    Bot->>Factory: create_async_session(proxy, bot_name)
    Factory->>Backend: تطبيق بصمة okhttp4_android13 / chrome131_android
    Factory->>Backend: ترتيب Cipher Suites وتفعيل ALPN (h2, http/1.1)
    Bot->>Server: إرسال TLS ClientHello
    Note over Server: فحص تطابق JA3/JA4 مع OkHttp 4.12.0
    Server-->>Bot: اكتمال المصافحة (Handshake OK) بنجاح وبدون حظر
```

#### العناصر التقنية المدعومة:
1. **أهداف المحاكاة (`ImpersonateTarget`)** (الأسطر 57–73):
   - `CHROME131_ANDROID = "chrome131_android"` (أندرويد حديث).
   - `OKHTTP4_ANDROID13 = "okhttp4_android13"`.
   - `CHROME120 = "chrome120"` (بديل عام مدعوم دائماً).
2. **ترتيب مجموعات التشفير القياسية (`OKHTTP4_CIPHER_SUITES`)** (الأسطر 106–118):
   - يطابق بدقة ترتيب مكتبة OkHttp 4.12.0 الرسمية على أندرويد (TLS 1.3: AES-128-GCM, AES-256-GCM, ChaCha20-Poly1305 يتبعها عائلة ECDHE لـ TLS 1.2).
3. **بروتوكولات التفاوض على مستوى التطبيق (`ALPN`)**:
   - إعطاء الأولوية القصوى لـ `h2` (HTTP/2) متبوعاً بـ `http/1.1`.
4. **`_build_okhttp_ssl_context(config)`** (الأسطر 188–235):
   - في حالة عدم توفر `curl_cffi`، يقوم ببناء `ssl.SSLContext` مخصص لمكتبة requests يعطل الإصدارات القديمة ويقيد الاتصال بـ TLS 1.2 / 1.3 مع حصر الـ ciphers بترتيب OkHttp.

---

### 2.4 إدارة الوكلاء وعزل عناوين IP الثابتة (`src/infrastructure/proxies/rotator.py`)
ملف [rotator.py](com.niko.party/niko_clean/src/infrastructure/proxies/rotator.py) يطبق **قاعدة الأمان الصارمة من دليل العمل (AGENTS.md)**:

> **القاعدة الأمنية الحاسمة:** يُمنع تماماً تدوير البروكسيات عشوائياً بين الحسابات أو تغيير البروكسي أثناء جلسة الحساب الواحد. كل حساب يرتبط بعنوان IP ثابت (Sticky IP) مخصص لا يتغير طوال مدة حياته لمنع انهيار البصمة وكشف المزرعة (Bot Farm Detection).

#### الفئات والتوابع:
- **`ProxyConfig`** (الأسطر 49–60): نموذج بيانات غير قابل للتعديل (`@dataclass(frozen=True)`) يحمل رابط البروكسي واسم البوت.
- **`ProxyManager`** (الأسطر 125–382):
  - نمط المفرد (Singleton) عبر الكائن العام `proxy_manager`.
  - التابع `get_proxy_url(bot_name: str) -> Optional[str]`: استخراج البروكسي المسجل لحساب معين من `config/settings.yaml` (قسم `proxies.bot_proxies`) أو العودة للبروكسي الافتراضي `default_proxy`.
  - التابع `register_proxy(bot_name: str, proxy_url: str) -> None`: تسجيل أو تثبيت بروكسي مستخرج من `accounts.json`.
  - التابع `get_status_report() -> dict`: استخراج تقرير إحصائي بجميع البروكسيات المرتبطة، مع حجب كلمات المرور عبر `masked_url`.

---

### 2.5 ربط بصمة الجهاز الثابتة (`src/infrastructure/client/fingerprint.py`)
ملف [fingerprint.py](com.niko.party/niko_clean/src/infrastructure/client/fingerprint.py) يضمن أن كل حساب بوت يمتلك هوية عتادية كاملة وثابتة تحاكي هاتف أندرويد حقيقي محدد.

#### حقول نموذج `DeviceFingerprint` (الأسطر 80–155):
- `@dataclass(frozen=True)` لمنع التلاعب البرمجي أثناء التشغيل.
- الحقول: `device_id`, `brand`, `model`, `android_version`, `user_agent`, `gps_adid`, `lang`, `sys_language`, `sys_country_code`, `sim_country_code`, `isp_country_code`, `bot_name`.
- الخاصية `fingerprint_hash`: تحسب قيمة تجزئة SHA-256 مختصرة (16 محرفاً) للبصمة للتحقق الفوري من ثباتها في السجلات.
- **`FingerprintManager`** (الأسطر 280–391): يقوم بتخزين وتأمين الكائنات في ذاكرة القراءة السريعة `_bindings: dict[str, DeviceFingerprint]`.

---

### 2.6 استمرارية الجلسات في SQLite (`src/infrastructure/client/session_store.py`)
ملف [session_store.py](com.niko.party/niko_clean/src/infrastructure/client/session_store.py) يستبدل ملفات JSON المؤقتة بنظام تخزين دائم ومتسق داخل SQLite.

#### التوابع والدورة التنفيذية:
- **`save(bot_name: str, state_dict: dict) -> None`** (الأسطر 107–152):
  - التحقق من الحقول الإلزامية (`token`, `user_id`, `uid`).
  - حساب مدة الصلاحية (افتراضياً 30 يوماً).
  - إجراء استعلام Upsert الذري في جدول `sessions`.
- **`load(bot_name: str) -> Optional[dict[str, Any]]`** (الأسطر 154–192):
  - استرجاع الجلسة وفحص تاريخ الانتهاء عبر `_is_expired(expires_at)`. إذا انتهت يتم تنبيه السجلات وإرجاع `None`.
- **`delete(bot_name: str) -> None`**: حذف الجلسة عند تلقي خطأ انتهاء التوكن (401).
- **التكامل**:
  - `build_session_state(client)` (الأسطر 297–320): يحول حالة `AsyncNikoClient` الحالية إلى قاموس للتخزين.
  - `restore_session_state(client, state)` (الأسطر 323–351): يطبق التوكن والغرفة الحالية على العميل مباشرة.

---

### 2.7 مدير تدفئة اتصالات الشبكة (`src/infrastructure/client/tcp_warmup.py`)
ملف [tcp_warmup.py](com.niko.party/niko_clean/src/infrastructure/client/tcp_warmup.py) يحل مشكلة التأخير الأولي للمصافحة (Cold Handshake Penalty).

#### آلية العمل (Warm Keep-Alive):
- فتح المقبس ومصافحة TLS يتطلبان بين **200 إلى 500 مللي ثانية**. إذا انتظر البوت حتى لحظة فتح الحقيبة (0.0s) ليرسل أول طلب، فإنه سيخسر السباق حتماً لصالح التطبيقات الرسمية.
- مدير التدفئة `TCPWarmupManager` يطلق قبل موعد فتح الحقيبة بـ **3 ثوانٍ** (`warmup_before_s = 3.0`) طلباً خفيفاً وسريعاً (`get_balance()`).
- هذا الطلب يُبقي اتصال TCP ومصافحة TLS في حالة `ESTABLISHED` نشطة عبر Keep-Alive، وعندما يحين وقت الاقتناص يكون مسار النقل ساخناً وجاهزاً بزمن انتقال صفري (Zero Latency Socket).
- يتم قياس زمن الرحلة الذهاب والإياب (RTT) لهذا الطلب وتمريره فوراً إلى `PrecisionTimer` لتحديث متوسط زمن استجابة الشبكة (السطر 92).

---

## 3. طبقة النطاق وإدارة الكيانات (Domain Layer)

### 3.1 مجمع وإدارة دورة حياة الحسابات (`src/domain/account_pool.py`)
ملف [account_pool.py](com.niko.party/niko_clean/src/domain/account_pool.py) ينظم الأسطول ويدير كائنات `AsyncNikoClient`.

```mermaid
stateDiagram-v2
    [*] --> IDLE : load()
    IDLE --> WARMING : open_all()
    WARMING --> IN_ROOM : _enter_room()
    IN_ROOM --> SNIPING : _claim_packet()
    SNIPING --> COOLDOWN : post-claim dwell
    COOLDOWN --> IDLE : _leave_room()
    
    IN_ROOM --> BANNED : 401 Unauthorized / Token Expired
    SNIPING --> BANNED : Token Invalid
    BANNED --> IDLE : attempt_token_recovery() (Reactivate)
    IDLE --> [*] : close_all()
```

#### الوظائف الرئيسية:
1. **تخصيص الكتائب وتحديد الحجم الذكي (Dynamic Squad Sizing)**:
   - التابع `determine_squad_size(amount: int, is_rain: bool = False) -> int` (الأسطر 167–195):
     - **مطر الكوينز أو الحقائب الضخمة ($\ge 2000$ كوينز)**: الكتيبة الكاملة (`squad_size_full = 14` بوتاً).
     - **الحقائب المتوسطة ($500 - 1500$ كوينز)**: كتيبة متوسطة عشوائية (`7 - 8` بوتات).
     - **الحقائب الخفيفة ($< 500$ كوينز)**: كتيبة خفيفة عشوائية (`5 - 7` بوتات).
2. **عزل الحسابات المتعثرة واستعادتها (Fault Isolation & Recovery)**:
   - `isolate(bot_name: str, reason: str)` (السطر 198): عزل فوري لأي حساب تنتهي جلسته، مما يمنع إدراجه في أي كتيبة اقتناص قادمة.
   - `reactivate(bot_name: str)` (السطر 209): فك العزل بعد تجديد الجلسة أو التحقق من صحتها.
3. **المراقبة الصحية الذاتية (P3-6 Health Monitor)**:
   - `check_bot_health(bot_name: str)` (الأسطر 268–311): استدعاء `get_balance()` غير تدخلي؛ إذا أعاد الخادم الكود 401 أو 10001 أو 3000000 يتم تمييزه بـ `token_expired` وعزله فوراً.
   - `attempt_token_recovery(bot_name: str)` (الأسطر 336–373): محاولة قراءة آخر توكن سليم من SQLite عبر `session_store` وتطبيقه على العميل، فإن نجح يعاد تنشيط الحساب تلقائياً.
   - `start_health_monitor(interval_min: int)` (الأسطر 376–388): حلقة خلفية مستقلة تعمل كل 30 دقيقة.

---

### 3.2 نماذج الغرف والحقائب المحظوظة (`src/domain/room.py`)
ملف [room.py](com.niko.party/niko_clean/src/domain/room.py) يفصل منطق تحليل الحقائب عن بروتوكولات الاتصال.

#### الكيانات الحسابية:
1. **`class Packet`** (الأسطر 18–63):
   - كائن غير قابل للتعديل (`@dataclass(frozen=True)`).
   - أنواع الشروط (`condition`):
     - `-1`: مطر كوينز (`is_rain = True`).
     - `0`: عام ومباشر بدون شروط (`is_direct = True`).
     - `1`: اشتراط متابعة المضيف (`is_follow = True`).
     - `2`: اشتراط إرسال رسالة في الشات العام (`is_message = True`).
   - مؤشر الجدوى الاقتصادية `cpm` (Coins Per Minute):
     $$\text{CPM} = \frac{\text{amount}}{\max\left(0.05, \frac{\text{open\_in}}{60.0}\right)}$$
2. **`class RoomCandidate`** (الأسطر 66–204):
   - نموذج الغرفة القابلة للمقارنة في طوابير الأولوية (`@dataclass(order=True)`).
   - حقل الترتيب `priority: float`: القيمة الأقل تخرج أولاً من `PriorityQueue`.
   - معادلة حساب الأولوية `compute_priority(packet: Packet) -> float` (الأسطر 90–107):
     - **مطر الكوينز**: $-1000.0 + \text{open\_s}$ (أولوية مطلقة تتجاوز كافة الحقائب الأخرى).
     - **الحقائب الضخمة ($\ge 5000$)**: $\text{open\_s} \times 0.40$ (تفضيل زمني بنسبة 60%).
     - **الحقائب الكبيرة ($\ge 1000$)**: $\text{open\_s} \times 0.70$ (تفضيل زمني بنسبة 30%).
     - **الحقائب العادية**: $\text{open\_s}$ (زمن الانتظار الفعلي).

---

## 4. المحرك التنفيذي وخدمات الجيل الثالث (Engine & Services: Phase 3 Core)

```mermaid
flowchart LR
    subgraph SCANNER_PRODUCER ["ScannerService (المنتج)"]
        direction TB
        P_FETCH["جلب اللوبي بالتوازي\n(Popular 12 + Explore 2)"]
        P_FILTER["فلترة hasRedPacket & Password"]
        P_INSPECT["فحص تفاصيل الحقائب\n(queryOngoingRoomRedPacket)"]
        P_BUILD["بناء كائنات RoomCandidate"]
    end

    QUEUE[("asyncio.PriorityQueue\n(طابور الأولويات المفرز)")]

    subgraph SNIPER_CONSUMER ["SniperService (المستهلك)"]
        direction TB
        C_DISPATCH["موزع المهام (حتى كتيبتين بالتوازي)"]
        C_RAIN_FAST["مسار المطر الصاعق\n(Fast-Path Strike)"]
        C_PRE_FOLLOW["محرك المتابعة المسبقة\n(Pre-Follow Engine)"]
        C_WARMUP["تدفئة المقابس المسبقة\n(TCP Warmup -3s)"]
        C_TIMER["مؤقت الميكروثانية الدقيق\n(PrecisionTimer Δt)"]
        C_EXEC["تنفيذ الاقتناص المتدرج\n(Gaussian Stagger Delay)"]
        C_DOUBLE["الاستلام المزدوج\n(Double Receive)"]
    end

    P_FETCH --> P_FILTER --> P_INSPECT --> P_BUILD
    P_BUILD -->|إيداع المرشحين| QUEUE
    P_BUILD -.->|تجاوز الطابور عند رصد المطر| C_RAIN_FAST
    QUEUE -->|سحب المرشح الأعلى أولوية| C_DISPATCH
    C_DISPATCH --> C_PRE_FOLLOW --> C_WARMUP --> C_TIMER --> C_EXEC --> C_DOUBLE
```

### 4.1 خدمة المسح المستمر للوبي (`src/services/scanner_service.py` - Producer)
تعمل خدمة [scanner_service.py](com.niko.party/niko_clean/src/services/scanner_service.py) كمنتج مستمر في الخلفية عبر `asyncio.Task`.

#### الخوارزميات المطبقة:
1. **المسح التفرعي الموسع (`_fetch_lobby_rooms`)** (الأسطر 214–268):
   - إطلاق مهام متزامنة لـ 12 صفحة Popular وصفحتين Explore عبر `asyncio.gather`.
   - فلترة الغرف المحمية بكلمة مرور أو التي لا تحتوي على علامة `hasRedPacket`.
   - إزالة المكررات اللحظية اعتماداً على `roomId`.
2. **فحص الحقائب عبر مقتصد التزامن (`_inspect_candidate_rooms`)** (الأسطر 270–306):
   - استخدام `asyncio.Semaphore(inspect_concurrency=20)` للتحكم في عدد الطلبات المتزامنة وتفادي إغراق السيرفر أو التعرض للحظر المؤقت (Rate Limit).
3. **وتيرة المسح التكيفية (Adaptive Scan Interval)** (الأسطر 308–326):
   - **سريعة (`interval_fast = 3.0s`)**: إذا كانت أقرب حقيبة في اللوبي ستفتح خلال أقل من 30 ثانية.
   - **عادية (`interval_normal = 8.0s`)**: عند وجود حقائب متوسطة المدى.
   - **خاملة (`interval_idle = 20.0s`)**: عند خلو اللوبي تماماً من أي حقائب.

---

### 4.2 خدمة الاقتناص الذكي والكتائب المتزامنة (`src/services/sniper_service.py` - Consumer)
يمثل ملف [sniper_service.py](com.niko.party/niko_clean/src/services/sniper_service.py) المحرك الأكثر تطوراً في المشروع، ويحتوي على البروتوكولات التالية:

#### 1. المسار السريع الصاعق لمطر الكوينز (Fast-Path Rain Strike)
- عند رصد مطر كوينز بواسطة الماسح، يتم تجاوزه للطابور العادي واستدعاء التابع `strike_rain_fast(candidate)` مباشرة (الأسطر 169–204).
- ينطلق في أقل من **50 مللي ثانية** بمهمة مستقلة لا تخضع لسقف الغرف المتزامنة، ويحشد أقصى عدد من البوتات المتاحة لتوليد نقرات عشوائية بين 58 إلى 78 نقرة لكل بوت.
- فحص مؤجل لتسوية السيرفر (`_delayed_rain_check`) للتحقق من الرصيد بعد انتهاء المطر بـ 15 ثانية.

#### 2. بروتوكول المستطلع الذكي لحقائب الشات (Scout Probe Protocol)
- **المشكلة**: إرسال رسائل جماعية في غرف تم إغلاق الشات العام فيها من قبل المضيف يتسبب في حظر الحسابات أو استلام الخطأ `3015203` وانقطاع مقبس TCP برمز `10054`.
- **الحل البرمجي (الأسطر 500–535)**:
  1. يتقدم البوت الأول فقط من الكتيبة (المستطلع Scout) ويرسل رسالة فحص وحيدة منتقاة من قائمة العبارات الطبيعية `NATURAL_MESSAGES`.
  2. إذا فشل الإرسال برمز إغلاق الشات أو انقطاع الاتصال، تُدرج الغرفة فوراً في الذاكرة الدائمة `closed_rooms` وتنسحب الكتيبة دون أن يرسل أي بوت آخر رسالته.
  3. إذا نجح المستطلع، يستلم حصته أولاً ثم تنطلق باقي الكتيبة بأمان تام.

#### 3. التباعد البشري وفق منحنى غاوس (Gaussian Stagger Delay)
لمنع تزاحم الطلبات في نفس الميلي ثانية واستنفار جدران الحماية (WAF / Cloudflare):
```python
# الأسطر 35-46 في sniper_service.py
def get_stagger_delay(rank: int, total: int = 14) -> float:
    base = random.gauss(0.20, 0.04)
    base = max(0.14, min(0.34, base))
    step = random.gauss(0.18, 0.03)
    step = max(0.13, min(0.25, step))
    return base + (rank * step)
```

#### 4. محرك المتابعة المسبقة الهادئة (Pre-Follow Engine)
- يتم تنفيذ طلبات متابعة المضيف لحقائب المتابعة مسبقاً خلال نافذة زمنية تتراوح بين **7 إلى 22 ثانية** قبل لحظة الفتح (`_pre_follow`).
- عندما يصل العداد الزمني إلى `0.0s`، تكون شروط المتابعة مستوفاة مسبقاً في قاعدة بيانات السيرفر، فيرسل البوت طلب `receive_packet` فوراً دون أي إعاقة.

#### 5. الاستلام المزدوج (Double Receive Engine)
- فور نجاح الاستلام الأول، يقوم البوت الرئيسي بإطلاق حلقة استلام مزدوج سريعة تصل إلى 8 محاولات (`_double_receive` - الأسطر 649–685) لحصد حصص إضافية من نفس الحقيبة قبل نفادها.

---

### 4.3 مزامنة التوقيت الدقيقة بالمللي ثانية (`src/utils/timing.py`)
ملف [timing.py](com.niko.party/niko_clean/src/utils/timing.py) يحقق دقة اقتناص ميكروثانية عبر معادلة الإطلاق الفيزيائية:

$$T_{\text{fire}} = \text{open\_in} - \Delta t_{\text{elapsed}} - \frac{\text{RTT}}{2} + \frac{\text{offset\_ms}}{1000}$$

حيث:
- $\text{open\_in}$: عداد الثواني الوارد من السيرفر.
- $\Delta t_{\text{elapsed}}$: الزمن المنقضي محلياً منذ لحظة جلب الحزمة.
- $\frac{\text{RTT}}{2}$: زمن انتقال الحزمة في اتجاه واحد من العميل إلى السيرفر (One-way Network Latency).
- $\text{offset\_ms}$: هامش أمان طفيف (افتراضياً 50ms من `config/settings.yaml`) لمنع استباق ساعة السيرفر والحماية من الخطأ `3015200` (Red packet not ready).

#### تقنية الانتظار ثنائية المراحل (Two-Stage Sleep):
1. **المرحلة الخاملة (Coarse Sleep)**: استخدام `await asyncio.sleep(delay - 0.015)` لتحرير المعالج وحلقة الأحداث تماماً حتى آخر 15 مللي ثانية.
2. **المرحلة الدقيقة (Spin-Wait Phase)**: استخدام حلقة دوران مصغرة ومكثفة مع قراءة `time.perf_counter()` لإطلاق الحزمة بالدقة الميكروثانية القصوى.

---

### 4.4 المنسق الرئيسي الموجه بالأحداث (`src/services/coordinator_v4.py` & `run_coordinator_v4.py`)
الملف المركزي الموجه بالأحداث [coordinator_v4.py](com.niko.party/niko_clean/src/services/coordinator_v4.py) ونقطة دخوله [run_coordinator_v4.py](com.niko.party/niko_clean/run_coordinator_v4.py).

#### المسؤوليات والوظائف الموثقة:
1. **التهيئة الشاملة (`setup`)**:
   - تحميل الأسطول من `accounts.json` ومزامنتها في جدول `accounts` بـ SQLite لمنع انتهاك المفاتيح الأجنبية (`FOREIGN KEY`).
   - فتح جلسات HTTP غير المتزامنة ومحاكاة TLS لجميع الحسابات.
   - جلب أرصدة البداية بالتوازي لحساب صافي الأرباح.
   - تهيئة وربط `ScannerService` مع `SniperService` وربط مسار المطر السريع `on_rain_detected=self.sniper.strike_rain_fast`.
2. **الحلقة التنفيذية (`run`)**:
   - إدارة وقت التشغيل الأقصى (`max_runtime_h = 8` ساعات).
   - إدارة فترات الاستراحة البشرية الدورية (`rest_every_min = 90` دقيقة لمدة `rest_duration_min = 5` دقائق)، حيث يتم إيقاف الماسح مؤقتاً لتجنب إثارة الشبهات ثم استئنافه.
3. **الإغلاق النظيف وحفظ الجلسات (`stop`)**:
   - إيقاف الماسح والسنايبر ومراقب الصحة.
   - جلب الأرصدة النهائية للأسطول بالتوازي.
   - حفظ حالات جميع الجلسات في SQLite عبر `pool.close_all()`.
   - حفظ ذاكرة الغرف المغلقة الشات بشكل ذري آمن (`_save_persistent_caches`) عبر استبدال الملف المؤقت `os.replace`.

---

### 4.5 مراقبة صحة التوكنات والاسترداد الذاتي (`tests/test_token_recovery.py`)
تم التحقق واختبار هذا النظام بالكامل في ملف [test_token_recovery.py](com.niko.party/niko_clean/tests/test_token_recovery.py):
- **كشف تلف الجلسة**: عند تلقي خطأ 401، يقوم التابع `check_bot_health` بعزل البوت فوراً وتخفيض `active_count` للأسطول دون إيقاف المحرك.
- **إعادة التنشيط الذاتي**: إذا عاد التوكن للعمل أو تم تجديده يدوياً واجتاز فحص `get_balance()`، يتم استدعاء `reactivate(bot_name)` وإعادته للخدمة فوراً.
- **الفحص الجماعي المتوازي**: يتم عبر `health_check_all` الذي ينفذ الفحص لجميع الحسابات بالتوازي عبر `asyncio.gather`.

---

## 5. لوحة التحكم ونظام الهواتف الافتراضية (Web Dashboard & Phone Panel System)

### 5.1 بنية خادم الويب والواجهات البرمجية (`src/api/main.py`)
خادم لوحة التحكم هو تطبيق FastAPI في `src/api/main.py`، ويُشغّل عبر `run_dashboard.py` أو `run_dashboard.sh` أو `run_dashboard.bat`. لا يوجد تطبيق Flask مستقل.

| المجموعة | الملفات / المسارات | الوظيفة |
| :--- | :--- | :--- |
| البوتات والأرصدة | `routes/bots.py` | `/api/stats`، تحديث الأرصدة، تفعيل/حذف الحسابات، وفحص الصحة. |
| الغرف والمقاعد | `routes/rooms.py` | البحث والدخول والخروج، المقاعد والمايك، الرسائل، ودفعة الهدايا. |
| الدردشة والملف الشخصي | `routes/chat.py`, `routes/profile.py` | الدردشة والهدايا والبحث عن المستخدمين وبيانات الحساب والوكالة. |
| التسجيل والاستخراج | `routes/register.py`, `routes/extractor.py` | Quick Register وOTP واستخراج جلسة ADB. |
| العمليات والسجلات | `routes/process.py`, `routes/logs.py` | تشغيل/إيقاف Coordinator V4، السجلات، SSE، والأحداث اللحظية. |
| جهات الاتصال | `routes/contacts.py` | دفتر جهات الاتصال المحلي في SQLite. |
| النقل اللحظي | `/ws/events`, `/api/events/stream` | WebSocket للأحداث وSSE للهواتف والمتصفحات. |

`dashboard.py` بقي كغلاف توافق يوجّه التشغيل إلى `run_dashboard.py`، بينما `niko_coordinator.py` يوجّه إلى `run_coordinator_v4.py`.

---

### 5.2 بنية الواجهة الأمامية المعيارية (`static/js/`, `static/css/`)
تم تفكيك الواجهة الأمامية إلى وحدات جافاسكريبت و CSS معيارية معزولة:

```mermaid
graph TD
    subgraph CSS_MODULES ["هيكل التنسيقات (static/css/)"]
        BASE_CSS["base.css (المتغيرات والألوان والأساسيات)"]
        LAYOUT_CSS["layout.css (الهيكل الشبكي والشاشات)"]
        COMPONENTS_CSS["components.css (الأزرار والبطاقات والجداول)"]
        ROOMS_CSS["rooms.css (عناصر الغرف والرادار)"]
        PHONE_CSS["phone-panel.css (حاويات الهواتف الافتراضية)"]
    end

    subgraph JS_MODULES ["هيكل الجافاسكريبت (static/js/)"]
        STATE_JS["state.js (إدارة الحالة المركزية AppState)"]
        API_JS["api.js (عميل طلبات الشبكة الموحد API)"]
        BOTS_JS["bots.js (إدارة بطاقات الأسطول والأرصدة)"]
        ROOMS_JS["rooms.js (آلة حالة الغرفة والمايكات والهدايا)"]
        PHONE_JS["phone-panel.js (PhonePanel & PanelManager)"]
        APP_JS["app.js (نقطة الربط والتهيئة الشاملة)"]
    end

    STATE_JS --> BOTS_JS
    STATE_JS --> ROOMS_JS
    STATE_JS --> PHONE_JS
    API_JS --> BOTS_JS
    API_JS --> ROOMS_JS
    API_JS --> PHONE_JS
    BOTS_JS --> APP_JS
    ROOMS_JS --> APP_JS
    PHONE_JS --> APP_JS
```

---

### 5.3 محاكي لوحات الهواتف المستقلة (`static/js/phone-panel.js`)
الملف المعماري المتقدم [phone-panel.js](com.niko.party/niko_clean/static/js/phone-panel.js) يجسد كل بوت مشارك في الغرفة كأنه هاتف ذكي مستقل:

#### 1. فئة هاتف البوت الفردي (`PhonePanel`):
- **عزل الحالة الكامل (Zero Shared State)**: كل كائن يمتلك مؤقته الخاص (`startTimer`), رصيده المستقل, واختيارات الهدايا والمايك المحددة لبوت واحد فقط.
- **رادار المايكات الثمانية المصغر (Mini Radar)** (الأسطر 60–100):
  - يعرض حالة مقاعد المايك 1 إلى 8 لحظياً.
  - إذا كان هذا البوت بالذات جالساً على مايك، يتم تمييز الشارة بلون مميز وكتابة `مايك X (أنا)`، وتحديث حالة البوت من `مستمع` إلى `على المايك X`.
- **أزرار التحكم المباشر**:
  - `takeMic()` و `leaveMic()` لصعود ونزول المايك بشكل فردي.
  - `sendGift()` لإرسال هدية فردية من هذا البوت إلى المضيف أو جميع المايكات أو مقعد محدد.
  - شريط الدردشة الفوري للبوت الفردي.
- **توليد مصفوفة الدفعة (`getBatchAction`)** (الأسطر 529–573): استخراج أمر الإهداء الخاص بهذا الهاتف لدمجه في الدفعة الجماعية.

#### 2. مدير لوحات الهواتف (`PanelManager`):
- يخزن لوحات الهواتف في خريطة `this.panels = new Map()`.
- التابع `renderPanels(bots, room)`: بناء حاويات الهواتف الافتراضية داخل `#phone-panels-container`.
- التابع `executeBatchMatrix(roomId)` (الأسطر 628–666): تجميع كافة أوامر الإهداء المحددة في كل الهواتف، وإرسالها دفعة واحدة إلى مسار `/api/room/send_gift_batch` لتنفيذها تسلسلياً بفترات تأخير بشري آمنة من الخادم.

---

### 5.4 آلة حالة الغرفة والإفصاح التدريجي (Progressive Disclosure)
في ملف [rooms.js](com.niko.party/niko_clean/static/js/rooms.js)، تتبع واجهة إدارة الغرف آلة حالة ثلاثية المراحل (State Machine):

```mermaid
stateDiagram-v2
    [*] --> IDLE : بدء التشغيل / الخروج
    IDLE --> ROOM_FOUND : searchRoom(query) -> نجاح
    ROOM_FOUND --> IN_ROOM : enterRoom(bots) -> نجاح
    IN_ROOM --> IDLE : leaveRoom()
    ROOM_FOUND --> IDLE : إلغاء / بحث جديد
```

1. **حالة الخمول (`IDLE`)**:
   - إظهار شريط البحث عن الغرف وبطاقات الاستكشاف والترتيب.
   - إخفاء لوحات الهواتف الافتراضية ورادار المقاعد وبطاقة الهدايا الداخلية.
2. **حالة العثور على الغرفة (`ROOM_FOUND`)**:
   - إخفاء عرض الخمول؛ إظهار تفاصيل الغرفة المستهدفة (المعرف، العنوان، المضيف، البلد، عدد الحاضرين).
   - إظهار بطاقة تحديد الحسابات المشاركة في الدخول (`#room-accounts-selector-card`).
3. **حالة التواجد داخل الغرفة (`IN_ROOM`)**:
   - إظهار الشريط العلوي للغرفة النشطة مع زر الخروج السريع.
   - إظهار رادار مقاعد المايك الثمانية المتزامن.
   - تفعيل حاوية لوحات الهواتف الافتراضية (`#phone-panels-container`) عبر `PanelManager.renderPanels`.
   - إظهار لوحة إرسال الهدايا الجماعية وزر تنفيذ مصفوفة الهدايا التسلسلية.

---

## 6. طبقة قاعدة البيانات ونمط المستودع (Database Layer & Repository Pattern)

### 6.1 مدير الاتصال ونمط SQLite WAL (`src/infrastructure/database/db_manager.py`)
ملف [db_manager.py](com.niko.party/niko_clean/src/infrastructure/database/db_manager.py) يدير قاعدة البيانات المركزية `data/niko_clean.db`.

#### المعايير التقنية ومحددات الأداء (Pragmas):
- **وضع القفل المتزامن WAL (Write-Ahead Logging)**:
  - `PRAGMA journal_mode=WAL`: يسمح لعدة قراء (Readers) بالقراءة بالتوازي الكامل في نفس اللحظة التي يكتب فيها كاتب واحد (Writer)، مما يقضي تماماً على أخطاء القفل `database is locked`.
- **مستوى المزامنة**:
  - `PRAGMA synchronous=NORMAL`: يوازن بين الأمان والسرعة الفائقة لعمليات الإدخال.
- **تأمين المفاتيح الأجنبية والذاكرة**:
  - `PRAGMA foreign_keys=ON` لفرض تكامل البيانات.
  - `PRAGMA cache_size=-64000` لحجز ما يقارب 64 ميجابايت من الذاكرة المؤقتة للاستعلامات السريعة.
- **إدارة المعاملات الذرية (`transaction` Context Manager)** (الأسطر 188–201):
  - تفعيل `isolation_level=None` والتحكم الصريح في المعاملة عبر `BEGIN` والتثبيت `commit()` أو التراجع الفوري `rollback()` عند وقوع استثناءات.

---

### 6.2 المستودعات وعزل الاستعلامات (`src/infrastructure/database/repositories.py`)
ملف [repositories.py](com.niko.party/niko_clean/src/infrastructure/database/repositories.py) يوفر نمط المستودع (Repository Pattern) لعزل كافة استعلامات SQL:

```mermaid
classDiagram
    class BaseRepository {
        <<abstract>>
        +_now() str
        +_row_to_dict(row) dict
    }

    class AccountRepository {
        +create(account) Account
        +get_by_bot_name(bot_name) Account
        +get_all(active_only) list
        +update_balance(bot_name, coins, gold) bool
        +update_last_login(bot_name) bool
        +mark_banned(bot_name, is_banned) bool
        +delete(bot_name) bool
    }

    class SessionRepository {
        +upsert(session) Session
        +get_by_bot_name(bot_name) Session
        +delete(bot_name) bool
    }

    class EarningsRepository {
        +create(earning) Earning
        +get_by_bot_name(bot_name, limit) list
        +get_total_by_bot_name(bot_name) int
        +get_all_totals() dict
        +delete_old(days) int
    }

    class ClosedRoomRepository {
        +add(room_id, reason) ClosedRoom
        +exists(room_id) bool
        +get_all() list
        +remove(room_id) bool
    }

    class FollowedAnchorRepository {
        +create(anchor) FollowedAnchor
        +exists(bot_name, anchor_id) bool
        +get_by_bot(bot_name) list
        +remove(bot_name, anchor_id) bool
    }

    BaseRepository <|-- AccountRepository
    BaseRepository <|-- SessionRepository
    BaseRepository <|-- EarningsRepository
    BaseRepository <|-- ClosedRoomRepository
    BaseRepository <|-- FollowedAnchorRepository
```

#### تفاصيل الجداول والمستودعات:
1. **`accounts` & `AccountRepository`**:
   - متابعة الحسابات، الأرصدة، حالة النشاط `is_active`، وتاريخ آخر تسجيل دخول.
2. **`sessions` & `SessionRepository`**:
   - تخزين كائنات JSON المشفرة للجلسات وتاريخ انتهاء الصلاحية لكل بوت على حدة.
3. **`earnings` & `EarningsRepository`**:
   - الأرباح المقتنصة لكل بوت، رقم الغرفة، معرف الحقيبة، القيمة بالكوينز، وتوقيت الاقتناص.
   - استعلام سريع للأرباح التراكمية عبر فهارس `idx_earnings_bot_name` و `idx_earnings_claimed_at`.
4. **`closed_rooms` & `ClosedRoomRepository`**:
   - الغرف المعروفة بإغلاق الشات العام لتفادي الدخول فيها مجدداً.
5. **`followed_anchors` & `FollowedAnchorRepository`**:
   - تتبع المذيعين الذين تمت متابعتهم من كل بوت لمنع تكرار طلبات المتابعة غير الضرورية.

---

## 7. هيكل الإعدادات ونظام التكوين الموحد (`config/settings.yaml` & `config/settings.py`)

تعتمد المنظومة على ملف إعدادات مركزي في [settings.yaml](com.niko.party/niko_clean/config/settings.yaml) مع محرك وصول ذكي في [settings.py](com.niko.party/niko_clean/config/settings.py) يدعم استبدال القيم بمتغيرات البيئة بصيغة `NIKO_<SECTION>__<KEY>`.

### ملخص المعلمات والخيارات التشغيلية:

```yaml
# ── عناوين وخيارات بروتوكول الشبكة ──
api:
  base_url: "https://api.nikomeet.com/"
  india_url: "https://api.nikoparty.com/"
  timeout: 8.0
  max_retries: 2
  backoff_factor: 0.2
  pool_connections: 25
  pool_maxsize: 25

# ── مفاتيح التشفير الثابتة المستخرجة من APK ──
crypto:
  public_key: "A9LAMhY/PHA9tcPC"
  body_secret: "58df15b922e44225"
  body_key: "62294dd9"
  app_key: "12001401"
  header_app_key: "vivalive"
  rtc_type: "dubbo"
  product_id: "310"

# ── معايير الماسح المستمر (Scanner) ──
scanner:
  enabled: true
  interval_fast: 3.0          # وتيرة المسح السريع عند قرب الحقيبة (<30s)
  interval_normal: 8.0        # وتيرة المسح العادي
  interval_idle: 20.0         # وتيرة المسح عند خلو اللوبي
  popular_pages: 12           # صفحات اللوبي الشائع
  explore_pages: 2            # صفحات الاستكشاف
  inspect_concurrency: 20     # أقصى عدد غرف مفحوصة بالتوازي

# ── معايير محرك السنايبر والكتائب (Sniper) ──
sniper:
  enabled: true
  max_concurrent_rooms: 2     # تشغيل كتيبتين متزامنتين في غرفتين مستقلتين
  tcp_warmup_before_s: 3.0    # تدفئة اتصالات TCP/TLS قبل الفتح بـ 3 ثوانٍ
  squad_size_small: 5         # حجم الكتيبة للحقائب الصغيرة (< 500)
  squad_size_medium: 8        # حجم الكتيبة للحقائب المتوسطة (500 - 1500)
  squad_size_full: 14         # حجم الكتيبة للحقائب الضخمة والمطر
  double_recv_enabled: true   # تفعيل الاستلام المزدوج
  double_recv_attempts: 8     # أقصى عدد محاولات استلام مزدوج
  pre_follow_window_min: 7.0  # نافذة المتابعة المسبقة (ثوانٍ قبل الفتح)
  pre_follow_window_max: 22.0

# ── محرك التوقيت الدقيق ──
timing:
  offset_ms: 50.0             # تعويض زمني للمؤقت الدقيق بالمللي ثانية
  rtt_sample_size: 10         # عينات قياس زمن الاستجابة RTT

# ── استرداد الجلسات ومراقبة الصحة ──
token_recovery:
  enabled: true
  check_interval_min: 30      # دورة فحص الصحة كل 30 دقيقة
  isolate_on_failure: true    # عزل الحساب فوراً عند فشل الفحص
```

---

## 8. خلاصة معمارية وإرشادات التطوير المستقبلي

تمثل معمارية `niko_clean` نموذجاً متكاملاً للأنظمة الموزعة عالية الأداء ذات التوقيت الحرج (Ultra-low Latency & Mission-Critical Bot Architecture):
1. **فصل المسح عن الاقتناص**: يضمن استمرار تدفق الفرص في `PriorityQueue` دون تأثر بعمليات الاقتناص أو الانتظار داخل الغرف.
2. **محاكاة أندرويد الصارمة**: بدءاً من بصمات الأجهزة الثابتة ومروراً بـ Sticky IPs ومحاكاة TLS ClientHello (OkHttp 4.12.0) وانتهاءً بمنحنيات التباعد البشري الغاوسي، مما يضمن أعلى درجات التخفي ومقاومة الحظر.
3. **التوثيق وقابلية الصيانة**: تضمن المعمارية النظيفة استبدال طبقات البنية التحتية دون المساس بالمنطق الجوهري لحساب أولويات الحقائب والاقتناص. وقد اكتمل انتقال اللوحة من Flask إلى FastAPI مع WebSocket وSSE.
