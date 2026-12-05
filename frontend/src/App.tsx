import { useCallback, useEffect, useState } from "react";
import { api } from "./api/client";
import { BannerStudio } from "./components/BannerStudio";
import { FileManager } from "./components/FileManager";
import { ProjectCreator } from "./components/ProjectCreator";
import { ProjectWorkspace } from "./components/ProjectWorkspace";
import { PublishQueue } from "./components/PublishQueue";
import { SettingsPanel } from "./components/SettingsPanel";
import { Sidebar, type NavTab } from "./components/Sidebar";
import { VideoFinderChat } from "./components/VideoFinderChat";
import type {
  AppSettings,
  Banner,
  BannerGeneratePayload,
  Clip,
  HealthStatus,
  Project,
  PublicationJob,
  SocialAccount,
} from "./types";

export default function App() {
  const [tab, setTab] = useState<NavTab>("projects");
  const [health, setHealth] = useState<HealthStatus | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [banners, setBanners] = useState<Banner[]>([]);
  const [accounts, setAccounts] = useState<SocialAccount[]>([]);
  const [publications, setPublications] = useState<PublicationJob[]>([]);
  const [settings, setSettings] = useState<AppSettings | null>(null);

  const [externalUrl, setExternalUrl] = useState<{ url: string; title?: string; nonce: number } | null>(null);
  const [preselectedClipIds, setPreselectedClipIds] = useState<string[]>([]);

  const loadAll = useCallback(async () => {
    const [h, p, b, a, pub, cfg] = await Promise.all([
      api.getHealth().catch(() => null),
      api.listProjects().catch(() => []),
      api.listBanners().catch(() => []),
      api.listAccounts().catch(() => []),
      api.listPublications().catch(() => []),
      api.getSettings().catch(() => null),
    ]);
    setHealth(h);
    setProjects(p);
    setBanners(b);
    setAccounts(a);
    setPublications(pub);
    setSettings(cfg);
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const refreshProjects = useCallback(async () => {
    const p = await api.listProjects();
    setProjects(p);
  }, []);

  useEffect(() => {
    if (tab !== "projects") return;
    const timer = window.setInterval(() => {
      void refreshProjects().catch(() => { });
    }, 4000);
    return () => window.clearInterval(timer);
  }, [tab, refreshProjects]);

  const handleChangeRenderDevice = async (device: "cpu" | "gpu") => {
    const updated = await api.updateSettings({ render_device: device });
    setSettings(updated);
    setHealth((prev) => (prev ? { ...prev, render_device: device } : prev));
  };

  const handleGenerateBanner = async (payload: BannerGeneratePayload) => {
    await api.generateBanner(payload);
    setBanners(await api.listBanners());
  };

  const handleUploadBanner = async (formData: FormData) => {
    await api.uploadBanner(formData);
    setBanners(await api.listBanners());
  };

  const handleDeleteBanner = async (id: string) => {
    await api.deleteBanner(id);
    setBanners(await api.listBanners());
  };

  const handleCreateProjectUrl = async (body: Parameters<typeof api.createProjectFromUrl>[0]) => {
    await api.createProjectFromUrl(body);
    await refreshProjects();
  };

  const handleQuickStartFromChat = async (url: string, title?: string) => {
    await api.createProjectFromUrl({
      title: (title || "").slice(0, 180),
      source_url: url,
      crop_mode: "cinema_blur",
      subtitle_preset: "viral_yellow",
      language: "auto",
      slicing_mode: "blocks",
      block_duration_sec: 180,
      part_duration_sec: 30,
      max_clips: 2,
      min_clip_sec: 15,
      max_clip_sec: 55,
      banner_id: banners[0]?.id || null,
      autopilot_enabled: false,
      autopilot_account_ids: [],
      autopilot_interval_hours: 3,
    });
    await refreshProjects();
  };

  const handleCreateProjectUpload = async (fd: FormData) => {
    await api.createProjectUpload(fd);
    await refreshProjects();
  };

  const handleUpdateClip = async (clipId: string, body: Partial<Clip>) => {
    return api.updateClip(clipId, body);
  };

  const handleRerenderClip = async (clipId: string) => {
    return api.rerenderClip(clipId);
  };

  const handlePublishClip = async (
    clipId: string,
    accountId: string,
    publishNow: boolean,
    options?: { title?: string; description?: string; tags?: string[]; privacy_status?: string },
  ) => {
    await api.createPublication({
      clip_id: clipId,
      account_id: accountId,
      publish_now: publishNow,
      title: options?.title,
      description: options?.description,
      tags: options?.tags,
      privacy_status: options?.privacy_status,
    });
    setPublications(await api.listPublications());
    await refreshProjects();
    setTab("publish");
  };

  const handleToggleTiktokMode = async (id: string, mode: "INBOX_DRAFT" | "DIRECT_POST") => {
    await api.updateAccountMode(id, mode);
    setAccounts(await api.listAccounts());
  };

  const handleConnectYoutube = async () => {
    const { auth_url } = await api.getYoutubeAuthUrl();
    window.open(auth_url, "_blank", "noopener,noreferrer");
  };

  const handleConnectTiktok = async () => {
    const { auth_url } = await api.getTiktokAuthUrl();
    window.open(auth_url, "_blank", "noopener,noreferrer");
  };

  const renderDevice: "cpu" | "gpu" = settings?.render_device || health?.render_device || "cpu";

  return (
    <div className="flex h-screen overflow-hidden bg-[#09090B] text-zinc-100">
      <Sidebar
        activeTab={tab}
        onSelectTab={setTab}
        health={health}
        renderDevice={renderDevice}
        onChangeRenderDevice={handleChangeRenderDevice}
      />
      <main className="flex-1 overflow-y-auto p-6 lg:p-8">
        {tab === "projects" && (
          <div className="space-y-6">
            <VideoFinderChat
              onSelectUrl={(url, title) => setExternalUrl({ url, title, nonce: Date.now() })}
              onQuickStartUrl={handleQuickStartFromChat}
            />
            <ProjectCreator
              banners={banners}
              accounts={accounts}
              externalUrl={externalUrl}
              onCreateFromUrl={handleCreateProjectUrl}
              onCreateUpload={handleCreateProjectUpload}
            />
            <ProjectWorkspace
              projects={projects}
              banners={banners}
              accounts={accounts}
              onRefreshProjects={refreshProjects}
              onRetryProject={async (id) => {
                await api.startProject(id);
                await refreshProjects();
              }}
              onDeleteProject={async (id) => {
                await api.deleteProject(id);
                await refreshProjects();
              }}
              onUpdateClip={handleUpdateClip}
              onRerenderClip={handleRerenderClip}
              onPublishClip={handlePublishClip}
              onToggleTiktokMode={handleToggleTiktokMode}
              onQueueBlock={(clipIds) => {
                setPreselectedClipIds(clipIds);
                setTab("publish");
              }}
            />
          </div>
        )}

        {tab === "banners" && (
          <BannerStudio
            banners={banners}
            onGenerate={handleGenerateBanner}
            onUpload={handleUploadBanner}
            onDelete={handleDeleteBanner}
          />
        )}

        {tab === "publish" && (
          <PublishQueue
            accounts={accounts}
            publications={publications}
            projects={projects}
            preselectedClipIds={preselectedClipIds}
            onConnectYoutube={handleConnectYoutube}
            onConnectTiktok={handleConnectTiktok}
            onToggleTiktokMode={handleToggleTiktokMode}
            onDeleteAccount={async (id) => {
              await api.deleteAccount(id);
              setAccounts(await api.listAccounts());
            }}
            onBatchSchedule={async ({
              clipIds,
              accountIds,
              intervalMinutes,
              blockGapMinutes,
              privacyStatus,
              startAt,
            }) => {
              await api.batchSchedule({
                clip_ids: clipIds,
                account_ids: accountIds,
                interval_minutes: intervalMinutes,
                block_gap_minutes: blockGapMinutes,
                privacy_status: privacyStatus,
                start_at: startAt ?? null,
              });
              setPublications(await api.listPublications());
            }}
            onReorderJobs={async (jobIds) => {
              await api.reorderPublications(jobIds);
              setPublications(await api.listPublications());
            }}
            onUpdateJob={async (jobId, patch) => {
              await api.updatePublication(jobId, patch);
              setPublications(await api.listPublications());
            }}
            onDeleteJob={async (jobId) => {
              await api.deletePublication(jobId);
              setPublications(await api.listPublications());
            }}
            onPublishNow={async (jobId) => {
              await api.publishNow(jobId);
              setPublications(await api.listPublications());
              await refreshProjects();
            }}
            onCancelJob={async (jobId) => {
              await api.cancelPublication(jobId);
              setPublications(await api.listPublications());
            }}
            onRetryJob={async (jobId) => {
              await api.retryPublication(jobId);
              setPublications(await api.listPublications());
            }}
          />
        )}

        {tab === "files" && <FileManager />}

        {tab === "settings" && (
          <SettingsPanel
            settings={settings}
            onSave={async (patch) => {
              const updated = await api.updateSettings(patch);
              setSettings(updated);
              setHealth((prev) => (prev ? { ...prev, render_device: updated.render_device } : prev));
            }}
          />
        )}
      </main>
    </div>
  );
}
