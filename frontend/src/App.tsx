import { useEffect, useState } from "react";
import { api, ApiError, type Dataset, type LabEvent } from "./api/client";
import { Datasets } from "./pages/Datasets";
import { EventDetail, Events } from "./pages/Events";
import { Login } from "./pages/Login";

function DataPage({ path, onExpired }: { path: string; onExpired: () => void }) {
  const [, , dataset, event] = path.split("/");
  const datasetPath = `/datasets/${encodeURIComponent(dataset ?? "")}`;
  const eventsPath = `${datasetPath}/events`;
  const url = dataset ? (event ? `${eventsPath}/${encodeURIComponent(event)}` : eventsPath) : "/datasets";
  const [result, setResult] = useState<Dataset[] | LabEvent[] | LabEvent>();
  const [error, setError] = useState("");

  useEffect(() => {
    const controller = new AbortController();
    api<Dataset[] | LabEvent[] | LabEvent>(url, { signal: controller.signal }).then(data => {
      if (!controller.signal.aborted) setResult(data);
    }).catch(failure => {
      if (controller.signal.aborted) return;
      if (failure instanceof ApiError && failure.status === 401) onExpired();
      else setError("Could not load this page.");
    });
    return () => controller.abort();
  }, [url, onExpired]);

  if (error) return <p role="alert">{error}</p>;
  if (!result) return <p>Loading…</p>;
  if (event) return <EventDetail event={result as LabEvent} path={datasetPath} />;
  return dataset ? <Events events={result as LabEvent[]} path={datasetPath} />
    : <Datasets datasets={result as Dataset[]} />;
}

export default function App() {
  const [path, setPath] = useState(location.hash.slice(1) || "/datasets");
  const [signedIn, setSignedIn] = useState<boolean>();
  const [error, setError] = useState("");
  useEffect(() => {
    const updatePath = () => setPath(location.hash.slice(1) || "/datasets");
    addEventListener("hashchange", updatePath);
    api("/auth/me").then(() => setSignedIn(true)).catch(failure => {
      if (!(failure instanceof ApiError) || failure.status !== 401) setError("Could not check the session.");
      setSignedIn(false);
    });
    return () => removeEventListener("hashchange", updatePath);
  }, []);

  async function logout() {
    try {
      await api("/auth/logout", { method: "POST", body: "" });
      setError("");
      setSignedIn(false);
    } catch {
      setError("Could not log out.");
    }
  }

  return <main>
    <h1>CyberBee</h1>
    {error && <p role="alert">{error}</p>}
    {signedIn === undefined && <p>Loading…</p>}
    {signedIn === false && <Login onLogin={() => {
      setError("");
      location.hash = "/datasets";
      setSignedIn(true);
    }} />}
    {signedIn && <>
      <nav><a href="#/datasets">Datasets</a> <button onClick={logout}>Logout</button></nav>
      <DataPage key={path} path={path} onExpired={() => setSignedIn(false)} />
    </>}
  </main>;
}
