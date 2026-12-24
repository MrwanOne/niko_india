# 🔌 توثيق البروتوكول المستخدم (Niko Party API)

## نظرة عامة

يتواصل مشروع Niko Smart Coordinator مع خوادم تطبيق **Niko Party** عبر بروتوكول **HTTPS POST**. جميع الطلبات تُرسل إلى نقطة نهاية واحدة:

```
https://api.nikomeet.com/     (النسخة العالمية)
https://api.nikoparty.com/    (النسخة الهندية)
```

## بنية الطلب (Request Structure)

يُبنى كل طلب باستخدام دالة `_build_payload` في `niko_client.py:219` وتتكون من ثلاثة أجزاء مدمجة في كائن JSON واحد:

```json
{
  "baseParams": { ... },
  "business":   { ... },
  "userAuth":   { ... }
}
```

### baseParams (المعلمات الأساسية)

تحتوي على معلومات الجهاز والتطبيق:

| الحقل | القيمة | الوصف |
|-------|--------|-------|
| `appId` | `7c23cbdd-...` | معرف التطبيق (AR_APP_ID_PRO) |
| `packageAppId` | `""` | معرف الحزمة (فارغ عادة) |
| `appKey` | `12001401` | مفتاح التطبيق الثابت |
| `lang` | `"ar"` | لغة الجهاز |
| `device` | `"dev_bot1_..."` | معرف الجهاز الفريد |
| `debug` | `"false"` | وضع التصحيح |
| `openVpn` | `"false"` | حالة VPN |
| `phoneState` | `"0"` | حالة الهاتف |
| `sysLanguage` | `"ar"` | لغة النظام |
| `sysCountryCode` | `"SA"` | رمز الدولة في النظام |
| `simCountryCode` | `"sa"` | رمز الدولة في الشريحة |
| `ispCountryCode` | `"sa"` | رمز الدولة لمزود الخدمة |
| `gps_adid` | `""` | معرف الإعلانات (فارغ) |
| `lat`, `lng` | `""` | إحداثيات GPS (فارغة) |

### userAuth (بيانات المصادقة)

| الحقل | المصدر | الوصف |
|-------|--------|-------|
| `appId` | الحساب | معرف التطبيق |
| `device` | الحساب | معرف الجهاز |
| `userId` | الحساب | معرف المستخدم |
| `token` | الحساب | رمز المصادقة (Token) |

### business (بيانات العملية)

تحتوي على `productId`, `appKey`, `deviceId`, `device`, `lang`, `appId`, `userId`, `uid` بالإضافة إلى المعلمات الخاصة بكل عملية (مثل `roomId`, `redPacketId`, إلخ).

## التشفير (Encryption)

### AES-128-ECB مع PKCS7 Padding

يُEncrypt جسم الطلب (payload) باستخدام **AES-128-ECB** بمفتاح سري:

- المفتاح: `BODY_SECRET = "58df15b922e44225"`
- الخوارزمية: AES-128-ECB
- الحشو: PKCS7 (PKCS5Padding)

```python
encrypted_body = _aes_encrypt(BODY_SECRET, payload_str)
```

### فك تشفير الاستجابة

تُفك تشفير استجابة الخادم باستخدام نفس المفتاح:

```python
decrypted = _aes_decrypt(BODY_SECRET, raw_text)
```

## التوقيع الرقمي (Signature)

يُحسب توقيع MD5 لكل طلب لمنع التلاعب. دالة `_sign` في `niko_client.py:101`:

```
content{encrypted_body}method{encrypted_method}module{encrypted_module}rpcType{dubbo}timestamp{timestamp}vivalive
```

حيث:
- `encrypted_body` = جسم الطلب المشفر (Base64)
- `encrypted_method` = طريقة API مشفرة بـ AES بمفتاح `PUBLIC_KEY`
- `encrypted_module` = اسم الوحدة (module) مشفر بـ AES بمفتاح `PUBLIC_KEY`
- `rpcType` = `"dubbo"` (ثابت)
- `timestamp` = الطابع الزمني بالمللي ثانية
- `vivalive` = `HEADER_APP_KEY` (ثابت)

النتيجة تُحول إلى HEX بالأحرف الكبيرة.

## رؤوس HTTP (Headers)

يُرسل كل طلب بالرؤوس التالية:

| الرأس | القيمة |
|-------|--------|
| `Content-Type` | `application/json; charset=UTF-8` |
| `appKey` | `vivalive` |
| `rpcType` | `dubbo` |
| `timestamp` | الطابع الزمني (ms) |
| `appVersion` | `1` |
| `publicKey` | `A9LAMhY/PHA9tcPC` |
| `module` | AES(PUBLIC_KEY, module_name) |
| `method` | AES(PUBLIC_KEY, method_name) |
| `appId` | AES(PUBLIC_KEY, app_id) |
| `secretKey` | `62294dd9` |
| `sign` | MD5 signature (كبير) |
| `User-Agent` | `okhttp/4.12.0` |

## هيكل الاستجابة (Response)

بعد فك التشفير، تُحلل الاستجابة كـ JSON وتُغلف في كائن `NikoResponse`:

| الحقل | النوع | الوصف |
|-------|-------|-------|
| `code` | int | رمز الاستجابة (200 = نجاح) |
| `success` | bool | هل نجحت العملية؟ |
| `message` | str | رسالة من الخادم |
| `data` | Any | بيانات الاستجابة الأساسية |
| `items` | list | قائمة العناصر (للاستعلامات القائمة) |
| `total` | int | العدد الإجمالي |

## نقاط نهاية API الرئيسية

| العملية | module | appId | method | الوصف |
|---------|--------|-------|--------|-------|
| دخول غرفة | `vivalive-voice-room` | `v.v.r.enterRoom` | `enterRoom` | دخول الغرفة الصوتية |
| الخروج من غرفة | `vivalive-voice-room` | `v.v.r.leaveRoom` | `leaveRoom` | الخروج من الغرفة |
| معلومات غرفة | `vivalive-voice-room` | `v.v.r.queryRoomInfo` | `queryRoomInfo` | جلب معلومات الغرفة |
| الغرف الشائعة | `vivalive-voice-room` | `v.v.r.queryPopularRoomInfoList` | `queryPopularRoomInfoList` | قائمة الغرف الشائعة |
| الغرف الاستكشافية | `vivalive-voice-room` | `v.v.r.queryExploreRoomInfoList` | `queryExploreRoomInfoList` | قائمة الغرف الاستكشافية |
| إرسال رسالة | `vivalive-voice-room` | `v.v.r.sendMsg` | `sendMsg` | إرسال رسالة في الشات العام |
| استعلام الحقائب | `vivalive-activity` | `v.acti.queryOngoingRoomRedPacket` | `queryOngoingRoomRedPacket` | جلب الحقائب النشطة في الغرفة |
| استلام حقيبة | `vivalive-activity` | `v.acti.receiveRoomRedPacket` | `receiveRoomRedPacket` | فتح واستلام حقيبة |
| إرسال نتيجة مطر | `vivalive-activity` | `v.acti.submitRoomRedPacketRainData` | `submitRoomRedPacketRainData` | إرسال نقرات المطر |
| نتيجة المطر | `vivalive-activity` | `v.acti.queryUserRedPacketRainReceiveResult` | `queryUserRedPacketRainReceiveResult` | جلب نتيجة المطر |
| متابعة مضيف | `vivalive-anchor` | `v.a.followAnchor` | `followAnchor` | متابعة صاحب الحقيبة |
| إلغاء متابعة | `vivalive-anchor` | `v.a.unFollowAnchor` | `unFollowAnchor` | إلغاء متابعة |
| رصيد الحساب | `vivalive-account` | `v.ac.queryUserAllCurrencyBalances` | `queryUserAllCurrencyBalances` | جلب الأرصدة |
| refreshGold | `vivalive-user` | `v.u.refreshUserGold` | `refreshUserGold` | تحديث رصيد الذهب |
| معلومات الحساب | `user` | `v.u.queryUserAccountInfo` | `queryUserAccountInfo` | معلومات الحساب المفصلة |
| البحث عن مستخدم | `vivalive-voice-room` / `vivalive-anchor` / `user` | ... | ... | البحث عبر displayId |
| فتح محادثة | `vivalive-order` | `v.o.unlockChatLimit` | `unlockChatLimit` | فتح قيد المحادثة |
| إرسال تحية | `vivalive-order` | `v.o.sendGreetMessage` | `sendGreetMessage` | إرسال تحية/رسالة خاصة |
| إرسال هدية | `vivalive-order` | `v.o.sendGiftVc` | `sendGiftVc` | إرسال هدية لمستخدم |
| كتالوج الهدايا | `goods` | `v.g.queryTabGoods` | `queryTabGoods` | قائمة الهدايا المتاحة |
| سجل الحقائب | `vivalive-activity` | `v.acti.queryUserReceiveRecord` | `queryUserReceiveRecord` | سجل الحقائب المستلمة |

## أنواع الحقائب (Condition Types)

| النوع | الرمز | الوصف |
|-------|-------|-------|
| عام | `0` | حقيبة عادية تُستلم مباشرة |
| متابعة | `1` | تتطلب متابعة صاحب الحقيبة قبل الاستلام |
| رسالة | `2` | تتطلب إرسال رسالة في الشات قبل الاستلام |
| مطر | `-1` | حقيبة مطر (Rain) تُستلم بالنقرات السريعة |

## آلية منع الكشف (Anti-Bot / Stealth)

1. **تأخير بشري موزع (Human Staggering):** كل بوت ينتظر وقتاً مختلفاً قبل الإرسال باستخدام توزيع غاوسي (Gaussian) لمنع الاندفاع المتزامن.
2. **مداورة الكتائب (Squad Rotation):** للحقائب الصغيرة يُستخدم عدد أقل من البوتات عشوائياً.
3. **صمت ذكي:** عند اكتشاف أن الحقيبة نفدت أو السيرفر قطع الاتصال، يتوقف جميع البوتات فوراً لتجنب إرسال طلبات مشبوهة.
4. **ذاكرة الغرف المغلقة:** تُحفظ الغرف التي أغلق فيها الشات لتجنب تكرار الطلبات الفاشلة.
5. **ذاكرة المتابعات:** تُحفظ المتابعات لكل بوت لتجنب إعادة متابعة نفس المستخدم.

## ملفات الجلسة والتخزين الدائم

| الملف | المحتوى |
|-------|---------|
| `accounts.json` | بيانات 모든 الحسابات (credentials, profiles, devices, sessions) |
| `sessions/<bot>.json` | ملف جلسة فردي لكل بوت (يُستخدم عند التسجيل) |
| `closed_chat_rooms.json` | قائمة الغرف التي أغلق فيها الشات (دائماً) |
| `followed_anchors.json` | ذاكرة المتابعات لكل بوت لمنع التكرار |

## مثال على تدفق الطلب

1. بناء `payload_str` ك JSON يحتوي على baseParams + business + userAuth.
2. تشفير `payload_str` باستخدام AES-128-ECB بمفتاح `BODY_SECRET`.
3. حساب التوقيع MD5 باستخدام دالة `_sign`.
4. بناء رؤوس HTTP مع تشفير module, method, appId باستخدام `PUBLIC_KEY`.
5. إرسال طلب POST إلى `https://api.nikomeet.com/` بالجسم المشفر والرؤوس.
6. استقبال الاستجابة المشفرة، فك تشفيرها باستخدام `BODY_SECRET`.
7. تحليل JSON وإرجاع `NikoResponse`.
