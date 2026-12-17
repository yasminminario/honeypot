# CyberBee Software Architecture

## Documentation

- [Problem Statement](docs/problem-statement.md)
- [Project Charter](docs/project-charter.md)
- [Technical Proposal](docs/technical-proposal.md)

## Local development

The starter provides operator login, a dataset list, and a recent-events list and detail view.

Install Docker Desktop with Linux containers enabled and Python 3.12. Run these commands in PowerShell from the repository root.

```powershell
python scripts/setup.py
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 120
```

Setup prompts for a local operator password and writes the generated settings to the ignored `.env` file. Use the username `operator` and the password you entered at [the dashboard](http://localhost:5173). Open [FastAPI's interactive docs](http://localhost:8000/docs) for the API. The migration service runs Alembic, seeds 80 sessions into **Synthetic Demo Data** (including explicitly marked synthetic training labels), and initializes **Cowrie Captured Events** for the isolated SSH lab.

### Verify an SSH authentication event

Use the isolated Compose client with the committed synthetic lab credentials only. This command requests authentication without opening a shell channel.

```powershell
docker compose run --rm --build ssh-client
```

At the password prompt, enter `synthetic-lab-only` for a simulated success, or `synthetic-incorrect` for a failure. After a successful login, press Ctrl+C to close the connection. Wait a few seconds, then open **Cowrie Captured Events → Sessions**. A session timeline shows `cowrie.session.connect`, the login outcome, and `cowrie.session.closed` after disconnect. Connection and closure events have no authentication outcome. The synthetic seed contains authentication events only.

The frontend and API are published on IPv4 loopback. PostgreSQL and Cowrie have no host port mappings. Cowrie and the test client share an internal network, and the collector reads the Cowrie JSON file from a read-only mount. The application stores allowlisted telemetry fields. Source logs can contain the synthetic passwords and stay in the local Docker volume.

### Supervised session AI assessment

Open a session and select **Analyze with AI**. From **Findings**, use **Sessions for AI assessment** to open each related session. Assign one explicit **Anomalous**, **Not anomalous**, or **Unlabeled** session label before expecting it to contribute to training. Labels live once per `(dataset_id, session_key)` in `session_behavior_labels`; they are not copied onto event rows. The API supports `GET` and `PUT /api/v1/datasets/{id}/anomalies/labels`. Predictions are returned separately and are never written back as labels. Only `operator` and `synthetic_fixture` label sources are stored; the demo labels are synthetic examples, not independently verified attack ground truth.

`session-rf-v1` uses scikit-learn `RandomForestClassifier` on session features: failed and successful authentication counts, success ratio, authentication span, log attempt rate, and cyclic UTC start time. The classifier requires at least five labeled sessions per class and ignores `unlabeled` rows. A Random Forest handles nonlinear feature interactions and the mixed numeric scales without feature standardization; `class_weight="balanced_subsample"` mitigates moderate class imbalance. Unlike the prior Isolation Forest, it learns the supplied class labels instead of applying an unlabeled contamination cutoff. No probability is shown: uncalibrated `predict_proba` values are not confidence estimates.

Session-level and dataset-wide analysis retain in-memory model/results and explicit training actions. Per-session assessments train only on labeled sessions from the same dataset that ended before the target session; the target's own label is excluded. **Retrain and reassess** rebuilds the cached model. Dataset-wide `POST /api/v1/datasets/{id}/anomalies/train` trains on available labeled sessions and classifies only unlabeled sessions; `GET /api/v1/datasets/{id}/anomalies` returns the status, class counts, and predictions. Both paths consider authentication sessions quiet for 30 minutes and at most 2,000 sessions.

Legacy behavior and root-cause evidence: the old feature calculation used `attempts * 60 / max(duration_seconds, 1)`, so 66 attempts over 60 ms appeared as about 3,960/min instead of about 66,000/min. In a reproduction with 60 routine baseline sessions, the old Isolation Forest still flags this burst; therefore the rate defect alone does not reproduce the reported "Not anomalous" result. With 10 similar bursts added to that baseline, the same burst falls inside the model's 5% contamination-derived decision boundary and is classified as normal. This demonstrates the old model's sensitivity to baseline distribution and its unsuitable fixed outlier cutoff for labeled anomaly classification. The demonstration's original training rows are unavailable, so its exact trigger cannot be confirmed. The corrected rate uses measured sub-second duration (with a 1 ms precision floor), and supervised training learns from explicit class labels.

Run the reproducible, chronological, group-disjoint synthetic benchmark and compare Random Forest, the previous Isolation Forest, and rule findings on the same held-out groups:

```powershell
docker compose exec -T backend python -m ml.evaluation.evaluate --seed 6219
docker compose exec -T backend python -m ml.evaluation.evaluate --seed 6219 --json
```

The evaluation includes routine failures, legitimate high-frequency successes, subtle failures, and a dedicated 66-failures-in-60-ms scenario. Synthetic labels and metrics are illustrative only; they do not establish real-world accuracy or verified attack ground truth. See [evaluation methodology and commands](ml/evaluation/README.md).

### Findings and export filters

Events, CSV downloads, and PDF event statistics use the selected filters. Findings and PDF finding summaries run detection across the selected dataset, then include a finding when at least one of its evidence events matches every active filter. Time bounds are inclusive UTC instants applied to the evidence timestamp. IP address, username, event type, and outcome match the same evidence event. An entire finding may include evidence outside the selected dates or outcome. For example, an F-03 finding can match either a failure or a simulated success while retaining both in its evidence.

A PDF can include the latest in-memory AI analysis for its dataset. Exporting reads the existing snapshot. A predicted-anomalous session appears when at least one event inside its analyzed span matches every active filter. Predictions are triage signals, not confirmed attacks. CSV still exports only matching event rows.

### Migrations, seed, and tests

When upgrading an existing lab to source-based routing, keep its `.env` and PostgreSQL volume. Stop the old collector and let Compose run the migration and seed before starting ingestion again.

```powershell
docker compose stop collector
docker compose up -d --build --wait --wait-timeout 120
```

Supported dataset sources are `synthetic` and `cowrie`. If the migration reports an unsupported source, stop and review the existing datasets before retrying. The migration leaves those datasets and their events intact.

```powershell
docker compose run --rm migrate
docker compose exec -T backend python -m backend.app.seed
docker compose exec -T backend python -m pytest -q backend/tests collector/tests
docker compose exec -T frontend npm run build
docker compose exec -T frontend npm test
```

After changing source files, rebuild with `docker compose up -d --build --wait --wait-timeout 120`. Inspect service state with `docker compose ps -a` and application logs with `docker compose logs --tail 50 migrate backend collector frontend`. If a port is already in use, add `FRONTEND_PORT=15173` or `API_PORT=18000` to `.env` and update the browser URL accordingly. If login is rejected, use `localhost` with the configured dashboard port and the password chosen during setup. If PostgreSQL authentication fails after changing `.env`, restore the database password used to initialize the existing volume.

Use `docker compose down` to stop the stack and preserve PostgreSQL data. After stopping it, remove only the default project's raw lab log volume with `docker volume rm cyberbee_cowrie-logs` when you no longer need the source logs.
