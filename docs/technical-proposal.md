# CyberBee — Technical Proposal

## 1. Introduction and Implemented Software Solution

CyberBee is a cybersecurity teaching, training, and authentication-telemetry investigation platform built around isolated ingestion, strict secret sanitization, deterministic detection rules, supervised session classification, and on-demand reporting. Its primary users are ECE students, instructors, and enterprise security trainees studying authentication patterns in controlled environments, as well as operators inspecting telemetry from approved external applications.

The implemented system supports three dataset provenance paths (`synthetic`, `cowrie`, and `external`):

- **Isolated SSH Honeypot Telemetry (Core):** A contained Cowrie SSH service (`cowrie==3.1.10`) records controlled failed logins, simulated successful logins, and connection events without granting real shell access. A dedicated Python 3.12 collector reads Cowrie JSON-lines from a read-only volume, allowlists safe fields, strips passwords, deduplicates by SHA-256 fingerprint, and persists events into the `cowrie` dataset.
- **Deterministic Synthetic Lab Fixtures (Core):** Database initialization seeds repeatable sessions into the `synthetic` dataset for classroom labs, rule testing, and behavioral analysis demonstrations.
- **External Authentication Event Integration (Implemented Optional Extension):** Authorized external applications and web portals can push normalized authentication events over HTTP/JSON to dedicated `/api/v1/integrations/auth-events` endpoints using per-source Bearer tokens, routing each integration into an isolated `external` dataset.

Across all datasets, authorized operators inspect UTC-normalized timelines, apply multi-attribute filters, review aggregated sessions, assign per-session training labels, evaluate three deterministic rule-based findings (`F-01`–`F-03`), run the supervised **AI Classification module** (`session-rf-v1` using scikit-learn `RandomForestClassifier`), and export filtered CSV and PDF investigation reports.

---

## 2. Functional Requirements and User Workflows

### 2.1 Functional Requirements

| ID | Functional feature / behavior | Classification | Verification method |
| --- | --- | --- | --- |
| **FR-01** | Record, normalize, deduplicate, and store authentication and session interactions from the isolated Cowrie SSH honeypot (`cowrie`) alongside seeded deterministic fixtures (`synthetic`), excluding passwords and raw secrets. | Core / Mandatory | Unit and integration tests (`test_normalize.py`, `test_foundation.py`, `test_dataset_sources.py`) plus isolated `ssh-client` verification. |
| **FR-02** | Search, sort, and filter dataset events by inclusive UTC time range (`from`, `to`), `event_type`, `source_ip`, `username`, and outcome (`simulated_success`), with stable pagination (`page`, `page_size`, `order`) and dataset-scoped event detail lookup. | Core / Mandatory | API and frontend unit tests (`test_event_filters.py`, `Events.test.ts`). |
| **FR-03** | Compute dataset-level overview summaries (event/session/outcome counts, UTC daily activity, top usernames, top source IPs) and aggregate events into chronological session timelines (`session_key`) with drill-down inspection. | Core / Mandatory | API and frontend unit tests (`test_summary.py`, `test_sessions.py`, `Overview.test.ts`, `Sessions.test.ts`). |
| **FR-04** | Evaluate deterministic security rules (`F-01`, `F-02`, `F-03`) over dataset events with evidence event IDs, episode deduplication, source-aware descriptions (`cowrie`/`synthetic` vs `external`), and filter intersection semantics. | Core / Mandatory | Unit and API tests (`test_findings.py`, `Findings.test.ts`). |
| **FR-05** | Store one explicit label per `(dataset_id, session_key)`; train a supervised session-level classifier on labeled sessions, classify only unlabeled sessions per dataset, and link results to timelines. | Core / Mandatory | Unit, migration, label isolation, temporal/group split, burst, and API tests (`test_anomalies.py`, `test_session_assessment.py`, `Analysis.test.ts`). |
| **FR-06** | Generate on-demand CSV (with spreadsheet formula escaping) and PDF investigation reports (including active filters, event statistics, matching findings, and any completed AI analysis snapshot) scoped to active filters. | Core / Mandatory | Unit, API, PDF-extraction, and 10,000-row benchmark tests (`test_reports.py`, `Reports.test.ts`). |
| **FR-07** | Ingest single or batched (up to 100) authentication events from approved external applications over HTTP/JSON with Bearer token authentication, source-bound dataset isolation (`external`), payload/rate limits, and secret-key rejection. | Optional Extension (Implemented) | Integration API, security, and end-to-end compatibility tests (`test_integrations.py`, `Datasets.test.ts`). |

### 2.2 User Workflows

#### Workflow 1 — ECE Learner Investigates SSH Honeypot or Synthetic Activity

1. Sign in to CyberBee using the local operator account and select **Synthetic Demo Data** or **Cowrie Captured Events** on the **Datasets** view.
2. Review **Overview** metrics, UTC daily activity, and top usernames/source IPs; drill down into **Events**.
3. Filter events by UTC time window, event type, source IP, username, or outcome, and inspect individual event details.
4. Open **Sessions** to examine the chronological sequence of attempts within a `session_key`.
5. Review **Findings** (`F-01`–`F-03`), label reviewed sessions as anomalous/not anomalous (or leave them unlabeled), and run **AI Analysis** to train on explicit labels and classify unlabeled sessions, opening results directly in session timelines.
6. Export a filtered **CSV** event dataset or **PDF** investigation summary containing matching events, rule-based findings, and the completed AI analysis snapshot.

**Expected output:** A reproducible, filter-consistent CSV or PDF investigation report traceable to stored evidence events and session timelines.

#### Workflow 2 — Company Trainee Evaluates Patterns Across Datasets

1. Open CyberBee and select the assigned training dataset.
2. Inspect **Overview** distributions and **Events** timelines to identify concentrated login bursts.
3. Cross-reference deterministic rule alerts on **Findings** (e.g., `F-03` simulated login success after repeated failures) with statistical outliers on **AI Analysis**.
4. Inspect linked evidence events and session timelines to distinguish routine behavior from unusual activity.
5. Download a PDF report for training review.

**Expected output:** A structured security report distinguishing rule-triggered episodes, statistical anomalies, and dataset provenance limitations.

#### Workflow 3 — External Application Telemetry Ingestion & Analysis (Optional Extension)

1. Configure an approved client in `INTEGRATION_CLIENTS_JSON` with a unique `source_id`, `dataset_name`, and hashed Bearer token (`token_sha256` or PBKDF2 `token_hash`).
2. External server-side code submits normalized authentication events (without passwords, tokens, or cookies) to `POST /api/v1/integrations/auth-events` or `/batch`.
3. CyberBee validates the token, source binding, HTTPS requirement (outside localhost), payload size, and secret-free schema, then routes events into the dedicated `external` dataset (`uuid5(EXTERNAL_DATASET_NAMESPACE, source_id)`).
4. An operator signs in to the dashboard and investigates the external dataset using **Overview**, **Events**, **Sessions**, **Findings** (with external-appropriate terminology), **AI Analysis**, and **Reports**.

**Expected output:** External authentication telemetry stored cleanly in an isolated `external` dataset and fully supported across all investigation views and exports.

---

## 3. Non-Functional and Performance Requirements

The table below distinguishes **verified automated checks** in the repository from **operational targets** requiring manual lab benchmarking.

| ID | Quality attribute | Target / implemented behavior | Verification status |
| --- | --- | --- | --- |
| **NFR-01** | Ingestion & normalization fidelity | Allowlist safe fields only; normalize all timestamps to UTC; strip/reject secrets; idempotent SHA-256 deduplication; proposed ≥ 90% live scripted SSH capture accuracy. | **Partially verified:** Normalization, secret stripping, and replay deduplication are verified in `test_normalize.py`, `test_foundation.py`, `test_dataset_sources.py`, and `test_integrations.py`. End-to-end ≥ 90% live Cowrie capture rate remains an operational lab validation target. |
| **NFR-02** | Query & filter performance | Display filtered results within 3 seconds for 10,000 events, backed by composite PostgreSQL B-tree indexes (`ix_event_recent`, `ix_event_type_time`, `ix_event_session`, `ix_event_ip_time`) and `REPEATABLE READ` snapshot pagination. | **Target (functional tests only):** Filter correctness, tie-breaking, pagination, and snapshot isolation are verified in `test_event_filters.py` and `test_summary.py`; 10,000-row query latency benchmarking is not automated in pytest and remains a proposed target. |
| **NFR-03** | Report generation latency | Generate CSV and PDF reports within 10 seconds for 10,000 events. | **Verified:** `test_export_performance_10000_events` (`backend/tests/test_reports.py`) inserts 10,000 events across 100 sessions and asserts both CSV and PDF exports complete in `<= 10.0` seconds with exact row and summary counts. |
| **NFR-04** | Access control & transport security | 100% of unauthorized dashboard and integration requests blocked; same-origin checks (`403`) on state-changing UI calls; Bearer auth, non-local HTTPS enforcement (`403`), rate limiting (`429`), payload limit (`413`), and secret rejection (`422`) on integration endpoints. | **Verified:** Automated tests in `test_foundation.py`, `test_anomalies.py`, `test_findings.py`, `test_reports.py`, `test_sessions.py`, and `test_integrations.py`. |
| **NFR-05** | Dataset & source isolation | Zero cross-dataset leakage across `synthetic`, `cowrie`, and per-source `external` datasets; collector locked to `COWRIE_DATASET_ID`; migration guard against unknown `source_type` values. | **Verified:** Automated tests in `test_dataset_sources.py`, `test_event_filters.py`, `test_findings.py`, `test_sessions.py`, `test_reports.py`, `test_anomalies.py`, and `test_integrations.py`. |
| **NFR-06** | AI reproducibility & non-blocking execution | Single background worker (`ThreadPoolExecutor(max_workers=1)`); `GET` endpoints never train; deterministic `random_state=42`, sorted sessions, explicit label requirements, and quiet-period guards. | **Verified:** Automated tests in `test_anomalies.py` and `test_session_assessment.py`. |

---

## 4. Software Architecture, Data Flow and Runtime Environment

### 4.1 Implemented Software Architecture Diagram

Figure 1 illustrates CyberBee's implemented multi-zone Docker Compose architecture, both live ingestion paths (Cowrie SSH collector and External Authentication Integration API), dataset source routing, deterministic and AI analysis modules, and on-demand reporting.

```mermaid
flowchart LR
    subgraph Zone1["Zone 1: ssh-lab (internal: true, isolated gateway)"]
        SSHClient["ssh-client (alpine + openssh-client -N)"] -->|"SSH :2222 (no shell)"| Cowrie["cowrie 3.1.10 (no host ports)"]
        Cowrie -->|"JSON lines"| CowrieVol[("cowrie-logs volume")]
    end

    subgraph Zone2["Zone 2: data (internal: true)"]
        CowrieVol -->|":ro mount"| Collector["collector (Python 3.12 worker)"]
        Collector -->|"normalize + SHA-256 dedup -> cowrie dataset"| DB[("PostgreSQL 16 (datasets, events)")]
        Migrate["migrate (Alembic 0001-0005 + seed.py)"] -->|"schema + synthetic/cowrie datasets + fixture labels"| DB
    end

    subgraph Zone3["Zone 3: web + loopback API"]
        ExtApp["External App (Optional Extension)"] -->|"HTTPS / localhost HTTP + Bearer Token"| Backend
        Operator["Operator Browser (127.0.0.1:5173)"] --> Frontend["frontend (React 19 + Vite 6)"]
        Frontend -->|"/api proxy"| Backend["backend (FastAPI + Uvicorn, 127.0.0.1:8000)"]
    end

    subgraph BackendCore["Backend Services (backend/app)"]
        direction TB
        Auth["Operator Cookie Auth (PBKDF2 + Origin Check)"]
        ExtIngest["Integration Auth, Rate Limiter, Secret Filter -> external dataset"]
        QuerySvc["Summary, Event Filter & Session Aggregation (REPEATABLE READ)"]
        Rules["Deterministic Findings Engine (F-01, F-02, F-03)"]
        AI["Supervised Session Classification (Random Forest session-rf-v1 + AnalysisJobs)"]
        Reports["On-Demand CSV & ReportLab PDF Exporter"]
    end

    Backend --- BackendCore
    Backend <-->|"SQLAlchemy 2 + psycopg"| DB
```

*Figure 1. CyberBee implemented software architecture and network isolation boundaries.*

### 4.2 Software Components

| Component | Purpose | Input | Output | Implemented technology |
| --- | --- | --- | --- | --- |
| **Cowrie SSH Honeypot (`cowrie`)** | Emulates an isolated SSH login endpoint (`tcp:2222`), recording connection and login events without SFTP, forwarding, telnet, or host ports. | Controlled SSH traffic from `ssh-client` | `cowrie.json` JSON-lines log | Cowrie `3.1.10` (`python:3.12-slim`) |
| **Cowrie Log Collector (`collector`)** | Tails `cowrie.json` safely, allowlists event fields, strips passwords, normalizes UTC timestamps, computes SHA-256 fingerprints, and inserts into `cowrie`. | Read-only Cowrie JSON-lines | Deduplicated `events` rows (`COWRIE_DATASET_ID`) | Python 3.12 (`collector/app/worker.py`, `normalize.py`) |
| **External Integration API (`integrations`)** | *Optional extension:* Authenticates server-side clients via Bearer tokens, enforces HTTPS/rate/size limits, rejects secrets, and routes to isolated `external` datasets. | HTTP/JSON single or batch (`<= 100`) auth events | `events` rows in `external` dataset + JSON receipt | FastAPI (`api/integrations.py`, `services/integrations.py`) |
| **Relational Storage (`db`)** | Persists datasets, normalized events, and one dataset/session label with provenance; labels are never copied to event rows. | Normalized records, explicit labels & queries | Scoped rows (`REPEATABLE READ` reads) | PostgreSQL 16, SQLAlchemy `2.0.41`, Alembic `1.16.2` |
| **Deterministic Findings (`findings`, `investigation`)** | Recomputes rule-based alerts (`F-01`–`F-03`) on demand with merged rolling windows, source-aware wording, and filter matching by evidence intersection. | Dataset events + active filters | Structured findings & rule metadata | Python 3.12 (`services/findings.py`, `investigation.py`) |
| **AI Session Classification (`anomalies`)** | **Mandatory module:** Trains `RandomForestClassifier` (`session-rf-v1`) from explicitly labeled sessions; classifies unlabeled sessions on behavioral features. | Dataset authentication sessions with at least 5 labels per class (30m quiet period) | In-memory `Analysis` snapshot with both predicted classes | `scikit-learn==1.7.2`, `ThreadPoolExecutor` (`services/anomalies.py`) |
| **Report Exporter (`reports`)** | Generates filtered CSV exports (formula-escaped) and ReportLab PDF reports (embedding summary, findings, and ready AI snapshot). | Filtered events, findings, optional AI snapshot | Streamed `text/csv` or `application/pdf` bytes | Python `csv`, `reportlab==4.4.0`, `fonts-wqy-zenhei` |
| **Web Dashboard (`frontend`)** | Local operator SPA providing login, dataset switcher, overview charts, event filtering, session timelines, findings, AI analysis, and report downloads. | FastAPI `/api/v1` JSON & blob responses | Interactive investigation UI | React `19.1.0`, TypeScript `5.8.3`, Vite `6.4.1` |

### 4.3 Data Flow, Dataset Routing, and Analysis Relationship

1. **Source-Based Dataset Routing (`backend/app/dataset_sources.py`):**
   - `synthetic` (`5d5c596f-e689-47c6-961a-c23471f7da41` — *Synthetic Demo Data*): Populated idempotently by `backend/app/seed.py` (120 baseline `synthetic-*` events + 65 `behavior-demo-*` sessions).
   - `cowrie` (`cf74725d-43e0-448a-8d0e-f06a0dbfa5c9` — *Cowrie Captured Events*): Populated exclusively by `collector/app/worker.py`, which validates `require_dataset_source(..., "cowrie")` at startup and ignores any `dataset_id`/`source_type` fields in raw logs.
   - `external` (`uuid5(EXTERNAL_DATASET_NAMESPACE, source_id)`): Dynamically provisioned and verified by `ensure_external_dataset` for each authenticated `source_id` configured in `INTEGRATION_CLIENTS_JSON`.
2. **Normalization and Storage:** All three paths store records in the unified `events` table with UTC `occurred_at`, canonical `source_ip`, optional `username`, `simulated_success` (`True`/`False`/`None`), and `UNIQUE(dataset_id, fingerprint)` idempotency.
3. **Rule-Based Findings vs. Supervised AI Module:**
   - **Rule-Based Findings (`F-01`, `F-02`, `F-03`)** run deterministically on demand when `/findings` or `/export?format=pdf` is requested. They merge overlapping rolling failure bursts or failure-then-success sequences and adapt titles/disclaimers depending on whether `source_type == "external"` (real application outcomes) or `cowrie`/`synthetic` (honeypot/simulated outcomes).
   - **AI Session Classification (`session-rf-v1`)** operates at the **session level** (`session_key`). `POST /api/v1/datasets/{id}/anomalies/train` trains on explicit labeled sessions and classifies only unlabeled sessions in a single background job. Results remain in the per-dataset in-memory `AnalysisJobs` snapshot, are surfaced in the **AI Analysis** tab with links to **Sessions**, and appear in PDF exports only when a predicted-anomalous session matches the report filters.
   - The rule and classifier layers are **complementary and independent**: AI predictions do not alter findings, synthetic fixture labels are not independently verified ground truth, and a predicted anomaly is a triage signal rather than confirmation of attack.

### 4.4 Selected Technology Stack

| Layer | Implemented stack & pinned versions | Rationale & responsibility |
| --- | --- | --- |
| **SSH honeypot** | Cowrie `3.1.10` (`python:3.12-slim`), `openssh-client` (`alpine:3.22`) | Isolated SSH-only emulation (`ttylog=false`, `sftp_enabled=false`, `forwarding=false`, `telnet` disabled) with synthetic lab client (`ssh -N`). |
| **Collector** | Python 3.12 (`collector/app/worker.py`, `normalize.py`) | Polls read-only `cowrie.json` (inode/truncation-safe), enforces 64 KiB max line length, allowlists 3 Cowrie event types, drops passwords, inserts idempotently. |
| **Backend API** | FastAPI `0.115.14`, Uvicorn `0.34.3`, `itsdangerous==2.2.0` | REST endpoints under `/api/v1`, Pydantic validation, signed `HttpOnly` operator cookies, and external integration auth/rate limiting. |
| **AI / ML module** | `scikit-learn==1.7.2` (`RandomForestClassifier`) | Supervised session classification (`session-rf-v1`); the previous Isolation Forest remains only as an evaluation comparator. |
| **Database** | PostgreSQL `16`, SQLAlchemy `2.0.41`, `psycopg[binary]==3.2.9`, Alembic `1.16.2` | Dataset, event, and unique per-dataset/session label tables, `INET`/`JSONB` types, composite indexes, and `REPEATABLE READ` snapshot reads. |
| **Reporting** | Python `csv`, `reportlab==4.4.0`, `fonts-wqy-zenhei`, `pypdf==6.4.0` (test verification) | On-demand CSV (formula-escaped) and multi-page UTF-8/CJK-capable PDF generation without storing report files. |
| **Frontend** | React `19.1.0`, TypeScript `5.8.3`, Vite `6.4.1`, Node `22-slim` | Hash-routed SPA (`Datasets`, `Overview`, `Events`, `Sessions`, `Findings`, `AI Analysis`, `Reports`) with strict UTC formatting. |
| **Testing & CI** | `pytest==8.4.0`, `httpx==0.28.1`, `vitest==3.2.6`, GitHub Actions | Automated backend, collector, and frontend unit/integration suite executed inside the Compose stack on push/PR (`.github/workflows/foundation.yml`). |

### 4.5 Deployment Boundary and Security Design

Docker Compose (`compose.yaml`) enforces three isolated network zones:
- **`ssh-lab` (`internal: true`, `gateway_mode_ipv4: isolated`)**: Attaches only `cowrie` and the on-demand `ssh-client` (`profiles: [lab]`). `cowrie` runs with `cap_drop: [ALL]`, `no-new-privileges:true`, `logging: driver: none`, and zero host port bindings.
- **`data` (`internal: true`)**: Connects `db`, `migrate`, `collector`, and `backend`. PostgreSQL has no host port mapping; `collector` mounts `cowrie-logs` read-only (`:ro`).
- **`web` + loopback bindings**: `frontend` (`127.0.0.1:5173`) and `backend` (`127.0.0.1:8000`) bind strictly to IPv4 loopback on the host.

Dashboard authentication uses a single local operator account (`DEMO_USERNAME`, PBKDF2-SHA256 `DEMO_PASSWORD_HASH` with 600,000 iterations) stored in `.env`, completely separate from both Cowrie's synthetic test credentials (`cyberbee-lab` / `synthetic-lab-only` in `honeypot/config/userdb.txt`) and external integration Bearer tokens (`INTEGRATION_CLIENTS_JSON`).

### 4.6 Event Processing and Failure Handling

| Stage | Cowrie Collector Path | External Auth API Path | Failure / fault handling |
| --- | --- | --- | --- |
| **Input** | Tails `cowrie.json` line by line (`<= 65536` bytes); handles log rotation/truncation by inode & size check. | Accepts `POST` JSON (`<= 131072` bytes default) after Bearer auth, HTTPS check, and sliding-window rate limit. | Oversized Cowrie lines discarded; API returns `401`, `403`, `413`, `422`, or `429` (`Retry-After`). |
| **Sanitize & Normalize** | Allowlists `cowrie.session.connect`, `cowrie.login.failed`, `cowrie.login.success`; drops passwords/commands; converts timestamp to UTC. | Deep-scans raw JSON for forbidden secret keys (`password`, `token`, `cookie`, `secret`, etc.); validates IP, UTC timestamp, `allowed_metadata_keys`. | Malformed Cowrie lines skipped; invalid or secret-bearing external payloads rejected with `422`. |
| **Deduplicate & Route** | `SHA-256(json([eventid, session, utc_iso, src_ip, username]))`; always routed to `COWRIE_DATASET_ID`. | `SHA-256(json([source_id, external_event_id]))`; routed to `uuid5(EXTERNAL_DATASET_NAMESPACE, source_id)`. | `ON CONFLICT (dataset_id, fingerprint) DO NOTHING`; external API returns `200` (`duplicate`) vs `201` (`created`). |
| **Persist** | Retries transient PostgreSQL connection errors every 2s until `stop` event. | Transactional insert with `ensure_external_dataset`; returns `503 Database unavailable` on DB errors. | No partial batch writes committed on failure. |
| **Analyze** | Recomputes rules `F-01`–`F-03` on demand; trains `session-rf-v1` asynchronously on explicit dataset labels and predicts unlabeled sessions. | Same rules (with external outcome phrasing) + `session-rf-v1` over source-appropriate authentication outcomes. | Requires at least 5 labels per class; insufficient labels set `status: "insufficient_data"`; errors surface a safe message. |
| **Output** | Operator UI views + on-demand CSV/PDF downloads. | Same UI views & exports with `external` provenance badges and disclaimers. | Generic error JSON responses; no stack traces, secrets, or raw passwords exposed. |

---

## 5. Test Setup and Verification Scenarios

All automated tests run inside the isolated Compose stack using synthetic credentials, documentation IP ranges (`192.0.2.0/24`, `198.51.100.0/24`, `2001:db8::/32`), and temporary test datasets cleaned up after execution. No tests connect to external networks or production systems.

### 5.1 Implemented Test Scenarios

| ID | Scope / Scenario | Verification implementation | Verified outcome |
| --- | --- | --- | --- |
| **T-01** | Cowrie ingestion, secret stripping, replay deduplication & source routing | `collector/tests/test_normalize.py`, `test_foundation.py`, `test_dataset_sources.py` | Only allowlisted Cowrie events persist to `COWRIE_DATASET_ID`; passwords/nested tokens dropped; replays create zero duplicates; invalid lines skipped. |
| **T-02** | Event filtering, sorting, pagination & safe fields | `backend/tests/test_event_filters.py`, `frontend/src/pages/Events.test.ts` | Combined filters, tie-breaking sort before pagination, `400`/`422` validation, `404` cross-dataset rejection, and zero secret leakage verified. |
| **T-03** | Dataset summary & chronological session timelines | `backend/tests/test_summary.py`, `test_sessions.py`, `Overview.test.ts`, `Sessions.test.ts` | UTC daily aggregation, `REPEATABLE READ` snapshot consistency, slash-containing `session_key` routing, and deterministic event ordering verified. |
| **T-04** | Deterministic rules (`F-01`–`F-03`) & CSV/PDF reporting | `backend/tests/test_findings.py`, `test_reports.py`, `Findings.test.ts`, `Reports.test.ts` | Exact rolling-window boundaries, overlapping merge/split, CSV formula escaping, UTF-8/CJK PDF rendering, and 10,000-row export `<= 10s` verified. |
| **T-05** | Operator auth, same-origin protection & dataset isolation | `backend/tests/test_foundation.py`, `frontend/src/App.test.ts` | `401` unauthenticated blocks, `403` cross-origin rejections, `HttpOnly`/`SameSite=Strict` cookie flags, and strict dataset scoping verified. |
| **T-06** | Supervised session classification (`session-rf-v1`) | `backend/tests/test_anomalies.py`, `backend/tests/test_session_assessment.py`, frontend Vitest | Explicit labels, target-label exclusion, per-dataset isolation, cache/retraining, class coverage, millisecond bursts, and chronological group-disjoint evaluation. |
| **T-07** | External Authentication Integration API | `backend/tests/test_integrations.py`, `frontend/src/pages/Datasets.test.ts` | Bearer token (`token_sha256` & PBKDF2 `token_hash`), `403` source mismatch & non-local HTTP rejection, `413`/`429`, `422` secret rejection, UTC normalization, batch deduplication, and full Findings/Sessions/Reports compatibility verified. |

### 5.2 Test Data Sources and Safeguards

- **Seeded Synthetic Fixtures (`backend/app/seed.py`):** 120 baseline login events (`synthetic-00`..`synthetic-14`) plus 65 behavioral demo sessions (`behavior-demo-00`..`behavior-demo-64`, including 10 explicitly synthetic-labeled high-rate burst sessions) in `SYNTHETIC_DATASET_ID`.
- **Controlled Cowrie Lab Traffic (`ssh-client`):** Manual verification via `docker compose run --rm --build ssh-client` using `cyberbee-lab` with `synthetic-lab-only` (simulated success) or `synthetic-incorrect` (failure).
- **Synthetic External Client Demo (`examples/external_auth_demo.py`) & Pytest Fixtures:** Generates synthetic failure bursts + success flows and a 10,000-event report benchmark fixture without any real user credentials.

**Security Safeguards:** Network isolation (`ssh-lab` and `data` marked `internal: true`), non-root container users (`10001`, `cowrie`, `node`), capability dropping on `cowrie`, deep secret-key filtering on external payloads, and `Cache-Control: no-store` on exported reports.

---

## 6. Measurement Criteria and Verification Status

The table below separates **verified automated test assertions** present in the repository from **unautomated operational targets**. *(Note: During this documentation update, test coverage and assertions were audited directly in the repository source; no live Docker test run was executed in this session.)*

| Related IDs | Metric | Threshold / assertion | Status in codebase | Evidence source |
| --- | --- | --- | --- | --- |
| **FR-01; NFR-01; T-01** | Normalization & deduplication fidelity | 100% password/secret stripping; 0 replay duplicates | **Automated in CI** | `test_normalize.py`, `test_foundation.py`, `test_dataset_sources.py` |
| **NFR-01** | Live scripted SSH capture rate | ≥ 90% of scripted attempts captured | **Operational target (manual)** | Manual `ssh-client` procedure in `README.md` |
| **FR-02; NFR-02; T-02** | Filter correctness | 100% exact match on combined filters & tie-breaking | **Automated in CI** | `test_event_filters.py`, `Events.test.ts` |
| **NFR-02** | Search/filter latency (10,000 events) | ≤ 3 seconds | **Proposed target (unbenchmarked)** | Indexed SQL queries; no automated 10k query timer test |
| **FR-04; NFR-03; T-04** | Report export fidelity & latency (10,000 events) | ≤ 10 seconds for CSV and PDF; 10,000 exact rows/counts | **Automated in CI** | `test_export_performance_10000_events` (`test_reports.py`) |
| **FR-05; NFR-06; T-06** | Supervised group-disjoint synthetic evaluation | Random Forest, previous Isolation Forest, and rules are scored on the same held-out groups; metrics are printed by `python -m ml.evaluation.evaluate` | **Automated fixture assertions; benchmark run required for metrics** | `ml/evaluation/evaluate.py`; synthetic labels are not independently verified ground truth |
| **FR-07; NFR-04; T-07** | External auth security & ingestion | `401`/`403`/`413`/`422`/`429` enforced; UTC normalization & dedup verified | **Automated in CI** | `test_integrations.py` |
| **NFR-04; NFR-05; T-05** | Access control & dataset isolation | 100% unauthorized blocked; 0 cross-dataset leaks | **Automated in CI** | `test_foundation.py`, `test_dataset_sources.py`, `test_findings.py`, `test_sessions.py` |

*(Note: Browser-based Playwright E2E tests from the original planning proposal were not adopted; frontend verification is implemented via Vitest unit/component tests and TypeScript compilation `tsc --noEmit && vite build`.)*

---

## 7. Database Design — Session-Level Labels

CyberBee stores datasets and events plus one explicit `session_behavior_labels` row per `(dataset_id, session_key)`. This avoids duplicating potentially contradictory labels on each event in a session. Sessions and predictions remain derived/in-memory; labels persist across restarts. AI predictions are never written to the label table.

### 7.1 Entity-Relationship Diagram

```mermaid
erDiagram
    DATASETS ||--o{ EVENTS : "contains (ON DELETE CASCADE)"
    DATASETS ||--o{ SESSION_BEHAVIOR_LABELS : "labels (ON DELETE CASCADE)"
    SESSION_BEHAVIOR_LABELS {
        uuid dataset_id PK
        varchar_128 session_key PK
        varchar_20 label "CHECK anomalous/not_anomalous/unlabeled"
        varchar_20 label_source "operator/synthetic_fixture"
        timestamptz updated_at
    }
    DATASETS {
        uuid id PK
        varchar_120 name
        varchar_20 source_type "CHECK IN ('synthetic', 'cowrie', 'external')"
        text description
        timestamptz created_at
    }
    EVENTS {
        uuid id PK
        uuid dataset_id FK
        char_64 fingerprint "UNIQUE(dataset_id, fingerprint)"
        varchar_128 session_key
        timestamptz occurred_at
        varchar_100 event_type
        inet source_ip
        varchar_255 username
        boolean simulated_success "NULL for non-login events"
        jsonb details "Empty {} for Cowrie/synthetic; safe metadata for external"
    }
```

### 7.2 Data Dictionary, Migrations, and SQL Constraints

Schema evolution is managed through five Alembic revisions (`0001_foundation` → `0002_dataset_sources` → `0003_restrict_dataset_sources` → `0004_external_dataset_source` → `0005_supervised_anomaly`). Revision 0005 is additive and leaves datasets/events unchanged.

| Table / column | PostgreSQL type | Constraints / defaults | Purpose |
| --- | --- | --- | --- |
| `datasets.id` | `UUID` | `PK`, generated `uuid4` or deterministic `UUID`/`uuid5` | Dataset identity |
| `datasets.name` | `VARCHAR(120)` | `NOT NULL` | Human-readable dataset name |
| `datasets.source_type` | `VARCHAR(20)` | `NOT NULL`, `CHECK (source_type IN ('synthetic', 'cowrie', 'external'))` | Provenance classification |
| `datasets.description` | `TEXT` | Nullable | Provenance and usage notes |
| `datasets.created_at` | `TIMESTAMPTZ` | `NOT NULL`, `server_default=now()` | UTC creation timestamp |
| `events.id` | `UUID` | `PK`, generated `uuid4` | Internal event ID |
| `events.dataset_id` | `UUID` | `NOT NULL`, `FK -> datasets.id ON DELETE CASCADE` | Owning dataset |
| `events.fingerprint` | `CHAR(64)` | `NOT NULL`, `UNIQUE(dataset_id, fingerprint)` (`uq_event_dataset_fingerprint`) | Idempotent deduplication key |
| `events.session_key` | `VARCHAR(128)` | `NOT NULL` | Cowrie `session`, synthetic key, or external `correlation_id`/`ext-<hash>` |
| `events.occurred_at` | `TIMESTAMPTZ` | `NOT NULL` | UTC event timestamp |
| `events.event_type` | `VARCHAR(100)` | `NOT NULL` | Event identifier (e.g., `cowrie.login.failed`, `auth.login.failed`) |
| `events.source_ip` | `INET` | Nullable | Canonical IPv4/IPv6 address (no scope ID) |
| `events.username` | `VARCHAR(255)` | Nullable | Attempted username or pseudonymous ID |
| `events.simulated_success` | `BOOLEAN` | Nullable | `False` (failed), `True` (simulated/external success), `NULL` (non-login) |
| `events.details` | `JSONB` | `NOT NULL`, `server_default='{}'::jsonb` | `{}` for Cowrie/synthetic; `{source_id, external_event_id, metadata}` for external |
| `session_behavior_labels.dataset_id` | `UUID` | `PK`, `FK -> datasets.id ON DELETE CASCADE` | Dataset scope for one session label |
| `session_behavior_labels.session_key` | `VARCHAR(128)` | `PK`; composite PK with `dataset_id` | One label per dataset session; event rows remain unchanged |
| `session_behavior_labels.label` | `VARCHAR(20)` | `CHECK IN ('anomalous', 'not_anomalous', 'unlabeled')` | Explicit operator or synthetic-fixture label; unlabeled entries are ignored during training |
| `session_behavior_labels.label_source` | `VARCHAR(20)` | `CHECK IN ('operator', 'synthetic_fixture')` | Identifies provenance; synthetic labels are not independently verified ground truth |
| `session_behavior_labels.updated_at` | `TIMESTAMPTZ` | `NOT NULL`, `server_default=now()` | Label update timestamp |

**Indexes (`backend/app/models.py`):**
- `ix_event_recent`: `(dataset_id, occurred_at DESC, id DESC)`
- `ix_event_type_time`: `(dataset_id, event_type, occurred_at DESC)`
- `ix_event_session`: `(dataset_id, session_key)`
- `ix_event_ip_time`: `(dataset_id, source_ip, occurred_at DESC)`

### 7.3 Canonical Event Contracts

- **Cowrie JSON-lines Input:**
  `{"eventid":"cowrie.login.failed","timestamp":"2026-12-03T10:00:00Z","session":"test-001","src_ip":"192.0.2.10","username":"student","password":"discarded"}`
  `collector/app/normalize.py` accepts only `cowrie.session.connect` (`simulated_success=None`, `username=None`), `cowrie.login.failed` (`False`), and `cowrie.login.success` (`True`), strips `password` and all unallowlisted fields, sets `details={}`, and computes `fingerprint = sha256(json([eventid, session, utc_iso, src_ip, username]))`.
- **External Auth JSON Input:**
  `{"external_event_id":"portal-evt-0001","timestamp":"2026-12-14T10:15:00Z","event_type":"auth.login.failed","outcome":"failed","source_ip":"198.51.100.42","username":"user_9f82a1","correlation_id":"login-flow-881","metadata":{"auth_method":"password"}}`
  `backend/app/services/integrations.py` maps `outcome` (`"failed"` → `False`, `"successful"` → `True`, `None` → `None`), sets `session_key` to `correlation_id` (or `ext-<sha256[:32]>`), computes `fingerprint = sha256(json([source_id, external_event_id]))`, and stores non-secret allowlisted provenance in `details`.

### 7.4 Seeded Datasets

Running `python -m backend.app.seed` initializes:
1. **Synthetic Demo Data** (`5d5c596f-e689-47c6-961a-c23471f7da41`, `source_type='synthetic'`): 120 baseline `synthetic-*` events across 15 sessions (`192.0.2.1`–`192.0.2.12`) plus 65 `behavior-demo-*` sessions (`198.51.100.1`–`198.51.100.65`, with 10 synthetic-labeled high-rate bursts in `behavior-demo-55`–`64`), totaling 80 sessions for findings and AI analysis.
2. **Cowrie Captured Events** (`cf74725d-43e0-448a-8d0e-f06a0dbfa5c9`, `source_type='cowrie'`): Initially empty container target populated live by `collector`.

---

## 8. Backend API, Deterministic Findings and AI Anomaly Detection

### 8.1 REST API Contract (`/api/v1`)

All timestamps are serialized in UTC ISO 8601. Operator endpoints require the signed `cyberbee_session` cookie (`HttpOnly`, `SameSite=Strict`, `max_age=28800` / 8 hours, `Secure` when `COOKIE_SECURE=true`); mutating operator routes also enforce `require_origin` against `ALLOWED_ORIGINS`.

| Method & endpoint | Auth & guards | Behavior |
| --- | --- | --- |
| `POST /auth/login` | `require_origin` | Verifies PBKDF2-SHA256 (`600,000` iterations) credentials; sets signed `cyberbee_session` cookie. |
| `POST /auth/logout` | `require_origin` | Deletes `cyberbee_session` cookie (`204 No Content`). |
| `GET /auth/me` | Operator cookie | Returns `{"username": ...}` without credential fields. |
| `GET /datasets` | Operator cookie | Lists datasets ordered by name/ID with `event_count` and `last_ingested_at`. |
| `GET /datasets/{dataset_id}/summary` | Operator cookie; `REPEATABLE READ` | Returns `event_count`, `session_count`, `failed_login_count`, `successful_login_count`, UTC `daily_activity`, top 5 `top_usernames`, and top 5 `top_source_ips`. |
| `GET /datasets/{dataset_id}/events` | Operator cookie; `REPEATABLE READ` | Paginated (`page`, `page_size<=100`, `order=asc\|desc`) with filters (`from`, `to`, `event_type`, `source_ip`, `username`, `simulated_success`); supports deprecated standalone `limit`. |
| `GET /datasets/{dataset_id}/events/{event_id}` | Operator cookie | Returns single `EventResponse` only if `event.dataset_id == dataset_id` (`404` otherwise). |
| `GET /datasets/{dataset_id}/sessions` | Operator cookie; `REPEATABLE READ` | Groups by `session_key`; returns `started_at`, `ended_at`, lowest canonical `source_ip`, `event_count`, `failed_login_count`, `successful_login_count`. |
| `GET /datasets/{dataset_id}/sessions/{session_key:path}` | Operator cookie; `REPEATABLE READ` | Returns session summary and ordered events (supports `/` in `session_key`, `<= 128` chars). |
| `GET /datasets/{dataset_id}/findings` | Operator cookie; `REPEATABLE READ` | Runs `F-01`–`F-03` across dataset login events and returns findings matching active filters plus source-aware `rules`, `scope_description`, and `limitations`. |
| `GET /datasets/{dataset_id}/anomalies` | Operator cookie | Reads latest in-memory `Analysis` snapshot for `dataset_id` (returns `status: "not_trained"` if none). Never triggers training. |
| `GET /datasets/{dataset_id}/anomalies/labels` | Operator cookie | Lists explicit per-session labels and label provenance, scoped to the dataset. |
| `PUT /datasets/{dataset_id}/anomalies/labels` | Operator cookie + `require_origin` | Adds or updates one `anomalous`, `not_anomalous`, or `unlabeled` record for an existing authentication session; labels are never copied to events or inferred from predictions. |
| `POST /datasets/{dataset_id}/anomalies/train` | Operator cookie + `require_origin` | Starts background supervised training and unlabeled-session inference (`202 Accepted`) or returns `409 Conflict` if a job is already running. |
| `GET /datasets/{dataset_id}/export?format=csv\|pdf` | Operator cookie; `REPEATABLE READ` | Streams filtered CSV or ReportLab PDF (`Cache-Control: no-store`); PDF includes ready AI snapshot if available. |
| `POST /integrations/auth-events` | Integration Bearer + HTTPS/rate guards | Ingests a single external auth event (`201 Created` or `200 OK` duplicate). |
| `POST /integrations/auth-events/batch` | Integration Bearer + HTTPS/rate guards | Ingests `1..100` external auth events (`201 Created` or `200 OK` all duplicate). |
| `GET /health` | Public local | Executes `SELECT 1` and returns `{"status": "ok"}` (or `503` on DB error). |

**Error Responses:** `400` invalid filter bounds/legacy params, `401` missing/expired auth, `403` origin/HTTPS/source mismatch, `404` unknown dataset/event/session, `409` concurrent AI job, `413` oversized integration payload, `422` schema/secret validation error, `429` rate limit exceeded, `503` database unavailable. Stack traces and secret values are never returned.

### 8.2 Deterministic Analysis Rules (`backend/app/services/findings.py`, `investigation.py`)

| Rule | Grouping & trigger | Severity | Episode merging & source adaptation |
| --- | --- | --- | --- |
| **F-01** | `source_ip`: `>= 5` failed logins within a 5-minute rolling window | `medium` | Overlapping qualifying 5-minute windows are merged into one episode; `cowrie`/`synthetic` matches `cowrie.login.failed`, while `external` matches `simulated_success IS False`. |
| **F-02** | `username`: `>= 5` failed logins within a 10-minute rolling window | `low` | Overlapping qualifying 10-minute windows are merged per exact username (case-sensitive, excluding `NULL`). |
| **F-03** | `source_ip`: `>= 3` failed logins within the 10 minutes preceding a successful login | `high` | Overlapping success windows merge; labeled *"Honeypot simulated login success (no real shell or dashboard access granted)"* for `cowrie`/`synthetic`, and *"External application authentication success (suspicious sequence indicator, not a honeypot simulation or confirmed compromise)"* for `external`. |

Findings are deduplicated by `(rule, dataset_id, grouping_value, window_start)` and ordered by `(-window_end, -window_start, rule, grouping_value)`. When filters are supplied, `select_findings` evaluates rules over the dataset's authentication events and retains every finding whose `evidence_event_ids` intersect the filtered event set.

### 8.3 Supervised Session Classification (`backend/app/services/anomalies.py`)

The production module uses `MODEL_VERSION = "session-rf-v1"` and learns from explicitly assigned session labels. `RandomForestClassifier` is selected for nonlinear interactions between count, duration, and outcome features, with class-balanced bootstrap samples and deterministic configuration (`n_estimators=300`, `max_features="sqrt"`, `min_samples_leaf=2`, `class_weight="balanced_subsample"`, `random_state=42`, `n_jobs=1`). It is a practical tabular baseline; it does not make labels accurate or eliminate domain shift. The previous Isolation Forest is retained only for offline benchmark comparison.

- **Label table and consistency:** Alembic `0005` adds `session_behavior_labels`, keyed by `(dataset_id, session_key)`, with `anomalous`, `not_anomalous`, and `unlabeled` values. A single row per session prevents event-level label disagreement. `label_source` distinguishes operator input from `synthetic_fixture`; predictions live only in memory and cannot be promoted to labels automatically.
- **Session loading:** Aggregates outcome-bearing events per session, excludes sessions active within a 30-minute quiet period, and caps loading at 2,000 most recent sessions. Dataset-wide training ignores `unlabeled` rows and classifies only unlabeled sessions. Per-session inference excludes the target itself and uses only labeled sessions ending before the target's first event. A minimum of five training examples in each class is required.
- **Behavioral feature vector:** IDs, source IP, username, and raw events are excluded. Inputs include `log1p(failed_attempts)`, success ratio, `log1p(duration_seconds)`, `log1p(attempts_per_minute)`, `log1p(simulated_successes)`, and cyclic UTC start time. The old one-second denominator floor understated sub-second event rates: 66 attempts over 60 ms appeared as roughly 3,960/min rather than 66,000/min. The feature now uses the observed span down to a 1 ms timestamp-resolution floor; a single event or zero-duration session has no inferred rate.
- **Training/evaluation separation:** `ml/evaluation/evaluate.py` creates reproducible synthetic groups with routine, subtle-failure, obvious 60–66-failure/60-ms, and legitimate high-frequency-success scenarios. Whole groups are split chronologically 60/20/20 into training, validation, and test. The model is fit on training labels only; fixed parameters and the classifier's default decision rule are not tuned on the test set. Random Forest, the old `IsolationForest(contamination=0.05)`, and F-01–F-03 are evaluated on identical test sessions. Report precision, recall, F1, confusion matrix, false-positive rate, class distribution, and counts; synthetic labels are illustrative, not verified attack ground truth, so metrics do not establish real-world accuracy.
- **Result handling and limitations:** `AnalysisJobs` serializes background work with one `ThreadPoolExecutor` worker and a lock, retaining per-dataset snapshots in memory. The UI shows predicted class, class counts, and behavior metrics but no uncalibrated probability. A prediction is triage guidance, not attack confirmation. Results are cleared after a backend restart, and operator/synthetic labels can be incomplete or biased.

---

## 9. External Authentication Event Integration (Implemented Optional Extension)

CyberBee provides an optional, production-hardened HTTP/JSON ingestion API (`backend/app/api/integrations.py`, `backend/app/services/integrations.py`, documented in `docs/integrations/external-auth-events.md` and demonstrated by `examples/external_auth_demo.py`) so external web applications can forward authentication telemetry without deploying a honeypot.

- **Client Configuration & Authentication:** Approved clients are configured via `INTEGRATION_CLIENTS_JSON` (array of `{source_id, dataset_name, description?, token_sha256 | token_hash, allowed_metadata_keys?}`). `source_id` must match `^[a-z0-9][a-z0-9._-]{1,63}$`. Tokens are verified in constant time (`hmac.compare_digest`) using SHA-256 or PBKDF2-HMAC-SHA256 (`600,000` iterations). Operator session cookies cannot authenticate integration endpoints, and `X-Integration-Source` / payload `source_id` must match the token's `source_id` (`403` otherwise).
- **Transport, Size & Rate Controls:**
  - Plain HTTP is rejected (`403`) for non-local hosts unless `INTEGRATION_TRUST_PROXY=true` with `X-Forwarded-Proto: https` (or explicit `INTEGRATION_ALLOW_INSECURE_HTTP=true` override).
  - Request body size is capped at `INTEGRATION_MAX_PAYLOAD_BYTES` (default `131,072` bytes; `413` on violation).
  - Thread-safe per-`(source_id, remote_ip)` sliding-window rate limiter defaults to `120` requests per `60` seconds (`429` with `Retry-After`).
- **Payload Validation & Secret Rejection:**
  - `ExternalAuthEventIn` (`extra="forbid"`) requires `external_event_id` (`1..128`), timezone-aware ISO 8601 `timestamp`, and `event_type` (`^[a-zA-Z0-9._:-]+$`); optional `outcome` (`"failed" | "successful" | null`), `source_ip` (IPv4/IPv6 without CIDR or `%` scope ID), `username` (`<= 255`), `correlation_id` (`<= 128`), `source_id`, and scalar `metadata` (`<= 16` entries, values `<= 256` chars).
  - `check_raw_payload_for_secrets` recursively inspects all JSON keys and rejects (`422`) any forbidden secret key or suffix (`password`, `passwd`, `pwd`, `secret`, `token`, `access_token`, `refresh_token`, `id_token`, `api_key`, `cookie`, `authorization`, `private_key`, `credential`, `passphrase`, `jwt`, `session_token`, and `*_password`, `*_token`, etc.). If `allowed_metadata_keys` is configured for the client, unapproved metadata keys also return `422`.
- **Dataset Isolation:** Each `source_id` maps deterministically to `uuid5(EXTERNAL_DATASET_NAMESPACE, source_id)` with `source_type='external'`.

---

## 10. Frontend Pages and Reporting

### 10.1 Hash-Routed SPA Views (`frontend/src/App.tsx`)

When unauthenticated, the SPA renders an inline operator sign-in shell (`Login.tsx`) rather than a separate route; authenticated sessions display a persistent sidebar with dataset switcher, navigation, operator info, and a **Logout** button (no separate `/settings` route is implemented).

| Hash route | Component | Implemented behavior |
| --- | --- | --- |
| `#/datasets` | `Datasets.tsx` | Lists available datasets with `source_type` badge (`Synthetic demo`, `Isolated Cowrie capture`, `External app integration`), `event_count`, UTC `last_ingested_at`, and collapsible `dataset_id`. |
| `#/datasets/:id/overview` | `Overview.tsx` | Displays 4 summary cards, UTC daily activity bar chart, top source IPs, and top usernames with filter-preserving drill-down links into Events. |
| `#/datasets/:id/events` | `Events.tsx` | Filter bar (`from`, `to`, `event_type`, `source_ip`, `username`, outcome), UTC-formatted event table, sort direction, pagination, and URL query synchronization. |
| `#/datasets/:id/events/:eventId` | `EventDetail` (`Events.tsx`) | Displays single-event safe fields in UTC with a return link preserving active filters. |
| `#/datasets/:id/sessions` | `Sessions.tsx` | Paginated session list (`session_key`, UTC start/end, source IP, counts) and chronological session timeline panel (supports `?session=` deep links). |
| `#/datasets/:id/findings` | `Findings.tsx` | Severity summary cards, collapsible rule guide, source-aware disclaimers, and finding cards with expandable evidence event links. |
| `#/datasets/:id/analysis` | `Analysis.tsx` | Displays Random Forest model metadata, training/status counts, both predicted classes, behavioral metrics, and links to `#/datasets/:id/sessions?session=...`; no uncalibrated probability is displayed. |
| `#/datasets/:id/reports` | `Reports.tsx` | Active filter summary banner, CSV/PDF radio selector, and binary blob download (`credentials: "same-origin"`, `cache: "no-store"`). |

### 10.2 Export Formats (`backend/app/services/reports.py`)

- **CSV Export:** Header `event_id,session_key,occurred_at_utc,event_type,source_ip,username,simulated_success`. Prefixes values starting with `=`, `+`, `-`, or `@` with `'` to prevent spreadsheet formula injection. Exports every event matching active filters.
- **PDF Export:** Multi-page A4 ReportLab document using `WenQuanYiZenHei` for full UTF-8/CJK rendering. Includes dataset provenance, UTC generation timestamp, executive summary, active filters, event statistics table, findings summary by rule and severity, up to 12 priority findings (explicitly disclosing omitted counts), **AI Analysis** section (included automatically whenever `analysis_jobs.get(dataset_id).status == "ready"`, listing sessions whose analyzed span contains a filtered event), detection rule descriptions, methodology/limitations, and source-aware footer (`"Controlled simulation / educational use"` or `"External application telemetry / investigative use"`).

---

## 11. Implementation Delivery, Operations and Risk Controls

### 11.1 Final Repository Layout

```text
honeypot/
├── .github/workflows/foundation.yml   # CI: setup.py -> compose up -> pytest -> frontend build & vitest -> down
├── compose.yaml                       # Multi-zone orchestration (db, migrate, backend, frontend, cowrie, collector, ssh-client)
├── .env.example                       # Environment template (no secrets committed)
├── scripts/setup.py                   # Interactive .env generator (PBKDF2 operator hash, DB creds, signing key)
├── honeypot/                          # Cowrie 3.1.10 Dockerfile, config/cowrie.cfg, config/userdb.txt, client.Dockerfile
├── collector/                         # Python 3.12 Cowrie JSONL tailer, normalizer, and tests
├── backend/
│   ├── alembic/versions/              # 0001_foundation .. 0004_external_dataset_source
│   ├── app/
│   │   ├── api/                       # auth, datasets, summary, events, sessions, findings, anomalies, reports, integrations
│   │   ├── services/                  # filters, findings, investigation, anomalies, reports, integrations
│   │   ├── auth.py, config.py, dataset_sources.py, db.py, main.py, models.py, schemas.py, seed.py
│   └── tests/                         # 9 pytest suites covering all endpoints, AI, external auth & 10k export
├── frontend/src/                      # React + TypeScript SPA, API client, and 8 Vitest test suites
├── docs/integrations/external-auth-events.md
└── examples/external_auth_demo.py     # Standalone server-side external auth integration demo
```

### 11.2 Environment Variables and Runbook

| Variable | Handling & purpose |
| --- | --- |
| `POSTGRES_PASSWORD`, `DATABASE_URL` | Generated by `scripts/setup.py` into ignored `.env`; `db` accessible only on internal `data` network. |
| `DEMO_USERNAME`, `DEMO_PASSWORD_HASH` | Single local operator (`operator`); salted PBKDF2-SHA256 (`600,000` iterations). |
| `SESSION_SIGNING_KEY` | Random 48-byte URL-safe secret generated at setup for `itsdangerous` cookie signing. |
| `COOKIE_SECURE`, `ALLOWED_ORIGINS` | Cookie `Secure` flag (default false for local HTTP) and allowed origin list (`localhost:5173`, `localhost:8000`). |
| `COWRIE_LOG_PATH` | Read-only Cowrie JSON log path inside `collector` (`/logs/cowrie.json`). *(Replaces obsolete `CYBERBEE_DATASET_ID`.)* |
| `API_PORT`, `FRONTEND_PORT` | Optional host loopback port overrides (defaults `8000` and `5173`). |
| `INTEGRATION_CLIENTS_JSON` | Optional JSON array of approved external integration clients (`source_id`, `dataset_name`, `token_sha256`/`token_hash`, `allowed_metadata_keys`). |
| `INTEGRATION_RATE_LIMIT_PER_MINUTE`, `INTEGRATION_RATE_WINDOW_SECONDS`, `INTEGRATION_MAX_PAYLOAD_BYTES`, `INTEGRATION_TRUST_PROXY`, `INTEGRATION_ALLOW_INSECURE_HTTP` | Optional tuning and TLS-proxy controls for `/api/v1/integrations/*`. |

**Standard Startup & Verification Commands:**
1. `python scripts/setup.py`
2. `docker compose config --quiet`
3. `docker compose up -d --build --wait --wait-timeout 120`
4. `docker compose exec -T backend python -m pytest -q backend/tests collector/tests`
5. `docker compose exec -T frontend npm run build` and `docker compose exec -T frontend npm test`

---

## 12. Scope Boundaries, Technical Baseline and References

### 12.1 Explicit Scope Limits

CyberBee intentionally excludes: public internet exposure without operator-managed TLS termination, real victim credential storage, interactive shell/malware capture beyond Cowrie's disabled-channel emulation, active external scanning, threat-actor attribution, enterprise multi-user RBAC/SSO, external LLM/cloud AI API calls, persistent server-side analysis history, and automated email alerting. **Local supervised session classification (`session-rf-v1`)** and **server-to-server external authentication ingestion (`/api/v1/integrations/auth-events`)** are implemented and supported.

### 12.2 Final Implementation Baseline Summary

| Area | Final implemented state |
| --- | --- |
| **Honeypot & collector** | Cowrie `3.1.10` (SSH-only, `ssh-lab` internal network) + Python 3.12 collector routed strictly to `COWRIE_DATASET_ID` (`cowrie`). |
| **Synthetic demo data** | `backend/app/seed.py` seeds 80 sessions (120 baseline events + 65 behavioral demo sessions) into `SYNTHETIC_DATASET_ID` (`synthetic`). |
| **External auth integration** | Implemented optional extension (`POST /api/v1/integrations/auth-events[/batch]`) routing per-`source_id` into isolated `external` datasets. |
| **Database** | PostgreSQL 16 with application tables (`datasets`, `events`, `session_behavior_labels`) and Alembic migrations `0001`–`0005`. |
| **Analysis & AI** | Three deterministic rules (`F-01`–`F-03`) + scikit-learn `1.7.2` Random Forest (`session-rf-v1`) trained on explicit labels and served through in-memory snapshots. |
| **Dashboard & exports** | React 19 / TypeScript / Vite SPA (`Datasets`, `Overview`, `Events`, `Sessions`, `Findings`, `AI Analysis`, `Reports`) + on-demand CSV/PDF downloads. |

### 12.3 References

- `[R1]` Cowrie Documentation & Output Event Reference — https://docs.cowrie.org/en/stable/OUTPUT.html
- `[R2]` FastAPI Documentation — https://fastapi.tiangolo.com/
- `[R3]` PostgreSQL 16 Documentation — https://www.postgresql.org/docs/16/
- `[R4]` SQLAlchemy 2 & Alembic Documentation — https://docs.sqlalchemy.org/en/20/ ; https://alembic.sqlalchemy.org/
- `[R5]` scikit-learn `RandomForestClassifier` Documentation — https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.RandomForestClassifier.html
- `[R6]` Docker Compose Documentation — https://docs.docker.com/compose/
- `[R7]` React & Vite Documentation — https://react.dev/ ; https://vite.dev/
- `[R8]` ReportLab User Guide — https://docs.reportlab.com/
- `[R9]` OWASP Password Storage Cheat Sheet — https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html
- `[R10]` scikit-learn `IsolationForest` Documentation (comparison baseline) — https://scikit-learn.org/stable/modules/generated/sklearn.ensemble.IsolationForest.html
