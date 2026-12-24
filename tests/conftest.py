"""
tests/conftest.py
إعدادات pytest المشتركة لمشروع Niko Clean.
"""

import pytest

@pytest.fixture
def anyio_backend():
    """تحديد backend الخاص بـ anyio ليكون asyncio فقط لأن المشروع مبني على asyncio."""
    return "asyncio"
