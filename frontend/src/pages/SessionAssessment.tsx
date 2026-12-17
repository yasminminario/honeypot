import { useEffect, useState } from "react";
import { api, ApiError, formatUtcTimestamp } from "../api/client";

type SessionLabel = "anomalous" | "not_anomalous" | "unlabeled";
type StoredLabel = {
  session_key: string;
  label: SessionLabel;
};

function isSessionLabel(value: string): value is SessionLabel {
  return value === "anomalous" || value === "not_anomalous" || value === "unlabeled";
}

type Assessment = {
  status: "ready" | "insufficient_data" | "no_authentication";
  source_type: string;
  training_cutoff: string;
  training_sessions: number;
  training_anomalous_sessions: number;
  training_non_anomalous_sessions: number;
  model_version: string;
  model_reused: boolean;
  label: SessionLabel;
  assessment: {
    prediction: Exclude<SessionLabel, "unlabeled">;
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
  const [label, setLabel] = useState<SessionLabel>("unlabeled");
  const [savingLabel, setSavingLabel] = useState(false);
  const [labelMessage, setLabelMessage] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    async function loadLabel() {
      try {
        const labels = await api<StoredLabel[]>(
          `/datasets/${encodeURIComponent(datasetId)}/anomalies/labels`,
          { signal: controller.signal },
        );
        if (!controller.signal.aborted) {
          setLabel(labels.find(item => item.session_key === sessionKey)?.label ?? "unlabeled");
        }
      } catch (failure) {
        if (controller.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) onExpired();
        else setError("Could not load this session's label.");
      }
    }
    void loadLabel();
    return () => controller.abort();
  }, [datasetId, onExpired, sessionKey]);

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

  async function saveLabel() {
    setSavingLabel(true);
    setError("");
    setLabelMessage("");
    try {
      const saved = await api<{ label: SessionLabel }>(
        `/datasets/${encodeURIComponent(datasetId)}/anomalies/labels`,
        {
          method: "PUT",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ session_key: sessionKey, label }),
        },
      );
      setLabel(saved.label);
      setResult(current => current ? { ...current, label: saved.label } : current);
      setLabelMessage("Label saved. Retrain or run dataset analysis to use the updated training data.");
    } catch (failure) {
      if (failure instanceof ApiError && failure.status === 401) onExpired();
      else setError("Could not save this session's label.");
    } finally {
      setSavingLabel(false);
    }
  }

  const assessment = result?.assessment;
  return <section className="panel" aria-label="Session AI assessment">
    <button className="primary-action" type="button" disabled={busy} onClick={() => void assess(false)}>
      {busy ? "Assessing session…" : "Analyze with AI"}
    </button>{" "}
    {result && result.status !== "no_authentication" &&
      <button type="button" disabled={busy} onClick={() => void assess(true)}>Retrain and reassess</button>}
    <div className="detail-list">
      <label htmlFor="session-label">Session training label</label>{" "}
      <select id="session-label" value={label} onChange={event => {
        const selected = event.currentTarget.value;
        if (isSessionLabel(selected)) setLabel(selected);
      }}>
        <option value="unlabeled">Unlabeled</option>
        <option value="anomalous">Anomalous</option>
        <option value="not_anomalous">Not anomalous</option>
      </select>{" "}
      <button type="button" disabled={savingLabel} onClick={() => void saveLabel()}>
        {savingLabel ? "Saving label…" : "Save label"}
      </button>
      <p className="muted">Only explicit labels are training data. Predictions are never saved as labels.</p>
    </div>
    {labelMessage && <p role="status">{labelMessage}</p>}
    {error && <p role="alert">{error}</p>}
    {result?.status === "no_authentication" && <p role="status">No authentication outcomes to assess in this session.</p>}
    {result?.status === "insufficient_data" && <p role="status">
      Insufficient labeled data. Found {result.training_anomalous_sessions} anomalous and
      {" "}{result.training_non_anomalous_sessions} not-anomalous labels; the model needs at least five in each class.
    </p>}
    {result && assessment && <>
      <p role="status"><strong>{assessment.prediction === "anomalous" ? "Anomalous" : "Not anomalous"}</strong></p>
      <p>{result.source_type === "synthetic" ? "Synthetic demonstration" :
        result.source_type === "external" ? "External application assessment" : "Cowrie assessment"}</p>
      <dl className="detail-list">
        <dt>Model</dt><dd>Random Forest · {result.model_version}</dd>
        <dt>Session label</dt><dd>{result.label === "anomalous" ? "Anomalous" : result.label === "not_anomalous" ? "Not anomalous" : "Unlabeled"}</dd>
        <dt>Training labels</dt>
        <dd>{result.training_sessions} ({result.training_anomalous_sessions} anomalous, {result.training_non_anomalous_sessions} not anomalous) · {result.model_reused ? "Reused model" : "New fit"}</dd>
        <dt>Training cutoff (UTC)</dt><dd>{formatUtcTimestamp(result.training_cutoff)}</dd>
        <dt>Failed attempts</dt><dd>{assessment.features.failed_attempts}</dd>
        <dt>Success ratio</dt><dd>{(assessment.features.success_ratio * 100).toFixed(1)}%</dd>
        <dt>Authentication span</dt><dd>{assessment.features.duration_seconds.toFixed(2)} s</dd>
        <dt>Attempts per minute</dt><dd>{assessment.features.attempts_per_minute.toFixed(1)}</dd>
      </dl>
      <p className="muted">A prediction is a triage signal, not confirmation of an attack. No probability is shown because this model is not calibrated.</p>
    </>}
  </section>;
}
