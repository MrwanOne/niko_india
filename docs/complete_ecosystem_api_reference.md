# 🌐 المرجع الشامل والنهائي لنقاط النهاية لمنظومة التطبيقات الثلاثية
## Complete Ecosystem API Endpoints Reference: Niko Party, Taka & Taka Lite
### الإصدار الموحد 2.0.0 — دليل الهندسة العكسية والربط البرمجي لجميع خدمات Dubbo RPC و WebSockets و Agency Gateways

---

> **معلومات التوثيق والمصادر الميدانية:**
> - **مسار الحفظ:** `/home/marwan/Desktop/تطبيقات/com.niko.party/niko_clean/docs/complete_ecosystem_api_reference.md`
> - **التطبيقات المغطاة:**
>   1. **Niko Party** (`com.niko.party` — الإصدار v2.0.14)
>   2. **Taka / Taka Party** (`com.taka.vhgyk` — الإصدار v3.1.0 / v3.0.4)
>   3. **Taka Lite** (`com.takalite.kyhwk` — الإصدار v3.0.4)
> - **المصادر البرمجية المفحوصة والمطابقة للبايت كود:**
>   - كلاسات Java و Smali: `com.niko.net.*`, `com.lwchat.*`, `com.live.lwchat.*`, `com.socket.cn.*`, `com.niko.socket.NikoSocketReceiver`.
>   - محركات التشفير الميدانية: `AesUtils.java`, `EncryptUtils.java`, `LWChat_HeaderInterceptor.smali`.
>   - خوادم الوكالة: `node-agency.takaglobals.com`.

---

## 📑 فهرس المحتويات

1. [هندسة البوابة الموحدة (Unified Gateway Architecture)](#1-هندسة-البوابة-الموحدة-unified-gateway-architecture)
   - [1.1 خوادم المنظومة ونطاقات توجيه Dubbo RPC](#11-خوادم-المنظومة-ونطاقات-توجيه-dubbo-rpc)
   - [1.2 هيكل الترويسات الإلزامية (HTTP Request Headers)](#12-هيكل-الترويسات-الإلزامية-http-request-headers)
   - [1.3 هيكل جسم الطلب المشفر (Three-Part Encrypted Body)](#13-هيكل-جسم-الطلب-المشفر-three-part-encrypted-body)
   - [1.4 معادلات التشفير والتوقيع الرقمي (Cryptographic Formulas & Signatures)](#14-معادلات-التشفير-والتوقيع-الرقمي-cryptographic-formulas--signatures)
2. [نقاط النهاية المشتركة للتطبيقات الثلاثة (Unified Shared RPC Endpoints)](#2-نقاط-النهاية-المشتركة-للتطبيقات-الثلاثة-unified-shared-rpc-endpoints)
   - [2.1 خدمات المستخدم والمصادقة والحسابات (User & Account Services)](#21-خدمات-المستخدم-والمصادقة-والحسابات-user--account-services)
   - [2.2 خدمات الغرف الصوتية (Voice Rooms - `vivalive-voice-room`)](#22-خدمات-الغرف-الصوتية-voice-rooms---vivalive-voice-room)
   - [2.3 إدارة المقاعد والمايكات وجدول أكواد العمليات (Seat Management & Event Types)](#23-إدارة-المقاعد-والمايكات-وجدول-أكواد-العمليات-seat-management--event-types)
   - [2.4 اقتناص المظاريف الحمراء وحقائب الحظ وأمطار العملات (`vivalive-activity`)](#24-اقتناص-المظاريف-الحمراء-وحقائب-الحظ-وأمطار-العملات-vivalive-activity)
   - [2.5 الهدايا والمحفظة والعملات والمتاجر (`vivalive-order` / `vivalive-account` / `goods`)](#25-الهدايا-والمحفظة-والعملات-والمتاجر-vivalive-order--vivalive-account--goods)
   - [2.6 خدمات التحقق وبصمة الوجه والـ KYC (`vivalive-vcm` - `ApiVCM`)](#26-خدمات-التحقق-وبصمة-الوجه-والـ-kyc-vivalive-vcm---apivcm)
   - [2.7 خدمات الرسائل والشات والتواصل (`vivalive-message` / RongCloud IM)](#27-خدمات-الرسائل-والشات-والتواصل-vivalive-message--rongcloud-im)
   - [2.8 خدمات العلاقات والـ CP واللحظات (`vivalive-relation`)](#28-خدمات-العلاقات-والـ-cp-واللحظات-vivalive-relation)
3. [بروتوكول السوكت اللحظي (Socket OpCodes & Room Broadcast Events)](#3-بروتوكول-السوكت-اللحظي-socket-opcodes--room-broadcast-events)
   - [3.1 بنية الحزمة الثنائية (Binary Protocol Layout & TEA Encryption)](#31-بنية-الحزمة-الثنائية-binary-protocol-layout--tea-encryption)
   - [3.2 جدول أكواد العمليات الأساسية (Core Socket OpCodes)](#32-جدول-أكواد-العمليات-الأساسية-core-socket-opcodes)
   - [3.3 فهرس أحداث الغرف اللحظية الشامل (Complete Room Socket Events 2201-3015039)](#33-فهرس-أحداث-الغرف-اللحظية-الشامل-complete-room-socket-events-2201-3015039)
4. [بوابة إدارة الوكالات المشتركة (`node-agency.takaglobals.com`)](#4-بوابة-إدارة-الوكالات-المشتركة-node-agencytakaglobalscom)
   - [4.1 نقاط نهاية المصادقة وإدارة المشرفين](#41-نقاط-نهاية-المصادقة-وإدارة-المشرفين)
   - [4.2 إدارة الوكالات والمذيعين والأداء](#42-إدارة-الوكالات-والمذيعين-والأداء)
   - [4.3 السجلات والتدفقات المالية والمهام](#43-السجلات-والتدفقات-المالية-والمهام)
   - [4.4 استعلام خدمات Dubbo والنظام الداخلي](#44-استعلام-خدمات-dubbo-والنظام-الداخلي)
5. [جدول المقارنة وحقول التمييز بين التطبيقات الثلاثة](#5-جدول-المقارنة-وحقول-التمييز-بين-التطبيقات-الثلاثة)
6. [أمثلة برمجية متكاملة لاستدعاء الـ API ومحاكاة البث اللحظي](#6-أمثلة-برمجية-متكاملة-لاستدعاء-الـ-api-ومحاكاة-البث-اللحظي)

---

## 1. هندسة البوابة الموحدة (Unified Gateway Architecture)

تشترك تطبيقات **Niko Party** و **Taka** و **Taka Lite** في نفس البنية التحتية الخلفية المبنية على بروتوكول **Apache Dubbo RPC** المعروض عبر بوابات HTTP/HTTPS موحدة. بالرغم من اختلاف واجهات أندرويد وبعض الحزم ومفاتيح التشفير، فإن جميع الخدمات الداخلية ومسارات الـ RPC وأسماء الحقول والترتيب الداخلي موحدة تماماً.

```
       ┌────────────────────────────────────────────────────────┐
       │                Ecosystem Client Layers                 │
       │   [Niko Party]          [Taka Pro]       [Taka Lite]   │
       └───────┬─────────────────────┬─────────────────┬────────┘
               │                     │                 │
               ▼                     ▼                 ▼
 ┌────────────────────────┐┌────────────────────────┐┌────────────────────────┐
 │   api.nikomeet.com     ││   api.takaworlds.com   ││     takalite.com       │
 │   api.nikoparty.com    ││    takaglobals.com     ││      takalite.me       │
 └───────────┬────────────┘└───────────┬────────────┘└───────────┬────────────┘
             │                         │                         │
             └─────────────────────────┼─────────────────────────┘
                                       ▼
                       ┌──────────────────────────────┐
                       │  HTTP POST / (Root Gateway)  │
                       │  Headers: module, appId,     │
                       │           method, sign, time │
                       └──────────────┬───────────────┘
                                       │
                                       ▼
                       ┌──────────────────────────────┐
                       │  Dubbo RPC Microservices     │
                       │  ├── vivalive-user / login   │
                       │  ├── vivalive-voice-room     │
                       │  ├── vivalive-activity       │
                       │  ├── vivalive-account        │
                       │  ├── vivalive-order          │
                       │  ├── vivalive-vcm (KYC)      │
                       │  └── vivalive-message        │
                       └──────────────────────────────┘
```

---

### 1.1 خوادم المنظومة ونطاقات توجيه Dubbo RPC

جميع طلبات الـ RPC في المنظومة ترسل حصراً كـ **HTTP POST** إلى مسار الجذر الموحد (`/`):

| التطبيق المستهدف | النطاق الأساسي (Host) | البيئة والاستخدام |
| :--- | :--- | :--- |
| **Niko Party (العالمي/الشرق الأوسط)** | `https://api.nikomeet.com/` | بوابة الإنتاج الأساسية للنسخة العالمية والعربية |
| **Niko Party (الهند وآسيا)** | `https://api.nikoparty.com/` | بوابة الإنتاج الإقليمية لمنطقة الهند |
| **Niko Party (بيئة الاختبار)** | `https://api-qa.girlsmm.com/` | خادم الفحص الداخلي و QA للمطورين |
| **Taka / Taka Party** | `https://takaworlds.com/` و `api.takaworlds.com` | خادم الإنتاج لتطبيق Taka الأساسي |
| **Taka Lite** | `https://takalite.com/` و `takalite.me` | خادم النسخة الخفيفة الموفرة للموارد |
| **بوابة إدارة الوكالات المشتركة** | `https://node-agency.takaglobals.com` | بوابة الـ Backend لإدارة الوكالات والمشرفين والشحن |
| **لوحة تحكم الوكالات (Frontend)** | `https://agent.takaglobals.com/admin` | تطبيق الويب (SPA) للمشرفين والوكالات |
| **خوادم السوكت المباشرة (TCP 8888)**| `s.nikomeet.com` / `takaworlds.com` / `takalite.com` | خوادم التراسل اللحظي الثنائي وبث أحداث الغرف |

---

### 1.2 هيكل الترويسات الإلزامية (HTTP Request Headers)

تتطلب البوابة الموحدة حقن الترويسات التالية في كل طلب HTTP POST:

```http
POST / HTTP/1.1
Host: api.nikomeet.com
Content-Type: text/plain; charset=UTF-8
Accept-Language: ar-SA,ar;q=0.9
User-Agent: okhttp/3.14.9
appKey: 12001401
publicKey: A9LAMhY/PHA9tcPC
rpcType: dubbo
module: vivalive-voice-room
appId: v.v.r.enterRoom
method: enterRoom
token: tok_991823abce12837491
time: 1731558234123
timestamp: 1731558234123
sign: E3C1A52881D2A5780D2B4FB6D4FE92A1
version: 1.1.2
channel: google
Connection: keep-alive
```

#### تفصيل الترويسات:
- `module`: اسم خدمة Dubbo المستهدفة في السيرفر (مثل `vivalive-voice-room`, `vivalive-activity`, `user`, `vivalive-vcm`).
- `method`: اسم التابع البرمجي (RPC Method) المطلوب استدعاؤه.
- `appId`: معرّف التوجيه الداخلي (مثل `v.v.r.enterRoom` أو `v.acti.receiveRoomRedPacket`). في تطبيق Taka/Lite يتم تشفيره داخل الترويسة بـ AES عبر `publicKey`.
- `appKey`: معرّف المشروع (في Niko: `12001401`، في Taka: `310` أو `304`).
- `publicKey`: المفتاح العام الموحد عبر المنظومة: `A9LAMhY/PHA9tcPC`.
- `token`: توكن المصادقة للجلسة النشطة (يترك فارغاً فقط في طلبات تسجيل الدخول والـ thirdAuth).
- `sign`: التوقيع الأمني الرقمي للطلب (موضح أدناه).
- `time` / `timestamp`: طابع زمني بالمللي ثانية (Unix Timestamp ms).

---

### 1.3 هيكل جسم الطلب المشفر (Three-Part Encrypted Body)

قبل التشفير، يتكون جسم الطلب من كائن JSON ذي 3 عقد رئيسية:

```json
{
  "baseParams": {
    "appId": "7c23cbdd-ed9c-4c57-903c-0c5ac87d6277",
    "packageAppId": "",
    "appKey": "12001401",
    "lang": "ar",
    "device": "android_dev_a89bc213456f",
    "debug": "false",
    "openVpn": "false",
    "phoneState": "0",
    "sysLanguage": "ar",
    "sysCountryCode": "SA",
    "simCountryCode": "sa",
    "ispCountryCode": "sa",
    "gps_adid": "",
    "lat": "",
    "lng": ""
  },
  "userAuth": {
    "appId": "7c23cbdd-ed9c-4c57-903c-0c5ac87d6277",
    "device": "android_dev_a89bc213456f",
    "userId": "100234512",
    "token": "tok_991823abce12837491"
  },
  "business": {
    "productId": "12001401",
    "appKey": "12001401",
    "deviceId": "android_dev_a89bc213456f",
    "device": "android_dev_a89bc213456f",
    "lang": "ar",
    "appId": "7c23cbdd-ed9c-4c57-903c-0c5ac87d6277",
    "userId": "100234512",
    "uid": 100234512,
    "__service": "vivalive-voice-room",
    "__method": "v.v.r.enterRoom",
    "cname": "36997013_1",
    "password": ""
  }
}
```

1. **`baseParams`**: بيانات بصمة الجهاز والبيئة والنظام الجغرافي.
2. **`userAuth`**: بيانات المصادقة والتوكن ومعرف المستخدم.
3. **`business`**: المعاملات الفعلية للتابع البرمجي (Payload Arguments).

---

### 1.4 معادلات التشفير والتوقيع الرقمي (Cryptographic Formulas & Signatures)

#### أ. تشفير الـ Payload (AES-128-ECB PKCS7/5)
يتم تحويل كائن الـ JSON الموحد إلى سلسلة نصية UTF-8، ثم تشفيرها بـ AES في وضع ECB مع حشو PKCS7/5 وتحويل الناتج إلى Base64:
- في **Niko Party**: `BODY_SECRET = "58df15b922e44225"`
- في **Taka و Taka Lite**: `BODY_SECRET = "706b7f2032504637"`

```python
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad
import base64

def encrypt_payload(json_str: str, secret_key: str) -> str:
    cipher = AES.new(secret_key.encode("utf-8"), AES.MODE_ECB)
    padded = pad(json_str.encode("utf-8"), AES.block_size, style="pkcs7")
    return base64.b64encode(cipher.encrypt(padded)).decode("utf-8")

def decrypt_payload(b64_str: str, secret_key: str) -> str:
    cipher = AES.new(secret_key.encode("utf-8"), AES.MODE_ECB)
    decrypted = cipher.decrypt(base64.b64decode(b64_str))
    return unpad(decrypted, AES.block_size, style="pkcs7").decode("utf-8")
```

#### ب. خوارزمية توقيع ترويسات الطلب (`Header Sign` في Taka/Lite و Niko)
تم استخراج المعادلة الدقيقة من دالة `getSign()` في `LWChat_HeaderInterceptor`:
$$\text{Sign} = \text{MD5}("content" + \text{bodyString} + "method" + \text{method} + "module" + \text{module} + "rpcType" + "dubbo" + "timestamp" + \text{timestamp} + \text{secretWord}).\text{upper()}$$
حيث تكون `secretWord = "vivalive"` في بيئة الإنتاج (`"vivalive-qa"` في بيئة الاختبار).

#### ج. توقيع الـ Query Sign لطلبات المصادقة الحساسة (`thirdAuth`, `sendMessage`, `bindingPhone`)
$$\text{Sign} = \text{MD5}(\text{packageAppId} + \text{appSecretKey}).\text{upper()}$$
مفاتيح الإنتاج الرسمية المستخرجة:
- النسخة العربية الدولية: `xv3sl51k8qopeC3IuhaD990via37XU17hH3fXo1Va7wibV9X4VX4E1dv9x6234Ad`
- النسخة الهندية: `S5o0L7oaBIMXhcA8P21A3cL6tLd4vOl57acL3bpA1rm0j5H0hvtSNuj1uF9BtNEW`

---

## 2. نقاط النهاية المشتركة للتطبيقات الثلاثة (Unified Shared RPC Endpoints)

---

### 2.1 خدمات المستخدم والمصادقة والحسابات (User & Account Services)
- **الموديول (Module):** `user` (أو `vivalive-login` في بعض التوجيهات)
- **كلاس الواجهة في أندرويد:** `com.niko.net.ApiUser`

#### 1. تسجيل الدخول السريع وجلب الجلسة (`thirdAuth`)
- **AppId:** `v.u.thirdAuth` | **Method:** `thirdAuth`
- **الغرض:** تسجيل الدخول بواسطة Google / Facebook / Device ID وحصد الـ `token` والـ `userId`.
- **معاملات الـ `business`:**
  ```json
  {
    "authType": 1,
    "loginType": 2,
    "thirdToken": "ya29.a0AfH6SM...",
    "email": "user@gmail.com",
    "nickname": "EchoSniper",
    "headImg": "https://lh3.googleusercontent.com/...",
    "device": "android_dev_a89bc213456f"
  }
  ```
- **نموذج الاستجابة:**
  ```json
  {
    "code": 200,
    "msg": "success",
    "data": {
      "userId": "100234512",
      "token": "tok_991823abce12837491",
      "appId": "7c23cbdd-ed9c-4c57-903c-0c5ac87d6277",
      "nickname": "EchoSniper",
      "headImg": "https://img.nikomeet.com/avatar/100234512.jpg",
      "imToken": "rc_im_token_xyz..."
    }
  }
  ```

#### 2. تجديد التوكن تلقائياً (`refreshToken`)
- **AppId:** `v.u.refreshToken` | **Method:** `refreshToken`
- **الغرض:** تجديد صلاحية الجلسة قبل انتهائها أو عند استقبال كود الخطأ `4001`.
- **معاملات الـ `business`:** `{}` (يعتمد على `userAuth.token` القديم).
- **النتيجة:** توكن جديد صالح لـ 30 يوماً.

#### 3. إرسال رمز التحقق SMS (`sendMessage`)
- **AppId:** `v.u.sendMessage` | **Method:** `sendMessage`
- **المعاملات:**
  - `phone` (str): رقم الهاتف بدون رمز الدولة.
  - `zone` (str): مفتاح الدولة (مثل `"966"` للسعودية، `"20"` لمصر).
  - `sign` (str): توقيع MD5 لـ `packageAppId + appSecretKey`.
  - `fromSource` (int): مصدر الطلب (`1` = تسجيل دخول، `2` = ربط هاتف).

#### 4. التحقق وربط رقم الهاتف (`bindingPhone`)
- **AppId:** `v.u.bindingPhone` | **Method:** `bindingPhone`
- **المعاملات:** `phone`, `zone`, `code` (رمز التحقق المستلم)، `sign`.

#### 5. الاستعلام عن الملف الشخصي الشامل (`queryUserAccountInfo`)
- **AppId:** `v.u.queryUserAccountInfo` | **Method:** `queryUserAccountInfo`
- **الغرض:** جلب بيانات الحساب الحالي (المستوى، العملات، المتابعين، المعرف المميز).
- **الاستجابة:** كائن `AccountInfoBean` متضمناً `userId`, `displayId`, `level`, `gender`, `coinBalance`.

#### 6. الاستعلام عن مستخدم آخر برقم المعرف (`queryUserSimple`)
- **AppId:** `v.u.queryUserSimple` | **Method:** `queryUserSimple`
- **المعاملات:** `targetUid` (str): معرّف الحساب المستهدف.

#### 7. تعديل الملف الشخصي (`updateUser`)
- **AppId:** `v.u.updateUser` | **Method:** `updateUser`
- **المعاملات:** `nickName`, `headImg`, `sex` (`1` ذكر، `2` أنثى)، `birthday`, `signature`.

#### 8. متابعة وإلغاء متابعة مستخدم / مذيع (`followAnchor` / `unFollowAnchor`)
- **الموديول:** `vivalive-anchor` | **AppId:** `v.a.followAnchor` / `v.a.unFollowAnchor`
- **المعاملات:** `anchorAppId` (str), `anchorUserId` (str).

#### 9. البحث عن مستخدم (`searchUser`)
- **الموديول:** `vivalive-anchor` | **AppId:** `v.a.searchUser`
- **المعاملات:** `displayId` (str): المعرف الرقمي الظاهر في التطبيق.

#### 10. توجيه التطبيق والمستخدم (`appRouter` / `userRouter`)
- **AppId:** `v.u.appRouter` / `v.u.userRouter`
- **الغرض:** فحص الدولة وتحديد `appId` الأنسب وتحديد ما إذا كان المستخدم يتبع خادم الشرق الأوسط أو الهند أو النسخ الخفيفة.

---

### 2.2 خدمات الغرف الصوتية (Voice Rooms - `vivalive-voice-room`)
- **كلاس الواجهة في أندرويد:** `com.niko.net.ApiRoom`

#### 1. دخول الغرفة الصوتية (`enterRoom`)
- **AppId:** `v.v.r.enterRoom` | **Method:** `enterRoom`
- **المعاملات:**
  - `cname` (str): اسم قناة الغرفة، بصيغة `{roomId}_1` (مثال: `"36997013_1"`).
  - `password` (str): كلمة مرور الغرفة (فارغة إذا كانت مفتوحة).
- **الاستجابة:**
  ```json
  {
    "roomId": "36997013",
    "channelName": "36997013_1",
    "anchorUserId": "100234512",
    "rtcToken": "0067c23cbdd...",
    "roomTitle": "جلسة سمر وطرب",
    "announcement": "أهلاً بالجميع، يرجى الالتزام بالاحترام",
    "roomMode": 1,
    "hasRedPacket": 1
  }
  ```

#### 2. الخروج من الغرفة (`leaveRoom`)
- **AppId:** `v.v.r.leaveRoom` | **Method:** `leaveRoom`
- **المعاملات:** `cname` (str): `{roomId}_1`.

#### 3. استعلام تفاصيل الغرفة (`queryRoomInfo`)
- **AppId:** `v.v.r.queryRoomInfo` | **Method:** `queryRoomInfo`
- **المعاملات:** `roomId` (str).

#### 4. جلب مقاعد الغرفة والمايكات الثمانية (`queryRoomSeatInfoList`)
- **AppId:** `v.v.r.queryRoomSeatInfoList` | **Method:** `queryRoomSeatInfoList`
- **المعاملات:** `roomId` (str).
- **الاستجابة:** مصفوفة من 8 إلى 12 مقعداً، مع حالة كل مقعد (`status`), `orderNo`, `userId`, `mute`.

#### 5. جلب قائمة الغرف النشطة والشائعة (`queryPopularRoomInfoList`)
- **AppId:** `v.v.r.queryPopularRoomInfoList` | **Method:** `queryPopularRoomInfoList`
- **المعاملات:** `pageNo` (int), `pageSize` (int), `queryFlag` (int), `jsonObject_filter`.

#### 6. إشعار الغرفة بدخول متابع للمضيف (`notifyFollowUserEnterRoom`)
- **AppId:** `v.v.r.notifyFollowUserEnterRoom` | **Method:** `notifyFollowUserEnterRoom`
- **المعاملات:** `roomId`, `followAppId`, `followUserId`.

#### 7. تعديل إعدادات وإعلان الغرفة (`updateRoomInfo`)
- **AppId:** `v.v.r.updateRoomInfo` | **Method:** `updateRoomInfo`
- **المعاملات:** `roomId`, `title`, `announcement`, `cover`, `roomMode`, `takeMicMode`, `password`.

#### 8. إنشاء وتأسيس غرفة جديدة (`liveParty`)
- **AppId:** `v.v.r.liveParty` | **Method:** `liveParty`
- **المعاملات:** `title`, `announcement`, `type` (`1` عادي، `2` ألعاب)، `gameCategory`.

#### 9. البحث عن غرفة صوتية (`searchRoom`)
- **AppId:** `v.v.r.searchRoom` | **Method:** `searchRoom`
- **المعاملات:** `roomId`, `displayId`.

#### 10. نظام تحديات الغرف (PK Challenges)
- `initPkMatch` (`v.v.r.initPkMatch`): بدء البحث عن تحدي عشوائي.
- `invitePk` (`v.v.r.invitePk`): دعوة غرفة محددة لمبارزة PK (`roomId`, `targetRoomId`, `fireDuration`).
- `agreeRoomPkInvite` (`v.v.r.invitePkHandle`): قبول أو رفض دعوة الـ PK (`inviteId`, `state`).
- `closeRoomPk` (`v.v.r.closePk`): إنهاء جولة الـ PK الحالية.

---

### 2.3 إدارة المقاعد والمايكات وجدول أكواد العمليات (Seat Management & Event Types)
تتم كافة عمليات المايكات عبر التابع المركزي:
- **الموديول:** `vivalive-voice-room`
- **AppId:** `v.v.r.updateSeatInfo` | **Method:** `updateSeatInfo`
- **المعاملات الأساسية:**
  - `eventType` (int): كود العملية من الجدول التالي.
  - `orderNo` (int): رقم المقعد من 1 إلى 8 (أو 12).
  - `roomId` (str): معرّف الغرفة الصوتية.
  - `targetAppId` (str): معرّف التطبيق للمستخدم المستهدف.
  - `targetUserId` (str): معرّف المستخدم المستهدف.
  - `token` (str): توكن المصادقة.
  - `extraTag` (int): علامة إضافية للعملية.

#### جدول أكواد العمليات الحصري (Seat Event Codes):
المستخرج نصاً من `RoomSeatInfoKt.java`:

| كود العملية (`eventType`) | الاسم الثابت في الكود | الوصف والتأثير | الصلاحية المطلوبة |
| :---: | :--- | :--- | :--- |
| **`2001`** | `TAKE_MIC` | **صعود المايك:** جلوس المستخدم على المقعد الشاغر | أي عضو |
| **`2002`** | `LEAVE` | **النزول من المايك:** نزول المستخدم طوعياً من مقعده | صاحب المقعد |
| **`2003`** | `INVITE` | **دعوة للمايك:** دعوة مستخدم من الحضور للصعود لمقعد شاغر | المالك / المشرف |
| **`2004`** | `MIC_AGREE` | **موافقة:** قبول طلب مستخدم من قائمة الانتظار | المالك / المشرف |
| **`2005`** | `MIC_REFUSE` | **رفض:** رفض طلب الصعود للمايك | المالك / المشرف |
| **`2006`** | `LOCK` | **قفل المقعد:** إغلاق المايك ومنع أي شخص من الصعود عليه | المالك / المشرف |
| **`2007`** | `TURN_OFF` | **كتم المايك إدارياً:** إغلاق ميكروفون الجالس إجبارياً | المالك / المشرف |
| **`2008`** | `UNLOCK` | **فتح المقعد:** إعادة إتاحة المقعد المقفل للعامة | المالك / المشرف |
| **`2009`** | `TURN_ON` | **إلغاء كتم المايك إدارياً:** السماح للمستخدم بالكلام | المالك / المشرف |
| **`2010`** | `LEAVE_OWNER` | **إنزال إجباري:** طرد المستخدم الجالس من المايك إلى الحضور | المالك / المشرف |
| **`2011`** | `APPLY_SEAT` | **طلب المايك:** الانضمام لطابور انتظار الصعود للمايك | الحضور |
| **`2012`** | `EXIT_SEAT` | **إلغاء الطلب:** الخروج من طابور انتظار المايك | الحضور |
| **`9990`** | `KICK_OUT` | **طرد وحظر:** طرد المستخدم نهائياً خارج الغرفة الصوتية | المالك / المشرف |
| **`9991`** | `TURN_VOICE_ON` | **تشغيل الصوت المحلي:** فتح استقبال الصوت على جهاز المستخدم | محلي |
| **`99922`** | `TURN_VOICE_OFF` | **كتم الصوت المحلي:** كتم صوت المايك محلياً | محلي |

#### تبديل المقعد المباشر (`mergeUpdateSeatInfo`):
- **AppId:** `v.v.r.mergeUpdateSeatInfo` | **Method:** `mergeUpdateSeatInfo`
- **المعاملات:** `originOrderNo` (المقعد الحالي), `orderNo` (المقعد الجديد), `roomId`, `eventType`.

---

### 2.4 اقتناص المظاريف الحمراء وحقائب الحظ وأمطار العملات (`vivalive-activity`)
- **كلاس الواجهة في أندرويد:** `com.niko.net.ApiActivity`

#### 1. اقتناص حقيبة الحظ / المظروف العادي (`receiveRoomRedPacket`)
- **AppId:** `v.acti.receiveRoomRedPacket` | **Method:** `receiveRoomRedPacket`
- **المعاملات:**
  - `redPacketId` (str): المعرف الفريد لحقيبة الحظ.
  - `extraUserInfo` (str): بيانات إضافية مشفرة للمستخدم.
- **الاستجابة:**
  ```json
  {
    "code": 200,
    "msg": "success",
    "data": {
      "coinCount": 250,
      "redPacketId": "rp_88192301",
      "isBest": true,
      "remainCount": 0
    }
  }
  ```

#### 2. فتح صندوق مظروف الألعاب (`receiveRedPacket`)
- **AppId:** `v.acti.receiveRedPacket` | **Method:** `receiveRedPacket`
- **المعاملات:** `redPacketId` (str).

#### 3. فحص المظاريف النشطة حالياً داخل الغرفة (`queryOngoingRoomRedPacket`)
- **AppId:** `v.acti.queryOngoingRoomRedPacket` | **Method:** `queryOngoingRoomRedPacket`
- **المعاملات:** `roomId` (str).
- **الاستجابة:** قائمة بالحقائب المتاحة، إجمالي العملات، وتوقيت العد التنازلي المتبقي بالميلي ثانية.

#### 4. إرسال نقرات مطر العملات (`submitRoomRedPacketRainData`)
- **AppId:** `v.acti.submitRoomRedPacketRainData` | **Method:** `submitRoomRedPacketRainData`
- **المعاملات في جسم الطلب (`PacketAo`):**
  - `rainId` (str): معرف جولة المطر.
  - `clickCount` (int): عدد النقرات المحققة (يُنصح برقم بشري بين 40-75).
  - `roomId` (str): معرّف الغرفة.

#### 5. استعلام نتيجة وأرباح مطر العملات (`queryUserRedPacketRainReceiveResult`)
- **AppId:** `v.acti.queryUserRedPacketRainReceiveResult` | **Method:** `queryUserRedPacketRainReceiveResult`
- **الاستجابة:** كائن `QueryPacketReceiveBean` يحتوي على العملات المكتسبة الإجمالية.

#### 6. استعلام سجل مستلمي الحقيبة (`queryReceiveRecordByRedPacketId`)
- **AppId:** `v.acti.queryReceiveRecordByRedPacketId` | **Method:** `queryReceiveRecordByRedPacketId`
- **المعاملات:** `redPacketId`, `pageNo`, `pageSize`.

#### 7. إطلاق مظروف أحمر عادي أو مطر عملات (`createRoomRedPacket` / `createRoomRedPacketRain`)
- **AppId:** `v.acti.createRoomRedPacket` / `v.acti.createRoomRedPacketRain`
- **المعاملات في `PacketAo`:** `totalCoin` (إجمالي الذهب), `count` (عدد الحصص), `roomId`.

#### 8. مكافأة تسجيل الدخول اليومي (`checkIn`)
- **AppId:** `v.acti.checkIn` | **Method:** `checkIn`
- **المعاملات:** `userId` (str).

---

### 2.5 الهدايا والمحفظة والعملات والمتاجر (`vivalive-order` / `vivalive-account` / `goods`)

#### 1. استعلام كافة الأرصدة والعملات (`queryUserAllCurrencyBalances`)
- **الموديول:** `vivalive-account` | **AppId:** `v.ac.queryUserAllCurrencyBalances`
- **الاستجابة:**
  ```json
  {
    "code": 200,
    "data": {
      "coinNum": 154200,
      "diamondNum": 850,
      "beanNum": 12000,
      "gameCoinNum": 350000
    }
  }
  ```

#### 2. إرسال هدية في الغرفة الصوتية (`sendGiftVc`)
- **الموديول:** `vivalive-order` | **AppId:** `v.o.sendGiftVc`
- **جسم الطلب (`GiftSendBody`):**
  ```json
  {
    "goodsId": 105,
    "goodsNum": 1,
    "price": 100,
    "roomId": "36997013",
    "sendType": 2,
    "targetUserId": "100455610",
    "targetAppId": "7c23cbdd-ed9c-4c57-903c-0c5ac87d6277"
  }
  ```
  - `sendType`: `0` للغرفة بالكامل، `1` لكافة مقاعد المايك، `2` لشخص محدد، `3` لمقاعد مختارة.

#### 3. جلب قائمة الهدايا المتاحة وتصنيفاتها (`queryTabGoods`)
- **الموديول:** `goods` | **AppId:** `v.g.queryTabGoods` | **Method:** `queryTabGoods`
- **المعاملات:** `goodsSecondCategory`, `tabs`, `version`.

#### 4. جلب حائط الهدايا المجمعة للمستخدم (`queryGiftWall`)
- **الموديول:** `vivalive-order` | **AppId:** `v.o.queryGiftWall`
- **المعاملات:** `appId`, `userId`, `fromAppId`, `fromUserId`.

#### 5. تبديل عملات الألعاب إلى ذهب (`gameCoinExchangeCoin`)
- **الموديول:** `vivalive-activity` | **AppId:** `v.acti.gameCoinExchangeCoin`
- **المعاملات:** `configId` (int): معرّف باقة الاستبدال.

#### 6. بدء طلب شحن رصيد وإصدار أمر دفع (`recharge`)
- **الموديول:** `vivalive-order` | **AppId:** `v.o.recharge`
- **المعاملات:** `goodsUniqueCode`, `payPrice`, `channel`, `payChannel`, `country`.

#### 7. تفعيل واستخدام المقتنيات والإطارات والمركبات (`startUseProperty`)
- **الموديول:** `vivalive-account` | **AppId:** `v.ac.startUseProperty`
- **المعاملات:** `propId`, `propType`, `category` (`1` إطار، `2` مركب دخول، `3` فقاعة شات).

---

### 2.6 خدمات التحقق وبصمة الوجه والـ KYC (`vivalive-vcm` - `ApiVCM`)
- **كلاس الواجهة في أندرويد:** `com.niko.net.ApiVCM`
- **الترويسة الإلزامية:** `@Headers({"module:vivalive-vcm", ...})`

#### 1. استخراج توكن فحص الوجه الحيوي (`sdkFaceIdToken`)
- **AppId:** `v.video.vcm.face.sdkFaceIdToken` | **Method:** `sdkFaceIdToken`
- **المعاملات:**
  - `livenessType` (str): نوع الفحص الحيوي (صامت أو تفاعلي مثل طرف العين أو الابتسامة).
  - `forcible` (bool): هل الفحص إجباري للمتابعة أم اختياري.
- **الاستجابة:** كائن `NikoSdkFaceIdToken` يتضمن رمز الجلسة لتشغيل Megvii / SenseTime Face SDK.

#### 2. إرسال وتوثيق فحص الوجه (`kycFaceAuth`)
- **AppId:** `v.vcm.kycFaceAuth` | **Method:** `kycFaceAuth`
- **المعاملات في جسم الطلب (`NikoFaceKycAuthAo`):**
  - صور الوجه المشفرة، نسبة المطابقة، وبيانات البصمة البيومترية.

#### 3. مراجعة وتدقيق كلمة المرور/الوجه (`pwdReview` / `review`)
- **AppId:** `v.video.vcm.face.review` | **Method:** `review`
- **المعاملات:** `eventType`, `sdkToken`, `sdkData`, `kycChannel`, `snapshotUrl`, `url`, `extendInfo`.

#### 4. فحص إصدار محرك الـ KYC المعتمد (`queryKycVersion`)
- **AppId:** `v.vcm.queryKycVersion` | **Method:** `queryKycVersion`
- **الاستجابة:** `NikoFaceKycVersion` (يدعم تحديد مكتبات MegLiveStill أو SenseTime).

#### 5. التحقق من صورة الملف الشخصي الرئيسية (`headImgVerify`)
- **AppId:** `v.vcm.headImgVerify` | **Method:** `headImgVerify`
- **الاستجابة:** كائن `NikoVerifyCountBean` يوضح ما إذا كانت الصورة الرمزية موثقة ومعتمدة.

#### 6. تسجيل صورة المذيع في السيرفر الحيوي (`registerVcmPic`)
- **AppId:** `v.video.vcm.vcmService.registerVcmPic` | **Method:** `registerVcmPic`
- **المعاملات في `NikoRegisterVcmPicAo`:** رابط الصورة المرفوعة بعد التأكد من مطابقتها لمعايير المنصة.

#### 7. فحص دولة الآيبي من جهة السيرفر (`getCountry`)
- **AppId:** `v.video.vcm.vcmService.getCountry` | **Method:** `getCountry`
- **المعاملات:** `ip` (str): الآيبي العام للعميل للتحقق من المنطقة الجغرافية ومطابقتها.

---

### 2.7 خدمات الرسائل والشات والتواصل (`vivalive-message` / RongCloud IM)

#### 1. استخراج توكن المحادثات الخاصة RongCloud (`addImUser`)
- **الموديول:** `vivalive-message`
- **AppId:** `v.video.message.MessageService.addImUser` | **Method:** `addImUser`
- **المعاملات:** `userId`, `nickName`, `headImg`.
- **الاستجابة:**
  ```json
  {
    "code": 200,
    "data": {
      "imToken": "rc_token_k910283019283019283...",
      "appKey": "8brlm7uf8yil3"
    }
  }
  ```

#### 2. جلب رسائل النظام الرسمية والإشعارات (`getOfficialList`)
- **الموديول:** `vivalive-message`
- **AppId:** `v.video.message.MessageService.getOfficialList` | **Method:** `getOfficialList`
- **المعاملات:** `lang`, `pageNo`, `pageSize`, `maxId`.

#### 3. إرسال رسالة في شات الغرفة الصوتية العامة (`sendMsg`)
- **الموديول:** `vivalive-voice-room` | **AppId:** `v.v.r.sendMsg`
- **المعاملات:**
  - `roomId` (str): رقم الغرفة.
  - `content` (str): نص JSON بالرسالة.
  - `contentType` (int): `0` نص، `1` إيموجي.

#### 4. إرسال ترحيب مدفوع لمستخدم (`sendGreetMessage`)
- **الموديول:** `vivalive-order` | **AppId:** `v.o.sendGreetMessage`
- **المعاملات:** `userId`, `targetAppId`, `targetUserId`, `payOverlimit`.

---

### 2.8 خدمات العلاقات والـ CP واللحظات (`vivalive-relation`)
- **كلاس الواجهة في أندرويد:** `com.niko.net.ApiRelation`

| اسم التابع (RPC Method) | الـ `appId` المصاحب | المعاملات | الوظيفة |
| :--- | :--- | :--- | :--- |
| `suitor` | `v.re.suitor` | `beSuitorAppId`, `beSuitorUserId`, `ringId` | إرسال طلب ارتباط (CP Proposal) مع خاتم |
| `agreeSuitor` | `v.re.agreeSuitor` | `suitorRecordId` | قبول طلب الارتباط وتفعيل علامة الـ CP |
| `refuseSuitor` | `v.re.refuseSuitor` | `suitorRecordId` | رفض طلب الارتباط |
| `divorce` | `v.re.divorce` | `beDivorceAppId`, `beDivorceUserId`, `divorceType` | طلب إنهاء الارتباط (الانفصال) |
| `queryCpInfo` | `v.re.queryCpInfo` | `appId`, `userId` | تفاصيل علاقة الـ CP، المستوى، والفضة المشتركة |
| `queryUserIntimacy` | `v.re.queryUserIntimacy` | `targetUid` | الاستعلام عن درجة الحميمية والتفاعل بين حسابين |
| `queryFollowUserMoment` | `v.re.queryFollowUserMoment` | `@Body QueryMomentAo` | استعراض منشورات ولحظات المتابَعين |
| `likeMoment` / `cancelLike` | `v.re.likeMoment` | `@Body NikoMomentActionAo` | الإعجاب بمنشور أو إلغاؤه |

---

## 3. بروتوكول السوكت اللحظي (Socket OpCodes & Room Broadcast Events)

---

### 3.1 بنية الحزمة الثنائية (Binary Protocol Layout & TEA Encryption)

يعتمد اتصال السوكت عبر المنظومة (`s.nikomeet.com:8888` أو `takaworlds.com:8888`) على بروتوكول ثنائي خاص مرمز بتشفير **TEA**:
- **بايت البداية الموحد:** `0xCC` (`204` عشرياً).
- **إصدار البروتوكول:** `0x01`.
- **طول الترويسة الثابتة:** `15` بايت.
- **طول الذيل:** `2` بايت (CRC16).
- **مفتاح تشفير TEA الصلب:** `"FB0E689B7A91AF66"`.

```
 0                   1                   2                   3
 0 1 2 3 4 5 6 7 8 9 0 1 2 3 4 5 6 7 8 9 0 1 2 3 4 5 6 7 8 9 0 1
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
| Start (0xCC)  | Version (0x01)|       Total Packet Length     |
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
|       Total Packet Length     |           OpCode              |
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
|        Reserved / Flags       |       Sequence Number         |
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
|                      Encrypted Payload                        |
|                  (TEA Encrypted JSON String)                  |
|                              ...                              |
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
|            CRC16 Tail         |
+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+-+
```

---

### 3.2 جدول أكواد العمليات الأساسية (Core Socket OpCodes)

المستخرج من `com.socket.cn.ConstantsKt`:

| كود العملية (OpCode) | القيمة بالنظام الست عشري | الاسم البرمجي | الاتجاه | الغرض الفني |
| :---: | :---: | :--- | :---: | :--- |
| **`1`** | `0x0001` | `HEADER_BIT_CODE_AUTH` | Client ➔ Server | طلب المصادقة وربط الجلسة بعد فتح الاتصال |
| **`32769`** | `0x8001` | `HEADER_BIT_CODE_AUTH_RESPONSE` | Server ➔ Client | تأكيد نجاح المصادقة واعتماد الاتصال |
| **`2`** | `0x0002` | `HEADER_BIT_CODE_PLUSE` | Client ➔ Server | نبض القلب الدوري (Pulse / Heartbeat كل 15-30 ثانية) |
| **`32770`** | `0x8002` | `HEADER_BIT_CODE_PLUSE_RESPONSE`| Server ➔ Client | الرد على نبض القلب وتأكيد استمرار الاتصال |
| **`5`** | `0x0005` | `HEADER_BIT_CODE_ORIENTATION` | Client ➔ Server | توجيه مسار الغرفة وإشعار الخادم بالانضمام لقناة |
| **`32773`** | `0x8005` | `HEADER_BIT_CODE_ORIENTATION_RESPONSE`| Server ➔ Client | تأكيد توجيه المسار |
| **`2457`** | `0x0999` | `HEADER_BIT_CODE_PUSH_FROM_SERVER` | Server ➔ Client | **أحداث البث اللحظي:** وصول رسائل وأحداث الغرف |
| **`35225`** | `0x8999` | `HEADER_BIT_CODE_PUSH_RESPONSE`| Client ➔ Server | تأكيد استلام العميل لحزمة البث (Ack) |

---

### 3.3 فهرس أحداث الغرف اللحظية الشامل (Complete Room Socket Events)

عند وصول حزمة بث لحظي بالـ OpCode `2457`، يتم فك تشفير جسم الرسالة واستخراج حقل `msgType` الداخلي.
الجدول التالي يوضح كافة الأكواد المكتشفة في `NikoSocketReceiver.java:588-750`:

| كود الحدث (`msgType`) | كلاس الاستقبال في Java | الأهمية والتأثير التشغيلي |
| :---: | :--- | :--- |
| **`2103`** | `InviteToSeatMsg` | **دعوة للصعود للمايك:** وصول دعوة مباشرة من المضيف لحساب البوت للصعود للمايك. |
| **`2201`** | `EnterRoomMsg` | **دخول الغرفة:** إشعار دخول مستخدم جديد وتحديث قائمة الحضور. |
| **`2301`** | `RoomOnlineUserChangeMsg` | **تحديث الحضور:** تحديث العداد الإجمالي للأشخاص المتواجدين بالغرفة. |
| **`2302`** | `RoomSeatMsgInfo` | **تحديث مقاعد المايك:** صعود أو نزول أو كتم أو قفل أي مقعد من المقاعد 1 إلى 8. |
| **`2304`** | `RoomLiveChatMessage` | **رسالة شات:** وصول رسالة نصية جديدة في شات الغرفة العام. |
| **`2307`** | `RoomGuideFlowMsg` | **تدفق ترحيبي:** رسائل التوجيه والإرشاد للمستخدمين الجدد. |
| **`2308`** | `SendGiftGuideMsg` | **تلميح هدايا:** تلميحات تشجيع الحضور على دعم المضيف بالهدايا. |
| **`2310`** | `RoomAnnouncementMsg` | **إعلان الغرفة:** قيام مالك الغرفة بتغيير الإعلان المثبت. |
| **`2311`** | `RoomUserIdentityChange` | **تغيير الصلاحيات:** ترقية مستخدم لمشرف (Admin) أو خفض رتبته. |
| **`2313`** | `RoomThemeMsg` | **ثيم الغرفة:** تغيير المظهر وخلفية الغرفة الصوتية. |
| **`2314`** | `RoomCalStateMessage` | **حالة النقاط:** بدء أو انتهاء جولة حاسبة نقاط الدعم. |
| **`2315`** | `RoomCalPointsMessage` | **تحديث النقاط:** زيادة نقاط المايكات وتصنيف الداعمين. |
| **`2321..2323`**| `RoomPkInfo` | **معلومات الـ PK:** تقدم جولة التحدي، عداد النقاط، والمؤقت الزمني. |
| **`2324`** | `RoomPkInviteMsg` | **دعوة PK:** استلام الغرفة دعوة لتحدي صوتي من غرفة أخرى. |
| **`2326`** | `RoomCleanMsg` | **تنظيف الشات:** أمر إداري بمسح كافة الرسائل السابقة في الغرفة. |
| **`2327`** | `RoomSeatModeMsg` | **وضع المايك:** التحويل بين الصعود الحر أو الصعود بموافقة المضيف. |
| **`2329`** | `RoomSeatApplyMsg` | **طلب مايك:** قيام مستخدم بالانضمام لقائمة انتظار المايك. |
| **`2338`** | `RoomPublicMsg` | **رسالة نظام عامة:** تنبيهات النظام وبث الإعلانات الرسمية بالغرفة. |
| **`2400`** | `SocketLiveSendGift` | **إرسال هدية:** بث الحدث لجميع الحضور مع نوع الهدية والكمية والمرسل والمستلم. |
| **`2415`** | `SocketRewardComboBean` | **مضاعفة الهدايا (Combo):** أثر الهدايا المتتالية والجوائز الكبرى. |
| **`3015024`**| `RoomPocketStartMsg` | **بدء العد التنازلي للحقيبة:** إشعار ببدء الثواني الأخيرة لفتح حقيبة الحظ. |
| **`3015025`**| `RoomPocketEndMsg` | **انتهاء الحقيبة:** نفاد كامل العملات أو انتهاء مهلة السحب. |
| **`3015027`**| `RoomPocketAddMsg` | **🔥 نزول حقيبة حظ جديدة:** الحدث الأهم لقناص البوتات! يحتوي على `redPacketId` ووقت الفتح. |
| **`3015028`**| `RoomPocketPublicMsg` | **إعلان نتائج الحقيبة:** بث قائمة الفائزين والمبالغ المكتسبة في الشات. |
| **`3015039`**| `RoomPocketRainResultMsg`| **نتائج مطر العملات:** ملخص الأرباح والعملات المحصودة من المطر. |
| **`103041000`**| `RoomPkInfo` (v2) | تحديثات إضافية لنظام المبارزات الموسعة. |
| **`103041011`**| `RoomPkStartMsg` | **صافرة بداية الـ PK:** بدء وقت المبارزة الفعلي بين الغرفتين. |
| **`103041035`**| `RoomFollowMsg` | **متابعة:** إشعار قيام أحد الحضور بمتابعة مضيف الغرفة. |

---

## 4. بوابة إدارة الوكالات المشتركة (`node-agency.takaglobals.com`)

تعتمد إدارة الوكالات والمشرفين (BD Managers / Guild Masters) في التطبيقات الثلاثة على بوابة مركزية موحدة تقدم واجهات REST API:
- **نطاق الـ Backend:** `https://node-agency.takaglobals.com`
- **نطاق الـ Frontend (SPA):** `https://agent.takaglobals.com/admin`
- **الترويسات القياسية:**
  ```http
  Content-Type: application/json; charset=utf-8
  Authorization: Bearer [agency_jwt_token]
  User-Agent: Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36
  ```

---

### 4.1 نقاط نهاية المصادقة وإدارة المشرفين

#### 1. تسجيل دخول مسؤولي الوكالات (`/api/v1/login/admin`)
- **الطريقة:** `POST`
- **جسم الطلب:**
  ```json
  {
    "username": "master_agency_01",
    "password": "sha256_or_plain_password",
    "captchaToken": ""
  }
  ```
- **الاستجابة:**
  ```json
  {
    "code": 200,
    "msg": "success",
    "data": {
      "token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
      "adminId": 1024,
      "role": "AGENCY_LEADER",
      "guildId": "G_9921"
    }
  }
  ```

#### 2. جلب قائمة المشرفين والإداريين (`/api/v1/admin/getAdministratorList`)
- **الطريقة:** `POST`
- **الغرض:** استعراض المسؤولين التابعين للوكالة وصلاحياتهم.

#### 3. الشجرة التنظيمية للوكالة والوكالات الفرعية (`/api/v1/admin/getOrganizationTree`)
- **الطريقة:** `POST`
- **الغرض:** عرض هيكلية الوكلاء والوكالات التابعة (Sub-Agencies).

#### 4. قائمة مدراء تطوير الأعمال المرتبطين (`/api/v1/admin/getAdminBindBdList`)
- **الطريقة:** `POST`
- **الغرض:** ربط الوكالة بمسؤول الـ BD الخاص بالمنصة للمتابعة المالية.

---

### 4.2 إدارة الوكالات والمذيعين والأداء

#### 1. طلبات الانضمام للوكالة قيد المراجعة (`/api/v1/guild/queryApplyListForManagement`)
- **الطريقة:** `POST`
- **المعاملات:** `pageNo`, `pageSize`, `status` (`0` معلق، `1` مقبول، `2` مرفوض).

#### 2. استعلام بيانات وأداء الوكالة الشامل (`/api/v1/bg/queryGuildDataList`)
- **الطريقة:** `POST`
- **الاستجابة:** إجمالي الإيرادات، ساعات البث، عدد المذيعين النشطين، ونسب العمولة.

#### 3. قائمة المذيعين التابعين للوكالة (`/api/v1/bg/queryAnchorList`)
- **الطريقة:** `POST`
- **المعاملات:** `guildId`, `pageNo`, `pageSize`, `searchUid`.

#### 4. ملخص أداء وإحصائيات المذيعين (`/api/v1/bg/queryAnchorSummaryData`)
- **الطريقة:** `POST`
- **الغرض:** متابعة الأيام المؤهلة، ساعات فتح المايك، والهدايا المستلمة لتحقيق التارجت.

---

### 4.3 السجلات والتدفقات المالية والمهام

#### 1. سجلات التدفقات المالية والعمولات (`/api/v1/bg/queryFlowRecordList`)
- **الطريقة:** `POST`
- **الغرض:** مراجعة تحويلات العملات، الأرباح اليومية، والمدفوعات الصادرة للوكيل.

#### 2. سجلات المهام وحوافز المذيعين (`/api/v1/bg/queryTaskRecordList`)
- **الطريقة:** `POST`
- **الغرض:** متابعة المهام المنجزة ومكافآت التميز الأسبوعية والشهرية.

#### 3. قائمة الأدوار والصلاحيات المتاحة (`/api/v1/system/queryRolesList`)
- **الطريقة:** `POST`

#### 4. قوائم شاشات لوحة التحكم المتاحة للمستخدم (`/api/v1/system/queryMenusList`)
- **الطريقة:** `POST`

---

### 4.4 استعلام خدمات Dubbo والنظام الداخلي

#### 1. فحص خدمات Dubbo المتاحة في البوابة (`/system/queryDubboServices`)
- **الطريقة:** `POST`
- **الغرض:** فحص سلامة الاتصال بين بوابة الوكالة وخوادم Dubbo RPC المركزية للمنظومة.

---

## 5. جدول المقارنة وحقول التمييز بين التطبيقات الثلاثة

| الخاصية / المعيار | Niko Party | Taka / Taka Party | Taka Lite |
| :--- | :--- | :--- | :--- |
| **اسم الحزمة (Package Name)** | `com.niko.party` | `com.taka.vhgyk` (سابقاً `com.taka.party`) | `com.takalite.kyhwk` |
| **معرّف المشروع (`appKey`)** | `12001401` | `310` (أو `304`) | `304` |
| **مفتاح تشفير المحتوى (`BODY_SECRET`)** | `58df15b922e44225` | `706b7f2032504637` | `706b7f2032504637` |
| **مفتاح ترويسة البودي (`BODY_KEY`)** | `62294dd9` | `ac69eb18` | `ac69eb18` |
| **المفتاح العام للتشفير (`PUBLIC_KEY`)** | `A9LAMhY/PHA9tcPC` | `A9LAMhY/PHA9tcPC` | `A9LAMhY/PHA9tcPC` |
| **مفتاح كلمة سر التوقيع (`SecretWord`)** | `vivalive` | `vivalive` | `vivalive` |
| **نوع الـ RPC المعتمد** | `dubbo` | `dubbo` | `dubbo` |
| **نطاقات الـ API الأساسية** | `api.nikomeet.com` / `api.nikoparty.com` | `takaworlds.com` / `takaglobals.com` | `takalite.com` / `takalite.me` |
| **سيرفرات السوكت (Port 8888)** | `s.nikomeet.com` / `s.nikoparty.com` | `takaworlds.com` / `s.takaworlds.com` | `takalite.com` / `takalite.me` |
| **مفتاح تشفير السوكت TEA** | `FB0E689B7A91AF66` | `FB0E689B7A91AF66` | `FB0E689B7A91AF66` |
| **مفتاح منصة RongCloud IM** | `8brlm7uf8yil3` | `8brlm7uf8yil3` | `8brlm7uf8yil3` |
| **الإنتاج العربي (Arab Pro AppId)** | `7c23cbdd-ed9c-4c57-903c-0c5ac87d6277` | مشترك مع بوابة Taka الموحدة | مشترك مع بوابة Taka الموحدة |
| **الإنتاج الهندي (India Pro AppId)** | `d11e50d1-a444-4d10-a215-e7e7bb25fda1` | مخصص عبر Firebase Remote Config | مخصص عبر Firebase Remote Config |
| **بوابة إدارة الوكالات المشتركة** | `node-agency.takaglobals.com` | `node-agency.takaglobals.com` | `node-agency.takaglobals.com` |

---

## 6. أمثلة برمجية متكاملة لاستدعاء الـ API ومحاكاة البث اللحظي

### 6.1 عميل بايثون موحد لاستدعاء أي دالة Dubbo RPC (Niko / Taka / Taka Lite)

```python
#!/usr/bin/env python3
"""
Unified Dubbo RPC Client for Niko Party, Taka, and Taka Lite.
Supports AES-128-ECB payload encryption and dynamic header signing.
"""

from __future__ import annotations
import time
import json
import hashlib
import base64
from typing import Any, Dict, Optional
import requests
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad

class UnifiedEcosystemClient:
    def __init__(self, target_app: str = "niko"):
        self.target_app = target_app.lower()
        if self.target_app == "niko":
            self.base_url = "https://api.nikomeet.com/"
            self.app_key = "12001401"
            self.body_secret = "58df15b922e44225"
            self.package_name = "com.niko.party"
            self.app_id = "7c23cbdd-ed9c-4c57-903c-0c5ac87d6277"
        elif self.target_app in ("taka", "takalite"):
            self.base_url = "https://takaworlds.com/" if self.target_app == "taka" else "https://takalite.com/"
            self.app_key = "310" if self.target_app == "taka" else "304"
            self.body_secret = "706b7f2032504637"
            self.package_name = "com.taka.vhgyk" if self.target_app == "taka" else "com.takalite.kyhwk"
            self.app_id = "7c23cbdd-ed9c-4c57-903c-0c5ac87d6277"
        else:
            raise ValueError(f"Unknown app: {target_app}")
            
        self.public_key = "A9LAMhY/PHA9tcPC"
        self.secret_word = "vivalive"
        self.session = requests.Session()

    def _encrypt_body(self, payload_dict: Dict[str, Any]) -> str:
        raw_json = json.dumps(payload_dict, separators=(',', ':'))
        cipher = AES.new(self.body_secret.encode("utf-8"), AES.MODE_ECB)
        padded = pad(raw_json.encode("utf-8"), AES.block_size, style="pkcs7")
        return base64.b64encode(cipher.encrypt(padded)).decode("utf-8")

    def _decrypt_body(self, encrypted_b64: str) -> Dict[str, Any]:
        cipher = AES.new(self.body_secret.encode("utf-8"), AES.MODE_ECB)
        decrypted = cipher.decrypt(base64.b64decode(encrypted_b64))
        raw_json = unpad(decrypted, AES.block_size, style="pkcs7").decode("utf-8")
        return json.loads(raw_json)

    def _compute_sign(self, body_str: str, method: str, module: str, timestamp_str: str) -> str:
        # Sign = MD5("content" + body + "method" + method + "module" + module + "rpcType" + "dubbo" + "timestamp" + timestamp + secretWord)
        sign_plain = f"content{body_str}method{method}module{module}rpcTypedubbotimestamp{timestamp_str}{self.secret_word}"
        return hashlib.md5(sign_plain.encode("utf-8")).hexdigest().upper()

    def call_rpc(
        self,
        module: str,
        app_id_header: str,
        method: str,
        business_params: Dict[str, Any],
        user_id: str = "",
        token: str = "",
        device_id: str = "android_dev_a89bc213456f"
    ) -> Dict[str, Any]:
        timestamp_ms = str(int(time.time() * 1000))
        
        # Build three-part payload
        payload = {
            "baseParams": {
                "appId": self.app_id,
                "packageAppId": "",
                "appKey": self.app_key,
                "lang": "ar",
                "device": device_id,
                "debug": "false",
                "openVpn": "false",
                "phoneState": "0",
                "sysLanguage": "ar",
                "sysCountryCode": "SA",
                "simCountryCode": "sa",
                "ispCountryCode": "sa",
                "gps_adid": "",
                "lat": "",
                "lng": ""
            },
            "userAuth": {
                "appId": self.app_id,
                "device": device_id,
                "userId": user_id,
                "token": token
            },
            "business": {
                "productId": self.app_key,
                "appKey": self.app_key,
                "deviceId": device_id,
                "device": device_id,
                "lang": "ar",
                "appId": self.app_id,
                "userId": user_id,
                "uid": int(user_id) if user_id.isdigit() else 0,
                "__service": module,
                "__method": app_id_header,
                **business_params
            }
        }
        
        encrypted_body = self._encrypt_body(payload)
        sign = self._compute_sign(encrypted_body, method, module, timestamp_ms)
        
        headers = {
            "Host": self.base_url.replace("https://", "").replace("/", ""),
            "Content-Type": "text/plain; charset=UTF-8",
            "Accept-Language": "ar-SA,ar;q=0.9",
            "User-Agent": "okhttp/3.14.9",
            "appKey": self.app_key,
            "publicKey": self.public_key,
            "rpcType": "dubbo",
            "module": module,
            "appId": app_id_header,
            "method": method,
            "token": token,
            "time": timestamp_ms,
            "timestamp": timestamp_ms,
            "sign": sign,
            "version": "2.0.14",
            "channel": "google",
            "Connection": "keep-alive"
        }
        
        response = self.session.post(self.base_url, headers=headers, data=encrypted_body, timeout=10)
        
        if response.status_code != 200:
            raise ConnectionError(f"HTTP Error {response.status_code}: {response.text}")
            
        try:
            # Responses are either plaintext JSON or AES encrypted
            return response.json()
        except Exception:
            return self._decrypt_body(response.text)

# مثال الاستخدام العملي
if __name__ == "__main__":
    client = UnifiedEcosystemClient("niko")
    # استعلام عن رصيد الحساب
    # res = client.call_rpc(
    #     module="vivalive-account",
    #     app_id_header="v.ac.queryUserAllCurrencyBalances",
    #     method="queryUserAllCurrencyBalances",
    #     business_params={},
    #     user_id="100234512",
    #     token="tok_test_sample"
    # )
    print("Unified Dubbo RPC Client Initialized Successfully.")
```

---

### 6.2 محاكي فك تشفير حزم السوكت الثنائية (TEA Socket Unpacker)

```python
#!/usr/bin/env python3
"""
TEA-based Binary Packet Dissector for Niko/Taka Socket Engine.
Start Byte: 0xCC (204), Protocol: 0x01, Fixed Key: FB0E689B7A91AF66
"""

import struct
from typing import Tuple, Dict, Any
import json

TEA_KEY = b"FB0E689B7A91AF66"  # 16-bytes TEA Key

def tea_decrypt_block(v0: int, v1: int, key: bytes) -> Tuple[int, int]:
    k = struct.unpack(">4I", key)
    delta = 0x9E3779B9
    total = (delta * 32) & 0xFFFFFFFF
    for _ in range(32):
        v1 = (v1 - (((v0 << 4 ^ v0 >> 5) + v0) ^ (total + k[(total >> 11) & 3]))) & 0xFFFFFFFF
        total = (total - delta) & 0xFFFFFFFF
        v0 = (v0 - (((v1 << 4 ^ v1 >> 5) + v1) ^ (total + k[total & 3]))) & 0xFFFFFFFF
    return v0, v1

def decrypt_tea(data: bytes, key: bytes) -> bytes:
    out = bytearray()
    for i in range(0, len(data), 8):
        block = data[i:i+8]
        if len(block) < 8:
            out.extend(block)
            break
        v0, v1 = struct.unpack(">2I", block)
        d0, d1 = tea_decrypt_block(v0, v1, key)
        out.extend(struct.pack(">2I", d0, d1))
    return bytes(out)

def parse_socket_packet(raw_packet: bytes) -> Dict[str, Any]:
    if len(raw_packet) < 17:
        raise ValueError("Packet too short to contain header and tail")
        
    start_byte, version, total_length, opcode = struct.unpack(">BBIH", raw_packet[:8])
    if start_byte != 0xCC:
        raise ValueError(f"Invalid magic start byte: {hex(start_byte)}")
        
    encrypted_body = raw_packet[15:-2]
    crc16_tail = raw_packet[-2:]
    
    decrypted_body = decrypt_tea(encrypted_body, TEA_KEY)
    
    # Trim null bytes / padding
    clean_body = decrypted_body.rstrip(b'\x00').decode("utf-8", errors="ignore")
    
    try:
        body_json = json.loads(clean_body)
    except Exception:
        body_json = {"raw": clean_body}
        
    return {
        "opcode": opcode,
        "version": version,
        "total_length": total_length,
        "payload": body_json
    }
```

---

## 7. الخاتمة وإرشادات الصيانة والتطوير

1. **الالتزام بالثوابت ومفتاح الجلسة:**
   عند بناء البوتات أو أدوات الإدارة، تأكد من استخدام `BODY_SECRET` المطابق لكل تطبيق:
   - `58df15b922e44225` لـ **Niko Party**.
   - `706b7f2032504637` لـ **Taka** و **Taka Lite**.
2. **الاستماع اللحظي الفوري:**
   للحصول على أعلى أداء ممكن في صيد حقائب الحظ والتحكم في المايكات، يُنصح بالاعتماد المباشر على السوكت الثنائي (`Port 8888`) واعتراض الحدثين:
   - `3015027` (نزول حقيبة حظ جديدة).
   - `2302` (تحديث حالة المقاعد).
3. **أمان الحسابات وتجنب الحظر:**
   - الحفاظ على ربط بصمة الجهاز الثابتة لكل حساب (`Device Binding`).
   - الالتزام بنظام البروكسي الثابت (Sticky IP) وعدم تدوير عناوين الـ IP لنفس الحساب.
   - عدم استدعاء الدوال الحساسة بمعدل غير بشري لتفادي كشف السيرفر.
