#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
╔════════════════════════════════════════════════════════════════════════╗
║    Niko Party — Universal App Installer (Dynamic Multi-Path ADB)      ║
║        سكربت تثبيت التطبيق المعدل تلقائياً بمسارات ديناميكية ذكية         ║
╠════════════════════════════════════════════════════════════════════════╣
║  الميزات الديناميكية:                                                  ║
║  1. يعمل تلقائياً من أي مسار يتواجد فيه المجلد دون أي مسارات ثابتة.      ║
║  2. اكتشاف مسار الحزم تلقائياً (apk/ أو المجلد الحالي أو المسار الممرر).  ║
║  3. فحص وتصنيف الحزم تلقائياً (Base APK و Split ARM64) حتى لو تغيرت     ║
║     الأسماء أو تم النقل لأي مكان.                                      ║
║  4. اكتشاف الأجهزة المتصلة عبر ADB وتثبيت الحزمة كاملة (-r -d).          ║
║  5. المعالجة التلقائية لتعارض التواقيع مع نسخ المتجر وحذفها ثم التثبيت.  ║
╠════════════════════════════════════════════════════════════════════════╣
║  طريقة الاستخدام:                                                      ║
║    python3 install_app.py                                              ║
║    python3 install_app.py --launch                                     ║
║    python3 install_app.py /custom/path/to/apk                         ║
║    python3 install_app.py --all                                        ║
║    python3 install_app.py -s <SERIAL>                                  ║
╚════════════════════════════════════════════════════════════════════════╝
"""

import sys
import os
import shutil
import subprocess
import argparse
import time
import zipfile
from typing import List, Dict, Tuple, Optional

# ─── تحديد المسار الديناميكي الحقيقي للمجلد والسكربت ──────────────────────────
# realpath يقوم بفك الروابط الرمزية (symlinks) والمسارات النسبية لأي بيئة
SCRIPT_DIR = os.path.dirname(os.path.realpath(__file__))

PACKAGE_NAME = "com.niko.party"
LAUNCH_ACTIVITY = "com.niko.splash.NikoSplashActivity"


# ─── تنسيقات الألوان في الطرفية ─────────────────────────────────────────────
class Colors:
    GREEN   = "\033[92m"
    YELLOW  = "\033[93m"
    RED     = "\033[91m"
    BLUE    = "\033[94m"
    CYAN    = "\033[96m"
    MAGENTA = "\033[95m"
    BOLD    = "\033[1m"
    DIM     = "\033[2m"
    RESET   = "\033[0m"


def print_banner():
    banner = f"""
{Colors.CYAN}{Colors.BOLD}╔════════════════════════════════════════════════════════════════════════╗
║             Niko Party — Universal App Installer (ADB)                ║
║           سكربت تثبيت التطبيق المعدل على أي هاتف أندرويد متصل           ║
╚════════════════════════════════════════════════════════════════════════╝{Colors.RESET}
"""
    print(banner)


# ─── الاكتشاف الديناميكي لملفات APK ─────────────────────────────────────────
def classify_apk(apk_path: str) -> Optional[str]:
    """
    فحص محتوى ملف APK وتحديد ما إذا كان الحزمة الأساسية (Base) أو مجزأة (Split)
    - Base: تحتوي على classes.dex و AndroidManifest.xml
    - Split: تحتوي على lib/ ولا تحتوي عادة على كود dex
    """
    try:
        with zipfile.ZipFile(apk_path, 'r') as z:
            names = z.namelist()
            if "AndroidManifest.xml" not in names:
                return None
            has_dex = any(n.endswith(".dex") for n in names)
            has_lib = any(n.startswith("lib/") for n in names)
            if has_dex:
                return "base"
            elif has_lib:
                return "split"
            else:
                return "split_resource"
    except Exception:
        return None


def discover_apk_files(custom_path: Optional[str] = None) -> Tuple[Optional[str], List[str], str]:
    """
    اكتشاف ملفات APK ديناميكياً من عدة مسارات مرشحة:
    1. المسار الممرر من المستخدم (إن وجد)
    2. مجلد apk/ داخل مسار السكربت
    3. مسار السكربت الحالي مباشرة
    4. مجلد العمل الحالي (cwd)
    5. المجلد الأب للسكربت
    """
    candidate_dirs = []

    # 1. مسار مخصص تم تمريره
    if custom_path:
        custom_abs = os.path.abspath(custom_path)
        if os.path.isfile(custom_abs) and custom_abs.endswith(".apk"):
            # ملف مفرد تم تحديده مباشرة
            apk_type = classify_apk(custom_abs)
            return (custom_abs if apk_type == "base" else None, 
                    [custom_abs] if apk_type != "base" else [], 
                    os.path.dirname(custom_abs))
        elif os.path.isdir(custom_abs):
            candidate_dirs.append(custom_abs)
            candidate_dirs.append(os.path.join(custom_abs, "apk"))

    # 2. المرشحات الديناميكية التلقائية
    candidate_dirs.extend([
        os.path.join(SCRIPT_DIR, "apk"),
        SCRIPT_DIR,
        os.path.join(os.getcwd(), "apk"),
        os.getcwd(),
        os.path.join(SCRIPT_DIR, "..", "signed_out"),
        os.path.join(SCRIPT_DIR, "..")
    ])

    # إزالة التكرار مع الحفاظ على الترتيب
    seen = set()
    filtered_dirs = []
    for d in candidate_dirs:
        norm = os.path.normpath(d)
        if norm not in seen and os.path.isdir(norm):
            seen.add(norm)
            filtered_dirs.append(norm)

    # البحث داخل المجلدات المرشحة
    for directory in filtered_dirs:
        apks = [os.path.join(directory, f) for f in os.listdir(directory) if f.endswith(".apk")]
        if not apks:
            continue

        base_apk = None
        split_apks = []

        for apk in apks:
            c_type = classify_apk(apk)
            if c_type == "base":
                # إذا كانت هناك عدة حزم base، نفضل الحزمة التي اسمها يحتوي patched أو signed
                if base_apk is None or ("patched" in os.path.basename(apk).lower() or "signed" in os.path.basename(apk).lower()):
                    base_apk = apk
            elif c_type in ("split", "split_resource"):
                split_apks.append(apk)

        if base_apk:
            return base_apk, split_apks, directory

    return None, [], ""


# ─── دوال التواصل عبر ADB ───────────────────────────────────────────────────
def check_adb_installed() -> bool:
    """التحقق من توفر أداة adb في مسار النظام"""
    return shutil.which("adb") is not None


def run_adb_cmd(args: List[str], timeout: int = 120, serial: Optional[str] = None) -> Tuple[int, str, str]:
    """تنفيذ أمر adb مع دعم رقم تسلسلي للمعدل"""
    cmd = ["adb"]
    if serial:
        cmd.extend(["-s", serial])
    cmd.extend(args)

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
        return -1, "", "انتهت مهلة تنفيذ أمر ADB (Timeout)"
    except Exception as e:
        return -1, "", str(e)


def get_connected_devices() -> List[Dict[str, str]]:
    """استرجاع قائمة بكافة الأجهزة المتصلة عبر ADB وتفاصيلها"""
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


def select_devices(preferred_serial: Optional[str] = None, all_devices: bool = False) -> List[Dict[str, str]]:
    """اختيار الأجهزة المستهدفة للتثبيت"""
    devices = get_connected_devices()
    if not devices:
        print(f"{Colors.RED}❌ لم يتم العثور على أي هاتف متصل عبر ADB!{Colors.RESET}")
        print("\n📋 خطوات توصيل الهاتف:")
        print("  1. صل الهاتف بالكمبيوتر عبر كابل USB أصلي.")
        print("  2. فعّل خيارات المطور (Developer Options) في إعدادات الهاتف.")
        print("  3. فعّل 'تصحيح أخطاء USB' (USB Debugging).")
        print("  4. اضغط على 'السماح دائماً' (Always Allow) في النافذة التي تظهر على شاشة الهاتف.")
        return []

    # التحقق من الأجهزة غير المصرح لها
    unauth = [d for d in devices if d.get("state") == "unauthorized"]
    if unauth:
        print(f"\n{Colors.YELLOW}⚠️ تنبيه: هناك أجهزة متصلة بانتظار إذن USB Debugging على شاشتها!{Colors.RESET}")
        for u in unauth:
            print(f"   👉 الهاتف [{u['serial']}]: انظر إلى شاشته واضغط على 'السماح' (Allow).")

    ready_devices = [d for d in devices if d.get("state") == "device"]
    if not ready_devices:
        print(f"\n{Colors.RED}❌ لا توجد هواتف جاهزة حالياً (الحالات: {[d.get('state') for d in devices]}).{Colors.RESET}")
        return []

    if preferred_serial:
        matched = [d for d in ready_devices if d["serial"] == preferred_serial]
        if matched:
            return matched
        print(f"{Colors.RED}❌ الجهاز ذو المعرف [{preferred_serial}] غير جاهز أو غير متصل!{Colors.RESET}")
        return []

    if all_devices:
        return ready_devices

    if len(ready_devices) == 1:
        return ready_devices

    # عرض قائمة تفاعلية عند تعدد الأجهزة
    print(f"\n{Colors.CYAN}📱 تم العثور على أكثر من هاتف متصل:{Colors.RESET}")
    for idx, d in enumerate(ready_devices):
        model = d.get("model", d.get("product", "Android Device"))
        print(f"  [{idx + 1}] {model} (الرقم التسلسلي: {d['serial']})")
    print(f"  [A] التثبيت على جميع الهواتف معاً (All Devices)")

    try:
        choice = input(f"\n{Colors.BOLD}اختر رقم الهاتف (أو A للجميع) [افتراضي 1]: {Colors.RESET}").strip()
    except (KeyboardInterrupt, EOFError):
        print("\nتم الإلغاء.")
        return []

    if choice.lower() == 'a':
        return ready_devices

    if not choice:
        return [ready_devices[0]]

    try:
        c_idx = int(choice) - 1
        if 0 <= c_idx < len(ready_devices):
            return [ready_devices[c_idx]]
    except ValueError:
        pass

    print(f"{Colors.YELLOW}سيتم التثبيت على الهاتف الأول تلقائياً.{Colors.RESET}")
    return [ready_devices[0]]


# ─── دالة التثبيت على الهاتف ────────────────────────────────────────────────
def install_on_device(
    serial: str,
    model_name: str,
    base_apk: str,
    split_apks: List[str],
    force_reinstall: bool = False,
    launch_after: bool = False
) -> bool:
    """تثبيت الحزمة المعدلة على هاتف محدد"""
    print(f"\n{Colors.BLUE}══════════════════════════════════════════════════════════════════{Colors.RESET}")
    print(f"{Colors.BOLD}🚀 تثبيت التطبيق على: {Colors.CYAN}{model_name} {Colors.DIM}({serial}){Colors.RESET}")

    # تجميع ملفات التثبيت
    all_apks = [base_apk] + split_apks

    # التحقق من وجود التطبيق مسبقاً
    c_check, stdout_check, _ = run_adb_cmd(["shell", "pm", "path", PACKAGE_NAME], serial=serial)
    is_installed = (c_check == 0 and PACKAGE_NAME in stdout_check)

    if is_installed:
        _, ver_out, _ = run_adb_cmd(["shell", "dumpsys", "package", PACKAGE_NAME], serial=serial)
        installed_ver = "غير معروف"
        for l in ver_out.splitlines():
            if "versionName=" in l:
                installed_ver = l.split("versionName=")[-1].strip()
                break
        print(f"ℹ️  التطبيق مثبت مسبقاً على الجهاز (الإصدار: {installed_ver}).")

        if force_reinstall:
            print(f"{Colors.YELLOW}🗑️  جاري إزالة الإصدار القديم إجبارياً...{Colors.RESET}")
            run_adb_cmd(["uninstall", PACKAGE_NAME], serial=serial)

    # تجهيز أمر التثبيت المناسب
    start_time = time.time()
    if len(all_apks) > 1:
        print(f"📦 جاري التثبيت المتعدد (Base APK + {len(split_apks)} Split Libs)...")
        install_args = ["install-multiple", "-r", "-d"] + all_apks
    else:
        print(f"📦 جاري تثبيت الحزمة المنفردة...")
        install_args = ["install", "-r", "-d", base_apk]

    c_inst, stdout_inst, stderr_inst = run_adb_cmd(install_args, timeout=180, serial=serial)
    combined_output = f"{stdout_inst} {stderr_inst}"

    # معالجة تعارض التواقيع (Signature Mismatch)
    if "INSTALL_FAILED_UPDATE_INCOMPATIBLE" in combined_output or "signatures do not match" in combined_output:
        print(f"\n{Colors.YELLOW}⚠️  تعارض في توقيع التطبيق مع النسخة الحالية على الهاتف!{Colors.RESET}")
        print(f"{Colors.YELLOW}🔄 جاري إزالة النسخة السابقة وتثبيت النسخة المعدلة بنجاح...{Colors.RESET}")
        
        c_un, out_un, err_un = run_adb_cmd(["uninstall", PACKAGE_NAME], serial=serial)
        if "Success" in f"{out_un} {err_un}":
            print(f"{Colors.GREEN}✓ تمت إزالة النسخة السابقة بنجاح.{Colors.RESET}")

        print(f"📦 إعادة التثبيت النظيف...")
        c_inst, stdout_inst, stderr_inst = run_adb_cmd(install_args, timeout=180, serial=serial)
        combined_output = f"{stdout_inst} {stderr_inst}"

    # معالجة تعارض رقم الإصدار
    if "INSTALL_FAILED_VERSION_DOWNGRADE" in combined_output:
        print(f"{Colors.YELLOW}⚠️  رقم إصدار الحزمة أقدم من المثبت، جاري الإزالة وإعادة التثبيت...{Colors.RESET}")
        run_adb_cmd(["uninstall", PACKAGE_NAME], serial=serial)
        c_inst, stdout_inst, stderr_inst = run_adb_cmd(install_args, timeout=180, serial=serial)
        combined_output = f"{stdout_inst} {stderr_inst}"

    elapsed = time.time() - start_time

    # التأكد من نجاح التثبيت
    if "Success" in combined_output:
        print(f"{Colors.GREEN}{Colors.BOLD}✅ تم تثبيت التطبيق بنجاح خلال {elapsed:.1f} ثانية!{Colors.RESET}")
        
        # إظهار مسار الحزمة في الهاتف
        c_v, out_v, _ = run_adb_cmd(["shell", "pm", "path", PACKAGE_NAME], serial=serial)
        if c_v == 0 and PACKAGE_NAME in out_v:
            print(f"📍 مسار الحزمة في النظام: {Colors.DIM}{out_v.splitlines()[0]}{Colors.RESET}")

        if launch_after:
            print(f"\n🚀 جاري تشغيل التطبيق على الهاتف...")
            run_adb_cmd(["shell", "am", "start", "-n", f"{PACKAGE_NAME}/{LAUNCH_ACTIVITY}"], serial=serial)
            print(f"{Colors.GREEN}✓ تم إرسال أمر فتح التطبيق.{Colors.RESET}")

        return True
    else:
        print(f"{Colors.RED}{Colors.BOLD}❌ فشل التثبيت على الهاتف [{serial}]!{Colors.RESET}")
        print(f"مخرجات الخطأ: {combined_output.strip()}")
        return False


# ─── الدالة الرئيسية ─────────────────────────────────────────────────────────
def main():
    parser = argparse.ArgumentParser(description="تثبيت تطبيق Niko Party المعدل على أي هاتف متصل عبر ADB بمسارات ديناميكية")
    parser.add_argument("path", nargs="?", default=None, help="مسار مجلد أو ملف APK اختياري")
    parser.add_argument("-s", "--serial", help="تحديد الرقم التسلسلي للهاتف المستهدف")
    parser.add_argument("-a", "--all", action="store_true", help="التثبيت على جميع الهواتف المتصلة دفعة واحدة")
    parser.add_argument("-l", "--launch", action="store_true", help="تشغيل التطبيق تلقائياً بعد التثبيت")
    parser.add_argument("-f", "--force", action="store_true", help="حذف التطبيق وإعادة تثبيته إجبارياً")
    parser.add_argument("--apk-dir", help="تحديد مجلد الحزم يدوياً إن أردت")
    args = parser.parse_args()

    print_banner()

    # طباعة المسار الديناميكي الذي يعمل منه السكربت حالياً
    print(f"📂 مسار مجلد السكربت: {Colors.CYAN}{SCRIPT_DIR}{Colors.RESET}")
    print(f"📍 مسار مجلد التنفيذ: {Colors.DIM}{os.getcwd()}{Colors.RESET}")

    # 1. التحقق من توفر adb
    if not check_adb_installed():
        print(f"\n{Colors.RED}❌ أداة 'adb' غير مثبتة على هذا النظام!{Colors.RESET}")
        print("\nلتثبيتها على نظام Linux:")
        print("  sudo apt update && sudo apt install -y adb")
        sys.exit(1)

    # 2. الاكتشاف الديناميكي للحزم
    target_apk_path = args.apk_dir or args.path
    base_apk, split_apks, resolved_dir = discover_apk_files(target_apk_path)

    if not base_apk:
        print(f"\n{Colors.RED}❌ تعذر العثور على حزم APK الصالحة للتثبيت!{Colors.RESET}")
        print("تم البحث في:")
        print(f"  - {os.path.join(SCRIPT_DIR, 'apk')}")
        print(f"  - {SCRIPT_DIR}")
        print(f"  - {os.getcwd()}")
        if target_apk_path:
            print(f"  - المسار الممرر: {target_apk_path}")
        print("\nيرجى وضع ملفات APK داخل مجلد apk/ أو تمرير مسارها مباشرة.")
        sys.exit(1)

    print(f"\n{Colors.GREEN}✓ تم اكتشاف حزم التطبيق ديناميكياً من المجلد:{Colors.RESET}")
    print(f"  📁 {resolved_dir}")
    print(f"  📄 الحزمة الأساسية : {os.path.basename(base_apk)} ({os.path.getsize(base_apk) / (1024*1024):.1f} MB)")
    for s in split_apks:
        print(f"  🧩 حزمة المكونات   : {os.path.basename(s)} ({os.path.getsize(s) / (1024*1024):.1f} MB)")

    # 3. اختيار الهواتف المتصلة
    targets = select_devices(preferred_serial=args.serial, all_devices=args.all)
    if not targets:
        sys.exit(1)

    # 4. بدء التثبيت
    success_count = 0
    for d in targets:
        model = d.get("model", d.get("product", "Android Device"))
        serial = d["serial"]
        ok = install_on_device(
            serial=serial,
            model_name=model,
            base_apk=base_apk,
            split_apks=split_apks,
            force_reinstall=args.force,
            launch_after=args.launch
        )
        if ok:
            success_count += 1

    # 5. ملخص النتيجة
    print(f"\n{Colors.CYAN}══════════════════════════════════════════════════════════════════{Colors.RESET}")
    if success_count == len(targets):
        print(f"{Colors.GREEN}{Colors.BOLD}🎉 اكتمل التثبيت بنجاح على جميع الهواتف المستهدفة ({success_count}/{len(targets)})!{Colors.RESET}")
        print(f"\n{Colors.BOLD}💡 لاستخراج الجلسة والتوكن بعد تسجيل الدخول:{Colors.RESET}")
        print(f"  {Colors.YELLOW}python3 {os.path.join(SCRIPT_DIR, 'niko_token_extractor.py')}{Colors.RESET}")
    else:
        print(f"{Colors.YELLOW}⚠️  تم التثبيت على ({success_count}/{len(targets)}) من الهواتف بنجاح.{Colors.RESET}")


if __name__ == "__main__":
    main()
