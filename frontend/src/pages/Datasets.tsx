import { formatUtcTimestamp, type Dataset } from "../api/client";

const sourceLabels: Readonly<Record<string, string>> = {
  synthetic: "Synthetic demo",
  cowrie: "Isolated Cowrie capture",
  external: "External app integration",
};

export type DatasetsProps = {
  datasets: Dataset[];
  loading?: boolean;
  error?: string;
  onRetry?: () => void;
};

export function Datasets({
  datasets,
  loading = false,
  error = "",
  onRetry,
}: DatasetsProps) {
  if (loading) {
    return (
      <section aria-labelledby="datasets-heading">
        <h2 id="datasets-heading">Datasets</h2>
        <p role="status">Loading datasets…</p>
      </section>
    );
  }

  if (error) {
    return (
      <section aria-labelledby="datasets-heading">
        <h2 id="datasets-heading">Datasets</h2>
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

  return (
    <section aria-labelledby="datasets-heading">
      <div className="page-intro">
        <h2 id="datasets-heading">Choose a dataset</h2>
        <p>Open a collection to explore its activity, investigate sessions, and export evidence.</p>
      </div>
      {datasets.length === 0 ? (
        <div className="empty-state">
          <h3>No datasets available</h3>
          <p>When the lab initializes its data sources, they will appear here.</p>
          {onRetry && <button type="button" onClick={onRetry}>Refresh datasets</button>}
        </div>
      ) : (
        <div className="dataset-grid">
          {datasets.map((dataset) => {
            const source = dataset.source_type;
            const description = dataset.description || (source === "synthetic"
              ? "Generated test events for exploring and validating CyberBee."
              : source === "cowrie"
                ? "SSH authentication activity collected in the isolated Cowrie lab."
                : source === "external"
                  ? "Authentication telemetry received from an authorized external application."
                  : "Open this dataset to inspect its recorded activity.");
            const icon = source === "cowrie" ? "⇄" : source === "external" ? "↗" : "▤";
            const ingestionSummary = dataset.event_count === undefined
              ? ""
              : dataset.last_ingested_at
                ? `${dataset.event_count} events · Last ingested ${formatUtcTimestamp(dataset.last_ingested_at)}`
                : `${dataset.event_count} events · Awaiting ingestion`;
            return <article className={`dataset-card ${source === "cowrie" || source === "external" ? "capture-card" : ""}`} key={dataset.id}>
              <div className="dataset-card-top">
                <span className="dataset-icon" aria-hidden="true">{icon}</span>
                {source && <span className="badge">{sourceLabels[source] ?? source}</span>}
              </div>
              <h3>{dataset.name}</h3>
              <p>{description}</p>
              {ingestionSummary && <p className="muted small">{ingestionSummary}</p>}
              <a className="button-link primary-action" aria-label={`Open dataset: ${dataset.name}`}
                href={`#/datasets/${encodeURIComponent(dataset.id)}/overview`}>
                Open dataset <span aria-hidden="true">→</span>
              </a>
              <details className="dataset-details">
                <summary>Dataset details</summary>
                <p>Dataset ID <code>{dataset.id}</code></p>
              </details>
            </article>;
          })}
        </div>
      )}
    </section>
  );
}
