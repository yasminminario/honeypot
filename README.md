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

Setup prompts for a local operator password and writes the generated settings to the ignored `.env` file. Use the username `operator` and the password you entered at [the dashboard](http://localhost:5173). Open [FastAPI's interactive docs](http://localhost:8000/docs) for the API. The migration service runs Alembic, seeds 80 sessions into **Synthetic Demo Data**, and initializes **Cowrie Captured Events** for the isolated SSH lab.

### Verify an SSH authentication event

Use the isolated Compose client with the committed synthetic lab credentials only. This command requests authentication without opening a shell channel.

```powershell
docker compose run --rm --build ssh-client
```

At the password prompt, enter `synthetic-lab-only` for a simulated success, or `synthetic-incorrect` for a failure. After a successful login, press Ctrl+C to close the connection. Wait a few seconds, then open **Cowrie Captured Events → Sessions**. A session timeline shows `cowrie.session.connect`, the login outcome, and `cowrie.session.closed` after disconnect. Connection and closure events have no authentication outcome. The synthetic seed contains authentication events only.

The frontend and API are published on IPv4 loopback. PostgreSQL and Cowrie have no host port mappings. Cowrie and the test client share an internal network, and the collector reads the Cowrie JSON file from a read-only mount. The application stores allowlisted telemetry fields. Source logs can contain the synthetic passwords and stay in the local Docker volume.

### Session AI assessment

Open a session and select **Analyze with AI**. From **Findings**, use **Sessions for AI assessment** to open each associated session. A session with recorded authentication outcomes can be scored against at least 30 varied historical sessions from its own dataset. Historical sessions must end before the selected session's first recorded event. A compatible model is reused in memory. **Retrain and reassess** fits a fresh baseline against that session's cutoff. An API restart clears the in-memory models.

`session-iforest-v1` uses scikit-learn 1.7.2 Isolation Forest with 100 trees, up to 256 training samples per tree, a fixed random seed of 42, and a 5% baseline outlier threshold. Each assessment considers up to 2,000 earlier sessions. Model inputs are failed attempts, login success ratio, authentication span, attempts per minute, and cyclic UTC authentication start time. Attempts per minute uses a one-second minimum observation span.

The existing dataset-wide evaluation API still accepts a background run at `POST /api/v1/datasets/{id}/anomalies/train`, with results at `GET /api/v1/datasets/{id}/anomalies`. It considers up to 2,000 sessions quiet for 30 minutes and holds out the newest approximately 20%. Session assessments and dataset-wide PDF snapshots are separate. See the [independent ML evaluation and verification commands](ml/evaluation/README.md).

The baseline is unlabeled and may contain unusual activity. Busy sessions, legitimate behavior changes, and lab schedules can generate alerts. Reproducible tests compare independently generated routine sessions and unusual bursts in a held-out period. They measure detection on that fixture only and do not establish real-world accuracy. Anomalies are separate from rule-based findings and do not establish an attack.

### Findings and export filters

Events, CSV downloads, and PDF event statistics use the selected filters. Findings and PDF finding summaries run detection across the selected dataset, then include a finding when at least one of its evidence events matches every active filter. Time bounds are inclusive UTC instants applied to the evidence timestamp. IP address, username, event type, and outcome match the same evidence event. An entire finding may include evidence outside the selected dates or outcome. For example, an F-03 finding can match either a failure or a simulated success while retaining both in its evidence.

A PDF can include the latest completed AI analysis for its dataset. Exporting reads the existing snapshot. A flagged session appears when at least one event inside its analyzed span matches every active filter. Counts labeled as snapshot counts cover the full analysis. CSV still exports only matching event rows.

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
