import { type FormEvent, useCallback, useEffect, useState } from "react";
import {
  ApiError,
  buildEventsQuery,
  type EventOrder,
  type EventPage,
  type EventQueryParams,
  formatUtcTimestamp,
  getDatasetEvent,
  getDatasetEvents,
  type LabEvent,
} from "../api/client";

export const PAGE_SIZE_OPTIONS = [10, 25, 50, 100] as const;

export type FilterDraft = {
  from: string;
  to: string;
  event_type: string;
  source_ip: string;
  username: string;
  simulated_success: "" | "true" | "false";
  order: EventOrder;
  page_size: number;
};

export const DEFAULT_FILTER_DRAFT: FilterDraft = {
  from: "",
  to: "",
  event_type: "",
  source_ip: "",
  username: "",
  simulated_success: "",
  order: "desc",
  page_size: 25,
};

export function outcome(value: boolean | null, sourceType?: string) {
  if (value === null) return "—";
  if (value) return sourceType === "external" ? "Successful" : "Simulated success";
  return "Failed";
}

export function OutcomeBadge({ value, sourceType }: { value: boolean | null; sourceType?: string }) {
  const tone = value === null ? "neutral" : value ? "success" : "failure";
  return <span className={`badge outcome-badge ${tone}`}>{value === null ? "No login outcome" : outcome(value, sourceType)}</span>;
}

function isValidIsoCalendarDate(ymd: string): boolean {
  const [y, m, d] = ymd.split("-").map(Number);
  const parsed = new Date(Date.UTC(y, m - 1, d));
  return (
    parsed.getUTCFullYear() === y &&
    parsed.getUTCMonth() === m - 1 &&
    parsed.getUTCDate() === d
  );
}

/** Normalize user timestamp text into a strict ISO 8601 UTC/timezone timestamp for the API. */
export function normalizeUtcFilterTimestamp(
  raw: string,
  boundary: "from" | "to",
): { value?: string; error?: string } {
  const trimmed = raw.trim();
  if (!trimmed) return { value: undefined };

  const label = boundary === "from" ? "From (UTC)" : "To (UTC)";

  if (/^\d{4}-\d{2}-\d{2}$/.test(trimmed)) {
    if (!isValidIsoCalendarDate(trimmed)) {
      return { error: `${label} is not a valid calendar date.` };
    }
    const suffix = boundary === "from" ? "T00:00:00Z" : "T23:59:59.999999Z";
    return { value: `${trimmed}${suffix}` };
  }

  let candidate = trimmed;
  if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(trimmed)) {
    candidate = `${trimmed}:00Z`;
  } else if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?$/.test(trimmed)) {
    candidate = `${trimmed}Z`;
  } else if (/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(\.\d+)?(Z|[+-]\d{2}:\d{2})$/i.test(trimmed)) {
    candidate = trimmed.endsWith("z") ? `${trimmed.slice(0, -1)}Z` : trimmed;
  } else {
    return {
      error: `${label} must be YYYY-MM-DD or ISO 8601 UTC (e.g. 2026-01-01T00:00:00Z).`,
    };
  }

  const datePart = candidate.slice(0, 10);
  if (!isValidIsoCalendarDate(datePart) || Number.isNaN(Date.parse(candidate))) {
    return { error: `${label} must be a valid UTC date/time.` };
  }
  return { value: candidate };
}

export function validateAndBuildQueryParams(
  draft: FilterDraft,
  page: number,
): { params?: EventQueryParams; error?: string } {
  const fromNorm = normalizeUtcFilterTimestamp(draft.from, "from");
  if (fromNorm.error) return { error: fromNorm.error };

  const toNorm = normalizeUtcFilterTimestamp(draft.to, "to");
  if (toNorm.error) return { error: toNorm.error };

  if (fromNorm.value && toNorm.value && Date.parse(fromNorm.value) > Date.parse(toNorm.value)) {
    return { error: "From (UTC) must be at or before To (UTC)." };
  }

  const sourceIp = draft.source_ip.trim();
  if (sourceIp && (sourceIp.includes("/") || sourceIp.includes("%"))) {
    return { error: "Source IP must be an exact IPv4 or IPv6 address without CIDR or scope ID." };
  }

  const eventType = draft.event_type.trim();
  const username = draft.username;
  const simulatedSuccess =
    draft.simulated_success === "true"
      ? true
      : draft.simulated_success === "false"
        ? false
        : undefined;

  return {
    params: {
      from: fromNorm.value,
      to: toNorm.value,
      event_type: eventType || undefined,
      source_ip: sourceIp || undefined,
      username: username || undefined,
      simulated_success: simulatedSuccess,
      order: draft.order,
      page: Math.max(1, Math.trunc(page)),
      page_size: Math.min(100, Math.max(1, Math.trunc(draft.page_size))),
    },
  };
}

export function parseInitialFilters(queryString: string): { draft: FilterDraft; page: number } {
  const search = new URLSearchParams(queryString);
  const rawOrder = search.get("order");
  const rawSuccess = search.get("simulated_success");
  const rawPage = Number(search.get("page"));
  const rawPageSize = Number(search.get("page_size"));

  return {
    draft: {
      from: search.get("from") ?? "",
      to: search.get("to") ?? "",
      event_type: search.get("event_type") ?? "",
      source_ip: search.get("source_ip") ?? "",
      username: search.get("username") ?? "",
      simulated_success:
        rawSuccess === "true" || rawSuccess === "false" ? rawSuccess : "",
      order: rawOrder === "asc" ? "asc" : "desc",
      page_size:
        Number.isInteger(rawPageSize) && rawPageSize >= 1 && rawPageSize <= 100
          ? rawPageSize
          : DEFAULT_FILTER_DRAFT.page_size,
    },
    page: Number.isInteger(rawPage) && rawPage >= 1 ? rawPage : 1,
  };
}

export function investigationFilterQuery(initialQuery: string): string {
  const outcome = new URLSearchParams(initialQuery).get("simulated_success");
  if (outcome && outcome !== "true" && outcome !== "false") {
    throw new Error("Invalid authentication outcome filter.");
  }
  const { draft } = parseInitialFilters(initialQuery);
  const { params, error } = validateAndBuildQueryParams(draft, 1);
  if (error || !params) throw new Error(error ?? "Invalid event filters.");
  const { from, to, event_type, source_ip, username, simulated_success } = params;
  return buildEventsQuery({ from, to, event_type, source_ip, username, simulated_success });
}

export function clampPage(targetPage: number, totalPages: number): number {
  if (totalPages <= 0) return 1;
  return Math.min(Math.max(1, Math.trunc(targetPage)), totalPages);
}

export function hasActiveFilters(draft: FilterDraft): boolean {
  return Boolean(
    draft.from.trim() ||
      draft.to.trim() ||
      draft.event_type.trim() ||
      draft.source_ip.trim() ||
      draft.username ||
      draft.simulated_success !== "",
  );
}

export type EventsViewProps = {
  datasetId: string;
  datasetName?: string;
  datasetSourceType?: string;
  draft: FilterDraft;
  appliedDraft: FilterDraft;
  pageData?: EventPage;
  currentPage: number;
  loading: boolean;
  error: string;
  canRetry?: boolean;
  onDraftChange: (next: FilterDraft) => void;
  onApply: (event: FormEvent<HTMLFormElement>) => void;
  onReset: () => void;
  onOrderChange: (order: EventOrder) => void;
  onPageSizeChange: (pageSize: number) => void;
  onPageChange: (page: number) => void;
  onRetry?: () => void;
};

export function EventsView({
  datasetId,
  datasetName,
  datasetSourceType,
  draft,
  appliedDraft,
  pageData,
  currentPage,
  loading,
  error,
  canRetry = false,
  onDraftChange,
  onApply,
  onReset,
  onOrderChange,
  onPageSizeChange,
  onPageChange,
  onRetry,
}: EventsViewProps) {
  const encodedId = encodeURIComponent(datasetId);
  const headingLabel = datasetName ? `Events — ${datasetName}` : "Dataset events";

  const items = pageData?.items ?? [];
  const total = pageData?.total ?? 0;
  const totalPages = pageData?.total_pages ?? 0;
  const effectivePage = pageData?.page ?? currentPage;
  const pageSize = pageData?.page_size ?? appliedDraft.page_size;
  const prevDisabled = loading || effectivePage <= 1;
  const nextDisabled = loading || totalPages === 0 || effectivePage >= totalPages;
  const startRow = total === 0 ? 0 : (effectivePage - 1) * pageSize + 1;
  const endRow = total === 0 ? 0 : Math.min(total, startRow + items.length - 1);
  const filtersApplied = hasActiveFilters(appliedDraft);
  const returnQuery = buildEventsQuery(validateAndBuildQueryParams(appliedDraft, currentPage).params);
  const detailQuery = returnQuery ? `?${returnQuery}` : "";
  const overviewHref = `#/datasets/${encodedId}/overview${detailQuery}`;

  return (
    <section aria-labelledby="events-heading">
      <div className="section-header">
        <div>
          <h2 id="events-heading">{headingLabel}</h2>
          <p className="muted">
            Inspect individual events and narrow the timeline using UTC filters.
          </p>
        </div>
        <a className="button-link" href={overviewHref}>
          Dataset overview
        </a>
      </div>

      <details className="filter-panel" open>
        <summary>Event filters {filtersApplied && <span className="badge">Applied</span>}</summary>
      <form className="filter-form" onSubmit={onApply} aria-label="Event filters">
        <fieldset>
          <legend className="visually-hidden">Filter events (UTC)</legend>
          <div className="filter-grid">
            <div className="field">
              <label htmlFor="filter-from">From (UTC)</label>
              <input
                id="filter-from"
                name="from"
                type="text"
                value={draft.from}
                placeholder="2026-01-01T00:00:00Z"
                onChange={(e) => onDraftChange({ ...draft, from: e.target.value })}
              />
            </div>

            <div className="field">
              <label htmlFor="filter-to">To (UTC)</label>
              <input
                id="filter-to"
                name="to"
                type="text"
                value={draft.to}
                placeholder="2026-01-01T23:59:59Z"
                onChange={(e) => onDraftChange({ ...draft, to: e.target.value })}
              />
            </div>

            <div className="field">
              <label htmlFor="filter-event-type">Event type</label>
              <input
                id="filter-event-type"
                name="event_type"
                type="text"
                list="cowrie-event-types"
                value={draft.event_type}
                placeholder="cowrie.login.failed"
                onChange={(e) => onDraftChange({ ...draft, event_type: e.target.value })}
              />
              <datalist id="cowrie-event-types">
                <option value="cowrie.login.failed" />
                <option value="cowrie.login.success" />
                <option value="cowrie.session.connect" />
                <option value="cowrie.session.closed" />
              </datalist>
            </div>

            <div className="field">
              <label htmlFor="filter-source-ip">Source IP</label>
              <input
                id="filter-source-ip"
                name="source_ip"
                type="text"
                value={draft.source_ip}
                placeholder="192.0.2.10"
                onChange={(e) => onDraftChange({ ...draft, source_ip: e.target.value })}
              />
            </div>

            <div className="field">
              <label htmlFor="filter-username">Username</label>
              <input
                id="filter-username"
                name="username"
                type="text"
                value={draft.username}
                placeholder="student"
                onChange={(e) => onDraftChange({ ...draft, username: e.target.value })}
              />
            </div>

            <div className="field">
              <label htmlFor="filter-outcome">Outcome</label>
              <select
                id="filter-outcome"
                name="simulated_success"
                value={draft.simulated_success}
                onChange={(e) =>
                  onDraftChange({
                    ...draft,
                    simulated_success: e.target.value as FilterDraft["simulated_success"],
                  })
                }
              >
                <option value="">All outcomes</option>
                <option value="false">Failed</option>
                <option value="true">{datasetSourceType === "external" ? "Successful" : "Simulated success"}</option>
              </select>
            </div>

            <div className="field">
              <label htmlFor="filter-order">Sort order</label>
              <select
                id="filter-order"
                name="order"
                value={draft.order}
                onChange={(e) => onOrderChange(e.target.value as EventOrder)}
              >
                <option value="desc">Newest first (UTC)</option>
                <option value="asc">Oldest first (UTC)</option>
              </select>
            </div>

            <div className="field">
              <label htmlFor="filter-page-size">Page size</label>
              <select
                id="filter-page-size"
                name="page_size"
                value={draft.page_size}
                onChange={(e) => onPageSizeChange(Number(e.target.value))}
              >
                {PAGE_SIZE_OPTIONS.map((size) => (
                  <option key={size} value={size}>
                    {size} per page
                  </option>
                ))}
              </select>
            </div>
          </div>

          <div className="filter-actions">
            <button type="submit" disabled={loading}>
              Apply filters
            </button>
            <button type="button" onClick={onReset} disabled={loading}>
              Reset
            </button>
          </div>
        </fieldset>
      </form>
      </details>

      {error && (
        <div className="alert" role="alert">
          <p>{error}</p>
          {canRetry && onRetry && (
            <button type="button" onClick={onRetry}>
              Retry
            </button>
          )}
        </div>
      )}

      {loading && <p role="status">Loading events…</p>}

      {!loading && !error && pageData && (
        <>
          <div className="pagination-bar">
            <p className="muted" aria-live="polite">
              {total === 0
                ? "0 matching events"
                : `Showing ${startRow}–${endRow} of ${total} events (Page ${effectivePage} of ${totalPages})`}
            </p>
            <nav className="pagination-controls" aria-label="Events pagination">
              <button
                type="button"
                disabled={prevDisabled}
                onClick={() => onPageChange(1)}
              >
                First
              </button>
              <button
                type="button"
                disabled={prevDisabled}
                onClick={() => onPageChange(clampPage(effectivePage - 1, totalPages))}
              >
                Previous
              </button>
              <button
                type="button"
                disabled={nextDisabled}
                onClick={() => onPageChange(clampPage(effectivePage + 1, totalPages))}
              >
                Next
              </button>
              <button
                type="button"
                disabled={nextDisabled}
                onClick={() => onPageChange(totalPages)}
              >
                Last
              </button>
            </nav>
          </div>

          {items.length === 0 ? (
            <div className="empty-state">
              <p>
                {filtersApplied
                  ? "No events match the active filters."
                  : "No events recorded in this dataset."}
              </p>
              {filtersApplied && (
                <button type="button" onClick={onReset}>
                  Reset filters
                </button>
              )}
            </div>
          ) : (
            <div className="table-wrap">
              <table>
                <thead>
                  <tr>
                    <th scope="col">Timestamp (UTC)</th>
                    <th scope="col">Type</th>
                    <th scope="col">Source IP</th>
                    <th scope="col">Username</th>
                    <th scope="col">Outcome</th>
                    <th scope="col">Details</th>
                  </tr>
                </thead>
                <tbody>
                  {items.map((event) => (
                    <tr key={event.id}>
                      <td>{formatUtcTimestamp(event.occurred_at)}</td>
                      <td>{event.event_type}</td>
                      <td>{event.source_ip ?? "—"}</td>
                      <td>{event.username ?? "—"}</td>
                      <td><OutcomeBadge value={event.simulated_success} sourceType={datasetSourceType} /></td>
                      <td>
                        <a
                          href={`#/datasets/${encodedId}/events/${encodeURIComponent(event.id)}${detailQuery}`}
                        >
                          Inspect
                        </a>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </>
      )}
    </section>
  );
}

export function Events({
  datasetId,
  datasetName,
  datasetSourceType,
  initialQuery = "",
  onExpired,
  onQueryChange,
}: {
  datasetId: string;
  datasetName?: string;
  datasetSourceType?: string;
  initialQuery?: string;
  onExpired: () => void;
  onQueryChange?: (datasetId: string, query: string) => void;
}) {
  const initial = parseInitialFilters(initialQuery);
  const [draft, setDraft] = useState<FilterDraft>(initial.draft);
  const [appliedDraft, setAppliedDraft] = useState<FilterDraft>(initial.draft);
  const [page, setPage] = useState<number>(initial.page);
  const [pageData, setPageData] = useState<EventPage>();
  const [loading, setLoading] = useState<boolean>(true);
  const [error, setError] = useState<string>("");
  const [canRetry, setCanRetry] = useState<boolean>(false);
  const [reloadCount, setReloadCount] = useState<number>(0);

  // Reset state whenever datasetId or initialQuery changes across navigation.
  useEffect(() => {
    const parsed = parseInitialFilters(initialQuery);
    // Our own URL updates reflect already-applied filters; keep unfinished draft edits.
    const incoming = validateAndBuildQueryParams(parsed.draft, parsed.page);
    const applied = validateAndBuildQueryParams(appliedDraft, page);
    if (incoming.params && applied.params &&
        buildEventsQuery(incoming.params) === buildEventsQuery(applied.params)) return;
    setDraft(parsed.draft);
    setAppliedDraft(parsed.draft);
    setPage(parsed.page);
    setError("");
    setCanRetry(false);
  }, [datasetId, initialQuery]);

  useEffect(() => {
    const validation = validateAndBuildQueryParams(appliedDraft, page);
    if (validation.error || !validation.params) {
      setLoading(false);
      setError(validation.error ?? "Invalid filter parameters.");
      setCanRetry(false);
      return;
    }

    const controller = new AbortController();
    setLoading(true);
    setError("");
    setCanRetry(false);

    getDatasetEvents(datasetId, validation.params, controller.signal)
      .then((result) => {
        if (!controller.signal.aborted) {
          setPageData(result);
          setLoading(false);
        }
      })
      .catch((failure) => {
        if (controller.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) {
          onExpired();
          return;
        }
        if (failure instanceof ApiError && failure.status === 404) {
          setError("Dataset not found.");
          setCanRetry(false);
        } else if (failure instanceof ApiError && (failure.status === 400 || failure.status === 422)) {
          setError(failure.detail ?? "Invalid filter parameters.");
          setCanRetry(false);
        } else {
          setError("Could not load events.");
          setCanRetry(true);
        }
        setLoading(false);
      });

    return () => controller.abort();
  }, [datasetId, appliedDraft, page, onExpired, reloadCount]);

  const handleApply = useCallback(
    (event: FormEvent<HTMLFormElement>) => {
      event.preventDefault();
      const validation = validateAndBuildQueryParams(draft, 1);
      if (validation.error) {
        setError(validation.error);
        setCanRetry(false);
        return;
      }
      setError("");
      setCanRetry(false);
      setAppliedDraft(draft);
      setPage(1);
      onQueryChange?.(datasetId, buildEventsQuery(validation.params));
    },
    [draft, datasetId, onQueryChange],
  );

  const handleReset = useCallback(() => {
    setDraft(DEFAULT_FILTER_DRAFT);
    setAppliedDraft(DEFAULT_FILTER_DRAFT);
    setPage(1);
    setError("");
    setCanRetry(false);
    onQueryChange?.(datasetId, buildEventsQuery(validateAndBuildQueryParams(DEFAULT_FILTER_DRAFT, 1).params));
  }, [datasetId, onQueryChange]);

  const handleOrderChange = useCallback(
    (order: EventOrder) => {
      const nextDraft = { ...draft, order };
      setDraft(nextDraft);
      const validation = validateAndBuildQueryParams({ ...appliedDraft, order }, 1);
      if (!validation.error) {
        setAppliedDraft((prev) => ({ ...prev, order }));
        setPage(1);
        onQueryChange?.(datasetId, buildEventsQuery(validation.params));
      }
    },
    [draft, appliedDraft, datasetId, onQueryChange],
  );

  const handlePageSizeChange = useCallback(
    (pageSize: number) => {
      const nextDraft = { ...draft, page_size: pageSize };
      setDraft(nextDraft);
      const validation = validateAndBuildQueryParams({ ...appliedDraft, page_size: pageSize }, 1);
      if (!validation.error) {
        setAppliedDraft((prev) => ({ ...prev, page_size: pageSize }));
        setPage(1);
        onQueryChange?.(datasetId, buildEventsQuery(validation.params));
      }
    },
    [draft, appliedDraft, datasetId, onQueryChange],
  );

  const handlePageChange = useCallback(
    (nextPage: number) => {
      const totalPages = pageData?.total_pages ?? 0;
      const clamped = totalPages > 0 ? clampPage(nextPage, totalPages) : Math.max(1, nextPage);
      setPage(clamped);
      onQueryChange?.(datasetId, buildEventsQuery(validateAndBuildQueryParams(appliedDraft, clamped).params));
    },
    [pageData?.total_pages, appliedDraft, datasetId, onQueryChange],
  );

  const handleRetry = useCallback(() => {
    setReloadCount((count) => count + 1);
  }, []);

  return (
    <EventsView
      datasetId={datasetId}
      datasetName={datasetName}
      datasetSourceType={datasetSourceType}
      draft={draft}
      appliedDraft={appliedDraft}
      pageData={pageData}
      currentPage={page}
      loading={loading}
      error={error}
      canRetry={canRetry}
      onDraftChange={setDraft}
      onApply={handleApply}
      onReset={handleReset}
      onOrderChange={handleOrderChange}
      onPageSizeChange={handlePageSizeChange}
      onPageChange={handlePageChange}
      onRetry={handleRetry}
    />
  );
}

export function EventDetailView({
  event,
  datasetId,
  datasetName,
  datasetSourceType,
  returnQuery,
}: {
  event: LabEvent;
  datasetId: string;
  datasetName?: string;
  datasetSourceType?: string;
  returnQuery?: string;
}) {
  const encodedId = encodeURIComponent(datasetId);
  const eventsHref = `#/datasets/${encodedId}/events${returnQuery ? `?${returnQuery}` : ""}`;
  return (
    <section aria-labelledby="event-detail-heading">
      <div className="section-header">
        <div>
          <h2 id="event-detail-heading">Event detail</h2>
          {datasetName && (
            <p className="muted">
              Dataset: {datasetName}
            </p>
          )}
        </div>
        <a className="button-link" href={eventsHref}>
          Back to events
        </a>
      </div>
      <dl className="detail-list panel">
        <dt>Session</dt>
        <dd>{event.session_key}</dd>
        <dt>Timestamp (UTC)</dt>
        <dd>{formatUtcTimestamp(event.occurred_at)}</dd>
        <dt>Event type</dt>
        <dd>{event.event_type}</dd>
        <dt>Source IP</dt>
        <dd>{event.source_ip ?? "—"}</dd>
        <dt>Username</dt>
        <dd>{event.username ?? "—"}</dd>
        <dt>Outcome</dt>
        <dd><OutcomeBadge value={event.simulated_success} sourceType={datasetSourceType} /></dd>
      </dl>
      <details className="dataset-details">
        <summary>Event identifiers</summary>
        <dl className="detail-list">
          <dt>Event ID</dt><dd><code>{event.id}</code></dd>
          <dt>Dataset ID</dt><dd><code>{event.dataset_id}</code></dd>
        </dl>
      </details>
    </section>
  );
}

export function EventDetail({
  datasetId,
  eventId,
  datasetName,
  datasetSourceType,
  returnQuery,
  onExpired,
}: {
  datasetId: string;
  eventId: string;
  datasetName?: string;
  datasetSourceType?: string;
  returnQuery?: string;
  onExpired: () => void;
}) {
  const [event, setEvent] = useState<LabEvent>();
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [canRetry, setCanRetry] = useState(false);
  const [reloadCount, setReloadCount] = useState(0);

  useEffect(() => {
    const controller = new AbortController();
    setLoading(true);
    setError("");
    setEvent(undefined);
    setCanRetry(false);

    getDatasetEvent(datasetId, eventId, controller.signal)
      .then((data) => {
        if (!controller.signal.aborted) {
          setEvent(data);
          setLoading(false);
        }
      })
      .catch((failure) => {
        if (controller.signal.aborted) return;
        if (failure instanceof ApiError && failure.status === 401) {
          onExpired();
          return;
        }
        if (failure instanceof ApiError && failure.status === 404) {
          setError("Event not found in this dataset.");
          setCanRetry(false);
        } else {
          setError("Could not load event details.");
          setCanRetry(true);
        }
        setLoading(false);
      });

    return () => controller.abort();
  }, [datasetId, eventId, onExpired, reloadCount]);

  if (loading) {
    return (
      <section aria-labelledby="event-detail-heading">
        <h2 id="event-detail-heading">Event detail</h2>
        <p role="status">Loading event details…</p>
      </section>
    );
  }

  if (error || !event) {
    return (
      <section aria-labelledby="event-detail-heading">
        <h2 id="event-detail-heading">Event detail</h2>
        <p>
          <a href={`#/datasets/${encodeURIComponent(datasetId)}/events${returnQuery ? `?${returnQuery}` : ""}`}>Back to events</a>
        </p>
        <div className="alert" role="alert">
          <p>{error || "Event not found."}</p>
          {canRetry && (
            <button type="button" onClick={() => setReloadCount((c) => c + 1)}>
              Retry
            </button>
          )}
        </div>
      </section>
    );
  }

  return <EventDetailView event={event} datasetId={datasetId} datasetName={datasetName} datasetSourceType={datasetSourceType} returnQuery={returnQuery} />;
}
