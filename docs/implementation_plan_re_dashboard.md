# خطة التنفيذ: الهندسة العكسية + لوحة التحكم اللحظية + محرك السجلات (Log Drive)

الفرع: `feature/P5-re-dashboard-analytics` (من `develop`)
الهدف: هندسة عكسية لتطبيق Niko من ملف الـ APK المحلي → إعادة بناء لوحة التحكم בזמן reales (FastAPI + WebSockets) → لاحقًا تشغيل ClickHouse لتحليل أنماط الربح.

---

## 0. المعايير والملفات المرجعية

| المرجع | المسار | الغرض |
|--------|-------|-------|
| سير العمل ومعايير الكود | `AGENTS.md` | تعريف الانتهاء، معايير بايثون، استثناء `print` لواجهة CLI |
| المعمارية المستهدفة | `docs/architecture_plan.md` | FastAPI + WebSocket مفضل على Flask + subprocess |
| مرجع البروتوكول | `docs/protocol_full_reference.md` | Dubbo RPC، AES/MD5، Three-Part Payload، أكواد الأخطاء |
| مرجع السوكت | `docs/socket_and_realtime_events_reference.md` | أكواد الأحداث (3015027، 3015024، 3015025، 3015039، 2400، إلخ) |
| مرجع Smali | `docs/smali_reverse_engineering_deep_dive.md` | الفئات والخدمات المستخرجة من الكود المفكك |
| العميل الحالي | `src/infrastructure/client/base_client.py` | `AsyncNikoClient` يتم توسيعه بنقاط نهاية جديدة |
| موزع الأحداث | `src/infrastructure/socket/event_dispatcher.py` | تسجيل أكواد الأحداث الجديدة |
| لوحة التحكم الحالية | `dashboard.py` | Flask + subprocess ستُستبدل بـ FastAPI + WebSocket |
| الدولة الأمامية | `static/js/state.js` | آلة حالة الغرفة (`IDLE | ROOM_FOUND | IN_ROOM`) |

### بيئة التشغيل (مهم)
- يُشغل كل شيء داخل البيئة الافتراضية `.venv/` الموجودة في جذر المشروع.
- يُمنع استخدام `pip install --break-system-packages`.
- لتثبيت حزمة جديدة: `.venv/bin/python -m pip install <package>` ثم تحديث `requirements.txt`.

---

## 1. المراحل والمهام التفصيلية (Milestones)

### M1 — الهندسة العكسية لتطبيق Niko (APK)

**ملف الـ APK:** `/mnt/disk1TB/ni_project/apk/base_patched.apk` + `split_arm64.apk`

**الأدوات المطلوبة:**
- `apktool` — فك التشفير إلى smali والموارد
- `jadx-gui` —翻译 إلى Java قابل للقراءة
- `Frida` — ربط وقت التشغيل وتسجيل الحمولات النصية الصافية (socket + HTTP)
- `mitmproxy` — اعتراض حركة HTTPS (API + socket)

**المهام:**
1.1. تثبيت سلسلة الأدوات وتوثيق الإصدار المستخدم
1.2. فك `base_patched.apk` عبر apktool إلى `~/com.niko.party/niko_patched/`
1.3.翻译 عبر jadx إلى `~/com.niko.party/decompiled/sources/`
1.4. البحث عن أكواد `msgType` / `opcode` جديدة لحزم السوكت
1.5. البحث عن خدمات Dubbo RPC جديدة (`ApiRoom`, `ApiActivity`, `ApiOrder`, `ApiAccount`, `ApiUser`, إلخ)
1.6. استخراج مفاتيح التشفير الجديدة (AES، MD5، `sign`، بصمة الجهاز، anti-tamper)
1.7. توثيق كل اكتشاف في `docs/reverse_engineering/findings.md` مع الخريطة إلى ملف بايثون المستهدف

**مخرجات M1:**
- `docs/reverse_engineering/findings.md` — توثيق الاكتشافات
- قائمة بالأكواد والنقاط النهائية الجديدة لإضافتها إلى الكود

---

### M2 — إعادة بناء الخلفية: FastAPI + WebSocket (استبدال Flask)

الهدف: نقل لوحة التحكم من Flask (`dashboard.py`) إلى FastAPI مع دعم WebSocket للنقل اللحظي.

**المهام:**
2.1. إنشاء `src/api/main.py` — تطبيق FastAPI ASGI مع WebSocket manager ✅
2.2. نقل نقاط التحكم الموجودة من `dashboard.py` إلى `src/api/routes/` (bots, rooms, chat, register, extractor, process, logs) ✅
2.3. تنفيذ WebSocket endpoint `/ws/events` لبث الأحداث اللحظية (بديل SSE `/api/events/stream`) ✅
2.4. ربط `RealtimeEventDispatcher` مع WebSocket manager لبث أحداث السوكت (3015027، 3015039، 2400، إلخ) إلى المتصفح فورًا
2.5. إدارة العمليات الجارية (coordinator / lucky_bag) عبر FastAPI BackgroundTasks بدلًا من `subprocess.Popen` المباشر
2.6. giữ点终점을 الحالية (`/api/stats`، `/api/balance/refresh`، إلخ) للتوافق مع الواجهة الأمامية الحالية أثناء الانتقال ✅
2.7. تحديث `run_dashboard.sh` لتشغيل uvicorn بدلًا من flask ✅

**ملفات متاثرة:**
- جديد: `src/api/main.py`, `src/api/routes/`, `src/api/ws_manager.py`
- معدل: `run_dashboard.sh`, `dashboard.py` (إبعاد أو احتفاظ كمتوافقة للخلف)

**مخرجات M2:**
- خادم FastAPI يعمل على المنفذ نفسه مع WebSocket للنقل اللحظي
- جميع نقاط API الحالية تعمل بدون كسر

---

### M3 — إعادة بناء الواجهة الأمامية: لوحة التحكم اللحظية

الهدف: إضافة علامات تبويب جديدة للرصد اللحظي والرسوم البيانية باستخدام Chart.js مع الاحتفاظ بـ vanilla JS + Tailwind الحالية.

**العلامات الجديدة:**
3.1. **Analytics / Coin Flow** — رسوم بيانية حية: العملات المطلوبة لكل ساعة، لكل بوت، لكل غرفة، ROI، فعالية الاستلام المزدوج (double-recv)
3.2. **Fleet Health** — حالة الأسطول: قاطع الدائرة، حالة البروكسي والبصمة لكل بوت، انتهاء الصلاحية، دورات العزل والاستراحة
3.3. **Room Monitor** — مراقبة الغرف اللحظية: أحداث السوكت (إضافة حقيبة، نتائج مطر، إرسال هدية)، الغرف النشطة، عدد المتواجدين، مبالغ الحقائب
3.4. **Logs Explorer** — تصفية وبحث في السجلات المنظمة JSON (مدخل لمحرك السجلات Log Drive لاحقًا)

**المهام التقنية:**
3.5. إضافة Chart.js عبر CDN إلى `templates/index.html`
3.6. توسيع `static/js/state.js` لدعم حالات التحليل وصحة الأسطول
3.7. توسيع `static/js/api.js` بدوال WebSocket واستدعاءات تحليلات جديدة
3.8. تحديث `static/js/app.js` لتبديل العلامات الجديدة وتغذية الرسوم البيانية عبر WebSocket
3.9. ربط events من الخلفية (WebSocket) بتحديث الواجهة الأمامية دون إعادة تحميل

**مخرجات M3:**
- واجهة أمامية محدثة بعلامات التحليل، صحة الأسطول، مراقبة الغرف، مستكشف السجلات
- رسوم بيانية حية تُحدّث عبر WebSocket

---

### M4 — محرر الإعدادات وتوفير الأسطول عبر ADB

**المهام:**
4.1. **Config Editor** — تعديل مباشر لـ `config/settings.yaml` (فواصل الماسح، أحجام الكتائب، تأخيرات الاقتناص) مع تحكم في إعادة التشغيل
4.2. **ADB Fleet Provisioning** — تسجيل bot1..bot20+، تعيين بروكسي لاصق (Sticky IP) لكل حساب، ربط بصمة جهاز ثابتة
4.3. تأكيد حفظ الإعدادات وتطبيقها على المنسق دون إعادة تشغيل يدوي

**مخرجات M4:**
- علامة تبويب إعدادات في لوحة التحكم
- توفر الأسطول عبر ADB من المتصفح

---

### M5 — الاختبارات والمراجعة والدمج

**المهام:**
5.1. كتابة اختبارات وحدة تحت `tests/` لـ FastAPI routes و WebSocket manager ✅
5.2. تشغيل الاختبارات الموجودة (`tests/test_integration_p3.py`, `tests/test_integration_p4.py`) للتأكد من عدم كسر anything ✅
5.3. مراجعة الكود (PR Review) والموافقة من Tech Lead
5.4. الدمج في `develop`

---

## 2. ملفات جديدة ومعدل (مخطط أولي)

### جديد
| الملف | الغرض |
|-------|-------|
| `src/api/main.py` | تطبيق FastAPI + WebSocket manager |
| `src/api/routes/bots.py` | نقاط التحكم بالبوتات والأرصدة |
| `src/api/rooms.py` | نقاط التحكم بالغرف والمقاعد |
| `src/api/chat.py` | نقاط الدردشة والهدايا |
| `src/api/register.py` | نقاط التسجيل السريع والهاتف |
| `src/api/extractor.py` | نقطة استخراج التوكن ADB |
| `src/api/process.py` | تشغيل وإيقاف المنسق وبوت الحقائب |
| `src/api/logs.py` | نقاط السجلات الحية ومستكشف السجلات |
| `src/api/ws_manager.py` | إدارة اتصالات WebSocket والبث |
| `docs/reverse_engineering/findings.md` | توثيق اكتشافات الهندسة العكسية |
| `docs/implementation_plan_re_dashboard.md` | هذه الخطة |

### معدل
| الملف | التغيير |
|-------|--------|
| `dashboard.py` | إبعاد أو الاحتفاظ كواجهة متوافقة للخلف؛ المنطق ينتقل إلى `src/api/` |
| `run_dashboard.sh` | تشغيل uvicorn بدلًا من flask |
| `src/infrastructure/socket/event_dispatcher.py` | إضافة أكواد أحداث جديدة من RE |
| `src/infrastructure/client/base_client.py` | إضافة نقاط نهاية RPC جديدة من RE |
| `config/settings.yaml` | إضافة أقسام RE الجديدة (إعدادات السوكت، RPC) |
| `static/js/*.js` | إضافة منطق الرسوم البيانية وWebSocket |
| `templates/index.html` | إضافة علامات تبويب جديدة وChart.js |

---

## 3. تعريف الانتهاء (Definition of Done) لكل مرحلة

- [ ] الكود مكتمل ويعمل محليًا
- [ ] تم اختبار المهمة يدويًا
- [ ] تم كتابة اختبار وحدة إذا كان مناسبًا (في `tests/`)
- [ ] لم يُستخدم `print` للبيانات الداخلية (يستخدم `logger` من `src/utils/logger.py`)
- [ ] تم استيراد الوحدات بنجاح (`import`) بدون أخطاء
- [ ] تم مراجعة الكود (PR Review) والموافقة عليه
- [ ] تم الدمج في `develop`

---

## 4. الترتيب المقترح للتنفيذ

```
M1 (الهندسة العكسية) → M2 (FastAPI backend) → M3 (واجهة أمامية) → M4 (إعدادات + ADB) → M5 (اختبارات ودمج)
```

بدون M1، لن نعلم أي أكواد جديدة نضيفها إلى موزع الأحداث. بدون M2، لا يوجد نقل لحظي حقيقي للواجهة الأمامية.

---

## 5. ملاحظات حول ClickHouse (Log Drive) — مرحلة لاحقة

كما طلب المستخدم، محرك السجلات (ClickHouse) مؤجل إلى مرحلة ما بعد اكتمال لوحة التحكم اللحظية. عند الوصول إليه:
- إضافة معالج ClickHouse غير متوقف إلى `src/utils/logger.py` عبر `asyncio.to_thread` (يوافق على نمط P2-2)
- مخطط جدول `niko_events` مع partition by الشهر و TTL 30 يومًا
- استعلامات تحليل ROI لكل بوت، أفضل الغرف، تحسين التوقيت، ارتباط البروكسي بالحصار
- تغذية الرؤى مرة أخرى إلى `coordinator_v4.py` / `sniper_service.py` لضبط الإعدادات ديناميكيًا

---

## 6. أوامر git المقترحة

```bash
# création de la branche (déjà faite)
git checkout -b feature/P5-re-dashboard-analytics

# بعد الانتهاء من كل milestone
git add .
git commit -m "feat(P5): <description>"

# فتح PR
gh pr create --base develop --head feature/P5-re-dashboard-analytics
```

---

## 7. سجل التنفيذ (Execution Log)

> **بتاريخ 2026-11-17:**
> - **M1 ✅:** اكتملت الهندسة العكسية للـ APK وتوثيق الاكتشافات في `docs/reverse_engineering/findings.md` (مُلتزم على الفرع).
> - **M2 ✅:** اكتملت المهام 2.1، 2.2، 2.3، 2.6، 2.7 — خادم FastAPI في `src/api/main.py` مع مسارات `src/api/routes/{bots,rooms,chat,register,extractor,process,logs}.py`، نقطة `/ws/events`، استعادة SSE بنمط `EventSourceResponse` على مستوى طبقة التوجيه، وتشغيل uvicorn عبر `run_dashboard.sh`.
> - **إصلاحات الجلسة:** توحيد بادئات المسارات مع الواجهة الأمامية (`chat→/api/chat` والباقي `/api`)، نقل 5 نقاط غرف ناقصة من Flask (`send_msg`, `seats`, `take_mic`, `leave_mic`, `send_gift_batch`)، إضافة `websockets` إلى `requirements.txt` (إصلاح 404 على `/ws/events`)، إصلاح ترميز SSE، إصلاح حجب `logger` في `ws_manager.py`، إصلاح `NameError` في `api_room_enter`، وإزالة تجاوزات الاستيراد المحلي في `rooms.py`.
> - **M3 🟡 تم بشكل أساسي:** علامة التحليلات مع Chart.js عبر CDN في `templates/index.html` ومدير WebSocket مع خطافات التحليلات في `static/js/{api,state,app}.js` (الالتزام `0d065ec`)؛ الرسوم الحية المتعمقة وفق M3.1–M3.4 تُترك لتحسينات لاحقة.
> - **M5:** 5.1 و 5.2 ✅ — `tests/test_api_routes.py` و `tests/test_ws_manager.py` (جديدان)؛ الحزمة الكاملة 366 اختبار ناجح؛ أُضيف `pytest.ini` (testpaths=tests).
> - **قيد التنفيذ:** M2.4 جسر الأحداث `DashboardEventBridge` (المنسق ← لوحة التحكم)، وحزم النشر Docker/Systemd (P5-2).
