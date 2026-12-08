import csv
from io import StringIO, BytesIO
from datetime import datetime, timezone
from functools import lru_cache

from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
from xml.sax.saxutils import escape


CSV_COLUMNS = (
    "event_id",
    "session_key",
    "occurred_at_utc",
    "event_type",
    "source_ip",
    "username",
    "simulated_success",
)


@lru_cache(maxsize=1)
def report_value_font():
    name = "WenQuanYiZenHei"
    pdfmetrics.registerFont(TTFont(name, "/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc"))
    return name


def format_filter_value(value: object) -> str:
    if isinstance(value, datetime):
        return value.astimezone(timezone.utc).isoformat()
    return str(value)


def escape_csv_value(value: object) -> str:
    if value is None:
        return ""

    text = str(value)

    if text.startswith(("=", "+", "-", "@")):
        return "'" + text

    return text

def generate_csv(events) -> bytes:
    output = StringIO()
    writer = csv.writer(output)

    writer.writerow(CSV_COLUMNS)

    for event in events:
        writer.writerow([
            escape_csv_value(event.id),
            escape_csv_value(event.session_key),
            event.occurred_at.astimezone(timezone.utc).isoformat(),
            escape_csv_value(event.event_type),
            escape_csv_value(event.source_ip),
            escape_csv_value(event.username),
            escape_csv_value(event.simulated_success),
        ])

    return output.getvalue().encode("utf-8")

def generate_pdf(dataset, events, filters, findings) -> bytes:
    output = BytesIO()
    document = SimpleDocTemplate(output, pagesize=A4)
    styles = getSampleStyleSheet()
    value_style = ParagraphStyle("ReportValue", parent=styles["Normal"], fontName=report_value_font())
    story = []

    story.append(Paragraph("CyberBee Security Report", styles["Title"]))
    story.append(Spacer(1, 12))

    story.append(Paragraph(
        "Controlled simulation / educational use",
        styles["Normal"]
    ))
    story.append(Spacer(1, 12))

    generated_at = datetime.now(timezone.utc).isoformat()

    story.append(Paragraph(
        "Dataset Information", styles["Heading2"]
    ))

    story.append(Paragraph(
        f"Dataset: {escape(dataset.name)}", value_style
    ))

    story.append(Paragraph(
        f"Dataset ID: {dataset.id}", styles["Normal"]
    ))

    story.append(Paragraph(
        f"Generated at (UTC): {generated_at}", styles["Normal"]
    ))

    story.append(Spacer(1, 12))

    story.append(Paragraph("Active Filters", styles["Heading2"]))

    active_filters = {
        "From (UTC)": filters.from_time,
        "To (UTC)": filters.to_time,
        "Event type": filters.event_type,
        "Source IP": filters.source_ip,
        "Username": filters.username,
        "Simulated success": filters.simulated_success,
    }

    for label, value in active_filters.items():
        if value is not None:
            story.append(Paragraph(
                f"{label}: {escape(format_filter_value(value))}",
                value_style,
            ))

    if all(value is None for value in active_filters.values()):
        story.append(Paragraph(
            "No active filters", styles["Normal"]
        ))

    story.append(Spacer(1, 12))
    total_events = len(events)
    unique_sessions = len({event.session_key for event in events})

    failed_logins = sum(
        1 for event in events
        if event.event_type == "cowrie.login.failed"
    )

    successful_logins = sum(
        1 for event in events
        if event.event_type == "cowrie.login.success"
    )

    story.append(Paragraph("Event Statistics", styles["Heading2"]))

    statistics = {
        "Total events": total_events,
        "Unique sessions": unique_sessions,
        "Failed logins": failed_logins,
        "Simulated successful logins": successful_logins,
    }

    for label, value in statistics.items():
        story.append(Paragraph(
            f"{label}: {value}", styles["Normal"]
        ))

    story.append(Spacer(1, 12))
    story.append(Paragraph("Security Findings", styles["Heading2"]))

    summary = findings.summary

    story.append(Paragraph(
        f"Total findings: {summary.total}",
        styles["Normal"]
    ))

    story.append(Paragraph(
        "Findings by severity", styles["Heading3"]
    ))

    for severity, count in summary.by_severity.items():
        story.append(Paragraph(
            f"{escape(str(severity))}: {count}",
            styles["Normal"]
        ))

    story.append(Paragraph(
        "Findings by rule", styles["Heading3"]
    ))

    for rule, count in summary.by_rule.items():
        story.append(Paragraph(
            f"{escape(str(rule))}: {count}",
            styles["Normal"]
        ))

    story.append(Spacer(1, 12))
    document.build(story)
    return output.getvalue()
