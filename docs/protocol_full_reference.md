# 🔌 المرجع الشامل لبروتوكول شبكة Niko Party وخدمات Dubbo RPC
## Niko Party Complete Protocol, Payload Specification & RPC Reference

> **الموقع:** `niko_clean/docs/protocol_full_reference.md`  
> **الإصدار:** 2.0  
> **حالة الفحص:** مؤكد ومفحوص ميدانياً ومطابق لملفات `smali` وشفرة جافا المترجمة.

---

## 📌 الفهرس
1. [نظرة عامة وعناوين الخوادم (Network Hostnames)](#1-نظرة-عامة-وعناوين-الخوادم)
2. [هندسة التشفير والتوقيع الرقمي (Cryptography & Signing)](#2-هندسة-التشفير-والتوقيع-الرقمي)
3. [ترويسات الطلب الرسمية (HTTP Request Headers)](#3-ترويسات-الطلب-الرسمية)
4. [هيكل حزمة البيانات الثلاثية (Three-Part Payload Structure)](#4-هيكل-حزمة-البيانات-الثلاثية)
5. [فهرس خدمات Dubbo RPC ونقاط النهاية](#5-فهرس-خدمات-dubbo-rpc-ونقاط-النهاية)
   * [5.1 خدمة الغرف الصوتية (`vivalive-voice-room`)](#51-خدمة-الغرف-الصوتية-vivalive-voice-room)
   * [5.2 خدمة الطلبات والهدايا والأرصدة (`vivalive-order`)](#52-خدمة-الطلبات-والهدايا-والأرصدة-vivalive-order)
   * [5.3 خدمة حقائب الحظ (`vivalive-red-packet`)](#53-خدمة-حقائب-الحظ-vivalive-red-packet)
   * [5.4 خدمة أمطار الكوينز والألعاب (`vivalive-game-packet`)](#54-خدمة-أمطار-الكوينز-والألعاب-vivalive-game-packet)
   * [5.5 خدمة المستخدمين والمصادقة (`vivalive-user`)](#55-خدمة-المستخدمين-والمصادقة-vivalive-user)
   * [5.6 خدمة الشات والمراسلة اللحظية (`vivalive-chat`)](#56-خدمة-الشات-والمراسلة-اللحظية-vivalive-chat)
6. [دليل أكواد الاستجابة والأخطاء (Error Codes Reference)](#6-دليل-أكواد-الاستجابة-والأخطاء)

---

## 1. نظرة عامة وعناوين الخوادم

يتواصل تطبيق **Niko Party** مع مجموعة محددة من النطاقات الرسمية لتنفيذ كافة العمليات عبر **HTTPS POST** (باستثناء اتصالات الـ Socket التي تستخدم WSS):

| النطاق / Hostname | الاستخدام والبيئة | البروتوكول |
|---|---|---|
| `api.nikomeet.com` | خادم الإنتاج الأساسي (النسخة الدولية والشرق الأوسط AR) | HTTPS POST |
| `api.nikoparty.com` | خادم النسخة الهندية والآسيوية (IN Region) | HTTPS POST |
| `s.nikomeet.com` | خادم الـ Socket اللحظي لأحداث الغرف والشات | WSS / Socket.IO |
| `takaworlds.com` | مسارات فرعية لخدمات التحقق والمصادقة البديلة | HTTPS POST |
| `node-agency.takaglobals.com` | خادم إدارة الوكالات والمشرفين (Agency API) | HTTPS POST/GET |

جميع طلبات الـ RPC في تطبيق Niko ترسل دائماً إلى مسار الجذر `/` (Root Path):
```
POST https://api.nikomeet.com/
```
ويتم تحديد الوظيفة المستهدفة عبر حقول الـ `business` المشفرة داخل الـ Payload.

---

## 2. هندسة التشفير والتوقيع الرقمي

### 2.1 تشفير جسم الطلب (AES-128-ECB)
يتم تشفير جسم الطلب بالكامل باستخدام خوارزمية **AES** في وضعية **ECB** مع حشو **PKCS7** (أو PKCS5Padding في جافا):
* **المفتاح السري:** `BODY_SECRET = "58df15b922e44225"` (16 بايت).
* **الإدخال:** كائن JSON مرمز بـ UTF-8 يحتوي على الأقسام الثلاثة (`baseParams`, `business`, `userAuth`).
* **الإخراج:** نص Base64 مشفر يُرسل في جسم الطلب كـ Raw String.

```python
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad, unpad
import base64

def aes_encrypt(key_str: str, plaintext: str) -> str:
    key = key_str.encode("utf-8")
    cipher = AES.new(key, AES.MODE_ECB)
    data = plaintext.encode("utf-8")
    padded = pad(data, AES.block_size, style="pkcs7")
    return base64.b64encode(cipher.encrypt(padded)).decode("utf-8")

def aes_decrypt(key_str: str, ciphertext_b64: str) -> str:
    key = key_str.encode("utf-8")
    cipher = AES.new(key, AES.MODE_ECB)
    encrypted_bytes = base64.b64decode(ciphertext_b64)
    decrypted_padded = cipher.decrypt(encrypted_bytes)
    return unpad(decrypted_padded, AES.block_size, style="pkcs7").decode("utf-8")
```

---

### 2.2 التوقيع الرقمي للرابط (`sign`)
عند إرسال طلبات مصادقة حساسة (تسجيل الدخول، إرسال SMS، ربط الهاتف)، يتطلب السيرفر تمرير `sign` كـ Query Parameter في الرابط:
* **الصيغة:**
  ```python
  sign = md5(f"{packageAppId}{appSecretKey}".encode("utf-8")).hexdigest().upper()
  ```
* **المفاتيح المستخرجة من الكود:**
  - `AR_APP_SECRET = "xv3sl51k8qopeC3IuhaD990via37XU17hH3fXo1Va7wibV9X4VX4E1dv9x6234Ad"`
  - `IN_APP_SECRET = "S5o0L7oaBIMXhcA8P21A3cL6tLd4vOl57acL3bpA1rm0j5H0hvtSNuj1uF9BtNEW"`

---

## 3. ترويسات الطلب الرسمية (HTTP Request Headers)

تتطلب خوادم Niko وجود الترويسات الرسمية المطابقة لتطبيق أندرويد:

```http
POST / HTTP/1.1
Host: api.nikomeet.com
Content-Type: text/plain; charset=UTF-8
Accept-Language: ar-SA,ar;q=0.9
User-Agent: okhttp/3.14.9
appKey: 12001401
publicKey: A9LAMhY/PHA9tcPC
token: [user_token_here_if_authenticated]
time: 1731558234123
version: 1.1.2
channel: google
Connection: keep-alive
```

---

## 4. هيكل حزمة البيانات الثلاثية (Three-Part Payload)

قبل التشفير، يتكون كل طلب من كائن JSON ذي 3 مفاتيح رئيسية:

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

---

## 5. فهرس خدمات Dubbo RPC ونقاط النهاية

### 5.1 خدمة الغرف الصوتية (`vivalive-voice-room`)

#### 1. دخول الغرفة (`v.v.r.enterRoom`)
* **الوظيفة:** تسجيل انضمام الحساب للغرفة الصوتية.
* **المعلمات:**
  - `cname` (str): معرّف القناة، بالصيغة `{roomId}_1` (مثل `36997013_1`).
  - `password` (str): كلمة مرور الغرفة (فارغة إن كانت عامة).
* **الاستجابة:** كائن يحتوي على `roomId`, `channelName`, `userId`, `anchorUserId`, `rtcToken`.

#### 2. الخروج من الغرفة (`v.v.r.leaveRoom`)
* **الوظيفة:** مغادرة الغرفة رسمياً وإلغاء اتصال الـ RTC.
* **المعلمات:** `cname` (str): `{roomId}_1`.

#### 3. الاستعلام عن معلومات الغرفة (`v.v.r.queryRoomInfo`)
* **المعلمات:** `roomId` (str).
* **الاستجابة:** `title`, `roomName`, `cover`, `onlineNumber`, `announcement`, `hasRedPacket`, `pwdLevelLimit`.

#### 4. جلب مقاعد الغرفة والمايكات (`v.v.r.queryRoomSeatInfoList`)
* **المعلمات:** `roomId` (str).
* **الاستجابة:** قائمة كائنات المقاعد (1 إلى 8 أو 12):
  - `orderNo` (int): رقم المقعد (1-8).
  - `status` (int): الحالة (`0` = شاغر فارغ، `1` = مشغول بمستخدم، `2` = مقفل برقم سري أو إداري).
  - `userId` (str): معرّف الجالس على المايك.
  - `userName` / `nickname` (str): الاسم.
  - `avatarUrl` (str): الصورة الرمزية.
  - `mute` (int): هل المايك مكتوم (`1`) أم مفتوح (`0`).

#### 5. التحكم بالمقعد والمايك (`v.v.r.updateSeatInfo`)
* **المعلمات:**
  - `eventType` (int): نوع العملية:
    - `2001`: صعود المايك (Take Mic).
    - `2002`: النزول من المايك (Leave Mic).
    - `2003`: كتم/إلغاء كتم المايك (Mute/Unmute).
  - `orderNo` (int): رقم المقعد.
  - `roomId` (str): رقم الغرفة.
  - `targetAppId` (str): `7c23cbdd-...`
  - `targetUserId` (str): معرّف المستخدم.

#### 6. إشعار المضيف بدخول المستخدم (`v.v.r.notifyFollowUserEnterRoom`)
* **الوظيفة:** إشعار الغرفة والمضيف بظهور المستخدم في الغرفة (دون إرسال رسالة شات).
* **المعلمات:** `roomId` (str), `followAppId` (str), `followUserId` (str).

#### 7. إرسال رسالة في شات الغرفة (`v.v.r.sendMsg`)
* **المعلمات:**
  - `roomId` (str): رقم الغرفة.
  - `msg` (str): نص JSON يحتوي على بيانات المرسل `{"headImg": "...", "nickName": "...", "userId": "...", "msgType": 1}`.
  - `contentType` (int): نوع المحتوى (0 = نص عادي).

---

### 5.2 خدمة الطلبات والهدايا والأرصدة (`vivalive-order`)

#### 1. إرسال هدية في الغرفة (`v.o.sendGiftVc`)
* **المعلمات:**
  - `goodsId` (str/int): معرّف الهدية (مثل `"1"` للوردة).
  - `goodsNum` (int/str): الكمية (1, 5, 10, 66, 99, 520).
  - `price` (int/str): سعر الهدية الواحدة بالذهب.
  - `sendType` (int): نوع الإرسال:
    - `0`: الكل في الغرفة (All in Room).
    - `1`: جميع الجالسين على المايك (All on Mic).
    - `2`: مستخدم مفرد محدد (Single Target).
    - `3`: مقاعد محددة (Selected Seats UIDs).
  - `targetUserId` (str): معرّف المستلم (عند sendType=2).
  - `receiveUids` (list): قائمة UIDs المستهدفة (عند sendType=3).
  - `roomId` (str): رقم الغرفة الحالية.
  - `genderFlag` (int): جنس المرسل.

#### 2. الاستعلام عن رصيد الحساب (`v.o.queryBalance` / `queryCoinNum`)
* **المعلمات:** `userId` (str).
* **الاستجابة:**
  ```json
  {
    "coinNum": 15400,
    "beanNum": 230,
    "gameCoinNum": 50000
  }
  ```

---

### 5.3 خدمة حقائب الحظ (`vivalive-red-packet`)

#### 1. سحب واقتناص حقيبة الحظ (`v.r.p.grabRedPacket`)
* **المعلمات:** `redPacketId` (str), `roomId` (str), `userId` (str).
* **الاستجابة:** كمية الذهب المكتسبة (`coinCount`).

#### 2. تفاصيل حقيبة الحظ (`v.r.p.queryRedPacketDetail`)
* **المعلمات:** `redPacketId` (str).
* **الاستجابة:** إجمالي العملات، عدد القطع المتبقية، ووقت انتهاء العد التنازلي.

---

### 5.4 خدمة أمطار الكوينز والألعاب (`vivalive-game-packet`)

#### 1. اقتناص مطر الكوينز (`v.g.p.grabRainPacket`)
* **المعلمات:** `packetId` (str), `roomId` (str), `userId` (str).

#### 2. الاستعلام عن نتيجة المطر (`v.g.p.queryRainResult`)
* **المعلمات:** `packetId` (str), `userId` (str).

---

### 5.5 خدمة المستخدمين والمصادقة (`vivalive-user`)

#### 1. تسجيل الدخول كزائر / سريع (`v.u.thirdAuth` أو `quickLogin`)
* **المعلمات:** `authType`, `appId`, `device`.

#### 2. إرسال رمز التحقق SMS (`v.u.sendMessageCode`)
* **المعلمات:** `phone` (str), `zone` (str), `type` (int).

#### 3. تسجيل الدخول برقم الهاتف والـ OTP (`v.u.loginByPhone`)
* **المعلمات:** `phone` (str), `zone` (str), `code` (str).

#### 4. متابعة / إلغاء متابعة مستخدم (`v.u.follow` / `v.u.unfollow`)
* **المعلمات:** `targetAppId` (str), `targetUserId` (str).

---

## 6. دليل أكواد الاستجابة والأخطاء (Error Codes Reference)

| كود الاستجابة | المعنى الدقيق | كيفية التعامل معه في البوتات |
|---|---|---|
| `200` | عملية ناجحة تماماً (Success) | استكمال المسار وتحديث الكاش |
| `4001` | الجلسة منتهية أو التوكن غير صالح (Session Expired) | تحويل الحساب لحالة Invalid وتجديد التوكن |
| `3001001` / `3002131` | الهدية غير متوفرة أو معرف غير صالح (Invalid Gift) | إعادة تحميل كتالوج الهدايا |
| `3002134` | الرصيد غير كافٍ (Insufficient Coins) | استبعاد الحساب من دورة الهدايا الحالية |
| `3002201` | تم سحب الحقيبة مسبقاً (Already Claimed) | إيقاف تكرار الطلب لتجنب كشف البوت |
| `3002202` | انتهت صلاحية الحقيبة أو نفد الوقت (Expired) | إلغاء مؤقت الحقيبة |
| `3002203` | نفدت الجوائز واكتملت الحقيبة (Finished / Empty) | وضع علامة اكتمال على الحقيبة |
| `30170004` | فشل التحقق من التوقيع (Abnormal Signature) | يظهر عند محاولة تزييف مدفوعات Google Play |
