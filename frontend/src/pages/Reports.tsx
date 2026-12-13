import { useEffect, useRef, useState } from "react";
import { ApiError, buildEventsQuery } from "../api/client";
import { parseInitialFilters, validateAndBuildQueryParams } from "./Events";

export type ReportFormat = "csv" | "pdf";

// Export all matching events, not just the current page of the Events table.
export function reportFilters(initialQuery = ""): string {
  const raw = new URLSearchParams(initialQuery);
  const outcome = raw.get("simulated_success");
  if (outcome !== null && outcome !== "" && outcome !== "true" && outcome !== "false") {
    throw new Error("Invalid authentication outcome filter.");
  }
  const { draft } = parseInitialFilters(initialQuery);
  const { params, error } = validateAndBuildQueryParams(draft, 1);
  if (error || !params) throw new Error(error ?? "Invalid event filters.");
  const { from, to, event_type, source_ip, username, simulated_success } = params;
  return buildEventsQuery({ from, to, event_type, source_ip, username, simulated_success });
}

export function reportUrl(datasetId: string, format: ReportFormat, initialQuery = ""): string {
  const query = new URLSearchParams(reportFilters(initialQuery));
  query.set("format", format);
  return `/api/v1/datasets/${encodeURIComponent(datasetId)}/export?${query}`;
}

export function reportFilename(datasetId: string, format: ReportFormat): string {
  return `cyberbee-${datasetId.replace(/[^a-zA-Z0-9_-]/g, "_")}.${format}`;
}

// The existing JSON API helper cannot read binary PDF/CSV bodies.
export async function fetchReport(datasetId: string, format: ReportFormat, initialQuery = "", signal?: AbortSignal): Promise<Blob> {
  const response = await fetch(reportUrl(datasetId, format, initialQuery), { signal, credentials: "same-origin", cache: "no-store" });
  if (!response.ok) throw new ApiError(response.status);
  const expected = format === "csv" ? "text/csv" : "application/pdf";
  if (response.headers.get("content-type")?.split(";")[0].trim().toLowerCase() !== expected) {
    throw new Error("Unexpected report content type.");
  }
  const blob = await response.blob();
  if (blob.size === 0) throw new Error("The downloaded report is empty.");
  return blob;
}

export function reportError(failure: unknown): string {
  if (failure instanceof ApiError) {
    if (failure.status === 401) return "Your login session has expired.";
    if (failure.status === 404) return "Dataset not found.";
    if (failure.status === 400 || failure.status === 422) return "Invalid filters. Return to Events to review your filters.";
  }
  return "Could not download the report. Please retry.";
}

function saveReport(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  try {
    anchor.href = url;
    anchor.download = filename;
    document.body.appendChild(anchor);
    anchor.click();
  } finally {
    anchor.remove();
    // Allow the browser to initiate the download before releasing the URL.
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}

type Props = { datasetId: string; datasetName?: string; initialQuery?: string; onExpired: () => void };
export function Reports(props: Props) {
  return <ReportsBrowser key={JSON.stringify([props.datasetId, props.initialQuery ?? ""])} {...props} />;
}

function ReportsBrowser({ datasetId, datasetName, initialQuery = "", onExpired }: Props) {
  const [format, setFormat] = useState<ReportFormat>("csv");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const pending = useRef<AbortController | null>(null);
  useEffect(() => () => { pending.current?.abort(); }, []);

  let query = "";
  let filterError = "";
  try { query = reportFilters(initialQuery); }
  catch { filterError = "Invalid filters. Return to Events to review your filters."; }
  const eventsHref = `#/datasets/${encodeURIComponent(datasetId)}/events${initialQuery ? `?${initialQuery.replace(/^\?/, "")}` : ""}`;

  async function download() {
    if (pending.current || filterError) return;
    const controller = new AbortController();
    pending.current = controller;
    setBusy(true); setError(""); setNotice("");
    try {
      const blob = await fetchReport(datasetId, format, initialQuery, controller.signal);
      if (controller.signal.aborted) return;
      saveReport(blob, reportFilename(datasetId, format));
      setNotice(`${format.toUpperCase()} download started.`);
    } catch (failure: unknown) {
      if (controller.signal.aborted) return;
      setError(reportError(failure));
      if (failure instanceof ApiError && failure.status === 401) onExpired();
    } finally {
      if (pending.current === controller) pending.current = null;
      if (!controller.signal.aborted) setBusy(false);
    }
  }

  return <section aria-labelledby="reports-heading">
    <h2 id="reports-heading">Reports — {datasetName ?? datasetId}</h2>
    <p>Export normalized honeypot data for the selected dataset. Reports include all events matching the active filters, not only the current page.</p>
    <p>Active filters: {filterError ? "Invalid" : query ? Array.from(new URLSearchParams(query), ([key, value]) => `${key}: ${value}`).join(" · ") : "None"}</p>
    <p><a href={eventsHref}>Review filters in Events</a></p>
    <form onSubmit={event => { event.preventDefault(); void download(); }}>
      <label htmlFor="report-format">Report format</label>{" "}
      <select id="report-format" value={format} disabled={busy} onChange={event => { setFormat(event.target.value === "pdf" ? "pdf" : "csv"); setError(""); setNotice(""); }}>
        <option value="csv">CSV</option>
        <option value="pdf">PDF</option>
      </select>{" "}
      <button type="submit" disabled={busy || Boolean(filterError)}>{busy ? "Preparing report…" : "Download report"}</button>
    </form>
    {filterError && <p className="alert" role="alert">{filterError}</p>}
    {busy && <p role="status">Preparing report…</p>}
    {error && <p className="alert" role="alert">{error}</p>}
    {notice && <p role="status">{notice}</p>}
  </section>;
}
