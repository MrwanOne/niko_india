#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Compatibility wrapper directing legacy commands to CoordinatorV4."""

from __future__ import annotations

import sys
from collections.abc import Sequence


def main(argv: Sequence[str] | None = None) -> int:
    """Run the canonical CoordinatorV4 entrypoint without a V3 engine."""
    print("ℹ️ niko_coordinator.py is deprecated; delegating to CoordinatorV4.")
    print("   canonical command: python run_coordinator_v4.py")

    from run_coordinator_v4 import main as run_v4

    return run_v4(argv)


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
