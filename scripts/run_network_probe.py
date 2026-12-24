#!/usr/bin/env python3
"""CLI utility to execute the Starlink & Local Network Diagnostic Probe."""
from __future__ import annotations

import asyncio
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.infrastructure.network.starlink_probe import StarlinkNetworkProbe


async def main() -> None:
    print("\n" + "=" * 60)
    print(" 🛰️  STARLINK & LOCAL NETWORK MULTI-EGRESS PROBE")
    print("=" * 60)

    probe = StarlinkNetworkProbe()
    report = await probe.run_full_probe()

    print("\n[+] DIAGNOSTIC SUMMARY:")
    print(f"  - Timestamp: {report.timestamp}")
    print(
        f"  - IPv4 Default Gateway: {report.default_gateway_v4 or 'Not found'}"
    )
    print(
        f"  - IPv6 Default Gateway: {report.default_gateway_v6 or 'Not found'}"
    )
    print(f"  - Public IPv4: {report.public_ipv4 or 'Hidden / Offline'}")
    print(f"  - Public IPv6: {report.public_ipv6 or 'Disabled / None'}")
    print(f"  - ISP / Organization: {report.org_or_isp or 'Unknown'}")
    print(
        f"  - Starlink ASN Verified: {'YES ✅' if report.starlink_asn_detected else 'NO ⚠️'}"
    )
    print(f"  - RECOMMENDED STRATEGY: 🎯 {report.recommended_strategy.upper()}")

    print("\n[+] DETECTED INTERFACES:")
    for iface in report.interfaces:
        if not iface.is_loopback:
            print(
                f"  * {iface.name}: UP={iface.is_up}, IPv4={iface.ipv4_addresses}, Global IPv6={iface.has_global_ipv6}"
            )

    print("\n[+] NOTES:")
    for note in report.notes:
        print(f"  • {note}")

    print("\n" + "=" * 60)
    print(f"📁 Full report saved to: {probe.report_path}")
    print("=" * 60 + "\n")


if __name__ == "__main__":
    asyncio.run(main())
