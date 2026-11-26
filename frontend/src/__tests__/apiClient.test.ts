import { describe, expect, it, vi, beforeEach } from "vitest";
import { api } from "../api/client";

describe("api client", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it("fetches banners and projects from /api/v1", async () => {
    const mockFetch = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: async () => [{ id: "b1", name: "VPN Top" }],
    });
    vi.stubGlobal("fetch", mockFetch);

    const banners = await api.listBanners();
    expect(banners).toHaveLength(1);
    expect(mockFetch).toHaveBeenCalledWith("/api/v1/banners", expect.any(Object));
  });

  it("throws descriptive error on non-ok response", async () => {
    const mockFetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 422,
      text: async () => JSON.stringify({ detail: "Неверный формат" }),
    });
    vi.stubGlobal("fetch", mockFetch);

    await expect(api.listProjects()).rejects.toThrow("Неверный формат");
  });
});
