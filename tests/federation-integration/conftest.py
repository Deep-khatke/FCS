"""Session fixture to materialize gitignored data/processed/ artifacts for FL integration tests."""

import json
from pathlib import Path

import numpy as np
import polars as pl
import pytest

from fcs_pfl.client.loader import DEPLOYABLE_FEATURES
from fcs_udip.harmonization.feature_harmonizer import FeatureHarmonizer
from fcs_udip.harmonization.label_normalizer import LabelNormalizer
from fcs_udip.partitions.federated_partitioner import FederatedPartitioner
from fcs_udip.splitting.splitter import DatasetSplitter
from packages.contracts.partition_manifest import PartitionRegime

PROCESSED_DIR = Path("data/processed")
SPLITS_DIR = PROCESSED_DIR / "splits"
PARTITIONS_DIR = PROCESSED_DIR / "partitions"
PREPROCESSOR_PATH = PROCESSED_DIR / "preprocessor_state.json"
CSV_SOURCE = Path("data/synthetic-fixtures/sample_netflow_v2.csv")


def _ensure_processed_artifacts() -> None:
    """Build splits, partitions, and preprocessor_state.json if missing using fcs_udip."""
    required = [
        PREPROCESSOR_PATH,
        SPLITS_DIR / "test.parquet",
        SPLITS_DIR / "train.parquet",
        SPLITS_DIR / "val.parquet",
        PARTITIONS_DIR / "iid" / "partition_manifest.json",
        PARTITIONS_DIR / "moderate_non_iid" / "partition_manifest.json",
    ]
    if all(p.exists() for p in required):
        return

    if not CSV_SOURCE.exists():
        raise FileNotFoundError(f"Required source fixture missing: {CSV_SOURCE}")

    raw_df = pl.read_csv(CSV_SOURCE)
    normalizer = LabelNormalizer("configs/datasets/label_mapping.yaml")
    norm_df = normalizer.apply_normalization(raw_df, source_id="NF-UQ-NIDS-v2")
    harmonizer = FeatureHarmonizer()
    norm_df = harmonizer.standardize_column_names(norm_df)
    norm_df = harmonizer.apply_privacy_subnet_masking(norm_df)

    splitter = DatasetSplitter(train_ratio=0.70, val_ratio=0.15, test_ratio=0.15, seed=42)
    train_df, val_df, test_df, _ = splitter.split_group_aware(norm_df)

    SPLITS_DIR.mkdir(parents=True, exist_ok=True)
    train_df.write_parquet(SPLITS_DIR / "train.parquet")
    val_df.write_parquet(SPLITS_DIR / "val.parquet")
    test_df.write_parquet(SPLITS_DIR / "test.parquet")

    # Compute training-only normalization stats in both evaluator and preprocessor formats
    normalization: dict[str, dict[str, float]] = {}
    scale_center: dict[str, float] = {}
    scale_dispersion: dict[str, float] = {}
    for feat in DEPLOYABLE_FEATURES:
        arr = train_df[feat].to_numpy().astype(np.float64)
        mean = float(np.mean(arr))
        std = float(np.std(arr))
        if std < 1e-7:
            std = 1.0
        normalization[feat] = {"mean": mean, "std": std}
        scale_center[feat] = mean
        scale_dispersion[feat] = std

    PREPROCESSOR_PATH.write_text(
        json.dumps(
            {
                "normalization": normalization,
                "scale_center": scale_center,
                "scale_dispersion": scale_dispersion,
                "source": "synthetic_fixture_bootstrap",
            },
            indent=2,
        ),
        encoding="utf-8",
    )

    partitioner = FederatedPartitioner(client_count=7, seed=42)
    for regime in (PartitionRegime.IID, PartitionRegime.MODERATE_NON_IID):
        reg_dir = PARTITIONS_DIR / regime.value.lower()
        reg_dir.mkdir(parents=True, exist_ok=True)
        client_dfs, part_manifest = partitioner.partition(train_df, regime=regime)
        for cid, cdf in client_dfs.items():
            cdf.write_parquet(reg_dir / f"{cid}.parquet")
        (reg_dir / "partition_manifest.json").write_text(
            part_manifest.model_dump_json(indent=2),
            encoding="utf-8",
        )


@pytest.fixture(scope="session", autouse=True)
def _materialize_fl_processed_data() -> None:
    _ensure_processed_artifacts()
