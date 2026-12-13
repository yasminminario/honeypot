import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, test, vi } from "vitest";
import { ApiError } from "../api/client";
import { getSessions, getSessionDetail, sessionEventHref, Sessions, SessionTimeline, type SessionDetail } from "./Sessions";

const summary = { dataset_id: "ds-1", session_key: "batch/a", started_at: "2026-01-01T10:00:00Z", ended_at: "2026-01-01T10:01:00Z", source_ip: "192.0.2.1", event_count: 2, failed_login_count: 1, successful_login_count: 1 };
const detail: SessionDetail = { ...summary, events: [
  { id: "event-1", dataset_id: "ds-1", session_key: "batch/a", occurred_at: summary.started_at, event_type: "cowrie.login.failed", source_ip: summary.source_ip, username: "operator", simulated_success: false },
  { id: "event-2", dataset_id: "ds-1", session_key: "batch/a", occurred_at: summary.ended_at, event_type: "cowrie.login.success", source_ip: summary.source_ip, username: "operator", simulated_success: true },
] };
afterEach(() => vi.restoreAllMocks());
describe("Sessions", () => {
  test("requests scoped session list with pagination and order", async () => {
    const payload = { items: [summary], page: 2, page_size: 25, total: 26, total_pages: 2 };
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(payload)));
    expect(await getSessions("ds-1", 2, "asc")).toEqual(payload);
    expect(fetchMock).toHaveBeenCalledWith("/api/v1/datasets/ds-1/sessions?page=2&page_size=25&order=asc", { signal: undefined });
  });
  test("requests chronological detail with encoded session key", async () => {
    const fetchMock = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(detail)));
    expect(await getSessionDetail("ds-1", "batch/a")).toEqual(detail);
    expect(fetchMock).toHaveBeenCalledWith("/api/v1/datasets/ds-1/sessions/batch%2Fa?order=asc", { signal: undefined });
  });
  test("rejects session data from another dataset", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify({ ...detail, dataset_id: "ds-2" })));
    await expect(getSessionDetail("ds-1", "batch/a")).rejects.toThrow("Unexpected dataset");
  });
  test("passes authentication failures to caller", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify({ detail: "Unauthorized" }), { status: 401 }));
    await expect(getSessions("ds-1")).rejects.toMatchObject({ status: 401 });
    expect(new ApiError(401).status).toBe(401);
  });
  test("preserves event filters but not session pagination in evidence links", () => {
    expect(sessionEventHref("ds-1", "event-1", "username=operator&simulated_success=false&page=2")).toBe("#/datasets/ds-1/events/event-1?username=operator&simulated_success=false");
  });
  test("renders initial loading state", () => {
    const html = renderToStaticMarkup(createElement(Sessions, { datasetId: "ds-1", onExpired: () => {} }));
    expect(html).toContain("Loading sessions");
    expect(html).toContain('role="status"');
  });
  test("renders chronological timeline with counts and evidence links", () => {
    const html = renderToStaticMarkup(createElement(SessionTimeline, { datasetId: "ds-1", detail }));
    expect(html).toContain("Failed logins");
    expect(html.indexOf("cowrie.login.failed")).toBeLessThan(html.indexOf("cowrie.login.success"));
    expect(html).toContain("#/datasets/ds-1/events/event-1");
    expect(html).toContain("Simulated success");
  });
});
