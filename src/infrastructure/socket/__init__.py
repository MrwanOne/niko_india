"""
src/infrastructure/socket/__init__.py
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
حزمة بروتوكول السوكت الثنائي والأحداث اللحظية (Phase 4).
"""

from __future__ import annotations

from src.infrastructure.socket.tea_cipher import (
    xxtea_encrypt,
    xxtea_decrypt,
    DEFAULT_TEA_KEY,
)
from src.infrastructure.socket.packet_codec import (
    PacketCodec,
    PacketStreamDecoder,
    SocketPacket,
    OP_AUTH,
    OP_AUTH_RESPONSE,
    OP_PULSE,
    OP_PULSE_RESPONSE,
    OP_PUSH_FROM_SERVER,
    OP_PUSH_RESPONSE,
)
from src.infrastructure.socket.socket_client import (
    NikoSocketClient,
    SocketState,
)

__all__ = [
    "xxtea_encrypt",
    "xxtea_decrypt",
    "DEFAULT_TEA_KEY",
    "PacketCodec",
    "PacketStreamDecoder",
    "SocketPacket",
    "NikoSocketClient",
    "SocketState",
    "OP_AUTH",
    "OP_AUTH_RESPONSE",
    "OP_PULSE",
    "OP_PULSE_RESPONSE",
    "OP_PUSH_FROM_SERVER",
    "OP_PUSH_RESPONSE",
]
