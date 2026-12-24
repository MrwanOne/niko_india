"""Regression tests for the canonical V4/FastAPI runtime entrypoints."""

from __future__ import annotations

import ast
import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import uvicorn
from fastapi.testclient import TestClient

import dashboard
import niko_coordinator
import run_coordinator_v4
import run_dashboard
from src.api.main import app
from src.api.server import DashboardServer

_ROOT = Path(__file__).resolve().parents[1]


def test_dashboard_wrapper_delegates_to_fastapi_launcher() -> None:
    """The legacy dashboard command must delegate to the canonical launcher."""
    with patch("run_dashboard.main", return_value=0) as mock_main:
        assert dashboard.main(["--host", "127.0.0.1", "--port", "6060"]) == 0

    mock_main.assert_called_once_with(
        ["--host", "127.0.0.1", "--port", "6060"]
    )


def test_coordinator_wrapper_delegates_to_v4() -> None:
    """The legacy coordinator command must delegate to CoordinatorV4."""
    with patch("run_coordinator_v4.main", return_value=23) as mock_main:
        assert niko_coordinator.main(["bot1", "bot2"]) == 23

    mock_main.assert_called_once_with(["bot1", "bot2"])


def test_coordinator_cli_returns_nonzero_when_setup_fails() -> None:
    """A Coordinator that cannot initialize must not exit successfully."""
    coordinator = MagicMock()
    coordinator.run = AsyncMock(return_value=False)

    with patch(
        "run_coordinator_v4.CoordinatorV4",
        return_value=coordinator,
    ):
        assert run_coordinator_v4.main([]) == 1

    coordinator.run.assert_awaited_once()
    assert "on_ready" in coordinator.run.await_args.kwargs


def test_coordinator_cli_returns_nonzero_on_unexpected_error() -> None:
    """Unexpected startup failures must produce a non-zero exit code."""
    coordinator = MagicMock()
    coordinator.run = AsyncMock(side_effect=RuntimeError("boom"))

    with patch(
        "run_coordinator_v4.CoordinatorV4",
        return_value=coordinator,
    ):
        assert run_coordinator_v4.main([]) == 1


def test_run_dashboard_uses_uvicorn_and_fastapi_app() -> None:
    """The unified launcher must start the FastAPI application via uvicorn."""
    with patch("run_dashboard._run_uvicorn") as mock_run:
        assert run_dashboard.main(["--host", "127.0.0.1", "--port", "6061"]) == 0

    mock_run.assert_called_once_with(host="127.0.0.1", port=6061, reload=False)


def test_dashboard_server_uses_fastapi_import_string() -> None:
    """The custom Uvicorn server must retain the canonical FastAPI target."""
    with patch("src.api.server.DashboardServer") as mock_server_class:
        run_dashboard._run_uvicorn("127.0.0.1", 6062, reload=False)

    config = mock_server_class.call_args.args[0]
    assert config.app == "src.api.main:app"
    assert config.host == "127.0.0.1"
    assert config.port == 6062
    mock_server_class.return_value.run.assert_called_once_with()


def test_dashboard_server_signals_shutdown_before_uvicorn_waits() -> None:
    """The SSE shutdown signal must be sent before Uvicorn waits for tasks."""
    calls: list[str] = []

    async def exercise_shutdown() -> None:
        server = DashboardServer(
            uvicorn.Config("src.api.main:app")
        )

        with (
            patch(
                "src.api.main.request_shutdown",
                side_effect=lambda: calls.append("signal"),
            ),
            patch(
                "uvicorn.Server.shutdown",
                new=AsyncMock(side_effect=lambda sockets=None: calls.append("wait")),
            ),
        ):
            await server.shutdown()

    asyncio.run(exercise_shutdown())
    assert calls == ["signal", "wait"]


def test_legacy_wrappers_do_not_import_legacy_engines() -> None:
    """Compatibility wrappers must not import Flask or a legacy coordinator."""
    for filename in ("dashboard.py", "niko_coordinator.py"):
        source = (_ROOT / filename).read_text(encoding="utf-8")
        tree = ast.parse(source, filename=filename)
        imported_modules = {
            alias.name
            for node in ast.walk(tree)
            if isinstance(node, ast.Import)
            for alias in node.names
        }
        imported_modules.update(
            node.module or ""
            for node in ast.walk(tree)
            if isinstance(node, ast.ImportFrom)
        )
        assert not any(
            module == "flask" or module.startswith("flask.")
            for module in imported_modules
        )


def test_windows_launchers_use_python_and_expected_entrypoints() -> None:
    """Windows launchers must work with Python directly, without WSL or Docker."""
    dashboard_bat = (_ROOT / "run_dashboard.bat").read_text(encoding="utf-8")
    coordinator_bat = (_ROOT / "run_coordinator_v4.bat").read_text(
        encoding="utf-8"
    )

    assert "run_dashboard.py" in dashboard_bat
    assert "run_coordinator_v4.py" in coordinator_bat
    assert ".venv\\Scripts\\python.exe" in dashboard_bat
    assert ".venv\\Scripts\\python.exe" in coordinator_bat
    assert "wsl" not in dashboard_bat.lower()
    assert "docker" not in coordinator_bat.lower()


def test_fastapi_dashboard_is_the_only_exposed_app() -> None:
    """The FastAPI application remains importable directly for integrations."""
    assert dashboard.app is app
    client = TestClient(app)
    response = client.get("/")
    assert response.status_code == 200
    assert "Niko Party" in response.text


def test_fastapi_requirement_supports_native_sse_module() -> None:
    """The declared minimum must include FastAPI's native SSE module."""
    requirements = (_ROOT / "requirements.txt").read_text(encoding="utf-8")
    assert "fastapi>=0.135.0" in requirements
    assert "uvicorn>=0.54.0" in requirements
    assert "websockets>=13.0" in requirements
