import csv
from io import StringIO
from datetime import datetime, timezone, timedelta
from types import SimpleNamespace
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete

from backend.app.auth import signer
from backend.app.config import COOKIE
from backend.app.dataset_sources import SYNTHETIC_DATASET_ID
from backend.app.db import engine
from backend.app.main import app
from backend.app.models import Dataset, Event
from backend.app.services.anomalies import Analysis, BehaviorFeatures, Prediction, analysis_jobs
from backend.app.services.filters import EventFilterQuery
from backend.app.services.findings import evaluate_findings
from backend.app.services.reports import (
    CSV_COLUMNS,
    escape_csv_value,
    generate_csv,
    generate_pdf,
)


ROOT = "/api/v1/datasets"
BASE_TIME = datetime(2026, 2, 1, 10, 0, tzinfo=timezone.utc)


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setenv("DEMO_USERNAME", "operator")
    monkeypatch.setenv(
        "SESSION_SIGNING_KEY",
        "synthetic-reports-test-key",
    )

    with TestClient(app) as test_client:
        test_client.cookies.set(
            COOKIE, signer().dumps("operator")
        )
        yield test_client


@pytest.fixture
def report_datasets():
    main_id = uuid4()
    other_id = uuid4()
    empty_id = uuid4()

    rows = []

    for dataset_id, username, success, offset in [
        (main_id, "student", False, 0),
        (main_id, "=SUM(1,2)", False, 10),
        (main_id, "student", True, 20),
        (other_id, "other-dataset-user", False, 30),
    ]:
        event_id = uuid4()

        rows.append(
            {
                "id": event_id,
                "dataset_id": dataset_id,
                "fingerprint": event_id.hex * 2,
                "session_key": "session-1",
                "occurred_at": BASE_TIME + timedelta(seconds=offset),
                "event_type": (
                    "cowrie.login.success"
                    if success
                    else "cowrie.login.failed"
                ),
                "source_ip": "192.0.2.10",
                "username": username,
                "simulated_success": success,
                "details": {
                    "password": "discard-this",
                    "raw": "private-data",
                },
            }
        )

    try:
        with engine().begin() as db:
            db.execute(
                Dataset.__table__.insert(),
                [
                    {
                        "id": main_id,
                        "name": "Reports Main",
                        "source_type": "synthetic",
                    },
                    {
                        "id": other_id,
                        "name": "Reports Other",
                        "source_type": "synthetic",
                    },
                    {
                        "id": empty_id,
                        "name": "Reports Empty",
                        "source_type": "synthetic",
                    },
                ],
            )

            db.execute(Event.__table__.insert(), rows)

        yield main_id, other_id, empty_id, rows

    finally:
        with engine().begin() as db:
            db.execute(
                delete(Dataset).where(
                    Dataset.id.in_(
                        [main_id, other_id, empty_id]
                    )
                )
            )


def test_csv_columns():
    assert CSV_COLUMNS == (
        "event_id",
        "session_key",
        "occurred_at_utc",
        "event_type",
        "source_ip",
        "username",
        "simulated_success",
    )


@pytest.mark.parametrize(
    "value",
    [
        "=SUM(1,2)",
        "+123",
        "-123",
        "@SUM(1,2)",
    ],
)
def test_csv_formula_injection(value):
    assert escape_csv_value(value) == "'" + value


def test_csv_normal_values():
    assert escape_csv_value("student") == "student"
    assert escape_csv_value(None) == ""
    assert escape_csv_value(False) == "False"


def test_csv_export_safe_fields():
    event = SimpleNamespace(
        id=uuid4(),
        session_key="session-1",
        occurred_at=BASE_TIME,
        event_type="cowrie.login.failed",
        source_ip="192.0.2.10",
        username="student",
        simulated_success=False,
        fingerprint="private-fingerprint",
        details={"password": "discard-this"},
    )

    content = generate_csv([event]).decode("utf-8")
    rows = list(csv.DictReader(StringIO(content)))

    assert len(rows) == 1
    assert tuple(rows[0].keys()) == CSV_COLUMNS
    assert rows[0]["event_id"] == str(event.id)
    assert rows[0]["username"] == "student"
    assert rows[0]["simulated_success"] == "False"
    assert "discard-this" not in content
    assert "private-fingerprint" not in content


def test_csv_empty_export():
    content = generate_csv([]).decode("utf-8")
    rows = list(csv.reader(StringIO(content)))

    assert rows == [list(CSV_COLUMNS)]


def test_pdf_generation():
    dataset = SimpleNamespace(
        id=uuid4(),
        name="Synthetic Test Dataset",
    )

    events = []
    filters = EventFilterQuery()
    findings = evaluate_findings(dataset.id, events)

    content = generate_pdf(
        dataset, events, filters, findings
    )

    assert isinstance(content, bytes)
    assert content.startswith(b"%PDF-")
    assert content.rstrip().endswith(b"%%EOF")
    assert len(content) > 0


@pytest.mark.parametrize("format", ["csv", "pdf"])
def test_export_requires_authentication(client, format):
    client.cookies.clear()

    response = client.get(
        f"{ROOT}/{SYNTHETIC_DATASET_ID}/export",
        params={"format": format},
    )

    assert response.status_code == 401


@pytest.mark.parametrize("format", ["csv", "pdf"])
def test_export_dataset_not_found(client, format):
    response = client.get(
        f"{ROOT}/{uuid4()}/export",
        params={"format": format},
    )

    assert response.status_code == 404


def test_export_invalid_format(client):
    response = client.get(
        f"{ROOT}/{SYNTHETIC_DATASET_ID}/export",
        params={"format": "xlsx"},
    )

    assert response.status_code == 422


def test_export_invalid_date_range(client):
    response = client.get(
        f"{ROOT}/{SYNTHETIC_DATASET_ID}/export",
        params={
            "format": "csv",
            "from": "2026-02-01T12:00:00Z",
            "to": "2026-02-01T10:00:00Z",
        },
    )

    assert response.status_code == 400


@pytest.mark.parametrize(
    "format, media_type",
    [
        ("csv", "text/csv"),
        ("pdf", "application/pdf"),
    ],
)
def test_export_download_headers(client, format, media_type):
    response = client.get(
        f"{ROOT}/{SYNTHETIC_DATASET_ID}/export",
        params={"format": format},
    )

    assert response.status_code == 200
    assert response.headers["content-type"].startswith(media_type)
    assert response.headers["content-disposition"] == (
        f'attachment; filename="cyberbee-{SYNTHETIC_DATASET_ID}.{format}"'
    )
    assert response.headers["cache-control"] == "no-store"
    assert len(response.content) > 0


def test_csv_dataset_isolation(client, report_datasets):
    main_id, other_id, _, events = report_datasets

    response = client.get(
        f"{ROOT}/{main_id}/export",
        params={"format": "csv"},
    )

    assert response.status_code == 200

    rows = list(csv.DictReader(StringIO(response.text)))

    expected_ids = {
        str(event["id"])
        for event in events
        if event["dataset_id"] == main_id
    }

    other_ids = {
        str(event["id"])
        for event in events
        if event["dataset_id"] == other_id
    }

    actual_ids = {row["event_id"] for row in rows}

    assert len(rows) == 3
    assert actual_ids == expected_ids
    assert actual_ids.isdisjoint(other_ids)
    assert "other-dataset-user" not in response.text


def test_csv_respects_filters(client, report_datasets):
    main_id, _, _, _ = report_datasets

    response = client.get(
        f"{ROOT}/{main_id}/export",
        params={
            "format": "csv",
            "simulated_success": "false",
        },
    )

    assert response.status_code == 200

    rows = list(csv.DictReader(StringIO(response.text)))

    assert len(rows) == 2
    assert all(
        row["simulated_success"] == "False"
        for row in rows
    )


def test_csv_api_safe_fields(client, report_datasets):
    main_id, _, _, events = report_datasets

    response = client.get(
        f"{ROOT}/{main_id}/export",
        params={"format": "csv"},
    )

    assert response.status_code == 200

    rows = list(csv.DictReader(StringIO(response.text)))

    assert tuple(rows[0].keys()) == CSV_COLUMNS
    assert "discard-this" not in response.text
    assert "private-data" not in response.text

    for event in events:
        assert event["fingerprint"] not in response.text

    assert any(
        row["username"] == "'=SUM(1,2)"
        for row in rows
    )


def test_csv_empty_dataset(client, report_datasets):
    _, _, empty_id, _ = report_datasets

    response = client.get(
        f"{ROOT}/{empty_id}/export",
        params={"format": "csv"},
    )

    assert response.status_code == 200

    rows = list(csv.reader(StringIO(response.text)))

    assert rows == [list(CSV_COLUMNS)]


def test_pdf_empty_dataset(client, report_datasets):
    _, _, empty_id, _ = report_datasets

    response = client.get(
        f"{ROOT}/{empty_id}/export",
        params={"format": "pdf"},
    )

    assert response.status_code == 200
    assert response.content.startswith(b"%PDF-")
    assert response.content.rstrip().endswith(b"%%EOF")

def extract_pdf_text(content):
    from io import BytesIO
    from pypdf import PdfReader

    reader = PdfReader(BytesIO(content))

    return "\n".join(
        page.extract_text() or ""
        for page in reader.pages
    )


def test_pdf_report_content(client, report_datasets):
    main_id, _, _, _ = report_datasets

    response = client.get(
        f"{ROOT}/{main_id}/export",
        params={"format": "pdf"},
    )

    assert response.status_code == 200

    text = extract_pdf_text(response.content)

    assert "CyberBee Security Report" in text
    assert "Reports Main" in text
    assert str(main_id) in text
    assert "Generated at (UTC)" in text
    assert "Controlled simulation / educational use" in text
    assert "No active filters" in text
    assert "Total events: 3" in text
    assert "Unique sessions: 1" in text
    assert "Failed logins: 2" in text
    assert "Simulated successful logins: 1" in text
    assert "Total findings: 0" in text
    assert "No findings matched the selected scope." in text

    assert "Reports Other" not in text
    assert "other-dataset-user" not in text
    assert "discard-this" not in text
    assert "private-data" not in text


def test_pdf_normalizes_offset_filter_bounds(client, report_datasets):
    main_id, _, _, _ = report_datasets
    response = client.get(
        f"{ROOT}/{main_id}/export",
        params={
            "format": "pdf",
            "from": "2026-02-01T12:00:10+02:00",
            "to": "2026-02-01T05:00:20-05:00",
        },
    )
    assert response.status_code == 200
    text = extract_pdf_text(response.content)
    assert "From (UTC): 2026-02-01T10:00:10+00:00" in text
    assert "To (UTC): 2026-02-01T10:00:20+00:00" in text
    assert "Total events: 2" in text


def test_pdf_preserves_dataset_and_filter_characters():
    dataset = SimpleNamespace(id=uuid4(), name="Laboratório 学生")
    filters = EventFilterQuery(username="学生")
    text = extract_pdf_text(generate_pdf(dataset, [], filters, evaluate_findings(dataset.id, [])))
    assert "Dataset: Laboratório 学生" in text
    assert "Username: 学生" in text


def test_pdf_respects_filters(client, report_datasets):
    main_id, _, _, _ = report_datasets

    response = client.get(
        f"{ROOT}/{main_id}/export",
        params={
            "format": "pdf",
            "simulated_success": "false",
        },
    )

    assert response.status_code == 200

    text = extract_pdf_text(response.content)

    assert "Simulated success: False" in text
    assert "Total events: 2" in text
    assert "Unique sessions: 1" in text
    assert "Failed logins: 2" in text
    assert "Simulated successful logins: 0" in text
    assert "Total findings: 0" in text
    assert "No active filters" not in text



@pytest.mark.parametrize(
    "filters, expected_count",
    [
        ({"username": "student"}, 2),
        ({"username": "unknown-user"}, 0),
        ({"source_ip": "192.0.2.10"}, 3),
        ({"source_ip": "192.0.2.99"}, 0),
        ({"event_type": "cowrie.login.failed"}, 2),
        ({"event_type": "cowrie.login.success"}, 1),
        (
            {
                "from": "2026-02-01T10:00:10Z",
                "to": "2026-02-01T10:00:20Z",
            },
            2,
        ),
        (
            {
                "username": "student",
                "simulated_success": "false",
            },
            1,
        ),
    ],
)
@pytest.mark.parametrize("format", ["csv", "pdf"])
def test_export_filter_combinations(
    client, report_datasets, filters, expected_count, format
):
    main_id, _, _, _ = report_datasets

    response = client.get(
        f"{ROOT}/{main_id}/export",
        params={"format": format, **filters},
    )

    assert response.status_code == 200

    if format == "csv":
        rows = list(csv.DictReader(StringIO(response.text)))
        assert len(rows) == expected_count
    else:
        text = extract_pdf_text(response.content)
        assert f"Total events: {expected_count}" in text



def test_pdf_includes_only_eligible_sessions_from_dataset_snapshot(client, report_datasets, monkeypatch):
    main_id, other_id, _, _ = report_datasets
    snapshot_time = BASE_TIME + timedelta(hours=1)
    snapshot = Analysis(
        "ready", analysis_time=snapshot_time, scored_sessions=16, anomaly_count=1, non_anomaly_count=15,
        items=(Prediction(
            "session-1", BASE_TIME, BASE_TIME + timedelta(seconds=10), "anomalous",
            BehaviorFeatures(2, 0, 10, 12),
        ),),
    )
    reads = []

    def get_snapshot(dataset_id):
        reads.append(dataset_id)
        return snapshot if dataset_id == main_id else Analysis("not_trained")

    monkeypatch.setattr(analysis_jobs, "get", get_snapshot)
    main_endpoint = f"{ROOT}/{main_id}/export"

    def download_pdf(endpoint, **filters):
        response = client.get(endpoint, params={"format": "pdf", **filters})
        assert response.status_code == 200
        return extract_pdf_text(response.content)

    text = download_pdf(main_endpoint, username="student", simulated_success="false")
    assert "AI Analysis" in text
    assert snapshot.model_version in text
    assert snapshot_time.isoformat() in text
    assert "Sessions scored in the snapshot: 16" in text
    assert "Anomalous" in text and "session-1" in text
    # A later event in the same session lies outside the analyzed span.
    text = download_pdf(main_endpoint, simulated_success="true")
    assert "No available flagged sessions match the selected filters." in text
    assert "session-1" not in text
    assert "AI Analysis" not in download_pdf(f"{ROOT}/{other_id}/export")
    response = client.get(main_endpoint, params={"format": "csv", "username": "student"})
    assert response.status_code == 200
    assert tuple(csv.DictReader(StringIO(response.text)).fieldnames) == CSV_COLUMNS
    assert reads == [main_id, main_id, other_id]


def test_pdf_findings_summary(client, report_datasets):
    main_id, _, _, _ = report_datasets

    rows = []

    for index in range(6):
        event_id = uuid4()
        success = index == 5

        rows.append(
            {
                "id": event_id,
                "dataset_id": main_id,
                "fingerprint": event_id.hex * 2,
                "session_key": "findings-session",
                "occurred_at": BASE_TIME + timedelta(
                    minutes=30, seconds=index * 10
                ),
                "event_type": (
                    "cowrie.login.success"
                    if success
                    else "cowrie.login.failed"
                ),
                "source_ip": "192.0.2.50",
                "username": "synthetic-user",
                "simulated_success": success,
                "details": {},
            }
        )

    with engine().begin() as db:
        db.execute(Event.__table__.insert(), rows)

    response = client.get(
        f"{ROOT}/{main_id}/export",
        params={
            "format": "pdf",
            "source_ip": "192.0.2.50",
        },
    )

    assert response.status_code == 200

    text = extract_pdf_text(response.content)

    assert "Total events: 6" in text
    assert "Failed logins: 5" in text
    assert "Simulated successful logins: 1" in text
    assert "Total findings: 3" in text
    assert "High: 1 | Medium: 1 | Low: 1" in text
    assert "Priority Findings" in text and "Detection rules" in text
    assert "At least 5 failed logins from the same IP within 5 minutes." in text
    assert text.index("High | F-03") < text.index("Medium | F-01") < text.index("Low | F-02")

    for outcome, count, findings_count in (("false", 5, 3), ("true", 1, 1)):
        params = {"source_ip": "192.0.2.50", "simulated_success": outcome}
        api_response = client.get(f"{ROOT}/{main_id}/findings", params=params)
        pdf_response = client.get(f"{ROOT}/{main_id}/export", params={**params, "format": "pdf"})
        csv_response = client.get(f"{ROOT}/{main_id}/export", params={**params, "format": "csv"})
        assert api_response.status_code == pdf_response.status_code == csv_response.status_code == 200
        assert api_response.json()["total"] == findings_count
        text = extract_pdf_text(pdf_response.content)
        assert f"Total findings: {findings_count}" in text
        assert f"Total events: {count}" in text
        assert "High | F-03" in text
        assert "Failed attempts: 5 | Simulated successes: 1" in text
        assert len(list(csv.DictReader(StringIO(csv_response.text)))) == count


def test_pdf_priority_spans_pages_and_discloses_omissions():
    from dataclasses import replace
    from io import BytesIO

    from pypdf import PdfReader

    dataset = SimpleNamespace(id=uuid4(), name="Multipage synthetic dataset", source_type="synthetic")
    sample = [
        SimpleNamespace(
            id=uuid4(), dataset_id=dataset.id, occurred_at=BASE_TIME + timedelta(seconds=index),
            event_type="cowrie.login.success" if index == 3 else "cowrie.login.failed",
            source_ip="192.0.2.10", username="trial", simulated_success=index == 3,
        )
        for index in range(4)
    ]
    report = evaluate_findings(dataset.id, sample)
    findings = tuple(replace(report.items[0], grouping_value=f"192.0.2.{index + 10}") for index in range(15))
    from backend.app.services.findings import summarize_findings
    report = summarize_findings(dataset.id, findings)
    pdf = PdfReader(BytesIO(generate_pdf(dataset, [], EventFilterQuery(), report)))
    assert len(pdf.pages) >= 3
    pages = [page.extract_text() for page in pdf.pages]
    assert all(f"Page {index}" in text for index, text in enumerate(pages, 1))
    text = " ".join(pages)
    assert "3 omitted from this section" in text
    assert text.count("Failed attempts: 3 | Simulated successes: 1") == 12
    assert "Methodology and limitations" in text


def test_export_performance_10000_events(client):
    from time import perf_counter

    dataset_id = uuid4()
    rows = []

    for index in range(10000):
        event_id = uuid4()
        success = index % 10 == 0

        rows.append(
            {
                "id": event_id,
                "dataset_id": dataset_id,
                "fingerprint": event_id.hex * 2,
                "session_key": f"session-{index % 100}",
                "occurred_at": BASE_TIME + timedelta(
                    seconds=index
                ),
                "event_type": (
                    "cowrie.login.success"
                    if success
                    else "cowrie.login.failed"
                ),
                "source_ip": f"192.0.2.{index % 100 + 1}",
                "username": f"user-{index % 100}",
                "simulated_success": success,
                "details": {},
            }
        )

    try:
        with engine().begin() as db:
            db.execute(
                Dataset.__table__.insert(),
                {
                    "id": dataset_id,
                    "name": "Performance Test Dataset",
                    "source_type": "synthetic",
                },
            )

            db.execute(Event.__table__.insert(), rows)

        for format in ("csv", "pdf"):
            start = perf_counter()

            response = client.get(
                f"{ROOT}/{dataset_id}/export",
                params={"format": format},
            )

            elapsed = perf_counter() - start

            print(
                f"\n{format.upper()} export: "
                f"10000 events in {elapsed:.3f} seconds"
            )

            assert response.status_code == 200
            assert elapsed <= 10.0

            if format == "csv":
                exported_rows = list(
                    csv.DictReader(StringIO(response.text))
                )
                assert len(exported_rows) == 10000

            else:
                text = extract_pdf_text(response.content)

                assert "Total events: 10000" in text
                assert "Unique sessions: 100" in text
                assert "Failed logins: 9000" in text
                assert "Simulated successful logins: 1000" in text

    finally:
        with engine().begin() as db:
            db.execute(
                delete(Dataset).where(
                    Dataset.id == dataset_id
                )
            )

