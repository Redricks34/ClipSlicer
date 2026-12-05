import { describe, expect, it, vi } from "vitest";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { ProjectWorkspace } from "../components/ProjectWorkspace";
import type { Clip, Project, SocialAccount } from "../types";

const sampleClip: Clip = {
  id: "clip-1",
  project_id: "proj-1",
  banner_id: null,
  title: "Смешной момент",
  description: "Исходное описание",
  hook_text: "Хук",
  reason: "Причина",
  viral_score: 90,
  block_index: 1,
  block_title: "Блок #1",
  part_index: 1,
  part_total: 2,
  start_time: 0,
  end_time: 30,
  crop_mode: "cinema_blur",
  subtitle_preset: "viral_yellow",
  subtitles_json: [],
  hashtags_json: ["#shorts", "#рек"],
  media_url: "/media/clips/clip-1.mp4",
  thumbnail_url: "/media/clips/clip-1.jpg",
  status: "ready",
  error_message: null,
  created_at: "2026-12-05T10:00:00Z",
  updated_at: "2026-12-05T10:00:00Z",
};

const sampleProject: Project = {
  id: "proj-1",
  title: "Тестовый проект",
  source_type: "url",
  source_url: "https://example.com/v",
  duration_sec: 120,
  width: 1920,
  height: 1080,
  crop_mode: "cinema_blur",
  subtitle_preset: "viral_yellow",
  language: "auto",
  slicing_mode: "blocks",
  block_duration_sec: 180,
  part_duration_sec: 30,
  max_clips: 4,
  min_clip_sec: 15,
  max_clip_sec: 60,
  banner_id: null,
  autopilot_enabled: false,
  autopilot_account_ids_json: [],
  autopilot_interval_hours: 3,
  status: "completed",
  progress_pct: 100,
  stage_message: "Готово",
  error_message: null,
  created_at: "2026-12-05T10:00:00Z",
  updated_at: "2026-12-05T10:00:00Z",
  clips: [sampleClip],
};

describe("ProjectWorkspace publish controls", () => {
  it("shows TikTok inbox draft label, copies caption+tags, and autosaves metadata before direct publish", async () => {
    const writeText = vi.fn().mockResolvedValue(undefined);
    Object.defineProperty(navigator, "clipboard", {
      value: { writeText },
      configurable: true,
    });

    const onUpdateClip = vi.fn().mockResolvedValue(sampleClip);
    const onPublishClip = vi.fn().mockResolvedValue(undefined);
    const onToggleTiktokMode = vi.fn().mockResolvedValue(undefined);

    const inboxAccount: SocialAccount = {
      id: "acc-tt",
      platform: "tiktok",
      account_name: "MyTikTok",
      external_id: "open-1",
      avatar_url: null,
      tiktok_publish_mode: "INBOX_DRAFT",
      expires_at: null,
      created_at: "2026-12-05T10:00:00Z",
    };

    const { rerender } = render(
      <ProjectWorkspace
        projects={[sampleProject]}
        banners={[]}
        accounts={[inboxAccount]}
        onRefreshProjects={vi.fn().mockResolvedValue(undefined)}
        onDeleteProject={vi.fn().mockResolvedValue(undefined)}
        onUpdateClip={onUpdateClip}
        onRerenderClip={vi.fn().mockResolvedValue(sampleClip)}
        onPublishClip={onPublishClip}
        onToggleTiktokMode={onToggleTiktokMode}
      />,
    );

    // Inbox draft mode clearly labeled on publish button + copy works
    expect(screen.getByRole("button", { name: /Отправить в черновик/i })).toBeInTheDocument();
    fireEvent.click(screen.getByRole("button", { name: /Скопировать описание и теги/i }));
    await waitFor(() => {
      expect(writeText).toHaveBeenCalledWith("Исходное описание\n\n#shorts #рек");
    });

    // Switch TikTok mode inline -> triggers callback
    const modeSelect = screen.getByLabelText(/Режим публикации TikTok/i);
    fireEvent.change(modeSelect, { target: { value: "DIRECT_POST" } });
    expect(onToggleTiktokMode).toHaveBeenCalledWith("acc-tt", "DIRECT_POST");

    // Re-render with DIRECT_POST active, edit description without clicking Save, pick SELF_ONLY, click Publish
    rerender(
      <ProjectWorkspace
        projects={[sampleProject]}
        banners={[]}
        accounts={[{ ...inboxAccount, tiktok_publish_mode: "DIRECT_POST" }]}
        onRefreshProjects={vi.fn().mockResolvedValue(undefined)}
        onDeleteProject={vi.fn().mockResolvedValue(undefined)}
        onUpdateClip={onUpdateClip}
        onRerenderClip={vi.fn().mockResolvedValue(sampleClip)}
        onPublishClip={onPublishClip}
        onToggleTiktokMode={onToggleTiktokMode}
      />,
    );

    const descArea = screen.getByDisplayValue("Исходное описание");
    fireEvent.change(descArea, { target: { value: "Новое описание перед публикацией" } });

    const privacySelect = screen.getByLabelText(/Видимость TikTok/i);
    fireEvent.change(privacySelect, { target: { value: "SELF_ONLY" } });

    fireEvent.click(screen.getByRole("button", { name: /Опубликовать сейчас/i }));

    await waitFor(() => {
      expect(onUpdateClip).toHaveBeenCalledWith("clip-1", {
        title: "Смешной момент",
        description: "Новое описание перед публикацией",
        hashtags_json: ["#shorts", "#рек"],
      });
      expect(onPublishClip).toHaveBeenCalledWith("clip-1", "acc-tt", true, {
        title: "Смешной момент",
        description: "Новое описание перед публикацией",
        tags: ["#shorts", "#рек"],
        privacy_status: "SELF_ONLY",
      });
    });
  });
});
