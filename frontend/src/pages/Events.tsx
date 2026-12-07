import type { LabEvent } from "../api/client";

export function outcome(value: boolean | null) {
  if (value === null) return "—";
  return value ? "Simulated success" : "Failed";
}

export function Events({ events, path }: { events: LabEvent[]; path: string }) {
  return <>
    <h2>Recent events</h2>
    {events.length === 0 ? <p>No events.</p> : <table>
      <thead><tr><th>Timestamp (UTC)</th><th>Type</th><th>Source IP</th><th>Username</th><th>Outcome</th><th>Details</th></tr></thead>
      <tbody>{events.map(event => <tr key={event.id}>
        <td>{event.occurred_at}</td><td>{event.event_type}</td><td>{event.source_ip ?? "—"}</td>
        <td>{event.username ?? "—"}</td><td>{outcome(event.simulated_success)}</td>
        <td><a href={`#${path}/${event.id}`}>Inspect</a></td>
      </tr>)}</tbody>
    </table>}
  </>;
}

export function EventDetail({ event, path }: { event: LabEvent; path: string }) {
  return <>
    <h2>Event detail</h2>
    <p><a href={`#${path}`}>Back to events</a></p>
    <dl>
      <dt>Event ID</dt><dd>{event.id}</dd>
      <dt>Dataset ID</dt><dd>{event.dataset_id}</dd>
      <dt>Session</dt><dd>{event.session_key}</dd>
      <dt>Timestamp (UTC)</dt><dd>{event.occurred_at}</dd>
      <dt>Event type</dt><dd>{event.event_type}</dd>
      <dt>Source IP</dt><dd>{event.source_ip ?? "—"}</dd>
      <dt>Username</dt><dd>{event.username ?? "—"}</dd>
      <dt>Outcome</dt><dd>{outcome(event.simulated_success)}</dd>
    </dl>
  </>;
}
