import type { Dataset } from "../api/client";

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
      <h2 id="datasets-heading">Datasets</h2>
      {datasets.length === 0 ? (
        <p className="empty-state">No datasets available.</p>
      ) : (
        <div className="table-wrap">
          <table>
            <thead>
              <tr>
                <th scope="col">Name</th>
                <th scope="col">Source</th>
                <th scope="col">Dataset ID</th>
                <th scope="col">Views</th>
              </tr>
            </thead>
            <tbody>
              {datasets.map((dataset) => {
                const encodedId = encodeURIComponent(dataset.id);
                return (
                  <tr key={dataset.id}>
                    <td>
                      <a href={`#/datasets/${encodedId}/overview`}>{dataset.name}</a>
                    </td>
                    <td>{dataset.source_type ?? "—"}</td>
                    <td>
                      <code>{dataset.id}</code>
                    </td>
                    <td>
                      <a href={`#/datasets/${encodedId}/overview`}>Overview</a>
                      {" · "}
                      <a href={`#/datasets/${encodedId}/events`}>Events</a>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}
