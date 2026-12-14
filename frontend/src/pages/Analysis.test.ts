import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { navigationQuery, parseRoute } from "../App";
import { AnalysisView, analysisSessionHref } from "./Analysis";

test("opens evidence in the same dataset without copying the session key into other views", () => {
  const href = analysisSessionHref("dataset", "batch/a+1");
  expect(href).toBe("#/datasets/dataset/sessions?session=batch%2Fa%2B1");
  const route = parseRoute(href);
  expect(route).toEqual({ kind: "sessions", datasetId: "dataset", initialQuery: "session=batch%2Fa%2B1" });
  expect(navigationQuery(route)).toBe("");
  expect(parseRoute("#/datasets/dataset/analysis").kind).toBe("analysis");
});

test("shows insufficient data without presenting anomaly scores", () => {
  const html = renderToStaticMarkup(createElement(AnalysisView, {
    datasetId: "dataset",
    result: {
      status: "insufficient_data", model_version: "session-iforest-v1", available_sessions: 15,
      training_sessions: 0, scored_sessions: 0, analysis_time: null, training_cutoff: null,
      anomaly_count: 0, items: [], message: "At least 35 eligible sessions are required.",
    },
  }));
  expect(html).toContain("Insufficient data");
  expect(html).toContain("Eligible sessions: 15");
  expect(html).not.toContain("Unusual sessions");
});
