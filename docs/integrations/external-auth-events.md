# External Authentication Event Integration Guide

CyberBee can ingest authentication telemetry directly from authorized external applications and websites over HTTP/JSON without requiring a Cowrie honeypot. External events are isolated in dedicated `external` datasets and work across **Datasets**, **Overview**, **Events**, **Sessions**, **Findings**, and **CSV/PDF Reports**.

---

## 1. Endpoints

| Method | Path | Purpose |
| --- | --- | --- |
| `POST` | `/api/v1/integrations/auth-events` | Ingest one authentication event (`201 Created` or `200 OK` on duplicate) |
| `POST` | `/api/v1/integrations/auth-events/batch` | Ingest up to `100` authentication events in one request |

### Single-Event Request Schema (`POST /api/v1/integrations/auth-events`)

```json
{
  "external_event_id": "portal-evt-0001",
  "timestamp": "2026-12-14T10:15:00Z",
  "event_type": "auth.login.failed",
  "outcome": "failed",
  "source_ip": "198.51.100.42",
  "username": "user_9f82a1",
  "correlation_id": "login-flow-881",
  "metadata": {
    "auth_method": "password",
    "mfa_required": false
  }
}
```

| Field | Required | Rules |
| --- | --- | --- |
| `external_event_id` | Yes | `1..128` chars; used with `source_id` for deterministic SHA-256 deduplication |
| `timestamp` | Yes | ISO 8601 timestamp **with timezone** (normalized to UTC) |
| `event_type` | Yes | `1..100` chars matching `^[a-zA-Z0-9._:-]+$` |
| `outcome` | No | `"failed"`, `"successful"`, or `null` |
| `source_ip` | No | Valid IPv4 or IPv6 address (no CIDR or `%` scope ID) |
| `username` | No | Username or privacy-preserving pseudonymous ID (`<= 255` chars) |
| `correlation_id` | No | Optional session/request correlation ID (`<= 128` chars; enables Session grouping) |
| `source_id` | No | Optional; if supplied, must match the Bearer token's authorized `source_id` |
| `metadata` | No | Up to `16` scalar key/value pairs (`<= 256` chars); secret keys are rejected |

### Batch Request Schema (`POST /api/v1/integrations/auth-events/batch`)

```json
{
  "events": [
    { "...same fields as above..." }
  ]
}
```

### Expected Responses

- `201 Created`: Event stored (or at least one new event in batch).
- `200 OK`: Idempotent retry (`status: "duplicate"` — no duplicate row created).
- `401 Unauthorized`: Missing or invalid integration Bearer token.
- `403 Forbidden`: Plain HTTP used for a non-local host, or token is not authorized for `source_id`.
- `413 Payload Too Large`: Request exceeds `INTEGRATION_MAX_PAYLOAD_BYTES` (default `131072` bytes).
- `422 Unprocessable Entity`: Invalid schema, missing timezone, or forbidden secret key (`password`, `token`, `cookie`, `secret`, etc.).
- `429 Too Many Requests`: Sliding-window rate limit exceeded (check `Retry-After` header).

---

## 2. Authentication & Server Configuration

Integration tokens are **independent** from CyberBee's dashboard `DEMO_USERNAME` / `DEMO_PASSWORD_HASH` operator login and must never be committed or exposed in browser code.

1. Generate a high-entropy token and its SHA-256 digest (do **not** put the raw token in `.env`):

```powershell
python -c "import hashlib, secrets; t = secrets.token_urlsafe(32); print('TOKEN:', t); print('SHA256:', hashlib.sha256(t.encode()).hexdigest())"
```

2. Add the client entry to `INTEGRATION_CLIENTS_JSON` in your ignored `.env` file:

```env
INTEGRATION_CLIENTS_JSON=[{"source_id":"web-portal","dataset_name":"Web Portal Auth","token_sha256":"<paste-sha256-hex>"}]
```

   - `token_hash` (`<salt_hex>:<pbkdf2_sha256_hex>`) is also supported.
   - Optional `allowed_metadata_keys`: restrict metadata to an explicit list of keys, e.g. `["auth_method", "client_app"]`.
   - Optional hardening env vars:
     - `INTEGRATION_RATE_LIMIT_PER_MINUTE` (default `120`)
     - `INTEGRATION_MAX_PAYLOAD_BYTES` (default `131072`)
     - `INTEGRATION_TRUST_PROXY=true` (honors `X-Forwarded-Proto: https` behind a TLS reverse proxy)

3. Restart the backend (`docker compose up -d --build`) and supply the raw token only to your external application's server-side environment (`CYBERBEE_INTEGRATION_TOKEN`).

---

## 3. Examples

### `curl`

```sh
curl -sS -X POST "http://127.0.0.1:8000/api/v1/integrations/auth-events" \
  -H "Authorization: Bearer $CYBERBEE_INTEGRATION_TOKEN" \
  -H "X-Integration-Source: web-portal" \
  -H "Content-Type: application/json" \
  -d '{
    "external_event_id": "portal-evt-1001",
    "timestamp": "2026-12-14T10:15:00Z",
    "event_type": "auth.login.failed",
    "outcome": "failed",
    "source_ip": "198.51.100.42",
    "username": "user_9f82a1",
    "correlation_id": "flow-1001"
  }'
```

### Python (Server-Side)

See the runnable demo script in [`examples/external_auth_demo.py`](../../examples/external_auth_demo.py):

```powershell
$env:CYBERBEE_INTEGRATION_TOKEN = "<your-generated-token>"
python examples/external_auth_demo.py
```

### JavaScript / Node.js (Server-Side)

```js
await fetch("https://cyberbee.internal/api/v1/integrations/auth-events", {
  method: "POST",
  headers: {
    "Authorization": `Bearer ${process.env.CYBERBEE_INTEGRATION_TOKEN}`,
    "X-Integration-Source": "web-portal",
    "Content-Type": "application/json",
  },
  body: JSON.stringify({
    external_event_id: crypto.randomUUID(),
    timestamp: new Date().toISOString(),
    event_type: "auth.login.failed",
    outcome: "failed",
    source_ip: req.ip,
    username: hashedOrInternalUserId,
    correlation_id: req.sessionId,
  }),
});
```

---

## 4. Privacy & Security Requirements

- **Never send credentials:** Do not include passwords, passphrases, session cookies, JWTs, OAuth tokens, or API keys anywhere in the payload or `metadata`. CyberBee rejects requests containing secret field names with `422`.
- **Prefer pseudonymous identifiers:** Send hashed or internal user IDs if real usernames are sensitive.
- **Require HTTPS outside localhost:** Non-loopback hosts reject plain HTTP with `403`.
- **Distinguish outcomes:** External `successful` events represent real application logins—CyberBee labels them as **Successful** (never as simulated Cowrie honeypot logins), and rule `F-03` treats repeated failures followed by a success as an investigation indicator rather than a confirmed compromise.

---

## 5. Troubleshooting

- **`401 Invalid integration credentials`**: Verify `INTEGRATION_CLIENTS_JSON` is loaded in the `backend` container and that `Authorization: Bearer <token>` matches the configured `token_sha256` / `token_hash`.
- **`403 HTTPS is required`**: Use `https://` for non-local deployments (or terminate TLS at your reverse proxy and set `INTEGRATION_TRUST_PROXY=true`).
- **`403 Integration token is not authorized for the requested source`**: Ensure `X-Integration-Source` and `source_id` match the `source_id` paired with that token.
- **`422 Invalid authentication event payload`**: Check that `timestamp` includes a timezone (`Z` or `±HH:MM`), `source_ip` has no CIDR/scope ID, and no secret keys appear in `metadata`.
