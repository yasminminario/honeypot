import { useEffect, useState } from "react";
import { SessionAssessment } from "./SessionAssessment";
import { api, ApiError, formatUtcTimestamp, type EventOrder, type LabEvent } from "../api/client";
import { OutcomeBadge } from "./Events";

export type SessionSummary = {
  dataset_id: string;
  session_key: string;
  started_at: string;
  ended_at: string;
  source_ip: string | null;
  event_count: number;
  failed_login_count: number;
  successful_login_count: number;
};
export type SessionPage = {
  items: SessionSummary[];
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
};
export type SessionDetail = SessionSummary & { events: LabEvent[] };

// Reuse the existing authenticated JSON client without changing shared files.
export async function getSessions(datasetId: string, page = 1, order: EventOrder = "desc", signal?: AbortSignal): Promise<SessionPage> {
  const query = new URLSearchParams({ page: String(page), page_size: "25", order });
  const result = await api<SessionPage>(`/datasets/${encodeURIComponent(datasetId)}/sessions?${query}`, { signal });
  if (result.items.some((item) => item.dataset_id !== datasetId)) {
    throw new Error("Unexpected dataset in session response.");
  }
  return result;
}

export async function getSessionDetail(datasetId: string, sessionKey: string, signal?: AbortSignal): Promise<SessionDetail> {
  const result = await api<SessionDetail>(`/datasets/${encodeURIComponent(datasetId)}/sessions/${encodeURIComponent(sessionKey)}?order=asc`, { signal });
  if (result.dataset_id !== datasetId || result.session_key !== sessionKey || result.events.some((event) => event.dataset_id !== datasetId || event.session_key !== sessionKey)) {
    throw new Error("Unexpected dataset or session in response.");
  }
  return result;
}

export function sessionEventHref(datasetId: string, eventId: string, eventQuery = ""): string {
  const search = new URLSearchParams(eventQuery);
  const filters = new URLSearchParams();
  for (const key of ["from", "to", "event_type", "source_ip", "username", "simulated_success"]) {
    const value = search.get(key);
    if (value !== null) filters.set(key, value);
  }
  const suffix = filters.toString();
  return `#/datasets/${encodeURIComponent(datasetId)}/events/${encodeURIComponent(eventId)}${suffix ? `?${suffix}` : ""}`;
}

type ViewProps = { datasetId: string; eventQuery?: string; detail: SessionDetail };
export function SessionTimeline({ datasetId, eventQuery, detail }: ViewProps) {
  return (
    <section className="panel timeline-panel" aria-labelledby="timeline-heading">
      <h3 id="timeline-heading">Session timeline — {detail.session_key}</h3>
      <dl className="detail-list">
        <dt>Source IP</dt><dd>{detail.source_ip ?? "—"}</dd>
        <dt>Started (UTC)</dt><dd>{formatUtcTimestamp(detail.started_at)}</dd>
        <dt>Ended (UTC)</dt><dd>{formatUtcTimestamp(detail.ended_at)}</dd>
        <dt>Events</dt><dd>{detail.event_count}</dd>
        <dt>Failed logins</dt><dd>{detail.failed_login_count}</dd>
        <dt>Simulated successful logins</dt><dd>{detail.successful_login_count}</dd>
      </dl>
      {detail.events.length === 0 ? <p className="empty-state">No events in this session.</p> : (
        <div className="table-wrap">
          <table>
            <thead><tr><th>Time (UTC)</th><th>Event type</th><th>Source IP</th><th>Username</th><th>Simulated outcome</th><th>Evidence</th></tr></thead>
            <tbody>{detail.events.map((event) => (
              <tr key={event.id}>
                <td>{formatUtcTimestamp(event.occurred_at)}</td><td>{event.event_type}</td>
                <td>{event.source_ip ?? "—"}</td><td>{event.username ?? "—"}</td>
                <td><OutcomeBadge value={event.simulated_success} /></td>
                <td><a href={sessionEventHref(datasetId, event.id, eventQuery)}>View event</a></td>
              </tr>
            ))}</tbody>
          </table>
        </div>
      )}
    </section>
  );
}

type Props = { datasetId: string; datasetName?: string; initialQuery?: string; onExpired: () => void };

export function Sessions(props: Props) {
  // Reset local selection and pending requests when the dataset changes.
  const requestedSession = new URLSearchParams(props.initialQuery).get("session") || undefined;
  return <SessionBrowser key={JSON.stringify([props.datasetId, requestedSession])}
    requestedSession={requestedSession} {...props} />;
}

function SessionBrowser({ datasetId, datasetName, initialQuery = "", onExpired, requestedSession }: Props & { requestedSession?: string }) {
  const [page, setPage] = useState(1);
  const [order, setOrder] = useState<EventOrder>("desc");
  const [data, setData] = useState<SessionPage>();
  const [selected, setSelected] = useState(requestedSession);
  const [detail, setDetail] = useState<SessionDetail>();
  const [loading, setLoading] = useState(true);
  const [detailLoading, setDetailLoading] = useState(false);
  const [error, setError] = useState("");
  const [detailError, setDetailError] = useState("");
  const [retry, setRetry] = useState(0);
  const [detailRetry, setDetailRetry] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true); setData(undefined); setError("");
    getSessions(datasetId, page, order, controller.signal).then((result) => {
      if (!controller.signal.aborted) { setData(result); setLoading(false); }
    }).catch((failure: unknown) => {
      if (controller.signal.aborted) return;
      setLoading(false);
      if (failure instanceof ApiError && failure.status === 401) { setError("Your login session has expired."); onExpired(); return; }
      setError(failure instanceof ApiError && failure.status === 404 ? "Dataset not found." : "Could not load sessions.");
    });
    return () => controller.abort();
  }, [datasetId, page, order, retry, onExpired]);

  useEffect(() => {
    if (selected === undefined) return;
    const controller = new AbortController();
    setDetailLoading(true); setDetail(undefined); setDetailError("");
    getSessionDetail(datasetId, selected, controller.signal).then((result) => {
      if (!controller.signal.aborted) { setDetail(result); setDetailLoading(false); }
    }).catch((failure: unknown) => {
      if (controller.signal.aborted) return;
      setDetailLoading(false);
      if (failure instanceof ApiError && failure.status === 401) { setDetailError("Your login session has expired."); onExpired(); return; }
      setDetailError(failure instanceof ApiError && failure.status === 404 ? "Session not found in this dataset." : "Could not load session details.");
    });
    return () => controller.abort();
  }, [datasetId, selected, detailRetry, onExpired]);

  function changePage(next: number) { setSelected(undefined); setData(undefined); setLoading(true); setPage(next); }
  function selectSession(key: string) { if (key !== selected) { setDetail(undefined); setDetailError(""); setDetailLoading(true); setSelected(key); } }

  const selectedDetails = selected !== undefined && (
    <div>
      <p><button type="button" onClick={() => setSelected(undefined)}>Close session details</button></p>
      {detailLoading && <p role="status">Loading session details…</p>}
      {detailError && <div className="alert" role="alert">
        <p>{detailError}</p>
        <button type="button" onClick={() => setDetailRetry((n) => n + 1)}>Retry details</button>
      </div>}
      {!detailLoading && !detailError && detail && (
        <>
          <SessionAssessment key={detail.session_key} datasetId={datasetId} sessionKey={detail.session_key} onExpired={onExpired} />
          <SessionTimeline datasetId={datasetId} eventQuery={initialQuery} detail={detail} />
        </>
      )}
    </div>
  );

  return (
    <section aria-labelledby="sessions-heading">
      <h2 id="sessions-heading">Sessions — {datasetName ?? datasetId}</h2>
      <p className="muted">Session counts cover the entire selected dataset. Event filters do not restrict session aggregation.</p>
      {requestedSession && selectedDetails}
      <label className="session-order">Session order{" "}<select value={order} onChange={(e) => { setSelected(undefined); setData(undefined); setLoading(true); setPage(1); setOrder(e.target.value as EventOrder); }}>
        <option value="desc">Newest first</option><option value="asc">Oldest first</option>
      </select></label>
      {loading && <p role="status">Loading sessions…</p>}
      {error && <div className="alert" role="alert"><p>{error}</p><button type="button" onClick={() => setRetry((n) => n + 1)}>Retry</button></div>}
      {!loading && !error && data && <>
        <div className="pagination-bar">
          <p aria-live="polite">Total sessions: {data.total} · Page {data.page} of {Math.max(1, data.total_pages)}</p>
          <nav className="pagination-controls" aria-label="Sessions pagination">
            <button type="button" disabled={data.page <= 1} onClick={() => changePage(data.page - 1)}>Previous</button>
            <button type="button" disabled={data.page >= data.total_pages} onClick={() => changePage(data.page + 1)}>Next</button>
          </nav>
        </div>
        {data.items.length === 0 ? <p className="empty-state">{data.total === 0 ? "No sessions in this dataset." : "No sessions on this page."}</p> : <div className="table-wrap"><table>
          <thead><tr><th>Session</th><th>Source IP</th><th>Started (UTC)</th><th>Ended (UTC)</th><th>Events</th><th>Failed logins</th><th>Simulated successes</th></tr></thead>
          <tbody>{data.items.map((item) => <tr key={item.session_key} className={selected === item.session_key ? "selected-row" : undefined}>
            <td><button type="button" aria-pressed={selected === item.session_key} onClick={() => selectSession(item.session_key)}>{item.session_key}</button></td>
            <td>{item.source_ip ?? "—"}</td><td>{formatUtcTimestamp(item.started_at)}</td><td>{formatUtcTimestamp(item.ended_at)}</td>
            <td>{item.event_count}</td><td>{item.failed_login_count}</td><td>{item.successful_login_count}</td>
          </tr>)}</tbody>
        </table></div>}
      </>}
      {!requestedSession && selectedDetails}
    </section>
  );
}
