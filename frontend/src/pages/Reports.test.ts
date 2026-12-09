import { createElement } from "react";
import { renderToStaticMarkup } from "react-dom/server";
import { afterEach, describe, expect, test, vi } from "vitest";
import { ApiError } from "../api/client";
import { fetchReport, reportError, reportFilename, reportFilters, reportUrl, Reports } from "./Reports";

afterEach(() => vi.restoreAllMocks());
describe("Reports", () => {
  test("keeps supported event filters and omits pagination and sorting", () => {
    expect(reportFilters("from=2026-01-01&to=2026-01-02&event_type=login&source_ip=192.0.2.1&username=operator&simulated_success=false&page=3&page_size=10&order=asc")).toBe("from=2026-01-01T00%3A00%3A00Z&to=2026-01-02T23%3A59%3A59.999999Z&event_type=login&source_ip=192.0.2.1&username=operator&simulated_success=false");
  });
  test("rejects invalid filters instead of exporting unfiltered data", () => {
    expect(() => reportFilters("from=2026-02-01&to=2026-01-01")).toThrow();
    expect(() => reportFilters("simulated_success=invalid")).toThrow();
  });
  test("encodes dataset identifiers and selects export format", () => {
    expect(reportUrl("ds/1", "pdf", "username=a%26b&page=3")).toBe("/api/v1/datasets/ds%2F1/export?username=a%26b&format=pdf");
    expect(reportFilename("ds/1", "pdf")).toBe("cyberbee-ds_1.pdf");
  });
  test("downloads a CSV using dataset scope and filters", async () => {
    const mock = vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("id\n1\n", { headers: { "content-type": "text/csv; charset=utf-8" } }));
    expect(await (await fetchReport("ds-1", "csv", "simulated_success=false")).text()).toBe("id\n1\n");
    expect(mock).toHaveBeenCalledWith("/api/v1/datasets/ds-1/export?simulated_success=false&format=csv", { signal: undefined, credentials: "same-origin", cache: "no-store" });
  });
  test("downloads a PDF as a blob without JSON conversion", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(new Response("%PDF-1.4", { headers: { "content-type": "application/pdf" } }));
    expect((await fetchReport("ds-1", "pdf")).type).toBe("application/pdf");
  });
  test("propagates expired login and HTTP failures", async () => {
    const mock = vi.spyOn(globalThis, "fetch");
    for (const status of [401, 404, 422, 500]) {
      mock.mockResolvedValueOnce(new Response("{}", { status }));
      await expect(fetchReport("ds-1", "csv")).rejects.toMatchObject({ status });
    }
    expect(reportError(new ApiError(401))).toContain("expired");
    expect(reportError(new ApiError(404))).toContain("Dataset not found");
    expect(reportError(new ApiError(422))).toContain("Invalid filters");
    expect(reportError(new ApiError(500))).toContain("retry");
  });
  test("rejects unexpected content and empty downloads", async () => {
    const mock = vi.spyOn(globalThis, "fetch");
    mock.mockResolvedValueOnce(new Response("<html>Login</html>", { headers: { "content-type": "text/html" } }));
    await expect(fetchReport("ds-1", "pdf")).rejects.toThrow("Unexpected report content type");
    mock.mockResolvedValueOnce(new Response("", { headers: { "content-type": "text/csv" } }));
    await expect(fetchReport("ds-1", "csv")).rejects.toThrow("empty");
  });
  test("renders formats and active filters, and disables invalid exports", () => {
    const props = { datasetId: "ds-1", datasetName: "Lab", onExpired: () => {} };
    const html = renderToStaticMarkup(createElement(Reports, { ...props, initialQuery: "username=operator" }));
    expect(html).toContain("Reports — Lab");
    expect(html).toContain("username: operator");
    expect(html).toContain('value="csv"');
    expect(html).toContain('value="pdf"');
    expect(html).toContain("Download report");
    const invalid = renderToStaticMarkup(createElement(Reports, { ...props, initialQuery: "from=invalid" }));
    expect(invalid).toContain("Invalid filters");
    expect(invalid).toContain("disabled");
  });
});
