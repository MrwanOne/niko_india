from __future__ import annotations

import asyncio
import json
import os
import platform
import socket
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from src.utils.logger import logger

# ── دعم متعدد الأنظمة (Windows / Linux / macOS) ──────────────────────────────
_IS_WINDOWS = platform.system() == "Windows"


@dataclass
class NetworkInterfaceInfo:
    name: str
    ipv4_addresses: List[str] = field(default_factory=list)
    ipv6_addresses: List[str] = field(default_factory=list)
    is_up: bool = False
    is_loopback: bool = False
    has_global_ipv6: bool = False


@dataclass
class ProbeReport:
    timestamp: str
    interfaces: List[NetworkInterfaceInfo] = field(default_factory=list)
    default_gateway_v4: Optional[str] = None
    default_gateway_v6: Optional[str] = None
    public_ipv4: Optional[str] = None
    public_ipv6: Optional[str] = None
    starlink_asn_detected: bool = False
    org_or_isp: Optional[str] = None
    recommended_strategy: str = "single_egress"
    status: str = "ok"
    notes: List[str] = field(default_factory=list)


class StarlinkNetworkProbe:
    """Probes the host network environment to detect Starlink, Dual-WAN,

    and IPv6 capabilities for multi-egress proxy creation.
    """

    def __init__(self, report_path: Optional[str] = None) -> None:
        self.report_path = (
            Path(report_path)
            if report_path
            else Path("config/network_probe_report.json")
        )

    async def run_full_probe(self) -> ProbeReport:
        """Executes all probing steps and generates a diagnostic report."""
        logger.info("StarlinkProbe: Starting full network environment diagnosis...")
        import datetime

        report = ProbeReport(
            timestamp=datetime.datetime.now(datetime.timezone.utc).isoformat()
        )

        # 1. Discover local network interfaces
        report.interfaces = await self._discover_interfaces()

        # 2. Discover default gateways
        report.default_gateway_v4, report.default_gateway_v6 = (
            await self._discover_gateways()
        )

        # 3. Discover Public IPs and ASN info (IPv4 and IPv6)
        report.public_ipv4, report.org_or_isp, report.starlink_asn_detected = (
            await self._discover_public_ipv4()
        )
        report.public_ipv6 = await self._discover_public_ipv6()

        # 4. Formulate the recommended multi-proxy strategy
        report.recommended_strategy = self._determine_strategy(report)

        # 5. Save the report to disk
        self._save_report(report)
        logger.info(
            f"StarlinkProbe: Completed. Recommended strategy: {report.recommended_strategy}"
        )
        return report

    async def _discover_interfaces(self) -> List[NetworkInterfaceInfo]:
        """Discovers network interfaces and their IP allocations.

        Supports both Linux (via `ip -j addr`) and Windows (via `ipconfig`).
        """
        interfaces: List[NetworkInterfaceInfo] = []

        try:
            if _IS_WINDOWS:
                interfaces = await self._discover_interfaces_windows()
            else:
                interfaces = await self._discover_interfaces_linux()
        except Exception as e:
            logger.warning(f"StarlinkProbe: Error discovering interfaces: {e}")

        return interfaces

    async def _discover_interfaces_linux(self) -> List[NetworkInterfaceInfo]:
        """Linux interface discovery via `ip -j addr`."""
        interfaces: List[NetworkInterfaceInfo] = []
        proc = await asyncio.create_subprocess_shell(
            "ip -j addr show 2>/dev/null || ip addr show",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await proc.communicate()
        output = stdout.decode("utf-8", errors="ignore").strip()

        if output.startswith("["):
            data = json.loads(output)
            for item in data:
                name = item.get("ifname", "unknown")
                flags = item.get("flags", [])
                is_up = "UP" in flags
                is_loopback = "LOOPBACK" in flags
                ipv4_list, ipv6_list = [], []
                has_global_v6 = False
                for addr_info in item.get("addr_info", []):
                    fam = addr_info.get("family")
                    local_ip = addr_info.get("local")
                    scope = addr_info.get("scope")
                    if fam == "inet" and local_ip:
                        ipv4_list.append(local_ip)
                    elif fam == "inet6" and local_ip:
                        ipv6_list.append(local_ip)
                        if scope == "global" and not local_ip.startswith("fe80"):
                            has_global_v6 = True
                interfaces.append(
                    NetworkInterfaceInfo(
                        name=name,
                        ipv4_addresses=ipv4_list,
                        ipv6_addresses=ipv6_list,
                        is_up=is_up,
                        is_loopback=is_loopback,
                        has_global_ipv6=has_global_v6,
                    )
                )
        else:
            # basic fallback
            interfaces.append(
                NetworkInterfaceInfo(name="default_eth", ipv4_addresses=["127.0.0.1"], is_up=True)
            )
        return interfaces

    async def _discover_interfaces_windows(self) -> List[NetworkInterfaceInfo]:
        """Windows interface discovery via socket + ipconfig fallback."""
        interfaces: List[NetworkInterfaceInfo] = []
        try:
            import socket as _socket
            hostname = _socket.gethostname()
            addrs = _socket.getaddrinfo(hostname, None)
            seen = set()
            for addr in addrs:
                ip = addr[4][0]
                if ip in seen:
                    continue
                seen.add(ip)
                is_v6 = ":" in ip
                has_global_v6 = is_v6 and not ip.startswith("fe80") and not ip.startswith("::1")
                interfaces.append(
                    NetworkInterfaceInfo(
                        name="adapter",
                        ipv4_addresses=[] if is_v6 else [ip],
                        ipv6_addresses=[ip] if is_v6 else [],
                        is_up=True,
                        is_loopback=ip in ("127.0.0.1", "::1"),
                        has_global_ipv6=has_global_v6,
                    )
                )
        except Exception as e:
            logger.warning(f"StarlinkProbe: Windows interface discovery error: {e}")
        return interfaces

    async def _discover_gateways(
        self,
    ) -> tuple[Optional[str], Optional[str]]:
        """Finds default IPv4 and IPv6 gateways. Cross-platform (Linux/Windows)."""
        gw_v4 = None
        gw_v6 = None
        try:
            if _IS_WINDOWS:
                # Windows: use `route print` or `ipconfig`
                proc = await asyncio.create_subprocess_shell(
                    "route print 0.0.0.0",
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                stdout, _ = await proc.communicate()
                for line in stdout.decode(errors="ignore").splitlines():
                    parts = line.split()
                    if len(parts) >= 3 and parts[0] == "0.0.0.0" and parts[1] == "0.0.0.0":
                        gw_v4 = parts[2]
                        break
            else:
                proc = await asyncio.create_subprocess_shell(
                    "ip route show default",
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                stdout, _ = await proc.communicate()
                for line in stdout.decode().strip().splitlines():
                    parts = line.split()
                    if "via" in parts:
                        idx = parts.index("via")
                        if idx + 1 < len(parts):
                            gw_v4 = parts[idx + 1]
                            break

                proc_v6 = await asyncio.create_subprocess_shell(
                    "ip -6 route show default",
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                )
                stdout_v6, _ = await proc_v6.communicate()
                for line in stdout_v6.decode().strip().splitlines():
                    parts = line.split()
                    if "via" in parts:
                        idx = parts.index("via")
                        if idx + 1 < len(parts):
                            gw_v6 = parts[idx + 1]
                            break
        except Exception as e:
            logger.warning(f"StarlinkProbe: Error discovering gateways: {e}")

        return gw_v4, gw_v6

    async def _discover_public_ipv4(
        self,
    ) -> tuple[Optional[str], Optional[str], bool]:
        """Resolves public IPv4 and ISP/ASN information via lightweight DNS/HTTP check."""
        pub_ip = None
        isp_org = None
        is_starlink = False

        endpoints = [
            "https://api.ipify.org",
            "https://icanhazip.com",
            "https://ifconfig.me/ip",
        ]

        try:
            import httpx
            async with httpx.AsyncClient(timeout=4.0) as client:
                for ep in endpoints:
                    try:
                        resp = await client.get(ep)
                        if resp.status_code == 200:
                            pub_ip = resp.text.strip()
                            break
                    except Exception:
                        continue

                # Check ISP info if IP was found
                if pub_ip:
                    try:
                        resp = await client.get(f"https://ipinfo.io/{pub_ip}/json", timeout=4.0)
                        if resp.status_code == 200:
                            data = resp.json()
                            org = data.get("org", "") or data.get("hostname", "")
                            isp_org = str(org)
                            if any(s in isp_org.lower() for s in ["starlink", "spacex", "as14593"]):
                                is_starlink = True
                    except Exception:
                        pass
        except ImportError:
            # Fallback to requests if httpx is not installed
            import requests

            def _sync_fetch() -> tuple[Optional[str], Optional[str], bool]:
                _ip = None
                _isp = None
                _is_sl = False
                for ep in endpoints:
                    try:
                        r = requests.get(ep, timeout=4.0)
                        if r.status_code == 200:
                            _ip = r.text.strip()
                            break
                    except Exception:
                        continue
                if _ip:
                    try:
                        r = requests.get(f"https://ipinfo.io/{_ip}/json", timeout=4.0)
                        if r.status_code == 200:
                            d = r.json()
                            org = d.get("org", "") or d.get("hostname", "")
                            _isp = str(org)
                            if any(s in _isp.lower() for s in ["starlink", "spacex", "as14593"]):
                                _is_sl = True
                    except Exception:
                        pass
                return _ip, _isp, _is_sl

            pub_ip, isp_org, is_starlink = await asyncio.to_thread(_sync_fetch)


        return pub_ip, isp_org, is_starlink

    async def _discover_public_ipv6(self) -> Optional[str]:
        """Checks if outbound IPv6 is functional and retrieves public IPv6."""
        endpoints = [
            "https://api64.ipify.org",
            "https://icanhazip.com",
        ]
        try:
            import httpx
            async with httpx.AsyncClient(timeout=3.0) as client:
                for ep in endpoints:
                    try:
                        resp = await client.get(ep)
                        if resp.status_code == 200:
                            val = resp.text.strip()
                            if ":" in val:  # Confirm IPv6 format
                                return val
                    except Exception:
                        continue
        except ImportError:
            import requests

            def _sync_fetch() -> Optional[str]:
                for ep in endpoints:
                    try:
                        r = requests.get(ep, timeout=3.0)
                        if r.status_code == 200:
                            val = r.text.strip()
                            if ":" in val:
                                return val
                    except Exception:
                        continue
                return None

            return await asyncio.to_thread(_sync_fetch)
        return None

    # ── قوائم بادئات أسماء الواجهات الافتراضية (يتم استبعادها من الحساب) ──
    _VIRTUAL_IFACE_PREFIXES: tuple[str, ...] = (
        "docker",
        "virbr",
        "veth",
        "br-",
        "vmnet",
        "vboxnet",
        "tun",
        "tap",
        "lo",
    )

    def _is_physical_interface(self, iface: NetworkInterfaceInfo) -> bool:
        """Returns True only if the interface is a real physical/wireless adapter.

        Filters out Docker bridges, libvirt bridges, VPN taps, loopback, etc.
        This prevents false-positive 'multi_interface_routing' strategy selection
        when the second interface is a virtual/software bridge.
        """
        name_lower = iface.name.lower()
        return not any(
            name_lower.startswith(prefix) for prefix in self._VIRTUAL_IFACE_PREFIXES
        )

    def _determine_strategy(self, report: ProbeReport) -> str:
        """Determines the best multi-proxy strategy based on network capabilities:

        1. 'ipv6_multiplexing': If global IPv6 is functional (Starlink /56 or /64 prefix)
        2. 'multi_interface_routing': If ≥2 real (non-virtual) physical adapters are UP
           (e.g. dual-WAN: wlan0 + wlan1 or eth0 + wlan0)
        3. 'micro_tunnels': Fallback — single IPv4 egress, isolated TCP sessions via
           local CONNECT proxy ports
        """
        has_v6 = any(
            iface.has_global_ipv6 for iface in report.interfaces
        ) or bool(report.public_ipv6)

        if has_v6:
            report.notes.append(
                "Starlink IPv6 detected: Infinite public routable IPv6 pool available."
            )
            return "ipv6_multiplexing"

        # Count only real physical interfaces, not Docker/virbr/veth/tap bridges
        physical_up = [
            i for i in report.interfaces
            if i.is_up and not i.is_loopback and self._is_physical_interface(i)
        ]
        if len(physical_up) >= 2:
            iface_names = ", ".join(i.name for i in physical_up)
            report.notes.append(
                f"Multiple active physical interfaces detected ({iface_names}): "
                "Dual-WAN / dual-dish routing available."
            )
            return "multi_interface_routing"

        report.notes.append(
            "Single IPv4 egress detected. Using Local Micro-Tunneling Multiplexer (SMEP)."
        )
        return "micro_tunnels"

    def _save_report(self, report: ProbeReport) -> None:
        """Writes report to file for consumption by the proxy multiplexer."""
        try:
            self.report_path.parent.mkdir(parents=True, exist_ok=True)
            with open(self.report_path, "w", encoding="utf-8") as f:
                json.dump(asdict(report), f, indent=2, ensure_ascii=False)
            logger.info(f"StarlinkProbe: Report saved to {self.report_path}")
        except Exception as e:
            logger.error(f"StarlinkProbe: Failed to save report: {e}")
