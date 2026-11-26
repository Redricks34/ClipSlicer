import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import App from "../App";
import { api } from "../api/client";

describe("App navigation", () => {
  beforeEach(() => {
    vi.spyOn(api, "getHealth").mockResolvedValue({
      status: "ok",
      app_name: "AutoTTVideo",
      ffmpeg_available: true,
      ffprobe_available: false,
      whisper_available: false,
      queue_backend: "in_process",
      database_backend: "sqlite",
    });
    vi.spyOn(api, "listProjects").mockResolvedValue([]);
    vi.spyOn(api, "listBanners").mockResolvedValue([]);
    vi.spyOn(api, "listAccounts").mockResolvedValue([]);
    vi.spyOn(api, "listPublications").mockResolvedValue([]);
    vi.spyOn(api, "getSettings").mockResolvedValue({
      llm_provider: "none",
      llm_base_url: "",
      llm_model: "gpt-4o-mini",
      llm_api_key_set: false,
      whisper_model: "small",
      ytdlp_proxy: "",
      youtube_client_id: "",
      youtube_redirect_uri: "http://localhost:8000/api/v1/social/youtube/callback",
      youtube_client_secret_set: false,
      tiktok_client_key: "",
      tiktok_redirect_uri: "http://localhost:8000/api/v1/social/tiktok/callback",
      tiktok_client_secret_set: false,
    });
  });

  it("renders studio shell and switches between sections", async () => {
    render(<App />);

    await waitFor(() => {
      expect(screen.getByText(/AutoTTVideo/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Баннер-студия/i }));
    expect(screen.getByText(/Конструктор верхнего VPN-баннера/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Аккаунты и публикации/i }));
    expect(screen.getByText(/Подключённые аккаунты TikTok и YouTube/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Настройки/i }));
    expect(screen.getByText(/ИИ-провайдер для поиска моментов/i)).toBeInTheDocument();
  });
});
