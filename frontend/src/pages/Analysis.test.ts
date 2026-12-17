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
      status: "insufficient_data", model_version: "session-rf-v1", available_sessions: 15,
      training_sessions: 0, training_anomalous_sessions: 0, training_non_anomalous_sessions: 0,
      scored_sessions: 0, unlabeled_sessions: 15, analysis_time: null, training_cutoff: null,
      anomaly_count: 0, non_anomaly_count: 0, items: [],
      message: "At least five labeled sessions per class are required.",
    },
  }));
  expect(html).toContain("Insufficient data");
  expect(html).toContain("Eligible sessions: 15");
  expect(html).not.toContain("Unusual sessions");
});

test("shows both supervised classes without treating predictions as attack confirmation", () => {
  const html = renderToStaticMarkup(createElement(AnalysisView, {
    datasetId: "dataset",
    result: {
      status: "ready", model_version: "session-rf-v1", available_sessions: 12,
      training_sessions: 10, training_anomalous_sessions: 5, training_non_anomalous_sessions: 5,
      scored_sessions: 2, unlabeled_sessions: 2, analysis_time: "2026-01-01T00:00:00Z",
      training_cutoff: null, anomaly_count: 1, non_anomaly_count: 1, message: null,
      items: [
        {
          session_key: "burst", started_at: "2026-01-01T00:00:00Z", ended_at: "2026-01-01T00:00:00.060Z",
          prediction: "anomalous",
          features: { failed_attempts: 66, success_ratio: 0, duration_seconds: 0.06, attempts_per_minute: 66000 },
        },
        {
          session_key: "routine", started_at: "2026-01-02T00:00:00Z", ended_at: "2026-01-02T00:00:10Z",
          prediction: "not_anomalous",
          features: { failed_attempts: 2, success_ratio: 0.5, duration_seconds: 10, attempts_per_minute: 12 },
        },
      ],
    },
  }));
  expect(html).toContain("Random Forest · session-rf-v1");
  expect(html).toContain("Anomalous");
  expect(html).toContain("Not anomalous");
  expect(html).toContain("66");
  expect(html).toContain("not confirmation of an attack");
  expect(html).not.toContain("Confidence");
  expect(html).not.toContain("Score");
});
