from datetime import datetime, timezone
import json

import pytest

from collector.app.normalize import normalize


def raw_record(**fields):
    return json.dumps({
        "timestamp": "2026-01-01T10:00:00+02:00",
        "eventid": "cowrie.login.failed",
        "session": "synthetic-session",
        "src_ip": "192.0.2.10",
        "username": "student",
        "password": "discard-this",
        "message": "discard-this",
        "nested": {"token": "discard-this"},
        **fields,
    }).encode()


def test_normalization_keeps_only_safe_fields():
    result = normalize(raw_record())
    assert result == {
        "event_type": "cowrie.login.failed",
        "occurred_at": datetime(2026, 1, 1, 8, tzinfo=timezone.utc),
        "session_key": "synthetic-session",
        "source_ip": "192.0.2.10",
        "username": "student",
        "simulated_success": False,
        "details": {},
        "fingerprint": normalize(raw_record(
            timestamp="2026-01-01T08:00:00Z", password="different",
        ))["fingerprint"],
    }


@pytest.mark.parametrize("line", [
    b"invalid json", b"[]", raw_record(eventid=[]), raw_record(eventid="cowrie.command.input"),
    raw_record(timestamp="2026-01-01T08:00:00"), raw_record(src_ip="invalid"),
    raw_record(session=""), raw_record(username="a\x00b"), raw_record(username="x" * 256),
])
def test_bad_records_are_skipped(line):
    assert normalize(line) is None


@pytest.mark.parametrize("event_type", ["cowrie.session.connect", "cowrie.session.closed"])
def test_connection_lifecycle_preserves_identifier_without_login_outcome(event_type):
    record = normalize(raw_record(eventid=event_type))
    assert record["event_type"] == event_type
    assert record["session_key"] == "synthetic-session"
    assert record["simulated_success"] is None
    assert record["username"] is None
    assert record["fingerprint"] != normalize(raw_record())["fingerprint"]
