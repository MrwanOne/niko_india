# ملاحظات الهندسة العكسية لتطبيق Niko Party (com.niko.party v2.0.14)

المصدر: `/mnt/disk1TB/ni_project/apk/base_patched.apk` + `split_arm64.apk`
الأداة: `apktool 2.7.0` (فك التشفير إلى smali)
مسار المخرج: `/home/assem/com.niko.party/niko_patched/`

> ⚠️ هذا토ثيق داخلي لاستخدام فريق التطوير فقط. لا يُشارك خارج الفريق.

---

## 1. ثوابت التطبيق (AppGlobalInfo)

| الثابت | القيمة | المصدر |
|--------|-------|-------|
| `PACKAGE_NAME` | `com.niko.party` | `AppGlobalInfo.smali:23` |
| `PACKAGE_VERSION` | `2.0.14` | `AppGlobalInfo.smali:25` |
| `APP_KEY` | `12001401` | `AppGlobalInfo.smali:15` |
| `BODY_KEY` (secretKey) | `62294dd9` | `AppGlobalInfo.smali:17` |
| `BODY_SECRET` (AES body key) | `58df15b922e44225` | `AppGlobalInfo.smali:19` |
| `PUBLIC_KEY` (AES public key / sign key) | `A9LAMhY/PHA9tcPC` | `AppGlobalInfo.smali:27` |
| `RTC_TYPE` | `dubbo` | `AppGlobalInfo.smali:29` |
| `API_VERSION` | `1` | `AppGlobalInfo.smali:13` |
| `HEADER_APP_KEY` (production) | `vivalive` | `getHEADER_APP_KEY()` |
| `HEADER_APP_KEY` (QA) | `vivalive-qa` | `getHEADER_APP_KEY()` |

### عناوين الخوادم
| البيئة | HTTP Base URL | Socket URL |
|--------|--------------|------------|
| الإنتاج العالمي / عربي | `https://api.nikomeet.com/` | `s.nikomeet.com` |
| الهند | `https://api.nikoparty.com/` | `s.nikoparty.com` |
| QA | `https://api-qa.girlsmm.com/` | `s-qa.girlsmm.com` |

### معرّفات التطبيقات والمفاتيح السرية (App ID Pairs)
| region | appId (first) | appSecretKey (second) |
|--------|--------------|----------------------|
| AR QA | `692611d1-b0b9-4b96-868d-46c1637913ea` | `lP6Uk8HGY6K05Fkeuh0Hxc0lsQdF9X1yYKvL6wpySAqE7fmipRGNkMuM05nKFHp1` |
| AR Pro | `7c23cbdd-ed9c-4c57-903c-0c5ac87d6277` | `xv3sl51k8qopeC3IuhaD990via37XU17hH3fXo1Va7wibV9X4VX4E1dv9x6234Ad` |
| IN QA | `9ee5f908-d396-4a4b-a9a1-5f24d684601f` | `wWdYy9fY5LfSA6bI9Dt35DRvTaQkkKo4EL7OfnbGgFoEVi1Lh91wgkgI9AO4My5x` |
| IN Pro | `d11e50d1-a444-4d10-a215-e7e7bb25fda1` | `S5o0L7oaBIMXhcA8P21A3cL6tLd4vOl57acL3bpA1rm0j5H0hvtSNuj1uF9BtNEW` |

### Product ID
- عالمي / عربي: `304`
- الهند: `310`

---

## 2. بروتوكول السوكت الثنائي (ConstantsKt)

| الثابت | القيمة | الوصف |
|--------|-------|-------|
| `HEADER_BIT_START` | `0xCC` | بايت بداية الحزمة |
| `HEADER_BIT_VERSION` | `0x01` | إصدار البروتوكول |
| `HEADER_LENGTH` | `15` (0x0f) | طول الترويسة |
| `TAIL_LENGTH` | `2` (0x02) | طول ذيل الحزمة (CRC16) |
| `TEA_KEY` | `FB0E689B7A91AF66` | مفتاح تشفير TEA للحمولات |

### أكواد العمليات (OpCodes)
| الكود | الاسم | الوصف |
|-------|-------|-------|
| `1` (0x1) | `HEADER_BIT_CODE_AUTH` | طلب المصادقة |
| `32769` (0x8001) | `HEADER_BIT_CODE_AUTH_RESPONSE` | رد المصادقة |
| `2` (0x2) | `HEADER_BIT_CODE_PLUSE` | نبض القلب |
| `32770` (0x8002) | `HEADER_BIT_CODE_PLUSE_RESPONSE` | رد نبض القلب |
| `2457` (0x999) | `HEADER_BIT_CODE_PUSH_FROM_SERVER` | أحداث البث من السيرفر |
| `35225` (0x8999) | `HEADER_BIT_CODE_PUSH_RESPONSE` | تأكيد استلام البث |

### تخطيط حزمة السوكت (Binary Layout)
```
┌──────────────┬──────────────┬──────────────┬──────────────┬──────────────────┬──────────────┐
│ Start Byte   │ Version      │ Total Length │ OpCode       │ Encrypted Body   │ CRC16 Tail   │
│ 1 byte (0xCC)│ 1 byte (0x01)│ 4 bytes (int)│ 2 bytes (int)│ (Length-17 bytes)│ 2 bytes      │
└──────────────┴──────────────┴──────────────┴──────────────┴──────────────────┴──────────────┘
```

---

## 3. تشفير AES (AesUtils)

| الخاصية | القيمة |
|--------|-------|
| الخوارزمية | `AES` |
| الوضعية | `AES/ECB/PKCS5Padding` |
| طريقة التشفير | `encryptByAES(publicKey, plaintext)` → Base64 |
| طريقة فك التشفير | `decryptByAES(publicKey, base64Cipher)` → plaintext |
| المفتاح المستخدم | `PUBLIC_KEY` = `A9LAMhY/PHA9tcPC` (تشفير جسم الطلب والاستجابة) |
| مفتاح جسم الطلب المنفصل | `BODY_SECRET` = `58df15b922e44225` |

---

## 4. توقيع الطلبات (Sign Algorithm) — NikoRequestInterceptor

### دالة `getSign(content, method, module, timestamp)`

تُبني سلسلة التوقيع بالترتيب التالي:

```
stringBuilder =
  "content" + content +
  "method" + method +
  "module" + module +
  AES_encrypt(PUBLIC_KEY, module) +
  "rpcType" + "dubbo" +
  "timestamp" + timestamp +
  HEADER_APP_KEY ("vivalive")

sign = MD5(stringBuilder.toString()).toUpperCase(Locale.ROOT)
```

### ترويسات طلب HTTP (كل طلب Dubbo RPC)

| الترويسة | القيمة |
|--------|-------|
| `appKey` | `vivalive` (من `getHEADER_APP_KEY()`) |
| `rpcType` | `dubbo` |
| `timestamp` | `System.currentTimeMillis()` كسلسلة نصية |
| `appVersion` | `1` |
| `publicKey` | `A9LAMhY/PHA9tcPC` |
| `secretKey` | `62294dd9` (`BODY_KEY`) |
| `sign` | MD5 كما ورد أعلاه (أحرف كبيرة) |
| `Content-Type` | `application/json` |

### هيكل جسم الطلب (Three-Part Payload) قبل التشفير بـ AES(BODY_SECRET)

```json
{
  "baseParams": {
    "appId": "<من AppGlobalInfo>",
    "packageAppId": "",
    "appKey": "12001401",
    "lang": "ar",
    "device": "<deviceId>",
    "debug": "false",
    "openVpn": "false",
    "phoneState": "0",
    "sysLanguage": "ar",
    "sysCountryCode": "SA",
    "simCountryCode": "sa",
    "ispCountryCode": "sa",
    "gps_adid": "<aaId>",
    "lat": "",
    "lng": ""
  },
  "userAuth": {
    "appId": "<من AppGlobalInfo>",
    "device": "<deviceId>",
    "userId": "<userId>",
    "token": "<token>"
  },
  "business": {
    "productId": "304",
    "appKey": "12001401",
    "deviceId": "<deviceId>",
    "device": "<deviceId>",
    "lang": "ar",
    "appId": "<من AppGlobalInfo>",
    "userId": "<userId>",
    "uid": <uid>,
    "__service": "vivalive-voice-room",
    "__method": "v.v.r.enterRoom",
    ...معاملات الطريقة الخاصة بالخدمة
  }
}
```

### تدفق التشفير لكل طلب
1. بناء كائن JSON بثلاثة أجزاء (`baseParams`, `business`, `userAuth`)
2. تشفير الجسم كاملاً بـ `AES_encrypt(BODY_SECRET, jsonString)` → Base64
3. إرسال في جسم الطلب كـ Raw String مع الترويسات أعلاه
4. فك تشفير الاستجابة بـ `AES_decrypt(PUBLIC_KEY, responseBase64)`

---

## 5. خدمات Dubbo RPC المكتشفة (من ApiRoom, ApiActivity, ApiOrder, ApiAccount, ApiUser)

### خدمة الغرف الصوتية (`vivalive-voice-room`)
| الطريقة | appId | الغرض |
|--------|-------|-------|
| `enterRoom` | `v.v.r.enterRoom` | دخول الغرفة |
| `leaveRoom` | `v.v.r.leaveRoom` | مغادرة الغرفة |
| `queryRoomInfo` | `v.v.r.queryRoomInfo` | معلومات الغرفة |
| `queryRoomSeatInfoList` | `v.v.r.queryRoomSeatInfoList` | قائمة المقاعد (1-8) |
| `updateSeatInfo` | `v.v.r.updateSeatInfo` | صعود/نزول المايك (2001/2002) |
| `notifyFollowUserEnterRoom` | `v.v.r.notifyFollowUserEnterRoom` | إشعار دخول متابع |
| `searchRoom` | `v.v.r.searchRoom` | بحث عن غرفة |
| `queryPopularRoomInfoList` | `v.v.r.queryPopularRoomInfoList` | الغرف الشائعة |
| `liveParty` | `v.v.r.liveParty` | إنشاء غرفة |
| `applyOnSeat` | `v.v.r.applyOnSeat` | طلب الصعود للمايك |
| `sendMsg` | `v.v.r.sendMsg` | رسالة شات غرفة |
| `queryRoomMemberList` | `v.v.r.queryRoomMemberList` | أعضاء الغرفة |

### خدمة حقائب الحظ وأمطار العملات (`vivalive-activity`)
| الطريقة | appId | الغرض |
|--------|-------|-------|
| `receiveRoomRedPacket` | `v.acti.receiveRoomRedPacket` | اقتناص مظروف |
| `submitRoomRedPacketRainData` | `v.acti.submitRoomRedPacketRainData` | إرسال بيانات نقر مطر العملات |
| `queryUserRedPacketRainReceiveResult` | `v.acti.queryUserRedPacketRainReceiveResult` | نتيجة مطر العملات |
| `queryOngoingRoomRedPacket` | `v.acti.queryOngoingRoomRedPacket` | الحقائب النشطة |
| `createRoomRedPacket` | `v.acti.createRoomRedPacket` | إنشاء مظروف |
| `createRoomRedPacketRain` | `v.acti.createRoomRedPacketRain` | إنشاء مطر عملات |
| `queryReceiveRecordByRedPacketId` | `v.acti.queryReceiveRecordByRedPacketId` | سجل مستلمي مظروف |
| `queryUserReceiveRecord` | `v.acti.queryUserReceiveRecord` | سجل مظاريف الحساب |
| `checkIn` | `v.acti.checkIn` | تسجيل دخول يومي |

### خدمة الطلبات والهدايا (`vivalive-order`)
| الطريقة | appId | الغرض |
|--------|-------|-------|
| `sendGiftVc` | `v.o.sendGiftVc` | إرسال هدية |
| `queryGiftWall` | `v.o.queryGiftWall` | حائط الهدايا |
| `buyPropVc` | `v.o.buyPropVc` | شراء أداة |
| `sendGreetMessage` | `v.o.sendGreetMessage` | تحية مدفوعة |
| `batchSendGreetMessages` | `v.o.batchSendGreetMessages` | تحية جماعية |
| `recharge` | `v.o.recharge` | شحن رصيد |

### خدمة الحسابات (`vivalive-account`)
| الطريقة | appId | الغرض |
|--------|-------|-------|
| `queryUserAllCurrencyBalances` | `v.ac.queryUserAllCurrencyBalances` | جميع الأرصدة |
| `walletInfo` | `v.a.walletInfo` | تفاصيل المحفظة |

### خدمة المصادقة (`user`)
| الطريقة | appId | الغرض |
|--------|-------|-------|
| `thirdAuth` | `v.u.thirdAuth` | تسجيل دخول Google/Facebook |
| `refreshToken` | `v.u.refreshToken` | تجديد التوكن |
| `sendMessage` | `v.u.sendMessage` | إرسال OTP |
| `bindingPhone` | `v.u.bindingPhone` | ربط الهاتف |
| `queryUserAccountInfo` | `v.u.queryUserAccountInfo` | بيانات الحساب الكامل |

---

## 6. توصيات للتطبيق في بايثون (niko_clean)

### ملفات الهدف للتعديل
| الاكتشاف | الملف المستهدف | الإجراء |
|---------|--------------|--------|
| ثوابت السوكت (TEA_KEY، OpCodes) | `src/infrastructure/socket/packet_codec.py` | التأكد من تطابق الثوابت مع APK |
| عناوين الخوادم ومفاتيح التشفير | `config/settings.yaml` (`crypto.*`, `api.*`) | المزامنة مع القيم المستخرجة |
| خوارزمية `sign` | `src/infrastructure/client/base_client.py` (`AsyncNikoClient.call`) | تنفيذ `getSign` في بايثون |
| تشفير/فك تشفير AES | `src/infrastructure/client/crypto.py` | عزل في `asyncio.to_thread` (P2-2) |
| ترويسات HTTP | `src/infrastructure/client/tls_session.py` | إضافة الترويسات dynamically |
| خدمات Dubbo الجديدة | `src/infrastructure/client/base_client.py` | إضافة Métodos لـ rain, seats, gifts |
| أكواد الأحداث (msgType) | `src/infrastructure/socket/event_dispatcher.py` | تسجيل معالجات جديدة للحقائب والمطر |

### التنفيذ المقترح لـ `sign` في بايثون
```python
import hashlib
from Crypto.Cipher import AES
from Crypto.Util.Padding import pad
import base64

def compute_sign(content: str, method: str, module: str, timestamp: str, public_key: str, header_app_key: str) -> str:
    aes_encrypted_module = aes_encrypt_ecb(public_key, module)  # AES/ECB/PKCS5 with public_key
    sign_string = (
        f"content{content}"
        f"method{method}"
        f"module{module}"
        f"{aes_encrypted_module}"
        f"rpcTypedubbo"
        f"timestamp{timestamp}"
        f"{header_app_key}"
    )
    return hashlib.md5(sign_string.encode("utf-8")).hexdigest().upper()
```

---

## 7. الخطوات التالية (M2+)

1. نقل الثوابت المستخرجة إلى `config/settings.yaml`
2. تنفيذ خوارزمية `sign` في `AsyncNikoClient`
3. إضافة معالجات أحداث السوكت الجديدة في `event_dispatcher.py`
4. إعادة بناء لوحة التحكم بـ FastAPI + WebSocket
