import { useState } from "react";
import { api, ApiError, formatUtcTimestamp } from "../api/client";

type Assessment = {
  status: "ready" | "insufficient_data" | "no_authentication";
  source_type: string;
  training_cutoff: string;
  training_sessions: number;
  model_version: string;
  model_reused: boolean;
  assessment: {
    score: number;
    features: {
      failed_attempts: number;
      success_ratio: number;
      duration_seconds: number;
      attempts_per_minute: number;
    };
  } | null;
};

export function SessionAssessment({ datasetId, sessionKey, onExpired }: {
  datasetId: string; sessionKey: string; onExpired: () => void;
}) {
  const [result, setResult] = useState<Assessment>();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  async function assess(retrain: boolean) {
    setBusy(true);
    setError("");
    const query = new URLSearchParams({ session_key: sessionKey, retrain: String(retrain) });
    try {
      setResult(await api<Assessment>(`/datasets/${encodeURIComponent(datasetId)}/anomalies/session?${query}`, {
        method: "POST",
      }));
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) onExpired();
      else setError("Could not assess this session.");
    } finally {
      setBusy(false);
    }
  }

  const assessment = result?.assessment;
  return <section className="panel" aria-label="Session AI assessment">
    <button className="primary-action" type="button" disabled={busy} onClick={() => void assess(false)}>
      {busy ? "Assessing session…" : "Analyze with AI"}
    </button>{" "}
    {result && result.status !== "no_authentication" &&
      <button type="button" disabled={busy} onClick={() => void assess(true)}>Retrain and reassess</button>}
    {error && <p role="alert">{error}</p>}
    {result?.status === "no_authentication" && <p role="status">No authentication outcomes to assess in this session.</p>}
    {result?.status === "insufficient_data" && <p role="status">
      Insufficient historical data. Found {result.training_sessions} earlier eligible sessions. The model needs at least 30 sessions with varied behavior.
    </p>}
    {result && assessment && <>
      <p role="status"><strong>{assessment.score > 0 ? "Anomalous" : "Not anomalous"}</strong></p>
      <p>{result.source_type === "synthetic" ? "Synthetic demonstration" :
        result.source_type === "external" ? "External application assessment" : "Cowrie assessment"}</p>
      <dl className="detail-list">
        <dt>Model</dt><dd>Isolation Forest · {result.model_version}</dd>
        <dt>Anomaly score</dt><dd>{assessment.score.toPrecision(3)}</dd>
        <dt>Training cutoff (UTC)</dt><dd>{formatUtcTimestamp(result.training_cutoff)}</dd>
        <dt>Baseline</dt><dd>{result.training_sessions} sessions · {result.model_reused ? "Reused model" : "New fit"}</dd>
        <dt>Failed attempts</dt><dd>{assessment.features.failed_attempts}</dd>
        <dt>Success ratio</dt><dd>{(assessment.features.success_ratio * 100).toFixed(1)}%</dd>
        <dt>Authentication span</dt><dd>{assessment.features.duration_seconds.toFixed(2)} s</dd>
        <dt>Attempts per minute</dt><dd>{assessment.features.attempts_per_minute.toFixed(1)}</dd>
      </dl>
      <p className="muted">An anomaly indicates unusual behavior and requires investigation to confirm an attack.</p>
    </>}
  </section>;
}
