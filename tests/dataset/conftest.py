"""Session fixture to materialize gitignored synthetic Parquet test fixtures from the committed CSV."""

from pathlib import Path

import polars as pl
import pytest

FIXTURE_DIR = Path("data/synthetic-fixtures")
CSV_SOURCE = FIXTURE_DIR / "sample_netflow_v2.csv"


def ensure_synthetic_parquet_fixtures(output_dir: Path = FIXTURE_DIR) -> None:
    """Create missing synthetic Parquet fixtures deterministically from sample_netflow_v2.csv."""
    output_dir.mkdir(parents=True, exist_ok=True)
    clean_path = output_dir / "sample_netflow_v2.parquet"
    corrupt_path = output_dir / "corrupt_quality_test.parquet"
    dup_path = output_dir / "duplicate_test.parquet"
    v3_path = output_dir / "netflow_v3_test.parquet"

    if all(p.exists() for p in (clean_path, corrupt_path, dup_path, v3_path)):
        return

    if not CSV_SOURCE.exists():
        raise FileNotFoundError(f"Required source fixture missing: {CSV_SOURCE}")

    clean_df = pl.read_csv(CSV_SOURCE)
    if not clean_path.exists():
        clean_df.write_parquet(clean_path)

    if not corrupt_path.exists():
        idx = pl.int_range(0, len(clean_df))
        corrupt_df = clean_df.with_columns(
            pl.when(idx < 20).then(-500).otherwise(pl.col("IN_BYTES")).alias("IN_BYTES"),
            pl.when(idx < 20).then(75000).otherwise(pl.col("L4_SRC_PORT")).alias("L4_SRC_PORT"),
            pl.when(idx < 20).then(300).otherwise(pl.col("PROTOCOL")).alias("PROTOCOL"),
        )
        corrupt_df.write_parquet(corrupt_path)

    if not dup_path.exists():
        dup_df = pl.concat([clean_df[:100], clean_df[:100], clean_df], how="vertical_relaxed")
        dup_df.write_parquet(dup_path)

    if not v3_path.exists():
        v3_df = clean_df.with_columns(
            pl.lit(0).alias("SRC_FRAGMENTS"),
            pl.lit(0).alias("DST_FRAGMENTS"),
            pl.lit(10.5).alias("SRC_TO_DST_IAT_MIN"),
            pl.lit(12.3).alias("DST_TO_SRC_IAT_MIN"),
            pl.lit(100.0).alias("SRC_TO_DST_IAT_MAX"),
            pl.lit(150.0).alias("DST_TO_SRC_IAT_MAX"),
            pl.lit(45.0).alias("SRC_TO_DST_IAT_AVG"),
            pl.lit(55.0).alias("DST_TO_SRC_IAT_AVG"),
            pl.lit(15.0).alias("SRC_TO_DST_IAT_STDDEV"),
            pl.lit(18.0).alias("DST_TO_SRC_IAT_STDDEV"),
        )
        v3_df.write_parquet(v3_path)


@pytest.fixture(scope="session", autouse=True)
def _generate_dataset_parquet_fixtures() -> None:
    ensure_synthetic_parquet_fixtures()
