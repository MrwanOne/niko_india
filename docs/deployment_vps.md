# 🚀 دليل النشر على الـ VPS — تشغيل لوحة التحكم 24/7 (P5-2)

> تشرح هذه الوثيقة خطوات نشر لوحة التحكم اللحظية (`src/api/main.py` — FastAPI + WebSocket) بشكل دائم على الخادم الافتراضي **VPS** وفق مهمة **P5-2** من `docs/team_roadmap.md`. هناك خياران متكافئان: **الخيار A عبر Docker Compose** (الموصى به لعزلة البيئة وسهولة التحديث)، و**الخيار B عبر systemd** (للخوادم العارية بدون Docker). جميع الأمثلة تفترض المنفذ `5050`.

---

## 📋 المتطلبات المسبقة

* خادم VPS بنظام Linux (Ubuntu/Debian) وصلاحيات `sudo`.
* المستودع مستنسخ على الخادم مع سجلات محدثة (`git pull origin develop`).
* للخيار A: تثبيت **Docker Engine** و**Docker Compose v2**:
  ```bash
  curl -fsSL https://get.docker.com | sh
  docker compose version
  ```
* للخيار B: بيئة افتراضية جاهزة `.venv` مع المتطلبات:
  ```bash
  python3 -m venv .venv && .venv/bin/pip install -r requirements.txt
  ```

> ⚠️ **قبل أي خيار:** يجب أن يوجد ملف `accounts.json` حقيقي على المضيف (انسخ القالب عند الحاجة: `cp accounts.example.json accounts.json`)، وتأكد من وجود مجلدات `sessions/` و `data/` و `config/` و `logs/`.

---

## 🐳 الخيار A — Docker / Docker Compose (الموصى به)

### 1) البناء والتشغيل

```bash
# نسخ ملف متغيرات البيئة السرية (اختياري):
cp .env.example .env

# البناء والتشغيل في الخلفية:
docker compose up -d --build
```

يستخدم `docker-compose.yml` الحاوية `niko-dashboard` مع `restart: unless-stopped`، فتعود الخدمة للعمل تلقائياً بعد أي انهيار أو إعادة تشغيل للخادم. الملفات الحساسة (`accounts.json`، الجلسات، قاعدة SQLite، الإعدادات، السجلات) تُثبَّت كـ **bind mounts** من المضيف ولا تُخزن داخل الصورة، لذا لا تُفقد بياناتك عند إعادة البناء أو حذف الحاوية.

### 2) المتابعة والسجلات

```bash
docker compose logs -f dashboard      # سجلات لحظية
docker compose ps                     # حالة الحاوية (Healthy/Unhealthy)
curl http://127.0.0.1:5050/api/logs   # فحص الصحة اليدوي
```

يؤكد فحص الصحة (HEALTHCHECK) داخل الصورة على `http://127.0.0.1:5050/api/logs` دورياً عبر `urllib` (صور `slim` لا تحتوي `curl`).

### 3) دورة التحديث (سحب نسخة جديدة)

```bash
git pull origin develop
docker compose up -d --build   # يعيد البناء والتبديل دون فقدان البيانات المثبتة
```

### 3.5) تشغيل المنسق العام (Coordinator V4) كخدمة دائمة

المنسق يُشغَّل كخدمة **اختيارية** بنفس الصورة (Docker Compose profiles) — تظل حية حتى لو أعدت بناء أو تشغيل لوحة التحكم، ويعيد `restart: unless-stopped` تشغيلها بعد أي انهيار:

```bash
# تشغيل اللوحة + المنسق معاً:
docker compose --profile coordinator up -d

# أو إضافة المنسق إلى تشغيل قائم:
docker compose --profile coordinator up -d coordinator

# متابعة سجلات المنسق اللحظية:
docker compose logs -f coordinator

# إيقاف المنسق فقط (ترسل SIGINT → مسار إيقاف أنيق عبر KeyboardInterrupt):
docker compose stop coordinator
```

الخدمة تُفعِّل جسر الأحداث اللحظية (M2.4) تلقائياً عبر متغيرات البيئة `NIKO_DASHBOARD__BRIDGE_ENABLED=true` و`NIKO_DASHBOARD__URL=http://dashboard:5050/api/events/publish` — فتصل أحداث الصناديق والأمطار والهدايا إلى مراقب الغرف في اللوحة فوراً.

لتشغيل بوتات محددة بدل جميع الحسابات المفعّلة، عدّل `command:` داخل `docker-compose.yml`:

```yaml
command: python run_coordinator_v4.py bot1 bot2
```

> ⚠️ **قاعدة صارمة (سلامة التشغيل):** لا تُشغِّل `run_coordinator_v4.py` محلياً بينما خدمة `coordinator` في Docker تعمل — نفس الحسابات ستُحمَّل في عمليتين معاً، فيدخل الحساب نفسه الغرفة مرتين ويُقتنص الصندوق نفسه من عمليتين. اختر طريقة تشغيل واحدة: إما خدمة Docker (للنشر الدائم) أو من لوحة التحكم زر التشغيل (للتجربة المحلية) — ليس الاثنين معاً.

> 💡 **حد SQLite:** يسمح WAL للوحة والمنسق، وهما عمليتان منفصلتان، بمشاركة ملف قاعدة البيانات عبر اتصال SQLite مستقل لكل عملية. الخلل المرصوم في P0-4 هو داخل العملية الواحدة: يعيد `DatabaseManager` استخدام `sqlite3.Connection` نفسها عبر threads المتوازية، مما يسمح بتعارض `BEGIN`/`rollback`. قبل P5-3 يجب عزل كل transaction في connection مستقلة داخل العملية وفق [مراجعة أداء الأسطول والجمع](./performance_collection_fleet_review.md)، مع الإبقاء على مشاركة ملف WAL بين العمليتين.

### 4) الإيقاف وإزالة الصورة

```bash
docker compose down            # يوقف الحاوية (يبقي الملفات المثبتة كما هي)
docker rmi niko-dashboard:latest   # حذف الصورة عند الحاجة فقط
```

---

## ⚙️ الخيار B — systemd (بدون Docker)

مناسب للخوادم التي تديرها مباشرة عبر بيئة افتراضية `.venv`:

```bash
# 1) عدّل User= والمسارات داخل الوحدة ثم انسخها:
sudo cp deploy/niko-dashboard.service /etc/systemd/system/

# 2) إعادة تحميل التعريفات وتفعيل الخدمة (تشغيل + إقلاع تلقائي):
sudo systemctl daemon-reload
sudo systemctl enable --now niko-dashboard

# 3) المتابعة:
systemctl status niko-dashboard
journalctl -u niko-dashboard -f
```

الوحدة مضبوطة على `Restart=always` و `RestartSec=5`، فتُعاد الخدمة للعمل تلقائياً بعد أي انهيار. لتعديل المنفذ أو العنوان، حرّر سطر `ExecStart=` ثم نفّذ `daemon-reload` و `restart niko-dashboard`.

---

## 🌐 البروكسي العكسي (nginx + WebSocket)

> **مهم:** نقطة النهاية اللحظية `/ws/events` من نوع **WebSocket**، وتحتاج ترويسات `Upgrade` و `Connection` صراحةً — بدونها ستفشل شاشات الهواتف اللحظية (Phone Panels) خلف nginx.

كتلة إعداد أدنى داخل `server`:

```nginx
location /ws/events {
    proxy_pass http://127.0.0.1:5050;
    proxy_http_version 1.1;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection "upgrade";
    proxy_read_timeout 3600s;   # إبقاء اتصال WS مفتوحاً دون قطع
}

location / {
    proxy_pass http://127.0.0.1:5050;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
}
```

ثم:

```bash
sudo nginx -t && sudo systemctl reload nginx
```

---

## 🔥 الجدار الناري وربط الواجهات (Binding)

* **داخل Docker:** يشغّل التطبيق على `0.0.0.0` داخل الحاوية (لأجل فحص الصحة الداخلي)، والتحكم بالكشف يتم عبر `ports: "5050:5050"`. لتقييد الوصول محلياً فقط خلف nginx، استبدل السطر بـ `ports: - "127.0.0.1:5050:5050"`.
* **بدون Docker (systemd):** `ExecStart=` مضبوط افتراضياً على `0.0.0.0` ليصل إليها nginx محلياً؛ إن كنت لا تستخدم بروكسي عكسي خارجي فبدّله إلى `127.0.0.1`.
* ⚠️ **لا تكشف لوحة التحكم للإنترنت مباشرة أبداً** — الواجهة حالياً بلا مصادقة وتحكم كامل بالبوتات. إن لزم الوصول البعيد: استخدم nginx خلف HTTPS مع مصادقة (`auth_basic`) أو نفق SSH:

```bash
ssh -L 5050:127.0.0.1:5050 user@your-vps   # ثم افتح http://localhost:5050 محلياً
```

---

## 💾 النسخ الاحتياطي (Backup)

الملفات الحيوية التي يجب نسخها دورياً (كرون يومي مثلاً):

| الملف / المجلد | المحتوى |
| :--- | :--- |
| `accounts.json` | بيانات الحسابات والتوكنات (الأهم) |
| `sessions/` | ملفات الجلسات لكل حساب |
| `data/niko_clean.db` | قاعدة بيانات SQLite (WAL) للجلسات والأرباح |
| `config/settings.yaml` | إعدادات التشغيل |

```bash
# مثال كرون يومي الساعة 3 صباحاً:
0 3 * * * tar -czf /root/backups/niko-$(date +\%F).tar.gz -C /path/to/niko_clean accounts.json sessions data config
```

> 💡 ملاحظة Docker: الحاويات لا تحفظ الحالة — المجلدات أعلاه مثبتة من المضيف عبر `volumes`، لذا نسخها احتياطياً على المضيف يكفي.

---

## 🔐 ملاحظة صلاحيات الأحجام المثبتة (Docker فقط)

تعمل الحاوية بمستخدم غير جذري بمعرف **UID 1000**. إن ظهرت أخطاء "Permission denied" في `logs/` أو `data/`، طابق الملكية على المضيف:

```bash
chown -R 1000:1000 sessions data config logs accounts.json
```

أو أنشئ مستخدم النشر على الخادم بمعرف `1000` ليتطابق تلقائياً.
