"""
tests/test_vps_proxies.py — اختبارات بروكسيات الـ VPS ووضع الحماية الصارم (P4-4)
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
التحقق من عمل وضع Strict Mode / Kill-Switch وفحص استقرار وزمن استجابة البروكسيات.
"""

from __future__ import annotations

import pytest
from unittest.mock import patch, MagicMock

from src.infrastructure.proxies.rotator import (
    ProxyManager,
    ProxyConfig,
    StrictProxyViolationError,
)


class TestVPSStickyProxies:
    """اختبارات عزل البروكسيات ووضع الحماية الصارم."""

    def test_strict_mode_blocks_unconfigured_account(self) -> None:
        """اختبار أن strict_mode يمنع الاتصال المباشر ويرمي StrictProxyViolationError."""
        manager = ProxyManager()
        manager._enabled = True
        manager._strict_mode = True
        manager._default_proxy = ""
        manager._bot_proxies = {}

        with pytest.raises(StrictProxyViolationError):
            manager.get_proxy_config("bot_unprotected")

    def test_strict_mode_allows_assigned_proxy(self) -> None:
        """اختبار أن الحساب الذي يمتلك بروكسياً مخصصاً يمر بنجاح حتى في strict_mode."""
        manager = ProxyManager()
        manager._enabled = True
        manager._strict_mode = True
        manager._bot_proxies = {"bot_safe": "http://user:pass@1.2.3.4:8080"}

        cfg = manager.get_proxy_config("bot_safe")
        assert cfg.url == "http://user:pass@1.2.3.4:8080"
        assert not cfg.is_direct

    @pytest.mark.anyio
    async def test_proxy_health_check_mock_failure(self) -> None:
        """اختبار فحص بروكسي غير متصل يرجع فشلاً مع رسالة الخطأ وزمن الاستجابة."""
        ok, latency, err = await ProxyManager.check_proxy_health("http://127.0.0.1:54321", timeout=0.1)
        assert ok is False
        assert latency >= 0.0
        assert len(err) > 0

    @pytest.mark.anyio
    async def test_proxy_health_check_mock_success(self) -> None:
        """اختبار محاكاة فحص بروكسي ناجح."""
        mock_resp = MagicMock()
        mock_resp.status_code = 200

        with patch("curl_cffi.requests.get", return_value=mock_resp):
            ok, latency, msg = await ProxyManager.check_proxy_health("http://proxy.vps:8080", timeout=1.0)
            assert ok is True
            assert "HTTP 200" in msg
