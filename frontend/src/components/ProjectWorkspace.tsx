import { useEffect, useState } from "react";
import { Download, RefreshCw, Send, Trash2 } from "lucide-react";
import { subscribeProjectEvents } from "../api/client";
import type { Banner, Clip, Project, SocialAccount, SubtitleSegment } from "../types";
import { PhonePreview } from "./PhonePreview";

interface ProjectWorkspaceProps {
  projects: Project[];
  banners: Banner[];
  accounts: SocialAccount[];
  onRefreshProjects: () => Promise<void>;
  onRetryProject?: (id: string) => Promise<void>;
  onDeleteProject: (id: string) => Promise<void>;
  onUpdateClip: (clipId: string, body: Partial<Clip>) => Promise<Clip>;
  onRerenderClip: (clipId: string) => Promise<Clip>;
  onPublishClip: (clipId: string, accountId: string, publishNow: boolean) => Promise<void>;
}

export function ProjectWorkspace({
  projects,
  banners,
  accounts,
  onRefreshProjects,
  onRetryProject,
  onDeleteProject,
  onUpdateClip,
  onRerenderClip,
  onPublishClip,
}: ProjectWorkspaceProps) {
  const [selectedProjectId, setSelectedProjectId] = useState<string>(projects[0]?.id || "");
  const [selectedClipId, setSelectedClipId] = useState<string>("");
  const [publishAccountId, setPublishAccountId] = useState<string>(accounts[0]?.id || "");
  const [saving, setSaving] = useState(false);

  const selectedProject = projects.find((p) => p.id === selectedProjectId) || projects[0] || null;
  const selectedClip =
    selectedProject?.clips.find((c) => c.id === selectedClipId) || selectedProject?.clips[0] || null;

  const [draftTitle, setDraftTitle] = useState("");
  const [draftStart, setDraftStart] = useState(0);
  const [draftEnd, setDraftEnd] = useState(15);
  const [draftCrop, setDraftCrop] = useState<"cinema_blur" | "cinema_dark" | "smart_crop">("cinema_blur");
  const [draftPreset, setDraftPreset] = useState("viral_yellow");
  const [draftBannerId, setDraftBannerId] = useState("");
  const [draftSubs, setDraftSubs] = useState<SubtitleSegment[]>([]);

  useEffect(() => {
    const stillExists = projects.some((p) => p.id === selectedProjectId);
    if ((!selectedProject || !stillExists) && projects[0]) {
      setSelectedProjectId(projects[0].id);
    }
  }, [projects, selectedProject, selectedProjectId]);

  useEffect(() => {
    if (!selectedClip) return;
    setDraftTitle(selectedClip.title);
    setDraftStart(selectedClip.start_time);
    setDraftEnd(selectedClip.end_time);
    setDraftCrop(selectedClip.crop_mode);
    setDraftPreset(selectedClip.subtitle_preset);
    setDraftBannerId(selectedClip.banner_id || selectedProject?.banner_id || "");
    setDraftSubs(selectedClip.subtitles_json || []);
  }, [selectedClip?.id, selectedClip?.updated_at]);

  // Subscribe to SSE progress while any active project is running
  useEffect(() => {
    if (!selectedProject) return;
    if (["completed", "failed", "created"].includes(selectedProject.status)) return;
    const unsub = subscribeProjectEvents(selectedProject.id, (ev) => {
      if (ev.status === "completed" || ev.status === "failed" || ev.status === "clip_ready") {
        void onRefreshProjects();
      } else {
        void onRefreshProjects();
      }
    });
    const timer = window.setInterval(() => {
      void onRefreshProjects();
    }, 2500);
    return () => {
      unsub();
      window.clearInterval(timer);
    };
  }, [selectedProject?.id, selectedProject?.status, onRefreshProjects]);

  const handleSaveAndRerender = async () => {
    if (!selectedClip) return;
    setSaving(true);
    try {
      await onUpdateClip(selectedClip.id, {
        title: draftTitle,
        start_time: draftStart,
        end_time: draftEnd,
        crop_mode: draftCrop,
        subtitle_preset: draftPreset,
        banner_id: draftBannerId || null,
        subtitles_json: draftSubs,
      });
      await onRerenderClip(selectedClip.id);
      await onRefreshProjects();
    } finally {
      setSaving(false);
    }
  };

  const activeBanner = banners.find((b) => b.id === (draftBannerId || selectedClip?.banner_id)) || null;

  if (projects.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-slate-800 p-10 text-center text-sm text-slate-500">
        Загрузите видео или вставьте ссылку выше — ИИ найдёт лучшие моменты, добавит анимированный баннер сверху и караоке-субтитры.
      </div>
    );
  }

  return (
    <div className="space-y-6">
      {/* Project Selector Strip */}
      <div className="flex flex-wrap gap-2">
        {projects.map((p) => (
          <div
            key={p.id}
            className={`flex items-center gap-2 rounded-xl border px-3 py-2 text-sm transition ${
              selectedProject?.id === p.id
                ? "border-cyan-500/50 bg-cyan-500/10 text-white"
                : "border-slate-800 bg-slate-900/50 text-slate-300"
            }`}
          >
            <button type="button" onClick={() => setSelectedProjectId(p.id)} className="text-left font-medium">
              {p.title}
              <span className="ml-2 text-xs text-slate-400">({p.clips.length} клипов · {p.status})</span>
            </button>
            <button
              type="button"
              onClick={() => onDeleteProject(p.id)}
              className="rounded p-1 text-slate-500 hover:text-rose-300"
              title="Удалить проект"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          </div>
        ))}
      </div>

      {selectedProject && (
        <div className="space-y-4">
          {/* Progress Bar */}
          {selectedProject.status !== "completed" && (
            <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="mb-2 flex items-center justify-between text-xs">
                <span className="font-medium text-cyan-300">{selectedProject.stage_message}</span>
                <span className="text-slate-400">{selectedProject.progress_pct}%</span>
              </div>
              <div className="h-2 w-full overflow-hidden rounded-full bg-slate-800">
                <div
                  className="h-full bg-gradient-to-r from-cyan-400 to-indigo-500 transition-all duration-300"
                  style={{ width: `${selectedProject.progress_pct}%` }}
                />
              </div>
              {selectedProject.error_message && (
                <div className="mt-2 flex flex-wrap items-center justify-between gap-2 text-xs text-rose-300">
                  <span>{selectedProject.error_message}</span>
                  {selectedProject.status === "failed" && onRetryProject && (
                    <button
                      type="button"
                      onClick={() => void onRetryProject(selectedProject.id)}
                      className="flex items-center gap-1 rounded-lg bg-rose-500/20 px-2.5 py-1 font-medium text-rose-100 hover:bg-rose-500/30"
                    >
                      <RefreshCw className="h-3 w-3" />
                      Повторить обработку
                    </button>
                  )}
                </div>
              )}
            </div>
          )}

          {/* Clips + Editor + PhonePreview */}
          <div className="grid gap-6 xl:grid-cols-[1fr_340px]">
            <div className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-2">
                {selectedProject.clips.map((clip) => (
                  <button
                    key={clip.id}
                    type="button"
                    onClick={() => setSelectedClipId(clip.id)}
                    className={`rounded-2xl border p-4 text-left transition ${
                      selectedClip?.id === clip.id
                        ? "border-cyan-500/60 bg-cyan-500/10"
                        : "border-slate-800 bg-slate-900/50 hover:border-slate-700"
                    }`}
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="truncate font-semibold text-white">{clip.title}</span>
                      <span className="shrink-0 rounded-full bg-emerald-500/20 px-2 py-0.5 text-xs font-bold text-emerald-300">
                        {clip.viral_score}/100
                      </span>
                    </div>
                    <div className="mt-1 line-clamp-2 text-xs text-slate-400">{clip.hook_text || clip.reason}</div>
                    <div className="mt-2 flex items-center justify-between text-[11px] text-slate-500">
                      <span>
                        {clip.start_time.toFixed(1)}s — {clip.end_time.toFixed(1)}s
                      </span>
                      <span className="text-cyan-300">{clip.status}</span>
                    </div>
                  </button>
                ))}
              </div>

              {selectedClip && (
                <div className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <h4 className="font-semibold text-white">Редактор клипа и субтитров</h4>
                    <div className="flex flex-wrap gap-2">
                      {selectedClip.status === "ready" && (
                        <a
                          href={`/api/v1/clips/${selectedClip.id}/download`}
                          className="flex items-center gap-1.5 rounded-xl border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs font-medium text-slate-200 hover:border-slate-500"
                        >
                          <Download className="h-3.5 w-3.5" />
                          Скачать MP4
                        </a>
                      )}
                      <button
                        type="button"
                        onClick={handleSaveAndRerender}
                        disabled={saving}
                        className="flex items-center gap-1.5 rounded-xl bg-cyan-500 px-3.5 py-1.5 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
                      >
                        <RefreshCw className="h-3.5 w-3.5" />
                        {saving ? "Рендер..." : "Сохранить и перерендерить"}
                      </button>
                    </div>
                  </div>

                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                    <div className="sm:col-span-2">
                      <label className="mb-1 block text-xs text-slate-400">Заголовок</label>
                      <input
                        value={draftTitle}
                        onChange={(e) => setDraftTitle(e.target.value)}
                        className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs text-slate-400">Начало (сек)</label>
                      <input
                        type="number"
                        step="0.5"
                        value={draftStart}
                        onChange={(e) => setDraftStart(Number(e.target.value))}
                        className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs text-slate-400">Конец (сек)</label>
                      <input
                        type="number"
                        step="0.5"
                        value={draftEnd}
                        onChange={(e) => setDraftEnd(Number(e.target.value))}
                        className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                      />
                    </div>
                  </div>

                  <div className="grid gap-3 sm:grid-cols-3">
                    <div>
                      <label className="mb-1 block text-xs text-slate-400">Кадрирование</label>
                      <select
                        value={draftCrop}
                        onChange={(e) => setDraftCrop(e.target.value as typeof draftCrop)}
                        className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                      >
                        <option value="cinema_blur">Кино (размытый фон)</option>
                        <option value="cinema_dark">Кино (тёмный фон)</option>
                        <option value="smart_crop">Стрим (умный кроп)</option>
                      </select>
                    </div>
                    <div>
                      <label className="mb-1 block text-xs text-slate-400">Верхний баннер</label>
                      <select
                        value={draftBannerId}
                        onChange={(e) => setDraftBannerId(e.target.value)}
                        className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                      >
                        <option value="">Без баннера</option>
                        {banners.map((b) => (
                          <option key={b.id} value={b.id}>
                            {b.name}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="mb-1 block text-xs text-slate-400">Стиль субтитров</label>
                      <select
                        value={draftPreset}
                        onChange={(e) => setDraftPreset(e.target.value)}
                        className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                      >
                        <option value="viral_yellow">Вирусный жёлтый</option>
                        <option value="neon_cyan">Неон-циан</option>
                        <option value="clean_white">Чистый белый</option>
                        <option value="bold_vpn">Дерзкий лайм</option>
                      </select>
                    </div>
                  </div>

                  {/* Subtitle lines editor */}
                  <div>
                    <div className="mb-1.5 text-xs font-medium text-slate-400">Реплики субтитров</div>
                    <div className="max-h-44 space-y-2 overflow-y-auto pr-1">
                      {draftSubs.map((seg, idx) => (
                        <div key={idx} className="flex items-center gap-2">
                          <span className="w-20 shrink-0 text-[11px] text-slate-500">
                            {seg.start.toFixed(1)}–{seg.end.toFixed(1)}s
                          </span>
                          <input
                            value={seg.text}
                            onChange={(e) => {
                              const next = [...draftSubs];
                              next[idx] = { ...seg, text: e.target.value, words: [] };
                              setDraftSubs(next);
                            }}
                            className="w-full rounded-lg border border-slate-800 bg-slate-950 px-2.5 py-1.5 text-xs text-white"
                          />
                        </div>
                      ))}
                    </div>
                  </div>

                  {/* Quick publish */}
                  <div className="flex flex-wrap items-center gap-2 border-t border-slate-800 pt-3">
                    <select
                      value={publishAccountId || accounts[0]?.id || ""}
                      onChange={(e) => setPublishAccountId(e.target.value)}
                      className="rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-xs text-white"
                    >
                      {accounts.length === 0 && <option value="">Нет подключённых аккаунтов</option>}
                      {accounts.map((a) => (
                        <option key={a.id} value={a.id}>
                          {a.platform.toUpperCase()} — {a.account_name}
                        </option>
                      ))}
                    </select>
                    <button
                      type="button"
                      disabled={!publishAccountId && !accounts[0]}
                      onClick={() =>
                        onPublishClip(selectedClip.id, publishAccountId || accounts[0].id, true)
                      }
                      className="flex items-center gap-1.5 rounded-xl bg-emerald-500 px-3.5 py-2 text-xs font-semibold text-slate-950 hover:bg-emerald-400 disabled:opacity-40"
                    >
                      <Send className="h-3.5 w-3.5" />
                      Опубликовать сейчас
                    </button>
                  </div>
                </div>
              )}
            </div>

            <div className="flex justify-center">
              <PhonePreview clip={selectedClip} banner={activeBanner} />
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
