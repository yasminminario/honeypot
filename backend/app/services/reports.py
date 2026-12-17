import csv
from io import StringIO, BytesIO
from datetime import datetime, timezone
from functools import lru_cache

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from xml.sax.saxutils import escape


from .anomalies import Analysis
from .findings import FAILED_EVENT_TYPE, SUCCESS_EVENT_TYPE, rules_for_source
from .investigation import finding_guidance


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

INK = colors.HexColor("#172135")
MUTED = colors.HexColor("#45546a")
GOLD = colors.HexColor("#a0651c")
PALE = colors.HexColor("#f3f5f8")
LINE = colors.HexColor("#dce2e9")
SEVERITY_ORDER = ("high", "medium", "low")
PRIORITY_LIMIT = 12


def report_page(canvas, document, footer_label: str = "Controlled simulation / educational use"):
    width, height = A4
    left, right = document.leftMargin, width - document.rightMargin
    canvas.saveState()
    canvas.setStrokeColor(LINE)
    canvas.line(left, height - 46, right, height - 46)
    canvas.line(left, 40, right, 40)
    canvas.setFont("Helvetica-Bold", 9)
    canvas.setFillColor(INK)
    canvas.drawString(left, height - 34, "CYBERBEE")
    canvas.setFont("Helvetica", 9)
    canvas.setFillColor(MUTED)
    canvas.drawRightString(right, height - 34, "Security investigation")
    canvas.drawString(left, 26, footer_label)
    canvas.drawRightString(right, 26, f"Page {document.page}")
    canvas.restoreState()


def report_table(rows, widths, body):
    cells = [[Paragraph(escape(str(value)), body) for value in row] for row in rows]
    table = Table(cells, colWidths=widths, hAlign="LEFT", repeatRows=1)
    table.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), LINE),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [PALE, colors.white]),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 7),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 7),
        ("LEFTPADDING", (0, 0), (-1, -1), 9),
        ("RIGHTPADDING", (0, 0), (-1, -1), 9),
        ("LINEBELOW", (0, 0), (-1, 0), .5, LINE),
    ]))
    return table


def matching_anomalies(events, analysis: Analysis):
    candidates = {
        item.session_key: item for item in analysis.items
        if item.prediction == "anomalous"
    }
    matching_keys = set()
    for event in events:
        candidate = candidates.get(event.session_key)
        if candidate and candidate.started_at <= event.occurred_at <= candidate.ended_at:
            matching_keys.add(event.session_key)
    return [item for item in analysis.items if item.session_key in matching_keys]


def generate_pdf(dataset, events, filters, findings, analysis: Analysis | None = None) -> bytes:
    output = BytesIO()
    document = SimpleDocTemplate(
        output, pagesize=A4, leftMargin=48, rightMargin=48,
        topMargin=61, bottomMargin=54, title="CyberBee Security Report",
        author="CyberBee",
    )
    base = getSampleStyleSheet()
    body = ParagraphStyle(
        "ReportBody", parent=base["Normal"], fontName=report_value_font(),
        textColor=INK, fontSize=10.5, leading=15, spaceAfter=6,
    )
    title = ParagraphStyle(
        "ReportTitle", parent=base["Title"], alignment=0, textColor=INK,
        fontSize=26, leading=31, spaceAfter=12,
    )
    section = ParagraphStyle(
        "ReportSection", parent=base["Heading2"], textColor=INK,
        fontSize=15, leading=19, spaceBefore=14, spaceAfter=7,
    )
    finding_heading = ParagraphStyle(
        "ReportFinding", parent=base["Heading3"], textColor=GOLD,
        fontSize=11, leading=15, spaceBefore=9, spaceAfter=4,
    )

    def paragraph(value, style=body):
        return Paragraph(escape(str(value)), style)

    total = len(events)
    sessions = len({event.session_key for event in events})
    failed = sum(
        (event.simulated_success is False or event.event_type == FAILED_EVENT_TYPE)
        for event in events
    )
    successes = sum(
        (event.simulated_success is True or event.event_type == SUCCESS_EVENT_TYPE)
        for event in events
    )
    summary = findings.summary
    source_type = getattr(dataset, "source_type", None)
    is_external = source_type == "external"
    source = {
        "synthetic": "Generated synthetic fixtures.",
        "simulated": "Controlled simulation data.",
        "cowrie": "Authentication telemetry captured in the isolated Cowrie lab.",
        "external": "Authentication telemetry ingested from an authorized external application.",
    }.get(source_type, "No dataset provenance label was supplied.")
    success_phrase = "successful logins" if is_external else "simulated successful logins"
    success_metric_label = "Successful logins" if is_external else "Simulated successful logins"
    success_finding_label = "Successful logins" if is_external else "Simulated successes"
    rules = rules_for_source(source_type or "cowrie")
    scope_text, limitation_text = finding_guidance(source_type or "cowrie")
    footer_label = (
        "External application telemetry / investigative use"
        if is_external
        else "Controlled simulation / educational use"
    )
    active_filters = {
        "From (UTC)": filters.from_time,
        "To (UTC)": filters.to_time,
        "Event type": filters.event_type,
        "Source IP": filters.source_ip,
        "Username": filters.username,
        "Successful outcome" if is_external else "Simulated success": filters.simulated_success,
    }
    active = [(label, format_filter_value(value)) for label, value in active_filters.items() if value is not None]
    story = [
        paragraph("CyberBee Security Report", title),
        paragraph(f"Dataset: {dataset.name}"),
        paragraph(f"Dataset ID: {dataset.id}"),
        paragraph(f"Generated at (UTC): {datetime.now(timezone.utc).isoformat()}"),
        paragraph("Executive summary", section),
        paragraph(source),
        paragraph(
            f"The selected event scope contains {total} events across {sessions} sessions, "
            f"including {failed} failed and {successes} {success_phrase}. "
            f"{summary.total} findings matched the selection, of which "
            f"{summary.by_severity['high']} were high severity."
        ),
        paragraph("Active Filters", section),
    ]
    if active:
        story.extend(paragraph(f"{label}: {value}") for label, value in active)
    else:
        story.append(paragraph("No active filters"))
    story.extend([
        paragraph("Event statistics", section),
        report_table(
            [("Event volume", "Authentication outcomes"),
             (f"Total events: {total}", f"Failed logins: {failed}"),
             (f"Unique sessions: {sessions}", f"{success_metric_label}: {successes}")],
            [document.width / 2] * 2, body,
        ),
        paragraph("Findings summary", section),
        paragraph(f"Total findings: {summary.total}"),
        report_table(
            [("Severity", "Detection rule", "Findings")] + [
                (rule.severity.capitalize(), f"{rule.id} | {rule.title}", summary.by_rule[rule.id])
                for rule in rules
            ],
            [75, document.width - 137, 62], body,
        ),
        Spacer(1, 6),
        paragraph("Findings by severity: " + " | ".join(
            f"{severity.capitalize()}: {summary.by_severity[severity]}" for severity in SEVERITY_ORDER
        )),
        paragraph("Priority Findings", section),
    ])
    ordered = sorted(findings.items, key=lambda finding: SEVERITY_ORDER.index(finding.severity))
    if not ordered:
        story.append(paragraph("No findings matched the selected scope."))
    else:
        shown = ordered[:PRIORITY_LIMIT]
        omitted = len(ordered) - len(shown)
        story.append(paragraph(
            f"Showing {len(shown)} of {len(ordered)} findings, ordered by severity and recency. "
            f"{omitted} omitted from this section."
        ))
        for finding in shown:
            grouping = "Source IP" if finding.grouping_field == "source_ip" else "Username"
            story.append(KeepTogether([
                paragraph(f"{finding.severity.capitalize()} | {finding.rule} | {finding.title}", finding_heading),
                paragraph(f"{grouping}: {finding.grouping_value}"),
                paragraph(f"Evidence window (UTC): {format_filter_value(finding.window_start)} to {format_filter_value(finding.window_end)}"),
                paragraph(
                    f"Failed attempts: {finding.failed_attempt_count} | "
                    f"{success_finding_label}: {finding.simulated_success_count}"
                ),
                paragraph(finding.description),
            ]))
    if analysis is not None and analysis.status == "ready":
        matching = matching_anomalies(events, analysis)
        story.extend([
            paragraph("AI Analysis", section),
            paragraph(f"Model: Random Forest classifier | {analysis.model_version}"),
            paragraph(f"Analysis snapshot (UTC): {format_filter_value(analysis.analysis_time)}"),
            paragraph(
                f"Sessions scored in the snapshot: {analysis.scored_sessions} | "
                f"Predicted anomalous: {analysis.anomaly_count} | "
                f"Predicted not anomalous: {analysis.non_anomaly_count}"
            ),
            paragraph(
                "A predicted-anomalous session is included when an event within its analyzed time span "
                "matches all report filters. Predictions are triage signals, not confirmed attacks."
            ),
        ])
        visible_anomalies = sum(item.prediction == "anomalous" for item in analysis.items)
        if visible_anomalies < analysis.anomaly_count:
            story.append(paragraph(
                f"The snapshot retained {visible_anomalies} predicted-anomalous sessions for review. "
                "Matching is limited to that set."
            ))
        if not matching:
            story.append(paragraph("No available flagged sessions match the selected filters."))
        else:
            success_ratio_label = "success rate" if is_external else "simulated success"
            story.append(report_table(
                [("Session / authentication span (UTC)", "Classification", "Behavior")] + [
                    (
                        f"{item.session_key} | {format_filter_value(item.started_at)} to "
                        f"{format_filter_value(item.ended_at)}",
                        "Anomalous",
                        f"{item.features.failed_attempts} failures | "
                        f"{item.features.success_ratio:.0%} {success_ratio_label} | "
                        f"{item.features.attempts_per_minute:.1f} attempts/min",
                    )
                    for item in matching
                ],
                [document.width - 218, 48, 170], body,
            ))
    story.append(paragraph("Detection rules", section))
    for rule in rules:
        story.extend([
            paragraph(f"{rule.id} | {rule.severity.capitalize()} | {rule.title}", finding_heading),
            paragraph(rule.description),
        ])
    story.extend([
        paragraph("Methodology and limitations", section),
        paragraph(scope_text),
        paragraph(limitation_text),
    ])
    draw_page = lambda canvas, doc: report_page(canvas, doc, footer_label)
    document.build(story, onFirstPage=draw_page, onLaterPages=draw_page)
    return output.getvalue()
