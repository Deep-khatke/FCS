"""Reuse the Phase 5 ML artifact bootstrap for ML CLI integration tests."""

import importlib.util
from pathlib import Path

import pytest


def _load_ensure_fn():
    helper_path = Path(__file__).resolve().parent.parent / "phase5-integration" / "conftest.py"
    spec = importlib.util.spec_from_file_location("phase5_int_conftest", helper_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod._materialize_model_artifacts


@pytest.fixture(scope="session", autouse=True)
def _materialize_ml_cli_artifacts() -> None:
    _load_ensure_fn()()
