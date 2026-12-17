import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { SessionAssessment } from "./SessionAssessment";

test("keeps per-session AI investigation and explicit label controls available", () => {
  const html = renderToStaticMarkup(createElement(SessionAssessment, {
    datasetId: "dataset",
    sessionKey: "session-1",
    onExpired: () => undefined,
  }));
  expect(html).toContain("Analyze with AI");
  expect(html).toContain("Session training label");
  expect(html).toContain("Anomalous");
  expect(html).toContain("Not anomalous");
  expect(html).toContain("Unlabeled");
  expect(html).toContain("Predictions are never saved as labels");
});
