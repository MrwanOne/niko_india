# Niko Clean — دليل العمل للفريق (Team Workflow)

هذا الملف يوثق سير العمل، معايير الكود، وكيفية المساهمة في مراحل المشروع القادمة.

---

## 1. هيكل الفروع (Git Flow)

| الفرع | الغرض | من ينشئه؟ |
|-------|-------|-----------|
| `main` | الإصدار المستقر المُطلق | Tech Lead فقط |
| `develop` | الفرع التطويري الأساسي | جميع المطورين |
| `feature/P1-X-...` | ميزات مرحلة 1 | مطور مخصص للمهمة |
| `feature/P2-X-...` | ميزات مرحلة 2 | مطور مخصص للمهمة |
| `bugfix/...` | إصلاحات أخطاء عاجلة | أي مطور |
| `hotfix/...` | إصلاحات حرجة للإنتاج | Tech Lead |

### تسمية الفروع المقترحة
```
feature/P1-8-logger-fix
feature/P2-1-async-client
feature/P2-2-crypto-isolation
bugfix/P1-8-error-handling
hotfix/P1-5-circuit-breaker
```

---

## 2. سير العمل اليومي

1. **ابدأ يومك:**
   ```bash
   git checkout develop
   git pull origin develop
   ```

2. **أنشئ فرعًا للمهمة:**
   ```bash
   git checkout -b feature/PX-Y-task-name
   ```

3. **بعد الانتهاء، دفع وافتح PR:**
   ```bash
   git push origin feature/PX-Y-task-name
   gh pr create --base develop --head feature/PX-Y-task-name
   ```

4. **بعد مراجعة وموافقة Tech Lead، يتم الدمج في `develop`.**

5. **في نهاية كل مرحلة:**
   ```bash
   git checkout develop
   git pull origin develop
   git checkout main
   git pull origin main
   git merge develop
   git push origin main
   git tag v2.0.0
   git push origin v2.0.0
   ```

---

## 3. تعريف الانتهاء (Definition of Done) لكل مهمة

- [ ] الكود مكتمل ويعمل محليًا
- [ ] تم اختبار المهمة يدويًا
- [ ] تم كتابة اختبار وحدة إذا كان مناسبًا (في `tests/`)
- [ ] تم تحديث التوثيق إن لزم (الإعدادات، API، إلخ)
- [ ] تم مراجعة الكود (PR Review) والموافقة عليه من Tech Lead
- [ ] تم الدمج في الفرع المستهدف (`develop`)
- [ ] تم التأكد من عدم وجود ملفات غير مقصودة (untracked) قبل الكوميت

---

## 4. معايير الكود (Code Standards)

### Python
- استخدام `from __future__ import annotations` في أعلى الملفات
- نوعية التبيين (Type hints) للدوال العامة
- وثائق (docstrings) للفئة والدوال العامة
- **ممنوع استخدام `print`** — استخدم `logger` من `src/utils/logger.py`
- معالجة الأخطاء بشكل موحد — لا تُنهي السكربت عند خطأ غير متوقع
- استيراد `logger` صراحة في أي ملف يستخدمه (تجنب `NameError`)
- اختبار استيراد الوحدات (`import`) قبل الكوميت للتأكد من عدم وجود أخطاء استيراد

#### ⚠️ استثناء مقبول لـ `print`: واجهة CLI التفاعلية (UI Output)
الملفات التالية هي أدوات CLI تخاطب المستخدم مباشرة عبر الطرفية، لذا يُسمح باستخدام `print` **حصراً** للمخرجات التفاعلية مثل:
- الشاشات الترحيبية (Banner) وعرض ملخص الجلسة
- أرصدة الحسابات وملخصات الأرباح في بداية/نهاية التشغيل
- رسائل الأخطاء الفادحة التي تمنع التشغيل (مثل "لا توجد حسابات")
- شاشات المساعدة (`--help` / `__doc__`)

| الملف | سبب الاستثناء |
|-------|---------------|
| `run_coordinator_v4.py` | شاشة ترحيبية، أرصدة أسطول، تقرير نهاية جلسة، أخطاء بدء تشغيل |
| `run_dashboard.py` / `dashboard.py` | رسالة تشغيل لوحة CLI ورسالة deprecation لغلاف التوافق |
| `niko_coordinator.py` | رسالة deprecation فقط قبل تحويل التنفيذ إلى Coordinator V4 |
| `niko_rain_hunter.py` | شاشة ترحيبية، كشف أرصدة البداية والنهاية والأرباح، رسائل صيد المطر |
| `niko_lucky_bag.py` | شاشة ترحيبية، ملخص جلسة، أخطاء مدخلات CLI |
| `niko_token_extractor.py` | واجهة ADB التفاعلية الكاملة، تعليمات للمستخدم، نتائج الاستخراج |

> **قاعدة:** أي `print` يُطبع بيانات داخلية (tokens، أخطاء API، تفاصيل طلبات) يجب استبداله بـ `logger`. أما `print` الذي يخاطب المستخدم بمعلومات تشغيلية عامة (أرصدة، حالة، تقارير) فيُبقى كما هو.

### الإعدادات
- جميع الثوابت في `config/settings.yaml` (لا ثوابت صلبة في الكود)
- دعم متغيرات البيئة بكلمة سر `NIKO_<SECTION>__<KEY>`
- ملف `config.example.yaml` كقالب للمطورين الجدد

### قاعدة البيانات
- SQLite WAL mode (في `src/infrastructure/database/`)
- أنماط مراجعة (Repository Pattern) لعزل الاستعلامات
- معاملات ذرية (`transaction()` context manager)

### الأمان والتخفي (Anti-Detection) — Phase 2+
- **ممنوع تدوير الجلسات (Session Rotation)** — الجلسات originate من تطبيقات أندرويد حقيقية، وتدويرها يكشف البوت
- **ممنوع تدوير بصمات الأجهزة عشوائيًا** — كل حساب يحتفظ ببصمة جهاز ثابتة (Device Fingerprint Binding)
- **البروكسي يجب أن يكون Sticky IP** — بروكسي مخصص لكل حساب ولا يُشارك أو يُدور بين الحسابات
- حفظ الجلسات (Session Persistence) في SQLite وليس في ملفات JSON متقلبة

---

## 5. مهام Phase 1 المكتملة (للمرجع)

| المهمة | الملف | الحالة |
|--------|-------|--------|
| P1-1 | `config/settings.yaml` | ✅ مدمج |
| P1-2 | `src/infrastructure/database/` | ✅ مدمج |
| P1-3 | `scripts/migrate_json_to_sqlite.py` | ✅ مدمج |
| P1-4 | `src/utils/logger.py` | ✅ مدمج |
| P1-5 | `src/utils/circuit_breaker.py` | ✅ مدمج |
| P1-7 | `src/utils/clock_sync.py` | ✅ مدمج |
| P1-8 | `niko_client.py` (error handling + logger import fix) | ✅ مدمج |

جميع المهام مدمجة في `develop` ومدفوعة إلى `origin/develop`.

### إصلاحات المرحلة التمهيدية (Preparatory Fixes — مدمجة في develop)

| الإصلاح | الملف/الوصف | الحالة |
|---------|------------|--------|
| D1 | إضافة `FollowedAnchor` + `FollowedAnchorRepository` إلى `repositories.py` | ✅ مكتمل |
| D1 | إضافة جدول `followed_anchors` وفهارسه إلى `db_manager.py` | ✅ مكتمل |
| D2 | إضافة `public_msg_content` إلى `receive_packet()` في `niko_client.py` | ✅ مكتمل |
| D4 | إنشاء `src/__init__.py` و `src/infrastructure/__init__.py` | ✅ مكتمل |
| D4 | إنشاء `tests/__init__.py` و `tests/test_preparatory_fixes.py` | ✅ مكتمل |
| Config | إضافة أقسام `proxies` و `fingerprint` إلى `config/settings.yaml` | ✅ مكتمل |
| Config | إنشاء `config/config.example.yaml` بنسخة محدّثة وكاملة | ✅ مكتمل |
| Config | إنشاء `.env.example` و `config/.env.example` لمتغيرات البيئة السرية | ✅ مكتمل |
| Docs | توثيق استثناء UI-print في AGENTS.md (القسم 4) | ✅ مكتمل |

---

## 6. سجل المراحل المنجزة (Completed Phases)

### Phase 2: العميل غير المتزامن ومحاكاة أندرويد (Async Client & Stealth) ✅
| المهمة | الملف | الحالة |
|--------|-------|--------|
| P2-1 | `src/infrastructure/client/base_client.py` (`AsyncNikoClient`) | ✅ مدمج |
| P2-2 | عزل التشفير (AES/MD5) في `asyncio.to_thread` | ✅ مدمج |
| P2-3 | `src/infrastructure/client/tls_session.py` (Android JA3/JA4) | ✅ مدمج |
| P2-4 | `src/infrastructure/client/proxy_rotator.py` (Sticky IP لكل حساب) | ✅ مدمج |
| P2-5 | `src/infrastructure/client/fingerprint.py` (Device Binding ثابت) | ✅ مدمج |
| P2-6 | `src/infrastructure/client/session_store.py` (SQLite Persistence) | ✅ مدمج |
| P2-7 | `tests/test_integration_p2.py` (اختبار الاتصال غير المتزامن) | ✅ مدمج |
| P2-8 | مراجعة واعتماد واختبارات المرحلة الثانية | ✅ مدمج |

### Phase 3: المحرك الموجه بالأحداث (Event-Driven Core & Precision Sniper) ✅
| المهمة | المكون / الملف | الحالة |
|--------|----------------|--------|
| P3-0 | استكمال توابع العميل (`query_rain_result`, `query_packet_record`) وإعدادات Phase 3 | ✅ مدمج |
| P3-1 | نماذج النطاق (`Packet`, `RoomCandidate`) وإدارة الأسطول (`AccountPool`) | ✅ مدمج |
| P3-2 | مؤقت الدقة الميكروثانية والمزامنة الزمنية (`PrecisionTimer`) | ✅ مدمج |
| P3-3 | مدير تدفئة اتصالات TCP/TLS المسبقة (`TCPWarmupManager`) | ✅ مدمج |
| P3-4 | ماسح الغرف التفرعي الموجه بالأحداث (`ScannerService` Producer) | ✅ مدمج |
| P3-5 | محرك الاقتناص الذكي والكشافة والتباعد البشري (`SniperService` Consumer) | ✅ مدمج |
| P3-6 | مراقب الصحة والاسترداد التلقائي للتوكنات (`Token Recovery & Health Monitor`) | ✅ مدمج |
| P3-7 | المنسق المركزي من الجيل الرابع وواجهة التشغيل (`CoordinatorV4` & `run_coordinator_v4.py`) | ✅ مدمج |
| P3-8 | الاختبارات التكاملية الشاملة (`tests/test_integration_p3.py` — 268 اختبار ناجح) | ✅ مكتمل |

### Phase 4: محرك السوكت اللحظي، التجديد التلقائي، والبروكسيات (Realtime Engine & Fleet Fortification) ✅
| المهمة | المكون / الملف | الحالة |
|--------|----------------|--------|
| P4-1 | عميل السوكت الثنائي اللحظي بنظام XXTEA والإطارات الثنائية (`src/infrastructure/socket/`) | ✅ مدمج |
| P4-2 | موزع الأحداث اللحظية الفورية والربط مع المحرك الذكي (`RealtimeEventDispatcher`) | ✅ مدمج |
| P4-3 | خطاف التجديد التلقائي للجلسات عند الخطأ 4001 مع الحفظ الفوري (`Auto Token Refresh`) | ✅ مدمج |
| P4-4 | بروكسيات الـ VPS الثابتة (Sticky IP) مع وضع الحماية المشدد (`Strict Mode Kill-Switch`) | ✅ مدمج |
| P4-5 | نظام التنبيهات الفورية عبر تيليجرام (`TelegramAlertService` في `src/services/alerts.py`) | ✅ مدمج |
| P4-6 | جسر أحداث السوكت مع لوحة التحكم عبر SSE (`/api/events/stream` & `phone-panel.js`) | ✅ مدمج |
| P4-7 | الاختبارات التكاملية الشاملة للمرحلة الرابعة (`tests/test_integration_p4.py` — 338 اختبار ناجح) | ✅ مكتمل |

### Phase 5 (جزئي): لوحة التحكم اللحظية (RE Dashboard & FastAPI Backend) ✅
| المهمة | المكون / الملف | الحالة |
|--------|----------------|--------|
| M1 | توثيق اكتشافات الهندسة العكسية للـ APK (`docs/reverse_engineering/findings.md`) | ✅ مكتمل |
| M2 | خادم FastAPI ASGI مع مدير الأحداث اللحظية (`src/api/main.py` & `src/api/ws_manager.py`) | ✅ مدمج |
| M2 | نقل نقاط التحكم من Flask إلى `src/api/routes/{bots,rooms,chat,register,extractor,process,logs}.py` مع توحيد البادئات (`/api`) | ✅ مدمج |
| M2 | نقطة نهاية WebSocket `/ws/events` كبديل لحظي لـ SSE مع استعادة `/api/events/stream` | ✅ مدمج |
| M2 | توافق نقاط API الحالية مع الواجهة الأمامية وتشغيل uvicorn عبر `run_dashboard.sh` | ✅ مدمج |
| M2.2 | نقل 5 نقاط غرف ناقصة من Flask (`send_msg`, `seats`, `take_mic`, `leave_mic`, `send_gift_batch`) | ✅ مدمج |
| M3 | علامة التحليلات مع Chart.js عبر CDN ومدير WebSocket في `static/js/{api,state,app}.js` | ✅ تم بشكل أساسي |
| M5 | اختبارات المسارات و WebSocket (`tests/test_api_routes.py` & `tests/test_ws_manager.py` — 366 اختبار ناجح) | ✅ مكتمل |
| M2.4 | جسر أحداث المنسق مع لوحة التحكم (`DashboardEventBridge`) | ✅ مكتمل |
| P5-2 | حزم التشغيل والنشر الدائم 24/7 (Docker-compose / Systemd) | ✅ مكتمل |
| M6 | ترحيل نقاط الملف الشخصي والوكالة إلى FastAPI (`src/api/routes/profile.py` — 8 نقاط فوق `NikoClient` المتزامن عبر `asyncio.to_thread`) + تمرير معاملات التسجيل الجديدة (`nickname/gender/age→birthday/country_code/app_name`) + دمج فرع `feature/profile-and-chat-fix` (إصلاح الدردشة للجوال، تبويب My Profile، مركز المضيف) | ✅ مكتمل |
| M7 | دفتر جهات الاتصال المحلي المشترك (`src/api/routes/contacts.py` + جدول `local_contacts` في SQLite) مع UID واسم محلي وملاحظة، بحث سريع، ربط بالدردشة، واختبارات معزولة | ✅ مكتمل |

### Phase SMEP: محرك البروكسي المتعدد المحلي لستارلينك (Starlink Multi-Egress Proxy Multiplexer) 🔄 قيد التطوير
> **الفرع:** `feature/starlink-multi-proxy-engine` | **آخر commit:** `e3fac44`
> **السياق:** بيئة شبكة ستارلينك حصرياً (لا 4G/3G/يمن نت)، الحاجة لعزل أيبيهات الحسابات بدون VPS خارجي.

| المهمة | المكون / الملف | الحالة |
|--------|----------------|--------|
| SMEP-1 | وحدة الفحص الشبكي الشامل + JSON report (`src/infrastructure/network/starlink_probe.py`) — Linux/Windows | ✅ مكتمل |
| SMEP-2 | محرك المنافذ المحلية HTTP-CONNECT غير المتزامن (`src/infrastructure/network/proxy_multiplexer.py`) | ✅ مكتمل |
| SMEP-3 | المنسق الرئيسي للخدمة + تسجيل في proxy_manager (`src/infrastructure/network/starlink_manager.py`) | ✅ مكتمل |
| SMEP-4 | أدوات CLI (`scripts/run_network_probe.py` + `scripts/run_starlink_proxy.py`) | ✅ مكتمل |
| SMEP-5 | إصلاح إيجابي كاذب في `_determine_strategy()` — فلتر واجهات Docker/virbr/veth الافتراضية | ✅ مُصلح |
| SMEP-6 | دعم Windows كامل (`_IS_WINDOWS` + حماية `SO_BINDTODEVICE`) | ✅ مكتمل |
| SMEP-7 | `health_check()` + `_MAX_SAFE_ACCOUNTS_PER_EGRESS = 3` + تحذير تلقائي | ✅ مكتمل |
| SMEP-8 | قسم `starlink_multiplexer` في `config/settings.yaml` | ✅ مكتمل |
| SMEP-9 | 7 اختبارات شاملة في `tests/test_starlink_proxy.py` — 7/7 ناجحة | ✅ مكتمل |
| SMEP-10 | تحديث ملفات التوثيق (`docs/starlink_multi_proxy_architecture_plan.md` + `docs/local_proxy_multiplexing_architecture.md`) | ✅ مكتمل |
| SMEP-11 | سكربت صائد أمطار الكوينز السريع المنعزل (`niko_rain_hunter.py`) مع عزل منافذ SMEP وإيقاف نظيف | ✅ مكتمل |
| SMEP-F | IPv6 Source Binding الفعلي (تخصيص IPv6 فريد من نطاق /56 لكل منفذ) | 🔮 مستقبلي |

---

## 7. المراحل القادمة المعتمدة (Upcoming Phase 5)

وفقاً لخارطة الطريق المحدثة في `com.niko.party/niko_clean/docs/team_roadmap.md`:

### Phase 5: توسيع الأسطول، النشر الإنتاجي، والتشغيل المستمر (المرحلة القادمة)
> **ملاحظة:** تم استبعاد ألعاب الحظ (Circus Slot / Fishing Era) نهائياً لثبوت سلبيتها المالية (-EV) واستنزافها للأرصدة وفق وثيقة `com.niko.party/niko_clean/docs/games_and_casino_deep_dive_analysis.md`.
- **P5-1:** أتمتة استخراج وتوليد الحسابات عبر ADB لتوسيع الأسطول إلى 20+ حساب.
- **P5-2:** تجهيز حزم التشغيل والنشر الدائم 24/7 (Docker-compose / Systemd Service). ✅ مكتمل جزئياً
- **P5-3:** اختبارات الإجهاد والمحاكاة الموسعة (Stress Testing) لـ 30+ بوت متزامن.
- **P5-4:** أدوات تصدير التقارير المالية وسجلات الأرباح (CSV/Analytics).
- **P5-5:** المراجعة النهائية وتحديد وإصدار الإنتاج التالي بعد إغلاق P0/P1.
- **P5-SMEP:** دمج فرع `feature/starlink-multi-proxy-engine` في `develop` بعد اكتمال المراجعة النهائية.

---

## 8. تثبيت المهارات (Skills Setup)

لتحسين قدرات المساعد (AI Agent) في العمل على هذا المشروع، يُنصح بتثبيت المهارات التالية عبر opencode:

```bash
# مثال على تثبيت مهارة (يتم تنفيذها من قبل المستخدم في بيئة opencode)
# لا توجد أوامر تثبيت تلقائية للمهارات في هذا المشروع
```

المهارات المتاحة للاستخدام في هذا المشروع:
- **python-best-practices** — لمعايير بايثون وكتابة كود نظيف (مثبت في `./.agents/skills/`)
- **python-testing-patterns** — لكتابة اختبارات الوحدة (مثبت في `./.agents/skills/`)
- **find-docs** — للبحث عن توثيق المكتبات المستخدمة (curl_cffi، httpx، إلخ)
- **senior-devops** — لـ CI/CD، Docker، والنشر
- **fastapi** — لمعايير FastAPI وبناء لوحة التحكم (مثبت في `./.agents/skills/fastapi/`)

---

## 8. أدوات التعقب

- **إدارة المهام:** GitHub Projects / Trello / Jira
- **مراجعة الكود:** GitHub Pull Requests
- **التواصل:** Discord / Slack / Telegram
- **التوثيق المشترك:** مجلد `docs/` في هذا المستودع

---

## 9. إعادة دراسة الخطة (قبل البدء بأي مرحلة)

قبل البدء بأي مهمة جديدة، اقرأ هذه الملفات بالترتيب:

```
1. AGENTS.md                                        — سير العمل ومعايير الكود (هذا الملف)
2. docs/architecture_plan.md                        — التصميم المعماري للمشروع
3. docs/team_roadmap.md                             — خارطة الطريق والفريق
4. niko_client.py                                   — لفهم العميل الحالي
5. src/utils/logger.py                              — نظام التسجيل (logger)
6. src/utils/circuit_breaker.py                     — نمط الحماية الحالي
7. src/utils/clock_sync.py                          — توقيت السيرفر

--- إذا كان العمل على SMEP / شبكة ستارلينك ---
8. docs/starlink_multi_proxy_architecture_plan.md   — الخطة التقنية التفصيلية لـ SMEP
9. docs/local_proxy_multiplexing_architecture.md    — وثيقة الفريق (شرح + مخططات)
10. src/infrastructure/network/starlink_probe.py    — وحدة الفحص الشبكي
11. src/infrastructure/network/proxy_multiplexer.py — محرك المنافذ المحلية
12. src/infrastructure/network/starlink_manager.py  — المنسق الرئيسي
```

---

> **ملاحظة:** هذه الوثيقة مفتوحة للتعديل من قبل جميع أعضاء الفريق. أي تغيير في سير العمل يجب توثيقه هنا وإبلاغ جميع الأعضاء.
