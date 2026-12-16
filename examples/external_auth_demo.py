"""Standalone demo client showing external authentication event ingestion over HTTP.

Usage (against a running CyberBee backend):
    set CYBERBEE_INTEGRATION_TOKEN=<raw-token>
    python examples/external_auth_demo.py
"""
from datetime import datetime, timedelta, timezone
import json
import os
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from uuid import uuid4


def send_event(base_url: str, token: str, source_id: str, payload: dict) -> tuple[int, dict]:
    body = json.dumps(payload).encode("utf-8")
    request = Request(
        f"{base_url.rstrip('/')}/api/v1/integrations/auth-events",
        data=body,
        method="POST",
        headers={
            "Authorization": f"Bearer {token}",
            "X-Integration-Source": source_id,
            "Content-Type": "application/json",
        },
    )
    try:
        with urlopen(request, timeout=10) as response:
            return response.status, json.loads(response.read().decode("utf-8"))
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"Ingestion failed with HTTP {error.code}: {detail}") from error


def main() -> None:
    base_url = os.environ.get("CYBERBEE_API_URL", "http://127.0.0.1:8000")
    source_id = os.environ.get("CYBERBEE_SOURCE_ID", "web-portal")
    token = os.environ.get("CYBERBEE_INTEGRATION_TOKEN")
    if not token:
        raise SystemExit("Set CYBERBEE_INTEGRATION_TOKEN before running this demo client.")

    run_tag = uuid4().hex[:8]
    correlation_id = f"demo-flow-{run_tag}"
    base_time = datetime.now(timezone.utc) - timedelta(minutes=2)

    events = [
        *[
            {
                "external_event_id": f"{run_tag}-fail-{idx}",
                "timestamp": (base_time + timedelta(seconds=idx * 15)).isoformat(),
                "event_type": "auth.login.failed",
                "outcome": "failed",
                "source_ip": "198.51.100.77",
                "username": f"user_{run_tag}",
                "correlation_id": correlation_id,
                "metadata": {"auth_method": "password", "attempt": idx + 1},
            }
            for idx in range(5)
        ],
        {
            "external_event_id": f"{run_tag}-success",
            "timestamp": (base_time + timedelta(seconds=90)).isoformat(),
            "event_type": "auth.login.success",
            "outcome": "successful",
            "source_ip": "198.51.100.77",
            "username": f"user_{run_tag}",
            "correlation_id": correlation_id,
            "metadata": {"auth_method": "password", "mfa_verified": True},
        },
    ]

    for event in events:
        status, result = send_event(base_url, token, source_id, event)
        print(f"Sent {event['external_event_id']} -> HTTP {status} ({result['status']})")

    # Demonstrate idempotent deduplication by re-sending the final event.
    status, retry_result = send_event(base_url, token, source_id, events[-1])
    print(f"Retried {events[-1]['external_event_id']} -> HTTP {status} ({retry_result['status']})")


if __name__ == "__main__":
    main()
