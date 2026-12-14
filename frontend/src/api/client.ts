export type Dataset = {
  id: string;
  name: string;
  source_type?: string;
  description?: string | null;
  created_at?: string;
  event_count?: number;
  last_ingested_at?: string | null;
};

export type LabEvent = {
  id: string;
  dataset_id: string;
  session_key: string;
  occurred_at: string;
  event_type: string;
  source_ip: string | null;
  username: string | null;
  simulated_success: boolean | null;
};

export type EventPage = {
  items: LabEvent[];
  page: number;
  page_size: number;
  total: number;
  total_pages: number;
};

export type EventOrder = "asc" | "desc";

export type EventFilters = {
  from?: string;
  to?: string;
  event_type?: string;
  source_ip?: string;
  username?: string;
  simulated_success?: boolean | null;
};

export type EventQueryParams = EventFilters & {
  page?: number;
  page_size?: number;
  order?: EventOrder;
};

export type ActivityDay = {
  date: string;
  event_count: number;
};

export type UsernameCount = {
  username: string;
  event_count: number;
};

export type SourceIPCount = {
  source_ip: string;
  event_count: number;
};

export type DatasetSummary = {
  event_count: number;
  session_count: number;
  failed_login_count: number;
  successful_login_count: number;
  daily_activity: ActivityDay[];
  top_usernames: UsernameCount[];
  top_source_ips: SourceIPCount[];
};

export class ApiError extends Error {
  constructor(public status: number, public detail?: string) {
    super(detail ? `Request failed (${status}): ${detail}` : `Request failed (${status}).`);
  }
}

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`/api/v1${path}`, init);
  if (!response.ok) {
    let detail: string | undefined;
    if (typeof response.json === "function") {
      const body = await response.json().catch(() => undefined);
      if (body && typeof body === "object" && "detail" in body && typeof body.detail === "string") {
        detail = body.detail;
      }
    }
    throw new ApiError(response.status, detail);
  }
  return response.status === 204 ? (undefined as T) : response.json();
}

function pad2(value: number): string {
  return String(value).padStart(2, "0");
}

/** Format an ISO 8601 timestamp strictly in UTC with an explicit UTC label. */
export function formatUtcTimestamp(iso: string): string {
  const ms = Date.parse(iso);
  if (Number.isNaN(ms)) return iso;
  const date = new Date(ms);
  return `${date.getUTCFullYear()}-${pad2(date.getUTCMonth() + 1)}-${pad2(date.getUTCDate())} ` +
    `${pad2(date.getUTCHours())}:${pad2(date.getUTCMinutes())}:${pad2(date.getUTCSeconds())} UTC`;
}

/** Format a YYYY-MM-DD or ISO timestamp as a UTC calendar date with UTC label. */
export function formatUtcDate(value: string): string {
  if (/^\d{4}-\d{2}-\d{2}$/.test(value)) return `${value} UTC`;
  const ms = Date.parse(value);
  if (Number.isNaN(ms)) return value;
  const date = new Date(ms);
  return `${date.getUTCFullYear()}-${pad2(date.getUTCMonth() + 1)}-${pad2(date.getUTCDate())} UTC`;
}

/** Build a URL query string matching the backend /datasets/{id}/events contract. */
export function buildEventsQuery(params: EventQueryParams = {}): string {
  const search = new URLSearchParams();
  const from = params.from?.trim();
  const to = params.to?.trim();
  const eventType = params.event_type?.trim();
  const sourceIp = params.source_ip?.trim();
  const username = params.username;

  if (from) search.set("from", from);
  if (to) search.set("to", to);
  if (eventType) search.set("event_type", eventType);
  if (sourceIp) search.set("source_ip", sourceIp);
  if (username) search.set("username", username);
  if (typeof params.simulated_success === "boolean") {
    search.set("simulated_success", String(params.simulated_success));
  }
  if (params.page !== undefined) search.set("page", String(params.page));
  if (params.page_size !== undefined) search.set("page_size", String(params.page_size));
  if (params.order !== undefined) search.set("order", params.order);

  return search.toString();
}

export function getDatasets(signal?: AbortSignal): Promise<Dataset[]> {
  return api<Dataset[]>("/datasets", { signal });
}

export function getDatasetSummary(datasetId: string, signal?: AbortSignal): Promise<DatasetSummary> {
  return api<DatasetSummary>(`/datasets/${encodeURIComponent(datasetId)}/summary`, { signal });
}

export function getDatasetEvents(
  datasetId: string,
  params: EventQueryParams = {},
  signal?: AbortSignal,
): Promise<EventPage> {
  const query = buildEventsQuery(params);
  const suffix = query ? `?${query}` : "";
  return api<EventPage>(`/datasets/${encodeURIComponent(datasetId)}/events${suffix}`, { signal });
}

export function getDatasetEvent(
  datasetId: string,
  eventId: string,
  signal?: AbortSignal,
): Promise<LabEvent> {
  return api<LabEvent>(
    `/datasets/${encodeURIComponent(datasetId)}/events/${encodeURIComponent(eventId)}`,
    { signal },
  );
}
