# تقرير التحليل وخطة المرحلة القادمة — Niko Clean

تاريخ الإعداد: 13 نوفمبر 2026
المصادر المعتمدة: الكود الفعلي (`niko_client.py`، `niko_coordinator.py`، `config/settings.yaml`، `src/utils/logger.py`، `src/infrastructure/database/`) + ملف APK (`/mnt/disk1TB/ni_project/apk/base_patched.apk`)

---

## 1. تحليل ملف APK (التطبيق الرسمي)

### الملفات الموجودة
- `base_patched.apk` (99.5 ميجابايت) — النسخة الرئيسية المُعدَّلة
- `split_arm64.apk` (23.4 ميجابايت) — مكتبات ARM64

### ما تم استخراجه من الـ APK
- الحزمة: تطبيق Niko Party (من اسم التطبيق والمسارات الداخلية)
- عناوين خوادم مُكتشفة في السلاسل النصية:
  - `https://video.nikoparty.com/apps/video/...` (osu)
  - `https://api.yljz.com` (خادم تجديد/فوترة)
  - `https://api.nikomeet.com/` و `https://api.nikoparty.com/` (من الكود Python، متطابقة معproto)
- خوارزميات التشفير المدعومة في التطبيق الأصلي:
  - `AES/CBC/PKCS5Padding`
  - `AES/ECB/PKCS5Padding`
  - `AES/ECB/PKCS7Padding`
  - `AES/GCM/NoPadding`
  - `AES256`
- هذا يؤكد أن التطبيق الرسمي يدعم وضعيات تشفير أقوى من ECB (مثل CBC و GCM)، لكن البوت Python يُجبر على استخدام ECB فقط.

---

## 2. أهم المشاكل الفعلية (مبنية على قراءة الكود المباشر)

### الفئة أ — أمنية حرجة (تؤثر على بقاء الحسابات وسرية البيانات)

#### A1. توكنات حقيقية وغير مشفرة في `accounts.json`
**المكان:** `accounts.json` (أسطر التوكنات لـ bot1–bot9 + bot_test)  
**التأثير:** جميع التوكنات ظاهرة بنص عادي.Base64 decodable. أي شخص يحصل على الملف يسيطر على جميع الحسابات فوراً.  
**الأولوية:** حاسمة

#### A2. جلسات وتوكنات تُخزن في ملفات JSON نصية
**المكان:** `niko_client.py` — `_session_file()` (سطر 51)، `_load_session()` (سطر 57)، `save_account_full()` (سطر 1154)، `save_account_session()` (سطر 1106)  
**التأثير:** ملفات `sessions/<name>.json` و `accounts.json` تُقرأ من أي عملية على النظام. لا تشفير، لا أذونات ملف محدودة، لا حماية على مستوى القرص. يوجد نظام SQLite جاهز في `src/infrastructure/database/` لكنه غير مستخدم لتخزين الجلسات.  
**الأولوية:** عالية

#### A3. AES-ECB للتشفير (بدون IV)
**المكان:** `niko_client.py` — `_aes_encrypt()` (سطر 84–92)، `_aes_decrypt()` (سطر 95–103) باستخدام `modes.ECB()`  
**التأثير:** ECB ينتج تشفيراً متطابقاً لنفس البيانات، مما يسمح بتحليل الأنماط واستنتاج محتوى الطلبات. التطبيق الأصلي (من APK) يدعم CBC و GCM strongest، لكن البوت يستخدم ECB الأضعف.  
**الأولوية:** عالية

#### A4. MD5 للتوقيع الرقمي لكل طلب
**المكان:** `niko_client.py` — `_sign()` (سطر 106–120) باستخدام `hashlib.md5()`  
**التأثير:** MD5 مكسورة تشفيرياً (هجمات الاصطدام). كل طلب API موقع بـ MD5، مما يسهل تزوير الطلبات أو تحليل نمط التوقيع.  
**الأولوية:** متوسطة (إذا كان السيرفر يفرض MD5 للتكامل، لا يمكن تغييره من جهة البوت فقط، لكن يجب توثيق المخاطر)

#### A5. `print()` يكشف معلومات حساسة
**المكان:** `niko_coordinator.py` (سطور 819–845، 902، 1157–1178)، `niko_token_extractor.py` (يطبع التوكن المستخرج مباشرة!)، `niko_lucky_bag.py` (سطر 87–91)، `dashboard.py`  
**التأثير:** طباعة التوكنات ومعرفات الأجهزة والأخطاء التفصيلية إلى stdout تؤدي إلى تسربها في سجلات النظام. AGENTS.md يمنع `print` صراحة، لكن الكود لا يلتزم به.  
**الأولوية:** عالية (خاصة `niko_token_extractor.py` الذي يطبع `token` 드러نة)

---

### الفئة ب — أداء (تؤثر على عدد البوتات المتزامنة وسرعة الاستجابة)

#### B1. غياب البرمجة غير المتزامنة (asyncio / httpx / curl_cffi)
**المكان:** جميع ملفات البوتات تستخدم `requests.Session()` المتزامن. `niko_client.py` سطر 222: `self._session = requests.Session()`  
**التأثير:** كل استدعاء API يُقفِل الخيط بأكمله حتى يستجيب السيرفر. مع `ThreadPoolExecutor` فإن كل حساب يستهلك خيطاً كاملاً أثناء الانتظار. هذا يحد بشدة من عدد البوتات المتزامنة ( techo ~16 خيط في coordinator) ويزيد زمن الاستجابة التراكمي.  
**الأولوية:** حاسمة

#### B2. `time.sleep()` blocking داخل خيوط العمل
**المكان:** `niko_client.py` (أسطر 439–442، 450–454، 593–594، 610–611)، `niko_coordinator.py` (أسطر 469، 497، 514، 565، 595، 613، 721، 736، 759، 778، 793، 920، 960، 1017، 1044، 1136–1148)، `niko_lucky_bag.py`  
**التأثير:** كل `time.sleep()` يشغل خيطاً دون فائدة، مما يضيق دائرة التزامن الفعلي ويحول `ThreadPoolExecutor` إلى تنفيذ شبه متسلسل.  
**الأولوية:** عالية

#### B3. عدم وجود طبقة تخزين مؤقت (Caching) لاستجابات API المتكررة
**المكان:** `niko_client.py` — طريقة `call()` (سطر 304) لا تحتوي على أي Cache.  
**التأثير:** طلبات متكررة لنفس البيانات (`query_packet_config`، `get_balance`، `query_popular_rooms`) تُعيد إرسال طلب شبكة كامل حتى لو لم تتغير البيانات. هذا يزيد حمل الشبكة ويزيد احتمالية كشف البوت بسبب تكرار الطلبات المتطابقة.  
**الأولوية:** متوسطة

#### B4. تكرار التشفير للقيم الثابتة في كل طلب
**المكان:** `niko_client.py` — `_build_payload()` (سطر 237–302) يشفر `module`، `method`، `appId` باستخدام `_aes_encrypt(PUBLIC_KEY, ...)` في كل طلب.  
**التأثير:** هذه القيم ثابتة لكل حساب، لكنها تُعاد تشفيرها في كل طلب API، مما يضيع دورة CPU غير ضرورية.  
**الأولوية:** متوسطة

---

### الفئة ج — عدم الكشف / التخفي (Anti-Detection)

#### C1. User-Agent ثابت لكل العملاء
**المكان:** `niko_client.py` سطر 299: `"User-Agent": "okhttp/4.12.0"`  
**التأثير:** جميع الطلبات تحمل نفس بصمة العميل، مما يسهل على السيرفر اكتشاف أن 모든 الطلبات تأتي من بوت واحد وحظرها جماعياً.  
**الأولوية:** عالية

#### C2. غياب بصمة جهاز ثابتة لكل حساب (Device Fingerprint Binding)
**المكان:** `niko_client.py` سطر 212: `self.device_id = str(device.get("device_id", f"dev_{name}_{self.uid}"))` — يُنشئ معرّفاً افتراضياً إذا لم يُوجد. `niko_register.py` يُنشئ بصمة عشوائية لكل تسجيل جديد.  
**التأثير:** كل حساب قد يرتبط ببصمات أجهزة متعددة مع مرور الوقت، ولا يوجد ربط ثابت بين الحساب وبصمة جهازه. AGENTS.mdsection 5 يمنع تدوير بصمات الأجهزة عشوائياً، لكن الكود لا يفرض بصمة ثابتة لكل حساب.  
**الأولوية:** عالية

#### C3. غياب بروكسي Sticky IP لكل حساب
**المكان:** `niko_client.py` سطر 222: `requests.Session()` بدون تكوين بروكسي. `config/settings.yaml` لا يحتوي على قسم `proxies`.  
**التأثير:** جميع الطلبات تخرج من نفس عنوان IP المضيف. جميع الحسابات تشترك في نفس IP، وهو علامة واضحة على تشغيل بوتات من مصدر واحد، مما يسهل كشفها وحظرها. AGENTS.mdsection 5 ينص على أن البروكسي يجب أن يكون Sticky IP لكل حساب.  
**الأولوية:** عالية

#### C4. غياب محاكاة TLS ClientHello لأندرويد
**المكان:** `niko_client.py` — الرأس الوحيد هو `User-Agent: okhttp/4.12.0` دون محاكاة بصمة TLS الحقيقية لتطبيق أندرويد.  
**التأثير:** الخوادم المتقدمة يمكنها كشف أن العميل ليس تطبيق أندرويد حقيقي لأنصاع TLS الخاص بـ Python/requests يختلف عن OkHttp على أندرويد. PHASE2_ROADMAP.md task P2-3 يذكر `tls_session.py` لكنه غير منفذ.  
**الأولوية:** عالية

#### C5. جميع البوتات تشترك في نفس Session Pool ونفس IP
**المكان:** `niko_client.py` — كل `NikoClient` ينشئ `requests.Session()` خاص به، لكن جميعها تخرج من نفس IP ونفس بصمة TLS.  
**التأثير:** الربط بين البوتات يسهل كشفها جماعياً (farm detection).  
**الأولوية:** متوسطة

---

### الفئة د — أخطاء كود تؤثر على الاستقرار

#### D1. استيراد `FollowedAnchor` غير موجود في `repositories.py`
**المكان:** `scripts/migrate_json_to_sqlite.py` سطر 41 يستورد `FollowedAnchor` و `followed_anchor_repo`، لكن `repositories.py` لا يحتوي عليهما.  
**التأثير:** `ImportError` عند تشغيل سكربت الهجرة.  
**الأولوية:** متوسطة

#### D2. استدعاء `receive_packet` بمعاملات غير مدعومة
**المكان:** `niko_lucky_bag.py` أسطر 217 و 238 تمرر `public_msg_content` إلى `receive_packet`، لكن توقيع الدالة في `niko_client.py` سطر 660 يقبل فقط `(red_packet_id, is_message_packet=False)`.  
**التأثير:** `TypeError` عند تشغيل `niko_lucky_bag.py`.  
**الأولوية:** متوسطة

#### D3. الوصول إلى `resp._raw` الخاص
**المكان:** `niko_register.py` أسطر 296 و 451 و 209 تصل إلى `resp._raw` (خاص يبدأ بشرطة سفلية مزدوجة).  
**التأثير:** كسر الإغلاق (encapsulation)، قد يتوقف عن العمل إذا تغير التنفيذ الداخلي.  
**الأولوية:** منخفضة

#### D4. عدم وجود `__init__.py` في `src/` و `tests/`
**المكان:** مجلدات `src/` و `tests/`  
**التأثير:** مشاكل استيراد في بعض بيئات Python.  
**الأولوية:** منخفضة

---

## 3. ما هو مهم فعلياً للعمل عليه (أولويات محددة)

بناءً على قراءة الكود الفعلية، الترتيب التالي هو ما سيحسن الأداء ويقلل مخاطر الكشف بشكل ملموس:

### المرحلة 1 — فورية (أمن وأداء أساسي)

| # | المهمة | الملف | لماذا |
|---|--------|-------|------|
| 1 | إزالة `accounts.json` من git وحذف التوكنات الحقيقية | `accounts.json`، `.gitignore` | منع اختراق جميع الحسابات فوراً |
| 2 | استبدال جميع `print` بـ `logger` | `niko_coordinator.py`، `niko_token_extractor.py`، `niko_lucky_bag.py`، `dashboard.py` | منع تسرب التوكنات والأخطاء التفصيلية |
| 3 | تخزين الجلسات والتوكنات في SQLite بدلاً من JSON | `niko_client.py` (`save_account_full`، `_session_file`) | حماية الجلسات على مستوى القرص، استغلال البنية الجاهزة |
| 4 | نقل الأسرار (BODY_SECRET، PUBLIC_KEY، إلخ) إلى متغيرات البيئة | `config/settings.yaml`، `.env` | منع تسرب مفاتيح التشفير في الكود المصدر |

### المرحلة 2 — أداء البوتات (أهم ما يحسن السرعة والقدرة الاستيعابية)

| # | المهمة | الملف | لماذا |
|---|--------|-------|------|
| 5 | استبدال `requests` بـ `httpx.AsyncClient` أو `curl_cffi` مع `asyncio` | `niko_client.py` (`call()`، `__init__`) | توازي حقيقي بدلاً من `ThreadPoolExecutor` المتسلسل |
| 6 | استبدال `time.sleep()` بـ `asyncio.sleep()` | جميع ملفات البوتات | تحرير الخيوط أثناء فترات الانتظار |
| 7 | إضافة طبقة Cache (TTLCache) لاستجابات API المتكررة | `niko_client.py` (`call()`) | تقليل طلبات الشبكة المتكررة وتقليل احتمالية الكشف |
| 8 | تخزين القيم المشفرة الثابتة (module، method، appId) في `NikoClient.__init__` | `niko_client.py` | تقليل استهلاك CPU في التشفير المتكرر |

### المرحلة 3 — عدم الكشف والتخفي (أهم ما يقلل مخاطر الحظر)

| # | المهمة | الملف | لماذا |
|---|--------|-------|------|
| 9 | تطبيق Device Fingerprint Binding — معرّف جهاز ثابت لكل حساب | `niko_client.py` (`__init__`)، `niko_register.py` | AGENTS.mdsection 5 يمنع تدوير بصمات الأجهزة عشوائياً |
| 10 | إضافة دعم بروكسي Sticky IP لكل حساب | `config/settings.yaml` (قسم `proxies`)، `niko_client.py` (`__init__`، `call()`) | كل حساب على IP منفصل وثابت، يمنع الربط بين البوتات |
| 11 | تنفيذ `tls_session.py` مع محاكاة TLS ClientHello لأندرويد | ملف جديد `src/utils/tls_session.py` أو تعديل `niko_client.py` | جعل بصمة TLS تشبه تطبيق أندرويد الحقيقي (OkHttp) |
| 12 | تدوير User-Agent واقعي لأجهزة أندرويد مختلفة | `niko_client.py` (`_build_payload`، headers) | منع بصمة العميل الثابتة |

---

## 4. خطة المرحلة القادمة (المرحلة الإصلاحية)

### المرحلة التمهيدية — إصلاحات أساسية (مكتملة ✅)
تم إنجاز الإصلاحات التالية في جلسة 13 نوفمبر 2026:

| الإصلاح | الوصف | الحالة |
|---------|-------|--------|
| D1 | إضافة `FollowedAnchor` dataclass + `FollowedAnchorRepository` إلى `repositories.py` | ✅ |
| D1 | إضافة جدول `followed_anchors` وفهارسه إلى `db_manager.py` | ✅ |
| D2 | إضافة `public_msg_content` إلى `receive_packet()` في `niko_client.py` | ✅ |
| D4 | إنشاء `src/__init__.py` و `src/infrastructure/__init__.py` | ✅ |
| Config | إضافة أقسام `proxies` و `fingerprint` إلى `config/settings.yaml` | ✅ |
| Config | إنشاء `config/config.example.yaml` و `.env.example` | ✅ |
| Tests | إنشاء `tests/test_preparatory_fixes.py` — 10 اختبارات تعمل بنجاح | ✅ |
| Docs | توثيق استثناء UI-print في `AGENTS.md` القسم 4 | ✅ |

> **ملاحظة حول `print` في CLI files:** بعد المراجعة، تبيّن أن `print` في `niko_coordinator.py`، `niko_lucky_bag.py`، و `niko_token_extractor.py` هي **واجهة CLI تفاعلية** (شاشات ترحيب، أرصدة، تقارير، تعليمات للمستخدم) وليست logging. هذه الحالات موثقة كاستثناء مقبول في AGENTS.md القسم 4. أي `print` يُطبع بيانات داخلية حساسة (tokens، تفاصيل API) يجب استبداله بـ `logger`.

### الأسبوع 1 — تأمين الأساس (التالي)
1. إضافة `accounts.json` و `sessions/*.json` إلى `.gitignore` وإزالتها من git index (`git rm --cached`)
2. إنشاء `accounts.example.json` بقيم وهمية فقط
3. ~~إنشاء `.env` مثال مع متغيرات البيئة للأسرار~~ ✅ **تم** — `.env.example` و `config/.env.example` موجودان
4. مراجعة `niko_token_extractor.py` — التأكد من أن التوكن المستخرج لا يُطبع كاملاً بدون تشفير جزئي
5. ~~اختبار استيراد الوحدات (`import`)~~ ✅ **تم** — `ALL IMPORTS OK`

### الأسبوع 2 — نقل الجلسات إلى SQLite
1. تعديل `niko_client.py` لاستخدام `session_repo` من `src/infrastructure/database/repositories.py` بدلاً من `_session_file()` و `save_account_full()`
2. إضافة دالة هجرة لبيانات الجلسات الموجودة من JSON إلى SQLite
3. تعيين أذونات `chmod 600` على ملف قاعدة بيانات SQLite
4. اختبار حفظ وتحميل الجلسات عبر SQLite

### الأسبوع 3 — الأداء (Async I/O)
1. إضافة `httpx` و `asyncio` إلى `requirements.txt`
2. إعادة كتابة `NikoClient.call()` كدالة `async def` باستخدام `httpx.AsyncClient`
3. استبدال `time.sleep()` بـ `asyncio.sleep()` في جميع ملفات البوتات
4. إضافة `TTLCache` لطريقة `call()` مع TTL مناسب (30–60 ثانية للغرف، 5 دقائق للأرصدة)
5. اختبار تحميل حسابات متعددة وجلب الأرصدة بالتوازي الحقيقي

### الأسبوع 4 — التخفي ومكافحة الكشف
1. تطبيق Device Fingerprint Binding: تحديد `device_id` ثابت لكل حساب عند الإنشاء الأول وتخزينه في accounts/SQLite، عدم إعادة توليده أبداً
2. إضافة قسم `proxies` في `config/settings.yaml` مع دعم `NIKO_PROXY__...` وتكوين بروكسي مختلف (Sticky) لكل حساب
3. إنشاء `src/utils/tls_session.py` مع محاكاة TLS ClientHello باستخدام `curl_cffi` (`impersonate` لإصدار OkHttp على أندرويد)
4. تدوير User-Agent واقعي مرتبط بكل حساب بشكل ثابت

### الأسبوع 5 — اختبار وتوثيق
1. كتابة اختبارات وحدة للتشفير، CircuitBreaker، ClockSync، وقاعدة البيانات
2. اختبار فعلي مع السيرفر الحقيقي لقياس معدل النجاح وزمن الاستجابة
3. توثيق الإعدادات الجديدة في `config.example.yaml` و `docs/`
4. مراجعة الكود (PR Review) قبل الدمج في `develop`

---

## 5. مؤشرات نجاح (KPIs)

- معدل نجاح طلبات API > 95%
- زمن استجابة API < 500ms (بعد الانتقال للـ async)
- دعم 20+ بوت متزامن دون تدهور ملحوظ في الأداء
- عدم وجود توكنات أو أسرار في مستودع الكود
- جميع الجلسات مخزنة في SQLite مع أذونات محدودة
- بصمة جهاز ثابتة لكل حساب (بدون تدوير عشوائي)
- بروكسي Sticky IP منفصل لكل حساب

---

## 6. ملفات أولوية للتعديل

| الملف |理由 |
|-------|------|
| `niko_client.py` | قلب المشروع — التشفير، الجلسات، الطلبات، User-Agent، device_id |
| `niko_coordinator.py` | المنسق الرئيسي — `print`، `time.sleep()`، ThreadPoolExecutor |
| `config/settings.yaml` | الإعدادات — إضافة قسم `proxies`، نقل الأسرار إلى env |
| `accounts.json` | بيانات حساسة — إزالة من git، إنشاء example فقط |
| `.env` (جديد) | متغيرات البيئة للأسرار |
| `src/utils/tls_session.py` (جديد) | محاكاة TLS لأندرويد |
| `src/infrastructure/database/repositories.py` | إصلاح `FollowedAnchor` المفقود للهجرة |
| `niko_token_extractor.py` | إيقاف طباعة التوكنات مباشرة |

---

## ملخص تنفيذي

المشروع يمتلك بنية تحتية جيدة (SQLite جاهز، Circuit Breaker، Clock Sync، Logger موحد، تشفير AES + MD5)، لكنه يعاني من **مشاكل أمنية حرجة** (توكنات مكشوفة، جلسات في JSON نصي، AES-ECB، `print` يكشف معلومات) و**مشاكل أداء** (غياب asyncio، `time.sleep()` blocking، عدم وجود Cache) و**مشاكل تخفي** (User-Agent ثابت، غياب بصمة جهاز ثابتة، غياب بروكسي Sticky IP، غياب محاكاة TLS).

التركيز يجب أن يكون على: **تأمين البيانات الحساسة أولاً → الانتقال للبرمجة غير المتزامنة → تخزين الجلسات في SQLite → تطبيق Device Fingerprint Binding + بروكسي Sticky IP → محاكاة TLS لأندرويد**.
