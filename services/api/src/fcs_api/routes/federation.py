"""FCS-PFL FastAPI Routes for Federated Learning Operations.

Provides monitoring, participant status, privacy budgets, candidate model governance,
and authorized development triggers for the React Security Dashboard.
"""

from __future__ import annotations

import json
import logging
from importlib.metadata import PackageNotFoundError
from importlib.metadata import version as package_version
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field

from ..auth.dependencies import require_role

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1/federation", tags=["Federated Learning"])
dev_router = APIRouter(prefix="/v1/dev/federation", tags=["Federated Learning Dev"])

ALL_PARTICIPANTS = [f"isp_{i:02d}" for i in range(1, 8)]


class RunSimulationRequest(BaseModel):
    profile: str = Field(default="protected", description="'research' or 'protected'")
    partition: str = Field(default="iid", description="'iid', 'moderate_non_iid', or 'strong_non_iid'")
    rounds: int = Field(default=1, ge=1, le=10)
    dropouts: list[str] = Field(default_factory=list, description="Client IDs to simulate dropouts")


class SimulateDropoutRequest(BaseModel):
    dropped_clients: list[str] = Field(default_factory=lambda: ["isp_03"])


def _runtime_version(package_name: str) -> str:
    """Resolve installed package version without inventing hardcoded runtime claims."""
    try:
        return package_version(package_name)
    except PackageNotFoundError:
        return "unavailable"


@router.get("/status")
def get_federation_status() -> dict[str, Any]:
    """Return high-level FCS-PFL system status, active model, and cohort health."""
    from fcs_pfl.artifacts.candidate import CandidateModelRegistry

    registry = CandidateModelRegistry()

    # Active model in bundle
    bundle_path = Path("artifacts/candidate-models/default_bundle.json")
    bundle_exists = bundle_path.exists()
    active_model_id = "pytorchmlp_research_benchmark"
    bundle_status = "ACTIVE"
    if bundle_exists:
        try:
            with open(bundle_path) as f:
                b_data = json.load(f)
            active_model_id = b_data.get("general_model_id", active_model_id)
            bundle_status = b_data.get("status", bundle_status)
        except Exception:
            pass

    # Registered candidates
    candidates = []
    if registry.base_dir.exists():
        for d in registry.base_dir.iterdir():
            if d.is_dir() and (d / "candidate_manifest.json").exists():
                candidates.append(d.name)

    return {
        "status": "OPERATIONAL" if registry.base_dir.exists() and bundle_exists else "DEGRADED",
        "system_name": "FCS-PFL Privacy-Preserving Federated Learning Engine",
        "version": "1.2.0",
        "framework": f"Flower {_runtime_version('flwr')}",
        "differential_privacy": f"Opacus {_runtime_version('opacus')} (DP-SGD)",
        "secure_aggregation": "SecAgg+ Simulator (k=5/7 threshold, arithmetic simulation)",
        "is_simulated_secagg": True,
        "active_general_model": active_model_id,
        "bundle_status": bundle_status,
        "total_isp_participants": len(ALL_PARTICIPANTS),
        "min_reconstruction_threshold": 5,
        "registered_candidates_count": len(candidates),
        "latest_candidate": candidates[-1] if candidates else None,
        "zero_cost_policy": "Strictly ₹0.00 / $0.00 Local CPU Execution",
    }


@router.get("/participants")
def list_participants() -> dict[str, Any]:
    """List all 7 simulated ISP participants, connection status, and privacy spend."""
    from fcs_pfl.privacy.accountant import PrivacyAccountant

    accountant = PrivacyAccountant()
    statuses = accountant.get_all_tenant_statuses()
    participants_info = []

    for pid in ALL_PARTICIPANTS:
        st = statuses.get(pid, accountant.get_status(pid))
        p_file = Path(f"data/processed/partitions/iid/{pid}.parquet")
        participants_info.append({
            "participant_id": pid,
            "name": f"Simulated ISP {pid.upper()}",
            "role": "Federated Participant",
            "connection_status": "ONLINE",
            "data_partition": f"iid/{pid}.parquet",
            "partition_size_bytes": p_file.stat().st_size if p_file.exists() else 0,
            "cumulative_epsilon": st.get("cumulative_epsilon", 0.0),
            "remaining_epsilon": st.get("remaining_epsilon", 10.0),
            "max_epsilon": st.get("epsilon_max", 10.0),
            "target_delta": st.get("delta_max", 1e-5),
            "is_budget_exhausted": st.get("is_exhausted", False),
            "eligibility_status": "ELIGIBLE" if not st.get("is_exhausted", False) else "BUDGET_EXHAUSTED",
        })

    return {
        "cohort_size": len(ALL_PARTICIPANTS),
        "reconstruction_threshold": 5,
        "participants": participants_info,
    }


@router.get("/rounds")
def list_rounds(job_id: str | None = None) -> dict[str, Any]:
    """List completed training round checkpoints."""
    from fcs_pfl.checkpoints.manager import CheckpointManager

    checkpoint_mgr = CheckpointManager()
    base = checkpoint_mgr.base_dir
    rounds = []

    if job_id is not None:
        if "/" in job_id or "\\" in job_id or ".." in job_id:
            raise HTTPException(status_code=400, detail="Invalid job_id.")
        job_dirs = [base / job_id] if (base / job_id).exists() else []
    elif base.exists():
        job_dirs = sorted(base.iterdir(), key=lambda p: p.stat().st_mtime, reverse=True)
    else:
        job_dirs = []

    for j_dir in job_dirs:
        if j_dir.is_dir():
            for r_dir in sorted(j_dir.iterdir()):
                m_file = r_dir / "checkpoint_manifest.json"
                if m_file.exists():
                    try:
                        with open(m_file) as f:
                            rounds.append(json.load(f))
                    except Exception:
                        pass

    return {
        "total_rounds": len(rounds),
        "rounds": rounds,
    }


@router.get("/rounds/{round_id}")
def get_round_detail(round_id: str) -> dict[str, Any]:
    """Get metadata for a specific round."""
    from fcs_pfl.checkpoints.manager import CheckpointManager

    checkpoint_mgr = CheckpointManager()
    base = checkpoint_mgr.base_dir

    if base.exists():
        for j_dir in base.iterdir():
            if j_dir.is_dir():
                r_dir = j_dir / round_id
                m_file = r_dir / "checkpoint_manifest.json"
                if m_file.exists():
                    with open(m_file) as f:
                        return json.load(f)

    raise HTTPException(status_code=404, detail=f"Round {round_id} not found")


@router.get("/models")
def list_candidate_models() -> dict[str, Any]:
    """List registered candidate models and their validation status."""
    from fcs_pfl.artifacts.candidate import CandidateModelRegistry

    registry = CandidateModelRegistry()
    models = []

    if registry.base_dir.exists():
        for c_dir in sorted(registry.base_dir.iterdir()):
            if c_dir.is_dir():
                m_file = c_dir / "candidate_manifest.json"
                if m_file.exists():
                    with open(m_file) as f:
                        models.append(json.load(f))
                elif (c_dir / "model_manifest.json").exists():
                    with open(c_dir / "model_manifest.json") as f:
                        models.append(json.load(f))

    return {
        "count": len(models),
        "models": models,
    }


@router.get("/models/{model_id}")
def get_candidate_model(model_id: str) -> dict[str, Any]:
    """Fetch details for a specific model candidate."""
    from fcs_pfl.artifacts.candidate import CandidateModelRegistry

    registry = CandidateModelRegistry()
    c_dir = registry.base_dir / model_id
    if not c_dir.exists():
        raise HTTPException(status_code=404, detail=f"Model {model_id} not found")

    m_file = c_dir / "candidate_manifest.json"
    if m_file.exists():
        with open(m_file) as f:
            return json.load(f)

    alt_file = c_dir / "model_manifest.json"
    if alt_file.exists():
        with open(alt_file) as f:
            return json.load(f)

    raise HTTPException(status_code=404, detail="Model manifest missing")


@router.get("/privacy-status")
def get_privacy_status(tenant_id: str | None = Query(None)) -> dict[str, Any]:
    """Query cumulative privacy accounting for an authorized tenant or all tenants."""
    from fcs_pfl.privacy.accountant import PrivacyAccountant

    accountant = PrivacyAccountant()
    if tenant_id:
        st = accountant.get_status(tenant_id)
        receipts = accountant.get_receipts(tenant_id)
        return {
            "tenant_id": tenant_id,
            "status": st,
            "receipts_count": len(receipts),
            "receipts": [r.model_dump() for r in receipts],
        }

    return {
        "tenants": accountant.get_all_tenant_statuses(),
    }


@router.get("/health")
def federation_health() -> dict[str, Any]:
    """Health check for federation coordinator."""
    from fcs_pfl.artifacts.candidate import CandidateModelRegistry
    from fcs_pfl.checkpoints.manager import CheckpointManager

    registry_ok = CandidateModelRegistry().base_dir.exists()
    checkpoints_ok = CheckpointManager().base_dir.exists()
    bundle_ok = Path("artifacts/candidate-models/default_bundle.json").exists()
    healthy = registry_ok and checkpoints_ok and bundle_ok
    return {
        "status": "HEALTHY" if healthy else "DEGRADED",
        "service": "fcs-pfl-coordinator",
        "cpu_mode": "ACTIVE (Strictly Zero-Cost)",
        "memory_status": "NORMAL",
        "components": {
            "model_registry": registry_ok,
            "checkpoint_store": checkpoints_ok,
            "active_bundle": bundle_ok,
        },
    }


# ==========================================
# Development Triggers (Simulation)
# ==========================================

@dev_router.post("/run")
def trigger_federation_run(
    req: RunSimulationRequest,
    _user: dict[str, Any] = Depends(require_role("TENANT_ADMIN", "PLATFORM_ADMIN")),
) -> dict[str, Any]:
    """Development trigger to execute a federated training simulation round."""
    from fcs_pfl.orchestration.runner import FederationRunner

    runner = FederationRunner()
    regime = req.partition.replace("-", "_")
    report = runner.run_experiment(
        profile=req.profile,
        partition_name=regime,
        num_rounds=req.rounds,
        simulated_dropouts=req.dropouts,
        register_candidate=True,
    )
    return report


@dev_router.post("/simulate-dropout")
def simulate_dropout_test(
    req: SimulateDropoutRequest,
    _user: dict[str, Any] = Depends(require_role("TENANT_ADMIN", "PLATFORM_ADMIN")),
) -> dict[str, Any]:
    """Test SecAgg+ threshold behavior with dropouts."""
    import numpy as np

    from fcs_pfl.aggregation.secagg import SecAggConfig, SecAggProtocolSimulator

    sim = SecAggProtocolSimulator(SecAggConfig(num_participants=7, reconstruction_threshold=5))
    dummy_updates = {pid: [np.random.randn(64, 14).astype(np.float32)] for pid in ALL_PARTICIPANTS}
    _, outcome = sim.simulate_aggregation(dummy_updates, dropped_clients=req.dropped_clients)
    return outcome
