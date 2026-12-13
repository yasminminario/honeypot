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

Setup prompts for a local operator password and writes the generated settings to the ignored `.env` file. Use the username `operator` and the password you entered at [the dashboard](http://localhost:5173). Open [FastAPI's interactive docs](http://localhost:8000/docs) for the API. The migration service runs Alembic, loads 120 generated events into **Synthetic Demo Data**, and initializes **Cowrie Captured Events** for the isolated SSH lab.

### Verify an SSH authentication event

Use the isolated Compose client with the committed synthetic lab credentials only. This command requests authentication without opening a shell channel.

```powershell
docker compose run --rm --build ssh-client
```

At the password prompt, enter `synthetic-lab-only` for a simulated success, or `synthetic-incorrect` for a failure. After a successful login, press Ctrl+C to close the connection. Wait a few seconds, then open **Cowrie Captured Events** and look for the recent `cowrie.login.success` or `cowrie.login.failed` row for `cyberbee-lab`.

The frontend and API are published on IPv4 loopback. PostgreSQL and Cowrie have no host port mappings. Cowrie and the test client share an internal network, and the collector reads the Cowrie JSON file from a read-only mount. The application stores allowlisted telemetry fields. Source logs can contain the synthetic passwords and stay in the local Docker volume.

### Migrations, seed, and tests

When upgrading an existing lab to source-based routing, keep its `.env` and PostgreSQL volume. Stop the old collector and let Compose run the migration and seed before starting ingestion again.

```powershell
docker compose stop collector
docker compose up -d --build --wait --wait-timeout 120
```

The old **SSH Authentication Lab** retains its dataset ID and is labeled **Legacy mixed data**. The seed moves only rows whose UUID and fingerprint match the original deterministic fixture identifiers. Their event IDs are preserved. Update old bookmarks for those events to use the **Synthetic Demo Data** dataset ID. All other historical events stay in the legacy dataset. Replaying a captured event already present there with the same fingerprint leaves that row in place. Keep ambiguous history in the legacy dataset unless the team can verify its source independently.

```powershell
docker compose run --rm migrate
docker compose exec -T backend python -m backend.app.seed
docker compose exec -T backend python -m pytest -q backend/tests collector/tests
docker compose exec -T frontend npm run build
docker compose exec -T frontend npm test
```

After changing source files, rebuild with `docker compose up -d --build --wait --wait-timeout 120`. Inspect service state with `docker compose ps -a` and application logs with `docker compose logs --tail 50 migrate backend collector frontend`. If a port is already in use, add `FRONTEND_PORT=15173` or `API_PORT=18000` to `.env` and update the browser URL accordingly. If login is rejected, use `localhost` with the configured dashboard port and the password chosen during setup. If PostgreSQL authentication fails after changing `.env`, restore the database password used to initialize the existing volume.

Use `docker compose down` to stop the stack and preserve PostgreSQL data. After stopping it, remove only the default project's raw lab log volume with `docker volume rm cyberbee_cowrie-logs` when you no longer need the source logs.
