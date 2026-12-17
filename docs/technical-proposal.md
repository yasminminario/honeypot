# CyberBee — Technical Proposal


## 1. Introduction and Proposed Software Solution

CyberBee is a planned cybersecurity teaching and enterprise-training platform focused on SSH authentication telemetry. A contained Cowrie honeypot will record controlled failed and simulated successful logins, plus connection/session events. A separate collector will sanitize and store events for timeline analysis, filtering, rule-based findings and export. The MVP does not capture real user credentials or provide real shell access. Its primary users are ECE students and instructors studying attack behavior, as well as company trainees participating in supervised cybersecurity exercises. Users will inspect event timelines, apply filters, review individual interactions and export investigation reports. The software architecture includes an optional AI grouping capability, but basic analysis and reporting must work without it. This proposal sets out requirements, data flow, deployment assumptions, test scenarios and proposed acceptance measures to guide the team’s subsequent implementation decisions.

## 2. Functional Requirements and User Workflows

| ID | Functional feature / behavior | Priority | Verification method |
| --- | --- | --- | --- |
| FR-01 | Record and store authentication honeypot interactions, including timestamps, test source IPs, event types, login outcomes and activity details. | MVP | Generate controlled login events; verify capture and persistence in stored logs. |
| FR-02 | Search and filter events by date, time, event type and source IP address. | MVP | Apply search terms and filters; compare displayed matches with expected records. |
| FR-03 | Display the event timeline chronologically and allow inspection of individual event details. | MVP | Load sample events; verify ordering and displayed fields. |
| FR-04 | Generate investigation reports summarizing honeypot activity and export findings in supported formats such as CSV or PDF. | MVP | Export a report and compare its content with selected source records. |
| FR-05 | Optionally classify or group related events using AI to highlight suspicious activity patterns. | Optional / feasibility dependent | If implemented, assess grouping and classifications against a labelled test sample. |

## User Workflow 1 — ECE Learner Investigates a Simulated Event

1.  Open CyberBee and select a prepared authentication honeypot dataset.
2.  View the timeline and identify authentication activity.
3.  Filter by date, event type or source IP address.
4.  Inspect a selected event, including its recorded login outcome.
5.  Examine suspicious interactions and their sequence.
6.  Generate and export an investigation report.

Expected output: An investigation report summarizing the suspicious activities identified in the simulated dataset.

## User Workflow 2 — Company Trainee Investigates the Same Dataset

1.  Open CyberBee and select the same prepared dataset.
2.  Review the timeline to identify unusual activity.
3.  Search and filter events to investigate particular authentication attempts.
4.  Examine individual records and potential patterns.
5.  Prepare an investigation summary based on the observed activity.
6.  Generate and export a report for training assessment or review.
Expected output: A structured cybersecurity investigation report containing relevant events, observations and findings.

## 3. Non-Functional and Performance Requirements

The following targets are proposed for validation, not measured results.

| ID | Quality attribute | Proposed target | Measurement method |
| --- | --- | --- | --- |
| NFR-01 | Log accuracy | At least 90% of scripted authentication events logged correctly (proposed). | Compare the scripted attempts with stored records. |
| NFR-02 | Search performance | Results displayed within 3 seconds for 10,000 events (proposed). | Time multiple search and filter requests. |
| NFR-03 | Report generation | Reports generated within 10 seconds for 10,000 events (proposed). | Measure report generation using sample datasets. |
| NFR-04 | Security | 100% of unauthorized dashboard access test cases blocked (proposed). | Test application login and permissions separately from the honeypot login endpoint. |
| NFR-05 | Dataset isolation | Zero events assigned to or returned under the wrong dataset (proposed). | Load two datasets with distinct events; verify all API results are scoped by dataset ID. |

## 4. Software Architecture, Data Flow and Runtime Assumptions

### 4.1 Proposed Software Architecture Diagram

Figure 1 presents the proposed pipeline. It remains a design view, not a deployed system. The isolated test area contains the authentication honeypot, while the optional AI component is outside the core reporting path.

![Software Architecture](img/software-architecture.png)

*Figure 1. CyberBee software architecture (contributed by Sarthak).*

### 4.2 Software Components

| Component | Purpose | Input | Output | Candidate software |
| --- | --- | --- | --- | --- |
| Isolated Authentication Honeypot Service | Simulates a login endpoint and captures authorized test authentication activity without exposing a real shell. | Controlled test login traffic | Authentication attempts, outcomes and service logs | Cowrie SSH only |
| Event/Log Collector | Receives and normalizes honeypot records. | Honeypot events and service logs | Structured events | Python 3.12 |
| Log Storage | Persists event records for later review. | Structured events | Stored records | PostgreSQL 16 FastAPI + deterministic |
| Analysis/Processing | patterns. | Stored records | Report-ready findings | rules |
| Optional AI Grouping | Groups or summarizes related findings, if feasible. | Analysis findings | Optional grouped findings | Not in MVP |
| Web Dashboard & Reports | Presents findings and exports reports to authorized users. | Report-ready data and optional groups | Web views and exported reports | React + FastAPI exports |

### 4.3 Data Flow and Interfaces

1.  An approved simulated authentication attempt reaches the isolated honeypot, which records an event
without authenticating a user to a real host.
2.  The Event/Log Collector receives and normalizes the event.
3.  Log Storage persists the structured record for later review.
4.  Analysis/Processing reads stored records and creates report-ready findings.

5.  The dashboard presents findings to authorized viewers; optional AI grouping may add summarized
findings. The interface formats are specified for implementation: Cowrie JSON-lines as source, sanitized normalized records in PostgreSQL, JSON responses for the API, and CSV/PDF for exports.

| From | To | Data exchanged | Proposed format |
| --- | --- | --- | --- |
| Honeypot Service | Event/Log Collector | Authentication events and service logs | Log entry |
| Event/Log Collector | Log Storage | Structured events, including timestamp and event type | JSON event |
| Log Storage | Analysis/Processing | Stored event records | Structured records |
| Analysis/Processing | Web Dashboard & Reports | Findings and event counts | JSON summary |
| Analysis/Processing | Optional AI Grouping | Findings to group (if enabled) | List of findings |
| Optional AI Grouping | Web Dashboard & Reports | Grouped findings (if enabled) | JSON summary |

Software boundaries. All honeypot traffic is limited to authorized clients in an isolated test environment. The honeypot login surface and the dashboard’s user authentication serve different purposes: the former collects simulated attempts; the latter protects access to logs and reports. Logs and exports must be accessible only to approved users and processes. The test environment must not expose campus, thirdparty or production systems.

### 4.4 Runtime Assumptions

Use an existing team computer to run isolated Docker Compose services: Cowrie, a Python log collector, a FastAPI backend, PostgreSQL and a React frontend. Detailed isolation and configuration are specified in Sections 4.5–4.7 and 12; no new physical hardware is required.

### 4.5 Selected Technology Stack

The following choices define the MVP implementation baseline. They are selected design choices, not claims that software has been built or tested. Compatible releases are to be pinned in the repository lockfiles when installation starts.

| Layer | Selected implementation | Reason / fixed responsibility |
| --- | --- | --- |
| SSH authentication honeypot | Cowrie, SSH-only, low-/medium-interaction emulated service | Produces structured login success/failure and session events; prohibit real shell access and non-test exposure. |
| Ingestion | Python 3.12 worker | Reads Cowrie JSON lines, allowlists fields, removes passwords, deduplicates and inserts events. |
| API and analysis | Python 3.12, FastAPI, Pydantic | REST endpoints, input validation, filtered queries, summaries and three deterministic alert rules. |
| Database | PostgreSQL 16, SQLAlchemy 2, Alembic | Exactly two application tables: datasets and events. PostgreSQL JSONB stores safe optional event attributes. |
| Frontend | React + TypeScript + Vite | Local dashboard: datasets, overview, events/timeline, session view, findings and report export. |
| Reporting | CSV (Python csv) and PDF (ReportLab) | Generated on demand; no reports table or persistent generated files. |
| Orchestration | Docker Compose | Isolated Cowrie/test-client network; API and UI bound to localhost; PostgreSQL internal only. |
| Tests | pytest + HTTPX; Playwright for E2E | Repeatable unit, integration, and user-workflow tests. |
| Work management | GitHub and GitHub Projects | One repository, issues, pull requests, required review and documented test evidence. |

### 4.6 Deployment Boundary and Security Design

The architecture uses three logical zones: (1) isolated SSH test network for Cowrie and an authorized test client, (2) internal service network for collector/API/database, and (3) localhost-only web access for the developer. The SSH service listens on container port 2222, and the test client connects within the isolated environment. Set the dedicated Docker test network to internal: true, attach only Cowrie and the test client to it, and attach the collector through a separate internal service network. No router port forwarding, public IP bindings, campus scanning, proxy-to-real-host mode or production target is permitted. Configure Cowrie test-only authentication policy with deterministic sample credentials for the authorized acceptance fixtures. Cowrie login success means a simulated authentication outcome only. It never authenticates the visitor to CyberBee’s dashboard or grants access to the actual operating system. The application uses one local demonstration account loaded from environment secrets; it is deliberately not a multi-user enterprise identity platform.

### 4.7 Event Processing and Failure Handling

| Step | Specified behavior | If it fails |
| --- | --- | --- |
| Input | Use Cowrie JSON logging; read newline-delimited objects in chronological source order. | Malformed lines are counted and skipped with a safe diagnostic. |
| Normalize | Allowlist eventid, timestamp, session, src_ip, username, protocol and selected metadata. Drop password, key material, raw commands and unnecessary identifiers. | Reject bad timestamp, missing session or unsupported protocol. |
| Deduplicate | Compute a SHA-256 fingerprint from dataset_id + canonical safe event data; UNIQUE(dataset_id,fingerprint). | Duplicate records do not create new rows. |
| Persist | Write normalized event records with PostgreSQL transaction; re-read from start after restart (safe because of unique fingerprints). | Roll back and retry on transient database faults. |
| Analyze | Compute findings from stored events on demand; no model training or AI inference in MVP. | Show a clear error or empty result, not fabricated findings. |
| Output | Restrict dashboard/API to local authorized operator; sanitize CSV/PDF exports. | No leaking stack trace or secrets. |

## 5. Proposed Test Setup and Test Scenarios

The test environment comprises a permitted test client, isolated Cowrie SSH service, log collector, local PostgreSQL database, FastAPI service and browser dashboard. Use only synthetic credentials and project-authorized traffic. Test input is generated in the approved sandbox only.

### 5.1 Functional Test Scenarios

| ID | Objective / input | Planned procedure | Expected result | Safeguard |
| --- | --- | --- | --- | --- |
| T-01 | Simulated accepted and rejected SSH authentication attempts. | Generate controlled attempts; submit to isolated honeypot; check logs. | Each attempt produces an event with available timestamp and outcome; no real shell is provided. | Synthetic credentials; no outside targets. |
| T-02 | Filtering by multiple event attributes. | Prepare varied records; apply dashboard filters; compare results. | Only matching events are displayed. | Controlled data and authorized access. |
| T-03 | Chronological event timeline. | Load records with different timestamps; inspect ordering. | Correct chronological order and event details. | No personal data. |
| T-04 | Report export based on stored events. | Select events; export report; compare against source records. | No missing or duplicated records. | Authorized exports only. |
| T-05 | Application access and environment isolation. | Test authorized and unauthorized dashboard accounts; check network boundaries. | Permissions enforced and test area isolated. | All checks inside authorized test setup. |

### 5.2 Planned Data Sources

Scripted authentication interactions are the primary test input. Authorized historical honeypot traces and appropriately licensed public cybersecurity datasets may supplement them after review.

| ID | Data source | Preparation and use | Expected result | Safeguard |
| --- | --- | --- | --- | --- |
| D-01 | Simulated SSH login activity | Prepare synthetic successful/unsuccessful authentication outcomes; send controlled attempts; review event records. | Login attempts and outcomes recorded with timestamps. | No genuine passwords or external logins. |
| D-02 | Honeypot service event logs | Generate and collect activity logs; review normalization. | Log entries converted to structured records. | Keep honeypot isolated; avoid real user data. |
| D-03 | Public cybersecurity datasets | Check source/license; select relevant records; prepare for analysis. | Approved usable analysis records. | Honor license and usage restrictions. |
| D-04 | Previously collected honeypot traces | Obtain authorization; review fields; sanitize and prepare. | Approved historical records suitable for pattern analysis. | Remove sensitive information. |
| D-05 | Simulated security events | Prepare varied event types/timestamps; submit for processing; review records. | Details available for timeline and filtering. | Synthetic records without personal data. |

### 5.3 Security Safeguards

All tests are restricted to an authorized isolated environment, with controlled clients and synthetic credentials. The system will not use real targets or production networks. Logs and exported reports will be access-controlled, and records must be screened for sensitive content.

| ID | Safeguard test | Planned check | Expected result | Protection |
| --- | --- | --- | --- | --- |
| S-01 | Environment isolation | Review virtual network separation and exposed services. | No path to production or unauthorized external networks. | Restricted virtual networking. |
| S-02 | Dashboard user access control | Try authorized and unauthorized application accounts. | Only permitted access succeeds. | Authentication and access permissions. |
| S-03 | Sensitive data protection | Inspect events for real credentials or personal data. | No real passwords or unnecessary personal information retained. | Synthetic test values; sanitization. |
| S-04 | Safe authentication interactions | Send controlled simulated login attempts; review captured events. | Events recorded without affecting real systems or granting a usable shell. | Approved client and isolated environment. |
| S-05 | Log and report protection | Test permissions on stored logs and reports. | Only authorized users can access or export records. | Restrict log and export access. |

## 6. Measurement Criteria and Acceptance Tests

These are proposed MVP pass/fail thresholds linked to the preceding requirements and tests. No acceptance tests have yet been executed.

| Related IDs | Metric | Calculation / observation | Proposed pass threshold | Evidence |
| --- | --- | --- | --- | --- |
| FR-01; NFR-01; T-01; D-01/02/05 | Authentication event capture accuracy | Correctly logged scripted attempts / total scripted attempts × 100 | ≥ 90% | Test attempts and stored logs |
| FR-02; T-02 | Filter correctness | Compare displayed and expected matching records | 100% match | Expected records and screenshots |
| FR-02; NFR-02; T-02 | Search/filter latency | Elapsed time to display results for 10,000 events | ≤ 3 seconds | Timing records |
| FR-03; T-03 | Timeline and event details | Compare order and fields with source dataset | 100% correct | Dataset and screenshots |
| FR-04; T-04 | Report export fidelity | Compare exported records with selected source events | No missing or duplicates | Reports and source records |
| FR-04; NFR-03; T-04 | Report generation time | Elapsed time for a report based on 10,000 events | ≤ 10 seconds | Timing records |
| FR-01–04; Workflows 1–2 | User task completion | Required workflow steps successfully completed / total × 100 | 100% of required steps | Workflow checklist and reports |
| NFR-04; T-05; S-02/05 | Dashboard access control | Unauthorized access attempts blocked; verify permitted access | 100% blocked; authorized access works | Access records and permissions |
| NFR-05; T-05 | Cross-dataset event isolation | Query a dataset using event IDs belonging to another dataset and compare expected counts. | Zero cross-dataset records returned | Two seeded datasets, API results and rejected cross-dataset detail lookup |
| T-05; S-01 | Environment isolation | Review network and service configuration | All isolation checks pass | Configuration and checklist |
| S-03 | Sensitive data protection | Review stored records for real credentials and personal information | Zero exposures | Reviewed logs |
| S-04 | Safe test interactions | Confirm attempts remain in approved isolated environment | 100% approved and isolated | Activity logs and checklist |
| D-03/04 | Dataset compliance | Check authorization, license and sanitation, as relevant | 100% approved | Dataset references and licenses |

Acceptance criteria are proposed targets pending measurement and review. They do not represent achieved results; the team will collect test evidence and report actual values.

## 7. Database Design — Minimal Two-Table Model

The project uses exactly TWO relational tables. Datasets group independent training runs; events contain normalized connection and authentication records. A session is represented by session_key in the events table and aggregated with SQL GROUP BY; findings are calculated when queried; exports are generated in memory. Therefore, there are no separate users, sessions, attempts, findings, or reports tables.

### 7.1 Entity-Relationship Diagram

The entity-relationship model below is included as editable Mermaid source, followed by the original diagram image.

```mermaid
erDiagram
    DATASETS ||--o{ EVENTS : contains
    DATASETS {
        uuid id PK
        varchar name
        varchar source_type
        timestamp created_at
        text description
    }
    EVENTS {
        uuid id PK
        uuid dataset_id FK
        varchar fingerprint
        varchar session_key
        timestamp occurred_at
        varchar event_type
        inet source_ip
        varchar username
        boolean simulated_success
        jsonb details
    }
```

![Database ER Diagram](img/database-er-diagram.png)

### 7.2 Data Dictionary and SQL Constraints

| Table / field | Type | Required rule | Purpose |
| --- | --- | --- | --- |
| datasets.id | UUID | PK; generated | Dataset identity |
| datasets.name | VARCHAR(120) | NOT NULL | Training dataset title |
| datasets.source_type | VARCHAR(20) | NOT NULL; CHECK IN (simulated, imported) | Origin |
| datasets.description | TEXT | Nullable | Dataset purpose |
| datasets.created_at | TIMESTAMPTZ | NOT NULL; default now() | UTC creation time |
| events.id | UUID | PK; generated | Internal event ID |
| events.dataset_id | UUID | NOT NULL; FK → datasets.id ON DELETE CASCADE | Owner dataset |
| events.fingerprint | CHAR(64) | NOT NULL; UNIQUE(dataset_id,fingerprint) | Idempotent imports |
| events.session_key | VARCHAR(128) | NOT NULL | Original Cowrie session reference |
| events.occurred_at | TIMESTAMPTZ | NOT NULL | UTC event time |
| events.event_type | VARCHAR(100) | NOT NULL | Cowrie eventid |
| events.source_ip | INET | Nullable | Authorized test source |
| events.username | VARCHAR(255) | Nullable | Attempted username only |
| events.simulated_success | BOOLEAN | Nullable for non-login events | True for simulated login acceptance; false for failed login |
| events.details | JSONB | NOT NULL; default {} | Allowlisted non-secret metadata |

Required indexes: (dataset_id, occurred_at DESC), (dataset_id, event_type, occurred_at DESC), (dataset_id, session_key), (dataset_id, source_ip, occurred_at DESC). The unique (dataset_id, fingerprint) index prevents replay duplication. Delete dataset and events only through a localhost-only administrative action with explicit confirmation; application defaults to read-only datasets after import.

### 7.3 Canonical Event Contract

Example accepted record: {"eventid":"cowrie.login.failed","timestamp":"2026-1203T10:00:00Z","session":"test-001","src_ip":"192.0.2.10","username":"student"}. The collector maps this to events.event_type, occurred_at, session_key, source_ip and username; simulated_success=false. For cowrie.login.success set simulated_success=true. Other event types keep simulated_success=null. For connection events username is null. Crucial privacy rule: Cowrie’s source login events can contain password fields. NEVER persist those fields, include them in details JSONB, retain them in collector diagnostics or export them. Keep source Cowrie logs on a temporary test-only volume; delete source logs after verification when approved, and do not commit them to GitHub.

### 7.4 Seed and Query Examples

Seed exactly one demo dataset named “SSH Authentication Lab” (source_type=simulated), then import at least 100 deterministic events for early feature tests. For performance tests generate 10,000 synthetic events across 100 synthetic sessions. Use reserved documentation IP ranges (192.0.2.0/24 or 198.51.100.0/24). Summary metrics are COUNT(*), COUNT(DISTINCT session_key), failed/successful login counts and grouped counts by source_ip, username and day. The event detail view always filters by BOTH dataset_id and event ID.

## 10. Backend API, Findings and Security

### 10.1 API Contract

All endpoints use /api/v1. JSON timestamps are UTC ISO 8601. Lists use page (default 1), page_size (default 25, max 100), and ascending/descending order (default newest first). Authentication is one local demo account: username and salted password hash configured through environment secrets, not stored

in PostgreSQL. Login issues an HttpOnly, SameSite=Strict, signed session cookie expiring after 8 hours; logout clears it. Protect modifying requests with same-origin checks; never commit secrets. No public sign-up, password reset or multi-user permissions in MVP.

| Method / endpoint | Specified behavior |
| --- | --- |
| POST /auth/login | Validate local demo credentials; issue 8-hour session cookie; return generic error on failure. |
| POST /auth/logout | Clear cookie; require same origin. |
| GET /auth/me | Return demo account state without credential fields. |
| GET /datasets | List available seeded/imported datasets. |
| GET /datasets/{id}/summary | Return event/session counts, login outcomes, per-day series, top usernames/source IPs. |
| GET /datasets/{id}/events | Query filters: from, to, event_type, source_ip, username, simulated_success; paginate; include safe fields only. |
| GET /datasets/{id}/events/{eventId} | Return detail only if event belongs to dataset. |
| GET /datasets/{id}/sessions | Aggregate by session_key; show start/end times, event/login counts, source IP. |
| GET /datasets/{id}/sessions/{sessionKey} | Return ordered events in session. |
| GET /datasets/{id}/findings | Run fixed three rules on filtered events and return calculated findings, not stored rows. |
| GET /datasets/{id}/export?format=csv\|pdf | Apply same authorized filters, stream report directly; do not save file to DB. |
| GET /health | Local liveness and DB connectivity without details. |

### 10.2 Deterministic Analysis Rules

| Rule | Trigger and grouping | Displayed result |
| --- | --- | --- |
| F-01 Repeated failures | At least 5 failed SSH login events from one source IP within any rolling 5-minute window. | Medium severity; IP, window, attempt count and evidence event IDs. |
| F-02 Repeated username | At least 5 failed SSH login events for one username within 10 minutes in a dataset. | Low severity; username, count, dates and event IDs. |
| F-03 Simulated success after failure | For one source IP, at least 3 failed logins followed by a simulated success within 10 minutes. | High severity training alert; clearly label success as honeypot simulation. |

Findings are recomputed from database records. Deduplicate finding display by rule + dataset + grouping key + window start; order newest first. Show event links so every alert is traceable. AI-based grouping remains outside the MVP and is not required for acceptance.

### 10.3 Error Handling and Performance

Return 400 for bad filters, 401 for missing/expired authentication, 404 for nonexistent dataset or event, 422 for invalid request values and 500 with generic message for unexpected errors. API must not show source passwords or full stack traces. Benchmarks: search/filter results within 3 seconds for 10,000 rows, CSV/PDF report generation within 10 seconds for a 10,000-row dataset, and correct event capture for at least 90% of scripted events, as already proposed in Section 3. Test each result using repeatable fixtures before claiming compliance.

## 11. Frontend Pages and Reporting

| View | Contents and required behavior |
| --- | --- |
| /login | Demo operator login with validation and generic error messages. |
| /datasets | Datasets table; select “SSH Authentication Lab”. |
| /datasets/:id/overview | Cards: total events, unique sessions, failed logins, simulated successes. Charts: daily attempts and most frequent source IPs. |
| /datasets/:id/events | Timestamped events table with source IP, event type, username and success flag; filters, paging and row detail. |
| /datasets/:id/sessions | Session list generated from grouped event records; select session to see timeline. |
| /datasets/:id/findings | Rule-based cards with category, severity and linked evidence. |
| /datasets/:id/reports | Choose CSV or PDF and active filters; download immediately without stored report history. |
| /settings | View demo session information; logout. |

### 11.1 User Experience and Export Format

Keep the selected dataset visible in the navigation. All dates in the UI use UTC with timezone label. Loading, no-results and error states must be provided on every data view. Controls must support keyboard navigation and readable contrast. Never display raw passwords. Event exports use columns: event_id, session_key, occurred_at_utc, event_type, source_ip, username, simulated_success. Escape CSV fields starting with =, +, -, or @ to mitigate spreadsheet formula injection. PDF reports show dataset, UTC generation time, active filters, aggregate counts and finding summaries, plus “Controlled simulation / educational use”.

## 12. Implementation Roadmap and Delivery Checklist

This is a sequence from the start of implementation. Each stage has a concrete completion gate. Team members can work in parallel only after shared API and event contracts are agreed.

| Week / stage | Deliverables | Definition of done |
| --- | --- | --- |
| 1 — Repo + isolation | GitHub structure; Docker Compose; Cowrie SSH-only test service; test client; .env.example; documented port/network isolation. | Only authorized test client can reach honeypot; no public exposed service; services start from README. |
| 2 — Database + API shell | Two tables, Alembic migration, seeded dataset; FastAPI /health, login/logout, dataset endpoint. | Fresh migrations pass; demo account logs in; two-table schema matches Section 8. |
| 3 — Collector | Cowrie JSON parser, allowlist, password stripping, event fingerprint, database ingestion. | Simulated success and failures reach DB; replay adds no duplicate; stored events have no secrets. |
| 4 — Dataset analysis UI | Summary/filter/session API; React login, datasets, overview, events, sessions. | User can select dataset, filter and inspect a correct time-ordered SSH session. |
| 5 — Findings + exports | Implement three deterministic rules; findings page; CSV/PDF downloads. | Rule fixtures yield exact expected findings; downloaded reports match filtered rows. |
| 6 — Functional + security tests | T-01–T-05, data source checks and safeguards; local unauthorized access and isolation validation. | All cases have pass/fail evidence; access outside approved zone blocked. |
| 7 — Benchmark + robustness | 10,000-event fixture, capture accuracy, 3-second search, 10-second reports, restart/replay tests. | Actual measurements recorded; failures fixed or explicitly reported. |
| 8 — Consolidation | Clean setup README, screenshots, architecture/ERD, test evidence, final group review. | Another member can deploy and reproduce the two user workflows unaided. |

### 12.1 Repository Layout

cyberbee/ → infra/ (compose and configuration), honeypot/ (Cowrie settings), collector/ (reader and tests), backend/ (FastAPI, SQLAlchemy, migrations, tests), frontend/ (React), tests/fixtures/ (synthetic JSONL and expectations), docs/ (architecture, setup, acceptance evidence), .github/workflows/ (CI checks). Each pull request links an issue, explains verification, and requires one teammate review. Do not commit .env files, authentic credentials, raw SSH source logs, database volumes or generated reports.

### 12.2 Milestone Dependencies

Critical path: Cowrie configuration → normalized event contract → database migration → collector → filtered API → UI → rules and exports → integrated tests → benchmark. Frontend screens may be developed against mocked JSON responses while the collector is built. Unit tests for deterministic rules can run from fixtures without starting Cowrie.

### 12.3 Acceptance and Demo Script

Start the isolated stack from README; log in; select the seeded dataset; generate controlled SSH failed and simulated accepted logins from the test client; verify timestamps and source IPs; navigate to events and one session; apply date/type/IP filters; trigger and inspect one rule-based finding; export matching CSV and PDF; demonstrate rejected unauthorized dashboard access; show the recorded 10,000-row performance results. Record discrepancies honestly if any step fails.

## 11. Operations, Risk Controls and Remaining Gates

### 11.1 Environment and Runbook

| Configuration | Specified handling |
| --- | --- |
| DATABASE_URL | Internal PostgreSQL URL supplied through .env; never exposed to browser. |
| DEMO_USERNAME / DEMO_PASSWORD_HASH | Operator-only credentials provided locally; no defaults committed. |
| SESSION_SIGNING_KEY | Random local secret generated at setup; rotate before demonstrations if exposed. |
| CYBERBEE_DATASET_ID | ID of seed dataset used by collector; set before ingesting events. |
| COWRIE_LOG_PATH | Read-only mounted Cowrie JSON-lines file path for collector. |
| Ports and networks | UI/API available on localhost only. Cowrie port 2222 accessible only inside dedicated test network. Database internal network only. |
| Startup/shutdown | docker compose up -d --build; run Alembic upgrade; load fixtures; docker compose down (keep data volume for ordinary shutdown). |

### 11.2 Quality Checks and Risks

Run Python formatting/static checks, pytest and API tests, frontend build/type check, browser end-to-end flows and a fresh-install deployment check before declaring a milestone complete. CI runs without connecting to any external SSH target. Risk mitigations: isolated honeypot network, password removal before DB storage, synthetic datasets, reproducible imports, strict two-table schema and limiting the MVP to SSH authentication telemetry. If Cowrie logging differs from assumptions, capture a synthetic fixture and update the collector mapping rather than widening project scope.

### 11.3 Explicit Scope Limits

Not included: public internet deployment, real victim credential collection, shell/command simulation beyond the Cowrie service’s inherent capabilities, malware downloads, active scanning, attack attribution, enterprise SSO, multi-user roles, model training, external AI calls, automatic email alerts or persistent reports. These exclusions keep the proposed platform buildable with existing resources while retaining the educational and enterprise-training workflows.

### 11.4 Approval and Validation Gates

The team can follow the defined technical baseline without making routine architecture choices. External authorization is still required for any network exposure beyond the isolated local lab; local host resources and applicable university network policies must be checked before running the stack. The numerical acceptance targets remain provisional until measured and reviewed. No tests, deployments or results are claimed as already completed.

## 12. Technical Feasibility, Design Baseline and References

### 12.1 Feasibility and Dependencies

The scoped MVP uses free/open-source software and existing team computers. It is intentionally limited to an SSH authentication honeypot, a two-table database, deterministic analysis and local dashboard/reporting. The implementation sequence and objective exit checks are set out in Section 11. Main dependencies: Docker-capable team computer, approved isolated network, synthetic SSH test client, reviewed Cowrie settings and time for integration/performance tests. External network exposure remains excluded. All working assumptions are specified in Sections 4, 8–12.

### 12.2 Confirmed Choices and External Gates

| Decision | Current position / next step | Confirmation |
| --- | --- | --- |
| Honeypot | Cowrie, SSH-only; isolated simulated authentication | Only local test access |
| Backend and collector | Python 3.12 / FastAPI / sanitized JSON lines | Use synthetic test fixtures |
| Database | PostgreSQL with TWO tables: datasets, events | Migration checked at setup |
| Dashboard | React + TypeScript + Vite; local-only demo account | Single account for MVP |
| Reports | CSV and PDF generated on demand; no persistence | Verify safe exports |
| AI grouping | Excluded from MVP | Optional future extension |

### 12.3 References and Official Technical Documentation

[R1] Cowrie, Output Event Code Reference — https://docs.cowrie.org/en/stable/OUTPUT.html [R2] Cowrie project and installation — https://docs.cowrie.org/ [R3] FastAPI official documentation — https://fastapi.tiangolo.com/ [R4] PostgreSQL 16 documentation — https://www.postgresql.org/docs/16/ [R5] SQLAlchemy 2 documentation — https://docs.sqlalchemy.org/en/20/ ; Alembic — https://alembic.sqlalchemy.org/ [R6] Docker Compose documentation — https://docs.docker.com/compose/ [R7] React documentation — https://react.dev/ ; Vite — https://vite.dev/ [R8] OWASP Password Storage Cheat Sheet — https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html
