from __future__ import annotations

import asyncio
import platform
import socket
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Tuple

from src.utils.logger import logger

_IS_WINDOWS = platform.system() == "Windows"

# ── ثوابت الأمان والأداء ──────────────────────────────────────────────────────
# حد أقصى لزمن انتظار الاتصال بالوجهة (ثوانٍ) — يمنع تعليق الجلسات
_CONNECT_TIMEOUT_S: float = 10.0
# حجم مخزن القراءة (bytes) — مثالي لطلبات API الصغيرة والمتوسطة
_BUFFER_SIZE: int = 65536


@dataclass
class ProxyPortRoute:
    """Represents a local proxy port and its assigned outbound routing parameters."""

    port: int
    outbound_ip: Optional[str] = None
    outbound_interface: Optional[str] = None
    account_uid: Optional[str] = None
    is_active: bool = True
    total_requests: int = 0
    total_bytes_sent: int = 0
    total_bytes_received: int = 0
    last_error: Optional[str] = None


class LocalProxyMultiplexer:
    """A lightweight, high-performance asynchronous HTTP/CONNECT proxy multiplexer.

    Creates multiple local proxy endpoints on 127.0.0.1 (e.g. 10801..10810) and
    routes traffic through isolated source IPs, IPv6 addresses, or interfaces.
    """

    def __init__(
        self,
        base_port: int = 10800,
        num_ports: int = 4,
        host: str = "127.0.0.1",
        routes_config: Optional[List[Dict[str, Any]]] = None,
    ) -> None:
        self.host = host
        self.base_port = base_port
        self.num_ports = num_ports
        self.routes: Dict[int, ProxyPortRoute] = {}
        self.servers: List[asyncio.Server] = []
        self._active_writers: set[asyncio.StreamWriter] = set()
        self._is_running = False

        self._init_routes(routes_config)

    def _init_routes(
        self, routes_config: Optional[List[Dict[str, Any]]] = None
    ) -> None:
        """Initializes the port routing map."""
        if routes_config:
            for item in routes_config:
                p = int(item["port"])
                self.routes[p] = ProxyPortRoute(
                    port=p,
                    outbound_ip=item.get("outbound_ip"),
                    outbound_interface=item.get("outbound_interface"),
                    account_uid=item.get("account_uid"),
                )
        else:
            for i in range(1, self.num_ports + 1):
                p = self.base_port + i
                self.routes[p] = ProxyPortRoute(port=p)

    async def start(self) -> None:
        """Starts all local proxy port listeners concurrently."""
        if self._is_running:
            return

        logger.info(
            f"ProxyMultiplexer: Starting {len(self.routes)} proxy endpoints on {self.host}..."
        )
        self._is_running = True

        for port, route in self.routes.items():
            try:
                server = await asyncio.start_server(
                    self._create_client_handler(port),
                    self.host,
                    port,
                    reuse_address=True,
                )
                self.servers.append(server)
                logger.info(
                    f"ProxyMultiplexer: Listener active on http://{self.host}:{port} "
                    f"[Outbound IP: {route.outbound_ip or 'Default'}, IF: {route.outbound_interface or 'Auto'}]"
                )
            except Exception as e:
                logger.error(
                    f"ProxyMultiplexer: Failed to bind port {port}: {e}"
                )
                route.is_active = False
                route.last_error = str(e)

    async def stop(self) -> None:
        """Stops all proxy servers gracefully without hanging."""
        self._is_running = False

        # 1. إغلاق كافة قنوات الاتصال والأنفاق المفتوحة فوراً
        for writer in list(self._active_writers):
            try:
                writer.close()
            except Exception:
                pass
        self._active_writers.clear()

        # 2. إغلاق مستمعي المنافذ مع مهلة قصيرة لمنع أي تعليق
        for server in self.servers:
            server.close()
            try:
                await asyncio.wait_for(server.wait_closed(), timeout=1.0)
            except (asyncio.TimeoutError, Exception):
                pass
        self.servers.clear()
        logger.info("ProxyMultiplexer: All proxy listeners stopped.")

    def get_proxy_urls(self) -> List[str]:
        """Returns a list of active proxy URLs for inclusion into bot pool configuration."""
        return [
            f"http://{self.host}:{p}"
            for p, r in self.routes.items()
            if r.is_active
        ]

    def get_stats(self) -> Dict[str, Any]:
        """Returns diagnostic statistics for all multiplexer ports."""
        return {
            "is_running": self._is_running,
            "total_ports": len(self.routes),
            "active_ports": len([r for r in self.routes.values() if r.is_active]),
            "routes": {
                p: {
                    "account_uid": r.account_uid,
                    "outbound_ip": r.outbound_ip,
                    "total_requests": r.total_requests,
                    "is_active": r.is_active,
                }
                for p, r in self.routes.items()
            },
        }

    def _create_client_handler(self, port: int):
        async def handler(
            reader: asyncio.StreamReader, writer: asyncio.StreamWriter
        ) -> None:
            await self._handle_client_connection(port, reader, writer)

        return handler

    async def _handle_client_connection(
        self,
        local_port: int,
        client_reader: asyncio.StreamReader,
        client_writer: asyncio.StreamWriter,
    ) -> None:
        """Handles inbound HTTP or HTTP-CONNECT proxy requests from bot clients."""
        self._active_writers.add(client_writer)
        route = self.routes.get(local_port)
        if not route:
            self._active_writers.discard(client_writer)
            client_writer.close()
            return

        route.total_requests += 1

        try:
            # Read the initial HTTP request line
            line = await client_reader.readline()
            if not line:
                client_writer.close()
                return

            req_line = line.decode("latin1", errors="ignore").strip()
            parts = req_line.split()
            if len(parts) < 2:
                client_writer.close()
                return

            method, target = parts[0].upper(), parts[1]

            if method == "CONNECT":
                # HTTPS Tunneling
                await self._handle_connect_tunnel(
                    route, target, client_reader, client_writer
                )
            else:
                # Standard HTTP Proxying
                await self._handle_plain_http(
                    route, req_line, client_reader, client_writer
                )

        except asyncio.CancelledError:
            pass
        except Exception as e:
            route.last_error = str(e)
        finally:
            self._active_writers.discard(client_writer)
            try:
                client_writer.close()
                await client_writer.wait_closed()
            except Exception:
                pass

    async def _handle_connect_tunnel(
        self,
        route: ProxyPortRoute,
        target: str,
        client_reader: asyncio.StreamReader,
        client_writer: asyncio.StreamWriter,
    ) -> None:
        """Establishes a raw bidirectional TCP tunnel for HTTPS (CONNECT target:port)."""
        # Parse host and port
        if ":" in target:
            dest_host, dest_port_str = target.split(":", 1)
            dest_port = int(dest_port_str)
        else:
            dest_host, dest_port = target, 443

        # Discard remaining incoming headers until blank line
        while True:
            header_line = await client_reader.readline()
            if not header_line or header_line in (b"\r\n", b"\n"):
                break

        # Connect to destination with source IP/interface binding
        dest_reader, dest_writer = await self._open_bound_connection(
            dest_host, dest_port, route
        )

        # Send HTTP 200 Connection Established to client
        client_writer.write(b"HTTP/1.1 200 Connection Established\r\n\r\n")
        await client_writer.drain()

        # Bidirectional relay
        await asyncio.gather(
            self._pipe(
                client_reader,
                dest_writer,
                route,
                direction="client_to_remote",
            ),
            self._pipe(
                dest_reader,
                client_writer,
                route,
                direction="remote_to_client",
            ),
            return_exceptions=True,
        )

    async def _handle_plain_http(
        self,
        route: ProxyPortRoute,
        initial_line: str,
        client_reader: asyncio.StreamReader,
        client_writer: asyncio.StreamWriter,
    ) -> None:
        """Handles plain HTTP requests (rare for modern HTTPS, but supported)."""
        # Read all headers
        headers_lines = [initial_line.encode("latin1") + b"\r\n"]
        while True:
            line = await client_reader.readline()
            if not line:
                break
            headers_lines.append(line)
            if line in (b"\r\n", b"\n"):
                break

        # Parse target host from URL or Host header
        parts = initial_line.split()
        url = parts[1]
        dest_port = 80
        dest_host = "127.0.0.1"

        if url.startswith("http://"):
            from urllib.parse import urlparse

            parsed = urlparse(url)
            dest_host = parsed.hostname or "127.0.0.1"
            dest_port = parsed.port or 80

        dest_reader, dest_writer = await self._open_bound_connection(
            dest_host, dest_port, route
        )

        # Forward request headers
        dest_writer.writelines(headers_lines)
        await dest_writer.drain()

        # Pipe remaining body and response
        await asyncio.gather(
            self._pipe(client_reader, dest_writer, route),
            self._pipe(dest_reader, client_writer, route),
            return_exceptions=True,
        )

    async def _open_bound_connection(
        self, dest_host: str, dest_port: int, route: ProxyPortRoute
    ) -> Tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        """Opens an outbound TCP socket bound to the designated source IP or interface.

        Applies connection timeout to prevent hanging sessions.
        On Linux, optionally binds to a specific interface (SO_BINDTODEVICE).
        On Windows, uses local_addr binding only (SO_BINDTODEVICE unavailable).
        """
        local_addr = None
        if route.outbound_ip:
            local_addr = (route.outbound_ip, 0)

        # Build coroutine and wrap with timeout
        connect_coro = asyncio.open_connection(
            host=dest_host,
            port=dest_port,
            local_addr=local_addr,
        )

        try:
            reader, writer = await asyncio.wait_for(
                connect_coro, timeout=_CONNECT_TIMEOUT_S
            )
        except asyncio.TimeoutError:
            route.last_error = f"Connection to {dest_host}:{dest_port} timed out"
            raise ConnectionError(route.last_error)

        # Linux only: bind to a specific network interface if specified
        if not _IS_WINDOWS and route.outbound_interface:
            try:
                sock = writer.transport.get_extra_info("socket")
                if sock:
                    sock.setsockopt(
                        socket.SOL_SOCKET,
                        25,  # SO_BINDTODEVICE
                        route.outbound_interface.encode()[:15],
                    )
            except Exception as e:
                logger.warning(
                    f"ProxyMultiplexer: SO_BINDTODEVICE failed for "
                    f"{route.outbound_interface}: {e}"
                )

        return reader, writer

    async def _pipe(
        self,
        reader: asyncio.StreamReader,
        writer: asyncio.StreamWriter,
        route: ProxyPortRoute,
        direction: str = "transfer",
    ) -> None:
        """Transfers raw bytes between two streams until EOF.

        Uses _BUFFER_SIZE constant for efficient memory usage.
        Silently absorbs expected connection-close errors (ConnectionResetError etc.).
        """
        try:
            while not reader.at_eof():
                data = await reader.read(_BUFFER_SIZE)
                if not data:
                    break
                writer.write(data)
                await writer.drain()
                if direction == "client_to_remote":
                    route.total_bytes_sent += len(data)
                else:
                    route.total_bytes_received += len(data)
        except (ConnectionResetError, BrokenPipeError, asyncio.IncompleteReadError):
            # طبيعي عند إغلاق الاتصال من طرف السيرفر أو العميل
            pass
        except Exception:
            pass
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass
