import { describe, expect, it, vi, beforeEach } from "vitest";
import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import App from "../App";
import { api } from "../api/client";

describe("App navigation & v2 studio features", () => {
  beforeEach(() => {
    vi.restoreAllMocks();
    vi.spyOn(api, "getHealth").mockResolvedValue({
      status: "ok",
      app_name: "AutoTTVideo",
      ffmpeg_available: true,
      ffprobe_available: false,
      gpu_encoder: "h264_nvenc",
      render_device: "cpu",
      whisper_available: false,
      queue_backend: "in_process",
      database_backend: "sqlite",
    });
    vi.spyOn(api, "listProjects").mockResolvedValue([]);
    vi.spyOn(api, "listBanners").mockResolvedValue([]);
    vi.spyOn(api, "listAccounts").mockResolvedValue([]);
    vi.spyOn(api, "listPublications").mockResolvedValue([]);
    vi.spyOn(api, "listFiles").mockResolvedValue({
      total_bytes: 0,
      free_disk_bytes: 50_000_000_000,
      uploads_bytes: 0,
      clips_bytes: 0,
      banners_bytes: 0,
      temp_bytes: 0,
      items: [],
    });
    vi.spyOn(api, "getSettings").mockResolvedValue({
      llm_provider: "none",
      llm_base_url: "",
      llm_model: "gpt-4o-mini",
      llm_api_key_set: false,
      whisper_model: "small",
      render_device: "cpu",
      auto_delete_published_clips: true,
      skip_series_intro: true,
      auto_generate_tags: true,
      auto_include_vpn_tag: true,
      default_base_tags: "#shorts,#рек,#fyp,#рекомендации",
      vpn_promo_tags: "#vpn,#впн,#обходблокировок",
      default_description_template: "",
      ytdlp_proxy: "",
      youtube_client_id: "",
      youtube_redirect_uri: "http://localhost:8000/api/v1/social/youtube/callback",
      youtube_client_secret_set: false,
      tiktok_client_key: "",
      tiktok_redirect_uri: "http://localhost:8000/api/v1/social/tiktok/callback",
      tiktok_client_secret_set: false,
    });
  });

  it("renders studio shell, switches all tabs, and toggles CPU/GPU render device", async () => {
    const updateSpy = vi.spyOn(api, "updateSettings").mockResolvedValue({
      llm_provider: "none",
      llm_base_url: "",
      llm_model: "gpt-4o-mini",
      llm_api_key_set: false,
      whisper_model: "small",
      render_device: "gpu",
      auto_delete_published_clips: true,
      skip_series_intro: true,
      auto_generate_tags: true,
      auto_include_vpn_tag: true,
      default_base_tags: "#shorts,#рек,#fyp,#рекомендации",
      vpn_promo_tags: "#vpn,#впн,#обходблокировок",
      default_description_template: "",
      ytdlp_proxy: "",
      youtube_client_id: "",
      youtube_redirect_uri: "http://localhost:8000/api/v1/social/youtube/callback",
      youtube_client_secret_set: false,
      tiktok_client_key: "",
      tiktok_redirect_uri: "http://localhost:8000/api/v1/social/tiktok/callback",
      tiktok_client_secret_set: false,
    });

    render(<App />);

    await waitFor(() => {
      expect(screen.getByText(/AutoTTVideo/i)).toBeInTheDocument();
    });

    expect(screen.getByText(/ИИ-подбор видео для скачивания/i)).toBeInTheDocument();
    expect(screen.getByText(/Блоки по 3 мин → 30с/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /^GPU$/i }));
    await waitFor(() => {
      expect(updateSpy).toHaveBeenCalledWith({ render_device: "gpu" });
    });

    fireEvent.click(screen.getByRole("button", { name: /Баннер-студия/i }));
    expect(screen.getByText(/Конструктор верхнего баннера/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Аккаунты и публикации/i }));
    expect(screen.getByText(/Подключённые аккаунты TikTok и YouTube/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /Файловый менеджер/i }));
    await waitFor(() => {
      expect(screen.getByText(/Файловый менеджер и память/i)).toBeInTheDocument();
    });

    fireEvent.click(screen.getByRole("button", { name: /Настройки/i }));
    expect(screen.getByText(/ИИ-провайдер для поиска моментов и рендер/i)).toBeInTheDocument();
  });
});
