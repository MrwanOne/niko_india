"""
scripts/test_ipv6_proxy.py — اختبار اتصال IPv6 وبروكسيات البوتات
يتحقق من:
  1. توفر عناوين IPv6 على الواجهة
  2. اتصال IPv6 مباشر إلى الإنترنت
  3. صحة عناوين البروكسيات في settings.yaml
  4. اختبار الاتصال عبر بروكسي IPv6 (إذا كان متاحاً)
"""
from __future__ import annotations

import asyncio
import json
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    import yaml
except ImportError:
    print("❌ PyYAML غير مثبت. شغّل: pip install pyyaml")
    sys.exit(1)

try:
    import curl_cffi.requests as curl
except ImportError:
    curl = None

SETTINGS_PATH = Path("config/settings.yaml")


def run_cmd(cmd: List[str]) -> str:
    """تشغيل أمر system وإرجاع المخرجات."""
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=10)
        return result.stdout.strip()
    except Exception as exc:
        return f"ERROR: {exc}"


def get_ipv6_addresses() -> List[str]:
    """جلب عناوين IPv6 العامة من واجهة الشبكة."""
    output = run_cmd(["ip", "-6", "addr", "show"])
    addresses: List[str] = []
    for line in output.splitlines():
        line = line.strip()
        if "inet6" in line and "scope global" in line and "temporary" not in line and "noprefixroute" not in line:
            parts = line.split()
            for part in parts:
                if part.startswith("2a0d:") or part.startswith("2001:") or part.startswith("2600:"):
                    addr = part.split("/")[0]
                    addresses.append(addr)
    return addresses


def test_ipv6_connectivity() -> bool:
    """اختبار اتصال IPv6 مباشر إلى الإنترنت."""
    print("\n🔍 اختبار اتصال IPv6 المباشر...")
    try:
        import urllib.request
        req = urllib.request.Request("https://api64.ipify.org", headers={"User-Agent": "curl/8.0"})
        with urllib.request.urlopen(req, timeout=10) as resp:
            ip = resp.read().decode().strip()
            print(f"✅ IPv6 يعمل — عنوان IP العام: {ip}")
            return True
    except Exception as exc:
        print(f"❌ IPv6 غير متاح للاتصال المباشر: {exc}")
        return False


def load_settings() -> Dict[str, Any]:
    """تحميل إعدادات settings.yaml."""
    with open(SETTINGS_PATH, "r", encoding="utf-8") as f:
        return yaml.safe_load(f) or {}


def validate_proxy_url(url: str, bot_name: str) -> Optional[str]:
    """التحقق من صحة عنوان البروكسي وإرجاع رسالة خطأ أو None."""
    if not url or not url.strip():
        return None  # فارغ = اتصال مباشر، مقبول
    try:
        from urllib.parse import urlparse
        parsed = urlparse(url.strip())
    except Exception as exc:
        return f"غير قابل للتحليل: {exc}"

    supported = {"http", "https", "socks5", "socks5h", "socks4"}
    if parsed.scheme not in supported:
        return f"بروتوكول غير مدعوم: {parsed.scheme} (المدعم: {sorted(supported)})"
    if not parsed.hostname:
        return "لا يحتوي على اسم مضيف"
    if parsed.port and not (1 <= parsed.port <= 65535):
        return f"منفذ خارج النطاق: {parsed.port}"
    # التحقق من تنسيق IPv6 بين قوسين
    if parsed.hostname and ":" in parsed.hostname and not parsed.hostname.startswith("["):
        return f"عنوان IPv6 يجب أن يكون بين قوسين مربعة: [ {parsed.hostname} ]"
    return None


def test_proxy_connection(proxy_url: str, bot_name: str, timeout: int = 10) -> bool:
    """اختبار الاتصال عبر بروكسي IPv6."""
    if curl is None:
        print(f"   ⚠️  curl_cffi غير مثبت — لا يمكن اختبار البروكسي فعلياً")
        return False

    print(f"\n🔍 اختبار بروكسي {bot_name}: {proxy_url}")
    try:
        proxies = {"http": proxy_url, "https": proxy_url}
        resp = curl.get(
            "https://api64.ipify.org",
            proxies=proxies,
            timeout=timeout,
            impersonate="chrome120",
        )
        if resp.status_code == 200:
            print(f"   ✅ berhasil — الاستجابة: {resp.text.strip()}")
            return True
        else:
            print(f"   ❌ فشل — رمز الاستجابة: {resp.status_code}")
            return False
    except Exception as exc:
        print(f"   ❌ فشل الاتصال عبر البروكسي: {exc}")
        return False


def main() -> None:
    print("=" * 60)
    print("🧪 اختبار IPv6 وبروكسيات البوتات — Niko Clean")
    print("=" * 60)

    # 1. عرض عناوين IPv6 المتوفرة
    print("\n📋 عناوين IPv6 على واجهة الشبكة:")
    ipv6_addrs = get_ipv6_addresses()
    if ipv6_addrs:
        for addr in ipv6_addrs[:10]:
            print(f"   • {addr}")
    else:
        print("   ⚠️  لا توجد عناوين IPv6 عالمية مكتشفة")

    # 2. اختبار اتصال IPv6 مباشر
    ipv6_works = test_ipv6_connectivity()

    # 3. تحميل الإعدادات والتحقق من البروكسيات
    print("\n📁 قراءة config/settings.yaml...")
    settings = load_settings()
    proxies_cfg = settings.get("proxies", {})
    enabled = proxies_cfg.get("enabled", False)
    mode = proxies_cfg.get("mode", "sticky")
    bot_proxies = proxies_cfg.get("bot_proxies", {})

    print(f"   البروكسيات مفعلة: {'✅ نعم' if enabled else '❌ لا'}")
    print(f"   الوضع: {mode}")
    print(f"   عدد البروكسيات المحددة: {len(bot_proxies)}")

    # 4. التحقق من صحة عناوين البروكسيات
    print("\n✅ التحقق من صحة عناوين البروكسيات:")
    all_valid = True
    for bot_name, proxy_url in bot_proxies.items():
        error = validate_proxy_url(proxy_url, bot_name)
        if error:
            print(f"   ❌ {bot_name}: {proxy_url} — {error}")
            all_valid = False
        else:
            print(f"   ✅ {bot_name}: {proxy_url} — صالح")

    # 5. اختبار الاتصال عبر البروكسيات (إذا كانت محددة و curl_cffi متاح)
    if bot_proxies and curl:
        print("\n🌐 اختبار الاتصال عبر البروكسيات:")
        for bot_name, proxy_url in bot_proxies.items():
            test_proxy_connection(proxy_url, bot_name)
    elif bot_proxies and not curl:
        print("\n⚠️  curl_cffi غير مثبت — لا يمكن اختبار البروكسيات فعلياً")
        print("   شغّل: pip install curl-cffi>=0.6.0")

    # 6. ملخص
    print("\n" + "=" * 60)
    print("📊 الملخص:")
    print(f"   IPv6 متاح: {'✅ نعم' if ipv6_addrs else '❌ لا'}")
    print(f"   اتصال IPv6 مباشر: {'✅ يعمل' if ipv6_works else '❌ لا يعمل'}")
    print(f"   البروكسيات مفعلة: {'✅ نعم' if enabled else '❌ لا'}")
    print(f"   عناوين البروكسيات صالحة: {'✅ نعم' if all_valid else '❌ هناك أخطاء'}")
    print("=" * 60)

    if not enabled:
        print("\n💡 لتفعيل البروكسيات، عدل config/settings.yaml:")
        print("   proxies.enabled: true")
        print("   proxies.bot_proxies.bot1: 'http://[IPv6_Address]:8080'")

    if not ipv6_addrs:
        print("\n💡 لإضافة عناوين IPv6 على أوبونتو:")
        print("   sudo ip -6 addr add 2a0d:3341:bdf3:e08::101/64 dev wlp2s0")


if __name__ == "__main__":
    main()
