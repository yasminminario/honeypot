import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, test, vi } from "vitest";
import { findingFilters, findingEvidenceHref, getFindings, Findings, FindingsView, type FindingsResponse } from "./Findings";

const data: FindingsResponse = { dataset_id: "ds-1", total: 1, summary: { total: 1, by_rule: { "F-03": 1 }, by_severity: { high: 1 } }, items: [{ rule: "F-03", title: "Synthetic finding", severity: "high", dataset_id: "ds-1", grouping_field: "source_ip", grouping_value: "192.0.2.1", window_start: "2026-01-01T10:00:00Z", window_end: "2026-01-01T10:01:00Z", event_count: 4, failed_attempt_count: 3, simulated_success_count: 1, simulated_success_label: "Honeypot simulated login success", description: "Synthetic test data", evidence_event_ids: ["evt-1", "evt-2"] }] };
afterEach(() => vi.restoreAllMocks());
describe("Findings", () => {
  test("preserves supported filters and drops pagination and order", () => {
    expect(findingFilters("username=operator&simulated_success=false&page=3&page_size=10&order=asc")).toBe("username=operator&simulated_success=false");
  });
  test("preserves both outcome selections and rejects invalid outcomes", () => {
    expect(findingFilters("simulated_success=true&username=student")).toBe("username=student&simulated_success=true");
    expect(findingFilters("simulated_success=false&username=student")).toBe("username=student&simulated_success=false");
    expect(() => findingFilters("simulated_success=maybe")).toThrow("Invalid authentication outcome");
  });
  test("rejects reversed date ranges", () => {
    expect(() => findingFilters("from=2026-02-01&to=2026-01-01")).toThrow();
  });
  test("rejects invalid outcomes instead of broadening the finding query", () => {
    expect(() => findingFilters("simulated_success=maybe")).toThrow("Invalid authentication outcome filter");
  });
  test("requests the correct dataset and filtered findings", async () => {
    const mock = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify(data)));
    expect(await getFindings("ds-1", "username=operator&page=3")).toEqual(data);
    expect(mock).toHaveBeenCalledWith("/api/v1/datasets/ds-1/findings?username=operator", { signal: undefined });
  });
  test("rejects cross-dataset findings", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response(JSON.stringify({ ...data, items: [{ ...data.items[0], dataset_id: "ds-2" }] })));
    await expect(getFindings("ds-1")).rejects.toThrow("Unexpected dataset");
  });
  test("propagates expired login error", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("{}", { status: 401 }));
    await expect(getFindings("ds-1")).rejects.toMatchObject({ status: 401 });
  });
  test("evidence links encode identifiers and preserve filters", () => {
    expect(findingEvidenceHref("ds/1", "evt/2", "username=operator&page=3")).toBe("#/datasets/ds%2F1/events/evt%2F2?username=operator");
  });
  test("renders evidence, counts and simulated success label", () => {
    const html = renderToStaticMarkup(createElement(FindingsView, { datasetId: "ds-1", data }));
    expect(html).toContain("Synthetic finding"); expect(html).toContain("Honeypot simulated login success"); expect(html).toContain("#/datasets/ds-1/events/evt-2"); expect(html).toContain("Failed attempts");
  });
  test("links every session associated with a multi-session finding", () => {
    const html = renderToStaticMarkup(createElement(FindingsView, { datasetId: "ds-1", data: {
      ...data, items: [{ ...data.items[0], evidence_session_keys: ["first/session", "second session"] }],
    } }));
    expect(html).toContain("Sessions for AI assessment (2)");
    expect(html).toContain("#/datasets/ds-1/sessions?session=first%2Fsession");
    expect(html).toContain("#/datasets/ds-1/sessions?session=second+session");
  });
  test("shows the backend rule guide and evidence selection semantics", () => {
    const html = renderToStaticMarkup(createElement(FindingsView, {
      datasetId: "ds-1",
      data: {
        ...data,
        rules: [{
          id: "F-03", title: "Simulated success after repeated failures", severity: "high",
          description: "At least 3 failed attempts from the same IP within 10 minutes.",
        }],
        scope_description: "At least one evidence event matches all filters.",
        limitations: "Controlled honeypot indicators.",
      },
    }));
    expect(html).toContain("How the detection rules work");
    expect(html).toContain("At least 3 failed attempts from the same IP within 10 minutes.");
    expect(html).toContain("At least one evidence event matches all filters.");
  });
  test("renders empty and loading states", () => {
    const html = renderToStaticMarkup(createElement(FindingsView, { datasetId: "ds-1", data: { ...data, total: 0, items: [], summary: { total: 0, by_rule: {}, by_severity: {} } } }));
    expect(html).toContain("No security findings");
    expect(renderToStaticMarkup(createElement(Findings, { datasetId: "ds-1", onExpired: () => {} }))).toContain("Loading findings");
  });
});
