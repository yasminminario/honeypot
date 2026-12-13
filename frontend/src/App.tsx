import { useCallback, useEffect, useState } from "react";
import { api, ApiError, type Dataset, getDatasets } from "./api/client";
import { Datasets } from "./pages/Datasets";
import { EventDetail, Events } from "./pages/Events";
import { Login } from "./pages/Login";
import { Overview } from "./pages/Overview";
import { Sessions } from "./pages/Sessions";
import { Findings } from "./pages/Findings";
import { Reports } from "./pages/Reports";

export type AppRoute =
  | { kind: "datasets" }
  | { kind: "overview"; datasetId: string; initialQuery?: string }
  | { kind: "sessions" | "findings" | "reports"; datasetId: string; initialQuery: string }
  | { kind: "events"; datasetId: string; initialQuery: string }
  | { kind: "event-detail"; datasetId: string; eventId: string; returnQuery: string }
  | { kind: "not-found" };

const RESERVED_SUBVIEWS = new Set(["overview", "events", "sessions", "findings", "reports"]);

function safeDecode(segment: string): string {
  try {
    return decodeURIComponent(segment);
  } catch {
    return segment;
  }
}

export function parseRoute(hash: string): AppRoute {
  const raw = hash.startsWith("#") ? hash.slice(1) : hash;
  const queryIndex = raw.indexOf("?");
  const rawPath = queryIndex >= 0 ? raw.slice(0, queryIndex) : raw;
  const query = queryIndex >= 0 ? raw.slice(queryIndex + 1) : "";
  const parts = rawPath.split("/").filter(Boolean).map(safeDecode);

  if (parts.length === 0 || (parts.length === 1 && parts[0] === "datasets")) {
    return { kind: "datasets" };
  }

  if (parts[0] === "datasets" && parts[1]) {
    const datasetId = parts[1];
    if (parts.length === 2 || (parts.length === 3 && parts[2] === "overview")) {
      return { kind: "overview", datasetId, ...(query ? { initialQuery: query } : {}) };
    }
    if (parts.length === 3 && parts[2] === "events") {
      return { kind: "events", datasetId, initialQuery: query };
    }
    if (parts.length === 3 && (parts[2] === "sessions" || parts[2] === "findings" || parts[2] === "reports")) {
      return { kind: parts[2], datasetId, initialQuery: query };
    }
    if (parts.length === 4 && parts[2] === "events" && parts[3]) {
      return { kind: "event-detail", datasetId, eventId: parts[3], returnQuery: query };
    }
    if (parts.length === 3 && parts[2] && !RESERVED_SUBVIEWS.has(parts[2])) {
      return { kind: "event-detail", datasetId, eventId: parts[2], returnQuery: query };
    }
  }

  return { kind: "not-found" };
}

export function datasetViewHref(datasetId: string, view: "overview" | "events" | "sessions" | "findings" | "reports", query = ""): string {
  return `#/datasets/${encodeURIComponent(datasetId)}/${view}${query ? `?${query}` : ""}`;
}

export function navigationQuery(route: AppRoute): string {
  return "initialQuery" in route ? route.initialQuery ?? "" : "returnQuery" in route ? route.returnQuery : "";
}

export default function App() {
  const [hash, setHash] = useState(() => location.hash || "#/datasets");
  const [signedIn, setSignedIn] = useState<boolean>();
  const [authError, setAuthError] = useState("");
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [datasetsLoading, setDatasetsLoading] = useState(false);
  const [datasetsError, setDatasetsError] = useState("");
  const [datasetsReloadCount, setDatasetsReloadCount] = useState(0);

  useEffect(() => {
    const updateHash = () => setHash(location.hash || "#/datasets");
    addEventListener("hashchange", updateHash);
    api("/auth/me")
      .then(() => setSignedIn(true))
      .catch((failure) => {
        if (!(failure instanceof ApiError) || failure.status !== 401) {
          setAuthError("Could not check the session.");
        }
        setSignedIn(false);
      });
    return () => removeEventListener("hashchange", updateHash);
  }, []);

  const handleExpired = useCallback(() => {
    setAuthError("Your login session has expired. Please sign in again.");
    setSignedIn(false);
    setDatasets([]);
  }, []);

  useEffect(() => {
    if (!signedIn) return;
    const controller = new AbortController();
    setDatasetsLoading(true);
    setDatasetsError("");

    getDatasets(controller.signal)
      .then((list) => {
        if (!controller.signal.aborted) {
          setDatasets(list);
          setDatasetsLoading(false);
        }
      })
      .catch((failure) => {
        if (controller.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) {
          handleExpired();
          return;
        }
        setDatasetsError("Could not load datasets.");
        setDatasetsLoading(false);
      });

    return () => controller.abort();
  }, [signedIn, datasetsReloadCount, handleExpired]);

  async function logout() {
    try {
      await api("/auth/logout", { method: "POST", body: "" });
      setAuthError("");
      setSignedIn(false);
      setDatasets([]);
    } catch {
      setAuthError("Could not log out.");
    }
  }

  const route = parseRoute(hash);
  const activeDatasetId = "datasetId" in route ? route.datasetId : undefined;
  const activeQuery = navigationQuery(route);
  const selectedDataset = activeDatasetId
    ? datasets.find((item) => item.id === activeDatasetId)
    : undefined;

  // Update the current history entry when filters are applied, not while typing.
  const updateEventQuery = useCallback((datasetId: string, query: string) => {
    const current = parseRoute(location.hash);
    if (current.kind !== "events" || current.datasetId !== datasetId) return;
    const next = datasetViewHref(datasetId, "events", query);
    if (next !== location.hash) {
      history.replaceState(history.state, "", next);
      setHash(next);
    }
  }, []);

  function switchDataset(nextDatasetId: string) {
    if (!nextDatasetId || nextDatasetId === activeDatasetId) return;
    // A different dataset gets fresh filters and no old evidence identifiers.
    const targetView = route.kind === "events" || route.kind === "sessions" || route.kind === "findings" || route.kind === "reports" ? route.kind : "overview";
    location.hash = datasetViewHref(nextDatasetId, targetView);
  }

  return (
    <main className="app-shell">
      <header className="topbar">
        <div className="brand-row">
          <h1>CyberBee</h1>
          {signedIn && activeDatasetId && (
            <div className="selected-dataset" aria-label="Selected dataset">
              <span className="dataset-pill">
                Dataset: <strong>{selectedDataset?.name ?? activeDatasetId}</strong>
              </span>
              {datasets.length > 0 && (
                <label className="dataset-switcher">
                  <span>Switch</span>
                  <select
                    aria-label="Switch dataset"
                    value={datasets.some((d) => d.id === activeDatasetId) ? activeDatasetId : ""}
                    onChange={(e) => switchDataset(e.target.value)}
                  >
                    {!datasets.some((d) => d.id === activeDatasetId) && (
                      <option value="" disabled>
                        {activeDatasetId}
                      </option>
                    )}
                    {datasets.map((dataset) => (
                      <option key={dataset.id} value={dataset.id}>
                        {dataset.name}
                      </option>
                    ))}
                  </select>
                </label>
              )}
            </div>
          )}
        </div>

        {signedIn && (
          <nav className="primary-nav" aria-label="Primary navigation">
            <a href="#/datasets" aria-current={route.kind === "datasets" ? "page" : undefined}>
              Datasets
            </a>
            {activeDatasetId && (
              <>
                <a
                  href={datasetViewHref(activeDatasetId, "overview", activeQuery)}
                  aria-current={route.kind === "overview" ? "page" : undefined}
                >
                  Overview
                </a>
                <a
                  href={datasetViewHref(activeDatasetId, "events", activeQuery)}
                  aria-current={
                    route.kind === "events" || route.kind === "event-detail" ? "page" : undefined
                  }
                >
                  Events
                </a>
                {(["sessions", "findings", "reports"] as const).map((view) => (
                  <a key={view} href={datasetViewHref(activeDatasetId, view, activeQuery)}
                    aria-current={route.kind === view ? "page" : undefined}>
                    {view[0].toUpperCase() + view.slice(1)}
                  </a>
                ))}
              </>
            )}
            <button type="button" onClick={logout}>
              Logout
            </button>
          </nav>
        )}
      </header>

      {authError && (
        <p className="alert" role="alert">
          {authError}
        </p>
      )}
      {signedIn === undefined && <p role="status">Loading…</p>}
      {signedIn === false && (
        <Login
          onLogin={() => {
            setAuthError("");
            location.hash = "/datasets";
            setSignedIn(true);
          }}
        />
      )}

      {signedIn && route.kind === "datasets" && (
        <Datasets
          datasets={datasets}
          loading={datasetsLoading}
          error={datasetsError}
          onRetry={() => setDatasetsReloadCount((c) => c + 1)}
        />
      )}

      {signedIn && route.kind === "overview" && (
        <Overview
          key={`overview:${route.datasetId}`}
          initialQuery={route.initialQuery}
          datasetId={route.datasetId}
          datasetName={selectedDataset?.name}
          onExpired={handleExpired}
        />
      )}

      {signedIn && route.kind === "events" && (
        <Events
          key={`events:${route.datasetId}`}
          datasetId={route.datasetId}
          datasetName={selectedDataset?.name}
          initialQuery={route.initialQuery}
          onQueryChange={updateEventQuery}
          onExpired={handleExpired}
        />
      )}

      {signedIn && route.kind === "event-detail" && (
        <EventDetail
          key={`detail:${route.datasetId}:${route.eventId}`}
          datasetId={route.datasetId}
          eventId={route.eventId}
          returnQuery={route.returnQuery}
          datasetName={selectedDataset?.name}
          onExpired={handleExpired}
        />
      )}

      {signedIn && route.kind === "sessions" && (
        <Sessions
          key={`sessions:${route.datasetId}`}
          datasetId={route.datasetId}
          datasetName={selectedDataset?.name}
          initialQuery={route.initialQuery}
          onExpired={handleExpired}
        />
      )}

      {signedIn && route.kind === "findings" && (
        <Findings
          key={`findings:${route.datasetId}`}
          datasetId={route.datasetId}
          datasetName={selectedDataset?.name}
          initialQuery={route.initialQuery}
          onExpired={handleExpired}
        />
      )}

      {signedIn && route.kind === "reports" && (
        <Reports
          key={`reports:${route.datasetId}`}
          datasetId={route.datasetId}
          datasetName={selectedDataset?.name}
          initialQuery={route.initialQuery}
          onExpired={handleExpired}
        />
      )}

      {signedIn && route.kind === "not-found" && (
        <section aria-labelledby="not-found-heading">
          <h2 id="not-found-heading">Page not found</h2>
          <p>
            The requested view does not exist. Return to <a href="#/datasets">Datasets</a>.
          </p>
        </section>
      )}
    </main>
  );
}
