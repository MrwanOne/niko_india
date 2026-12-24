# 🤖 Coordinator V4 — نقاط تشغيل المنسق

> **نقطة التشغيل المعتمدة:** `run_coordinator_v4.py`
> **غلاف التوافق القديم:** `niko_coordinator.py` يوجّه إلى V4 فقط ولا يحتوي محركاً موازياً.

## التشغيل

### Linux وmacOS

```bash
# جميع الحسابات المفعّلة
python3 run_coordinator_v4.py

# حسابات محددة
python3 run_coordinator_v4.py bot1 bot2 bot3
```

### Windows

```bat
run_coordinator_v4.bat
run_coordinator_v4.bat bot1 bot2 bot3
```

يستخدم مُشغّل Windows البيئة المحلية `.venv` إن وُجدت، ثم `py -3`، ثم `python` من `PATH`. لا يحتاج WSL أو Docker.

### غلاف التوافق

الأمر القديم ما زال يعمل لكنه deprecated:

```bash
python3 niko_coordinator.py bot1
```

يطبع رسالة توضيح ثم ينفذ `run_coordinator_v4.py` بنفس الوسائط.

## البنية

```text
run_coordinator_v4.py
        │
        ▼
CoordinatorV4
  ├── AccountPool          تحميل الحسابات وفتح الجلسات وإدارتها
  ├── ScannerService       Producer: مسح الغرف وإنتاج RoomCandidate
  ├── PriorityQueue        ترتيب المرشحين حسب الأولوية
  ├── SniperService        Consumer: تخصيص الكتائب والاقتناص
  ├── RealtimeEventDispatcher / NikoSocketClient
  └── DashboardEventBridge  أحداث لحظية اختيارية إلى FastAPI
```

- `ScannerService` يبحث في Popular وExplore، ويزيل الغرف المغلقة أو غير المؤهلة.
- `RoomCandidate` و`Packet` يحددان نوع الحقيبة، شرطها، قيمتها، ووقت فتحها.
- `SniperService` يختار الكتيبة، ينفذ المتابعة أو رسالة Scout عند الحاجة، ثم ينسق الاستلام المتزامن.
- `CoordinatorV4` يدير التهيئة، التشغيل، الاستراحات الدورية، الإغلاق النظيف، وتقرير الأرصدة النهائي.

## الإعدادات

تُضبط القيم في `config/settings.yaml`، وتُستخدم أهم المجموعات التالية:

| الإعداد | الغرض |
|---|---|
| `coordinator.max_runtime_h` | أقصى مدة تشغيل متواصلة |
| `coordinator.rest_every_min` | الفترة قبل الاستراحة الدورية |
| `coordinator.rest_duration_min` | مدة الاستراحة |
| `scanner.interval_fast/normal/idle` | وتيرة المسح حسب قرب الحقيبة |
| `scanner.popular_pages` / `explore_pages` | عمق المسح |
| `scanner.inspect_concurrency` | أقصى عدد غرف مفحوصة بالتوازي |
| `sniper.squad_size_small/medium/full` | أحجام الكتائب |
| `sniper.double_recv_*` | إعدادات الاستلام المزدوج |
| `sniper.pre_follow_window_*` | نافذة المتابعة المسبقة |
| `socket.enabled` | تفعيل قناة السوكت اللحظية |
| `dashboard.bridge_enabled` | بث أحداث المنسق إلى لوحة FastAPI |
| `dashboard.coordinator_startup_timeout_s` | أقصى انتظار لتهيئة Coordinator قبل فشل البدء من اللوحة |

## التشغيل من لوحة التحكم

زر تشغيل المنسق في FastAPI يستدعي `run_coordinator_v4.py` عبر `/api/process/start`. ينتظر المسار marker جاهزية صريحاً بعد اكتمال التهيئة وبدء الخدمات، ولا يعيد نجاحاً قبل ذلك. أثناء تشغيل العملية، يرفض المسار طلباً ثانياً من نفس عملية Dashboard.

> هذه الحماية داخل عملية Dashboard وليست fleet lock عابراً للعمليات. لا تشغّل Coordinator من CLI وDocker ولوحة التحكم في الوقت نفسه على الحسابات نفسها.

## الإيقاف

- `Ctrl+C` يطلب إغلاقاً نظيفاً.
- توقف لوحة FastAPI العملية التي شغّلتها تلقائياً عند إيقاف التطبيق.
- تُحفظ الجلسات في SQLite، وتُحدّث ذاكرة الغرف المغلقة بطريقة ذرّية.

## الفحص السريع

```bash
python -m pytest -o addopts='' -q \
  tests/test_coordinator_v4.py \
  tests/test_scanner_service.py \
  tests/test_sniper_service.py \
  tests/test_entrypoint_migration.py
```

## حدود التشغيل

- Dashboard محلي أو داخل شبكة موثوقة في `v2.1.0`؛ لا يُنشر للعامة قبل إضافة المصادقة وتقييد CORS.
- لا يوجد بعد في `v2.1.0` قفل موحّد بين CLI وDashboard وDocker؛ هذه من إصلاحات P0 اللاحقة.
- اختبارات الحمل 30+ حساباً ونتائج الإنتاجية ليست جزءاً من هذا الإصدار.
