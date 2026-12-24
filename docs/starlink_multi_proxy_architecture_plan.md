# خطة العمل والتصميم المعماري: محرك توليد وتوزيع البروكسيات المتعددة لستارلينك
## Starlink Multi-Egress Proxy Multiplexer (SMEP)

> **آخر تحديث:** 2026-11-21 | **الفرع:** `feature/starlink-multi-proxy-engine`
> **آخر commit:** `e3fac44` — fix(network): cross-platform support, virtual-iface filter, health_check, SMEP settings

---

## 1. الملخص التنفيذي والسياق العام

**المشكلة التي يحلها SMEP:**
تشغيل أسطول حسابات بوت متزامن على شبكة إنترنت مشتركة يُنشئ تحديات جوهرية: الحسابات تتشارك نفس مخرج الاتصال، وفي بيئات الدمج (Dual-WAN / Multi-WAN) تقفز الطلبات عشوائياً بين المخارج، مما يكشف الحسابات لأنظمة الحماية فوراً. الحل عبر VPS خارجية مكشوف بدوره لأن أيبيهات مراكز البيانات محظورة.

**سيناريوهات الاستخدام التي يُعالجها SMEP:**
- **السيناريو أ:** مصدر إنترنت واحد (صحن ستارلينك أو خط إنترنت منزلي أو شبكة 4G) — الحاجة لعزل جلسات الحسابات مع مخرج مشترك.
- **السيناريو ب:** مصدران أو أكثر (Dual-WAN: صحنان، أو خط أرضي + 4G، أو أي تركيبة) — الحاجة لتثبيت كل حساب على مسار محدد منعاً للقفز العشوائي.
- **السيناريو ج:** IPv6 متاح — الحاجة لتوزيع الحسابات على عناوين IPv6 عامة فريدة من نطاق `/56`.

**الحل المعماري المنفَّذ:**
أداة موحدة مدمجة في النظام: **`Starlink Multi-Egress Proxy Multiplexer (SMEP)`**، تقوم باكتشاف قدرات الشبكة المحلية تلقائياً وتوليد منافذ بروكسي HTTP-CONNECT محلية (`127.0.0.1:PORT`، ...) تعزل جلسة كل حساب في نفق شبكي مستقل ثابت.

---

## 2. بنية الملفات والمكونات المُنجزة

```
src/infrastructure/network/
├── __init__.py                  # تهيئة الحزمة
├── starlink_probe.py            # وحدة الفحص والتشخيص الشامل للشبكة
├── proxy_multiplexer.py         # محرك المنافذ المحلية (asyncio HTTP-CONNECT Proxy)
└── starlink_manager.py          # المنسق الرئيسي للخدمة (Orchestrator)

scripts/
├── run_network_probe.py         # أداة CLI لتشغيل الفحص الشبكي وحده
└── run_starlink_proxy.py        # أداة CLI لتشغيل المحرك SMEP كـ daemon

tests/
└── test_starlink_proxy.py       # 7 اختبارات (وحدة + تكامل) — 7/7 ناجحة ✅

docs/
├── starlink_multi_proxy_architecture_plan.md   # هذا الملف (خطة العمل)
└── local_proxy_multiplexing_architecture.md    # وثيقة الفريق (شرح مبسط + مخططات)

config/
└── settings.yaml                # قسم starlink_multiplexer مضاف
```

---

## 3. مراحل التنفيذ والحالة الفعلية

### المرحلة 1: وحدة الفحص والتشخيص الشامل للشبكة (Network Probe Module) ✅ مكتملة

**الهدف:** استكشاف بيئة شبكة المضيف تلقائياً وتحديد أفضل استراتيجية.

| المهمة | الملف/الدالة | الحالة |
|--------|-------------|--------|
| فحص كروت الشبكة (Linux: `ip -j addr`, Windows: `socket.getaddrinfo`) | `_discover_interfaces_linux()` / `_discover_interfaces_windows()` | ✅ |
| فحص البوابة الافتراضية (Linux: `ip route`, Windows: `route print`) | `_discover_gateways()` | ✅ |
| فحص الـ Public IPv4 والـ ASN / ISP عبر `ipinfo.io` | `_discover_public_ipv4()` | ✅ |
| فحص IPv6 العام الوظيفي | `_discover_public_ipv6()` | ✅ |
| تحديد الاستراتيجية التلقائية (`ipv6_multiplexing` / `multi_interface_routing` / `micro_tunnels`) | `_determine_strategy()` | ✅ |
| **فلترة الواجهات الافتراضية** (docker/virbr/veth) — إصلاح إيجابي كاذب | `_is_physical_interface()` + `_VIRTUAL_IFACE_PREFIXES` | ✅ مُصلح |
| حفظ تقرير JSON في `config/network_probe_report.json` | `_save_report()` | ✅ |

**الاستراتيجيات الثلاث التي يقررها الفحص:**

| الاستراتيجية | شرط التفعيل | المعنى الفعلي |
|-------------|------------|--------------|
| `ipv6_multiplexing` | وجود IPv6 عام وظيفي | كل منفذ يمكن أن يحصل على IPv6 مختلف من نطاق `/56` ستارلينك |
| `multi_interface_routing` | وجود كرتي شبكة فيزيائيتين فعليتين (وليس Docker/virbr) | صحنان مختلفان → بوابتان مختلفتان |
| `micro_tunnels` | صحن واحد + IPv4 فقط | عزل الجلسات مع مخرج واحد مشترك |

> [!WARNING]
> **إصلاح تم:** كان `_determine_strategy()` يَعُدّ واجهات Docker و libvirt الافتراضية كواجهات فيزيائية، مما يُرجع `multi_interface_routing` كذباً على أجهزة المطورين التي تعمل بها Docker. تم إصلاحه بإضافة `_is_physical_interface()` التي تُصفّي الأسماء التالية: `docker*`, `virbr*`, `veth*`, `br-*`, `vmnet*`, `vboxnet*`, `tun*`, `tap*`, `lo`.

---

### المرحلة 2: محرك توجيه البروكسيات المتعددة (Core Proxy Multiplexer Engine) ✅ مكتملة

**الهدف:** خادم بروكسي HTTP-CONNECT محلي خفيف جداً مبني على `asyncio`.

| المهمة | الملف/الدالة | الحالة |
|--------|-------------|--------|
| خادم بروكسي HTTP CONNECT محلي | `LocalProxyMultiplexer` في `proxy_multiplexer.py` | ✅ |
| استماع على N منفذ متزامن (`base_port+1`, `base_port+2`, ...) | `start()` / `servers` dict | ✅ |
| نفق ثنائي الاتجاه عالي الكفاءة (`asyncio.StreamReader`) | `_pipe()` مع `_BUFFER_SIZE = 65536` | ✅ |
| ربط الاتصال الخارجي بـ `local_addr` محدد (source IP binding) | `_open_bound_connection()` | ✅ |
| حماية `SO_BINDTODEVICE` — Linux فقط | guard `if not _IS_WINDOWS` | ✅ مُصلح |
| حد أقصى لزمن الاتصال (Connection Timeout) | `asyncio.wait_for(timeout=10.0)` | ✅ مُصلح |
| تتبع إحصائيات كل منفذ (طلبات / بايتات) | `ProxyPortRoute` dataclass | ✅ |
| إيقاف نظيف (Graceful Shutdown) | `stop()` + `await writer.wait_closed()` | ✅ مُصلح |

**الثوابت المُستخدمة:**
```python
_IS_WINDOWS = platform.system() == "Windows"
_CONNECT_TIMEOUT_S = 10.0   # حد أقصى لزمن الاتصال بالوجهة
_BUFFER_SIZE = 65536         # حجم بفر نقل البيانات (64 KB)
```

---

### المرحلة 3: الدمج مع نظام البوت والإعدادات (Integration & Configuration) ✅ مكتملة

| المهمة | الملف/الوصف | الحالة |
|--------|------------|--------|
| المنسق الرئيسي للخدمة | `StarlinkMultiProxyService` في `starlink_manager.py` | ✅ |
| تشغيل الفحص ثم المحرك دفعة واحدة | `initialize_and_start(bot_names=[...])` | ✅ |
| تسجيل المنافذ في `proxy_manager.register_proxy()` | ربط تلقائي مع `ProxyRotator` | ✅ |
| تحذير عند تجاوز الحد الآمن للحسابات | `_MAX_SAFE_ACCOUNTS_PER_EGRESS = 3` | ✅ مُضاف |
| فحص صحة المنافذ (TCP Ping) | `health_check()` | ✅ مُضاف |
| إعدادات YAML كاملة موثقة | `config/settings.yaml → proxies.starlink_multiplexer` | ✅ مُضاف |
| أداة CLI لتشغيل الخدمة | `scripts/run_starlink_proxy.py` | ✅ |
| أداة CLI للفحص الشبكي وحده | `scripts/run_network_probe.py` | ✅ |

---

### المرحلة 4: الاختبارات الصارمة والتحقق ✅ مكتملة — 7/7 ناجحة

| الاختبار | ما يتحقق منه | الحالة |
|---------|------------|--------|
| `test_probe_determination_logic` | الاستراتيجيات الثلاث تُختار بشكل صحيح | ✅ |
| `test_probe_virtual_interface_filter` | واجهات Docker/virbr/veth لا تُحسب كفيزيائية | ✅ جديد |
| `test_probe_physical_interface_detection` | تصنيف 10 واجهات فيزيائية + 11 افتراضية بدقة | ✅ جديد |
| `test_probe_platform_detection` | `_IS_WINDOWS` يعكس النظام الفعلي | ✅ جديد |
| `test_proxy_multiplexer_lifecycle` | بدء وإيقاف 3 منافذ وفحص الإحصائيات | ✅ |
| `test_proxy_connect_tunneling` | نفق HTTP CONNECT كامل بين عميل وسيرفر وهمي | ✅ |
| `test_starlink_service_orchestration` | تكامل كامل probe → multiplexer → proxy_manager | ✅ |

---

## 4. أوامر التشغيل

```bash
# 1. تشغيل فحص الشبكة فقط (يحفظ التقرير في config/network_probe_report.json)
python scripts/run_network_probe.py

# 2. تشغيل محرك SMEP كـ daemon مع 10 منافذ ابتداءً من المنفذ 20900
python scripts/run_starlink_proxy.py --base-port 20900 --num-ports 10

# 3. تشغيل الاختبارات
.venv/bin/pytest tests/test_starlink_proxy.py -v
```

---

## 5. الإعدادات في `config/settings.yaml`

```yaml
proxies:
  mode: "sticky"              # غيّر إلى "starlink_multiplexer" لتفعيل SMEP
  starlink_multiplexer:
    enabled: false
    base_port: 20900          # أول منفذ (يتم تخصيص base_port+1, +2, ...)
    num_ports: 10             # الحد الأقصى للبوتات المتزامنة
    host: "127.0.0.1"        # لا تغيّر إلى 0.0.0.0 (أمان)
    max_accounts_per_egress: 3
    health_check_interval: 60
```

---

## 6. التوافق مع أنظمة التشغيل

| الميزة | Linux | Windows |
|--------|-------|---------|
| فحص كروت الشبكة | ✅ `ip -j addr` | ✅ `socket.getaddrinfo` |
| فحص البوابة | ✅ `ip route show` | ✅ `route print 0.0.0.0` |
| `SO_BINDTODEVICE` (ربط الواجهة) | ✅ | ❌ محمي (مُتجاهَل تلقائياً) |
| خادم البروكسي المحلي | ✅ | ✅ |
| أدوات CLI | ✅ | ✅ |

---

## 7. الأخطاء المُصلحة (Changelog)

| commit | الإصلاح |
|--------|---------|
| `e3fac44` | إضافة `_is_physical_interface()` لاستبعاد Docker/virbr — إصلاح إيجابي كاذب في `_determine_strategy()` |
| `e3fac44` | حماية `SO_BINDTODEVICE` بـ `if not _IS_WINDOWS` |
| `e3fac44` | إضافة `asyncio.wait_for(timeout=10.0)` لمنع تعليق الاتصالات |
| `e3fac44` | إضافة `_MAX_SAFE_ACCOUNTS_PER_EGRESS = 3` وتحذير في `initialize_and_start()` |
| `e3fac44` | إضافة `health_check()` — TCP ping لكل منفذ |
| `e3fac44` | إضافة قسم `starlink_multiplexer` في `config/settings.yaml` |
| `f74da2f` | الإنشاء الأولي لجميع مكونات SMEP |

---

## 8. المرحلة القادمة (Phase 5 — SMEP)

| المهمة | الوصف | الأولوية |
|--------|-------|---------|
| **IPv6 Source Binding الفعلي** | عند تفعيل IPv6، تعيين عنوان IPv6 فريد من نطاق `/56` ستارلينك لكل منفذ | 🔴 عالية |
| **Local VPS Mesh** | ربط أجهزة متعددة (Raspberry Pi / لابتوب قديم) عبر Tailscale لأيبيهات مختلفة | 🟡 متوسطة |
| **Stress Testing** | 30+ بوت متزامن على SMEP لقياس الذاكرة والاستقرار | 🟡 متوسطة |
| **Dashboard Integration** | عرض إحصائيات منافذ SMEP في لوحة التحكم FastAPI | 🟢 مستقبلية |
| **Peer Relay App** | تطبيق Termux على هاتف 4G لاستخدام أيبيهات مختلفة من الشبكة المحمولة | 🟢 مستقبلية |
