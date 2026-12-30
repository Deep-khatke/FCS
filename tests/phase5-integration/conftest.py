"""Session fixture materializing gitignored dataset splits and registered ML model artifacts."""

from pathlib import Path
import subprocess
import sys

import polars as pl
import pytest

from fcs_udip.deduplication.deduplicator import DatasetDeduplicator
from fcs_udip.exports.model_exporter import ModelDatasetExporter
from fcs_udip.harmonization.feature_harmonizer import FeatureHarmonizer
from fcs_udip.harmonization.label_normalizer import LabelNormalizer
from fcs_udip.manifests.builder import ManifestBuilder
from fcs_udip.partitions.federated_partitioner import FederatedPartitioner
from fcs_udip.preprocessing.preprocessor import TrainingOnlyPreprocessor
from fcs_udip.splitting.splitter import DatasetSplitter
from fcs_udip.validation.quality_validator import DataQualityValidator
from packages.contracts.feature_spec import get_research_feature_spec
from packages.contracts.partition_manifest import PartitionRegime

ROOT_DIR = Path(__file__).resolve().parents[2]
PROCESSED_DIR = ROOT_DIR / "data" / "processed"
CSV_SOURCE = ROOT_DIR / "data" / "synthetic-fixtures" / "sample_netflow_v2.csv"
REGISTRY_DIR = ROOT_DIR / "artifacts" / "candidate-models"


def _materialize_processed_data() -> None:
    splits_dir = PROCESSED_DIR / "splits"
    models_dir = PROCESSED_DIR / "models"
    partitions_dir = PROCESSED_DIR / "partitions"
    if (
        (PROCESSED_DIR / "dataset_manifest.json").exists()
        and (PROCESSED_DIR / "preprocessor_state.json").exists()
        and all((splits_dir / f"{n}.parquet").exists() for n in ("train", "val", "test"))
        and (models_dir / "benign_anomaly_train.parquet").exists()
    ):
        return

    raw_df = pl.read_csv(CSV_SOURCE)
    clean_df, _, qmetrics = DataQualityValidator().validate_and_clean(raw_df)
    normalizer = LabelNormalizer(str(ROOT_DIR / "configs" / "datasets" / "label_mapping.yaml"))
    norm_df = normalizer.apply_normalization(clean_df, source_id="NF-UQ-NIDS-v2")
    harmonizer = FeatureHarmonizer()
    norm_df = harmonizer.apply_privacy_subnet_masking(harmonizer.standardize_column_names(norm_df))
    dedup_df, dstats = DatasetDeduplicator().deduplicate(norm_df, mode="exact")
    train_df, val_df, test_df, split_manifest = DatasetSplitter(seed=42).split_group_aware(dedup_df)

    preprocessor = TrainingOnlyPreprocessor()
    preprocessor.fit(train_df)
    train_prep = preprocessor.transform(train_df)
    val_prep = preprocessor.transform(val_df)
    test_prep = preprocessor.transform(test_df)

    splits_dir.mkdir(parents=True, exist_ok=True)
    train_prep.write_parquet(splits_dir / "train.parquet")
    val_prep.write_parquet(splits_dir / "val.parquet")
    test_prep.write_parquet(splits_dir / "test.parquet")
    preprocessor.save_state(PROCESSED_DIR / "preprocessor_state.json")

    models_dir.mkdir(parents=True, exist_ok=True)
    exporter = ModelDatasetExporter(output_dir=models_dir)
    for name, df in (
        ("general_ids_train.parquet", exporter.export_general_ids(train_prep)),
        ("ddos_specialist_train.parquet", exporter.export_ddos_specialist(train_prep)),
        ("scanning_specialist_train.parquet", exporter.export_scanning_specialist(train_prep)),
        ("botnet_specialist_train.parquet", exporter.export_botnet_specialist(train_prep)),
    ):
        df.write_parquet(models_dir / name)
    benign_anom, _ = exporter.export_anomaly_detector_views(train_prep, test_prep)
    benign_anom.write_parquet(models_dir / "benign_anomaly_train.parquet")

    for regime in (PartitionRegime.IID, PartitionRegime.MODERATE_NON_IID, PartitionRegime.STRONG_NON_IID):
        reg_dir = partitions_dir / regime.value.lower()
        reg_dir.mkdir(parents=True, exist_ok=True)
        client_dfs, part_manifest = FederatedPartitioner(client_count=7, seed=42).partition(train_prep, regime=regime)
        for cid, cdf in client_dfs.items():
            cdf.write_parquet(reg_dir / f"{cid}.parquet")
        (reg_dir / "partition_manifest.json").write_text(part_manifest.to_canonical_json(), encoding="utf-8")

    research_spec = get_research_feature_spec()
    builder = ManifestBuilder()
    manifest = builder.build_dataset_manifest(
        dataset_id="NF-UQ-NIDS-v2-FCS-Processed",
        dataset_version="2.0.0",
        source_lineage=[
            "NF-UQ-NIDS-v2",
            "NF-UNSW-NB15-v2",
            "NF-CSE-CIC-IDS2018-v2",
            "NF-BoT-IoT-v2",
            "NF-ToN-IoT-v2",
        ],
        feature_schema_digest=research_spec.compute_schema_digest(),
        label_taxonomy_digest=split_manifest.compute_manifest_digest()[:32],
        split_policy_digest=split_manifest.compute_manifest_digest()[:32],
        row_counts={
            "raw": len(raw_df),
            "clean": len(clean_df),
            "quarantined": 0,
            "train": len(train_prep),
            "val": len(val_prep),
            "test": len(test_prep),
        },
        source_statistics={
            "clean_ratio": qmetrics["clean_ratio"],
            "duplicates_dropped": dstats["duplicates_removed"],
        },
        output_artifact_digests={
            "train.parquet": split_manifest.train_record_digest,
            "val.parquet": split_manifest.val_record_digest,
            "test.parquet": split_manifest.test_record_digest,
        },
        license_info={
            "license_type": "RESEARCH_ONLY",
            "commercial_allowed": "false",
            "citation": "Sarhan et al. 2022",
        },
    )
    builder.save_manifest(manifest, PROCESSED_DIR / "dataset_manifest.json")


def _materialize_model_artifacts() -> None:
    required = [
        REGISTRY_DIR / "default_bundle.json",
        REGISTRY_DIR / "lightgbm_deployable_subset" / "model_manifest.json",
        REGISTRY_DIR / "logisticregression_deployable_subset" / "model_manifest.json",
        REGISTRY_DIR / "isolationforest_anomaly_tenant" / "model_manifest.json",
        REGISTRY_DIR / "lightgbm_ddos_specialist" / "model_manifest.json",
        REGISTRY_DIR / "lightgbm_scanning_specialist" / "model_manifest.json",
    ]
    if all(p.exists() for p in required):
        return

    _materialize_processed_data()
    for cmd in (
        [sys.executable, "-c", "from fcs_ml.cli import main; main(['train', '--model', 'lightgbm', '--track', 'deployable'])"],
        [sys.executable, "-c", "from fcs_ml.cli import main; main(['train', '--model', 'logistic', '--track', 'deployable'])"],
        [sys.executable, str(ROOT_DIR / "scripts" / "train_phase5_models.py")],
    ):
        subprocess.run(cmd, cwd=str(ROOT_DIR), check=True, capture_output=True)


@pytest.fixture(scope="session", autouse=True)
def _materialize_ml_artifacts() -> None:
    _materialize_model_artifacts()
