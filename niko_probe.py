#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
╔══════════════════════════════════════════════════════════════════════════╗
║              niko_probe.py — فاحص السيرفرات الخامل                      ║
║    يفحص سيرفرات QA والإنتاج بدون كشف بيانات أي حساب حقيقي             ║
╠══════════════════════════════════════════════════════════════════════════╣
║  الاستخدام:                                                              ║
║    python3 niko_probe.py                      # فحص شامل               ║
║    python3 niko_probe.py --target qa          # QA فقط                 ║
║    python3 niko_probe.py --target prod        # Prod فقط               ║
║    python3 niko_probe.py --target india       # India Prod فقط         ║
║    python3 niko_probe.py --target game        # Game server فقط        ║
║    python3 niko_probe.py --anon-login         # محاولة تسجيل مجهول     ║
╚══════════════════════════════════════════════════════════════════════════╝
"""

from __future__ import annotations

import hashlib
import base64
import json
import os
import sys
import time
import uuid
import random
import string
import argparse
from datetime import datetime
from typing import Optional

import requests
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes
from cryptography.hazmat.primitives import padding as sym_padding

# ─── ثوابت مشتركة (مستخرجة من AppGlobalInfo.java) ───────────────────────────
PUBLIC_KEY   = "A9LAMhY/PHA9tcPC"
BODY_SECRET  = "58df15b922e44225"
BODY_KEY     = "62294dd9"
APP_KEY      = "12001401"
RTC_TYPE     = "dubbo"

# ─── إعدادات السيرفرات ───────────────────────────────────────────────────────
SERVERS = {
    "prod": {
        "label"         : "Prod Arabic",
        "url"           : "https://api.nikomeet.com/",
        "header_app_key": "vivalive",
        "app_id"        : "7c23cbdd-ed9c-4c57-903c-0c5ac87d6277",
        "product_id"    : "310",
    },
    "india": {
        "label"         : "Prod India",
        "url"           : "https://api.nikoparty.com/",
        "header_app_key": "vivalive",
        "app_id"        : "d11e50d1-a444-4d10-a215-e7e7bb25fda1",
        "product_id"    : "304",
    },
    "qa": {
        "label"         : "QA Arabic",
        "url"           : "https://api-qa.girlsmm.com/",
        "header_app_key": "vivalive-qa",
        "app_id"        : "692611d1-b0b9-4b96-868d-46c1637913ea",
        "product_id"    : "310",
    },
    "qa_india": {
        "label"         : "QA India",
        "url"           : "https://api-qa.girlsmm.com/",
        "header_app_key": "vivalive-qa",
        "app_id"        : "9ee5f908-d396-4a4b-a9a1-5f24d684601f",
        "product_id"    : "304",
    },
}

# ─── سيرفر اللعبة (بروتوكول مختلف) ──────────────────────────────────────────
GAME_BASE = "https://rapi.pingrs.com/api/v1/"

# ─── بيانات جهاز وهمي (لا علاقة لها بـ bot1) ────────────────────────────────
FAKE_DEVICE_ID = "probe_" + uuid.uuid4().hex[:12]
FAKE_USER_ID   = ""          # فارغ = غير مسجل
FAKE_TOKEN     = ""          # فارغ = بدون مصادقة
FAKE_UID       = 0

LANG              = "ar"
SYS_LANGUAGE      = "ar"
SYS_COUNTRY_CODE  = "SA"
SIM_COUNTRY_CODE  = "sa"
ISP_COUNTRY_CODE  = "sa"


# ─── طبقة التشفير ────────────────────────────────────────────────────────────
def _aes_encrypt(key: str, plaintext: str) -> str:
    k = key.encode("utf-8")
    padder = sym_padding.PKCS7(128).padder()
    data = padder.update(plaintext.encode("utf-8")) + padder.finalize()
    cipher = Cipher(algorithms.AES(k), modes.ECB())
    enc = cipher.encryptor()
    ct = enc.update(data) + enc.finalize()
    return base64.b64encode(ct).decode("utf-8").replace("\r", "").replace("\n", "")


def _aes_decrypt(key: str, ciphertext_b64: str) -> str:
    k = key.encode("utf-8")
    ct = base64.b64decode(ciphertext_b64)
    cipher = Cipher(algorithms.AES(k), modes.ECB())
    dec = cipher.decryptor()
    padded = dec.update(ct) + dec.finalize()
    unpadder = sym_padding.PKCS7(128).unpadder()
    return (unpadder.update(padded) + unpadder.finalize()).decode("utf-8")


def _sign(method: str, module: str, timestamp: str, encrypted_body: str,
          header_app_key: str = "vivalive") -> str:
    encrypted_module = _aes_encrypt(PUBLIC_KEY, module)
    raw = (
        f"content{encrypted_body}"
        f"method{method}"
        f"module{encrypted_module}"
        f"rpcType{RTC_TYPE}"
        f"timestamp{timestamp}"
        f"{header_app_key}"
    )
    return hashlib.md5(raw.encode("utf-8")).hexdigest().upper()


# ─── الفاحص الرئيسي ──────────────────────────────────────────────────────────
class NikoProber:
    """يمثل جلسة فحص لسيرفر واحد بهوية مجهولة/وهمية"""

    def __init__(
        self,
        server_cfg: dict,
        user_id: str = FAKE_USER_ID,
        token: str   = FAKE_TOKEN,
        uid: int     = FAKE_UID,
        label: str   = "PROBE",
    ):
        self.server_cfg    = server_cfg
        self.base_url      = server_cfg["url"]
        self.header_app_key= server_cfg["header_app_key"]
        self.app_id        = server_cfg["app_id"]
        self.product_id    = server_cfg["product_id"]
        self.user_id       = user_id
        self.token         = token
        self.uid           = uid
        self.label         = label
        self.device_id     = FAKE_DEVICE_ID
        self._session      = requests.Session()
        self.results: list[dict] = []

    def _build_and_call(
        self,
        module: str,
        app_id: str,
        method: str,
        extra: dict = None,
        timeout: float = 10.0,
    ) -> dict:
        extra = extra or {}
        ts    = str(int(time.time() * 1000))

        base_params = {
            "appId"         : self.app_id,
            "packageAppId"  : "",
            "appKey"        : APP_KEY,
            "lang"          : LANG,
            "device"        : self.device_id,
            "debug"         : "false",
            "openVpn"       : "false",
            "phoneState"    : "0",
            "sysLanguage"   : SYS_LANGUAGE,
            "sysCountryCode": SYS_COUNTRY_CODE,
            "simCountryCode": SIM_COUNTRY_CODE,
            "ispCountryCode": ISP_COUNTRY_CODE,
            "gps_adid"      : "",
            "lat"           : "",
            "lng"           : "",
        }

        user_auth = {
            "appId" : self.app_id,
            "device": self.device_id,
            "userId": self.user_id,
            "token" : self.token,
        }

        business = {
            "productId"   : self.product_id,
            "appKey"      : APP_KEY,
            "deviceId"    : self.device_id,
            "device"      : self.device_id,
            "packageAppId": "",
            "lang"        : LANG,
            "appId"       : self.app_id,
            "userId"      : self.user_id,
            "uid"         : self.uid,
        }
        business.update(extra)

        payload_str    = json.dumps(
            {"baseParams": base_params, "business": business, "userAuth": user_auth},
            ensure_ascii=False,
        )
        enc_body = _aes_encrypt(BODY_SECRET, payload_str)
        sig      = _sign(method, module, ts, enc_body, self.header_app_key)

        headers = {
            "Content-Type": "application/json; charset=UTF-8",
            "appKey"      : self.header_app_key,
            "rpcType"     : RTC_TYPE,
            "timestamp"   : ts,
            "appVersion"  : "1",
            "publicKey"   : PUBLIC_KEY,
            "module"      : _aes_encrypt(PUBLIC_KEY, module),
            "method"      : _aes_encrypt(PUBLIC_KEY, method),
            "appId"       : _aes_encrypt(PUBLIC_KEY, app_id),
            "secretKey"   : BODY_KEY,
            "sign"        : sig,
            "User-Agent"  : "okhttp/4.12.0",
        }

        try:
            r = self._session.post(
                self.base_url,
                data=enc_body,
                headers=headers,
                timeout=timeout,
            )
            http_code = r.status_code
            try:
                decrypted = _aes_decrypt(BODY_SECRET, r.text)
                data = json.loads(decrypted)
                return {"http": http_code, "api": data, "raw_len": len(r.text)}
            except Exception:
                return {"http": http_code, "api": None, "raw_len": len(r.text),
                        "raw_preview": r.text[:200]}
        except Exception as e:
            return {"http": -1, "api": None, "error": str(e)}

    # ── واجهة الفحص ──────────────────────────────────────────────────────────

    def probe(self, name: str, module: str, app_id: str, method: str,
              extra: dict = None) -> dict:
        """
        تنفذ استدعاء واحد وتسجّل النتيجة.
        تُعيد السجل كـ dict.
        """
        t0  = time.time()
        res = self._build_and_call(module, app_id, method, extra)
        dt  = round(time.time() - t0, 2)

        api     = res.get("api") or {}
        code    = api.get("code", res.get("http", -1))
        success = api.get("success", False)
        message = api.get("message", "")
        has_data= bool(api.get("data")) or bool(api.get("items"))

        record = {
            "server" : self.server_cfg["label"],
            "name"   : name,
            "method" : method,
            "http"   : res.get("http"),
            "code"   : code,
            "success": success,
            "message": message,
            "data"   : has_data,
            "latency": dt,
        }
        self.results.append(record)

        icon = "✅" if success else ("🔒" if code in (401, 403, 3000200, 10000) else "⚠️")
        print(
            f"  {icon} [{self.server_cfg['label']}] {name:<35} "
            f"HTTP={res.get('http',-1)} code={code} latency={dt}s  {message[:60]}"
        )
        if has_data:
            print(f"       📦 data={str(api.get('data',''))[:120]}")

        return record


def probe_public_endpoints(server_key: str) -> list[dict]:
    """يفحص endpoints العامة التي لا تتطلب مصادقة"""
    cfg     = SERVERS[server_key]
    prober  = NikoProber(cfg)
    results = []

    print(f"\n{'═'*70}")
    print(f"  🔍 فحص: {cfg['label']}  →  {cfg['url']}")
    print(f"{'═'*70}")

    # ── endpoints لا تحتاج userId/token ──────────────────────────────────────
    tests_public = [
        # (label, module, app_id_header, method, extra)
        ("queryRoomRedPacketConfig",
         "vivalive-activity", "v.acti.queryRoomRedPacketConfig",
         "queryRoomRedPacketConfig", {}),

        ("queryLanguageConfig",
         "user", "v.u.queryLanguageConfig",
         "queryLanguageConfig", {}),

        ("queryPopularRoomInfoList (p1)",
         "vivalive-voice-room", "v.v.r.queryPopularRoomInfoList",
         "queryPopularRoomInfoList",
         {"pageNo": 1, "pageSize": 10, "queryFlag": 0, "filter": {}}),

        ("queryExploreRoomInfoList (p1)",
         "vivalive-voice-room", "v.v.r.queryExploreRoomInfoList",
         "queryExploreRoomInfoList",
         {"pageNo": 1, "pageSize": 10}),

        ("queryNewRoomInfoList (p1)",
         "vivalive-voice-room", "v.v.r.queryNewRoomInfoList",
         "queryNewRoomInfoList",
         {"pageNo": 1, "pageSize": 10}),

        ("queryUserSimple (fake uid=1)",
         "user", "v.u.queryUserSimple",
         "queryUserSimple",
         {"queryUserId": "1", "queryUserAppId": cfg["app_id"]}),

        ("queryShardMallGoods",
         "vivalive-activity", "v.acti.queryShardMallGoods",
         "queryShardMallGoods",
         {"pageNum": 1, "pageSize": 30}),

        ("queryOngoingRoomRedPacket (room=0)",
         "vivalive-activity", "v.acti.queryOngoingRoomRedPacket",
         "queryOngoingRoomRedPacket",
         {"roomId": "0"}),

        ("queryGradeIntervalExp",
         "user", "v.u.queryGradeIntervalExp",
         "queryGradeIntervalExp", {}),

        ("functionAuthCheck",
         "user", "v.u.functionAuthCheck",
         "functionAuthCheck", {}),
    ]

    for (label, module, app_id_h, method, extra) in tests_public:
        r = prober.probe(label, module, app_id_h, method, extra)
        results.append(r)

    return results


def probe_auth_required(server_key: str) -> list[dict]:
    """
    يفحص endpoints تتطلب مصادقة بهوية وهمية.
    الهدف: رؤية أكواد الخطأ (هل 401 أم 200 غلط؟ هل يكشف معلومات؟).
    """
    cfg     = SERVERS[server_key]
    prober  = NikoProber(cfg, user_id="fake_probe_user", token="fake_token_xxx")
    results = []

    print(f"\n  ── [AUTH-REQUIRED PROBE] {cfg['label']} ──")

    tests_auth = [
        ("refreshUserGold (fake auth)",
         "vivalive-user", "v.u.refreshUserGold",
         "refreshUserGold", {}),

        ("queryUserReceiveRecord (fake auth)",
         "vivalive-activity", "v.acti.queryUserReceiveRecord",
         "queryUserReceiveRecord",
         {"pageNo": 1, "pageSize": 10}),

        ("queryShardInfo (fake auth)",
         "vivalive-activity", "v.acti.queryShardInfo",
         "queryShardInfo", {}),

        ("checkIn (fake auth)",
         "vivalive-activity", "v.acti.checkIn",
         "checkIn", {}),

        ("queryUserAccountInfo (fake auth)",
         "user", "v.u.queryUserAccountInfo",
         "queryUserAccountInfo", {}),

        ("queryOngoingRedPacketBoxes (fake auth)",
         "vivalive-activity", "v.acti.queryOngoingRedPacketBoxes",
         "queryOngoingRedPacketBoxes", {}),
    ]

    for (label, module, app_id_h, method, extra) in tests_auth:
        r = prober.probe(label, module, app_id_h, method, extra)
        results.append(r)

    return results


def probe_thirdauth_anon(server_key: str) -> dict:
    """
    يحاول تسجيل/تسجيل دخول مجهول عبر thirdAuth.
    accountType → نجرب عدة أنواع لمعرفة ما إذا كان هناك "guest" login.
    لا يُستخدم أي بيانات حسابات حقيقية.
    """
    cfg    = SERVERS[server_key]
    prober = NikoProber(cfg)

    print(f"\n{'─'*60}")
    print(f"  🧪 محاولة Anonymous/Guest Login على {cfg['label']}")
    print(f"{'─'*60}")

    # من NikoLoginAo.java: accountType رقم يتوافق مع نوع الدخول
    # معروف من تطبيقات مشابهة: 0=phone, 1=google, 2=facebook, 3=twitter, 4=apple, 5=guest?
    # نجرب أنواعاً محتملة مع sign وهمي
    results = []
    for acct_type in [0, 5, 6, 9, 10, 99]:
        fake_sign   = hashlib.md5(f"probe_{acct_type}".encode()).hexdigest()
        fake_device = "probe_" + uuid.uuid4().hex[:8]

        extra = {
            "accountType" : acct_type,
            "sign"        : fake_sign,
            "countryCode" : "SA",
            "deviceModel" : "ProbeDevice",
            "multiLang"   : "ar",
            "phoneState"  : "0",
        }

        r = prober.probe(
            f"thirdAuth(type={acct_type})",
            "user", "v.u.thirdAuth", "thirdAuth",
            extra,
        )
        results.append(r)

        # إذا نجح أحدهم → توقف فوراً
        if r.get("success"):
            print(f"\n  🎉 نجح تسجيل الدخول المجهول! accountType={acct_type}")
            break

    return results


def probe_game_server() -> list[dict]:
    """
    فحص سيرفر اللعبة rapi.pingrs.com (بروتوكول Bearer مختلف).
    يستخدم auth وهمي — لا بيانات حقيقية.
    """
    print(f"\n{'═'*70}")
    print(f"  🎮 فحص Game Server  →  {GAME_BASE}")
    print(f"{'═'*70}")

    session = requests.Session()
    results = []

    def game_call(path: str, body: dict, fake_uid="0", fake_token="probe_tok") -> dict:
        app_id = SERVERS["prod"]["app_id"]
        raw    = f"{app_id}@{fake_uid}@{fake_token}"
        auth   = "Bearer " + base64.b64encode(raw.encode()).decode()
        hdrs   = {
            "Authorization": auth,
            "Content-Type" : "application/json",
            "Origin"       : "https://video.takaworlds.com",
            "Referer"      : "https://video.takaworlds.com/",
            "User-Agent"   : "okhttp/4.12.0",
        }
        try:
            r = session.post(GAME_BASE + path, json=body, headers=hdrs, timeout=8)
            try:
                data = r.json()
            except Exception:
                data = {"raw": r.text[:200]}
            return {"http": r.status_code, "data": data}
        except Exception as e:
            return {"http": -1, "error": str(e)}

    # اختبارات
    game_tests = [
        ("basicConfig(cat=43)",  "game/basicConfig", {"category": 43,  "appId": SERVERS["prod"]["app_id"], "userId": "0", "version": "1", "buildVersion": "0.1.9", "lang": "ar", "uuid": uuid.uuid4().hex}),
        ("basicConfig(cat=1)",   "game/basicConfig", {"category": 1,   "appId": SERVERS["prod"]["app_id"], "userId": "0", "version": "1", "buildVersion": "0.1.9", "lang": "ar", "uuid": uuid.uuid4().hex}),
        ("basicConfig(cat=100)", "game/basicConfig", {"category": 100, "appId": SERVERS["prod"]["app_id"], "userId": "0", "version": "1", "buildVersion": "0.1.9", "lang": "ar", "uuid": uuid.uuid4().hex}),
    ]

    for (label, path, body) in game_tests:
        t0  = time.time()
        res = game_call(path, body)
        dt  = round(time.time() - t0, 2)

        http = res.get("http", -1)
        data = res.get("data", {})
        code = data.get("code", http) if isinstance(data, dict) else http
        msg  = (data.get("message", "") if isinstance(data, dict) else "")[:60]

        icon = "✅" if http == 200 else "⚠️"
        print(f"  {icon} [GameServer] {label:<35} HTTP={http} code={code} latency={dt}s  {msg}")
        if http == 200 and isinstance(data, dict) and data.get("data"):
            print(f"       📦 {str(data.get('data',''))[:120]}")

        results.append({"server": "GameServer", "name": label, "http": http, "code": code, "latency": dt, "message": msg})

    return results


def print_summary(all_results: list[dict]) -> None:
    print(f"\n{'═'*70}")
    print("  📊 ملخص الفحص الشامل")
    print(f"{'═'*70}")

    by_server: dict[str, list] = {}
    for r in all_results:
        by_server.setdefault(r["server"], []).append(r)

    for srv, recs in by_server.items():
        total   = len(recs)
        success = sum(1 for r in recs if r.get("success") or r.get("http") == 200)
        print(f"\n  [{srv}]  نجاح={success}/{total}")
        for r in recs:
            icon = "✅" if (r.get("success") or r.get("http") == 200) else "❌"
            print(f"    {icon} {r['name']:<38} code={r.get('code','?')}  {r.get('message','')[:40]}")


def main():
    parser = argparse.ArgumentParser(
        description="Niko Party Server Prober — فاحص سيرفرات بهوية مجهولة"
    )
    parser.add_argument(
        "--target",
        choices=["all", "prod", "india", "qa", "qa_india", "game"],
        default="all",
        help="السيرفر المستهدف (افتراضي: all)",
    )
    parser.add_argument(
        "--anon-login",
        action="store_true",
        help="محاولة اكتشاف نوع تسجيل دخول مجهول (thirdAuth)",
    )
    parser.add_argument(
        "--auth-probe",
        action="store_true",
        help="فحص endpoints المحمية ببيانات وهمية لرصد ثغرات المصادقة",
    )
    args = parser.parse_args()

    print(f"\n{'█'*70}")
    print(f"  🔬 Niko Party Server Prober  —  {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    print(f"  ⚠️  هوية الجهاز الوهمية: {FAKE_DEVICE_ID}")
    print(f"  🔒 لا يُستخدم أي حساب حقيقي في هذا الفحص")
    print(f"{'█'*70}")

    all_results: list[dict] = []

    targets = list(SERVERS.keys()) if args.target == "all" else [args.target]
    if args.target == "game":
        targets = []

    for t in targets:
        if t not in SERVERS:
            print(f"  ⚠️  سيرفر غير معروف: {t}")
            continue

        # فحص public endpoints
        results = probe_public_endpoints(t)
        all_results.extend(results)

        # فحص auth endpoints
        if args.auth_probe:
            results2 = probe_auth_required(t)
            all_results.extend(results2)

        # محاولة anonymous login
        if args.anon_login:
            results3 = probe_thirdauth_anon(t)
            all_results.extend(results3)

    # فحص سيرفر اللعبة
    if args.target in ("all", "game"):
        game_results = probe_game_server()
        all_results.extend(game_results)

    # ملخص
    print_summary(all_results)

    # حفظ نتائج JSON
    out_file = os.path.join(os.path.dirname(__file__), "probe_results.json")
    with open(out_file, "w", encoding="utf-8") as f:
        json.dump(
            {"timestamp": datetime.now().isoformat(), "results": all_results},
            f, ensure_ascii=False, indent=2,
        )
    print(f"\n  💾 النتائج محفوظة في: {out_file}")


if __name__ == "__main__":
    main()
