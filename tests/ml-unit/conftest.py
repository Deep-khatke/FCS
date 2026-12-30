"""Session fixture to materialize gitignored data/processed/ manifest & splits for ML unit tests."""

import importlib.util
from pathlib import Path

import polars as pl
import pytest

from fcs_udip.manifests.builder import ManifestBuilder
from packages.contracts.feature_spec import get_research_feature_spec

PROCESSED_DIR = Path("data/processed")
SPLITS_DIR = PROCESSED_DIR / "splits"
MANIFEST_PATH = PROCESSED_DIR / "dataset_manifest.json"


def _ensure_splits() -> None:
    if all((SPLITS_DIR / f"{name}.parquet").exists() for name in ("train", "val", "test")):
        return
    helper_path = Path(__file__).resolve().parent.parent / "federation-integration" / "conftest.py"
    spec = importlib.util.spec_from_file_location("fl_int_conftest", helper_path)
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod._ensure_processed_artifacts()


def _ensure_dataset_manifest() -> None:
    if MANIFEST_PATH.exists():
        return
    _ensure_splits()
    train_df = pl.read_parquet(SPLITS_DIR / "train.parquet")
    val_df = pl.read_parquet(SPLITS_DIR / "val.parquet")
    test_df = pl.read_parquet(SPLITS_DIR / "test.parquet")

    research_spec = get_research_feature_spec()
    schema_digest = research_spec.compute_schema_digest()
    builder = ManifestBuilder()
    manifest = builder.build_dataset_manifest(
        dataset_id="NF-UQ-NIDS-v2-FCS-Processed",
        dataset_version="2.0.0",
        source_lineage=["NF-UQ-NIDS-v2"],
        feature_schema_digest=schema_digest,
        label_taxonomy_digest=schema_digest[:32],
        split_policy_digest=schema_digest[:32],
        row_counts={
            "raw": len(train_df) + len(val_df) + len(test_df),
            "clean": len(train_df) + len(val_df) + len(test_df),
            "train": len(train_df),
            "val": len(val_df),
            "test": len(test_df),
        },
        source_statistics={"clean_ratio": 1.0},
        output_artifact_digests={
            "train.parquet": "synthetic_train",
            "val.parquet": "synthetic_val",
            "test.parquet": "synthetic_test",
        },
        license_info={"license_type": "RESEARCH_ONLY", "commercial_allowed": "false"},
    )
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    builder.save_manifest(manifest, MANIFEST_PATH)


@pytest.fixture(scope="session", autouse=True)
def _materialize_ml_processed_manifest() -> None:
    _ensure_dataset_manifest()
