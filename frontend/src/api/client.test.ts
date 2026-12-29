import { afterEach, describe, expect, it, vi } from "vitest";

import { ApiError, fetchPdf, fetchStation } from "./client";

function mockResponse(status: number, body: unknown) {
  vi.stubGlobal(
    "fetch",
    vi.fn(() =>
      Promise.resolve({
        ok: status >= 200 && status < 300,
        status,
        json: () => Promise.resolve(body),
      } as Response),
    ),
  );
}

describe("client error parsing", () => {
  afterEach(() => vi.unstubAllGlobals());

  it("exposes the freshness of the selected snapshot and sets a fetch deadline", async () => {
    vi.stubGlobal("fetch", vi.fn(async () => ({
      ok: true, headers: new Headers({ "X-MeteoLens-Cache-Status": "stale" }),
      json: async () => ({ station: { id: "hydro:1" } }),
    })));
    expect((await fetchStation("hydro:1")).snapshotStatus).toBe("stale");
    expect(fetch).toHaveBeenCalledWith(
      expect.stringContaining("hydro%3A1"), expect.objectContaining({ signal: expect.anything() }),
    );
  });

  it("reads code/message from FastAPI detail.error", async () => {
    mockResponse(503, { detail: { error: { code: "cache_empty", message: "Brak cache" } } });
    await expect(fetchStation("synop:1")).rejects.toMatchObject({
      name: "ApiError",
      status: 503,
      code: "cache_empty",
      message: "Brak cache",
    });
  });

  it("falls back to top-level error and a default message", async () => {
    mockResponse(404, { error: { code: "not_found" } });
    const error = await fetchStation("synop:1").catch((err) => err);
    expect(error).toBeInstanceOf(ApiError);
    expect(error.code).toBe("not_found");
    expect(error.message).toContain("404");
  });
});

describe("PDF responses", () => {
  afterEach(() => vi.unstubAllGlobals());

  it.each(["text/html", "application/pdf"])("rejects HTML labelled as %s", async (type) => {
    vi.stubGlobal("fetch", vi.fn(async () => new Response("<html/>", {
      headers: { "Content-Type": type },
    })));
    await expect(fetchPdf({ kind: "freshness" }, new AbortController().signal))
      .rejects.toMatchObject({ status: 502 });
  });
});
