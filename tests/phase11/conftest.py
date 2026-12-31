"""Session fixture ensuring the SQLite demo database is initialized and seeded on clean runners."""

import pytest

from fcs_api.database import reset_db, seed_demo_data


@pytest.fixture(scope="session", autouse=True)
def _seed_phase11_database() -> None:
    reset_db()
    seed_demo_data()
