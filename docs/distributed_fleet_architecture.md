# 🌐 دليل المعمارية الموزعة وتشغيل الأسطول على الأجهزة المتعددة (Distributed Fleet Architecture)
> **دليل هندسي شامل لتحويل Niko Bot إلى أسطول موزع يعمل عبر الهواتف، الراوترات (OpenWrt)، وأجهزة الحوسبة المصغرة (Raspberry Pi / TV Boxes)**

---

## 📌 الفهرس
1. [المقدمة: لماذا التحول إلى المعمارية الموزعة (Distributed Architecture)؟](#1-المقدمة-لماذا-التحول-إلى-المعمارية-الموزعة-distributed-architecture)
2. [المعمارية الموصى بها: القائد والعمال (Master-Worker Architecture)](#2-المعمارية-الموصى-بها-القائد-والعمال-master-worker-architecture)
3. [بروتوكول التنسيق فائق السرعة بين الأجهزة (Low-Latency Event Bus)](#3-بروتوكول-التنسيق-فائق-السرعة-بين-الأجهزة-low-latency-event-bus)
4. [دليل التشغيل على أجهزة الراوتر (OpenWrt / Entware Routers)](#4-دليل-التشغيل-على-أجهزة-الراوتر-openwrt--entware-routers)
5. [دليل التشغيل على الهواتف الذكية (Android Phones عبر Termux)](#5-دليل-التشغيل-على-الهواتف-الذكية-android-phones-عبر-termux)
6. [دليل التشغيل على أجهزة الحوسبة المصغرة (Raspberry Pi / Armbian TV Boxes)](#6-دليل-التشغيل-على-أجهزة-الحوسبة-المصغرة-raspberry-pi--armbian-tv-boxes)
7. [الربط الشبكي الافتراضي الآمن (ZeroTier / Tailscale Mesh)](#7-الربط-الشبكي-الافتراضي-الآمن-zerotier--tailscale-mesh)
8. [استراتيجية الشبح لمنع الحظر (The Ghost Fleet Anti-Ban Matrix)](#8-استراتيجية-الشبح-منع-الحظر-the-ghost-fleet-anti-ban-matrix)
9. [مقارنة أنماط التشغيل ودراسة الجدوى الفنية](#9-مقارنة-أنماط-التشغيل-ودراسة-الجدوى-الفنية)

---

## 1. المقدمة: لماذا التحول إلى المعمارية الموزعة (Distributed Architecture)؟

في الوضع الحالي، تعمل جميع البوتات (14+ حساب) من جهاز حاسوب أو سيرفر واحد بنفس عنوان الـ IP والاتصال. يترتب على ذلك تحديات حقيقية:
- **مخاطر الـ Rate Limit والحظر الجماعي:** عند إرسال 14 طلباً في نفس الثانية من نفس الـ IP، تستنفر جدران الحماية (WAF / Akamai) ويحدث خطأ قطع الاتصال `10054`.
- **تكلفة البروكسيات العالية:** شراء 14 بروكسي سكني دوار (Residential Proxies) عالي الجودة مكلف شهرياً ومعرض للبطء المفاجئ.
- **استهلاك الكهرباء:** إبقاء جهاز الكمبيوتر قيد التشغيل 24/7 يستهلك طاقة (100–300 واط) مقارنة براوتر (5 واط) أو هاتف (2 واط).

### 💡 الفكرة الثورية: "أسطول الأجهزة الحقيقية (Real-Device Ghost Fleet)"
بدلاً من محاكاة الهواتف والبروكسيات، نقوم بتوزيع البوتات على **أجهزة فيزيائية حقيقية** متوفرة لديك:
1. **هواتف أندرويد قديمة/إضافية:** تمتلك شرائح SIM حقيقية (4G/5G)، وتمنحك عناوين IP سكنية حقيقية 100% مستحيلة الحظر (Mobile CGNAT IPs).
2. **راوترات منزلية (OpenWrt):** متصلة 24/7، استهلاك طاقة شبه معدوم، اتصال سلكي عالي السرعة وبدون أي تأخير (Ultra-low ping).
3. **أجهزة TV Box رخيصة (Armbian):** حواسيب مصغرة تكلف 15–20 دولاراً تدير عشرات البوتات باستهلاك طاقة 3 واط.

---

## 2. المعمارية الموصى بها: القائد والعمال (Master-Worker Architecture)

لتوزيع العمل دون حدوث فوضى أو تكرار في استهلاك الشبكة، نعتمد نمط **القائد المركزي والعملاء الموزعين (Master-Worker Pattern)**:

```mermaid
flowchart TD
    subgraph MasterNode["العقل المركزي (Master Node) — كمبيوتر / VPS"]
        LobbyScanner["📡 ماسح اللوبي العام (Lobby Discovery)"]
        DecisionEngine["🧠 محرك القرارات والأولويات"]
        FastAPIServer["⚡ سيرفر التنسيق الفوري (WebSocket Dispatcher)"]
        WebDashboard["🖥️ لوحة التحكم المركزية (Real-Time UI)"]
        
        LobbyScanner --> DecisionEngine
        DecisionEngine --> FastAPIServer
        FastAPIServer --> WebDashboard
    end

    subgraph EdgeWorkers["الأسطول الموزع (Edge Device Workers)"]
        subgraph NodeRouter["الراوتر (OpenWrt Node)"]
            RouterAgent["Worker Agent (bot1, bot2)"]
        end

        subgraph NodePhone1["هاتف أندرويد 1 (4G SIM)"]
            PhoneAgent1["Worker Agent (bot3, bot4)"]
        end

        subgraph NodePhone2["هاتف أندرويد 2 (5G SIM)"]
            PhoneAgent2["Worker Agent (bot5, bot6)"]
        end

        subgraph NodePi["جهاز مصغر (Orange Pi / TV Box)"]
            PiAgent["Worker Agent (bot7, bot8, bot9)"]
        end
    end

    FastAPIServer <==>|قناة WebSocket مشفرة ومستمرة| RouterAgent
    FastAPIServer <==>|قناة WebSocket مشفرة ومستمرة| PhoneAgent1
    FastAPIServer <==>|قناة WebSocket مشفرة ومستمرة| PhoneAgent2
    FastAPIServer <==>|قناة WebSocket مشفرة ومستمرة| PiAgent
```

### كيف تعمل هذه المعمارية؟
1. **القائد (Master):** جهاز واحد فقط (قد يكون حاسوبك أو سيرفر خفيف) يتولى مسح غرف Niko وتحديد أقرب الحقائب ومطر الكوينز.
2. **الحدث (ClaimBagCommand):** عند اقتراب فتح حقيبة، يبث القائد أمر الاقتناص عبر الـ WebSocket في أجزاء من الميلي ثانية متضمناً:
   - `room_id` و `packet_id` و `conditionType`.
   - التوقيت الدقيق بالميلي ثانية $T_{\text{target}}$.
3. **العملاء (Edge Workers):** كل جهاز فرعي (هاتف/راوتر) متصل بالقناة يستلم الأمر ويطلق طلب الاستلام للحساب المخصص له فقط من عنوان IP واتصال شبكة منفصل تماماً!
4. **تسجيل النتائج:** يرسل العامل النتيجة (نجاح/ربح/فشل) إلى القائد لتحديث لوحة التحكم المركزية فوراً.

---

## 3. بروتوكول التنسيق فائق السرعة بين الأجهزة (Low-Latency Event Bus)

### 3.1 بنية العميل فائق الخفة (`edge_agent.py`)
صُمم كود العميل الطرفي ليكون **صغير الحجم (أقل من 300 سطر)** ولا يتطلب أي بيئات عمل ثقيلة ليعمل بسلاسة حتى على معالجات MIPS الضعيفة في الراوترات:

```python
# نموذج عمل العميل الطرفي على الأجهزة الفرعية
import asyncio
import json
import websockets
from niko_client import NikoClient

class EdgeWorker:
    def __init__(self, master_url: str, bot_accounts: list[NikoClient]):
        self.master_url = master_url
        self.bots = bot_accounts

    async def run(self):
        while True:
            try:
                async with websockets.connect(self.master_url) as ws:
                    print("✅ متصل بالعقل المركزي!")
                    async for message in ws:
                        cmd = json.loads(message)
                        if cmd["type"] == "SNIPE_TARGET":
                            await self.execute_claim(cmd)
            except Exception as e:
                await asyncio.sleep(3)

    async def execute_claim(self, cmd: dict):
        # تنفيذ الاقتناص المتزامن للبوتات المخصصة لهذا الجهاز
        tasks = [bot.async_claim(cmd["packet_id"]) for bot in self.bots]
        results = await asyncio.gather(*tasks)
        # إرسال تقرير الأرباح للمركز...
```

---

## 4. دليل التشغيل على أجهزة الراوتر (OpenWrt / Entware Routers)

الراوترات المنزلية الحديثة (مثل Xiaomi AX3000, TP-Link, GL.iNet, ASUS) التي تعمل بنظام **OpenWrt** أو تدعم **Entware** هي أفضل منصة تشغيل مستمرة للأسطول (توفير 100% في الكهرباء واستقرار شبكي مطلق).

```mermaid
flowchart LR
    A["راوتر OpenWrt"] --> B["تثبيت Python3 & Cryptography عبر opkg"]
    B --> C["رفع كود edge_agent.py"]
    C --> D["تكوين Procd Daemon للتشغيل 24/7"]
```

### 4.1 خطوات التثبيت على OpenWrt:
1. **الاتصال بالراوتر عبر SSH:**
   ```bash
   ssh root@192.168.1.1
   ```
2. **تحديث الحزم وتثبيت بايثون:**
   ```bash
   opkg update
   opkg install python3 python3-pip python3-cryptography
   pip3 install websockets requests
   ```
   *(للراوترات ذات الذاكرة المحدودة 128MB: يُنصح بتفعيل Swap على فلاشة USB أو استخدام zram).*

3. **إعداد التشغيل التلقائي كخدمة خلفية مستمرة (Procd Service):**
   أنشئ ملف الخدمة في `/etc/init.d/niko-worker`:
   ```bash
   cat << 'EOF' > /etc/init.d/niko-worker
   #!/bin/sh /etc/rc.common
   START=99
   STOP=10
   USE_PROCD=1

   start_service() {
       procd_open_instance
       procd_set_param command /usr/bin/python3 /root/niko/edge_agent.py --master ws://192.168.1.50:8000/ws
       procd_set_param respawn 3600 5 0   # إعادة تشغيل فورية إذا توقف
       procd_set_param stdout 1
       procd_set_param stderr 1
       procd_close_instance
   }
   EOF

   chmod +x /etc/init.d/niko-worker
   /etc/init.d/niko-worker enable
   /etc/init.d/niko-worker start
   ```

---

## 5. دليل التشغيل على الهواتف الذكية (Android Phones عبر Termux)

الهواتف الذكية هي **السلاح الأقوى في مكافحة الكشف** لأنها تستخدم شبكات الجيل الرابع/الخامس (4G/5G Carrier Network)؛ حيث تتغير عناوين الـ IP وتشارك آلاف المستخدمين، مما يجعل حظر الحسابات أمراً مستحيلاً لأنظمة الحماية.

```mermaid
flowchart TD
    Phone["هاتف أندرويد (غير مطلوب روت)"]
    Termux["تطبيق Termux (بيئة لينكس كاملة)"]
    TermuxBoot["Termux:Boot (بدء تلقائي مع تشغيل الهاتف)"]
    WakeLock["WakeLock (منع النظام من إيقاف البوت لتوفير البطارية)"]
    
    Phone --> Termux
    Termux --> TermuxBoot
    Termux --> WakeLock
```

### 5.1 خطوات الإعداد السريع على أندرويد (دون الحاجة لـ Root):
1. قم بتثبيت تطبيق **Termux** وتطبيق **Termux:Boot** من متجر [F-Droid](https://f-droid.org/).
2. افتح Termux ونفذ الأوامر التالية لتجهيز بيئة التشغيل:
   ```bash
   pkg update && pkg upgrade -y
   pkg install python git libxml2 libxslt -y
   pip install --upgrade pip
   pip install requests cryptography websockets
   ```
3. **تثبيت حماية إغلاق التطبيق (Keep CPU Awake):**
   ```bash
   termux-wake-lock
   ```
   *(قم أيضاً بإلغاء "تحسين البطارية - Battery Optimization" لتطبيق Termux من إعدادات الهاتف ليعمل في الخلفية دائماً).*

4. **التشغيل التلقائي عند إقلاع الهاتف (Auto-start on Boot):**
   أنشئ سكربت التشغيل داخل مجلد `.termux/boot/`:
   ```bash
   mkdir -p ~/.termux/boot
   cat << 'EOF' > ~/.termux/boot/start-niko.sh
   #!/data/data/com.termux/files/usr/bin/sh
   termux-wake-lock
   cd /data/data/com.termux/files/home/ni_clean
   python edge_agent.py --master wss://your-domain-or-ip:8000/ws >> worker.log 2>&1 &
   EOF
   chmod +x ~/.termux/boot/start-niko.sh
   ```

5. **تجديد الـ IP التلقائي (IP Refreshing):**
   بواسطة سطر أوامر بسيط (أو تطبيق Tasker)، يمكن تشغيل "وضع الطيران" لمدة 3 ثوانٍ ثم إيقافه كل عدة ساعات، فيحصل الهاتف فورياً على **عنوان IP جديد ونظيف تماماً** من مزود خدمة الاتصالات!

---

## 6. دليل التشغيل على أجهزة الحوسبة المصغرة (Raspberry Pi / Armbian TV Boxes)

تعد أجهزة الـ TV Box القديمة (المزودة بمعالجات Amlogic S905x) أو Raspberry Pi/Orange Pi منصات استثنائية:
- يمكن توصيل أكثر من مودم USB 4G (Dongles) بنفس الجهاز لتوفير عدة شبكات مستقلة.
- تشغيل خفيف عبر **Docker** أو **Systemd**.

### إعداد Docker Compose للتشغيل الفوري:
```yaml
version: '3.8'

services:
  niko-worker-squad1:
    image: python:3.12-slim
    restart: always
    volumes:
      - ./:/app
    working_dir: /app
    command: python edge_agent.py --bots bot1 bot2 --master ws://master-ip:8000/ws
    network_mode: "host"

  niko-worker-squad2:
    image: python:3.12-slim
    restart: always
    volumes:
      - ./:/app
    working_dir: /app
    command: python edge_agent.py --bots bot3 bot4 --master ws://master-ip:8000/ws
    network_mode: "host"
```

---

## 7. الربط الشبكي الافتراضي الآمن (ZeroTier / Tailscale Mesh)

إذا كانت الأجهزة موزعة في أماكن مختلفة (مثلاً: هاتف خارج المنزل على 4G، راوتر في المنزل، وسيرفر Master على VPS)، كيف تتواصل بآمان دون فتح بورتات في الراوتر؟

**الحل:** استخدام شبكة افتراضية مجانية وخفيفة مثل **Tailscale** أو **ZeroTier**:
- يتم تثبيت تطبيق Tailscale على الهواتف، الراوتر، وجهاز الحاسوب المركزي.
- تحصل جميع الأجهزة على IPs افتراضية خاصة (مثل `100.64.0.x`) مشفرة عبر WireGuard من طرف إلى طرف.
- يتصل العمال في الهواتف والراوترات بسيرفر الـ Master مباشرة عبر:
  `ws://100.64.0.1:8000/ws` بأعلى درجات الأمان ودون أي تعقيدات في جدار الحماية (NAT Traversal).

---

## 8. استراتيجية الشبح لمنع الحظر (The Ghost Fleet Anti-Ban Matrix)

عند تشغيل الأسطول الموزع، يتم ضبط الهوية الرقمية لكل بوت ليتطابق عتاده الوهمي مع الجهاز الذي يعمل عليه فعلياً:

| البوت | جهاز التشغيل | نوع الاتصال | بصمة الجهاز المعتمدة في الطلب |
| :--- | :--- | :--- | :--- |
| **bot1 & bot2** | راوتر المنزل (OpenWrt) | ألياف بصرية سكنية (Fiber) | بصمة جهاز لوحي منزلي (Galaxy Tab / Wi-Fi) |
| **bot3 & bot4** | هاتف أندرويد سامسونج | 4G STC / موبايلي | بصمة هاتف Samsung A54 مع تشفير شريحة حقيقية |
| **bot5 & bot6** | هاتف أندرويد شاومي | 5G زين / STC | بصمة هاتف Redmi Note 12 مع بيانات الشبكة الحقيقية |
| **bot7 & bot8** | جهاز Orange Pi | خط إنترنت مكتبي / ثانٍ | بصمة هاتف Google Pixel 7 |

> 🛡️ **النتيجة الحتمية:** بالنسبة لخوادم Niko، هذا ليس أسطول بوتات يعمل من نفس السيرفر، بل 8 أشخاص حقيقيين تماماً في مدن ومناطق مختلفة، كل منهم متصل عبر مزود خدمة واتصال منفصل! نسبة كشف البوتات في هذا الوضع تقترب من **0.0%**.

---

## 9. مقارنة أنماط التشغيل ودراسة الجدوى الفنية

| المعيار | السيرفر المركزي الحالي (Monolith) | أسطول البروكسيات المؤجرة | الأسطول الموزع المقترح (Ghost Fleet) |
| :--- | :--- | :--- | :--- |
| **التكلفة الشهرية** | استهلاك كهرباء الكمبيوتر فقط | 30$ - 70$ شهرياً للبروكسيات | **0$ إضافية** (استغلال هواتف وراوترات موجودة) |
| **أمان الـ IP والتخفي** | ⚠️ منخفض جداً (IP واحد لجميع البوتات) | 🟡 متوسط (البروكسيات قد تُكشف وتُحظر) | 🟢 **أعلى أمان ممكن** (عناوين IP حقيقية 100%) |
| **استهلاك الكهرباء** | 🔴 150 - 300 واط (حاسوب دائم) | 🟡 جهاز حاسوب أو سيرفر | 🟢 **أقل من 10 واط** لكامل الأسطول مجتمعاً |
| **الاستقرار والتشغيل 24/7** | يعتمد على تشغيل الكمبيوتر وعدم إغلاقه | مرتبط باستقرار موفر البروكسيات | 🟢 **استقرار دائم** (الراوتر والهواتف لا تنطفئ أبداً) |
| **مرونة التوسع** | مقيد بحدود اتصال الـ IP المنزلي | يعتمد على حجم باقة البروكسي | 🟢 غير محدود (إضافة أي هاتف قديم تمنحك بوتين إضافيين فوراً) |

---

## 📋 الخلاصة والتوصية العملية للبدء

للبدء الفوري في تحويل مشروعك لنظام موزع قوي:
1. **الخطوة الأولى:** استخدام جهاز الكمبيوتر الحالي كـ **Master Node** لمسح اللوبي وتشغيل لوحة التحكم.
2. **الخطوة الثانية:** تجهيز هاتف أندرويد واحد عبر **Termux** وتشغيل بوتين عليه بنظام 4G وتوصيله بالماستر.
3. **الخطوة الثالثة:** نقل بوتين آخرين إلى راوتر المنزل أو جهاز TV Box.
4. **الخطوة الرابعة:** مراقبة الأداء عبر اللوحة المركزية والتمتع بأعلى معدل أرباح كوينز مع مناعة كاملة ضد أخطاء الحظر أو انقطاع الاتصال `10054`.
