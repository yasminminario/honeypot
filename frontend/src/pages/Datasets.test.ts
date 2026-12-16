import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { expect, test } from "vitest";
import { Datasets } from "./Datasets";

test("lists only returned datasets and puts identifiers behind details", () => {
  const html = renderToStaticMarkup(createElement(Datasets, {
    datasets: [{ id: "capture/1", name: "Cowrie Captured Events", source_type: "cowrie", description: "Isolated SSH events." }],
  }));
  expect(html).toContain("Isolated Cowrie capture");
  expect(html).toContain("Isolated SSH events.");
  expect(html).toContain('href="#/datasets/capture%2F1/overview"');
  expect(html).toMatch(/<details[^>]*>.*<code>capture\/1<\/code>.*<\/details>/);
  expect(html).not.toContain("Synthetic Demo Data");
});

test("explains an empty dataset list without showing a fake dataset", () => {
  const html = renderToStaticMarkup(createElement(Datasets, { datasets: [] }));
  expect(html).toContain("No datasets available");
  expect(html).not.toContain("Open dataset:");
});

test("renders external integration badge and recent ingestion status", () => {
  const html = renderToStaticMarkup(createElement(Datasets, {
    datasets: [{
      id: "ext-1",
      name: "Web Portal Auth",
      source_type: "external",
      event_count: 14,
      last_ingested_at: "2026-12-14T10:15:00Z",
    }],
  }));
  expect(html).toContain("External app integration");
  expect(html).toContain("14 events");
  expect(html).toContain("2026-12-14 10:15:00 UTC");
});
