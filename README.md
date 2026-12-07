# CyberBee Software Architecture

## 4. Software Architecture

The architecture below is a planned software-only view of the CyberBee system. It is not a hardware diagram and does not represent a deployed or executed system.

![CyberBee software architecture](CyberBee_SoftwareArchitecture.png)

### Software Component Table

| Component | Purpose | Input | Output | Candidate software / TBD |
|---|---|---|---|---|
| Isolated Honeypot Service | Provides a contained area for authorized test interactions and records suspicious activity. | Authorized test traffic and test interactions | Honeypot events, interaction records, and service-generated logs | TBD |
| Event/Log Collector | Receives records from the honeypot service and normalizes them for downstream processing. | Honeypot events and service-generated logs | Structured events ready for storage | TBD |
| Log Storage | Persists structured events for later analysis and reporting. | Structured events | Stored event/log records | TBD |
| Analysis/Processing | Filters and analyzes stored events to identify patterns and produce findings. | Stored event/log records | Analysis results and report-ready data | TBD |
| Optional AI Grouping | Optionally groups or summarizes related findings. This step is not required. | Analysis results | Optional grouped findings or summaries | TBD |
| Web Dashboard & Reports | Presents findings and reports to authorized users. | Report-ready analysis data and optional grouped findings | Web views and exported reports | TBD |

## Documentation

- [Problem Statement](docs/problem-statement.md)
- [Project Charter](docs/project-charter.md)
- [Technical Proposal](docs/technical-proposal.md)

## Local development

The starter provides operator login, a dataset list, and a recent-events list and detail view. The [student task backlog](docs/development/tasks.md) and [two-week plan](docs/development/two-week-plan.md) cover the remaining features.

Install Docker Desktop with Linux containers enabled and Python 3.12. Run these commands in PowerShell from the repository root.

```powershell
python scripts/setup.py
docker compose config --quiet
docker compose up -d --build --wait --wait-timeout 120
```

Setup prompts for a local operator password and writes the generated settings to the ignored `.env` file. Use the username `operator` and the password you entered at [the dashboard](http://localhost:5173). Open [FastAPI's interactive docs](http://localhost:8000/docs) for the API. The migration service runs Alembic and loads the 120-event **SSH Authentication Lab** dataset automatically.

### Verify an SSH authentication event

Use the isolated Compose client with the committed synthetic lab credentials only. This command requests authentication without opening a shell channel.

```powershell
docker compose run --rm --build ssh-client
```

At the password prompt, enter `synthetic-lab-only` for a simulated success, or `synthetic-incorrect` for a failure. After a successful login, press Ctrl+C to close the connection. Wait a few seconds, then refresh **SSH Authentication Lab** and look for the recent `cowrie.login.success` or `cowrie.login.failed` row for `cyberbee-lab`.

The frontend and API are published on IPv4 loopback. PostgreSQL and Cowrie have no host port mappings. Cowrie and the test client share an internal network, and the collector reads the Cowrie JSON file from a read-only mount. The application stores allowlisted telemetry fields. Source logs can contain the synthetic passwords and stay in the local Docker volume.

### Migrations, seed, and tests

```powershell
docker compose run --rm migrate
docker compose exec -T backend python -m backend.app.seed
docker compose exec -T backend python -m pytest -q backend/tests collector/tests
docker compose exec -T frontend npm run build
docker compose exec -T frontend npm test
```

After changing source files, rebuild with `docker compose up -d --build --wait --wait-timeout 120`. Inspect service state with `docker compose ps -a` and application logs with `docker compose logs --tail 50 migrate backend collector frontend`. If a port is already in use, add `FRONTEND_PORT=15173` or `API_PORT=18000` to `.env` and update the browser URL accordingly. If login is rejected, use `localhost` with the configured dashboard port and the password chosen during setup. If PostgreSQL authentication fails after changing `.env`, restore the database password used to initialize the existing volume.

Use `docker compose down` to stop the stack and preserve PostgreSQL data. After stopping it, remove only the default project's raw lab log volume with `docker volume rm cyberbee_cowrie-logs` when you no longer need the source logs.
