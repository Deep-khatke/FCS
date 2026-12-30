# Federated Cyber Shield (FCS)

**A development-stage cybersecurity platform exploring telemetry analysis, threat detection, federated learning, privacy and response workflows for rural ISPs.**

FCS is a college group project. It combines a Python backend, dataset and ML pipelines, federated-learning components, governance tooling and a React dashboard.

The repository contains working local components, experimental implementations and software simulations. It is **not a production-ready ISP security platform**.

---

## Project status

FCS is currently focused on maintaining a clean, understandable local development baseline.

| Area | Current implementation | Important limitation |
|---|---|---|
| Telemetry | IPFIX/NetFlow parsing and feature processing | Local development and test coverage do not establish live ISP deployment readiness. |
| Threat detection | Rule-based and ML detection components | Model performance claims require reproducible evaluation on representative data. |
| Dataset pipeline | Dataset processing, validation and partitioning | Dataset availability, licensing and reproducibility must be checked per dataset. |
| Federated learning | Flower-based federated-learning components | Local experiments are not proof of a deployed multi-ISP federation. |
| Secure aggregation | `secagg.py` arithmetic modular quantization and averaging simulator | Does not implement cryptographic SecAgg+ masking or key agreement. |
| Differential privacy | Opacus-based DP training/accounting components | Privacy guarantees depend on configuration, accounting and secure execution settings. |
| Governance | Signature and release-management components | Local development uses ephemeral development keys and `ledger_mock.py`, not a live Hyperledger Fabric network. |
| Response | RBAC-controlled response workflow and firewall simulator | `firewall/simulator.py` is software-only. No real firewall or router is modified. |
| Automatic response | Safety gate and configuration controls | `auto_response_enabled=False`; live autonomous response is disabled. |
| Dashboard | React, TypeScript and Vite application | The dashboard is undergoing cleanup and is not part of the stable baseline yet. |

**Implementation labels matter:** a simulator, mock, test fixture or development-only component should not be interpreted as a production integration.

---

## Architecture

```mermaid
flowchart TD
    subgraph DataPlane["1. DATA PLANE"]
        IPFIX["IPFIX / NetFlow v9 Exporters"] --> Ingestion["Telemetry Ingestion and Validation"]
        Ingestion --> FeatureWindow["Feature Window Aggregator (43 Canonical Features)"]
        FeatureWindow --> EventBus["In-Memory / SQLite Event Queue"]
    end

    subgraph DetectionPlane["2. DETECTION PLANE"]
        EventBus --> Router["Model Dispatcher"]
        Router --> Rules["Deterministic Rules Engine (FCS-R101–R104)"]
        Router --> HMD["Hierarchical ML Models"]
        Router --> Anomaly["Isolation Forest Anomaly Model"]
        Rules --> Fusion["Evidence Fusion and Threat Scoring"]
        HMD --> Fusion
        Anomaly --> Fusion
        Fusion --> Degrade["Rules-Only Fallback"]
    end

    subgraph LearningPlane["3. LEARNING PLANE"]
        FederationMgr["Flower Client / Cohort Management"] --> SecAgg["Arithmetic Modular-Averaging Simulator"]
        SecAgg --> DPAccountant["Opacus DP Training and Accounting"]
        DPAccountant --> LocalTrainer["Local Model Training"]
    end

    subgraph GovernancePlane["4. GOVERNANCE PLANE"]
        Registry["Model Candidate Registry"] --> Signer["ECDSA and ML-DSA Signing Components"]
        Signer --> Manifest["Canonical Release Manifests"]
        Manifest --> Ledger["SQLite Mock Ledger (Local Development)"]
    end

    subgraph ResponsePlane["5. RESPONSE PLANE"]
        Degrade --> IncidentLedger["Incident Ledger"]
        IncidentLedger --> Approval["Manual Approval and RBAC"]
        Approval --> FirewallSim["Software Firewall Simulator"]
        Approval -.-> BlockedGate["G13: Live Automatic Response Disabled"]
    end

    subgraph OperationsPlane["6. OPERATIONS PLANE"]
        Metrics["Prometheus Metrics"]
        Health["Health Endpoints"]
        Backup["SQLite Backup and Restore"]
    end
```

### Important implementation boundaries

- **Secure aggregation:** `services/federated-learning/src/fcs_pfl/aggregation/secagg.py` performs arithmetic simulation involving quantization, modular summation and averaging. It does not implement cryptographic masking, pairwise key agreement or secret sharing.
- **Firewall response:** `services/api/src/fcs_api/firewall/simulator.py` writes simulated firewall rules to the local database. It does not communicate with physical network devices.
- **Automatic response:** `auto_response_enabled=False`. Gate G13 remains blocked.
- **Governance ledger:** the local `ledger_mock.py` implementation uses SQLite and simulates ledger behaviour. It is not a deployed Hyperledger Fabric consortium.
- **Development cryptography:** local development uses ephemeral development keys. This is not a production key-management deployment.

---

## Repository structure

```text
FCS/
├── adapters/             # Telemetry and integration adapters
├── apps/
│   └── security-dashboard/
├── configs/              # Environment and subsystem configuration
├── docs/                 # Project documentation
├── infrastructure/       # Infrastructure definitions
├── packages/             # Shared contracts and utilities
├── scripts/              # Project scripts
├── services/
│   ├── api/
│   ├── dataset_pipeline/
│   ├── federated-learning/
│   ├── governance/
│   ├── ml_training/
│   ├── pilot-management/
│   └── telemetry_validation/
├── tests/                # Unit, integration and security tests
├── tools/                # CLI and development utilities
├── pyproject.toml
└── README.md
```

---

## Requirements

- Git
- Python 3.11 or newer
- [uv](https://docs.astral.sh/uv/)
- Node.js and npm (only if running the dashboard separately)

The project uses `pyproject.toml` to manage its Python workspace and dependencies.

---

## Getting started

### 1. Clone the repository

```bash
git clone https://github.com/Deep-khatke/FCS.git
cd FCS
```

### 2. Install Python dependencies

```bash
uv sync --extra cpu-torch
```

For development and testing tools, also install the development extra:

```bash
uv sync --extra cpu-torch --extra dev
```

### 3. Seed the development database

```bash
uv run python -m tools.fcs_cli demo seed
```

This initializes the local demonstration environment.

### 4. Start the API

```bash
uv run python -u -m tools.fcs_cli api start --port 8000
```

The API is available at:

```text
http://127.0.0.1:8000
```

### 5. Development login

The local development seed provides this demonstration account:

```text
Username: admin_alpha
Password: FcsDemo2026!
```

These are **development-only demonstration credentials**. Do not reuse them in a deployed environment.

Development endpoints under `/v1/dev/` are disabled outside the development profile. Administrative operations such as replay start, reset and telemetry ingestion require a tenant-admin or platform-admin role. The replay status endpoint requires authentication but does not itself require an admin role.

### 6. Security dashboard

The React dashboard is currently being cleaned up and is not part of the stable baseline.

To run it separately:

```bash
cd apps/security-dashboard
npm install
npm run dev
```

The Vite development server normally runs at:

```text
http://localhost:5173
```

Dashboard work is continuing after the New Year cleanup deadline.

---

## Verification

Run the Python test suite:

```bash
uv run --no-sync pytest -q
```

Run the zero-cost audit scanner:

```bash
uv run python tools/zero-cost-audit/scanner.py
```

Test results should be reported with the exact command, environment and output used to obtain them.

A passing local test suite does not establish production readiness, real-world security guarantees, live ISP compatibility or physical router qualification.

---

## CI workflows

The repository currently uses four GitHub Actions workflows:

| Workflow | Purpose |
|---|---|
| `ci.yml` | Core code quality and automated tests |
| `security.yml` | Security and tenant-isolation checks |
| `iac.yml` | OpenTofu infrastructure validation |
| `phase8-contract-validation.yml` | Cross-component contract validation |

Workflow success is evidence about the checks actually executed. It is not a blanket security certification.

---

## Safety and known limitations

- Live autonomous router/firewall mitigation is disabled.
- Firewall actions are simulated in software.
- Secure aggregation is currently represented by an arithmetic simulator, not a cryptographic SecAgg+ implementation.
- The local governance ledger is a SQLite-backed mock, not a live Fabric network.
- Development credentials and ephemeral development keys must not be used as production credentials or keys.
- Real ISP deployment, physical router qualification, production key custody and independent security assessment remain outside the verified local development baseline.

---

## Documentation

Additional documentation is maintained under [`docs/`](docs/).

Useful starting points:

- [Production architecture](docs/production/architecture.md)
- [Deployment reference](docs/production/deployment-reference.md)
- [Production blockers](docs/production/production-blockers.md)
- [Security threat model](docs/security/final-threat-model.md)
- [Operator runbook](docs/operations/operator-runbook.md)

Historical phase reports and assessments should be treated as archived project records, not as proof of current implementation status.

---

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for branch workflow, cleanup rules, testing expectations and pre-merge demonstrations.

---

## License

Apache License 2.0. See [LICENSE](LICENSE).
