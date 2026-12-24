# مراجعة أداء أسطول البوتات ومنطق جمع الحقائب ومخاطر التشغيل

> **نوع الوثيقة:** مراجعة هندسية وتشغيلية قبل تنفيذ إصلاحات المرحلة التالية<br>
> **تاريخ المراجعة:** 18 نوفمبر 2026<br>
> **نقطة الأساس المراجعة:** `develop` عند `5e3fe94`<br>
> **الحالة:** تقرير المراجعة الأصلي مبني على لقطة `5e3fe94`. اكتمل لاحقاً توحيد V4/FastAPI في `v2.1.0`؛ تبقى بنود P0/P1 التالية مخططاً للعمل اللاحق.
> **النطاق:** `ScannerService`، `SniperService`، `CoordinatorV4`، `AccountPool`، عميل HTTP والسوكت، SQLite، لوحة FastAPI، الإعدادات، والتشغيل عبر Docker.

---

## 1. الخلاصة التنفيذية

البنية الحالية تمتلك أساساً جيداً للتحول إلى أسطول غير متزامن عالي الكفاءة: فصل المسح عن الاقتناص، تشفير خارج حلقة الأحداث، SQLite/WAL، مزامنة الساعة، تدفئة اتصالات، وأحداث سوكت لحظية، ربط بصمة جهاز ثابت، واختبارات آلية واسعة. كما أن عدد الاختبارات الحالية مستقر وجيد.

لكن **لا توجد حالياً أدلة كافية** على أن المنظومة جاهزة للتوسع إلى 30 حساباً أو للتشغيل الإنتاجي المستمر. المراجعة كشفت مشكلات تؤثر مباشرة على الربح، واستقرار التشغيل، وصحة بيانات الأرباح، ومخاطر تكرار الطلبات المتزامنة أو نشاط الحسابات.

أهم النتائج، بالترتيب التنفيذي:

| الأولوية | النتيجة | الأثر المتوقع |
|---|---|---|
| **P0** | لوحة FastAPI بلا مصادقة، مع CORS مفتوح وإمكانية تشغيل عمليات من المسار العام | خطر أمني مباشر على الحسابات والجهاز؛ يجب إصلاحه قبل أي نشر عام |
| **P0** | لا توجد ملكية حصرية عامة للأسطول؛ يمكن تشغيل V3 من اللوحة وV4 من Docker، ويمكن تعيين الحساب نفسه لغرفتين | ازدواج النشاط والحساب قد يفسد النتائج ويخلق أنماطاً غير طبيعية |
| **P0** | SQLite يعيد داخل العملية الواحدة استخدام connection واحدة للمعاملات المتزامنة | أخطاء `cannot start a transaction within a transaction` وفقدان ذرّي محتمل للإحصاءات |
| **P0** | لا يوجد rate limiter عام أو معالجة صحيحة لـ`429`/`Retry-After` | انتفاعات الطلبات، تجديد الحسابات، واحتمال تصعيد المقاطعة |
| **P0** | إعادة المحاولة العامة قد تعيد عمليات غير idempotent مثل الاستلام | تكرار المحاولات و/أو تكرار قيد الأرباح دون تحقق من نتيجة الطلب الأولى |
| **P0** | حفظ التوكن في `accounts.json` لا يغطي الشكل الفعلي القائم، والكتابة ليست ذرّية | بقاء توكن قديم على القرص بعد التجديد، أو خطر تلف الملف |
| **P0** | إعدادات المشروع لا توفّر Sticky IP مخصصاً وغير مشترك لكل حساب | عدم استيفاء سياسة `AGENTS.md` ومنع P5-3 حتى توفّره |
| **P1** | تصنيف المطر يستنتجه السوكت من `remainTime <= 0` | إرسال مسار المطر بدلاً من مسار الاستلام العادي لحقيبة مفتوحة عادية |
| **P1** | `packet_id` يدخل `claimed_ids` قبل نجاح الاستلام | فقد فرصة الاستلام نهائياً بعد فشل عابر، مع `ClaimResult.total_coins == 0` ودون قيد مالي صفري |
| **P1** | `AccountPool.load()` قد يضم `bot_test` إلى pool الإنتاجي | نشاط اختبار غير مقصود وخلط في عدّ الأسطول |
| **P1** | جدول الأرباح بلا مفتاح idempotency أو event receipt | تضارب أو ازدواج في التقارير المالية عند إعادة المحاولة |
| **P1** | عميل السوكت يحتفظ بتوكن الالتقاط وقت الإنشاء | فشل المصادقة بعد تجديد HTTP أو بعد العزل |
| **P1** | متغيرات البيئة تُخزّن كنصوص خام | قيم مثل `false` و`0` تصبح truthy داخل الكود |
| **P1** | فشل عام في الخدمة قد يعزل كل الحسابات | انقطاع مفاجئ للأسطول بسبب خادم أو شبكة مؤقتة |
| **P2** | الماسح قد يصنع مئات من الطلبات في الدورة السريعة | ضغط غير ضروري، تكلفة أعلى، ومعدل نجاح أقل بسبب الضغط |
| **P2** | لا توجد لوحة KPI اقتصادية تشغيلية دقيقة | صعوبة معرفة أي مسار يحقق صافي ربح حقيقي |
| **P2** | لا يوجد اختبار load/soak حقيقي لـ30 حساباً | لا يجوز وصف المشروع بأنه جاهز إنتاجياً، ولا ادعاء إثبات الإنتاجية أو الذاكرة، قبل هذا الاختبار |

**القرار المقترح:** اعتُمد التقرير، وأُنجز توحيد V4 ولوحة FastAPI في `v2.1.0`. تُنفذ الآن إصلاحات P0 وP1 المتبقية تدريجياً، ثم P5-3. لا يُنصح بتوسيع الأسطول قبل معالجة P0 وP1، ولا يُنصح بإطلاق أي واجهة عامة قبل إضافة المصادقة. وتوفير Sticky IP مخصص وغير مشترك لكل حساب شرط سابق لا يُعدّل إلا باستثناء رسمي وتعديل موثق لـ`AGENTS.md`.

---

## 2. هدف المراجعة ومعايير الحكم

### 2.1 الهدف

الهدف ليس زيادة عدد النداءات فقط، بل تعظيم **صافي الربح الموثوق لكل وحدة موارد** مع الحفاظ على:

1. هوية الحساب والجهاز والجلسة ثابتة.
2. اتصال egress ثابت عبر Sticky IP مخصص لكل حساب وغير مشترك، على وفق سياسة `AGENTS.md`؛ أي اتصال مباشر أو مشترك استثناء يحتاج تعديلاً موثقاً لـ`AGENTS.md` ولا يُعد بديلاً مقبولاً.
3. احترام شروط الخدمة والحدود التي يحددها مزود الخدمة.
4. عدم تنفيذ fake engagement أو تلاعب غير موثق بعدد النقرات أو الرسائل.
5. عدم مشاركة الحساب بين عمليتي تشغيل، وعدم تشغيل نسختين من المنسق.
6. قابلية القياس: كل ربح يجب أن يكون قابلاً للتتبع والمطابقة مع رصيد الحساب وسجل السيرفر.

### 2.2 معيار “عدم الكشف”

لا يستطيع الكود وحده أن يضمن “عدم الكشف”. المعيار الصحيح هو **تقليل قابلية كشف الأنماط غير الطبيعية** من خلال:

- الالتزام بالحدود واستخدام rate limiting قائم على الميزانية.
- منع تعارض الحسابات والنشاط المكرر.
- تثبيت هوية الجهاز والجلسة والإخراج.
- عدم اختلاق نشاط غير لازم.
- استخدام بيانات حقيقية قابلة للتسوية والمطابقة.

لا يوصى بأي تدوير عشوائي للبصمة أو User-Agent، ولا بتدوير الحساب بين الأجهزة، ولا بمحاكاة مستخدمين اصطناعي، ولا بتجاوز حماية مزود الخدمة.

### 2.3 خارج النطاق

- فتح ألعاب الحظ المستبعدة رسمياً (`Circus Slot` و`Fishing Era`).
- تجاوز rate limits أو WAF أو challenge systems.
- اختلاص حقائب غير مؤهلة أو زيادة النقرات بصناعي لمجرد تضخيم الرقم.
- تعديل كود التشغيل ضمن هذا الـ PR.

---

## 3. منهجية المراجعة والأدلة

### 3.1 ما تم فحصه

- مسار اكتشاف الغرف وتحويلها إلى `RoomCandidate`.
- ترتيب الطابور، تخصيص الكتائب، الدخول والخروج، وحالات الاستلام.
- إدارة الحسابات والعزل والفحص الصحي وHot-Reload.
- تجديد التوكن وحفظه في الذاكرة وSQLite والملفات.
- عميل HTTP وسياسة retries، وقاطع الدائرة، عميل السوكت.
- معاملات SQLite ومخزن الأرباح.
- مسارات FastAPI وإدارة العمليات من اللوحة.
- تحويل الإعدادات ومتغيرات البيئة، وDocker Compose.
- خارطة الطريق الحالية ومبدأ ثبات الهوية في `AGENTS.md`.

### 3.2 الاختبارات الأساسية

على نقطة الأساس نفسها:

```text
.venv/bin/python -m pytest -o addopts='' -q
=> 426 passed, 16 subtests passed, 1 warning

.venv/bin/python -m compileall -q src tests
=> success (no output)
```

هذا يثبت نجاح اختبارات الوحدة والتكامل الحالية، لكنه **لا يثبت** قابلية التوسع أو سلامة التشغيل على 30 حساباً؛ إذ لا يوجد اختبار حمل وتشغيل مطول (load/soak) حقيقي.

### 3.3 إعادات إنتاج محلية أثناء المراجعة

| السيناريو | النتيجة المرصودة | الملف/المجال |
|---|---|---|
| معاملتان متزامنتان على اتصال SQLite المشترك | `OperationalError: cannot start a transaction within a transaction` | `src/infrastructure/database/db_manager.py` |
| تجديد token والحفظ في `accounts.json` | القيمة القديمة بقيت في الملف | `src/infrastructure/client/base_client.py::_persist_token_to_files` |
| HALF_OPEN مع `half_open_max_calls=1` | السماح بنحو 20/20 طلباً قبل إثبات التعافي | `src/utils/circuit_breaker.py::can_execute` |
| توزيع كتيبتين | الحساب نفسه دخل غرفتَي مطر متزامنتين | `src/services/sniper_service.py` |
| `NIKO_SOCKET__ENABLED=false` | القيمة النصية أصبحت truthy | `config/settings.py` |
| حقيبة عادية مفتوحة حالياً | صُنّفت `is_rain=True` | `src/infrastructure/socket/event_dispatcher.py` |
| فشل receive | بقي `packet_id` داخل `claimed_ids` و`ClaimResult.total_coins == 0`، دون صف earnings صفري | `src/services/sniper_service.py::_claim_packet` |

---

## 4. الحالة الحالية: نقاط قوة يجب الحفاظ عليها

| المكوّن | نقطة القوة | ملاحظة المراجعة |
|---|---|---|
| العميل غير المتزامن | `curl_cffi`/`httpx` مع `asyncio` | مسار مناسب للتحمل غير المتزامن |
| التشفير | AES/MD5 داخل `asyncio.to_thread` | لا يحجب event loop |
| بنية الأحداث | Scanner Producer → PriorityQueue → Sniper Consumer | مناسب لقياس وتحسين العائد لكل طلب |
| SQLite | WAL وforeign keys | المبدأ جيد، لكن إدارة الاتصال تحتاج إصلاحاً |
| التوقيت | مزامنة وقت السيرفر و`PrecisionTimer` | لا ينبغي تخفيض الدقة لزيادة عدد النداءات |
| الاتصال | TCP/TLS warm-up قبل الفتح | يحسن فرصة النجاح إذا لم يُستهلك النطاق الترددي أو ازدحم الشبكة بسبب الحركة الزائدة |
| الهوية | Device Fingerprint Binding ثابت | يتفق مع `AGENTS.md`؛ لا يُنصح بتدويره |
| التوكن | تجديد تلقائي عند `4001` | يحتاج مصدر توكن حي للسوكت وحفظاً ذرياً |
| الاختبارات | 426 اختباراً ناجحاً | تغطي منطقاً واسعاً، لا ضغطاً تشغيلياً حقيقياً |

### 4.1 لقطة إعداد الأسطول وقت المراجعة

اللقطة التالية مأخوذة من الملفات المحلية وقت المراجعة، ولا تتضمن أي tokens أو معرّفات حساسة:

| البند | القيمة المرصودة | الدلالة |
|---|---:|---|
| إجمالي الحسابات في `accounts.json` | 11 | لقطة عددية قابلة للتغير |
| الحسابات المفعّلة في `accounts.json` | 11 | منها `bot_test`؛ و`AccountPool.load()` يحمّله حالياً لأنه لا يستثني حسابات الاختبار |
| حسابات تشغيلية غير اختبارية | 10 | العدد المتوقع للعمليات بعد استبعاد `bot_test` صراحةً |
| معرّفات الأجهزة | 11 معرفاً فريداً | لا يوجد تعارض device id في اللقطة |
| حسابات تحتوي على inline proxy داخل الملف | 0 | لا يوجد proxy account-level في الملف |
| `proxies.enabled` | `false` | لا تُظهر إعدادات المشروع عزل عنوان الخروج لكل حساب |
| `proxies.strict_mode` | `false` | يسمح بالاتصال المباشر عند غياب proxy صالح |
| `fingerprint.binding_enabled` | `true` | يتفق مع سياسة ثبات بصمة الحساب |

الملف يعلن 11 حساباً مفعّلاً، أحدها `bot_test`. ويشترط `AccountPool.load()` مجرّد قيمة `enabled`، بينما يستثني `sync_new_accounts()` أسماء `bot_test`؛ لذلك قد يدخل pool الإنتاجي 11 حساباً بدل 10 حسابات تشغيلية. عالج ذلك في البند P1-10.

كما لا تُظهر إعدادات المشروع عنوان خروج مخصصاً وغير مشترك لكل حساب. هذه لقطة إعداد وليست إثباتاً لتكوين النشر الفعلي. توفير Sticky IP مخصص وغير مشترك لكل حساب شرط سابق إلزامي لـP5-3 عملاً بسياسة `AGENTS.md`. ولا يجوز معالجة غياب هذا الشرط بتدوير عشوائي؛ بل بفصل ثابت وموثوق. وأي اتصال مباشر أو مشترك يحتاج استثناءً رسمياً وتعديلاً موثقاً لـ`AGENTS.md` من قائد التقنية، لا مجرد قرار قبول مخاطر داخل هذا التقرير.

---

## 5. لوحة الأولويات وتتبع قضايا التنفيذ (Post-v2.1.0 Issues Mapping)

> **تحديث المتابعة بعد إصدار v2.1.0 (`8ed0100`):** أُعيد التحقق الميداني الكامل من جميع البنود ضد الكود الحي، وتوليد مهام GitHub مستقلة لكل بند وفق خطة المعالجة المعتمدة:

### 5.1 P0 — حماية، ملكية، وسلامة بيانات

| # | القضية (Issue) | الحالة بعد v2.1.0 | المهمة | الملف/المجال الرئيسي | سبب الأولوية |
|---|---|---|---|---|---|
| P0-1 | [#29](https://github.com/MrwanOne/ni_clean/issues/29) | 🔴 مفتوح | حماية Dashboard وWebSocket وCORS | `src/api/main.py` | المسارات تتحكم بالحسابات والتسجيل والعمليات |
| P0-2 | [#35](https://github.com/MrwanOne/ni_clean/issues/35) | 🟡 جزئي (بانتظار قفل PID) | Coordinator V4 كنداء تشغيل وحيد مع قفل أسطول OS | `run_coordinator_v4.py`, `src/api/routes/process.py` | منع تشغيل نسختين بالتوازي من CLI/Docker |
| P0-3 | [#41](https://github.com/MrwanOne/ni_clean/issues/41) | 🔴 مفتوح | حجز AccountLease حصري | `src/domain/account_pool.py`, `src/services/sniper_service.py` | يمنع تواجد الحساب في غرفتين |
| P0-4 | [#30](https://github.com/MrwanOne/ni_clean/issues/30) | 🔴 مفتوح | عزل اتصالات SQLite لكل معاملة داخل العملية | `src/infrastructure/database/db_manager.py` | يمنع فقد التسجيلات وتعارضات المعاملات |
| P0-5 | [#36](https://github.com/MrwanOne/ni_clean/issues/36) | 🔴 مفتوح | Rate limiting + معالجة `429` و`Retry-After` | `src/infrastructure/client/base_client.py` | يمنع الانتفاعات وحظر الحسابات |
| P0-6 | [#42](https://github.com/MrwanOne/ni_clean/issues/42) | 🔴 مفتوح | تصنيف idempotency ومنع التكرار الأعمى | `src/infrastructure/client/base_client.py` | يمنع تكرار receive/write عند فقد الرد |
| P0-7 | [#37](https://github.com/MrwanOne/ni_clean/issues/37) | 🟡 جزئي (بانتظار الكتابة الذرية) | حفظ token ذرّي (`fsync + os.replace`) | `src/infrastructure/client/base_client.py` | يمنع تلف ملف الحسابات عند الانهيار المفاجئ |
| P0-8 | [#34](https://github.com/MrwanOne/ni_clean/issues/34) | ❓ قرار Tech Lead | Sticky IP مخصص لكل حساب (توفير أو استثناء موثق) | `config/settings.yaml`, `AGENTS.md` | استيفاء سياسة `AGENTS.md` وحارس P5-3 |

### 5.2 P1 — دقة الجمع والمحاسبة

| # | القضية (Issue) | الحالة بعد v2.1.0 | المهمة | الملف/المجال الرئيسي | النتيجة |
|---|---|---|---|---|---|
| P1-1 | [#38](https://github.com/MrwanOne/ni_clean/issues/38) | 🔴 مفتوح | تصنيف صريح للمطر ببروتوكول السوكت | `src/infrastructure/socket/event_dispatcher.py` | مسار receive صحيح للحقائب العادية المفتوحة |
| P1-2 | [#43](https://github.com/MrwanOne/ni_clean/issues/43) | 🔴 مفتوح | آلة حالات دورة حياة الاقتناص (RESERVED/CLAIMING) | `src/services/sniper_service.py` | عدم فقدان الحقيبة نهائياً عند فشل عابر |
| P1-3 | [#44](https://github.com/MrwanOne/ni_clean/issues/44) | 🔴 مفتوح | مفتاح Idempotency للأرباح وتسوية السجلات | `src/infrastructure/database/repositories.py` | منع تكرار قيود الأرباح واكتشاف الفروقات |
| P1-4 | [#39](https://github.com/MrwanOne/ni_clean/issues/39) | 🔴 مفتوح | مزود توكن حي (`token_provider`) للسوكت | `src/services/coordinator_v4.py`, `socket_client.py` | استعادة اتصال السوكت تلقائياً بعد التجديد |
| P1-5 | [#31](https://github.com/MrwanOne/ni_clean/issues/31) | 🔴 مفتوح | تحويل الأنواع الصريح لمتغيرات البيئة | `config/settings.py` | تفسير سليم للقيم المنطقية والعددية |
| P1-6 | [#45](https://github.com/MrwanOne/ni_clean/issues/45) | 🟡 جزئي (بانتظار عزل 429/5xx) | نطاق عزل الحسابات الصحي (تجميد مؤقت للـ 429) | `src/domain/account_pool.py` | عدم شل الأسطول بأكمله عند أعطال الخادم |
| P1-7 | [#40](https://github.com/MrwanOne/ni_clean/issues/40) | 🔴 مفتوح | حجز slot ذري لحالة HALF_OPEN في قاطع الدائرة | `src/utils/circuit_breaker.py` | طلب تجريبي واحد فقط لمنع سحق الخادم المتعافي |
| P1-8 | [#46](https://github.com/MrwanOne/ni_clean/issues/46) | 🔴 مفتوح | بوابة سياسة الرسائل التلقائية (افتراضياً معطلة) | `src/services/sniper_service.py` | الالتزام بالقواعد وعدم توليد نشاط اصطناعي |
| P1-9 | [#47](https://github.com/MrwanOne/ni_clean/issues/47) | 🟡 جزئي (إزالة الثوابت الصلبة) | قراءة نقرات المطر من الإعدادات حصراً | `src/services/sniper_service.py` | نقل `randint(58, 78)` إلى `settings.yaml` |
| P1-10 | [#32](https://github.com/MrwanOne/ni_clean/issues/32) | 🟡 جزئي (فلترة مسار load) | استبعاد حسابات الاختبار من التحميل الأولي | `src/domain/account_pool.py` | منع دخول `bot_test` في الأسطول الإنتاجي |

### 5.3 P2 — الأداء والاقتصاد وP5-3

| # | القضية (Issue) | الحالة بعد v2.1.0 | المهمة | الهدف |
|---|---|---|---|---|
| P2-1 | [#48](https://github.com/MrwanOne/ni_clean/issues/48) | 🔴 مفتوح | سقف ميزانية طلبات المسح (Request Budget) | خفض الطلبات غير المفيدة مع الحفاظ على الغرف الطازجة |
| P2-2 | [#49](https://github.com/MrwanOne/ni_clean/issues/49) | 🔴 مفتوح | التقييم الاقتصادي لترتيب المرشحين | تفضيل الحقائب ذات العائد الصافي الأعلى مقارنة بالتكلفة |
| P2-3 + P2-4 | [#50](https://github.com/MrwanOne/ni_clean/issues/50) | 🔴 مفتوح | مؤشرات الأداء اللحظية (Observability & Metrics API) | مراقبة p95، معدل 429، الأرباح، وفروقات المحفظة |
| P2-5 | [#51](https://github.com/MrwanOne/ni_clean/issues/51) | 🔴 حارس P5-3 | اختبار الإجهاد والمحاكاة لـ 30 حساباً لمدة 60 دقيقة | التحقق الشامل من انعدام التضارب قبل التوسع |
| P2-6 | [#33](https://github.com/MrwanOne/ni_clean/issues/33) | 🟡 جزئي (تنظيف 7 أسطر) | استبدال `print` الداخلي في `SniperService` بـ `logger` | الالتزام الصارم بمعايير الكود في AGENTS.md |

---

## 6. تفاصيل P0

### P0-1 — Dashboard بلا مصادقة

**الدليل**

- `src/api/main.py` يفعّل `CORSMiddleware` بـ`allow_origins=["*"]` و`allow_credentials=True`.
- لا توجد طبقة Auth أو API key dependency على المسارات.
- المسارات تشمل `register` و`extractor` و`process` و`chat` و`profile` و`contacts`.
- `docker-compose.yml` ينشر المنفذ `5050:5050` على المضيف.

**الأثر**

أي طرف يستطيع الوصول إلى المنفذ قد يجرّب التسجيل، استخراج التوكن، تشغيل بوت، إرسال رسائل، أو قراءة بيانات الحسابات. هذا لا يهدد الكسب فقط، بل قد يعرّض الحسابات نفسها.

**التوصية**

1. إضافة مصادقة إلزامية إلى جميع مسارات API الحساسة، بما فيها WebSocket.
2. تقييد CORS إلى origins معتمدة، وعدم الجمع بين wildcard وcredentials.
3. في VPS: ربط الخدمة بـ`127.0.0.1` أو شبكة داخلية، واستخدام reverse proxy مع TLS ومصادقة وfirewall.
4. إبقاء health check العام minimal فقط، أو حمايته إذا كشف تفاصيل تشغيل.
5. إضافة اختبارات: طلب بلا credential = 401/403، وWebSocket بلا مصادقة يُرفض.

**معيار القبول**

- لا توجد نقطة API أو WebSocket حساسة تعمل بلا credential صالح.
- لا يظهر `Access-Control-Allow-Origin: *` مع credentials.
- فحص خارجي من شبكة غير موثوقة لا يصل إلى وظائف الإدارة.

### P0-2 — نقطة تشغيل واحدة للأسطول

> **تحديث v2.1.0:** مسار FastAPI أصبح يشغّل V4، وأصبح المدخل القديم غلاف توافق. المتبقي هو منع V4 ثانٍ بين CLI وDashboard وDocker عبر fleet lock عابر.

**الدليل (لقطة المراجعة الأصلية)**

- `src/api/routes/process.py` يشغل `niko_coordinator.py` عند `type=coordinator`.
- Docker يشغل `run_coordinator_v4.py` في خدمة `coordinator`.
- الحماية في route محصورة في متغير process داخل عملية Dashboard؛ ولا ترى عملية Docker أو CLI.
- `docker-compose.yml` يحذر من تشغيل V4 محلياً بالتوازي، لكن حماية process route لا تفرض ذلك.

**الأثر**

الحساب نفسه قد يجمع بعينين في نفس الوقت، ويستهلك request budget مرتين، ويظهر في غرفتين. هذا يفسد قياس الربح ويزيد قابلية الكشف.

**التوصية**

- اعتماد `run_coordinator_v4.py` كنمط تشغيل وحيد.
- تحويل `niko_coordinator.py` إلى compatibility wrapper ينفّذ V4، دون حفظ محرك قديم موازٍ.
- إضافة fleet-wide OS/file lock يحمل account-set hash وPID ووقت البدء.
- تغيير route التشغيل إلى V4، مع منع البدء إذا كان lock محجوزاً.
- في systemd/Docker، جعل المنسق الخدمة الوحيدة التي تملك الحسابات؛ Dashboard واجهة تحكم فقط.

**معيار القبول**

- تشغيل محلي ثانٍ يفشل برسالة واضحة قبل فتح أي جلسة.
- لا يمكن وجود V3 وV4 معاً على نفس `accounts.json`.
- اختبار تكامل يثبت وجود نسخة Coordinator واحدة فقط.

### P0-3 — AccountLease بدل قائمة استثناءات

**الدليل**

- `AccountPool.get_squad()` يستثني أسماء الحسابات المشغولة، لكنه لا يحجز الحساب بشكل ذري.
- في مسار المطر، يطلب `sniper_service.py` كتيبة ثانية بـ`exclude=None` عند عدم كفاية الحسابات، ما يسمح باستعارة حساب مشغول.
- `claimed_ids` يمنع تكرار معرّف الحقيبة، لكنه لا يمنع حساباً واحداً في غرف متعددة.

**التوصية**

إضافة `AccountLease` واضح:

```text
acquire(account, room_id, purpose, ttl) -> lease | unavailable
release(lease)
renew(lease)
```

- الحجز يكون ذرياً تحت lock واحد في Coordinator domain.
- لا يُسمح لحساب بأن يدخل غرفة ثانية قبل release().
- TTL يمنع بقاء الحجز إذا وقع استثناء.
- في المطر، إذا لم تتوفر حسابات حرة، يُحجز الغرفة أو العملية فقط، ولا يُستعار حساب مشغول.

**معيار القبول**

اختبار ضغط يثبت أن كل حساب نشط يمتلك `active_leases <= 1` في كل لحظة، ولا يدخل غرفتين.

### P0-4 — SQLite: WAL لا يعالج مشاركة connection داخل العملية

**الدليل**

- `DatabaseManager` singleton يحتفظ بـ`sqlite3.Connection` واحدة مع `check_same_thread=False`.
- `transaction()` ينفذ `BEGIN` على الاتصال نفسه.
- عدة coroutines تستدعي repository داخل `asyncio.to_thread` بالتوازي.
- `connection()` تستدعي `rollback()` على الاتصال المشترك عند exception من أي thread.
- في نقطة الأساس، لم تميّز `docs/deployment_vps.md` و`docs/architecture_plan.md` بين التزامن عبر عمليات أو اتصالات منفصلة، ومشاركة connection واحدة داخل العملية؛ صُححت في هذا PR لبيان حدود كل حالة.

**الأثر**

WAL يسمح بقراءات/كتابات متزامنة عبر **عمليات أو اتصالات متعددة**، ومن ثم تبقى مشاركة ملف قاعدة البيانات بين Dashboard وCoordinator مدعومة. الخلل هنا داخل العملية الواحدة: `DatabaseManager` يعيد استخدام connection نفسها عبر threads المتوازية، وWAL لا يسمح بمعاملتين متداخلتين عليها. كما أن rollback من thread قد يلغي معاملة thread آخر.

**التوصية**

- جعل كل transaction داخل العملية تعمل على connection مستقلة، مع WAL و`busy_timeout` وforeign keys.
- الإبقاء على مشاركة ملف WAL بين عمليات Dashboard وCoordinator، لكل عملية connection مستقلة.
- أو استخدام DB writer queue/worker واحد للمعاملات الكتابية داخل العملية.
- ضبط ذاكرة التخزين المؤقت على ميزانية التطبيق كاملة، لا `64 MB` لكل اتصال مستقبلي.
- عدم nesting لـ`transaction()`؛ كل repository transaction مستقلة.
- إضافة migration/index plan قبل تعديل schema.

**معيار القبول**

- اختبار 30 writers متزامنين داخل عملية واحدة لمدة محددة بلا `transaction within a transaction` أو `database is locked`.
- تظل مشاركة ملف WAL بين Dashboard وCoordinator مدعومة، مع بقاء connection كل عملية مستقلة عن connection العملية الأخرى.
- crash test لا يترك earning جزئية.
- p95/p99 لكتابة earning ومقارنة balance reconciliation متاحة.

### P0-5 — Rate limiting ومعالجة 429

**الدليل**

- `AsyncNikoClient._post()` لا يفحص HTTP status ويتجاهل `429` و`Retry-After`.
- لا يوجد rate limiter عام للحساب أو endpoint في `src/infrastructure/client`.
- خدمة Telegram تطبق فاصلاً ثابتاً بين الرسائل فقط، ولا تعالج `429` أو `Retry-After`؛ لذلك لا تعد rate limiter عاملاً ولا تحمي API الأساسي.

**التوصية**

- خزان tokens لكل حساب مع ميزانية مشتركة لكل حساب وبروكسي، وحدود قابلة للضبط لكل endpoint.
- كشف `429` قبل decrypt/body parsing، واحترام `Retry-After` إن وُجد.
- retries محدودة مع jitter، وتسجيل headers المطلوبة دون أسرار.
- عدم retry على request burst؛ خفض الضغط فعلياً.

**معيار القبول**

- dry-run لا ينتج request burst غير محدود.
- عند محاكاة 429، يتوقف العميل حتى `Retry-After`/cooldown ولا يعيد الطلب فوراً.
- metric واضح: requests/min لكل حساب ولكل endpoint.

### P0-6 — retries للعمليات غير idempotent

**الدليل**

`AsyncNikoClient.call()` يعيد المحاولة عند حدوث استثناء اتصال في جميع الدوال، ومنها `receiveRoomRedPacket` و`submit_rain`؛ وهي عمليات قد ينجح فيها الطلب ثم تضيع الاستجابة.

**التوصية**

- تصنيف الدوال إلى `read_only` و`idempotent_write` و`non_idempotent_write`.
- القراءة: retry محدود.
- غير الـidempotent: لا blind retry؛ عند عدم اليقين نستعلم عن النتيجة أو نستخدم server receipt/event id قبل أي محاولة أخرى.
- تسجيل correlation id بين request وresponse وearning.

**معيار القبول**

- fault injection بعد وصول الطلب وقبل وصول response لا ينشئ receive/write مكرراً.
- كل retry reason وcount ظاهر في logs/metrics.

### P0-7 — حفظ token ذرّي

**الدليل**

`_persist_token_to_files()` يتعامل مع root list، بينما root dict الفعلي يستخدم `accounts` كdict. في حالة dict-current يفشل `acc.get(...)` ويُبتلع الاستثناء، فيبقى token القديم.

**التوصية**

- support كامل للشكلين dict/list، واختبار fixtures لكلاهما.
- كتابة إلى temp file + `fsync` + `os.replace` لضمان atomic replacement.
- في طلب الدمج الخاص بتنفيذ حفظ التوكن، يقتصر تغيير بنية الملف على إضافة رقم إصدار وبصمة للبيانات، من دون تسجيل أي أسرار.
- ترتيب واضح: الذاكرة → SQLite → session store → accounts file، مع recovery عند فشل أي طبقة.

**معيار القبول**

- بعد refresh + process restart، يستخدم العميل التوكن الجديد.
- اختبار الكتابة المتزامنة لا يترك `accounts.json` تالفاً.
- لا يظهر token كامل في logs أو exceptions.

### P0-8 — Sticky IP مخصص وغير مشترك لكل حساب

**الدليل**

- `AGENTS.md` تشترط Sticky IP مخصصاً لكل حساب، دون مشاركة أو تدوير بين الحسابات.
- لقطة المشروع الحالية تستخدم `proxies.enabled=false` و`proxies.strict_mode=false`، ولا تحتوي الحسابات على proxy account-level.
- لذلك لا يمكن إثبات أن الحسابات تملك عناوين خروج مخصصة ومستقرة، وقد تتشارك عنوان المضيف.

**التوصية**

- تخصيص Sticky IP مستقل وثابت لكل حساب قبل P5-3، وربطه صراحةً باسم الحساب.
- تفعيل `strict_mode` بعد اكتمال التهيئة لمنع الاتصال المباشر بالخطأ.
- تسجيل العلاقة بين الحساب وproxy والعنوان الفعلي دون كشف credentials.
- عدم تدوير العنوان أو البروكسي بين الحسابات، وعدم استخدام مشاركة account-level.
- إذا كان الاتصال المباشر أو المشترك مطلباً تشغيلياً، فيُعتمد كاستثناء رسمي مع تعديل `AGENTS.md`؛ لا يكفي توثيقه في هذا التقرير.

**معيار القبول**

- لكل حساب تشغيلي proxy مخصص وغير مشترك، مع عنوان خروج ثابت عبر إعادة التشغيل.
- يمنع `strict_mode` أي اتصال مباشر عند غياب proxy صالح.
- لا يمكن أن يستخدم حسابان إعداد proxy نفسه.
- يوجد سجل تحقق يثبت ربط الحساب بعنوان الخروج دون كشف proxy credentials.

---

## 7. تفاصيل P1

### P1-1 — لا تستنتج المطر من العداد فقط

`event_dispatcher.py` يعتبر الحقيبة مطراً إذا `remainTime <= 0 && gold > 0`. لكن حقيبة عادية فتحت الآن قد تحقق الشرط نفسه.

**التوصية**

- استخدام type صريح من payload/endpoint: وجود `redPacketRain` أو event type معتمد.
- في fallback، لا تستخدم time=0 وحده؛ اربطه بـcondition/operation endpoint.
- إضافة fixtures من protocol docs لا قيم اصطناعية فقط.

**معيار القبول**

- حقيبة active مفتوحة عادياً تستخدم `receive_packet`.
- مطر حقيقي يستخدم `submit_rain`/المسار المخصص فقط.
- regression tests للتصنيفين.

### P1-2 — لا تُعلن claim قبل نجاحه

`_claim_packet()` يضيف `packet_id` إلى `claimed_ids` قبل أول receive. لذلك فإن الفشل بعد دخول هذا المسار يترك الحقيبة محجوبة، ويكون `ClaimResult.total_coins == 0`، ولا ينشئ هذا المسار قيد earnings بقيمة صفر.

ويجب فصل ذلك عن فشل توزيع الكتيبة: إذا لم تتوفر حسابات قبل استدعاء `_claim_packet()`، لا تُحجز الحقيبة في المحاولة الأولى. لكنها تُضاف إلى `claimed_ids` بعد فشل ثانٍ أو إذا انتهت صلاحيتها (`open_in <= 0`).

**التوصية**

دورة حياة واضحة:

```text
DISCOVERED -> RESERVED -> CLAIMING -> CLAIMED | EXHAUSTED | FAILED_RETRYABLE | FAILED_TERMINAL
```

- `RESERVED` يمنع معالجتين متزامنتين للحقيبة نفسها.
- `CLAIMED` ينتقل بعد نتيجة مؤكدة.
- `FAILED_RETRYABLE` يحمل backoff وattempts محدودة.
- `FAILED_TERMINAL` يمنع تكرار غير مفيد.
- يُعزل فشل توزيع الكتيبة عن فشل الاستلام، ولكل منهما backoff وحالة مستقلة.
- TTL لمسح الحالات stale.

**معيار القبول**

- فشل الاستلام الأول يعيد المحاولة وفق السياسة، ولا يدخل backoff بلا سبب.
- فشل التوزيع الأول يبقى قابلاً لإعادة المحاولة، بينما يصبح فشل التوزيع الثاني أو انتهاء الحقيبة حالة terminal صريحة.
- لا يمكن أن يتنافس مساران على معرّف الحقيبة نفسه، ولا ينشأ قيد earnings بقيمة صفر من تعذر الاستلام.
- packet outcome dashboard يعرض الحالة والنتيجة.

### P1-3 — Idempotency للأرباح

`EarningsRepository.create()` ينفذ INSERT بلا unique key أو receipt. كما أن `_record_earning` يزيد الذاكرة قبل نجاح DB write.

**التوصية**

- إضافة `claim_event_id` أو server receipt id إن توفر.
- إذا لم يتوفر receipt، لا تفترض أن `(bot, packet)` فريد؛ قد تكون عدة حصص لنفس البوت. استخدم deterministic attempt/event key، ثم reconciliation.
- فصل `ledger entry` عن `session aggregate`.
- بعد كل نافذة، مطابقة earnings مع balance deltas وكشف differences.

**معيار القبول**

- إعادة معالجة نفس receipt لا تضيف صفاً ثانياً.
- deferred write failure يعيد المحاولة دون ضياع earnings.
- تقرير session وledger متوافقان بعد reconciliation.

### P1-4 — Socket يحتاج token provider

`CoordinatorV4.setup()` ينشئ `NikoSocketClient` بقيمة `scout.token` وقت الإنشاء. تجديد HTTP يغير `scout.token`، لكنه لا يغير `socket_client.token`.

**التوصية**

- تمرير `token_provider` callable بدل token snapshot.
- عند auth error/expired code، تجديد token ثم re-auth/reconnect.
- إيقاف socket/rebind scout إذا أصبح معزولاً.
- logging يمنع كشف token.

**معيار القبول**

- بعد refresh token يظل socket متصلاً أو يعيد المصادقة بنجاح.
- expired token لا يدخل reconnect loop لا نهائي.

### P1-5 — typed settings

`config/settings.py` يكتب environment overrides كنصوص خام. لذلك تُعامل `"false"` و`"0"` على أنها قيم truthy.

**التوصية**

- coercion واعي بالنوع اعتماداً على schema أو النوع الحالي في YAML.
- reject invalid values بدل silent conversion.
- tests لكل bool/int/float/list/string.
- طباعة config sanitized عند startup.

**معيار القبول**

`NIKO_SOCKET__ENABLED=false` يوقف socket فعلياً، و`0` لا يفعّل المسار.

### P1-6 — لا تعزل كل الحسابات عند فشل مشترك

`check_bot_health()` يعزل الحساب عند auth error، لكن عند generic failure أو 5xx أو 429 قد يسجل `unhealthy` أو `health_exception` ويعزل كامل الأسطول إذا تكرر الخطأ.

**التوصية**

تصنيف:

- account-specific auth invalid → عزل هذا الحساب.
- 429 → cooldown مع respect for Retry-After، بلا عزل.
- في أعطال 5xx أو الشبكة المشتركة: قاطع دائرة وتهدئة عامان، دون عزل الأسطول بأكمله.
- business account restriction → عزل الحساب فقط.

**معيار القبول**

محاكاة 429/503 لا تقلل active accounts إلا وفق threshold معتمد وموثق.

### P1-7 — HALF_OPEN slot محجوز مسبقاً

`can_execute()` لا يحجز probe slot؛ `_half_open_calls` يزيد فقط بعد success. لذلك تمر عدة طلبات عبر فحص الحالة معاً.

**التوصية**

- حجز slot بشكل ذري داخل `can_execute()` أو عبر دالة `_try_acquire_probe()`.
- success closes breaker؛ failure reopens؛ probe لا يتكرر.
- thread-safety محفوظة.

**معيار القبول**

مع `half_open_max_calls=1` لا يتجاوز عدد طلبات الاختبار المنفذة القيمة 1.

### P1-8 — لا تستخدم نشاطاً اصطناعياً لتحفيز الحقيبة

**الدليل**

`src/services/sniper_service.py` يستخدم قائمة `NATURAL_MESSAGES` ويختار منها رسالة عشوائية لكل حساب في مسار حقائب `condition=2`. يرسل scout رسالة واحدة أولاً، ثم يرسل كل حساب في بقية الكتيبة رسالة عشوائية إضافية ما لم يُضبط `exhausted_event` بسبب استنفاد الحقيبة. تسمية الرسالة “طبيعية” لا تجعل نشاطاً مولّداً تلقائياً نشاطاً صادقاً.

**التوصية**

- السماح فقط بالرسالة الدنيا التي تتطلبها قاعدة الخدمة صراحةً لحقيبة شرعية، على أن تكون مناسبة للسياق ومعتمدة مسبقاً من مشغّل الحساب.
- عدم إضافة رسائل مطبوعة أو استخدام عدة حسابات لتضخيم المشاركة إذا لم تشترط قواعد الخدمة ذلك.
- توثيق سياسة الرسائل في كل deployment، واحترام قيود مزود الخدمة.
- قياس conversion لشرط الرسالة قبل السماح بمشاركة أكثر من حساب واحد في الحقيبة نفسها.

**معيار القبول**

- لا تُرسل رسالة آلية دون معيار نشاط معتمد وموثق.
- الرسائل المرسلة تطابق سياق الغرفة والشرط المعلن، وتقتصر على الحد الأدنى المطلوب.
- لا تستمر حسابات أخرى في الإرسال إلا إذا سمحت دلالات البروتوكول بذلك ولم يُسجل استنفاد من scout.

### P1-9 — راجع دلالات نقرات المطر والاستلام المتكرر

**الدليل**

- مسار المطر في V4 يختار عدد clicks عشوائياً بين 58 و78 لكل حساب.
- القيم مثبتة مباشرة في `src/services/sniper_service.py`، بينما `config/settings.yaml` يحتوي `rain_min_clicks` و`rain_max_clicks`؛ وهذا يخالف قاعدة `AGENTS.md` بأن الثوابت يجب أن تكون في الإعدادات.
- `double_recv` يرسل حتى ثمانية استلامات إضافية للحساب نفسه.

**التوصية**

- مقارنة السلوك ببروتوكول الخدمة وشروطها قبل تعديل الحجم.
- نقل حدود clicks إلى `config/settings.yaml` واستخدامها في V4، مع validation صريح.
- إرسال قيمة clicks التي تعكس الإجراء الفعلي فقط، وعدم تضخيمها لإيهام الخادم.
- إبقاء double receive مسموحاً فقط إذا كان جزءاً طبيعياً من آلية الخدمة؛ وإلا تعطيله حتى مراجعة الأثر.
- قياس العائد الصافي مقابل load لكل click policy.

**معيار القبول**

- لكل policy معتمدة اختبار يثبت دلالة clicks وعدد الاستلامات وفق البروتوكول.
- لا توجد قيم clicks ثابتة خارج الإعدادات، ولا يوجد تضخيم مصطنع للنقرات أو تكرار استلام غير مسموح.

### P1-10 — استبعاد حسابات الاختبار من pool الإنتاجي

**الدليل**

`AccountPool.load()` يحمّل كل حساب لا تكون فيه `enabled` مساوية لـ`False`، ولا يستثني `bot_test`. في المقابل، `sync_new_accounts()` يستثني الأسماء التي تبدأ بـ`bot_test`. ويختار `CoordinatorV4` حساب scout غير اختباري للـ`ScannerService` والسوكت عند توفره، مع fallback إلى أول حساب نشط؛ لكن هذا الاختيار لا يزيل `bot_test` من pool، لذلك يبقى قادراً على الانضمام إلى كتيبة الأسطول.

**التوصية**

- توحيد قاعدة eligibility في `AccountPool` بدل تطبيق استثناء `bot_test` في مسار hot-load فقط.
- استخدام علم صريح مثل `test_account` أو `allow_test_accounts` مع القيمة الافتراضية false.
- إبقاء `bot_test` متاحاً في اختبارات الوحدة عبر explicit flag، لا عبر سلوك ضمني.

**معيار القبول**

- التشغيل الإنتاجي يحمّل 10 حسابات تشغيلية غير اختبارية ولا يضم `bot_test`.
- اختبارات التشغيل الصريح للحساب الاختباري تنجح دون تغيير سلوك الإنتاج.

---

## 8. الأداء وكسب أكثر: توصيات P2

### 8.1 Request budget للماسح

**الوضع الحالي**

الإعدادات الحالية: `popular_pages=12`، و`explore_pages=2`، و`page_size=20`. الحد الأعلى النظري لسجلات الغرف في الـlisting هو:

```text
(12 + 2) × 20 = 280 سجل غرفة
```

ثم يفحص الماسح كل غرفة فريدة بواسطة `query_ongoing_packets`، وبحد `inspect_concurrency=20`. في أسوأ حالة:

```text
14 listing calls + up to 280 detail calls = up to 294 logical client calls / scan
```

تنتظر الحلقة `interval_fast=3s` **بعد** انتهاء كل دورة، لذلك المعدل المستمر للمنطق يُحسب على أساس `scan_duration + 3s`، لا على 3s وحدها:

```text
theoretical logical-call rate ≈ 294 × 60 / (scan_duration_s + 3)
```

لو كانت مدة الدورة صفراً نظرياً، لكان السقف 98 logical calls/second، أو 5,880 logical calls/minute. هذه قيمة حدّ أعلى رياضية وليست قياساً ميدانياً؛ فمدة 294 logical call وزمن الاستجابة يجعلان المعدل الفعلي أقل. أما المحاولات الفيزيائية الصادرة فليست مضمونة عند هذا الحد: قد يستخدم كل logical call حتى ثلاث محاولات HTTP عند فشل الاتصال (`api.max_retries=2`)، وقد يعاد الطلب بعد تجديد token عند `4001`. لذلك يجب قياس outbound attempts منفصلة عن logical calls. كذلك `max_candidates=50` لا يحدّ طلبات الفحص، لأنه يحدّ حجم الطابور فقط.

**التوصية**

1. قياس requests/s والـpayload الفعلي أولاً.
2. Cache قصير TTL للـlobby/details حسب Room ID، مع إبقاء event source اللحظي أولوية.
3. Feature flag لفحص التفاصيل على مراحل: لا تفحص كل غرفة في كل دورة.
4. Request budget لكل account/endpoint؛ إذا لم تتوفر details ضمن budget، اتركها للدورة التالية.
5. عدم زيادة تكرار المسح عشوائياً لتحسين catch؛ تقليل الضغط قد يرفع success rate.
6. قياس “candidates per API call” و“coins per API call”.

**معيار القبول**

- request/min لكل account ضمن budget موثق.
- زيادة coins/success لا تأتي مع 429 أو errors.
- candidates discovery completeness لا ينهار بفارق يقاس.

### 8.2 تسجيل العائد لكل مرشح

لكل candidate نريد:

```text
candidate_id, room_id, packet_id, source, condition, amount,
discovered_at, request_cost, squad_size, attempts, latency,
result_status, coins, bot, error, api_requests
```

ثم نقيس:

- `claim_success_rate` حسب condition/source.
- `coins_per_candidate`.
- `coins_per_api_request`.
- `coins_per_account_minute`.
- `cost_of_success` (طلبات/زمن).
- `repeat_claim_attempts` و`wasted_leases`.

### 8.3 Economic priority لا تعني “أعلى amount فقط”

يجمع الترتيب الحالي بين قرب موعد الفتح وقيمة الحقيبة. والمطلوب أن يُضاف إليه القيمة المتوقعة، مع خصم تكلفة الموارد واحتمال نجاح الاستلام:

```text
expected_net_value =
  (amount × success_probability_observed)
  - api_budget_cost
  - opportunity_cost
  - rejection_risk
```

- success probability تُستنتج من سجل النتائج، لا من قيم عشوائية ثابتة.
- حقائب message/follow لها تكلفة أعلى، ولا تعامل مثل direct receive.
- الحقائب قريبة الفتح أو منخفضة القيمة لا تستهلك كتيبة كاملة.
- المفتاح الحقيقي هو **صافي الربح المتوقع لكل وحدة وقت**، لا عدد coins الخام.

### 8.4 Squad sizing

الحجم الحالي: 5–7 للحقيبة الصغيرة، و7–8 للمتوسطة، وحتى 14 للمطر أو `amount >= 2000`. كما أن `active_count <= 8` يجعل الكتيبة تضم كل الحسابات النشطة لأي نوع حقيبة.

قبل تعديل هذه القيم، يجب قياس:

- هل يزيد team size في packet share probability؟
- هل يرفع API load أكثر من benefit؟
- هل ينتج behavior غير طبيعي؟
- هل تسمح شروط الخدمة/الغرفة بعدد participants؟
- هل click count المرسل مطابق للنشاط الفعلي؟

لا يجوز إرسال عدد نقرات مصطنع أو تكرار الاستلام غير المسموح لمجرد زيادة المؤشر. ويجب أن يبقى أي `double receive` أو `full squad` ضمن آلية الخدمة الفعلية، ويُقاس وفق سلوك البروتوكول المعتمد؛ راجع البنود P1-8 وP1-9.

### 8.5 Observability

المقاييس الدنيا:

| المجال | المقاييس |
|---|---|
| الشبكة | requests/min لكل account، p50/p95/p99 latency، timeout، 429، 5xx |
| المسح | cycles، rooms/cycle، candidates/cycle، scan duration، queue age |
| الاقتناص | attempts، success، exhausted، retryable failure، duration، duplicate suppression |
| الاقتصاد | coins/candidate، coins/request، coins/account-minute |
| الأسطول | active/isolated/cooldown، leases، room occupancy |
| البيانات | earning writes/retries، DB errors، reconciliation delta |
| السوكت | auth failures، reconnects، events age، duplicate events |

السجلات يجب أن تكون structured وقابلة للتجميع، مع correlation IDs، ومن دون tokens أو message contents الحساسة.

---

## 9. توحيد نقاط التشغيل

### 9.1 القرار المعماري

اعتمد `v2.1.0` نقطة تشغيل واحدة للمنسق ولوحة FastAPI واحدة:

```text
CLI / systemd / Docker / Windows launchers
                    |
                    v
          run_coordinator_v4.py
                    |
                    v
               CoordinatorV4
                    |
          Scanner -> Queue -> Sniper
                    |
                    v
         Dashboard API (control plane)
```

- `run_coordinator_v4.py` هو محرك التشغيل المعتمد.
- `niko_coordinator.py` غلاف توافق ينفّذ V4 ولا يحتفظ بمحرك قديم.
- `dashboard.py` غلاف توافق ينفّذ FastAPI ولا يستورد Flask.
- FastAPI `/api/process/start` يشغّل V4 فقط.
- Dashboard في `v2.1.0` محلي أو داخل شبكة موثوقة، ولا يُنشر للعامة قبل P0-1.

> **حدود ما حُسم في v2.1.0:** منع التشغيل المكرر داخل عملية Dashboard موجود، لكن fleet lock عابر بين CLI وDashboard وDocker ما زال من P0-2 اللاحق.

### 9.2 حالة الانتقال

| البند | الحالة في v2.1.0 |
|---|---|
| مسار FastAPI إلى V4 | ✅ مكتمل |
| مُشغّلات Windows | ✅ مكتمل |
| غلافا `dashboard.py` و`niko_coordinator.py` | ✅ مكتمل |
| fleet lock عابر للعمليات | ⏸️ P0-2 لاحق |
| AccountLease | ⏸️ P0-3 لاحق |
| مصادقة Dashboard وCORS | ⏸️ P0-1 لاحق |

التفاصيل التشغيلية المختصرة في [خطة توحيد نقاط التشغيل والإصدار v2.1.0](./phase5_entrypoint_convergence_plan.md).

---

## 10. ترتيب إصلاحات P0/P1 بعد الإصدار

هذا التقرير يحدد الترتيب الفني، ولا يفرض Issues أو PRs أو توزيع الفريق الآن. تُستخدم مجموعات العمل التالية بعد `v2.1.0`:

1. **P0-1:** مصادقة Dashboard وWebSocket وتقييد CORS.
2. **P0-2/P0-3:** fleet lock عابر و`AccountLease` لمنع تكرار الحساب بين العمليات والغرف.
3. **P0-4:** عزل معاملات SQLite داخل العملية.
4. **P0-5/P0-6:** rate limiting، معالجة `429`، وتصنيف idempotency.
5. **P0-7/P1-4:** حفظ token ذري وtoken provider حي للسوكت.
6. **P0-8:** Sticky IP مخصص وغير مشترك لكل حساب.
7. **P1:** تصنيف المطر، دورة حياة claim، ledger، إعدادات typed، وصحة الحسابات.
8. **P2 ثم P5-3:** request budget، القياسات، ثم load/soak لـ30 حساباً.

كل تغيير لاحق يجب أن يحتفظ باختبارات مستقلة، معيار خروج واضح، وrollback note. لا يبدأ load/soak قبل اجتياز شروط P0/P1 المعلنة في هذا التقرير.

---

## 11. خطة اختبار P5-3 — 30 حساباً

### 11.1 المبدأ

لا يبدأ P5-3 بطلبات حقيقية مكثفة. يبدأ بإعادة تشغيل حتمية/dry-run، ثم canary محدود، ثم load، ثم soak.

### 11.2 المراحل

| المرحلة | الحمل | الهدف | المدة |
|---|---|---|---|
| A — إعادة تشغيل حتمية | 30 حساباً منطقياً بلا شبكة | قياس scheduler/queue/DB/leases | 30–60 دقيقة |
| B — شبكة تجريبية | 30 حساباً مع endpoints للقراءة فقط حيث أمكن | قياس شكل الطلبات وlatency/rate budget | 2 ساعات |
| C — canary محكوم | 2–3 حسابات بنشاط محدود | التحقق من auth/socket/ledger | 4 ساعات |
| D — حمل 10 حسابات | 10 حسابات | كشف التعارض قبل تجربة 30 | 2–4 ساعات |
| E — حمل 30 حساباً | 30 حساباً | throughput وCPU/RAM/latency | 4–6 ساعات |
| F — تشغيل مطول لـ30 حساباً | 30 حساباً | تسريبات/reconnect/token/DB drift | 12–24 ساعة |

**ملاحظة:** المدد في الجدول أعلاه تمثل زمن التشغيل المنقضي للمراحل، لا ساعات العمل البشرية. أما تقدير 6 ساعات في `docs/team_roadmap.md` فيغطي التحضير والتنسيق والتحليل، ولا يغطي زمن التشغيل المطول. يجب تخصيص جهاز اختبار ونافذة تشغيل دون انقطاع، وعدم احتساب مدة الاختبار المطولة كـ6 ساعات عمل.

### 11.3 السيناريوهات المطلوبة

- فتح حقيبة مناسبة أثناء نشاط الغرفة.
- فتح مرشحات كثيرة في وقت متقارب.
- API بطيء أو عالي زمن الاستجابة.
- استجابة 429 ثم التعافي.
- خطأ 5xx مؤقت.
- انتهاء token أثناء العملية.
- انقطاع السوكت وإعادة الاتصال.
- مقاطعة العملية مع إغلاق نظيف.
- إضافة حساب نشط أثناء التشغيل.
- تعارض كتابة DB وضغط القرص.

### 11.4 معايير القبول المقترحة

تعتمد الأرقام النهائية بعد baseline، لكن لا يُعتمد P5-3 قبل:

- صفر منسق مكرر.
- صفر حساب في غرفتين.
- صفر earning لحدث مكرر.
- صفر خطأ `transaction within a transaction`.
- لا request burst بعد 429.
- لا token قديم بعد refresh.
- latency وqueue age ضمن الميزانية المعلنة.
- ذاكرة مستقرة بلا نمو تدريجي خلال التشغيل المطول.
- تطابق earnings مع balance reconciliation خلال هامش موثق.

**لا يجوز كتابة “جاهز لـ30 حساباً” قبل نتائج هذه المراحل.**

---

## 12. مؤشرات الأداء المقبولة

| المؤشر | التعريف | الحالة الحالية |
|---|---|---|
| Requests/min/account | outbound API / active account / minute | غير مقاس |
| p95 scan duration | زمن دورة المسح | غير محسوب؛ الماسح يحتفظ بـ`last_scan_duration_ms` فقط |
| p95 claim latency | من discovery إلى outcome | غير محسوب؛ `ClaimResult.duration_ms` يغطي تنفيذ `_claim_packet()` فقط |
| Candidate conversion | claims ناجحة / candidates مؤهلة | غير مكتمل |
| Coins/request | صافي earnings / API requests | غير متاح |
| Coins/account-minute | earnings / account active minute | جزئي وغير دائم |
| Duplicate activity | حساب في أكثر من room | غير مضمون حالياً |
| 429 rate | 429 / requests | غير مقياس |
| DB errors | أخطاء transaction/locked | أُعيد إنتاجها أثناء المراجعة |
| Socket auth recovery | reconnects successful / expired tokens | غير مقياس |
| Ledger reconciliation delta | earnings - confirmed balance delta | غير مقياس |

---

## 13. المخاطر المتبقية بعد الإصلاح

- ضغط provider limits قد يقلل catch إذا بقيت الميزانية غير متافقة.
- Sticky IP المخصص وغير المشترك لكل حساب يحتاج تكلفة وإعداداً تشغيلياً؛ وغيابه يمنع P5-3. أي اتصال مباشر أو مشترك استثناء يحتاج تعديلاً رسمياً لـ`AGENTS.md`، وليس قرار قبول مخاطر ضمن هذا التقرير.
- بعض البروتوكولات لا تقدم receipt id، وقد تحتاج reconciliation بدلاً من idempotency كاملة.
- تغيير squad size قد يغير yield؛ يلزم A/B قابل للقياس لا تخمين.
- اختبارات 30 حساباً تحتاج بيئة وشبكة معزولتين حتى لا ترسل نشاطاً غير مقصود.

---

## 14. قرارات مطلوبة من قائد التقنية (Tech Lead) أثناء مراجعة التقرير

1. هل Dashboard سيكون مكشوفاً للعامة أم خلف reverse proxy/VPN فقط؟
2. هل تم توفير Sticky IP مخصص وغير مشترك لكل حساب قبل P5-3، وما خطة إعداده؟ أي اتصال مباشر أو مشترك يحتاج استثناءً رسمياً وتعديلاً موثقاً لـ`AGENTS.md` ولا يُعد بديلاً مقبولاً.
3. ما الحد المعتمد رسمياً لكل account/endpoint، ومن يحدد request budget؟
4. هل `submit_rain` وdouble receive مسموحان صراحةً، وما click/claim semantics المعتمد؟
5. هل البروتوكول أو المصدر المتاح يوفر receipt id لاستخدامه في ledger idempotency؟
6. ما تعريف “success” في P5-3: throughput، أو coins، أو safety margin؟ يجب اعتماد composite score لا coins فقط.

---

## 15. الخلاصة والتوصية النهائية

المشروع يمتلك بنية مناسبة للأداء العالي، لكنه يحتاج **حماية وملكية وذرّية قبل التوسع**. مراجعة الأداء لا تعني زيادة عدد الفتحات أو الحسابات؛ بل تعني:

1. منع تشغيل نفس الحساب في مكانين.
2. منع الضغط والنشاط المكرر.
3. توفير Sticky IP مخصص وغير مشترك لكل حساب، تنفيذاً لسياسة `AGENTS.md`.
4. معرفة صافي الربح لكل request ولكل account-minute.
5. تحويل packet states وearnings إلى بيانات قابلة للتسوية.
6. إثبات قابلية التوسع بواسطة P5-3 بعد إصلاح P0/P1.

**التوصية: اعتماد هذا التقرير كمرجع تنفيذ.** يُبدأ بطلبات دمج المصادقة والمنسق الواحد و`AccountLease`، ثم SQLite والتحكم في معدل الطلبات وسياسة تكرار الطلبات وحفظ التوكن، ثم توفير Sticky IP مخصص وغير مشترك لكل حساب، ثم استكمال بنود P1، وأخيراً اختبارات الحمل والتشغيل المطول. لا يتم تعديل الكود ولا توسيع production fleet قبل اجتياز معايير P0 وP1 المعلنة.

---

## ملحق A — خريطة الأدلة البرمجية

| المجال | الملفات الأساسية |
|---|---|
| المسح والاصطفاء | `src/services/scanner_service.py`, `src/services/sniper_service.py` |
| نماذج الحقيبة | `src/domain/room.py` |
| إدارة الحسابات | `src/domain/account_pool.py` |
| العميل وtoken | `src/infrastructure/client/base_client.py` |
| قاطع الدائرة | `src/utils/circuit_breaker.py` |
| SQLite/repositories | `src/infrastructure/database/db_manager.py`, `src/infrastructure/database/repositories.py` |
| السوكت | `src/infrastructure/socket/event_dispatcher.py`, `src/infrastructure/socket/socket_client.py` |
| منسق V4 | `src/services/coordinator_v4.py`, `run_coordinator_v4.py` |
| API والعمليات | `src/api/main.py`, `src/api/routes/process.py` |
| الإعدادات | `config/settings.py`, `config/settings.yaml` |
| النشر | `docker-compose.yml`, `docs/deployment_vps.md` |
| الخطة | `docs/team_roadmap.md`, `docs/architecture_plan.md`, `docs/phase5_entrypoint_convergence_plan.md` |
| سياسة الفريق | `AGENTS.md` |

## ملحق B — مراجع مرتبطة

- `AGENTS.md` — ثبات الهوية والجلسة، Sticky IP، ومعايير الفريق.
- `docs/architecture_plan.md` — المعمارية المستهدفة ومؤشرات النجاح؛ تُصحح فيه سياسة الهوية وحدود التزامن SQLite في هذا PR.
- `docs/deployment_vps.md` — إرشادات النشر؛ تُصحح فيها تمييز التزامن عبر عمليات منفصلة عن الخلل داخل العملية الواحدة.
- `docs/team_roadmap.md` — P5-3 ضمن خطة المرحلة القادمة؛ ويضيف هذا التقرير متطلبات سابقة واضحة.
- `docs/phase5_entrypoint_convergence_plan.md` — مرجع توحيد V4 ولوحة FastAPI وإصدار v2.1.0، مختصراً تركيزاً على الأوامر وحدود الإصدار.
- `docs/security_and_antidetection_master_guide.md` — ملاحظات أمان وتخفي، مع مراجعة أي ادعاءات لا يمكن ضمان عدم الكشف.
