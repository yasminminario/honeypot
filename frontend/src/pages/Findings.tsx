import { useEffect, useState } from "react";
import { api, ApiError, formatUtcTimestamp } from "../api/client";
import { investigationFilterQuery } from "./Events";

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
  evidence_session_keys?: string[];
};
export type FindingsResponse = {
  dataset_id: string;
  items: Finding[];
  total: number;
  summary: { total: number; by_rule: Record<string, number>; by_severity: Record<string, number> };
  rules?: { id: string; title: string; severity: string; description: string }[];
  scope_description?: string;
  limitations?: string;
};

// Findings use the event filters, but not event-list pagination or ordering.
export function findingFilters(initialQuery = ""): string {
  return investigationFilterQuery(initialQuery);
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

export function findingSessionHref(datasetId: string, sessionKey: string): string {
  return `#/datasets/${encodeURIComponent(datasetId)}/sessions?${new URLSearchParams({ session: sessionKey })}`;
}

type ViewProps = { datasetId: string; datasetSourceType?: string; initialQuery?: string; data: FindingsResponse };
export function FindingsView({ datasetId, datasetSourceType, initialQuery = "", data }: ViewProps) {
  if (data.dataset_id !== datasetId || data.items.some(item => item.dataset_id !== datasetId)) {
    return <p className="alert" role="alert">Unexpected dataset in findings response.</p>;
  }
  return <>
    {data.scope_description && <p className="muted">{data.scope_description}</p>}
    {data.limitations && <p className="muted">{data.limitations}</p>}
    {data.rules && <details className="panel" style={{ marginBlock: "1rem" }}>
      <summary>How the detection rules work</summary>
      <dl className="detail-list">
        {data.rules.map(rule => <div key={rule.id}>
          <dt><strong>{rule.id} | {rule.title}</strong> ({rule.severity})</dt>
          <dd>{rule.description}</dd>
        </div>)}
      </dl>
    </details>}
    <p role="status">{data.total} security finding(s).</p>
    <dl className="severity-counts">
      {(["high", "medium", "low"] as const).map(severity => <div className="card" key={severity}>
        <dt><span className={`badge severity-${severity}`}>{severity}</span></dt>
        <dd className="metric">{data.summary.by_severity[severity] ?? 0}</dd>
      </div>)}
    </dl>
    {data.items.length === 0 ? <p className="empty-state">No security findings match the selected dataset and filters.</p> :
      data.items.map((finding, i) => <article className={`panel finding-card finding-${finding.severity}`} key={`${finding.rule}:${finding.grouping_value}:${finding.window_start}:${i}`}>
        <div className="section-header">
          <h3>{finding.rule} — {finding.title}</h3>
          <span className={`badge severity-${finding.severity}`}>{finding.severity}</span>
        </div>
        <p>{finding.description}</p>
        <dl className="detail-list">
          <dt>{finding.grouping_field === "source_ip" ? "Source IP" : "Username"}</dt><dd>{finding.grouping_value}</dd>
          <dt>Window start</dt><dd>{formatUtcTimestamp(finding.window_start)}</dd>
          <dt>Window end</dt><dd>{formatUtcTimestamp(finding.window_end)}</dd>
          <dt>Events</dt><dd>{finding.event_count}</dd>
          <dt>Failed attempts</dt><dd>{finding.failed_attempt_count}</dd>
          <dt>{datasetSourceType === "external" ? "Successful logins" : "Simulated successful logins"}</dt><dd>{finding.simulated_success_count}</dd>
        </dl>
        {finding.simulated_success_label && <p>{finding.simulated_success_label}</p>}
        {!!finding.evidence_session_keys?.length && <details className="dataset-details">
          <summary>Sessions for AI assessment ({finding.evidence_session_keys.length})</summary>
          <ul>{finding.evidence_session_keys.map(key => <li key={key}>
            <a href={findingSessionHref(datasetId, key)}>{key}</a>
          </li>)}</ul>
        </details>}
        <details className="dataset-details">
          <summary>Evidence events ({finding.evidence_event_ids.length})</summary>
          {finding.evidence_event_ids.length === 0 ? <p>No evidence events.</p> : <ol className="evidence-list">{finding.evidence_event_ids.map((id, index) => <li key={`${id}:${index}`}><a href={findingEvidenceHref(datasetId, id, initialQuery)}>View evidence event {index + 1}</a><code>{id}</code></li>)}</ol>}
        </details>
      </article>)}
  </>;
}

type Props = { datasetId: string; datasetName?: string; datasetSourceType?: string; initialQuery?: string; onExpired: () => void };
export function Findings(props: Props) {
  return <FindingsBrowser key={JSON.stringify([props.datasetId, props.initialQuery ?? ""])} {...props} />;
}
function FindingsBrowser({ datasetId, datasetName, datasetSourceType, initialQuery = "", onExpired }: Props) {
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
  let invalidFilters = false;
  try { query = findingFilters(initialQuery); } catch { invalidFilters = true; }
  return <section aria-labelledby="findings-heading">
    <h2 id="findings-heading">Security findings — {datasetName ?? datasetId}</h2>
    <p>
      {datasetSourceType === "external"
        ? "Findings describe detected patterns in external application authentication telemetry, not confirmed compromises."
        : "Findings describe detected patterns in normalized honeypot data, not confirmed real-world compromise."}
    </p>
    <div className="scope-banner">
      <p>Active filters: {invalidFilters ? "Invalid" : query ? Array.from(new URLSearchParams(query), ([key, value]) => `${key}: ${value}`).join(" · ") : "None"}</p>
      <a href={`#/datasets/${encodeURIComponent(datasetId)}/events${initialQuery ? `?${initialQuery}` : ""}`}>Review filters in Events</a>
    </div>
    {loading && <p role="status">Loading findings…</p>}
    {error && <div className="alert" role="alert">
      <p>{invalidFilters ? "Invalid filters. Return to Events to review your filters." : error}</p>
      {!invalidFilters && <button type="button" onClick={() => setRetry(n => n + 1)}>Retry</button>}
    </div>}
    {!loading && !error && data && <FindingsView datasetId={datasetId} datasetSourceType={datasetSourceType} initialQuery={initialQuery} data={data} />}
  </section>;
}
