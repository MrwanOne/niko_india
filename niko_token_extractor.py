#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
╔════════════════════════════════════════════════════════════════════════╗
║   Niko Party — Universal Token & Session Extractor (ADB Multi-Phone)  ║
║   سكربت استخراج التوكن والجلسة التلقائي من أي هاتف متصل عبر ADB       ║
╠════════════════════════════════════════════════════════════════════════╣
║  الميزات المدعومة:                                                      ║
║  1. دعم أي هاتف متصل (Xiaomi, Samsung, Huawei, Oppo, Vivo, إلخ).      ║
║  2. اكتشاف وتحديد الجهاز تلقائياً أو اختيار جهاز معين عند تعدد الهواتف. ║
║  3. استخراج فوري عبر MMKV (أقل من ثانية) للتطبيقات Debuggable.         ║
║  4. استخراج عبر الروت (Root / su) إن كان الهاتف مروتاً.                ║
║  5. قناص السجلات الحي (Logcat Sniffer) لاعتراض توكن السوكيت فورياً.   ║
║  6. التحقق الحي من التوكن عبر سيرفر Niko API وجلب بيانات البروفايل.    ║
║  7. حفظ الجلسة دون تدمير الحسابات السابقة في accounts.json تلقائياً.   ║
╠════════════════════════════════════════════════════════════════════════╣
║  طريقة الاستخدام:                                                      ║
║    python3 niko_token_extractor.py                                     ║
║    python3 niko_token_extractor.py --name bot2                         ║
║    python3 niko_token_extractor.py --serial <SERIAL> --name bot3       ║
║    python3 niko_token_extractor.py --launch                            ║
╚════════════════════════════════════════════════════════════════════════╝
"""

import sys
import os
import re
import json
import time
import shutil
import argparse
import subprocess
from datetime import datetime, timezone
from typing import Optional, Dict, Any, List, Tuple

_HERE = os.path.dirname(os.path.abspath(__file__))
_PARENT = os.path.dirname(_HERE)

# إضافة المسار الحالي والمسار الأب للبحث عن niko_client
for p in [_HERE, _PARENT]:
    if p not in sys.path:
        sys.path.insert(0, p)

# استيراد دوال العميل والتشفير
try:
    from niko_client import (
        API_BASE_URL,
        AR_APP_ID_PRO,
        PUBLIC_KEY,
        NikoResponse,
        NikoClient
    )
except ImportError:
    API_BASE_URL = "https://api.nikomeet.com/"
    AR_APP_ID_PRO = "7c23cbdd-ed9c-4c57-903c-0c5ac87d6277"
    PUBLIC_KEY = "A9LAMhY/PHA9tcPC"
    NikoClient = None

# مسار الملفات (معزول تماماً داخل هذا المجلد)
TARGET_DIRS = [_HERE]


# ─── أدوات التلوين للطرفية ──────────────────────────────────────────────────
class Colors:
    GREEN   = "\033[92m"
    YELLOW  = "\033[93m"
    RED     = "\033[91m"
    BLUE    = "\033[94m"
    CYAN    = "\033[96m"
    BOLD    = "\033[1m"
    RESET   = "\033[0m"


def print_banner():
    banner = f"""
{Colors.CYAN}{Colors.BOLD}╔════════════════════════════════════════════════════════════════════════╗
║             Niko Party — Universal Phone Token Extractor              ║
║         مستخرج التوكن وحفظ الجلسات الشامل لأي هاتف أندرويد متصل         ║
╚════════════════════════════════════════════════════════════════════════╝{Colors.RESET}
"""
    print(banner)


# ─── دوال التواصل عبر ADB ───────────────────────────────────────────────────
def check_adb_installed() -> bool:
    """التحقق من توفر أداة adb في مسار النظام"""
    return shutil.which("adb") is not None


def run_adb_cmd(args: List[str], timeout: int = 15) -> Tuple[int, str, str]:
    """تنفيذ أمر adb وإعادة كود الخروج والمخرجات"""
    cmd = ["adb"] + args
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=timeout
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except subprocess.TimeoutExpired:
        return -1, "", "Timeout expired"
    except Exception as e:
        return -1, "", str(e)


def get_connected_devices() -> List[Dict[str, str]]:
    """استرجاع قائمة كافة الأجهزة المتصلة عبر ADB مع تفاصيلها"""
    code, stdout, _ = run_adb_cmd(["devices", "-l"])
    if code != 0:
        return []

    devices = []
    lines = stdout.splitlines()
    for line in lines[1:]:
        line = line.strip()
        if not line:
            continue
        parts = line.split()
        serial = parts[0]
        state = parts[1] if len(parts) > 1 else "unknown"

        info = {"serial": serial, "state": state, "raw": line}
        for item in parts[2:]:
            if ":" in item:
                k, v = item.split(":", 1)
                info[k] = v
        devices.append(info)
    return devices


def select_device(preferred_serial: Optional[str] = None) -> Optional[Dict[str, str]]:
    """اختيار الجهاز المستهدف تلقائياً أو بناءً على المعرّف المحدد"""
    devices = get_connected_devices()
    if not devices:
        print(f"{Colors.RED}❌ لم يتم العثور على أي هاتف متصل عبر ADB!{Colors.RESET}")
        print("\n📋 تعليمات توصيل الهاتف:")
        print("  1. صل الهاتف بالكمبيوتر عبر كابل USB.")
        print("  2. فعّل خيارات المطور (Developer Options) في هاتفك.")
        print("  3. فعّل 'تصحيح أخطاء USB' (USB Debugging).")
        print("  4. اضغط على 'السماح دائماً' (Always Allow) في نافذة الإذن التي تظهر على الشاشة.")
        return None

    # إذا تم تحديد معرّف معين
    if preferred_serial:
        for d in devices:
            if d["serial"] == preferred_serial:
                return d
        print(f"{Colors.RED}❌ الجهاز ذو الرقم [{preferred_serial}] غير موجود ضمن الأجهزة المتصلة!{Colors.RESET}")
        return None

    # تصفية الأجهزة الجاهزة (device)
    ready_devices = [d for d in devices if d.get("state") == "device"]
    if not ready_devices:
        unauth = [d for d in devices if d.get("state") == "unauthorized"]
        if unauth:
            print(f"{Colors.YELLOW}⚠️ تنبيه: الجهاز متصل لكنه بانتظار الموافقة على تصحيح USB!{Colors.RESET}")
            print(f"👉 انظر إلى شاشة الهاتف [{unauth[0]['serial']}] واضغط على 'السماح' (Allow).")
        else:
            print(f"{Colors.RED}❌ الأجهزة المتصلة ليست في وضع الاستعداد (حالتها: {devices[0].get('state')}).{Colors.RESET}")
        return None

    if len(ready_devices) == 1:
        return ready_devices[0]

    # عند وجود أكثر من جهاز، عرض قائمة للاختيار
    print(f"\n{Colors.CYAN}📱 تم العثور على أكثر من جهاز متصل:{Colors.RESET}")
    for idx, d in enumerate(ready_devices):
        model = d.get("model", d.get("product", "Android Device"))
        print(f"  [{idx + 1}] {model} (الرقم التسلسلي: {d['serial']})")

    # افتراضياً اختيار الأول إن كان في سياق أوتوماتيكي
    print(f"{Colors.GREEN}👉 جاري استخدام الجهاز الأول تلقائياً: [{ready_devices[0]['serial']}]{Colors.RESET}")
    return ready_devices[0]


def get_device_info(serial: str) -> Dict[str, Any]:
    """استخراج المعرفات الأساسية ومعلومات البيئة من الهاتف المستهدف"""
    # 1. Android ID
    _, android_id, _ = run_adb_cmd(["-s", serial, "shell", "settings", "get", "secure", "android_id"])
    android_id = android_id.strip() if android_id else ""

    # 2. الموديل والشركة والنظام
    _, model, _ = run_adb_cmd(["-s", serial, "shell", "getprop", "ro.product.model"])
    _, brand, _ = run_adb_cmd(["-s", serial, "shell", "getprop", "ro.product.brand"])
    _, version, _ = run_adb_cmd(["-s", serial, "shell", "getprop", "ro.build.version.release"])
    _, abi, _ = run_adb_cmd(["-s", serial, "shell", "getprop", "ro.product.cpu.abi"])

    # 3. إعدادات اللغة والدولة
    _, locale, _ = run_adb_cmd(["-s", serial, "shell", "getprop", "persist.sys.locale"])
    if not locale:
        _, locale, _ = run_adb_cmd(["-s", serial, "shell", "getprop", "ro.product.locale"])

    lang = "ar"
    country = "YE"
    if locale and ("-" in locale or "_" in locale):
        delim = "-" if "-" in locale else "_"
        parts = locale.split(delim)
        lang = parts[0].lower()
        country = parts[1].upper() if len(parts) > 1 else country

    return {
        "device_id": android_id or "556ddedcaeeed169",
        "model": f"{brand} {model}".strip() if (brand or model) else "Android Device",
        "android_version": version or "13",
        "cpu_abi": abi or "arm64-v8a",
        "lang": lang,
        "country": country
    }


def launch_app_on_phone(serial: str) -> bool:
    """تشغيل تطبيق Niko Party على الهاتف لتحفيز إرسال التوكن"""
    print(f"{Colors.BLUE}⚡ جاري تحفيز فتح تطبيق Niko Party على الهاتف...{Colors.RESET}")
    code, _, _ = run_adb_cmd([
        "-s", serial, "shell", "monkey", "-p", "com.niko.party",
        "-c", "android.intent.category.LAUNCHER", "1"
    ])
    return code == 0


# ─── استراتيجيات استخراج التوكن ──────────────────────────────────────────────

def parse_user_json(raw_json_str: str) -> Optional[Dict[str, Any]]:
    """تحليل كائن JSON واستخراج بيانات التوكن والحساب"""
    try:
        data = json.loads(raw_json_str)
        token = data.get("token")
        user_info = data.get("userInfo", {}) or {}
        user_id = user_info.get("userId") or data.get("userId")
        app_id = user_info.get("appId") or AR_APP_ID_PRO
        uid = user_info.get("uid") or user_info.get("displayId") or 0
        nickname = user_info.get("nickname") or ""
        country = user_info.get("countryCode") or "ye"

        if token and user_id:
            return {
                "token": token,
                "user_id": str(user_id),
                "app_id": app_id,
                "uid": int(uid),
                "nickname": nickname,
                "country": country.upper(),
                "method": "MMKV Local Storage"
            }
    except Exception:
        pass
    return None


def extract_from_mmkv(serial: str) -> Optional[Dict[str, Any]]:
    """
    الاستراتيجية 1: القراءة الفورية عبر run-as من ملفات MMKV (التطبيق المعدل Debuggable)
    """
    print(f"{Colors.YELLOW}⚡ [الاستراتيجية 1] فحص الذاكرة المحلية MMKV عبر run-as...{Colors.RESET}")
    code, stdout, _ = run_adb_cmd([
        "-s", serial, "shell",
        "run-as", "com.niko.party", "strings", "/data/data/com.niko.party/files/mmkv/app_sp_config"
    ], timeout=10)

    if code == 0 and stdout:
        lines = stdout.splitlines()
        for idx, line in enumerate(lines):
            line_clean = line.strip()
            # فحص المفتاح الشهير niko_user_info
            if line_clean == "niko_user_info" and idx + 1 < len(lines):
                parsed = parse_user_json(lines[idx + 1].strip())
                if parsed:
                    print(f"{Colors.GREEN}✅ تم الاستخراج الفوري من MMKV بنجاح!{Colors.RESET}")
                    return parsed
            # فحص أي سطر يحتوي كائن JSON كامل
            if '{"token":' in line_clean and '"userInfo":' in line_clean:
                parsed = parse_user_json(line_clean)
                if parsed:
                    print(f"{Colors.GREEN}✅ تم الاستخراج الفوري من كائن MMKV بنجاح!{Colors.RESET}")
                    return parsed

    # تجربة فحص مجلد mmkv بالكامل
    code, list_out, _ = run_adb_cmd([
        "-s", serial, "shell",
        "run-as", "com.niko.party", "ls", "/data/data/com.niko.party/files/mmkv"
    ], timeout=8)
    if code == 0 and list_out:
        for fname in list_out.split():
            if fname.endswith(".crc") or fname == "app_sp_config":
                continue
            code_f, stdout_f, _ = run_adb_cmd([
                "-s", serial, "shell",
                "run-as", "com.niko.party", "strings", f"/data/data/com.niko.party/files/mmkv/{fname}"
            ], timeout=6)
            if code_f == 0 and stdout_f:
                for line in stdout_f.splitlines():
                    if '{"token":' in line:
                        parsed = parse_user_json(line.strip())
                        if parsed:
                            return parsed

    return None


def extract_from_root_mmkv(serial: str) -> Optional[Dict[str, Any]]:
    """
    الاستراتيجية 2: القراءة عبر صلاحيات Root (su) إن كان الهاتف مروتاً
    """
    code, stdout, _ = run_adb_cmd([
        "-s", serial, "shell",
        "su", "-c", "strings /data/data/com.niko.party/files/mmkv/app_sp_config"
    ], timeout=10)

    if code == 0 and stdout:
        lines = stdout.splitlines()
        for idx, line in enumerate(lines):
            line_clean = line.strip()
            if line_clean == "niko_user_info" and idx + 1 < len(lines):
                parsed = parse_user_json(lines[idx + 1].strip())
                if parsed:
                    parsed["method"] = "Root MMKV Access"
                    print(f"{Colors.GREEN}✅ تم الاستخراج المباشر عبر صلاحيات الروت!{Colors.RESET}")
                    return parsed

    return None


def sniff_token_from_logcat(serial: str, timeout_seconds: int = 40) -> Optional[Dict[str, Any]]:
    """
    الاستراتيجية 3: قناص السجلات المباشر (Logcat Sniffer) لاعتراض بيانات تسجيل الدخول
    """
    print(f"{Colors.YELLOW}⏳ [الاستراتيجية 3] مراقبة سجلات الهاتف الحية (Logcat Sniffer)...{Colors.RESET}")
    run_adb_cmd(["-s", serial, "logcat", "-c"])

    cmd = ["adb", "-s", serial, "logcat", "-v", "time"]
    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            text=True,
            bufsize=1
        )
    except Exception as e:
        print(f"{Colors.RED}❌ تعذر تشغيل Logcat: {e}{Colors.RESET}")
        return None

    pat_socket_login = re.compile(
        r"socket(?:登录|login)[：:]\s*userId\s*=\s*(?P<user_id>[^,\s]+)\s*,\s*appId\s*=\s*(?P<app_id>[^,\s]+)\s*,\s*token\s*=\s*(?P<token>[^\s,]+)",
        re.IGNORECASE
    )
    pat_patch_tag = re.compile(
        r"NIKO_PATCH.*?(?:appRouterToken|token)=(?P<token>[^\s,]+)",
        re.IGNORECASE
    )
    pat_token_field = re.compile(r"[\"']?token[\"']?\s*[:=]\s*[\"'](?P<token>[A-Za-z0-9+/=]{16,})[\"']")
    pat_userid_field = re.compile(r"[\"']?userId[\"']?\s*[:=]\s*[\"'](?P<user_id>\d{10,})[\"']")

    start_time = time.time()
    extracted: Dict[str, Any] = {}

    print(f"{Colors.CYAN}📱 يُرجى فتح تطبيق Niko Party على شاشة الهاتف الآن...{Colors.RESET}")

    try:
        while time.time() - start_time < timeout_seconds:
            line = proc.stdout.readline()
            if not line:
                time.sleep(0.05)
                continue

            # 1. فحص رسالة السوكيت الصريحة
            m_sock = pat_socket_login.search(line)
            if m_sock:
                extracted["user_id"] = m_sock.group("user_id").strip()
                extracted["app_id"]  = m_sock.group("app_id").strip()
                extracted["token"]   = m_sock.group("token").strip()
                extracted["method"]  = "Logcat Socket Sniffer"
                break

            # 2. فحص كائن JSON الكامل
            if '{"token":' in line and '"userInfo":' in line:
                parsed = parse_user_json(line.strip())
                if parsed:
                    extracted.update(parsed)
                    extracted["method"] = "Logcat JSON Stream"
                    break

            # 3. فحص التوكن المحقون عبر NIKO_PATCH
            m_patch = pat_patch_tag.search(line)
            if m_patch and "token" not in extracted:
                extracted["token"] = m_patch.group("token").strip()

            # 4. فحص الحقول المنفصلة
            if "token" not in extracted:
                mt = pat_token_field.search(line)
                if mt:
                    cand = mt.group("token").strip()
                    if not cand.startswith("http") and not cand.startswith("Bearer"):
                        extracted["token"] = cand

            if "user_id" not in extracted:
                mu = pat_userid_field.search(line)
                if mu:
                    extracted["user_id"] = mu.group("user_id").strip()

            if "token" in extracted and "user_id" in extracted:
                extracted.setdefault("app_id", AR_APP_ID_PRO)
                extracted["method"] = "Logcat Field Capture"
                break

    finally:
        proc.terminate()
        try:
            proc.wait(timeout=2)
        except Exception:
            proc.kill()

    return extracted if ("token" in extracted and "user_id" in extracted) else None


# ─── التحقق الحي عبر API وجلب بيانات الحساب الكاملة ─────────────────────────
def verify_and_enrich_profile(
    credentials: Dict[str, str],
    device_info: Dict[str, Any]
) -> Dict[str, Any]:
    """التحقق من التوكن مع سيرفر Niko الرسمي وجلب الاسم، الـ UID، والرصيد"""
    print(f"\n{Colors.BLUE}🔍 جاري التحقق من صحة التوكن وجلب بيانات الحساب من السيرفر...{Colors.RESET}")
    token = credentials["token"]
    user_id = credentials["user_id"]
    app_id = credentials.get("app_id", AR_APP_ID_PRO)

    cfg = {
        "credentials": {
            "token": token,
            "user_id": user_id,
            "uid": credentials.get("uid", 0),
            "app_id": app_id
        },
        "device": {
            "device_id": device_info.get("device_id", "556ddedcaeeed169"),
            "lang": device_info.get("lang", "ar"),
            "sys_language": device_info.get("lang", "ar"),
            "sys_country_code": device_info.get("country", "YE")
        }
    }

    profile_data = {
        "verified": False,
        "nickname": credentials.get("nickname") or "NikoUser",
        "uid": credentials.get("uid", 0),
        "display_id": credentials.get("uid", 0),
        "head_img": "",
        "coins": 0,
        "status": 1
    }

    if NikoClient is None:
        return profile_data

    try:
        client = NikoClient(name="verifier", cfg=cfg)

        # 1. استعلام بيانات الحساب الأساسية
        res_user = client.call("user", "v.u.queryUserAccountInfo", "queryUserAccountInfo", {})
        if res_user.ok() and isinstance(res_user.data, dict):
            profile_data["verified"] = True
            profile_data["nickname"] = res_user.data.get("nickname") or profile_data["nickname"]
            profile_data["display_id"] = res_user.data.get("displayId") or profile_data["uid"]
            if not profile_data["uid"]:
                profile_data["uid"] = profile_data["display_id"]
            profile_data["head_img"] = res_user.data.get("headImg", "")
            profile_data["status"] = res_user.data.get("status", 1)

        # 2. استعلام الرصيد من aggregation
        res_home = client.call(
            "vivalive-aggregation",
            "v.ag.queryAggregationMyHomeV2",
            "queryAggregationMyHomeV2",
            {"categories": "0"}
        )
        if res_home.ok() and isinstance(res_home.data, dict):
            wallet = res_home.data.get("walletInfo", {})
            profile_data["coins"] = wallet.get("coinsBalance", 0)
            user_base = res_home.data.get("userBaseInfo", {})
            if user_base:
                profile_data["uid"] = user_base.get("uid") or profile_data["uid"]
                profile_data["nickname"] = user_base.get("nickname") or profile_data["nickname"]

    except Exception as e:
        print(f"{Colors.YELLOW}⚠️ تعذر التحقق الشبكي الحي: {e}{Colors.RESET}")

    return profile_data


# ─── حفظ الحساب في ملفات التكوين ─────────────────────────────────────────────
def determine_account_key(accounts_dict: Dict[str, Any], requested_name: Optional[str], uid: int) -> str:
    """تحديد المفتاح المناسب للحساب الجديد لتفادي مسح الحسابات السابقة"""
    if requested_name:
        return requested_name

    # فحص الحسابات المسجلة
    existing_uids = {}
    for k, v in accounts_dict.items():
        if isinstance(v, dict):
            u = v.get("credentials", {}).get("uid") or v.get("profile", {}).get("uid")
            if u:
                existing_uids[int(u)] = k

    # إذا كان الـ UID مسجلاً مسبقاً، حدّث نفس السجل
    if uid and uid in existing_uids:
        return existing_uids[uid]

    # وإلا أنشئ اسماً تتابعياً: bot1, bot2, bot3...
    idx = 1
    while f"bot{idx}" in accounts_dict:
        idx += 1
    return f"bot{idx}"


def save_account_data(
    account_key: str,
    credentials: Dict[str, Any],
    profile: Dict[str, Any],
    device_info: Dict[str, Any]
) -> List[str]:
    """حفظ الحساب وتحديث ملفات accounts.json وملفات الجلسات في كافة المجلدات"""
    now_iso = datetime.now(timezone.utc).isoformat()
    updated_files = []

    account_entry = {
        "enabled": True,
        "label": profile.get("nickname") or account_key,
        "credentials": {
            "user_id": str(credentials["user_id"]),
            "uid": int(profile.get("uid") or credentials.get("uid", 0)),
            "token": str(credentials["token"]),
            "app_id": str(credentials.get("app_id", AR_APP_ID_PRO))
        },
        "profile": {
            "nickname": profile.get("nickname", ""),
            "head_img": profile.get("head_img", ""),
            "role": "0",
            "level": 1,
            "charm_level": 0,
            "rich_level": 0,
            "country_code": device_info.get("country", "YE"),
            "sex": 1,
            "display_id": int(profile.get("display_id") or profile.get("uid", 0))
        },
        "device": {
            "device_id": device_info.get("device_id", "556ddedcaeeed169"),
            "lang": device_info.get("lang", "ar"),
            "sys_language": device_info.get("lang", "ar"),
            "sys_country_code": device_info.get("country", "YE"),
            "sim_country_code": device_info.get("country", "YE").lower(),
            "isp_country_code": "",
            "gps_adid": ""
        },
        "session": {
            "last_login": now_iso,
            "expires_at": None,
            "room_id": "",
            "notes": f"Extracted via Universal Token Extractor ({credentials.get('method', 'Auto')})"
        }
    }

    # حفظ في كل المجلدات المستهدفة
    for base_dir in TARGET_DIRS:
        acc_file = os.path.join(base_dir, "accounts.json")
        sess_dir = os.path.join(base_dir, "sessions")
        os.makedirs(sess_dir, exist_ok=True)

        # 1. تحديث accounts.json
        acc_data = {
            "_comment": "ملف بيانات حسابات Niko Party — تم استخراجها تلقائياً من التطبيق الحقيقي",
            "_version": 2,
            "_app": "com.niko.party",
            "_api_base": API_BASE_URL,
            "accounts": {}
        }
        if os.path.exists(acc_file):
            try:
                with open(acc_file, "r", encoding="utf-8") as f:
                    loaded = json.load(f)
                    if isinstance(loaded, dict) and "accounts" in loaded:
                        acc_data = loaded
            except Exception:
                pass

        acc_data.setdefault("accounts", {})
        acc_data["accounts"][account_key] = account_entry

        with open(acc_file, "w", encoding="utf-8") as f:
            json.dump(acc_data, f, ensure_ascii=False, indent=2)
        updated_files.append(acc_file)

        # 2. حفظ ملف جلسة فردي
        sess_file = os.path.join(sess_dir, f"session_{account_key}.json")
        with open(sess_file, "w", encoding="utf-8") as f:
            json.dump({
                "saved_at": now_iso,
                "account_name": account_key,
                "credentials": account_entry["credentials"],
                "profile": account_entry["profile"],
                "device": account_entry["device"],
                "status": "active"
            }, f, ensure_ascii=False, indent=2)
        updated_files.append(sess_file)

    return updated_files


# ─── الدالة الرئيسية (Main Entrypoint) ─────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="Niko Party Universal ADB Token Extractor")
    parser.add_argument("--name", "-n", type=str, default=None, help="اسم الحساب المستهدف (e.g. bot2)")
    parser.add_argument("--serial", "-s", type=str, default=None, help="الرقم التسلسلي للجهاز المتصل عبر ADB")
    parser.add_argument("--launch", "-l", action="store_true", help="فتح التطبيق تلقائياً على شاشة الهاتف")
    parser.add_argument("--timeout", "-t", type=int, default=35, help="مهلة مراقبة Logcat بالثواني")
    args = parser.parse_args()

    print_banner()

    # 1. التحقق من توفر ADB
    if not check_adb_installed():
        print(f"{Colors.RED}❌ خطأ: أداة 'adb' غير مثبتة في النظام!{Colors.RESET}")
        sys.exit(1)

    # 2. تحديد واختيار الهاتف المتصل
    device = select_device(args.serial)
    if not device:
        sys.exit(1)

    serial = device["serial"]
    dev_info = get_device_info(serial)
    print(f"📱 الهاتف المحدد : {Colors.BOLD}{dev_info['model']} [{serial}]{Colors.RESET}")
    print(f"🔑 معرّف أندرويد : {dev_info['device_id']}")
    print(f"⚙️  المعمارية     : {dev_info['cpu_abi']} (أندرويد {dev_info['android_version']})")
    print(f"🌐 اللغة والدولة : {dev_info['lang']}-{dev_info['country']}\n")

    # 3. تشغيل التطبيق إذا طُلب ذلك
    if args.launch:
        launch_app_on_phone(serial)
        time.sleep(1.5)

    # 4. محاولات الاستخراج التتابعية
    extracted = extract_from_mmkv(serial)

    if not extracted:
        extracted = extract_from_root_mmkv(serial)

    if not extracted:
        extracted = sniff_token_from_logcat(serial, timeout_seconds=args.timeout)

    if not extracted or not extracted.get("token"):
        print(f"\n{Colors.RED}❌ لم نتمكن من التقاط التوكن تلقائياً.{Colors.RESET}")
        print("💡 تأكد من فتح تطبيق Niko Party على الهاتف وتسجيل الدخول، ثم أعد المحاولة.")
        sys.exit(1)

    print(f"\n{Colors.GREEN}{Colors.BOLD}🎉 تم استخراج بيانات الجلسة بنجاح!{Colors.RESET}")
    print(f"📌 User ID : {Colors.CYAN}{extracted['user_id']}{Colors.RESET}")
    raw_token = str(extracted.get('token') or '')
    masked_token = f"{raw_token[:6]}...{raw_token[-4:]}" if len(raw_token) > 10 else "***"
    print(f"📌 Token   : {Colors.CYAN}{masked_token}{Colors.RESET}")
    if extracted.get("uid"):
        print(f"📌 UID     : {Colors.CYAN}{extracted['uid']}{Colors.RESET}")

    # 5. التحقق الحي عبر API وجلب بيانات الحساب
    profile = verify_and_enrich_profile(extracted, dev_info)

    # قراءة الحسابات الحالية من كافة المجلدات لتفادي التكرار
    existing_accounts = {}
    for base_dir in TARGET_DIRS:
        acc_path = os.path.join(base_dir, "accounts.json")
        if os.path.exists(acc_path):
            try:
                with open(acc_path, "r", encoding="utf-8") as f:
                    d = json.load(f)
                    if isinstance(d, dict) and "accounts" in d and isinstance(d["accounts"], dict):
                        existing_accounts.update(d["accounts"])
            except Exception:
                pass

    account_key = determine_account_key(existing_accounts, args.name, profile.get("uid", 0))

    # 6. حفظ الحساب وتحديث الملفات
    saved_files = save_account_data(account_key, extracted, profile, dev_info)

    print(f"\n{Colors.GREEN}════════════════════════════════════════════════════════════════════════{Colors.RESET}")
    print(f"✅ تم حفظ الحساب باسم : {Colors.BOLD}[{account_key}]{Colors.RESET}")
    print(f"👤 اسم المستخدم       : {profile.get('nickname')}")
    print(f"🆔 معرّف العرض (UID)   : {profile.get('uid') or extracted.get('uid')}")
    print(f"💰 رصيد الكوينز        : {profile.get('coins', 0):,} كوين")
    print(f"📁 تم التحديث في        :")
    for sf in set(saved_files):
        print(f"   • {sf}")
    print(f"{Colors.GREEN}════════════════════════════════════════════════════════════════════════{Colors.RESET}")


if __name__ == "__main__":
    main()
