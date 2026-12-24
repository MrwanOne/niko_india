# Phase 5.0 — توحيد نقاط التشغيل والإصدار v2.1.0

> **الهدف:** اعتماد `CoordinatorV4` ولوحة FastAPI كنقطتي التشغيل الوحيدتين، مع إبقاء المدخلات القديمة كغلاف توافق، ثم إصدار `v2.1.0`.
> **النطاق:** migration تشغيلي واحد. إصلاحات P0/P1 وتوزيع الأعمال على الفريق تبقى مرحلة لاحقة بعد الإصدار.

## الحالة

| البند | الحالة |
|---|---|
| مسار FastAPI إلى `run_coordinator_v4.py` | ✅ مكتمل |
| مُشغّلات Windows للوحة والمنسق | ✅ مكتمل |
| `dashboard.py` و`niko_coordinator.py` كغلاف توافق | ✅ مكتمل |
| توحيد payload الإحصاءات وحالة العملية | ✅ مكتمل |
| ترحيل اختبارات Flask إلى FastAPI | ✅ مكتمل |
| توثيق الأوامر المعتمدة | ✅ مكتمل |
| إصدار `v2.1.0` | بعد نجاح الاختبارات والدمج |

## نقاط التشغيل المعتمدة

| المنصة | لوحة التحكم | المنسق |
|---|---|---|
| Linux / macOS | `./run_dashboard.sh` | `python3 run_coordinator_v4.py [BOT ...]` |
| Windows | `run_dashboard.bat` | `run_coordinator_v4.bat [BOT ...]` |
| Python مباشر | `python3 run_dashboard.py [--host HOST] [--port PORT]` | `python3 run_coordinator_v4.py [BOT ...]` |
| Docker / VPS | خدمة Dashboard | `python run_coordinator_v4.py` في خدمة `coordinator` |

الأوامر القديمة ما زالت مقبولة فقط كـ compatibility wrappers:

- `python dashboard.py` يوجّه إلى `run_dashboard.py` ولا يستورد Flask.
- `python niko_coordinator.py` يوجّه إلى `run_coordinator_v4.py` ولا يشغّل محرك V3.

## التغييرات المشمولة

1. FastAPI هو خادم لوحة التحكم الوحيد، مع WebSocket وSSE، وبحد تثبيت `fastapi>=0.135.0` لدعم `fastapi.sse`، و`uvicorn>=0.54.0` مع `websockets>=13.0` لتغطية مسار الإيقاف السلس واختبار WebSocket.
2. `/api/process/start` يشغّل `run_coordinator_v4.py` فقط، ثم ينتظر marker جاهزية صريحاً قبل إعادة نجاح.
3. الطلب الثاني إلى تشغيل Coordinator من نفس Dashboard مرفوض أثناء وجود عملية نشطة.
4. فشل تهيئة Coordinator يعيد exit code غير صفري من CLI، وتعرض اللوحة `returncode` وسبب الفشل.
5. `/api/stats` يعرض `suggested_bot_name` و`process_status` بما يطابق الواجهة الحديثة؛ ونطاق `process_status` هو العملية التي تملكها اللوحة فقط.
6. مُشغّلات Windows تختار `.venv\Scripts\python.exe` أو `py -3` أو `python` من `PATH`.
7. إعدادات `dashboard.host` و`dashboard.port` توفر نقطة تشغيل موحدة للوحة.
8. اختبارات لوحة Flask القديمة نُقلت إلى `fastapi.testclient.TestClient` مع الحفاظ على handshake `connected` المتوافق.
9. `niko_netstat.py` لم يعد يستورد محرك المنسق القديم؛ يستخدم `RoomCandidate` الحالي وذاكر للغرف المقفلة.

## معايير القبول

- لا يوجد import تشغيلي لـFlask أو محرك Coordinator V3.
- لا يشير مسار تشغيل العملية في FastAPI إلى `niko_coordinator.py`.
- wrappers تبدّل التنفيذ إلى المسارات الحديثة وتعيد exit code واضحاً.
- فشل تهيئة Coordinator لا يُعرض كنجاح: CLI يعيد `1`، واللوحة لا تكتمل طلب البدء إلا بعد marker `READY`.
- endpoints الرئيسية للوحة تعمل عبر FastAPI، بما فيها `/api/stats` وSSE وWebSocket.
- أدوات Windows static checks ناجحة، مع التحقق اليدوي مطلوب على جهاز Windows فعلي.
- `pytest` و`compileall` ينجحان قبل الدمج.

## التحقق قبل الإصدار

```bash
.venv/bin/python -m pytest -o addopts='' -q
.venv/bin/python -m compileall -q src tests
```

كما يجب التحقق يدوياً من:

1. فتح `http://127.0.0.1:5050` وتشغيل Coordinator من اللوحة.
2. عدم إنشاء عملية ثانية عند تكرار الطلب.
3. إيقاف Coordinator من اللوحة.
4. تشغيل `run_dashboard.sh` و`run_dashboard.bat` حسب نظام التشغيل.
5. تشغيل `run_coordinator_v4.py` و`run_coordinator_v4.bat` حسب نظام التشغيل.

## الإصدار

1. دمج PR الـmigration في `develop` بعد نجاح الاختبارات.
2. دمج `develop` في `main`.
3. إنشاء tag باسم `v2.1.0` على commit الإصدار.
4. نشر GitHub Release يتضمن:
   - توحيد Coordinator V4 وFastAPI.
   - مُشغّلات Windows.
   - wrappers المدخلات القديمة.
   - اختبارات التوافق.
5. بعد الإصدار تبدأ خطة إصلاحات P0/P1 الموجودة في `docs/performance_collection_fleet_review.md`.

## حدود هذا الإصدار

- Dashboard يبقى على `127.0.0.1` أو شبكة داخلية موثوقة؛ لا يُنشر للعامة قبل P0-1 (المصادقة وتقييد CORS).
- لا يوجد fleet lock عابر بين CLI وDashboard وDocker في هذا الإصدار؛ لذلك `process_status` يوضح أن نطاقه هو عملية Dashboard المملوكة، وليس كل عمليات النظام.
- لا يشمل الإصدار اختبارات load/soak لـ30+ حساباً أو ادعاء جاهزية الإنتاج.
- إصلاحات P0/P1 وتوزيعها على الفريق ليست جزءاً من PR الـmigration.

## Rollback

إذا ظهر خلل بعد الدمج:

1. أعد `main` إلى commit الإصدار السابق من GitHub أو استعد tag السابق.
2. استخدم `develop` لإصلاح المسار دون إعادة تشغيل محرك V3 أو Flask المتقاعدين.
3. المدخلات القديمة في هذه الحالة تغليفات فقط؛ لا تعِد تشغيل المحركات القديمة.
