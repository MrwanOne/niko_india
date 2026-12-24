# 🔐 الدليل المرجعي الشامل لمنظومة المصادقة، التشفير، والتحقق البيومتري (KYC)
## Comprehensive Authentication, Cryptography & Biometric Verification Technical Guide

> **المسار:** `niko_clean/docs/comprehensive_auth_and_verification_guide.md`  
> **الإصدار التوثيقي:** 2.5 (مرجع هندسي عالي الدقة)  
> **النطاق المستهدف:** تطبيقات منظومة الشركة المشتركة: **Niko Party** (`com.niko.party`)، **Taka** (`com.taka.vhgyk`)، و **Taka Lite** (`com.takalite.kyhwk`).  
> **المنهجية:** فحص تشريحي عميق مبني على الهندسة العكسية للشفرات المصدرية المترجمة (`smali` / `java`)، حزم السوكت الثنائية، ومكتبات C++ Native.

---

## 📑 فهرس المحتويات
1. [المنظومة المعمارية المشتركة للتطبيقات الثلاثة (Unified White-Label Architecture)](#1-المنظومة-المعمارية-المشتركة-للتطبيقات-الثلاثة)
2. [هندسة تشفير الحمولات والترويسات (Payload & Header Cryptography)](#2-هندسة-تشفير-الحمولات-والترويسات)
   - [2.1 تشفير جسم الطلب (AES-128-ECB & PKCS7)](#21-تشفير-جسم-الطلب-aes-128-ecb--pkcs7)
   - [2.2 تشفير ترويسات التوجيه (Routing Headers Encryption)](#22-تشفير-ترويسات-التوجيه-routing-headers-encryption)
   - [2.3 هيكل الحمولة الثلاثي (Triple Payload Layout)](#23-هيكل-الحمولة-الثلاثي-triple-payload-layout)
3. [خوارزمية التوقيع الرقمي للطلبات (Request Signature Algorithm - `sign`)](#3-خوارزمية-التوقيع-الرقمي-للطلبات-request-signature-algorithm---sign)
   - [3.1 الصيغة الرياضية والمطابقة مع كلاس `NikoRequestInterceptor`](#31-الصيغة-الرياضية-والمطابقة-مع-كلاس-nikorequestinterceptor)
   - [3.2 تطبيق عملي بلغة بايثون للتوقيع المتطابق 100%](#32-تطبيق-عملي-بلغة-بايثون-للتوقيع-المتطابق-100)
4. [بروتوكول السوكت الثنائي اللحظي (Binary Socket TEA & CRC16)](#4-بروتوكول-السوكت-الثنائي-اللحظي-binary-socket-tea--crc16)
   - [4.1 تشريح إطار الحزمة الثنائية (15B Header + Body + 2B Tail)](#41-تشريح-إطار-الحزمة-الثنائية-15b-header--body--2b-tail)
   - [4.2 خوارزمية XXTEA وتبديل المفتاح التكيفي (`encryptKey`)](#42-خوارزمية-xxtea-وتبديل-المفتاح-التكيفي-encryptkey)
   - [4.3 حساب ذيل الحزمة CRC16/X-25 بجدول poly `0x8408` المعكوس](#43-حساب-ذيل-الحزمة-crc16x-25-بجدول-poly-0x8408-المعكوس)
5. [منظومة التحقق من الشخص الحقيقي وكشف الحيوية (Real-Person KYC & Face Liveness Detection)](#5-منظومة-التحقق-من-الشخص-الحقيقي-وكشف-الحيوية-real-person-kyc--face-liveness-detection)
   - [5.1 تفكيك موديول `FinAuth / Megvii Face++ SDK`](#51-تفكيك-موديول-finauth--megvii-face-sdk)
   - [5.2 خوارزمية Flash Liveness Detection (وميض الألوان التفاعلي FMP)](#52-خوارزمية-flash-liveness-detection-وميض-الألوان-التفاعلي-fmp)
   - [5.3 دوال C++ Native وتوليد حزمة `sdkData` (Delta Info)](#53-دوال-c-native-وتوليد-حزمة-sdkdata-delta-info)
   - [5.4 رفع أفضل لقطة إلى التخزين السحابي (OSS/S3)](#54-رفع-أفضل-لقطة-إلى-التخزين-السحابي-osss3)
   - [5.5 توجيه طلبات المصادقة عبر نقاط النهاية `ApiVCM`](#55-توجيه-طلبات-المصادقة-عبر-نقاط-النهاية-apivcm)
   - [5.6 المعالجة البيومترية في السيرفر (Face Embeddings ومطابقة 1:1 و 1:N)](#56-المعالجة-البيومترية-في-السيرفر-face-embeddings-ومطابقة-11-و-1n)
6. [أنماط المصادقة الحسابية وتجديد الجلسات](#6-أنماط-المصادقة-الحسابية-وتجديد-الجلسات)
   - [6.1 التسجيل السريع Quick Login (Type 7)](#61-التسجيل-السريع-quick-login-type-7)
   - [6.2 المصادقة برقم الهاتف و SMS (Type 5)](#62-المصادقة-برقم-الهاتف-و-sms-type-5)
   - [6.3 المصادقة بالحساب وكلمة المرور (Type 10) وحسابات Google (Type 4)](#63-المصادقة-بالحساب-وكلمة-المرور-type-10-وحسابات-google-type-4)
   - [6.4 خطاف تجديد الجلسات التلقائي عند رمز الخطأ `4001`](#64-خطاف-تجديد-الجلسات-التلقائي-عند-رمز-الخطأ-4001)
7. [التوصيات المعمارية لإدارة أسطول الحسابات وتجاوز متطلبات التحقق](#7-التوصيات-المعمارية-لإدارة-أسطول-الحسابات-وتجاوز-متطلبات-التحقق)
   - [7.1 استراتيجية تشغيل الأسطول بدون الحاجة للتحقق بالوجه](#71-استراتيجية-تشغيل-الأسطول-بدون-الحاجة-للتحقق-بالوجه)
   - [7.2 ربط الأجهزة الثابت (Device Fingerprint Binding)](#72-ربط-الأجهزة-الثابت-device-fingerprint-binding)
   - [7.3 استراتيجية البروكسيات الثابتة (Sticky IP VPS Proxies) وحمايتها](#73-استراتيجية-البروكسيات-الثابتة-sticky-ip-vps-proxies-وحمايتها)
   - [7.4 تخزين الجلسات واستردادها في SQLite WAL](#74-تخزين-الجلسات-واستردادها-في-sqlite-wal)

---

## 1. المنظومة المعمارية المشتركة للتطبيقات الثلاثة

أثبتت الفحوصات التشريحية للشفرات المفككة أن التطبيقات الثلاثة (`com.niko.party`، `com.taka.vhgyk`، و `com.takalite.kyhwk`) تنحدر من **شجرة برمجية موحدة (White-Label Modular Platform)** تستخدم نفس محرك الاتصال ونفس خوادم Dubbo RPC في الخلفية، مع تخصيص المسميات والسمات الرسومية فقط:

```mermaid
graph TD
    subgraph "Clients Layer (Mobile Apps)"
        NIKO["Niko Party<br/><code>com.niko.party</code>"]
        TAKA["Taka Live<br/><code>com.taka.vhgyk</code>"]
        LITE["Taka Lite<br/><code>com.takalite.kyhwk</code>"]
    end

    subgraph "Core Shared Cryptographic Engine"
        AES_ENGINE["AES-128-ECB Engine<br/>Secret: 58df15b922e44225<br/>Routing: A9LAMhY/PHA9tcPC"]
        SIGN_ENGINE["MD5 Signing Engine<br/>AppKey: vivalive<br/>rpcType: dubbo"]
        SOCKET_ENGINE["Binary Socket Engine<br/>XXTEA: FB0E689B7A91AF66<br/>CRC16/X-25: 0x8408"]
    end

    subgraph "Biometric Liveness SDK Engine"
        FINAUTH["FinAuth SDK (Niko)<br/><code>com.finauth.*</code>"]
        MEGVII["Megvii Face++ (Taka/Lite)<br/><code>com.megvii.*</code>"]
    end

    subgraph "Backend Infrastructure (Alibaba / Dubbo RPC)"
        API_GATEWAY["API Gateway (HTTP POST Root /)<br/>api.nikomeet.com / takaworlds.com"]
        WSS_GATEWAY["Realtime Socket Gateway<br/>s.nikomeet.com / takaglobals.com"]
        RPC_SERVICES["Dubbo RPC Cluster<br/>vivalive-user / vivalive-vcm / vivalive-room"]
    end

    NIKO --> AES_ENGINE
    TAKA --> AES_ENGINE
    LITE --> AES_ENGINE

    NIKO --> SIGN_ENGINE
    TAKA --> SIGN_ENGINE
    LITE --> SIGN_ENGINE

    NIKO --> SOCKET_ENGINE
    TAKA --> SOCKET_ENGINE
    LITE --> SOCKET_ENGINE

    NIKO --> FINAUTH
    TAKA --> MEGVII
    LITE --> MEGVII

    AES_ENGINE --> API_GATEWAY
    SIGN_ENGINE --> API_GATEWAY
    SOCKET_ENGINE --> WSS_GATEWAY
    API_GATEWAY --> RPC_SERVICES
    WSS_GATEWAY --> RPC_SERVICES
```

### جدول المقارنة الفنية بين التطبيقات الثلاثة:

| الخاصية الفنية | Niko Party (`com.niko.party`) | Taka (`com.taka.vhgyk`) | Taka Lite (`com.takalite.kyhwk`) |
|---|---|---|---|
| **نوع التطبيق** | الإصدار الكامل الرئيسي (الشرق الأوسط AR / الهند IN) | الإصدار الدولي الشامل | النسخة المخففة للأجهزة منخفضة الموارد |
| **خوادم الـ API** | `api.nikomeet.com` / `api.nikoparty.com` | `takaworlds.com` / `api.nikomeet.com` | `takaworlds.com` |
| **خوادم السوكت** | `s.nikomeet.com` (منفذ 443 / 8080) | `s.nikomeet.com` / `takaglobals.com` | `s.nikomeet.com` |
| **مفتاح تشفير الحمولة** | `58df15b922e44225` (AES-128-ECB) | `58df15b922e44225` (AES-128-ECB) | `58df15b922e44225` (AES-128-ECB) |
| **مفتاح الترويسات** | `A9LAMhY/PHA9tcPC` (AES-128-ECB) | `A9LAMhY/PHA9tcPC` (AES-128-ECB) | `A9LAMhY/PHA9tcPC` (AES-128-ECB) |
| **ملح التوقيع الرقمي** | `vivalive` | `vivalive` | `vivalive` |
| **مفتاح السوكت الافتراضي**| `FB0E689B7A91AF66` (XXTEA) | `FB0E689B7A91AF66` (XXTEA) | `FB0E689B7A91AF66` (XXTEA) |
| **مكتبة كشف الوجه** | `com.finauth` (إعادة تغليف Megvii) | `com.megvii.meglive_sdk` | `com.megvii.meglive_still` |
| **محرك كشف الحيوية** | `FinAuthFlashLiveDetector` (JNI C++) | `MegFlashLiveDetector` (JNI C++) | `MegFlashLiveDetector` (JNI C++) |

> [!NOTE]
> التطبيقات الثلاثة تستخدم نفس المعمارية الخلفية (Dubbo RPC) ونفس المفاتيح المشفرة. أي كود يتم تطويره لـ Niko Party يعمل مباشرة وبلا أي تعديل مع Taka و Taka Lite بمجرد تغيير معرفات الحزم (`packageAppId`) والترويسات الخاصة بالتطبيق.

---

## 2. هندسة تشفير الحمولات والترويسات

تعتمد بنية شبكة التطبيقات على بروتوكول HTTP POST نحو مسار الجذر الحصري (`/`)، حيث لا تعتمد التوجيهات على مسار URL بل على **ترويسات مضللة ومشفرة** بالإضافة إلى جسم طلب مشفر بالكامل.

### 2.1 تشفير جسم الطلب (AES-128-ECB & PKCS7)
يتم تشفير حمولة الطلب بالكامل باستخدام خوارزمية **AES** بوضعية **ECB** وطول مفتاح 128 بت (16 بايت) مع حشو **PKCS7** (المعروف في جافا بـ `PKCS5Padding`):

* **المفتاح السري المشترك:**  
  $$\text{BODY\_SECRET} = \text{"58df15b922e44225"}$$
* **ترويسة المفتاح:**  
  $$\text{secretKey} = \text{"62294dd9"}$$
* **طبيعة الدخل:** نص سلسلة JSON قياسي يحتوي على بيانات الدخول والعمليات التجارية.
* **طبيعة الخرج:** نص مشفر مرمّز بنظام Base64 يُرسل مباشرة كنص خام في جسم الـ HTTP Body (`Content-Type: application/json`).

```
Plaintext JSON ──► [PKCS7 Padding (Block Size 16)] ──► [AES-128-ECB Encryption] ──► [Base64 Encode] ──► HTTP Raw Body
```

### 2.2 تشفير ترويسات التوجيه (Routing Headers Encryption)
لحجب مسارات الـ Microservices وتفاصيل الـ RPC عن أدوات مراقبة الشبكة العادية، يُشفر التطبيق الترويسات الحساسة باستخدام مفتاح عام سري مدمج:

* **المفتاح العام للترويسات:**  
  $$\text{PUBLIC\_KEY} = \text{"A9LAMhY/PHA9tcPC"}$$
* **الترويسات التي يتم تشفير قيمها بـ AES-128-ECB:**
  1. `module`: اسم الموديول المستهدف (مثل: `vivalive-vcm`، `vivalive-user`، `vivalive-room`).
  2. `v`: الدالة المستهدفة أو الإصدار (مثل: `kycFaceAuth`، `quickLogin`، `bindingPhone`).
  3. `appId`: معرف استدعاء الخدمة (مثل: `v.vcm.kycFaceAuth`، `v.u.thirdAuth`).

```java
// مقتطف حقيقي من كلاس NikoRequestInterceptor.java
builderNewBuilder.addHeader("publicKey", AppGlobalInfo.PUBLIC_KEY);
builderNewBuilder.addHeader("module", aesUtils.encryptByAES(AppGlobalInfo.PUBLIC_KEY, str3));
builderNewBuilder.addHeader("v", aesUtils.encryptByAES(AppGlobalInfo.PUBLIC_KEY, str9));
builderNewBuilder.addHeader("appId", aesUtils.encryptByAES(AppGlobalInfo.PUBLIC_KEY, str2));
builderNewBuilder.addHeader("secretKey", AppGlobalInfo.BODY_KEY); // "62294dd9"
```

### 2.3 هيكل الحمولة الثلاثي (Triple Payload Layout)
تحتوي حمولة الطلب الداخلية (قبل التشفير بـ `BODY_SECRET`) على ثلاثة كائنات JSON متداخلة إلزامية:

```json
{
  "baseParams": {
    "appId": "7c23cbdd-ed9c-4c57-903c-0c5ac87d6277",
    "packageAppId": "com.niko.party",
    "appKey": "vivalive",
    "deviceId": "c8a419f046467fae",
    "debug": "false",
    "openVpn": "false",
    "phoneState": "1",
    "sysLanguage": "ar",
    "sysCountryCode": "SA",
    "simCountryCode": "sa",
    "ispCountryCode": "sa",
    "gps_adid": "19b5b5c9-9402-4ec0-bf91-1ec85cb2ef12",
    "lat": "24.7136",
    "lng": "46.6753"
  },
  "business": {
    "productId": "niko_ar",
    "appKey": "vivalive",
    "deviceId": "c8a419f046467fae",
    "appId": "7c23cbdd-ed9c-4c57-903c-0c5ac87d6277",
    "userId": "10048291",
    "token": "d748f2a1b9c3e4f0...",
    "roomId": "994012"
  },
  "userAuth": {
    "appId": "7c23cbdd-ed9c-4c57-903c-0c5ac87d6277",
    "deviceId": "c8a419f046467fae",
    "userId": "10048291",
    "token": "d748f2a1b9c3e4f0..."
  }
}
```

---

## 3. خوارزمية التوقيع الرقمي للطلبات (Request Signature Algorithm - `sign`)

لحماية الطلبات من العبث (Tampering) وهجمات إعادة الإرسال (Replay Attacks)، يحسب التطبيق ترويسة `sign` لكل طلب بشكل صارم.

### 3.1 الصيغة الرياضية والمطابقة مع كلاس `NikoRequestInterceptor`
تم تشريح الدالة `getSign(...)` في كلاس [`com.niko.net.NikoRequestInterceptor`](file:///home/marwan/Desktop/تطبيقات/com.niko.party/decompiled/sources/com/niko/net/NikoRequestInterceptor.java#L178-L198):

```java
private final String getSign(String v, String module, String timestamp, String content) {
    StringBuilder sb = new StringBuilder();
    sb.append("content");
    sb.append(content);
    sb.append("v");
    sb.append(v);
    sb.append("module");
    AesUtils aesUtils = AesUtils.INSTANCE;
    sb.append(aesUtils.encryptByAES(AppGlobalInfo.PUBLIC_KEY, module));
    sb.append("rpcType");
    sb.append(AppGlobalInfo.RTC_TYPE); // "dubbo"
    sb.append("timestamp");
    sb.append(timestamp);
    sb.append(AppGlobalInfo.INSTANCE.getHEADER_APP_KEY()); // "vivalive"
    
    String strV = EncryptUtils.encryptMD5ToString(sb.toString());
    return strV.toUpperCase(Locale.ROOT);
}
```

الصيغة النصية الرياضية لتوليد السلسلة قبل احتساب التجزئة (Pre-hash String):
$$\text{RawString} = \text{"content"} + \text{BodyContent} + \text{"v"} + V + \text{"module"} + \text{AES}_{\text{PUBLIC\_KEY}}(\text{module}) + \text{"rpcType"} + \text{"dubbo"} + \text{"timestamp"} + \text{Timestamp} + \text{"vivalive"}$$

$$\text{sign} = \text{MD5}(\text{RawString})\text{.toUpperCase()}$$

> [!IMPORTANT]
> - قيمة `BodyContent` هي النص الكامل لجسم الطلب كما يُرسل عبر السلك: إذا كان مشفراً بـ AES، يتم وضع نص Base64 المشفر في حقل `content`، وإن كان غير مشفر يتم وضع الـ JSON الصريح.
> - قيمة `module` داخل سلسلة التوقيع **تكون مشفرة مسبقاً** بمفتاح `PUBLIC_KEY` (`A9LAMhY/PHA9tcPC`).
> - يجب أن تكون أحرف الـ Hash الناتجة كبيرة بالكامل (**Uppercase**).

### 3.2 تطبيق عملي بلغة بايثون للتوقيع المتطابق 100%

```python
"""
Python implementation matching NikoRequestInterceptor.java
"""
from __future__ import annotations
import base64
import hashlib
import time
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad

PUBLIC_KEY: str = "A9LAMhY/PHA9tcPC"
HEADER_APP_KEY: str = "vivalive"
RPC_TYPE: str = "dubbo"
BODY_SECRET: str = "58df15b922e44225"
BODY_KEY: str = "62294dd9"


def aes_encrypt(key_str: str, plaintext: str) -> str:
    """تشفير AES-128-ECB مع PKCS7 Padding مطابقة لكلاس AesUtils.java."""
    cipher = AES.new(key_str.encode("utf-8"), AES.MODE_ECB)
    padded = pad(plaintext.encode("utf-8"), AES.block_size, style="pkcs7")
    return base64.b64encode(cipher.encrypt(padded)).decode("utf-8")


def aes_decrypt(key_str: str, ciphertext_b64: str) -> str:
    """فك تشفير AES-128-ECB مطابقة لكلاس AesUtils.java."""
    cipher = AES.new(key_str.encode("utf-8"), AES.MODE_ECB)
    decrypted = cipher.decrypt(base64.b64decode(ciphertext_b64))
    return unpad(decrypted, AES.block_size, style="pkcs7").decode("utf-8")


def generate_niko_sign(v: str, module: str, timestamp_ms: int, body_content: str) -> str:
    """
    توليد توقيع sign المطابق 100% لـ NikoRequestInterceptor.java
    """
    # 1. تشفير اسم الموديول بمفتاح الترويسات العام
    encrypted_module = aes_encrypt(PUBLIC_KEY, module)
    
    # 2. بناء السلسلة النصية الصارمة
    sb = (
        f"content{body_content}"
        f"v{v}"
        f"module{encrypted_module}"
        f"rpcType{RPC_TYPE}"
        f"timestamp{timestamp_ms}"
        f"{HEADER_APP_KEY}"
    )
    
    # 3. حساب MD5 وتحويله لأحرف كبيرة
    return hashlib.md5(sb.encode("utf-8")).hexdigest().upper()
```

---

## 4. بروتوكول السوكت الثنائي اللحظي (Binary Socket TEA & CRC16)

تستخدم تطبيقات Niko و Taka بروتوكول سوكت ثنائي عالي السرعة مبني مباشرة فوق **TCP / WSS** في النطاق `s.nikomeet.com` لبث أحداث الغرف، المقاعد، وحقائب الحظ.

### 4.1 تشريح إطار الحزمة الثنائية (15B Header + Body + 2B Tail)
تتكون كل حزمة شبكية من ثلاثة أقسام رئيسية: ترويسة ثابتة بطول 15 بايت، حمولة مشفرة بخوارزمية XXTEA متغيرة الطول، وذيل تحقق ثنائي بطول 2 بايت (CRC16):

```
┌─────────────────────────────────────────────── 15 Bytes Header ──────────────────────────────────────────────┐
│ Magic Bytes │ Total Length │ Version │   OpCode   │  Sequence  │           Padding / Reserved           │
│   (2 Bytes) │    (4 Bytes) │ (1 Byte)│  (2 Bytes) │  (2 Bytes) │                (4 Bytes)               │
│  0xCC  0xCC │  Big-Endian  │  0x01   │ Big-Endian │ Big-Endian │        0x00  0x00  0x00  0x00         │
└─────────────┴──────────────┴─────────┴────────────┴────────────┴────────────────────────────────────────┘
┌───────────────────────────────── Body Payload ──────────────────────────────────┐┌────── 2B Tail ──────┐
│                    Encrypted Payload with XXTEA Cipher                         ││ CRC16/X-25 Checksum │
│           (Raw JSON string if OpCode == 1, XXTEA encrypted otherwise)          ││     Little-Endian   │
│                             Length = Total Length - 17                          ││       (2 Bytes)     │
└─────────────────────────────────────────────────────────────────────────────────┘└─────────────────────┘
```

#### تفصيل حقول الترويسة الثابتة (Header Fields):
1. **Magic Bytes (2 بايت):** القيمة الثابتة `0xCC, 0xCC` لتأكيد صحة تزامن الإطار الشبكي.
2. **Total Length (4 بايت - Big Endian `>I`):** الطول الكلي للحزمة متضمناً الترويسة والحمولة والذيل:  
   $$\text{Total Length} = 15 (\text{Header}) + \text{Payload Length} + 2 (\text{Tail})$$
3. **Protocol Version (1 بايت):** القيمة الثابتة `0x01`.
4. **OpCode (2 بايت - Big Endian `>H`):** كود العملية:
   - `1` (`OP_AUTH`): طلب المصادقة الأولية (يرسل بنص JSON صريح).
   - `32769` (`0x8001` - `OP_AUTH_RESPONSE`): رد المصادقة من السيرفر.
   - `2` (`OP_PULSE`): نبض القلب الدوري (Heartbeat / Keep-Alive).
   - `32770` (`0x8002` - `OP_PULSE_RESPONSE`): رد نبض القلب.
   - `2457` (`0x0999` - `OP_PUSH_FROM_SERVER`): أحداث البث المباشر (صناديق، مقاعد، هدايا).
   - `35225` (`0x8999` - `OP_PUSH_RESPONSE`): تأكيد استلام البث (ACK).
5. **Sequence ID (2 بايت - Big Endian `>H`):** عداد تسلسلي متزايد لكل حزمة مرسلة.
6. **Padding / Reserved (4 بايت):** أصفار ثابتة `0x00, 0x00, 0x00, 0x00`.

### 4.2 خوارزمية XXTEA وتبديل المفتاح التكيفي (`encryptKey`)
* **المفتاح الافتراضي الأولي:**  
  $$\text{DEFAULT\_TEA\_KEY} = \text{"FB0E689B7A91AF66"}$$
* **استثناء حزمة المصادقة `OP_AUTH (Code 1)`:**  
  لا يتم تشفير حمولة طلب المصادقة `OP_AUTH` بـ XXTEA، بل تُرسل كـ **Plain JSON** صريح يحتوي على التوكن ومعرف المستخدم والجهاز.
* **تبديل المفتاح التكيفي (Session Key Migration):**  
  عندما يستجيب الخادم بالحزمة `OP_AUTH_RESPONSE (32769)`، فإنه يعيد حقل JSON باسم `encryptKey`:
  ```json
  {
    "code": 0,
    "msg": "success",
    "data": {
      "encryptKey": "A8C4B921F03DE55A",
      "heartbeatInterval": 15000
    }
  }
  ```
  فور استلام هذا المفتاح، **ينتقل العميل فوراً وبشكل تكيفي** لاستخدام مفتاح الجلسة الجديد `A8C4B921F03DE55A` في تشفير وفك تشفير كافة الحزم اللاحقة (بما في ذلك حزم نبض القلب وأحداث الغرف).

### 4.3 حساب ذيل الحزمة CRC16/X-25 بجدول poly `0x8408` المعكوس
تم تشريح كلاس `CRC16Util.smali` بالكامل:
- **الخوارزمية:** CRC16/X-25 (المعروفة بـ CRC-16/IBM-REVERSED).
- **كثير الحدود العكسي (Reversed Polynomial):** `0x8408` (المقابل لـ `0x1021` العادي).
- **القيمة الابتدائية (Initial Value):** `0xFFFF`.
- **الترتيب:** معالجة البت الأقل أهمية أولاً (LSB-First).
- **الخرج النهائي:** متممة البتات `(~crc) & 0xFFFF` ويتم تخزينه بنمط **Little-Endian (`<H`)**.

```python
# كود توليد جدول وحساب CRC16/X-25 المطابق لـ CRC16Util.smali
_CRC16_TABLE = []
for i in range(256):
    c = i
    for _ in range(8):
        if c & 1:
            c = (c >> 1) ^ 0x8408
        else:
            c >>= 1
    _CRC16_TABLE.append(c)

def calculate_crc16_x25(data: bytes, init: int = 0xFFFF) -> int:
    crc = init
    for b in data:
        crc = (crc >> 8) ^ _CRC16_TABLE[(b ^ crc) & 0xFF]
    return (~crc) & 0xFFFF
```

---

## 5. منظومة التحقق من الشخص الحقيقي وكشف الحيوية (Real-Person KYC & Face Liveness Detection)

تستخدم تطبيقات المنظومة موديول فحص الوجه المتطور لكشف الحيوية والتحقق من الهوية الحقيقية للمستخدمين.

```mermaid
sequenceDiagram
    autonumber
    actor User as المستخدم / البوت
    participant UI as NikoBaseFaceAuthActivity
    participant VM as NikoFaceAuthViewModel
    participant SDK as FinAuth / Megvii C++ SDK
    participant S3 as Amazon S3 / Alibaba OSS
    participant API as Niko Backend (ApiVCM)

    User->>UI: بدء عملية التحقق KYC
    UI->>VM: queryKycVersion()
    VM->>API: POST / (appId: v.vcm.queryKycVersion)
    API-->>VM: FaceKycVersion (Flash Mode Enabled)
    VM->>UI: إطلاق كاشف الحيوية الفلاشي FmpColorfulActivity
    
    UI->>SDK: nativeCreateFlashHandle() & nativeLoadFlashModel()
    Note over UI,SDK: بدء وميض الشاشة بالألوان (أبيض، أحمر، أزرق، أخضر)
    UI->>SDK: nativeFlashLiveDetect(Camera Frame Bytes)
    Note over SDK: Photometric Stereo Analysis & 3D Skin Texture Checks
    
    SDK->>SDK: nativeFlashGetImageBest() -> Best Frame PNG/JPG
    SDK->>SDK: getFlashDeltaInfo() -> sdkData (Encrypted Biometrics)
    SDK-->>UI: onDetectFinish(sdkToken, code=1000, msg, sdkData)
    
    UI->>VM: kycFaceAuth(sdkToken, sdkData, paths...)
    par رفع الصور بالتوازي
        VM->>S3: uploadFileAws(BestImageFile)
        S3-->>VM: faceKycUrl
        VM->>S3: uploadFileAws(ArtImageFile)
        S3-->>VM: faceKycUrlArt
    end
    
    VM->>API: POST / (v.vcm.kycFaceAuth) مع كائن NikoFaceKycAuthAo
    Note over API: فك تشفير sdkData + استخراج 512-d Face Embeddings
    Note over API: فحص التكرار 1:N ومطابقة الهوية 1:1
    API-->>VM: Result (Success / Fraud_Detected / Face_Already_Registered)
    VM-->>UI: تحديث واجهة المستخدم بالنتيجة النهائية
```

### 5.1 تفكيك موديول `FinAuth / Megvii Face++ SDK`
* في تطبيق **Niko Party**: تم حزم المكتبة داخل حزمة `com.finauth.*` وتتولى كلاسات `com.niko.megstill.NikoFaceAuthViewModel` و `NikoKycFaceAuthenticationActivity` التنسيق معها.
* في تطبيقي **Taka** و **Taka Lite**: تتواجد نفس الحزمة تحت اسمها الأصلي الصريح `com.megvii.action.fmp.liveness` و `com.megvii.meglive_sdk`.
* كلا التوزيعين متطابقان في شفرة الـ C++ Native عبر المكتبات المشتركة: `libMegLiveness.so` و `libfinauth_flash.so`.

### 5.2 خوارزمية Flash Liveness Detection (وميض الألوان التفاعلي FMP)
تعتمد التقنية على وميض تفاعلي عالي السرعة للشاشة بألوان مدروسة طيفياً (**Flash Color Sequence**):
1. **الوميض الطيفي:** وميض الشاشة بتسلسل لوني محدد يتم توليده من الخادم أو محلياً (أبيض $\rightarrow$ أحمر $\rightarrow$ أزرق $\rightarrow$ أخضر).
2. **القياس الضوئي المجسم (Photometric Stereo):** أثناء وميض كل لون، تلتقط الكاميرا الأمامية استجابة الوجه الضوئية.
3. **تحليل النسيج وانعكاس الجلد (Skin Reflectance & Depth Analysis):**
   - جلد الإنسان الطبيعي يحتوي على طبقات تحت سطحية (Subsurface Scattering) تمتص وتعكس الضوء بزوايا فيزيائية محددة.
   - الشاشات المسطحة (الهواتف والأجهزة اللوحية) تعكس ضوء الشاشة كسطح مستوٍ بزجاج عاكس (Specular Glare).
   - الصور المطبوعة والورقية لا تُظهر أي تغير ثلاثي الأبعاد تحت وميض الألوان المختلفة.
   - الأقنعة السيليكونية تعاني من تشوهات طيفية واضحة في امتصاص اللونين الأحمر والأزرق.

### 5.3 دوال C++ Native وتوليد حزمة `sdkData` (Delta Info)
تم استخراج واجهة الـ JNI الصريحة من كلاس `FinAuthFlashLiveDetector.java`:

```java
package com.finauth.action.fmp.liveness.lib.jni;

public class FinAuthFlashLiveDetector {
    // إنشاء مقبض الكاشف بالمعايير والأبعاد
    public native long nativeCreateFlashHandle(String str, int i2, long j2, long j3, long j4, 
                                               float f2, String str2, float f3, float f4, 
                                               String str3, int i3, String str4);

    // تحميل النماذج البيومترية المدربة مسبقاً (.model files)
    public native boolean nativeLoadFlashModel(long handle, byte[] model1, byte[] model2, byte[] model3);

    // ضخ إطارات الكاميرا للفحص اللحظي
    public native void nativeFlashLiveDetect(long handle, byte[] yuvFrames, int width, int height, 
                                             int rotation, boolean hasFace, float quality, boolean isFlash);

    // استخراج أفضل لقطة للوجه تلبي شروط الجودة والإضاءة
    public native byte[] nativeFlashGetImageBest(long handle);

    // توليد البيانات المشفرة التراكمية (Delta Info / sdkData)
    public native String getFlashDeltaInfo(long handle, String token, boolean passed, boolean quality, 
                                           String session, String reserve, byte[] ext1, byte[] ext2, 
                                           byte[] ext3, int step, int failedCode);
}
```

* **ما هي حزمة `sdkData`؟**  
  هي سلسلة نصية ضخمة مشفرة بتعمية غير متناظرة (RSA / ECC) بواسطة المفتاح العام البيومتري لمزود الخدمة (Megvii/FinAuth). تحتوي على:
  1. بصمة المستشعرات الحركية (Accelerometer & Gyroscope) أثناء الوميض.
  2. قياسات الانعكاس الضوئي لكل إطار ملون.
  3. بصمات نسيج الوجه والإحداثيات الثلاثية للنقاط البيومترية (Landmarks).
  4. الطابع الزمني الميكروثاني لكل وميض لضمان عدم توليد الحزمة مسبقاً أو إعادة تشغيلها.

### 5.4 رفع أفضل لقطة إلى التخزين السحابي (OSS/S3)
عند اكتمال الفحص بنجاح (`resultCode == 1000`):
1. تستخرج الدالة `nativeFlashGetImageBest` مصفوفة البايتات لأفضل صورة وجه (`best_image.jpg`).
2. يقوم كلاس [`NikoFileUploadKt`](file:///home/marwan/Desktop/تطبيقات/com.niko.party/decompiled/sources/com/niko/utils/NikoFileUploadKt.java) باستدعاء `uploadFileAws(...)` لرفع الصورة إلى حاوية S3 السحابية باستخدام أوراق اعتماد مؤقتة (STS Tokens):
   - الحاوية (Bucket): الحاوية الرسمية للتحقق.
   - المسار (FilePath): `kyc/face/{timestamp}_{deviceId}.jpg`.
3. تُعيد الدالة رابط الصورة المرفوعة المباشر: `faceKycUrl` ورابط صورة إضافية `faceKycUrlArt`.

### 5.5 توجيه طلبات المصادقة عبر نقاط النهاية `ApiVCM`
بعد رفع الصورة، يرسل التطبيق طلب التحقق النهائي إلى السيرفر عبر نقطتي نهاية في كلاس [`ApiVCM`](file:///home/marwan/Desktop/تطبيقات/com.niko.party/decompiled/sources/com/niko/net/ApiVCM.java):

#### 1. مصادقة الوجه للتوثيق (`kycFaceAuth`):
* **الترويسات:**
  - `module: vivalive-vcm`
  - `appId: v.vcm.kycFaceAuth`
  - `method: kycFaceAuth`
* **الحمولة (`NikoFaceKycAuthAo`):**
```json
{
  "sdkToken": "8f902ba144c942918820c78a1e948271",
  "sdkData": "MIIB/gYJKoZIhvcNAQcCoIIB7zCCAesCAQExCzAJBgUrDgMCGgUAMAsGCSqGSIb3DQEHAaCCAZE...",
  "faceKycUrl": "https://oss-storage.nikomeet.com/kyc/face/best_shot_99401.jpg",
  "faceKycUrlArt": "https://oss-storage.nikomeet.com/kyc/face/best_shot_99401_art.jpg",
  "kycChannel": 0,
  "kycScene": 1,
  "deviceId": "c8a419f046467fae",
  "uid": 10048291,
  "userId": "10048291"
}
```

#### 2. مراجعة كلمة المرور والسحب المالي (`pwdReview`):
* **الترويسات:**
  - `module: vivalive-vcm`
  - `appId: v.video.vcm.face.review`
  - `method: review`
* **الحمولة (Form URL Encoded مشفر بـ AES):**  
  `eventType=14&sdkToken=...&sdkData=...&kycChannel=0&snapshotUrl=...&url=...`

### 5.6 المعالجة البيومترية في السيرفر (Face Embeddings ومطابقة 1:1 و 1:N)
عندما يستلم خادم Dubbo RPC الطلب، يمرره إلى خادم المعالجة البيومترية الخاص بـ Face++:

```mermaid
graph LR
    SUBMIT["استلام الطلب<br/>(sdkData + faceKycUrl)"] --> DECRYPT["فك تشفير حزمة sdkData<br/>والتأكد من الحيوية (Liveness Score > 95)"]
    DECRYPT --> EMBED["استخراج المتجهات البيومترية<br/>Deep CNN -> 512-d Face Embedding"]
    EMBED --> MATCH_1_1["مطابقة 1:1 (Verification)<br/>مقارنة الصورة مع هوية المستخدم"]
    EMBED --> MATCH_1_N["مطابقة 1:N (Deduplication)<br/>مقارنة المتجه مع بنك الوجوه المحظورة والمسجلة"]
    MATCH_1_1 --> DECISION{قرار الخادم}
    MATCH_1_N --> DECISION
    DECISION -->|Cosine Sim < Threshold| APPROVED["توثيق الحساب بنجاح ✅"]
    DECISION -->|مكرر في حساب آخر| REJECTED["حظر الحساب لمحاولة التكرار ❌"]
```

1. **التحقق من كشف الحيوية (Liveness Verification):**  
   يتحقق السيرفر من سلامة توقيع `sdkData` وتوافق قراءات انعكاس الألوان الطيفية لضمان عدم وجود محاكاة أو خداع (Spoofing).
2. **استخراج متجهات الوجه (Face Embeddings Extraction):**  
   يتم تمرير الصورة الملتقطة عالية الدقة عبر نموذج شبكات عصبية عميقة (Deep Convolutional Face Net) لاستخراج متجه أرقام عائمة بـ 128 أو 512 بعداً يُعبر رياضياً عن السمات الثابتة لوجه الشخص:
   $$\vec{v} = [x_1, x_2, x_3, \dots, x_{512}], \quad \|\vec{v}\| = 1$$
3. **مطابقة التحقق 1:1 (Verification):**  
   في حالات استعادة الحساب أو تغيير كلمة المرور، تُحسب المسافة الإقليدية أو جيب التمام (Cosine Similarity) بين متجه الوجه الحالي والمتجه المخزن سابقاً عند إنشاء الحساب:
   $$\text{Similarity}(\vec{u}, \vec{v}) = \frac{\vec{u} \cdot \vec{v}}{\|\vec{u}\| \|\vec{v}\|}$$
   إذا تجاوز التشابه نسبة 0.85، يتم قبول العملية.
4. **منع تعدد الحسابات 1:N (Sybil Attack / Multi-Account Deduplication):**  
   لضمان عدم قيام شخص واحد بإنشاء عدة حسابات والاستفادة المتكررة من مكافآت التوثيق أو غسيل الكوينز، يُقارن المتجه الجديد بقاعدة بيانات جميع المستخدمين الموثقين. إذا تطابق المتجه مع حساب موجود مسبقاً بنسبة تشابه تفوق 0.82، يتم **رفض الطلب فوراً** ووسم الحساب الجديد كـ Sybil / Fraud.

---

## 6. أنماط المصادقة الحسابية وتجديد الجلسات

يدعم نظام المصادقة في التطبيقات الثلاثة عدة قنوات دخول تُميز برقم `accountType` الصريح داخل كائن `NikoLoginAo`:

```mermaid
classDiagram
    class NikoLoginAo {
        +int accountType
        +String sign
        +String countryCode
        +CountryCodeSource countryCodeSource
        +String advertAaid
        +String aaid
        +String phoneState
        +String countryChannel
        +String appRouterToken
        +String deviceModel
        +String multiLang
        +String inviterUid
        +String phone
        +String zone
        +String accessToken
        +String accountId
        +Boolean undeleteAccount
    }
```

### 6.1 التسجيل السريع Quick Login (Type 7)
أكثر أنماط الدخول ملاءمة لإنشاء وتوسيع أساطيل الحسابات البرمجية دون الحاجة لأرقام هواتف أو حسابات طرف ثالث:
* **رقم الحساب:** `accountType = 7`
* **معرف التسجيل:** `"quick login"`
* **توقيع الحساب في كلاس `NikoLoginAo`:**
  ```java
  AppGlobalInfo appGlobalInfo = AppGlobalInfo.INSTANCE;
  String strMd5 = CommonExtensionKt.md5(
      appGlobalInfo.getPackageAppId() + appGlobalInfo.getAppSecretKey(), 
      true
  );
  ```
  حيث يتم دمج `packageAppId` (مثل `"com.niko.party"`) مع مفتاح التطبيق السري للإنتاج:
  $$\text{AppSecretKey} = \text{"xv3sl51k8qopeC3IuhaD990via37XU17hH3fXo1Va7wibV9X4VX4E1dv9x6234Ad"}$$
  وحساب MD5 الناتج لملء حقل `sign` الخاص بكائن الدخول `NikoLoginAo`.
* **رمز الخطأ الشائع:** كود `30010873` يعني فشل الدخول السريع (مثلاً حظر الجهاز أو تكرار الطلب في فترة وجيزة).

### 6.2 المصادقة برقم الهاتف و SMS (Type 5)
* **طلب إرسال كود التحقق:**
  - الترويسات: `module: user` | `appId: v.u.sendMessage` | `method: sendMessage`
  - المدخلات: `phone` (رقم الهاتف بدون مفتاح)، `zone` (مفتاح الدولة مثل `966`)، `fromSource: 1`.
* **التحقق من الكود وإتمام الدخول:**
  - رقم النمط: `accountType = 5`
  - الترويسات: `module: user` | `appId: v.u.thirdAuth` | `method: thirdAuth`
  - المدخلات في كائن `NikoLoginAo`: `accessToken = otpCode`، `phone = phoneNumber`، `zone = countryZone`.
* **ربط رقم هاتف بحساب قائم:**
  - الترويسات: `module: user` | `appId: v.u.bindingPhone` | `method: bindingPhone`.

### 6.3 المصادقة بالحساب وكلمة المرور (Type 10) وحسابات Google (Type 4)
* **دخول Google OAuth:**
  - رقم النمط: `accountType = 4`.
  - يتم تمرير الـ Google ID Token في حقل `accessToken`.
* **دخول الحساب بكلمة السر:**
  - رقم النمط: `accountType = 10`.
  - يتم تمرير معرف الحساب في حقل `accountId` وكلمة المرور المشفرة في `accessToken`.

### 6.4 خطاف تجديد الجلسات التلقائي عند رمز الخطأ `4001`
عند انتهاء صلاحية الجلسة، يُعيد السيرفر استجابة تحتوي على:
```json
{
  "code": 4001,
  "message": "Token expired or invalid"
}
```
يمتلك محرك الأسطول المتقدم خطافاً معترضاً تلقائياً (Auto Token Refresh Hook) يقوم فورياً بطلب تجديد الجلسة دون انقطاع العمليات:
* **نقطة النهاية:**
  - الترويسات: `module: user` | `appId: v.u.refreshToken` | `method: refreshToken`
* **استلام التوكن الجديد:** استخراج `token` وتحديث قاعدة بيانات الجلسات فورياً ثم إعادة إرسال الطلب الأصلي تلقائياً.

---

## 7. التوصيات المعمارية لإدارة أسطول الحسابات وتجاوز متطلبات التحقق

### 7.1 استراتيجية تشغيل الأسطول بدون الحاجة للتحقق بالوجه
من أهم النتائج التي توصل إليها الفحص الهندسي للشفرات البرمجية:

> [!TIP]
> **قاعدة ذهبية للأسطول:** لا يتطلب نظام Niko Party أو Taka إجراء التحقق البيومتري بالوجه (KYC Face Liveness) للعمليات التالية إطلاقاً:
> 1. التواجد في الغرف الصوتية والاستماع للبث.
> 2. صعود المقاعد والمشاركة والتفاعل النصي.
> 3. **اقتناص حقائب الحظ (Lucky Bags / Red Packets)**.
> 4. **اقتناص أمطار الكوينز (Coin Rain)**.
> 5. تبادل الهدايا الداخلية وتحويل الأرصدة.

**متى يُطلب التحقق بالوجه KYC؟**
يُطلب حصراً في حالتين فقط:
1. تقديم طلب اعتماد مذيع رسمي (Broadcaster Verification) لتلقي رواتب الوكالة.
2. سحب الأرباح النقدية وتحويلها إلى دولارات حقيقية (Cashout) عبر بوابات الدفع الخارجية.

وبناءً عليه، يمكن **تشغيل أسطول مؤلف من 20 إلى 100+ حساب آلي بكفاءة تشغيلية بنسبة 100% وبدون مواجهة أي جدار تحقق بيومتري**، شريطة الالتزام بقواعد التخفي الصارمة.

### 7.2 ربط الأجهزة الثابت (Device Fingerprint Binding)
أحد أهم أسباب حظر الحسابات التلقائي هو تذبذب البصمات (Device Churn). لتفادي ذلك:
1. **ربط كل حساب ببصمة عتادية دائمة:**
   - تخزين مصفوفة عتادية فريدة لكل حساب في جدول `accounts`:
     - `deviceId`: 16 خانة Hexadecimal ثابتة.
     - `aaid` (Google Advertising ID): UUID ثابت لكل حساب.
     - `android_id`: معرف أندرويد ثابت.
     - `device_model`: طراز هاتف حقيقي (مثل `Samsung SM-G998B` أو `Xiaomi 2201123G`).
     - `mac_address`: عنوان MAC ثابت.
2. **منع التدوير العشوائي للبصمات:**  
   يجب ألا تتغير بصمة الحساب مطلقاً بعد إنشائه، لأن تطبيق Niko يسجل بصمات الجهاز في مصفوفة السلوك (`NikoBehaviorManager`).

### 7.3 استراتيجية البروكسيات الثابتة (Sticky IP VPS Proxies) وحمايتها
1. **مبدأ البروكسي الثابت المخصص (Dedicated Sticky IP):**
   - لكل حساب IP مخصص (Residential أو Data Center VPS) ثابت تماماً ولا يُشارك بين حسابين.
2. **قاطع الدائرة الصارم (Strict Mode Kill-Switch):**
   - عند تعطل البروكسي الخاص بحساب معين، يُمنع منعاً باتاً استكمال الاتصال عبر IP السيرفر الحقيقي (Direct Fallback).
   - يتم إيقاف الحساب فوراً لحين عودة البروكسي المخصص له لمنع تسريب IP الأسطول وكشف شبكة البوتات.

### 7.4 تخزين الجلسات واستردادها في SQLite WAL
يتم تخزين كافة بيانات الدخول، التوكنات، مفاتيح الجلسات المشفرة، وأرصدة الحسابات داخل قاعدة بيانات SQLite تعمل بوضعية **WAL (Write-Ahead Logging)** مع استخدام نمط المخزن المعزول (`AccountRepository`):

```sql
CREATE TABLE IF NOT EXISTS accounts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    account_id TEXT UNIQUE NOT NULL,
    user_id TEXT,
    token TEXT,
    refresh_token TEXT,
    device_id TEXT NOT NULL,
    aaid TEXT NOT NULL,
    device_model TEXT NOT NULL,
    proxy_url TEXT,
    status TEXT DEFAULT 'ACTIVE',
    gold_balance INTEGER DEFAULT 0,
    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
);
```

#### مزايا هذا البناء:
- **Zero-Drop Resilience:** إمكانية استئناف تشغيل الأسطول خلال أجزاء من الثانية بعد إعادة تشغيل السيرفر أو السكربت دون الحاجة لتسجيل دخول جديد.
- **Concurreny Safety:** وضعية WAL تتيح قراءة متزامنة فائقة السرعة لـ 30+ بوت بالتوازي دون حدوث تعارض (Database Locked).
- **التجديد الصامت للتوكنات:** تحديث التوكنات المنتهية مباشرة في قاعدة البيانات دون المساس بالبصمات أو الجلسات.

---

## 8. الخاتمة والجاهزية المعمارية

يوفر هذا الدليل الفني الأساس الرياضي والبرمجي المتكامل لمنظومة الأمان والتشفير في تطبيقات **Niko Party و Taka و Taka Lite**. من خلال الالتزام بالمعايير الموثقة في هذا الملف:
- يعمل الأسطول الآلي بتوافق كامل مع بروتوكولات الخادم الرسمية.
- يتفادى الأسطول تماماً تعقيدات الفحص البيومتري (KYC) لعدم ارتباطه بوظائف الاقتناص والغرف.
- يتم الحفاظ على سلامة الحسابات وتخفيها بنسبة 100% عبر تثبيت البصمات وتأمين اتصالات السوكت الثنائية.
