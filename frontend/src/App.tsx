import { useCallback, useEffect, useState } from "react";
import { api, ApiError, type Dataset, getDatasets } from "./api/client";
import { Datasets } from "./pages/Datasets";
import { EventDetail, Events } from "./pages/Events";
import { Login } from "./pages/Login";
import { Overview } from "./pages/Overview";
import { Sessions } from "./pages/Sessions";
import { Findings } from "./pages/Findings";
import { Reports } from "./pages/Reports";
import { Analysis } from "./pages/Analysis";

export type AppRoute =
  | { kind: "datasets" }
  | { kind: "overview"; datasetId: string; initialQuery?: string }
  | { kind: "sessions" | "findings" | "reports" | "analysis"; datasetId: string; initialQuery: string }
  | { kind: "events"; datasetId: string; initialQuery: string }
  | { kind: "event-detail"; datasetId: string; eventId: string; returnQuery: string }
  | { kind: "not-found" };

const RESERVED_SUBVIEWS = new Set(["overview", "events", "sessions", "findings", "reports", "analysis"]);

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
    if (parts.length === 3 && (parts[2] === "sessions" || parts[2] === "findings" || parts[2] === "reports" || parts[2] === "analysis")) {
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

export function datasetViewHref(datasetId: string, view: "overview" | "events" | "sessions" | "findings" | "reports" | "analysis", query = ""): string {
  return `#/datasets/${encodeURIComponent(datasetId)}/${view}${query ? `?${query}` : ""}`;
}

export function navigationQuery(route: AppRoute): string {
  if (route.kind === "sessions") {
    const query = new URLSearchParams(route.initialQuery);
    if (query.has("session")) {
      query.delete("session");
      return query.toString();
    }
  }
  return "initialQuery" in route ? route.initialQuery ?? "" : "returnQuery" in route ? route.returnQuery : "";
}

export default function App() {
  const [hash, setHash] = useState(() => location.hash || "#/datasets");
  const [signedIn, setSignedIn] = useState<boolean>();
  const [operatorName, setOperatorName] = useState("");
  const [authError, setAuthError] = useState("");
  const [datasets, setDatasets] = useState<Dataset[]>([]);
  const [datasetsLoading, setDatasetsLoading] = useState(false);
  const [datasetsError, setDatasetsError] = useState("");
  const [datasetsReloadCount, setDatasetsReloadCount] = useState(0);

  useEffect(() => {
    const updateHash = () => setHash(location.hash || "#/datasets");
    addEventListener("hashchange", updateHash);
    api<{ username: string }>("/auth/me")
      .then(({ username }) => { setOperatorName(username); setSignedIn(true); })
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
      location.hash = "/datasets";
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
    const targetView = route.kind === "events" || route.kind === "sessions" || route.kind === "findings" || route.kind === "reports" || route.kind === "analysis" ? route.kind : "overview";
    location.hash = datasetViewHref(nextDatasetId, targetView);
  }

  const views = [
    ["overview", "Overview", "◫"],
    ["events", "Events", "≡"],
    ["sessions", "Sessions", "⇄"],
    ["findings", "Findings", "◇"],
    ["reports", "Reports", "⇩"],
  ] as const;
  const currentView = route.kind === "event-detail" ? "events" : route.kind;
  const currentLabel = route.kind === "event-detail"
    ? "Event detail"
    : route.kind === "analysis" ? "Dataset AI evaluation"
    : views.find(([id]) => id === currentView)?.[1];
  const datasetLabel = selectedDataset?.name ?? (datasetsLoading ? "Loading dataset…" : "Selected dataset");

  if (!signedIn) {
    return <main className="auth-shell">
      <div className="auth-intro">
        <Brand />
        <h1>SSH investigation workspace</h1>
        <p>Review authentication activity, trace findings to evidence, and export reports from the controlled CyberBee lab.</p>
      </div>
      <section className="auth-panel" aria-label="Operator sign-in">
        {authError && <p className="alert" role="alert">{authError}</p>}
        {signedIn === undefined
          ? <p role="status">Checking your session…</p>
          : <Login onLogin={(username) => {
              setOperatorName(username);
              setAuthError("");
              setSignedIn(true);
            }} />}
      </section>
    </main>;
  }

  return (
    <div className="app-shell">
      <a className="skip-link" href="#workspace-content" onClick={(event) => {
        event.preventDefault();
        document.getElementById("workspace-content")?.focus();
      }}>Skip to content</a>
      <aside className="sidebar" aria-label="Workspace">
        <a className="brand-link" href="#/datasets"><Brand /></a>
        <nav className="sidebar-nav" aria-label="Workspace navigation">
          <a href="#/datasets" aria-current={route.kind === "datasets" ? "page" : undefined}>
            <span className="nav-icon" aria-hidden="true">▦</span> Datasets
          </a>
        </nav>
        {activeDatasetId && <>
          <div className="dataset-context">
            <label htmlFor="active-dataset">Current dataset</label>
            <select id="active-dataset" aria-label="Switch dataset" value={selectedDataset?.id ?? ""}
              onChange={(event) => switchDataset(event.target.value)} disabled={datasets.length === 0}>
              {!selectedDataset && <option value="">{datasetLabel}</option>}
              {datasets.map((dataset) => <option key={dataset.id} value={dataset.id}>{dataset.name}</option>)}
            </select>
          </div>
          <nav className="sidebar-nav" aria-label="Dataset investigation">
            {views.map(([id, label, icon]) => (
              <a key={id} href={datasetViewHref(activeDatasetId, id, activeQuery)}
                aria-current={currentView === id ? "page" : undefined}>
                <span className="nav-icon" aria-hidden="true">{icon}</span>{label}
              </a>
            ))}
          </nav>
        </>}
        <div className="operator">
          <span className="operator-avatar" aria-hidden="true">{operatorName.slice(0, 1).toUpperCase() || "O"}</span>
          <span className="operator-name"><strong>{operatorName || "Operator"}</strong><small>Operator account</small></span>
          <button type="button" onClick={logout}>Logout</button>
        </div>
      </aside>

      <div className="workspace">
        <header className="workspace-top">
          <nav className="breadcrumbs" aria-label="Breadcrumb">
            {route.kind === "datasets" ? <span aria-current="page">Datasets</span> : <a href="#/datasets">Datasets</a>}
            {activeDatasetId && <>
              <span aria-hidden="true">/</span>
              {currentView === "overview" ? <span aria-current="page">{datasetLabel}</span> : <>
                <a href={datasetViewHref(activeDatasetId, "overview", activeQuery)}>{datasetLabel}</a>
                <span aria-hidden="true">/</span>
                {route.kind === "event-detail" && <>
                  <a href={datasetViewHref(activeDatasetId, "events", activeQuery)}>Events</a>
                  <span aria-hidden="true">/</span>
                </>}
                <span aria-current="page">{currentLabel}</span>
              </>}
            </>}
          </nav>
        </header>
        <main className="workspace-content" id="workspace-content" tabIndex={-1}>
          {authError && <p className="alert" role="alert">{authError}</p>}

          {route.kind === "datasets" && (
            <Datasets
              datasets={datasets}
              loading={datasetsLoading}
              error={datasetsError}
              onRetry={() => setDatasetsReloadCount((c) => c + 1)}
            />
          )}

          {route.kind === "overview" && (
            <Overview
              key={`overview:${route.datasetId}`}
              initialQuery={route.initialQuery}
              datasetId={route.datasetId}
              datasetName={selectedDataset?.name}
              datasetSourceType={selectedDataset?.source_type}
              onExpired={handleExpired}
            />
          )}

          {route.kind === "events" && (
            <Events
              key={`events:${route.datasetId}`}
              datasetId={route.datasetId}
              datasetName={selectedDataset?.name}
              datasetSourceType={selectedDataset?.source_type}
              initialQuery={route.initialQuery}
              onQueryChange={updateEventQuery}
              onExpired={handleExpired}
            />
          )}

          {route.kind === "event-detail" && (
            <EventDetail
              key={`detail:${route.datasetId}:${route.eventId}`}
              datasetId={route.datasetId}
              eventId={route.eventId}
              returnQuery={route.returnQuery}
              datasetName={selectedDataset?.name}
              datasetSourceType={selectedDataset?.source_type}
              onExpired={handleExpired}
            />
          )}

          {route.kind === "sessions" && (
            <Sessions
              key={`sessions:${route.datasetId}`}
              datasetId={route.datasetId}
              datasetName={selectedDataset?.name}
              initialQuery={route.initialQuery}
              onExpired={handleExpired}
            />
          )}

          {route.kind === "findings" && (
            <Findings
              key={`findings:${route.datasetId}`}
              datasetId={route.datasetId}
              datasetName={selectedDataset?.name}
              datasetSourceType={selectedDataset?.source_type}
              initialQuery={route.initialQuery}
              onExpired={handleExpired}
            />
          )}

          {route.kind === "reports" && (
            <Reports
              key={`reports:${route.datasetId}`}
              datasetId={route.datasetId}
              datasetName={selectedDataset?.name}
              initialQuery={route.initialQuery}
              onExpired={handleExpired}
            />
          )}

          {route.kind === "analysis" && (
            <Analysis key={route.datasetId} datasetId={route.datasetId} onExpired={handleExpired} />
          )}

          {route.kind === "not-found" && (
            <section aria-labelledby="not-found-heading">
              <h2 id="not-found-heading">Page not found</h2>
              <p>
                The requested view does not exist. Return to <a href="#/datasets">Datasets</a>.
              </p>
            </section>
          )}
        </main>
      </div>
    </div>
  );
}

function Brand() {
  return <span className="brand"><span className="brand-mark" aria-hidden="true" />CyberBee</span>;
}
