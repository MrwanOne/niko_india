# 🗺️ خارطة الطريق لبدء Phase 2 — غير متزامن وحماية الشبكة

> ✅ **حالة Phase 2: قيد التنفيذ (In Progress)**
> P2-1 و P2-2: مكتملان ومُختبران — AsyncNikoClient + عزل التشفير.
> P2-3: مكتمل ومُختبر — TLS ClientHello impersonation + auto-detect (chrome131_android) + 42 اختباراً.
> P2-4: مكتمل ومُختبر — Sticky IP Proxy Manager + 40 اختباراً جديداً.
> P2-5: مكتمل ومُختبر — Device Fingerprint Binding (ثابت لكل حساب) + 36 اختباراً جديداً.
> P2-6: مكتمل ومُختبر — Session Persistence في SQLite (حفظ/استرداد الجلسة عند open/close) + 44 اختباراً.
> P2-7: مكتمل ومُختبر — اختبار الاتصال الحقيقي: معظم الحسابات تعمل بالكامل. 208 اختباراً إجمالاً.

---

## 1. ملخص Phase 1 (مكتمل ومدمج في develop)

| المهمة | الحالة |
|--------|--------|
| P1-1: config/settings.yaml + نقل الثوابت | ✅ مدمج |
| P1-2: SQLite WAL layer | ✅ مدمج |
| P1-3: Migration JSON → SQLite | ✅ مدمج |
| P1-4: Logger موحد | ✅ مدمج |
| P1-5: Circuit Breaker | ✅ مدمج |
| P1-7: Clock Sync (Δt) | ✅ مدمج |
| P1-8: توحيد معالجة الأخطاء | ✅ مدمج |

**PR #5 مفتوح للمراجعة:** `develop → main` — "Phase 1: Foundation Complete"

---

## 2. Phase 2 — غير متزامن وحماية الشبكة (الأسبوع 2)

**الهدف:** تسريع الاستدعاءات، تحسين التخفي (بدون كشف)، دعم بروكسي ثابت (Sticky IP) لكل بوت، وحفظ الجلسات من تطبيقات أندرويد حقيقية دون تدويرها.

> 🛡️ **تنبيه أمني مهم:** يُمنع تماماً تدوير الجلسات (Session Rotation) أو بصمات الأجهزة عشوائياً لتجنب كشف البوتات من قبل السيرفر. كل حساب يحتفظ بجلسته وبصمة جهازه وبروكسيه الثابت.

**إجمالي Phase 2:** ~41 ساعة عمل (يمكن تقسيمه على جلسات صغيرة) — **غير مفعّل للتنفيذ حالياً**.

### المهام بالتسلسل (لا تبدأ بال다음 قبل إنهاء السابق)

| # | المهمة | الملف | المسؤول | التقدير  | الحالة |
|---|--------|-------|---------|--------- |--------|
| 2.1 | تطوير `AsyncNikoClient` بـ `curl_cffi` / `httpx` | `src/infrastructure/client/base_client.py` | Backend 1 | 8 ساعات | ✅ مكتمل |
| 2.2 | عزل التشفير (AES/MD5) في `asyncio.to_thread` | `src/infrastructure/client/crypto.py` | Backend 1 | 5 ساعات | ✅ مكتمل |
| 2.3 | بناء `tls_session.py` مع محاكاة أندرويد | `src/infrastructure/client/tls_session.py` | Backend 1 | 5 ساعات | ✅ مكتمل |
| 2.4 | بناء `rotator.py` للبروكسيات (Sticky IP لكل حساب) | `src/infrastructure/proxies/rotator.py` | Backend 2 | 6 ساعات | ✅ مكتمل |
| 2.5 | بصمة جهاز ثابتة لكل حساب (بدون تدوير) | `src/infrastructure/client/fingerprint.py` | Backend 2 | 4 ساعات | ✅ مكتمل |
| 2.6 | حفظ الجلسات (Session Persistence) لكل حساب | `src/infrastructure/client/session_store.py` | Backend 2 | 4 ساعات | ✅ مكتمل |
| 2.7 | اختبار الاتصال غير المتزامن مع السيرفر الحقيقي | `tests/test_integration_p2.py` + `tests/run_p2_7.py` | QA | 6 ساعات | ✅ مكتمل |
| 2.8 | مراجعة ودمج Phase 2 | — | Tech Lead | 3 ساعات | ⏸️ قادم |

### Dependencies (ترتيب indispensables)
- **P2-1** يعتمد على **P1-2** (SQLite DB) ✅ مكتمل
- **P3-1 Scanner** يعتمد على **P2-1 Async Client**
- ⚠️ **تنبيه أمني:** يُمنع تماماً تدوير الجلسات أو بصمات الأجهزة عشوائياً لتجنب كشف البوتات من قبل السيرفر. كل حساب يحتفظ بجلسته وبصمة جهازه وبروكسيه الثابت.

---

## 3. دراسة पहले (قبل التنفيذ)

اقرأ هذه الملفات قبل البدء بأي مهمة:

```
docs/architecture_plan.md  — القسم 4.1 (عميل الشبكة)، القسم 2 (هيكلية المشروع)
docs/team_roadmap.md       — القسم 2 (Phase 2)
niko_client.py             — لفهم NikoClient الحالي وكيفية استدعاء API
src/utils/circuit_breaker.py  — لفهم نمط الحماية الحالي
src/utils/clock_sync.py      — لفهم توقيت السيرفر
```

### المكتبات المطلوبة لـ Phase 2
أضف إلى `requirements.txt`:
```
curl_cffi>=0.6.0   # أو httpx>=0.25.0 كبديل
```

---

## 4. هيكلية المجلدات المتوقعة بعد Phase 2

```
src/
  infrastructure/
    client/
      base_client.py       # AsyncNikoClient (حالياً niko_client.py مزامن)
      crypto.py            # AES/MD5 معزول في asyncio.to_thread
      tls_session.py       # جلسات TLS مع محاكاة أندرويد
      fingerprint.py       # بصمة جهاز ثابتة لكل حساب (بدون تدوير)
      session_store.py     # حفظ واسترداد جلسة كل حساب في SQLite (P2-6)
    proxies/
      rotator.py           # نظام بروكسي ثابت (Sticky IP) لكل حساب
    database/
      db_manager.py        # موجود (من Phase 1)
      repositories.py      # موجود (من Phase 1) + حفظ الجلسات
  utils/
    logger.py              # موجود (من Phase 1)
    circuit_breaker.py     # موجود (من Phase 1)
    clock_sync.py          # موجود (من Phase 1)
```

---

## 5. تعريف الانتهاء (Definition of Done) لكل مهمة في Phase 2

- [ ] الكود مكتمل ويعمل محليًا
- [ ] تم اختبار المهمة يدويًا
- [ ] تم كتابة اختبار وحدة إذا كان مناسبًا (في `tests/`)
- [ ] تم تحديث التوثيق إن لزم
- [ ] تم مراجعة الكود (PR Review) والموافقة عليه من Tech Lead
- [ ] تم الدمج في `develop`

---

## 6. سير العمل/git لكل مهمة

```bash
# 1.ابدأ يومك
git checkout develop
git pull origin develop

# 2. أنشئ فرعًا للمهمة
git checkout -b feature/P2-1-async-client

# 3. بعد الانتهاء، دفع وافتح PR
git push origin feature/P2-1-async-client
gh pr create --base develop --head feature/P2-1-async-client --title "P2-1: AsyncNikoClient"

# 4. بعد المراجعة والموافقة، يتم الدمج في develop
```

### تسمية الفروع المقترحة
```
feature/P2-1-async-client
feature/P2-2-crypto-isolation
feature/P2-3-tls-session
feature/P2-4-proxy-rotator
feature/P2-5-fingerprint-binding
feature/P2-6-session-persistence
```

---

## 7. اقتراح تقسيم الجلسات القادمة

| الجلسة | المهمة | الوقت المقدر |
|--------|--------|-------------|
| الجلسة 1 | P2-1: AsyncNikoClient (الجزء الأول) | 4 ساعات |
| الجلسة 2 | P2-1: AsyncNikoClient (الجزء الثاني + اختبار) | 4 ساعات |
| الجلسة 3 | P2-2: عزل التشفير في asyncio.to_thread | 5 ساعات |
| الجلسة 4 | P2-3: tls_session.py مع محاكاة أندرويد | 5 ساعات |
| الجلسة 5 | P2-4: rotator.py للبروكسيات | 6 ساعات |
| الجلسة 6 | P2-5 + P2-6: بصمات الأجهزة + Lazy Loading | 8 ساعات |
| الجلسة 7 | P2-7: اختبار الاتصال + مراجعة ودمج | 9 ساعات |

---

## 8. ماذا نبدأ به الآن؟

**المهمة الأولى:** P2-1 — `AsyncNikoClient` باستخدام `curl_cffi` / `httpx`

الخطوات الأولى:
1. اقرأ `niko_client.py` بالكامل لفهم جميع دوال API
2. اقرأ `docs/architecture_plan.md` القسم 4.1
3. أضف `curl_cffi` إلى `requirements.txt`
4. أنشئ فرع `feature/P2-1-async-client`
5. ابدأ تنفيذ `AsyncNikoClient` في `src/infrastructure/client/base_client.py`

---

> **ملاحظة:** لا تبدأ بـ Phase 3 قبل إكمال Phase 2 بالكامل، لأن Phase 3 يعتمد على Phase 2 (خاصة Async Client).
