import { useCallback, useEffect, useState } from "react";
import { api } from "./api/client";
import { BannerStudio } from "./components/BannerStudio";
import { ProjectCreator } from "./components/ProjectCreator";
import { ProjectWorkspace } from "./components/ProjectWorkspace";
import { PublishQueue } from "./components/PublishQueue";
import { SettingsPanel } from "./components/SettingsPanel";
import { Sidebar, type NavTab } from "./components/Sidebar";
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
      void refreshProjects().catch(() => {});
    }, 4000);
    return () => window.clearInterval(timer);
  }, [tab, refreshProjects]);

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

  const handlePublishClip = async (clipId: string, accountId: string, publishNow: boolean) => {
    await api.createPublication({ clip_id: clipId, account_id: accountId, publish_now: publishNow });
    setPublications(await api.listPublications());
    setTab("publish");
  };

  const handleConnectYoutube = async () => {
    const { auth_url } = await api.getYoutubeAuthUrl();
    window.open(auth_url, "_blank", "noopener,noreferrer");
  };

  const handleConnectTiktok = async () => {
    const { auth_url } = await api.getTiktokAuthUrl();
    window.open(auth_url, "_blank", "noopener,noreferrer");
  };

  return (
    <div className="flex min-h-screen bg-slate-950 text-slate-100">
      <Sidebar activeTab={tab} onSelectTab={setTab} health={health} />
      <main className="flex-1 overflow-y-auto p-6 lg:p-8">
        {tab === "projects" && (
          <div className="space-y-6">
            <ProjectCreator
              banners={banners}
              accounts={accounts}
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
            onConnectYoutube={handleConnectYoutube}
            onConnectTiktok={handleConnectTiktok}
            onToggleTiktokMode={async (id, mode) => {
              await api.updateAccountMode(id, mode);
              setAccounts(await api.listAccounts());
            }}
            onDeleteAccount={async (id) => {
              await api.deleteAccount(id);
              setAccounts(await api.listAccounts());
            }}
            onBatchSchedule={async (clipIds, accountIds, intervalHours) => {
              await api.batchSchedule({
                clip_ids: clipIds,
                account_ids: accountIds,
                interval_hours: intervalHours,
              });
              setPublications(await api.listPublications());
            }}
            onPublishNow={async (jobId) => {
              await api.publishNow(jobId);
              setPublications(await api.listPublications());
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

        {tab === "settings" && (
          <SettingsPanel
            settings={settings}
            onSave={async (patch) => {
              const updated = await api.updateSettings(patch);
              setSettings(updated);
            }}
          />
        )}
      </main>
    </div>
  );
}
