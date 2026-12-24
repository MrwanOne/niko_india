# 📱 توثيق niko_client.py — مكتبة العملاء الموحدة

## نظرة عامة

`niko_client.py` هي المكتبة الأساسية والمرجع الوحيد للاتصال بخوادم Niko Party لجميع سكربتات المشروع. توفر طبقة موحدة لإدارة الحسابات، بناء الطلبات المشفرة، التوقيع، وتنفيذ جميع عمليات API.

## الفئات الرئيسية

### NikoClient

تمثل حساباً واحداً في تطبيق Niko Party وتوفر جميع عمليات API الضرورية.

#### الإنشاء

```python
from niko_client import NikoClient, load_accounts

# تحميل جميع الحسابات الممكّنة
accounts = load_accounts()

# تحميل بوت واحد بالاسم
acc = load_accounts("bot1")

# تحميل بوتات محددة
accs = load_accounts("bot1", "bot2")
```

#### خصائص الحساب

| الخاصية | النوع | الوصف |
|---------|-------|-------|
| `name` | str | اسم البوت (مثل "bot1") |
| `user_id` | str | معرف المستخدم |
| `uid` | int | معرف المستخدم الرقمي |
| `token` | str | رمز المصادقة |
| `app_id` | str | معرف التطبيق |
| `nickname` | str | الاسم المستعار |
| `head_img` | str | رابط صورة الملف الشخصي |
| `level` | int | مستوى الحساب |
| `current_room_id` | Optional[str] | الغرفة الحالية التي يتواجد فيها البوت |

#### التحقق من الجاهزية

```python
if acc.is_ready():
    # الحساب مكتمل البيانات وجاهز للاستخدام
    pass
```

## دوال الغرف (Voice Room Services)

### enter_room(room_id, password="")

يدخل البوت إلى غرفة صوتية.

```python
res = acc.enter_room("12345")
if res.ok():
    print("تم الدخول بنجاح")
```

### leave_room(room_id=None)

يخرج البوت من الغرفة الحالية أو غرفة محددة.

### query_room_info(room_id)

يجلب معلومات غرفة محددة.

### query_popular_rooms(page_no=1, page_size=20)

يجلب قائمة الغرف الشائعة (Popular).

### query_explore_rooms(page_no=1, page_size=20)

يجلب قائمة الغرف الاستكشافية (Explore).

### query_new_rooms(page_no=1, page_size=20)

يجلب قائمة الغرف الجديدة.

### send_room_message(room_id, content, content_type=1)

يرسل رسالة في الشات العام للغرفة.

## دوال الحقائب (Red Packet / Lucky Bag Services)

### query_ongoing_packets(room_id)

يستعلم عن الحقائب النشطة وقائمة الانتظار في الغرفة. يعيد:
- `redPacket`: الحقيبة النشطة حالياً
- `redPacketPool`: قائمة الحقائب في الانتظار
- `redPacketRain`: حقيبة المطر إن وجدت

### receive_packet(red_packet_id, is_message_packet=False)

يفتح ويستلم حقيبة محظوظة. إذا كانت تتطلب رسالة (`conditionType=2`) يتم تمرير `extraUserInfo` تلقائياً.

### submit_rain(room_id, red_packet_id, clicks=55)

يرسل نتيجة حقيبة المطر (عدد النقرات الصحيحة).

### query_rain_result(room_id, red_packet_id)

يجلب نتيجة استلام حقيبة المطر.

### query_packet_record(page_no=1, page_size=10)

يجلب سجل الحقائب المستلمة للحساب.

### query_packet_config()

يجلب إعدادات الحقائب للغرفة.

## دوال المتابعة (Follow / Unfollow Services)

### follow_anchor(anchor_app_id, anchor_user_id)

يتابع مستخدم (مضيف غرفة). يُستخدم لاستيفاء شرط `conditionType=1` قبل استلام الحقيبة.

### unfollow_anchor(anchor_app_id, anchor_user_id)

يلغي متابعة مستخدم.

### follow_user(target_app_id, target_user_id)

يتابع مستخدم أو مذيع (واجهة بديلة).

### unfollow_user(target_app_id, target_user_id)

يلغي متابعة مستخدم (واجهة بديلة).

### get_user_home(target_app_id, target_user_id)

يجلب البروفايل وحالة المتابعة والعلاقة مع مستخدم.

### check_is_friend(target_uid)

يتحقق مما إذا كان المستخدم صديقاً متبادلاً.

## دوال المستخدم والمحفظة (User & Wallet Services)

### get_balance()

يجلب جميع أرصدة الحساب (ذهب، فاصوليا، عملات ألعاب).

### refresh_gold()

يحدث رصيد العملة (الذهب).

### query_account_info()

يجلب معلومات الحساب المفصلة (رقم الهاتف، الإيميل، كلمة المرور).

## دوال الدردشة والهدايا (Chat & Gifts Services)

### search_user(display_id)

يبحث عن المستخدم برقم حسابه (Display ID / UID) عبر عدة وسائل.

### unlock_chat(target_user_id, target_app_id)

يفتح قيد المحادثة مع مستخدم.

### set_custom_greet(content)

يسجل نص الرسالة كرسالة تحية للحساب.

### send_chat_message(target_user_id, content, ...)

يرسل رسالة دردشة خاصة إلى مستخدم آخر.

### send_greet(target_user_id, target_app_id, pay_overlimit=False)

يرمي التحية ويرسل mensagem للمستخدم (Say Hi).

### query_gifts(lang="ar", tabs="1,4,5,6")

يجلب قائمة الهدايا والكتالوج المتاح.

### send_gift(target_user_id, goods_id, goods_num=1, price=10, ...)

يرسل هدية إلى مستخدم.

## الأدوات المساعدة (Helpers)

### _extra_user_info()

يعيد بيانات بروفايل المستخدم المرفقة مع طلبات الحقائب:
- `senderRole`, `userId`, `userName`, `avater`, `senderAppId`, `senderUserId`, `uid`, `identification`, `charmLevel`, `userGrade`

### summary()

يعيد ملخصاً نصياً لحالة البوت:
```
[bot1] ✅ جاهز | UID=12345 | UserID=abcd... | Nickname=Bot1 | Room=67890
```

### build_stagger_delays(n_bots, mode="claim")

يبني قائمة تأخيرات محسوبة مسبقاً لكل البوتات بشكل آمن وطبيعي.

## تحميل الحسابات (load_accounts)

```python
load_accounts()                              # قائمة بجميع الحسابات الممكّنة
load_accounts("bot1")                        # NikoClient واحد
load_accounts("bot1", "bot2")                # قائمة من اثنين
load_accounts(only_enabled=False)            # كل الحسابات بمن فيهم المعطلة
```

يقرأ من `accounts.json` ويدمج بيانات الجلسة من `sessions/<bot>.json`.

## حفظ الجلسات (save_account_session)

```python
save_account_session("bot1", room_id="12345", notes=" dernier 입室")
```

يحدث بيانات الجلسة في `accounts.json` بأمان ضد تعارض الخيوط (Atomic Write).

## طبقة الاستجابة (NikoResponse)

غلاف موحد لاستجابة الخادم:

| الخاصية | الوصف |
|---------|-------|
| `ok()` | تعيد `True` إذا كانت الاستجابة ناجحة (code=200) |
| `code` | رمز الاستجابة من الخادم |
| `success` | هل نجحت العملية؟ |
| `message` | رسالة الخادم |
| `data` | بيانات الاستجابة |
| `items` | قائمة العناصر |
| `total` | العدد الإجمالي |
| `to_dict()` | إرجاع الاستجابة الأصلية كـ dict |

## مثال استخدام كامل

```python
from niko_client import load_accounts

accounts = load_accounts("bot1", "bot2")

# جلب أرصدة جميع الحسابات
for acc in accounts:
    bal = acc.get_balance()
    if bal.ok():
        print(f"{acc.name}: {bal.data.get('coinNum', 0)} عملة")

# دخول غرفة وسحب حقيبة
acc = accounts[0]
acc.enter_room("room_123")
packets = acc.query_ongoing_packets("room_123")
if packets.ok() and packets.data.get("redPacket"):
    pkt = packets.data["redPacket"]
    res = acc.receive_packet(pkt["redPacketId"])
    print(f"استلمت: {res.data.get('amount', 0)} عملة")
```

## واجهة سطر الأوامر (CLI)

```bash
python3 niko_client.py --init          # إنشاء accounts.json نموذجي
python3 niko_client.py --list          # عرض جميع الحسابات
python3 niko_client.py --balance       # فحص أرصدة جميع الحسابات
python3 niko_client.py --test bot1     # اختبار حساب معين
```

## اعتمادات المكتبة

| المكتبة | الغرض |
|---------|-------|
| `requests` | إرسال طلبات HTTP |
| `cryptography` | تشفير/Fك تشفير AES |
| `hashlib` | حساب توقيع MD5 |
| `base64` | ترميز/فك ترميز Base64 |
| `threading` | قفل لحماية ملف accounts.json |
