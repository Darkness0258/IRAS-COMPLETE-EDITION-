from __future__ import annotations

import os

import pytest

import iras.config as _iras_config


@pytest.fixture(scope="session", autouse=True)
def _isolate_tests_from_dotenv() -> None:
    """Prevent automated tests from loading personal/production .env secrets."""
    os.environ.pop("DATABASE_URL", None)
    original_loader = _iras_config._load_dotenv
    _iras_config._load_dotenv = lambda *_args, **_kwargs: None
    try:
        yield
    finally:
        _iras_config._load_dotenv = original_loader
