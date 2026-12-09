import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, test, vi } from "vitest";
import { parseRoute } from "../App";
import { ApiError, type DatasetSummary, getDatasetSummary } from "../api/client";
import { barPercent, OverviewView } from "./Overview";

afterEach(() => {
  vi.restoreAllMocks();
});

describe("Overview helpers and view", () => {
  test("computes bounded bar percentages safely", () => {
    expect(barPercent(0, 0)).toBe(0);
    expect(barPercent(5, 0)).toBe(0);
    expect(barPercent(3, 6)).toBe(50);
    expect(barPercent(9, 6)).toBe(100);
  });

  test("renders loading, error, and empty states", () => {
    const loadingHtml = renderToStaticMarkup(
      createElement(OverviewView, {
        datasetId: "ds-1",
        datasetName: "SSH Authentication Lab",
        loading: true,
        error: "",
      }),
    );
    expect(loadingHtml).toContain("Loading dataset overview");
    expect(loadingHtml).toContain('role="status"');

    const errorHtml = renderToStaticMarkup(
      createElement(OverviewView, {
        datasetId: "ds-1",
        loading: false,
        error: "Could not load dataset overview.",
        onRetry: () => {},
      }),
    );
    expect(errorHtml).toContain('role="alert"');
    expect(errorHtml).toContain("Could not load dataset overview.");
    expect(errorHtml).toContain("Retry");

    const emptySummary: DatasetSummary = {
      event_count: 0,
      session_count: 0,
      failed_login_count: 0,
      successful_login_count: 0,
      daily_activity: [],
      top_usernames: [],
      top_source_ips: [],
    };
    const emptyHtml = renderToStaticMarkup(
      createElement(OverviewView, {
        datasetId: "ds-empty",
        datasetName: "Empty Dataset",
        summary: emptySummary,
        loading: false,
        error: "",
      }),
    );
    expect(emptyHtml).toContain("No events recorded in this dataset yet.");
    expect(emptyHtml).toContain("No daily activity recorded.");
    expect(emptyHtml).toContain("No source IPs recorded.");
    expect(emptyHtml).toContain("No usernames recorded.");
  });

  test("renders summary counts, UTC daily activity, and dataset-scoped drill-down links", () => {
    const summary: DatasetSummary = {
      event_count: 120,
      session_count: 15,
      failed_login_count: 105,
      successful_login_count: 15,
      daily_activity: [
        { date: "2026-01-01", event_count: 80 },
        { date: "2026-01-02", event_count: 40 },
      ],
      top_usernames: [
        { username: "student", event_count: 40 },
        { username: "operator", event_count: 40 },
      ],
      top_source_ips: [
        { source_ip: "192.0.2.1", event_count: 24 },
        { source_ip: "2001:db8::10", event_count: 12 },
      ],
    };

    const html = renderToStaticMarkup(
      createElement(OverviewView, {
        datasetId: "00000000-0000-4000-8000-000000000001",
        datasetName: "SSH Authentication Lab",
        summary,
        loading: false,
        error: "",
      }),
    );

    expect(html).toContain("Overview — SSH Authentication Lab");
    expect(html).toContain("120");
    expect(html).toContain("15");
    expect(html).toContain("105");
    expect(html).toContain("2026-01-01 UTC");
    expect(html).toContain("2026-01-02 UTC");
    expect(html).toContain(
      "#/datasets/00000000-0000-4000-8000-000000000001/events?source_ip=192.0.2.1",
    );
    expect(html).toContain(
      "#/datasets/00000000-0000-4000-8000-000000000001/events?source_ip=2001%3Adb8%3A%3A10",
    );
    expect(html).toContain(
      "#/datasets/00000000-0000-4000-8000-000000000001/events?username=student",
    );
    expect(html).toContain(
      'href="#/datasets/00000000-0000-4000-8000-000000000001/events"',
    );
  });

  test("requests dataset summary endpoint and surfaces HTTP errors", async () => {
    const fetchMock = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => ({
        event_count: 5,
        session_count: 4,
        failed_login_count: 2,
        successful_login_count: 1,
        daily_activity: [],
        top_usernames: [],
        top_source_ips: [],
      }),
    });
    vi.stubGlobal("fetch", fetchMock);

    const data = await getDatasetSummary("ds-123");
    expect(data.event_count).toBe(5);
    expect(fetchMock).toHaveBeenCalledWith("/api/v1/datasets/ds-123/summary", { signal: undefined });

    fetchMock.mockResolvedValueOnce({
      ok: false,
      status: 404,
      json: async () => ({ detail: "Dataset not found" }),
    });
    await expect(getDatasetSummary("missing")).rejects.toMatchObject({
      status: 404,
      detail: "Dataset not found",
    } satisfies Partial<ApiError>);
  });

  test("parses dataset overview, events, detail, and fallback routes", () => {
    expect(parseRoute("")).toEqual({ kind: "datasets" });
    expect(parseRoute("#/datasets")).toEqual({ kind: "datasets" });
    expect(parseRoute("#/datasets/ds-1")).toEqual({ kind: "overview", datasetId: "ds-1" });
    expect(parseRoute("#/datasets/ds-1/overview")).toEqual({
      kind: "overview",
      datasetId: "ds-1",
    });
    expect(parseRoute("#/datasets/ds-1/events?source_ip=192.0.2.1")).toEqual({
      kind: "events",
      datasetId: "ds-1",
      initialQuery: "source_ip=192.0.2.1",
    });
    expect(parseRoute("#/datasets/ds-1/events/evt-9?username=student+&page=2")).toEqual({
      kind: "event-detail",
      datasetId: "ds-1",
      eventId: "evt-9",
      returnQuery: "username=student+&page=2",
    });
    expect(parseRoute("#/datasets/ds-1/evt-9")).toEqual({
      kind: "event-detail",
      datasetId: "ds-1",
      eventId: "evt-9",
      returnQuery: "",
    });
    expect(parseRoute("#/unknown")).toEqual({ kind: "not-found" });
  });
});
