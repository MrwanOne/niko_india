#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Compatibility wrapper directing legacy dashboard commands to FastAPI."""

from __future__ import annotations

import argparse
from collections.abc import Sequence

from src.api.main import app

__all__ = ["app", "main"]


def main(argv: Sequence[str] | None = None) -> int:
    """Run the canonical FastAPI dashboard without importing Flask."""
    parser = argparse.ArgumentParser(
        description="Legacy dashboard wrapper — delegates to the FastAPI dashboard",
    )
    parser.add_argument("--host", default=None, help="عنوان الاستماع")
    parser.add_argument("--port", type=int, default=None, help="رقم المنفذ")
    parser.add_argument(
        "--debug",
        action="store_true",
        help="وضع التطوير (mapped to uvicorn --reload)",
    )
    args = parser.parse_args(argv)

    print("ℹ️ dashboard.py is deprecated; delegating to the FastAPI dashboard.")
    print("   canonical command: ./run_dashboard.sh  (Windows: run_dashboard.bat)")

    from run_dashboard import main as run_dashboard_main

    modern_args: list[str] = []
    if args.host is not None:
        modern_args.extend(["--host", args.host])
    if args.port is not None:
        modern_args.extend(["--port", str(args.port)])
    if args.debug:
        modern_args.append("--reload")
    return run_dashboard_main(modern_args)


if __name__ == "__main__":
    raise SystemExit(main())
