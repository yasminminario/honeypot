import { useEffect, useState } from "react";
import { api, ApiError, formatUtcTimestamp } from "../api/client";

type SessionPrediction = {
  session_key: string;
  started_at: string;
  ended_at: string;
  prediction: "anomalous" | "not_anomalous";
  features: {
    failed_attempts: number;
    success_ratio: number;
    duration_seconds: number;
    attempts_per_minute: number;
  };
};

type AnalysisResult = {
  status: "not_trained" | "training" | "insufficient_data" | "ready" | "error";
  model_version: string;
  available_sessions: number;
  training_sessions: number;
  training_anomalous_sessions: number;
  training_non_anomalous_sessions: number;
  scored_sessions: number;
  unlabeled_sessions: number;
  analysis_time: string | null;
  training_cutoff: string | null;
  anomaly_count: number;
  non_anomaly_count: number;
  items: SessionPrediction[];
  message: string | null;
};

export function analysisSessionHref(datasetId: string, sessionKey: string): string {
  return `#/datasets/${encodeURIComponent(datasetId)}/sessions?${new URLSearchParams({ session: sessionKey })}`;
}

const stateLabels: Record<AnalysisResult["status"], string> = {
  not_trained: "Awaiting analysis",
  training: "Training and scoring",
  insufficient_data: "Insufficient data",
  ready: "Analysis complete",
  error: "Analysis failed",
};

export function AnalysisView({ datasetId, result }: { datasetId: string; result: AnalysisResult }) {
  return <>
    <dl className="detail-list panel">
      <dt>Model</dt><dd>Random Forest · {result.model_version}</dd>
      <dt>Status</dt><dd><span className="badge" role="status">{stateLabels[result.status]}</span></dd>
      {result.analysis_time && <><dt>Snapshot (UTC)</dt><dd>{formatUtcTimestamp(result.analysis_time)}</dd></>}
      {result.status === "ready" && <>
        <dt>Labeled training sessions</dt>
        <dd>{result.training_sessions} ({result.training_anomalous_sessions} anomalous, {result.training_non_anomalous_sessions} not anomalous)</dd>
        <dt>Unlabeled sessions classified</dt><dd>{result.scored_sessions}</dd>
        <dt>Predicted anomalous</dt><dd>{result.anomaly_count}</dd>
        <dt>Predicted not anomalous</dt><dd>{result.non_anomaly_count}</dd>
      </>}
    </dl>
    {result.status === "not_trained" && <p className="empty-state">Run an analysis to train on labeled sessions and classify unlabeled sessions in this dataset.</p>}
    {result.status === "training" && <p role="status">Training and classifying sessions in the background…</p>}
    {result.status === "insufficient_data" && (
      <p className="empty-state">{result.message} Eligible sessions: {result.available_sessions}.</p>
    )}
    {result.status === "error" && <p className="alert" role="alert">{result.message}</p>}
    {result.status === "ready" && result.items.length === 0 && (
      <p className="empty-state">No unlabeled sessions were available for classification.</p>
    )}
    {result.items.length > 0 && <section aria-labelledby="anomalies-heading">
      <h3 id="anomalies-heading">Session classifications</h3>
      <p className="muted">A prediction is a triage signal, not confirmation of an attack. No probability is shown because this model is not calibrated.</p>
      {result.items.length < result.scored_sessions && <p>Showing {result.items.length} of {result.scored_sessions} classified sessions.</p>}
      <div className="table-wrap">
        <table>
          <thead><tr>
            <th scope="col">Started (UTC)</th><th scope="col">Classification</th><th scope="col">Failed attempts</th>
            <th scope="col">Success ratio</th><th scope="col">Auth span</th><th scope="col">Attempts/min</th>
            <th scope="col">Evidence</th>
          </tr></thead>
          <tbody>{result.items.map(item => <tr key={item.session_key}>
            <td>{formatUtcTimestamp(item.started_at)}</td>
            <td>{item.prediction === "anomalous" ? "Anomalous" : "Not anomalous"}</td>
            <td>{item.features.failed_attempts}</td><td>{(item.features.success_ratio * 100).toFixed(0)}%</td>
            <td>{item.features.duration_seconds.toFixed(1)} s</td><td>{item.features.attempts_per_minute.toFixed(1)}</td>
            <td><a href={analysisSessionHref(datasetId, item.session_key)}
              aria-label={`Open session ${item.session_key}`}>Open session</a></td>
          </tr>)}</tbody>
        </table>
      </div>
    </section>}
  </>;
}

export function Analysis({ datasetId, onExpired }: { datasetId: string; onExpired: () => void }) {
  const [result, setResult] = useState<AnalysisResult>();
  const [error, setError] = useState("");
  const [starting, setStarting] = useState(false);
  const [reload, setReload] = useState(0);
  const endpoint = `/datasets/${encodeURIComponent(datasetId)}/anomalies`;
  const training = result?.status === "training";

  useEffect(() => {
    const controller = new AbortController();
    let timer: ReturnType<typeof setTimeout> | undefined;
    async function refresh() {
      try {
        const next = await api<AnalysisResult>(endpoint, { signal: controller.signal });
        if (controller.signal.aborted) return;
        setResult(next);
        setError("");
        if (next.status === "training") timer = setTimeout(refresh, 1200);
      } catch (failure) {
        if (controller.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) onExpired();
        else setError("Could not load analysis status.");
      }
    }
    if (training) timer = setTimeout(refresh, 1200);
    else void refresh();
    return () => { controller.abort(); clearTimeout(timer); };
  }, [endpoint, onExpired, reload, training]);

  async function start() {
    setStarting(true);
    setError("");
    try {
      setResult(await api<AnalysisResult>(`${endpoint}/train`, { method: "POST", body: "" }));
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) onExpired();
      else if (failure instanceof ApiError && failure.status === 409) {
        setError("An analysis is already running. Wait for it to finish.");
      } else setError("Could not start analysis.");
    } finally {
      setStarting(false);
    }
  }

  return <section aria-labelledby="analysis-heading">
    <div className="section-header">
      <div>
        <h2 id="analysis-heading">AI Analysis</h2>
        <p className="muted">Train from labeled sessions and classify unlabeled authentication sessions in this dataset.</p>
      </div>
      <button className="primary-action" type="button" onClick={start} disabled={!result || starting || training}>
        {starting || training ? "Analyzing…" : "Run analysis"}
      </button>
    </div>
    <p>Labels on the seeded demo are synthetic examples, not independently verified attack ground truth. Review session evidence before drawing conclusions.</p>
    {!result && !error && <p role="status">Loading analysis status…</p>}
    {error && <div className="alert" role="alert"><p>{error}</p>
      <button type="button" onClick={() => setReload(value => value + 1)}>Refresh status</button>
    </div>}
    {result && <AnalysisView datasetId={datasetId} result={result} />}
  </section>;
}
