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
