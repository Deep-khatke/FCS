"""Session fixtures materializing gitignored processed data and registered ML model artifacts."""

import importlib.util
from pathlib import Path

import pytest

_HMD_CONFTEST = Path(__file__).resolve().parent.parent / "hmd" / "conftest.py"


def _load_hmd_bootstrap():
    spec = importlib.util.spec_from_file_location("fcs_hmd_conftest", _HMD_CONFTEST)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod._materialize_model_artifacts


@pytest.fixture(scope="session", autouse=True)
def _materialize_ml_suite_artifacts() -> None:
    _load_hmd_bootstrap()()
