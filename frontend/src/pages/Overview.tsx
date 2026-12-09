import { useCallback, useEffect, useState } from "react";
import {
  ApiError,
  type DatasetSummary,
  formatUtcDate,
  getDatasetSummary,
} from "../api/client";

/** Compute percentage width (0-100) for horizontal activity bars. */
export function barPercent(value: number, max: number): number {
  if (max <= 0 || value <= 0) return 0;
  return Math.min(100, Math.round((value / max) * 100));
}

export type OverviewViewProps = {
  datasetId: string;
  datasetName?: string;
  initialQuery?: string;
  summary?: DatasetSummary;
  loading: boolean;
  error: string;
  onRetry?: () => void;
};

export function OverviewView({
  datasetId,
  datasetName,
  initialQuery = "",
  summary,
  loading,
  error,
  onRetry,
}: OverviewViewProps) {
  const encodedId = encodeURIComponent(datasetId);
  const eventsHref = `#/datasets/${encodedId}/events`;
  function drillDown(field: "source_ip" | "username", value: string) {
    const query = new URLSearchParams(initialQuery);
    query.delete("page");
    query.set(field, value);
    return `${eventsHref}?${query}`;
  }
  const headingLabel = datasetName ? `Overview — ${datasetName}` : "Dataset overview";

  if (loading) {
    return (
      <section aria-labelledby="overview-heading">
        <h2 id="overview-heading">{headingLabel}</h2>
        <p role="status">Loading dataset overview…</p>
      </section>
    );
  }

  if (error) {
    return (
      <section aria-labelledby="overview-heading">
        <h2 id="overview-heading">{headingLabel}</h2>
        <div className="alert" role="alert">
          <p>{error}</p>
          {onRetry && (
            <button type="button" onClick={onRetry}>
              Retry
            </button>
          )}
        </div>
      </section>
    );
  }

  if (!summary) {
    return (
      <section aria-labelledby="overview-heading">
        <h2 id="overview-heading">{headingLabel}</h2>
        <p>No summary available.</p>
      </section>
    );
  }

  const maxDaily = Math.max(0, ...summary.daily_activity.map((item) => item.event_count));
  const maxIp = Math.max(0, ...summary.top_source_ips.map((item) => item.event_count));
  const maxUsername = Math.max(0, ...summary.top_usernames.map((item) => item.event_count));

  return (
    <section aria-labelledby="overview-heading">
      <div className="section-header">
        <div>
          <h2 id="overview-heading">{headingLabel}</h2>
          <p className="muted">
            Dataset ID: <code>{datasetId}</code> · All dates shown in UTC.
          </p>
        </div>
        <a className="button-link" href={`${eventsHref}${initialQuery ? `?${initialQuery}` : ""}`}>
          Browse events
        </a>
      </div>

      {summary.event_count === 0 && (
        <p className="empty-state" role="status">
          No events recorded in this dataset yet.
        </p>
      )}

      <div className="summary-cards" role="region" aria-label="Dataset summary counts">
        <article className="card">
          <h3>Total events</h3>
          <p className="metric">{summary.event_count}</p>
        </article>
        <article className="card">
          <h3>Unique sessions</h3>
          <p className="metric">{summary.session_count}</p>
        </article>
        <article className="card">
          <h3>Failed logins</h3>
          <p className="metric">{summary.failed_login_count}</p>
        </article>
        <article className="card">
          <h3>Simulated successes</h3>
          <p className="metric">{summary.successful_login_count}</p>
          <p className="muted small">Controlled honeypot emulation only</p>
        </article>
      </div>

      <div className="overview-grid">
        <section className="panel" aria-labelledby="daily-activity-heading">
          <h3 id="daily-activity-heading">Daily activity (UTC)</h3>
          {summary.daily_activity.length === 0 ? (
            <p className="empty-state">No daily activity recorded.</p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th scope="col">Date (UTC)</th>
                  <th scope="col">Events</th>
                  <th scope="col">Volume</th>
                </tr>
              </thead>
              <tbody>
                {summary.daily_activity.map((day) => {
                  const pct = barPercent(day.event_count, maxDaily);
                  return (
                    <tr key={day.date}>
                      <td>{formatUtcDate(day.date)}</td>
                      <td>{day.event_count}</td>
                      <td className="bar-cell">
                        <div className="bar-track" aria-hidden="true">
                          <div className="bar-fill" style={{ width: `${pct}%` }} />
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </section>

        <section className="panel" aria-labelledby="top-ips-heading">
          <h3 id="top-ips-heading">Most frequent source IPs</h3>
          {summary.top_source_ips.length === 0 ? (
            <p className="empty-state">No source IPs recorded.</p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th scope="col">Source IP</th>
                  <th scope="col">Events</th>
                  <th scope="col">Share</th>
                </tr>
              </thead>
              <tbody>
                {summary.top_source_ips.map((entry) => {
                  const pct = barPercent(entry.event_count, maxIp);
                  return (
                    <tr key={entry.source_ip}>
                      <td>
                        <a href={drillDown("source_ip", entry.source_ip)}>
                          {entry.source_ip}
                        </a>
                      </td>
                      <td>{entry.event_count}</td>
                      <td className="bar-cell">
                        <div className="bar-track" aria-hidden="true">
                          <div className="bar-fill" style={{ width: `${pct}%` }} />
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </section>

        <section className="panel" aria-labelledby="top-usernames-heading">
          <h3 id="top-usernames-heading">Top usernames</h3>
          {summary.top_usernames.length === 0 ? (
            <p className="empty-state">No usernames recorded.</p>
          ) : (
            <table>
              <thead>
                <tr>
                  <th scope="col">Username</th>
                  <th scope="col">Events</th>
                  <th scope="col">Share</th>
                </tr>
              </thead>
              <tbody>
                {summary.top_usernames.map((entry) => {
                  const pct = barPercent(entry.event_count, maxUsername);
                  return (
                    <tr key={entry.username}>
                      <td>
                        <a href={drillDown("username", entry.username)}>
                          {entry.username}
                        </a>
                      </td>
                      <td>{entry.event_count}</td>
                      <td className="bar-cell">
                        <div className="bar-track" aria-hidden="true">
                          <div className="bar-fill" style={{ width: `${pct}%` }} />
                        </div>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </section>
      </div>
    </section>
  );
}

export function Overview({
  datasetId,
  datasetName,
  initialQuery,
  onExpired,
}: {
  datasetId: string;
  datasetName?: string;
  initialQuery?: string;
  onExpired: () => void;
}) {
  const [summary, setSummary] = useState<DatasetSummary>();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [reloadCount, setReloadCount] = useState(0);

  const retry = useCallback(() => {
    setReloadCount((count) => count + 1);
  }, []);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError("");
    setSummary(undefined);

    getDatasetSummary(datasetId, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) {
          setSummary(data);
          setLoading(false);
        }
      })
      .catch((failure) => {
        if (controller.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) {
          onExpired();
          return;
        }
        if (failure instanceof ApiError && failure.status === 404) {
          setError("Dataset not found.");
        } else {
          setError("Could not load dataset overview.");
        }
        setLoading(false);
      });

    return () => controller.abort();
  }, [datasetId, onExpired, reloadCount]);

  return (
    <OverviewView
      datasetId={datasetId}
      datasetName={datasetName}
      initialQuery={initialQuery}
      summary={summary}
      loading={loading}
      error={error}
      onRetry={retry}
    />
  );
}
