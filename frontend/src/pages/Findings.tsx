import { useEffect, useState } from "react";
import { api, ApiError, buildEventsQuery, formatUtcTimestamp } from "../api/client";
import { parseInitialFilters, validateAndBuildQueryParams } from "./Events";

export type Finding = {
  rule: "F-01" | "F-02" | "F-03";
  title: string;
  severity: "low" | "medium" | "high";
  dataset_id: string;
  grouping_field: "source_ip" | "username";
  grouping_value: string;
  window_start: string;
  window_end: string;
  event_count: number;
  failed_attempt_count: number;
  simulated_success_count: number;
  simulated_success_label: string | null;
  description: string;
  evidence_event_ids: string[];
};
export type FindingsResponse = {
  dataset_id: string;
  items: Finding[];
  total: number;
  summary: { total: number; by_rule: Record<string, number>; by_severity: Record<string, number> };
};

// Findings use the event filters, but not event-list pagination or ordering.
export function findingFilters(initialQuery = ""): string {
  const { draft } = parseInitialFilters(initialQuery);
  const { params, error } = validateAndBuildQueryParams(draft, 1);
  if (error || !params) throw new Error(error ?? "Invalid event filters.");
  const { from, to, event_type, source_ip, username, simulated_success } = params;
  return buildEventsQuery({ from, to, event_type, source_ip, username, simulated_success });
}

export async function getFindings(datasetId: string, initialQuery = "", signal?: AbortSignal): Promise<FindingsResponse> {
  const query = findingFilters(initialQuery);
  const result = await api<FindingsResponse>(`/datasets/${encodeURIComponent(datasetId)}/findings${query ? `?${query}` : ""}`, { signal });
  if (result.dataset_id !== datasetId || result.items.some(item => item.dataset_id !== datasetId)) {
    throw new Error("Unexpected dataset in findings response.");
  }
  return result;
}

export function findingEvidenceHref(datasetId: string, eventId: string, initialQuery = ""): string {
  const query = findingFilters(initialQuery);
  return `#/datasets/${encodeURIComponent(datasetId)}/events/${encodeURIComponent(eventId)}${query ? `?${query}` : ""}`;
}

type ViewProps = { datasetId: string; initialQuery?: string; data: FindingsResponse };
export function FindingsView({ datasetId, initialQuery = "", data }: ViewProps) {
  if (data.dataset_id !== datasetId || data.items.some(item => item.dataset_id !== datasetId)) {
    return <p className="alert" role="alert">Unexpected dataset in findings response.</p>;
  }
  return <>
    <p role="status">{data.total} security finding(s).</p>
    <dl className="detail-list">
      <dt>High</dt><dd>{data.summary.by_severity.high ?? 0}</dd>
      <dt>Medium</dt><dd>{data.summary.by_severity.medium ?? 0}</dd>
      <dt>Low</dt><dd>{data.summary.by_severity.low ?? 0}</dd>
    </dl>
    {data.items.length === 0 ? <p className="empty-state">No security findings match the selected dataset and filters.</p> :
      data.items.map((finding, i) => <article key={`${finding.rule}:${finding.grouping_value}:${finding.window_start}:${i}`}>
        <h3>{finding.rule} — {finding.title}</h3>
        <p><strong>Severity:</strong> {finding.severity}</p>
        <p>{finding.description}</p>
        <dl className="detail-list">
          <dt>{finding.grouping_field === "source_ip" ? "Source IP" : "Username"}</dt><dd>{finding.grouping_value}</dd>
          <dt>Window start</dt><dd>{formatUtcTimestamp(finding.window_start)}</dd>
          <dt>Window end</dt><dd>{formatUtcTimestamp(finding.window_end)}</dd>
          <dt>Events</dt><dd>{finding.event_count}</dd>
          <dt>Failed attempts</dt><dd>{finding.failed_attempt_count}</dd>
          <dt>Simulated successful logins</dt><dd>{finding.simulated_success_count}</dd>
        </dl>
        {finding.simulated_success_label && <p>{finding.simulated_success_label}</p>}
        <h4>Evidence events ({finding.evidence_event_ids.length})</h4>
        {finding.evidence_event_ids.length === 0 ? <p>No evidence events.</p> : <ul>{finding.evidence_event_ids.map((id, index) => <li key={`${id}:${index}`}><a href={findingEvidenceHref(datasetId, id, initialQuery)}>View evidence event {id}</a></li>)}</ul>}
      </article>)}
  </>;
}

type Props = { datasetId: string; datasetName?: string; initialQuery?: string; onExpired: () => void };
export function Findings(props: Props) {
  return <FindingsBrowser key={JSON.stringify([props.datasetId, props.initialQuery ?? ""])} {...props} />;
}
function FindingsBrowser({ datasetId, datasetName, initialQuery = "", onExpired }: Props) {
  const [data, setData] = useState<FindingsResponse>();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [retry, setRetry] = useState(0);
  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setData(undefined); setError("");
    getFindings(datasetId, initialQuery, controller.signal).then(result => {
      if (!controller.signal.aborted) { setData(result); setLoading(false); }
    }).catch((failure: unknown) => {
      if (controller.signal.aborted) return;
      setLoading(false);
      if (failure instanceof ApiError && failure.status === 401) {
        setError("Your login session has expired."); onExpired(); return;
      }
      if (failure instanceof ApiError && failure.status === 404) setError("Dataset not found.");
      else if (failure instanceof ApiError && (failure.status === 400 || failure.status === 422)) setError("Invalid filters. Return to Events to review your filters.");
      else setError("Could not load security findings. Check your filters or retry.");
    });
    return () => controller.abort();
  }, [datasetId, initialQuery, retry, onExpired]);
  let query = "";
  try { query = findingFilters(initialQuery); } catch { /* Invalid filters are handled by the request error state. */ }
  return <section aria-labelledby="findings-heading">
    <h2 id="findings-heading">Security findings — {datasetName ?? datasetId}</h2>
    <p>Findings describe detected patterns in normalized honeypot data, not confirmed real-world compromise.</p>
    <p>Active filters: {query ? Array.from(new URLSearchParams(query), ([key, value]) => `${key}: ${value}`).join(" · ") : initialQuery && !query ? "None or invalid" : "None"}</p>
    <p><a href={`#/datasets/${encodeURIComponent(datasetId)}/events${query ? `?${query}` : ""}`}>Review filters in Events</a></p>
    {loading && <p role="status">Loading findings…</p>}
    {error && <div className="alert" role="alert"><p>{error}</p><button type="button" onClick={() => setRetry(n => n + 1)}>Retry</button></div>}
    {!loading && !error && data && <FindingsView datasetId={datasetId} initialQuery={initialQuery} data={data} />}
  </section>;
}
