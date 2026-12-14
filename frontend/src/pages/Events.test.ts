import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, test, vi } from "vitest";
import {
  buildEventsQuery,
  type EventPage,
  formatUtcTimestamp,
  getDatasetEvents,
  type LabEvent,
} from "../api/client";
import {
  clampPage,
  DEFAULT_FILTER_DRAFT,
  EventDetailView,
  EventsView,
  hasActiveFilters,
  normalizeUtcFilterTimestamp,
  outcome,
  parseInitialFilters,
  validateAndBuildQueryParams,
} from "./Events";

afterEach(() => {
  vi.restoreAllMocks();
});

test("distinguishes simulated login outcomes from connection events", () => {
  expect(outcome(true)).toBe("Simulated success");
  expect(outcome(true, "external")).toBe("Successful");
  expect(outcome(false)).toBe("Failed");
  expect(outcome(false, "external")).toBe("Failed");
  expect(outcome(null)).toBe("—");
});

describe("UTC timestamp normalization and formatting", () => {
  test("formats ISO timestamps in UTC regardless of source offset", () => {
    expect(formatUtcTimestamp("2026-01-01T13:05:09+02:00")).toBe("2026-01-01 11:05:09 UTC");
    expect(formatUtcTimestamp("2026-01-01T00:00:00Z")).toBe("2026-01-01 00:00:00 UTC");
  });

  test("normalizes date-only, local-like, and full ISO UTC filter inputs", () => {
    expect(normalizeUtcFilterTimestamp("2026-01-01", "from")).toEqual({
      value: "2026-01-01T00:00:00Z",
    });
    expect(normalizeUtcFilterTimestamp("2026-01-01", "to")).toEqual({
      value: "2026-01-01T23:59:59.999999Z",
    });
    expect(normalizeUtcFilterTimestamp("2026-01-01T10:30", "from")).toEqual({
      value: "2026-01-01T10:30:00Z",
    });
    expect(normalizeUtcFilterTimestamp("2026-01-01T10:30:15Z", "to")).toEqual({
      value: "2026-01-01T10:30:15Z",
    });
    expect(normalizeUtcFilterTimestamp("2026-02-30", "from").error).toContain("valid calendar date");
    expect(normalizeUtcFilterTimestamp("not-a-date", "to").error).toContain("To (UTC)");
  });

  test("rejects reversed UTC ranges and invalid IP formats", () => {
    const reversed = validateAndBuildQueryParams(
      { ...DEFAULT_FILTER_DRAFT, from: "2026-01-02T00:00:00Z", to: "2026-01-01T00:00:00Z" },
      1,
    );
    expect(reversed.error).toContain("at or before");

    const cidr = validateAndBuildQueryParams(
      { ...DEFAULT_FILTER_DRAFT, source_ip: "192.0.2.0/24" },
      1,
    );
    expect(cidr.error).toContain("without CIDR");
  });
});

describe("Filter query construction and pagination boundaries", () => {
  test("builds API query string matching documented filter parameters", () => {
    const validated = validateAndBuildQueryParams(
      {
        from: "2026-01-01T10:00:00Z",
        to: "2026-01-01T12:00:00Z",
        event_type: "cowrie.login.failed",
        source_ip: "192.0.2.10",
        username: "student",
        simulated_success: "false",
        order: "asc",
        page_size: 50,
      },
      2,
    );
    expect(validated.error).toBeUndefined();
    expect(buildEventsQuery(validated.params)).toBe(
      "from=2026-01-01T10%3A00%3A00Z&to=2026-01-01T12%3A00%3A00Z&event_type=cowrie.login.failed&source_ip=192.0.2.10&username=student&simulated_success=false&page=2&page_size=50&order=asc",
    );
  });

  test("preserves whitespace in the exact username filter", () => {
    const initial = parseInitialFilters("username=+student+");
    const { params } = validateAndBuildQueryParams(initial.draft, initial.page);
    expect(new URLSearchParams(buildEventsQuery(params)).get("username")).toBe(" student ");
  });

  test("calls /api/v1/datasets/{id}/events with exact filters", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({ items: [], page: 1, page_size: 25, total: 0, total_pages: 0 }),
    });
    vi.stubGlobal("fetch", fetchMock);

    await getDatasetEvents("ds-42", {
      source_ip: "192.0.2.10",
      simulated_success: true,
      page: 1,
      page_size: 25,
      order: "desc",
    });

    expect(fetchMock).toHaveBeenCalledWith(
      "/api/v1/datasets/ds-42/events?source_ip=192.0.2.10&simulated_success=true&page=1&page_size=25&order=desc",
      { signal: undefined },
    );
  });

  test("clamps page boundaries and parses initial query parameters", () => {
    expect(clampPage(0, 5)).toBe(1);
    expect(clampPage(8, 5)).toBe(5);
    expect(clampPage(3, 0)).toBe(1);

    const parsed = parseInitialFilters("source_ip=192.0.2.1&simulated_success=false&order=asc&page=3&page_size=10");
    expect(parsed.page).toBe(3);
    expect(parsed.draft.source_ip).toBe("192.0.2.1");
    expect(parsed.draft.simulated_success).toBe("false");
    expect(parsed.draft.order).toBe("asc");
    expect(parsed.draft.page_size).toBe(10);
    expect(hasActiveFilters(parsed.draft)).toBe(true);
    expect(hasActiveFilters(DEFAULT_FILTER_DRAFT)).toBe(false);
  });
});

describe("EventsView and EventDetailView rendering", () => {
  const sampleEvent: LabEvent = {
    id: "evt-1",
    dataset_id: "ds-1",
    session_key: "synthetic-00",
    occurred_at: "2026-01-01T00:00:05Z",
    event_type: "cowrie.login.failed",
    source_ip: "192.0.2.1",
    username: "student",
    simulated_success: false,
  };

  test("renders events table with UTC timestamps, pagination boundaries, and detail links", () => {
    const pageData: EventPage = {
      items: [sampleEvent],
      page: 1,
      page_size: 25,
      total: 1,
      total_pages: 1,
    };

    const html = renderToStaticMarkup(
      createElement(EventsView, {
        datasetId: "ds-1",
        datasetName: "SSH Authentication Lab",
        draft: DEFAULT_FILTER_DRAFT,
        appliedDraft: { ...DEFAULT_FILTER_DRAFT, username: "student " },
        pageData,
        currentPage: 1,
        loading: false,
        error: "",
        onDraftChange: () => {},
        onApply: () => {},
        onReset: () => {},
        onOrderChange: () => {},
        onPageSizeChange: () => {},
        onPageChange: () => {},
      }),
    );

    expect(html).toContain("Events — SSH Authentication Lab");
    expect(html).toContain("2026-01-01 00:00:05 UTC");
    expect(html).toContain('href="#/datasets/ds-1/events/evt-1?username=student+&amp;page=1&amp;page_size=25&amp;order=desc"');
    expect(html).toContain("Showing 1–1 of 1 events (Page 1 of 1)");
    // On a single-page result, First, Previous, Next, and Last must all be disabled.
    const disabledButtons = html.match(/<button[^>]*disabled=""[^>]*>/g) ?? [];
    expect(disabledButtons.length).toBe(4);
  });

  test("renders filtered-empty state with Reset filters button", () => {
    const html = renderToStaticMarkup(
      createElement(EventsView, {
        datasetId: "ds-1",
        draft: { ...DEFAULT_FILTER_DRAFT, username: "unknown" },
        appliedDraft: { ...DEFAULT_FILTER_DRAFT, username: "unknown" },
        pageData: { items: [], page: 1, page_size: 25, total: 0, total_pages: 0 },
        currentPage: 1,
        loading: false,
        error: "",
        onDraftChange: () => {},
        onApply: () => {},
        onReset: () => {},
        onOrderChange: () => {},
        onPageSizeChange: () => {},
        onPageChange: () => {},
      }),
    );

    expect(html).toContain("No events match the active filters.");
    expect(html).toContain("Reset filters");
    expect(html).toContain("0 matching events");
  });

  test("renders EventDetailView with UTC timestamp and restores the filtered page", () => {
    const html = renderToStaticMarkup(
      createElement(EventDetailView, {
        event: sampleEvent,
        datasetId: "ds-1",
        datasetName: "SSH Authentication Lab",
        returnQuery: "username=student+&page=2&page_size=10&order=asc",
      }),
    );

    expect(html).toContain("2026-01-01 00:00:05 UTC");
    expect(html).toContain('href="#/datasets/ds-1/events?username=student+&amp;page=2&amp;page_size=10&amp;order=asc"');
    expect(html).toContain("synthetic-00");
    expect(html).toContain("Failed");
  });
});
