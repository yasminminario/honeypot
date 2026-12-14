from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from uuid import UUID, uuid4

from fastapi.testclient import TestClient
import pytest
from sqlalchemy import delete

from backend.app.auth import signer
from backend.app.config import COOKIE
from backend.app.dataset_sources import SYNTHETIC_DATASET_ID
from backend.app.db import engine
from backend.app.main import app
from backend.app.models import Dataset, Event
from backend.app.services.findings import (
    FAILED_EVENT_TYPE,
    SUCCESS_EVENT_TYPE,
    evaluate_findings,
)

ROOT = "/api/v1/datasets"
CONNECTED = "cowrie.session.connect"
BASE_TIME = datetime(2026, 2, 1, 10, 0, 0, tzinfo=timezone.utc)


@dataclass(frozen=True)
class SyntheticEvent:
    id: UUID
    dataset_id: UUID
    occurred_at: datetime
    event_type: str
    source_ip: str | None
    username: str | None
    simulated_success: bool | None


def make_event(
    dataset_id: UUID,
    offset_seconds: int,
    *,
    event_type: str = FAILED_EVENT_TYPE,
    source_ip: str | None = "192.0.2.10",
    username: str | None = "student",
    simulated_success: bool | None = False,
    tz: timezone = timezone.utc,
) -> SyntheticEvent:
    occurred = (BASE_TIME + timedelta(seconds=offset_seconds)).astimezone(tz)
    return SyntheticEvent(
        id=uuid4(),
        dataset_id=dataset_id,
        occurred_at=occurred,
        event_type=event_type,
        source_ip=source_ip,
        username=username,
        simulated_success=simulated_success,
    )


# ---------------------------------------------------------------------------
# F-01: Repeated failed SSH logins by source IP (5 failures in <= 5 minutes)
# ---------------------------------------------------------------------------


def test_f01_positive_and_exact_5_minute_boundary():
    dataset_id = uuid4()
    # 5 failures from 0s to 300s (exact 5-minute rolling boundary) with distinct usernames.
    offsets = [0, 60, 120, 180, 300]
    events = [
        make_event(dataset_id, offset, username=f"user{i}")
        for i, offset in enumerate(offsets)
    ]

    report = evaluate_findings(dataset_id, events)
    f01 = [item for item in report.items if item.rule == "F-01"]
    assert len(f01) == 1
    finding = f01[0]
    assert finding.severity == "medium"
    assert finding.grouping_field == "source_ip"
    assert finding.grouping_value == "192.0.2.10"
    assert finding.window_start == BASE_TIME
    assert finding.window_end == BASE_TIME + timedelta(minutes=5)
    assert finding.event_count == 5
    assert finding.failed_attempt_count == 5
    assert finding.simulated_success_count == 0
    assert finding.simulated_success_label is None
    assert finding.evidence_event_ids == tuple(e.id for e in events)


def test_f01_negative_cases():
    dataset_id = uuid4()
    events = [
        # Only 4 failures from 192.0.2.11 within 5 minutes.
        *[make_event(dataset_id, i * 10, source_ip="192.0.2.11", username=f"u{i}") for i in range(4)],
        # 5 failures from 192.0.2.12 spanning 5m01s (1 at 0s, 4 starting at 301s).
        make_event(dataset_id, 0, source_ip="192.0.2.12", username="a0"),
        *[make_event(dataset_id, 301 + i, source_ip="192.0.2.12", username=f"a{i+1}") for i in range(4)],
        # Non-failure events from 192.0.2.13 must not trigger F-01.
        *[
            make_event(
                dataset_id,
                i,
                event_type=CONNECTED,
                source_ip="192.0.2.13",
                username=None,
                simulated_success=None,
            )
            for i in range(6)
        ],
        # Missing source_ip must never be grouped together.
        *[make_event(dataset_id, i, source_ip=None, username=f"nullip{i}") for i in range(6)],
    ]

    report = evaluate_findings(dataset_id, events)
    assert [item for item in report.items if item.rule == "F-01"] == []


def test_f01_overlapping_windows_deduplicate_and_separate_bursts_split():
    dataset_id = uuid4()
    burst_1 = [make_event(dataset_id, i * 15, username=f"u1-{i}") for i in range(7)]
    burst_2 = [make_event(dataset_id, 900 + i * 15, username=f"u2-{i}") for i in range(5)]

    report = evaluate_findings(dataset_id, burst_1 + burst_2)
    f01 = [item for item in report.items if item.rule == "F-01"]
    assert len(f01) == 2
    # Ordered newest first.
    assert f01[0].window_start == BASE_TIME + timedelta(seconds=900)
    assert f01[0].evidence_event_ids == tuple(e.id for e in burst_2)
    assert f01[1].window_start == BASE_TIME
    assert f01[1].window_end == BASE_TIME + timedelta(seconds=90)
    assert f01[1].evidence_event_ids == tuple(e.id for e in burst_1)


# ---------------------------------------------------------------------------
# F-02: Repeated failed SSH logins by username (5 failures in <= 10 minutes)
# ---------------------------------------------------------------------------


def test_f02_positive_across_ips_and_exact_10_minute_boundary():
    dataset_id = uuid4()
    offsets = [0, 120, 240, 360, 600]
    events = [
        make_event(dataset_id, offset, source_ip=f"192.0.2.{20 + i}", username="targetuser")
        for i, offset in enumerate(offsets)
    ]

    report = evaluate_findings(dataset_id, events)
    f02 = [item for item in report.items if item.rule == "F-02"]
    assert len(f02) == 1
    finding = f02[0]
    assert finding.severity == "low"
    assert finding.grouping_field == "username"
    assert finding.grouping_value == "targetuser"
    assert finding.window_start == BASE_TIME
    assert finding.window_end == BASE_TIME + timedelta(minutes=10)
    assert finding.failed_attempt_count == 5
    assert finding.evidence_event_ids == tuple(e.id for e in events)


def test_f02_negative_boundary_case_sensitivity_and_null_username():
    dataset_id = uuid4()
    events = [
        # 5 failures spanning 10m01s for "slowuser".
        make_event(dataset_id, 0, source_ip="192.0.2.30", username="slowuser"),
        *[
            make_event(dataset_id, 601 + i, source_ip=f"192.0.2.{31 + i}", username="slowuser")
            for i in range(4)
        ],
        # Case-sensitive split: 3 "student" + 3 "Student" across distinct IPs.
        *[make_event(dataset_id, i, source_ip=f"192.0.2.{40 + i}", username="student") for i in range(3)],
        *[make_event(dataset_id, i, source_ip=f"192.0.2.{50 + i}", username="Student") for i in range(3)],
        # Null or empty usernames must be excluded.
        *[make_event(dataset_id, i, source_ip=f"192.0.2.{60 + i}", username=None) for i in range(6)],
        *[make_event(dataset_id, i, source_ip=f"192.0.2.{70 + i}", username="") for i in range(6)],
    ]

    report = evaluate_findings(dataset_id, events)
    assert [item for item in report.items if item.rule == "F-02"] == []


def test_f02_overlapping_windows_merge_and_separate_windows_split():
    dataset_id = uuid4()
    first = [make_event(dataset_id, i * 30, source_ip=f"192.0.2.{80 + i}", username="admin") for i in range(6)]
    second = [make_event(dataset_id, 1200 + i * 30, source_ip=f"192.0.2.{90 + i}", username="admin") for i in range(5)]

    report = evaluate_findings(dataset_id, first + second)
    f02 = [item for item in report.items if item.rule == "F-02"]
    assert len(f02) == 2
    assert f02[0].window_start == BASE_TIME + timedelta(seconds=1200)
    assert f02[1].window_start == BASE_TIME
    assert f02[1].failed_attempt_count == 6


# ---------------------------------------------------------------------------
# F-03: Simulated success after >= 3 failures from same IP within 10 minutes
# ---------------------------------------------------------------------------


def test_f03_positive_boundary_and_simulation_labeling():
    dataset_id = uuid4()
    failures = [
        make_event(dataset_id, 0, username="u1"),
        make_event(dataset_id, 180, username="u2"),
        make_event(dataset_id, 300, username="u3"),
    ]
    success = make_event(
        dataset_id,
        600,
        event_type=SUCCESS_EVENT_TYPE,
        username="u4",
        simulated_success=True,
    )

    report = evaluate_findings(dataset_id, failures + [success])
    f03 = [item for item in report.items if item.rule == "F-03"]
    assert len(f03) == 1
    finding = f03[0]
    assert finding.severity == "high"
    assert finding.grouping_field == "source_ip"
    assert finding.grouping_value == "192.0.2.10"
    assert finding.window_start == BASE_TIME
    assert finding.window_end == BASE_TIME + timedelta(minutes=10)
    assert finding.failed_attempt_count == 3
    assert finding.simulated_success_count == 1
    assert finding.event_count == 4
    assert finding.simulated_success_label is not None
    assert "honeypot" in finding.simulated_success_label.lower()
    assert "simulated" in finding.simulated_success_label.lower()
    assert "honeypot simulation" in finding.description.lower()
    assert finding.evidence_event_ids == tuple(e.id for e in (*failures, success))


def test_f03_negative_cases():
    dataset_id = uuid4()
    events = [
        # Only 2 failures before success.
        make_event(dataset_id, 0, source_ip="192.0.2.101"),
        make_event(dataset_id, 10, source_ip="192.0.2.101"),
        make_event(dataset_id, 20, event_type=SUCCESS_EVENT_TYPE, source_ip="192.0.2.101", simulated_success=True),
        # Oldest failure is 10m01s before success (only 2 failures within 10m).
        make_event(dataset_id, 0, source_ip="192.0.2.102"),
        make_event(dataset_id, 100, source_ip="192.0.2.102"),
        make_event(dataset_id, 200, source_ip="192.0.2.102"),
        make_event(dataset_id, 601, event_type=SUCCESS_EVENT_TYPE, source_ip="192.0.2.102", simulated_success=True),
        # Success occurs BEFORE the 3 failures.
        make_event(dataset_id, 10, event_type=SUCCESS_EVENT_TYPE, source_ip="192.0.2.103", simulated_success=True),
        make_event(dataset_id, 20, source_ip="192.0.2.103"),
        make_event(dataset_id, 30, source_ip="192.0.2.103"),
        make_event(dataset_id, 40, source_ip="192.0.2.103"),
        # 3 failures on IP .104 and success on IP .105.
        make_event(dataset_id, 0, source_ip="192.0.2.104"),
        make_event(dataset_id, 10, source_ip="192.0.2.104"),
        make_event(dataset_id, 20, source_ip="192.0.2.104"),
        make_event(dataset_id, 30, event_type=SUCCESS_EVENT_TYPE, source_ip="192.0.2.105", simulated_success=True),
        # Null source_ip must not trigger.
        make_event(dataset_id, 0, source_ip=None),
        make_event(dataset_id, 10, source_ip=None),
        make_event(dataset_id, 20, source_ip=None),
        make_event(dataset_id, 30, event_type=SUCCESS_EVENT_TYPE, source_ip=None, simulated_success=True),
    ]

    report = evaluate_findings(dataset_id, events)
    assert [item for item in report.items if item.rule == "F-03"] == []


def test_f03_overlapping_successes_deduplicate_and_distinct_episodes_split():
    dataset_id = uuid4()
    ep1_fails = [make_event(dataset_id, i * 10, username=f"ep1-{i}") for i in range(3)]
    ep1_succ1 = make_event(dataset_id, 40, event_type=SUCCESS_EVENT_TYPE, username="ep1-s1", simulated_success=True)
    ep1_succ2 = make_event(dataset_id, 50, event_type=SUCCESS_EVENT_TYPE, username="ep1-s2", simulated_success=True)

    ep2_fails = [make_event(dataset_id, 900 + i * 10, username=f"ep2-{i}") for i in range(3)]
    ep2_succ = make_event(dataset_id, 940, event_type=SUCCESS_EVENT_TYPE, username="ep2-s1", simulated_success=True)

    report = evaluate_findings(dataset_id, ep1_fails + [ep1_succ1, ep1_succ2] + ep2_fails + [ep2_succ])
    f03 = [item for item in report.items if item.rule == "F-03"]
    assert len(f03) == 2
    assert f03[0].window_start == BASE_TIME + timedelta(seconds=900)
    assert f03[0].simulated_success_count == 1
    assert f03[1].window_start == BASE_TIME
    assert f03[1].window_end == BASE_TIME + timedelta(seconds=50)
    assert f03[1].simulated_success_count == 2
    assert f03[1].failed_attempt_count == 3
    assert f03[1].evidence_event_ids == tuple(e.id for e in (*ep1_fails, ep1_succ1, ep1_succ2))


@pytest.mark.parametrize(("rule", "minutes"), [("F-01", 5), ("F-02", 10)])
def test_failure_burst_description_distinguishes_episode_from_windows(rule, minutes):
    dataset_id = uuid4()
    events = [make_event(dataset_id, offset * minutes * 15) for offset in range(7)]

    finding, = [item for item in evaluate_findings(dataset_id, events).items if item.rule == rule]
    assert finding.window_end - finding.window_start > timedelta(minutes=minutes)
    assert finding.failed_attempt_count == 7
    assert finding.evidence_event_ids == tuple(event.id for event in events)
    assert "Episode evidence includes 7 failed SSH login events" in finding.description
    assert f"windows of up to {minutes} minutes with at least 5 failures per window" in finding.description


def test_simulated_success_description_distinguishes_episode_from_windows():
    dataset_id = uuid4()
    failures = [make_event(dataset_id, seconds) for seconds in (0, 60, 120, 480, 510, 570)]
    successes = [
        make_event(dataset_id, seconds, event_type=SUCCESS_EVENT_TYPE, simulated_success=True)
        for seconds in (540, 1020)
    ]

    finding, = [
        item for item in evaluate_findings(dataset_id, failures + successes).items if item.rule == "F-03"
    ]
    assert finding.window_end - finding.window_start == timedelta(minutes=17)
    assert (finding.failed_attempt_count, finding.simulated_success_count) == (6, 2)
    assert set(finding.evidence_event_ids) == {event.id for event in failures + successes}
    assert "episode evidence includes 6 failed SSH login attempt(s) and 2 simulated" in finding.description
    assert "Each counted simulated success follows at least 3 failures within the preceding 10 minutes" in finding.description


def test_determinism_timezone_ipv6_canonicalization_and_dataset_scoping():
    dataset_a = uuid4()
    dataset_b = uuid4()
    tz_plus2 = timezone(timedelta(hours=2))
    tz_minus5 = timezone(timedelta(hours=-5))

    a_events = [
        make_event(dataset_a, 0, source_ip="2001:0db8:0:0:0:0:0:0010", username="op", tz=tz_plus2),
        make_event(dataset_a, 30, source_ip="2001:db8::10", username="op", tz=tz_minus5),
        make_event(dataset_a, 60, source_ip="2001:db8::10", username="op", tz=timezone.utc),
        make_event(dataset_a, 90, source_ip="2001:db8::10", username="op", tz=tz_plus2),
        make_event(dataset_a, 120, source_ip="2001:db8::10", username="op", tz=tz_minus5),
    ]
    b_events = [
        make_event(dataset_b, 10 + i, source_ip="2001:db8::10", username="op")
        for i in range(6)
    ]

    forward = evaluate_findings(dataset_a, a_events + b_events)
    reversed_input = evaluate_findings(dataset_a, list(reversed(a_events + b_events)))
    assert forward == reversed_input
    assert forward.total == 2
    assert forward.summary.by_rule == {"F-01": 1, "F-02": 1, "F-03": 0}
    assert forward.summary.by_severity == {"high": 0, "medium": 1, "low": 1}
    assert all(item.dataset_id == dataset_a for item in forward.items)
    for item in forward.items:
        assert len(item.evidence_event_ids) == 5
        assert set(item.evidence_event_ids).isdisjoint({e.id for e in b_events})


def test_empty_events_return_zero_summary():
    dataset_id = uuid4()
    report = evaluate_findings(dataset_id, [])
    assert report.dataset_id == dataset_id
    assert report.total == 0
    assert report.items == ()
    assert report.summary.total == 0
    assert report.summary.by_rule == {"F-01": 0, "F-02": 0, "F-03": 0}
    assert report.summary.by_severity == {"high": 0, "medium": 0, "low": 0}


# ---------------------------------------------------------------------------
# API + PostgreSQL integration tests
# ---------------------------------------------------------------------------


@pytest.fixture
def db_datasets():
    main_id, other_id, empty_id = uuid4(), uuid4(), uuid4()
    rows = []

    def add_row(dataset_id, offset_seconds, event_type, source_ip, username, simulated_success):
        event_id = uuid4()
        rows.append(
            dict(
                id=event_id,
                dataset_id=dataset_id,
                fingerprint=event_id.hex * 2,
                session_key=f"sess-{offset_seconds // 100}",
                occurred_at=BASE_TIME + timedelta(seconds=offset_seconds),
                event_type=event_type,
                source_ip=source_ip,
                username=username,
                simulated_success=simulated_success,
                details={"password": "discard-this", "raw": "discard-this"},
            )
        )
        return str(event_id)

    # IP 192.0.2.10 triggers F-01 (5 failures) and F-03 (followed by simulated success).
    for i in range(5):
        add_row(main_id, i * 20, FAILED_EVENT_TYPE, "192.0.2.10", f"acct-{i}", False)
    add_row(main_id, 120, SUCCESS_EVENT_TYPE, "192.0.2.10", "acct-0", True)

    # Username "shared-user" triggers F-02 across 5 distinct IPs within 10 minutes.
    for i in range(5):
        add_row(main_id, 300 + i * 30, FAILED_EVENT_TYPE, f"198.51.100.{10 + i}", "shared-user", False)

    # Other dataset must stay completely isolated from main_id.
    other_ids = [
        add_row(other_id, i * 10, FAILED_EVENT_TYPE, "192.0.2.10", "shared-user", False)
        for i in range(6)
    ]

    try:
        with engine().begin() as db:
            db.execute(
                Dataset.__table__.insert(),
                [
                    {"id": main_id, "name": "Findings Main", "source_type": "synthetic"},
                    {"id": other_id, "name": "Findings Other", "source_type": "synthetic"},
                    {"id": empty_id, "name": "Findings Empty", "source_type": "synthetic"},
                ],
            )
            db.execute(Event.__table__.insert(), rows)
        yield main_id, other_id, empty_id, set(other_ids)
    finally:
        with engine().begin() as db:
            db.execute(delete(Dataset).where(Dataset.id.in_([main_id, other_id, empty_id])))


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("DEMO_USERNAME", "operator")
    monkeypatch.setenv("SESSION_SIGNING_KEY", "synthetic-findings-test-key")
    with TestClient(app) as test_client:
        test_client.cookies.set(COOKIE, signer().dumps("operator"))
        yield test_client


def test_api_findings_requires_auth_and_checks_dataset_existence(client, db_datasets):
    main_id, _, empty_id, _ = db_datasets
    assert client.get(f"{ROOT}/{uuid4()}/findings").status_code == 404

    empty_resp = client.get(f"{ROOT}/{empty_id}/findings")
    assert empty_resp.status_code == 200
    empty = empty_resp.json()
    assert [rule["id"] for rule in empty.pop("rules")] == ["F-01", "F-02", "F-03"]
    assert "at least one of its evidence events" in empty.pop("scope_description")
    assert "controlled honeypot" in empty.pop("limitations")
    assert empty == {
        "dataset_id": str(empty_id),
        "items": [],
        "total": 0,
        "summary": {
            "total": 0,
            "by_rule": {"F-01": 0, "F-02": 0, "F-03": 0},
            "by_severity": {"high": 0, "medium": 0, "low": 0},
        },
    }

    client.cookies.clear()
    assert client.get(f"{ROOT}/{main_id}/findings").status_code == 401


def test_api_findings_all_rules_isolation_and_safe_fields(client, db_datasets):
    main_id, other_id, _, other_event_ids = db_datasets
    resp = client.get(f"{ROOT}/{main_id}/findings")
    assert resp.status_code == 200, resp.text
    payload = resp.json()

    assert payload["dataset_id"] == str(main_id)
    assert payload["total"] == 3
    assert payload["summary"] == {
        "total": 3,
        "by_rule": {"F-01": 1, "F-02": 1, "F-03": 1},
        "by_severity": {"high": 1, "medium": 1, "low": 1},
    }
    assert "discard-this" not in str(payload)

    rules = {item["rule"]: item for item in payload["items"]}
    assert set(rules) == {"F-01", "F-02", "F-03"}
    assert rules["F-03"]["severity"] == "high"
    assert "honeypot" in rules["F-03"]["simulated_success_label"].lower()
    assert rules["F-01"]["severity"] == "medium"
    assert rules["F-02"]["severity"] == "low"
    assert rules["F-02"]["grouping_value"] == "shared-user"

    for item in payload["items"]:
        assert item["dataset_id"] == str(main_id)
        assert other_event_ids.isdisjoint(set(item["evidence_event_ids"]))

    other_resp = client.get(f"{ROOT}/{other_id}/findings")
    assert other_resp.status_code == 200
    assert {item["rule"] for item in other_resp.json()["items"]} == {"F-01", "F-02"}


def test_api_findings_respects_filters_and_rejects_bad_params(client, db_datasets):
    main_id, _, _, _ = db_datasets

    # Outcome filters select findings without discarding related evidence.
    failed_only = client.get(
        f"{ROOT}/{main_id}/findings",
        params={"simulated_success": "false"},
    )
    assert failed_only.status_code == 200
    assert {item["rule"] for item in failed_only.json()["items"]} == {"F-01", "F-02", "F-03"}
    success_only = client.get(
        f"{ROOT}/{main_id}/findings", params={"simulated_success": "true"},
    )
    assert success_only.status_code == 200
    high, = success_only.json()["items"]
    assert high["rule"] == "F-03"
    assert (high["failed_attempt_count"], high["simulated_success_count"]) == (5, 1)
    assert len(high["evidence_event_ids"]) == 6

    # Both bounds match only the success. Earlier failures still support F-03.
    endpoint = f"{ROOT}/{main_id}/findings"
    at_success = "2026-02-01T10:02:00Z"
    bounds = {"from": at_success, "to": at_success, "source_ip": "192.0.2.10"}
    assert client.get(endpoint, params=bounds).json()["items"] == [high]
    # The username and type must match the SAME evidence event.
    assert client.get(endpoint, params={**bounds, "username": "acct-1"}).json()["items"] == []
    assert client.get(endpoint, params={**bounds, "event_type": FAILED_EVENT_TYPE}).json()["items"] == []

    # Filtering by source_ip isolates findings to 192.0.2.10.
    ip_filtered = client.get(
        f"{ROOT}/{main_id}/findings",
        params={"source_ip": "192.0.2.10"},
    )
    assert ip_filtered.status_code == 200
    assert {item["rule"] for item in ip_filtered.json()["items"]} == {"F-01", "F-03"}

    # Invalid filter bounds / scoped IPv6 / malformed params match events endpoint errors.
    assert client.get(
        f"{ROOT}/{main_id}/findings",
        params={"from": "2026-02-01T12:00:00Z", "to": "2026-02-01T10:00:00Z"},
    ).status_code == 400
    assert client.get(
        f"{ROOT}/{main_id}/findings",
        params={"source_ip": "fe80::1%eth0"},
    ).status_code == 400
    assert client.get(
        f"{ROOT}/{main_id}/findings",
        params={"from": "not-a-date"},
    ).status_code == 422


def test_api_findings_runs_on_seeded_lab_dataset(client):
    resp = client.get(f"{ROOT}/{SYNTHETIC_DATASET_ID}/findings")
    assert resp.status_code == 200, resp.text
    payload = resp.json()
    assert payload["dataset_id"] == str(SYNTHETIC_DATASET_ID)
    assert payload["total"] > 0
    assert payload["summary"]["by_rule"]["F-01"] >= 1
    assert payload["summary"]["by_rule"]["F-02"] >= 1
    assert payload["summary"]["by_rule"]["F-03"] >= 1
