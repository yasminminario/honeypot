import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { datasetViewHref, navigationQuery, parseRoute } from "./App";
import { buildEventsQuery } from "./api/client";
import { DEFAULT_FILTER_DRAFT, EventsView, validateAndBuildQueryParams } from "./pages/Events";
import { findingEvidenceHref, findingFilters } from "./pages/Findings";
import { reportUrl } from "./pages/Reports";

for (const view of ["sessions", "findings", "reports"] as const) {
  test(`routes ${view} within the selected dataset and retains the query`, () => {
    const href = datasetViewHref("ds/1", view, "username=a%26b&simulated_success=false");
    expect(parseRoute(href)).toEqual({ kind: view, datasetId: "ds/1", initialQuery: "username=a%26b&simulated_success=false" });
  });
}

test("applied event filters flow through overview, findings and report export", () => {
  const query = buildEventsQuery(validateAndBuildQueryParams({ ...DEFAULT_FILTER_DRAFT, username: "operator", simulated_success: "false" }, 2).params);
  const overview = parseRoute(datasetViewHref("ds-1", "overview", query));
  const findings = parseRoute(datasetViewHref("ds-1", "findings", navigationQuery(overview)));
  expect(findingFilters(navigationQuery(findings))).toBe("username=operator&simulated_success=false");
  expect(reportUrl("ds-1", "csv", navigationQuery(findings))).toBe("/api/v1/datasets/ds-1/export?username=operator&simulated_success=false&format=csv");
});

test("evidence links retain the correct dataset and filters on return", () => {
  const route = parseRoute(findingEvidenceHref("ds/1", "event/2", "username=student&page=2"));
  expect(route).toEqual({ kind: "event-detail", datasetId: "ds/1", eventId: "event/2", returnQuery: "username=student" });
  expect(datasetViewHref("ds/1", "reports", navigationQuery(route))).toBe("#/datasets/ds%2F1/reports?username=student");
});

test("fresh dataset navigation does not include previous dataset filters", () => {
  expect(datasetViewHref("other", "reports")).toBe("#/datasets/other/reports");
  expect(navigationQuery(parseRoute("#/datasets/other/reports"))).toBe("");
  expect(parseRoute("#/datasets/other/reports/extra")).toEqual({ kind: "not-found" });
});

test("Events overview link carries applied rather than unapplied draft filters", () => {
  const appliedDraft = { ...DEFAULT_FILTER_DRAFT, username: "operator" };
  const draft = { ...DEFAULT_FILTER_DRAFT, username: "not-applied" };
  const markup = renderToStaticMarkup(createElement(EventsView, {
    datasetId: "ds-1", draft, appliedDraft, currentPage: 1, loading: false, error: "",
    onDraftChange: () => {}, onApply: () => {}, onReset: () => {}, onOrderChange: () => {},
    onPageSizeChange: () => {}, onPageChange: () => {}, onRetry: () => {},
  }));
  expect(markup).toContain('href="#/datasets/ds-1/overview?username=operator&amp;page=1&amp;page_size=25&amp;order=desc"');
});
