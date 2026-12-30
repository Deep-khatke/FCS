"""Reuse synthetic Parquet fixture setup for dataset reproducibility tests."""

import importlib.util
from pathlib import Path

import pytest


def _load_ensure_fn():
    helper_path = Path(__file__).resolve().parent.parent / "dataset-unit" / "conftest.py"
    spec = importlib.util.spec_from_file_location("dataset_unit_conftest", helper_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.ensure_synthetic_parquet_fixtures


@pytest.fixture(scope="session", autouse=True)
def _generate_dataset_parquet_fixtures() -> None:
    _load_ensure_fn()()
