from __future__ import annotations

import asyncio
import platform
import socket
from unittest.mock import AsyncMock, patch

import pytest

from src.infrastructure.network.proxy_multiplexer import (
    LocalProxyMultiplexer,
    ProxyPortRoute,
)
from src.infrastructure.network.starlink_manager import (
    StarlinkMultiProxyService,
)
from src.infrastructure.network.starlink_probe import (
    NetworkInterfaceInfo,
    ProbeReport,
    StarlinkNetworkProbe,
)
from src.infrastructure.proxies.rotator import proxy_manager


@pytest.mark.asyncio
async def test_probe_determination_logic():
    """Verifies probe accurately recommends strategies based on detected capabilities."""
    probe = StarlinkNetworkProbe()

    # Case 1: Global IPv6 present
    report_v6 = ProbeReport(
        timestamp="2026-11-21T00:00:00Z",
        interfaces=[
            NetworkInterfaceInfo(name="wlan0", has_global_ipv6=True, is_up=True)
        ],
    )
    strategy = probe._determine_strategy(report_v6)
    assert strategy == "ipv6_multiplexing"

    # Case 2: Dual active physical interfaces → multi_interface_routing
    report_dual = ProbeReport(
        timestamp="2026-11-21T00:00:00Z",
        interfaces=[
            NetworkInterfaceInfo(name="wlan0", is_up=True),
            NetworkInterfaceInfo(name="wlan1", is_up=True),
        ],
    )
    strategy_dual = probe._determine_strategy(report_dual)
    assert strategy_dual == "multi_interface_routing"

    # Case 3: Single IPv4 fallback
    report_single = ProbeReport(
        timestamp="2026-11-21T00:00:00Z",
        interfaces=[
            NetworkInterfaceInfo(name="wlan0", is_up=True),
        ],
    )
    strategy_single = probe._determine_strategy(report_single)
    assert strategy_single == "micro_tunnels"


@pytest.mark.asyncio
async def test_probe_virtual_interface_filter():
    """Verifies that Docker/virbr/veth virtual interfaces are NOT counted as
    physical adapters, preventing false-positive 'multi_interface_routing' strategy
    when only one real physical adapter exists alongside Docker bridge(s).
    """
    probe = StarlinkNetworkProbe()

    # Realistic Linux environment: one real WiFi card + Docker + libvirt bridge
    report_mixed = ProbeReport(
        timestamp="2026-11-21T00:00:00Z",
        interfaces=[
            NetworkInterfaceInfo(name="wlo1", is_up=True),          # real WiFi
            NetworkInterfaceInfo(name="docker0", is_up=True),        # Docker bridge — virtual
            NetworkInterfaceInfo(name="virbr0", is_up=True),         # libvirt — virtual
            NetworkInterfaceInfo(name="veth3a1f", is_up=True),       # Docker veth — virtual
            NetworkInterfaceInfo(name="br-abc123", is_up=True),      # Docker net bridge — virtual
            NetworkInterfaceInfo(name="lo", is_up=True, is_loopback=True),
        ],
    )
    strategy = probe._determine_strategy(report_mixed)
    # Should fall back to micro_tunnels because only 1 physical adapter (wlo1) is active
    assert strategy == "micro_tunnels", (
        f"Expected 'micro_tunnels' but got '{strategy}'. "
        "Virtual interfaces (docker0, virbr0, veth*) must NOT be counted as physical adapters."
    )


@pytest.mark.asyncio
async def test_probe_physical_interface_detection():
    """Verifies _is_physical_interface() correctly classifies common interface names."""
    probe = StarlinkNetworkProbe()

    physical_names = ["wlan0", "wlan1", "wlo1", "wlp3s0", "eth0", "eth1",
                      "enp0s3", "enp3s0", "usb0", "eno1"]
    virtual_names = ["docker0", "virbr0", "virbr1", "veth0", "vethab12",
                     "br-abc", "vmnet0", "vboxnet0", "tun0", "tap0", "lo"]

    for name in physical_names:
        iface = NetworkInterfaceInfo(name=name, is_up=True)
        assert probe._is_physical_interface(iface) is True, (
            f"'{name}' should be classified as physical"
        )

    for name in virtual_names:
        iface = NetworkInterfaceInfo(name=name, is_up=True)
        assert probe._is_physical_interface(iface) is False, (
            f"'{name}' should be classified as virtual"
        )


@pytest.mark.asyncio
async def test_probe_platform_detection():
    """Verifies that _IS_WINDOWS flag correctly reflects the actual platform."""
    from src.infrastructure.network import starlink_probe as sp

    expected_is_windows = platform.system() == "Windows"
    assert sp._IS_WINDOWS == expected_is_windows, (
        f"Expected _IS_WINDOWS={expected_is_windows} on {platform.system()}"
    )


@pytest.mark.asyncio
async def test_proxy_multiplexer_lifecycle():
    """Verifies that the proxy multiplexer starts listeners, registers routes, and stops cleanly."""
    base_port = 20880
    multiplexer = LocalProxyMultiplexer(
        base_port=base_port, num_ports=3, host="127.0.0.1"
    )

    try:
        await multiplexer.start()
        assert multiplexer._is_running is True
        assert len(multiplexer.servers) == 3
        assert len(multiplexer.routes) == 3

        urls = multiplexer.get_proxy_urls()
        assert len(urls) == 3
        assert f"http://127.0.0.1:{base_port + 1}" in urls

        stats = multiplexer.get_stats()
        assert stats["is_running"] is True
        assert stats["total_ports"] == 3
        assert stats["active_ports"] == 3
    finally:
        await multiplexer.stop()
        assert multiplexer._is_running is False
        assert len(multiplexer.servers) == 0


@pytest.mark.asyncio
async def test_proxy_connect_tunneling():
    """Verifies that an HTTPS CONNECT request through the local proxy successfully establishes a tunnel."""
    # 1. Start a dummy echo remote server
    remote_received = bytearray()

    async def handle_remote(
        reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ):
        data = await reader.read(1024)
        remote_received.extend(data)
        writer.write(b"HTTP/1.1 200 OK\r\nContent-Length: 5\r\n\r\nHELLO")
        await writer.drain()
        writer.close()
        await writer.wait_closed()

    remote_server = await asyncio.start_server(
        handle_remote, "127.0.0.1", 20899
    )

    # 2. Start proxy multiplexer
    proxy_port = 20890
    multiplexer = LocalProxyMultiplexer(
        base_port=proxy_port - 1, num_ports=1, host="127.0.0.1"
    )
    await multiplexer.start()

    try:
        # 3. Connect client to local proxy and issue CONNECT to remote server
        client_reader, client_writer = await asyncio.open_connection(
            "127.0.0.1", proxy_port
        )
        connect_req = f"CONNECT 127.0.0.1:20899 HTTP/1.1\r\nHost: 127.0.0.1:20899\r\n\r\n".encode()
        client_writer.write(connect_req)
        await client_writer.drain()

        # Read proxy confirmation
        response = await client_reader.readline()
        assert b"200 Connection Established" in response

        # Empty line
        await client_reader.readline()

        # Send payload through the tunnel
        client_writer.write(b"PING_DATA")
        await client_writer.drain()

        # Read remote response back through the tunnel
        remote_resp = await client_reader.read(1024)
        assert b"HELLO" in remote_resp
        assert remote_received == b"PING_DATA"

        client_writer.close()
        await client_writer.wait_closed()

        # Verify route stats updated
        route = multiplexer.routes[proxy_port]
        assert route.total_requests >= 1
        assert route.total_bytes_sent > 0
        assert route.total_bytes_received > 0

    finally:
        await multiplexer.stop()
        remote_server.close()
        await remote_server.wait_closed()


@pytest.mark.asyncio
async def test_starlink_service_orchestration():
    """Verifies end-to-end orchestration of probe, multiplexer, and bot proxy registration."""
    service = StarlinkMultiProxyService(base_port=20900, num_ports=2)

    # Mock probe to avoid external network calls during unit test
    fake_report = ProbeReport(
        timestamp="2026-11-21T00:00:00Z",
        interfaces=[NetworkInterfaceInfo(name="lo", is_up=True)],
        public_ipv4="100.64.1.20",
        starlink_asn_detected=True,
        recommended_strategy="micro_tunnels",
    )

    with patch.object(
        service.probe, "run_full_probe", AsyncMock(return_value=fake_report)
    ):
        result = await service.initialize_and_start(
            bot_names=["bot_alpha", "bot_beta"]
        )

        try:
            assert result["status"] == "active"
            assert result["starlink_detected"] is True
            assert "bot_alpha" in result["bot_proxies"]
            assert "bot_beta" in result["bot_proxies"]
            assert result["bot_proxies"]["bot_alpha"] == "http://127.0.0.1:20901"
            assert result["bot_proxies"]["bot_beta"] == "http://127.0.0.1:20902"

            # Check that proxy_manager registered them
            p_alpha = proxy_manager.get_proxy_url("bot_alpha")
            assert p_alpha == "http://127.0.0.1:20901"

            # Check status report
            status = service.get_status()
            assert status["is_running"] is True
            assert status["multiplexer_stats"]["total_ports"] == 2

        finally:
            await service.stop()
            assert service._is_running is False
