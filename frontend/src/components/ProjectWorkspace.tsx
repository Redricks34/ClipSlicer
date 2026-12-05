import { useEffect, useMemo, useState } from "react";
import { CalendarPlus, Check, Copy, Download, Layers, Plus, RefreshCw, Save, Send, Sparkles, Tag, Trash2, X } from "lucide-react";
import { api, subscribeProjectEvents } from "../api/client";
import type { Banner, Clip, Project, SocialAccount, SubtitleSegment, TagSuggestionResult } from "../types";
import { PhonePreview } from "./PhonePreview";

interface PublishClipOptions {
  title?: string;
  description?: string;
  tags?: string[];
  privacy_status?: string;
}

interface ProjectWorkspaceProps {
  projects: Project[];
  banners: Banner[];
  accounts: SocialAccount[];
  onRefreshProjects: () => Promise<void>;
  onRetryProject?: (id: string) => Promise<void>;
  onDeleteProject: (id: string) => Promise<void>;
  onUpdateClip: (clipId: string, body: Partial<Clip>) => Promise<Clip>;
  onRerenderClip: (clipId: string) => Promise<Clip>;
  onPublishClip: (
    clipId: string,
    accountId: string,
    publishNow: boolean,
    options?: PublishClipOptions,
  ) => Promise<void>;
  onToggleTiktokMode?: (accountId: string, mode: "INBOX_DRAFT" | "DIRECT_POST") => Promise<void>;
  onQueueBlock?: (clipIds: string[]) => void;
}

interface ClipGroup {
  key: string;
  blockIndex: number | null;
  title: string;
  clips: Clip[];
  startTime: number;
  endTime: number;
}

function formatClock(sec: number): string {
  const s = Math.max(0, Math.round(sec));
  const h = Math.floor(s / 3600);
  const m = Math.floor((s % 3600) / 60);
  const r = s % 60;
  if (h > 0) return `${h}:${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}`;
  return `${String(m).padStart(2, "0")}:${String(r).padStart(2, "0")}`;
}

function buildCaptionClipboardText(title: string, description: string, tags: string[]): string {
  const body = (description.trim() || title.trim()).trim();
  const tagLine = tags
    .map((t) => t.trim())
    .filter(Boolean)
    .map((t) => (t.startsWith("#") ? t : `#${t}`))
    .join(" ");
  if (body && tagLine) return `${body}\n\n${tagLine}`;
  return body || tagLine;
}

async function copyTextToClipboard(text: string): Promise<boolean> {
  if (!text) return false;
  try {
    if (navigator.clipboard?.writeText) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch {
    // fallback below
  }
  try {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    const ok = document.execCommand("copy");
    document.body.removeChild(ta);
    return ok;
  } catch {
    return false;
  }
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
  onToggleTiktokMode,
  onQueueBlock,
}: ProjectWorkspaceProps) {
  const [selectedProjectId, setSelectedProjectId] = useState<string>(projects[0]?.id || "");
  const [selectedClipId, setSelectedClipId] = useState<string>("");
  const [publishAccountId, setPublishAccountId] = useState<string>(accounts[0]?.id || "");
  const [publishPrivacy, setPublishPrivacy] = useState<string>("public");
  const [publishing, setPublishing] = useState(false);
  const [copiedCaption, setCopiedCaption] = useState(false);
  const [saving, setSaving] = useState(false);

  const selectedProject = projects.find((p) => p.id === selectedProjectId) || projects[0] || null;
  const selectedClip =
    selectedProject?.clips.find((c) => c.id === selectedClipId) || selectedProject?.clips[0] || null;

  const [draftTitle, setDraftTitle] = useState("");
  const [draftDescription, setDraftDescription] = useState("");
  const [draftTags, setDraftTags] = useState<string[]>([]);
  const [newTagInput, setNewTagInput] = useState("");
  const [tagSuggestions, setTagSuggestions] = useState<TagSuggestionResult | null>(null);
  const [suggestingTags, setSuggestingTags] = useState(false);
  const [metaNotice, setMetaNotice] = useState<string | null>(null);

  const [draftStart, setDraftStart] = useState(0);
  const [draftEnd, setDraftEnd] = useState(30);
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
    setDraftDescription(selectedClip.description || "");
    setDraftTags(selectedClip.hashtags_json || []);
    setTagSuggestions(null);
    setMetaNotice(null);
    setDraftStart(selectedClip.start_time);
    setDraftEnd(selectedClip.end_time);
    setDraftCrop(selectedClip.crop_mode);
    setDraftPreset(selectedClip.subtitle_preset);
    setDraftBannerId(selectedClip.banner_id || selectedProject?.banner_id || "");
    setDraftSubs(selectedClip.subtitles_json || []);
  }, [selectedClip?.id, selectedClip?.updated_at, selectedProject?.banner_id]);

  useEffect(() => {
    if (!selectedProject) return;
    if (["completed", "failed", "created"].includes(selectedProject.status)) return;
    const unsub = subscribeProjectEvents(selectedProject.id, () => {
      void onRefreshProjects();
    });
    const timer = window.setInterval(() => {
      void onRefreshProjects();
    }, 2500);
    return () => {
      unsub();
      window.clearInterval(timer);
    };
  }, [selectedProject?.id, selectedProject?.status, onRefreshProjects]);

  const clipGroups = useMemo<ClipGroup[]>(() => {
    if (!selectedProject) return [];
    const groups = new Map<string, ClipGroup>();
    for (const c of selectedProject.clips) {
      const key = c.block_index !== null && c.block_index !== undefined ? `block-${c.block_index}` : "single";
      const existing = groups.get(key);
      if (existing) {
        existing.clips.push(c);
        existing.startTime = Math.min(existing.startTime, c.start_time);
        existing.endTime = Math.max(existing.endTime, c.end_time);
      } else {
        groups.set(key, {
          key,
          blockIndex: c.block_index ?? null,
          title:
            c.block_index !== null && c.block_index !== undefined
              ? c.block_title || `Блок #${c.block_index}`
              : "Отдельные клипы",
          clips: [c],
          startTime: c.start_time,
          endTime: c.end_time,
        });
      }
    }
    return Array.from(groups.values());
  }, [selectedProject]);

  const addTag = (raw: string) => {
    const cleaned = raw.trim().replace(/^#+/, "").toLowerCase();
    if (!cleaned) return;
    const tag = `#${cleaned}`;
    setDraftTags((prev) => (prev.includes(tag) ? prev : [...prev, tag]));
  };

  const handleSuggestTags = async () => {
    if (!selectedClip) return;
    setSuggestingTags(true);
    try {
      const res = await api.suggestClipTags(selectedClip.id);
      setTagSuggestions(res);
    } finally {
      setSuggestingTags(false);
    }
  };

  const handleSaveMetadataOnly = async () => {
    if (!selectedClip) return;
    setSaving(true);
    setMetaNotice(null);
    try {
      await onUpdateClip(selectedClip.id, {
        title: draftTitle,
        description: draftDescription,
        hashtags_json: draftTags,
      });
      await onRefreshProjects();
      setMetaNotice("Описание и теги сохранены");
    } finally {
      setSaving(false);
    }
  };

  const handleApplyToBlock = async () => {
    if (!selectedProject || !selectedClip || selectedClip.block_index === null) return;
    setSaving(true);
    setMetaNotice(null);
    try {
      const res = await api.applyBlockMeta({
        project_id: selectedProject.id,
        block_index: selectedClip.block_index,
        description: draftDescription,
        hashtags_json: draftTags,
      });
      await onRefreshProjects();
      setMetaNotice(`Обновлено частей в блоке: ${res.updated_count}`);
    } finally {
      setSaving(false);
    }
  };

  const handleSaveAndRerender = async () => {
    if (!selectedClip) return;
    setSaving(true);
    setMetaNotice(null);
    try {
      await onUpdateClip(selectedClip.id, {
        title: draftTitle,
        description: draftDescription,
        hashtags_json: draftTags,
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
  const selectedAccount = accounts.find((a) => a.id === (publishAccountId || accounts[0]?.id)) || null;

  useEffect(() => {
    if (!selectedAccount) return;
    if (selectedAccount.platform === "tiktok") {
      if (!["PUBLIC_TO_EVERYONE", "SELF_ONLY", "MUTUAL_FOLLOW_FRIENDS"].includes(publishPrivacy)) {
        setPublishPrivacy("PUBLIC_TO_EVERYONE");
      }
    } else if (!["public", "unlisted", "private"].includes(publishPrivacy)) {
      setPublishPrivacy("public");
    }
  }, [selectedAccount?.id, selectedAccount?.platform]);

  const handleCopyCaption = async () => {
    const text = buildCaptionClipboardText(draftTitle, draftDescription, draftTags);
    const ok = await copyTextToClipboard(text);
    if (ok) {
      setCopiedCaption(true);
      setMetaNotice("Описание и теги скопированы в буфер");
      window.setTimeout(() => setCopiedCaption(false), 2000);
    }
  };

  const handlePublishSelectedClip = async () => {
    if (!selectedClip || !selectedAccount) return;
    setPublishing(true);
    setMetaNotice(null);
    try {
      await onUpdateClip(selectedClip.id, {
        title: draftTitle,
        description: draftDescription,
        hashtags_json: draftTags,
      });
      await onPublishClip(selectedClip.id, selectedAccount.id, true, {
        title: draftTitle,
        description: draftDescription,
        tags: draftTags,
        privacy_status: publishPrivacy,
      });
    } finally {
      setPublishing(false);
    }
  };

  if (projects.length === 0) {
    return (
      <div className="rounded-2xl border border-dashed border-white/15 bg-[#121215]/40 p-10 text-center text-sm text-zinc-500">
        Найдите видео через ИИ-чат или вставьте ссылку / выберите файл выше — студия найдёт 3-минутные сцены и нарежет их на 30-секундные ролики с баннером и субтитрами.
      </div>
    );
  }

  return (
    <div className="space-y-5">
      {/* Project strip */}
      <div className="flex flex-wrap gap-2">
        {projects.map((p) => (
          <div
            key={p.id}
            className={`flex items-center gap-2 rounded-xl border px-3 py-2 text-sm transition ${
              selectedProject?.id === p.id
                ? "border-white/25 bg-zinc-800/80 text-zinc-100"
                : "border-white/[0.08] bg-[#121215] text-zinc-400 hover:text-zinc-200"
            }`}
          >
            <button type="button" onClick={() => setSelectedProjectId(p.id)} className="text-left font-medium">
              {p.title}
              <span className="ml-2 text-xs text-zinc-400">
                ({p.clips.length} клипов · {p.status})
              </span>
            </button>
            <button
              type="button"
              onClick={() => onDeleteProject(p.id)}
              className="rounded p-1 text-zinc-500 hover:text-rose-300"
              title="Удалить проект"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </button>
          </div>
        ))}
      </div>

      {selectedProject && (
        <div className="space-y-4">
          {selectedProject.status !== "completed" && (
            <div className="rounded-2xl border border-white/[0.08] bg-[#121215] p-4">
              <div className="mb-2 flex items-center justify-between text-xs">
                <span className="font-medium text-zinc-200">{selectedProject.stage_message}</span>
                <span className="font-mono text-zinc-400">{selectedProject.progress_pct}%</span>
              </div>
              <div className="h-1.5 w-full overflow-hidden rounded-full bg-zinc-800">
                <div
                  className="h-full bg-zinc-100 transition-all duration-300"
                  style={{ width: `${selectedProject.progress_pct}%` }}
                />
              </div>
              {selectedProject.error_message && (
                <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 text-xs text-rose-300">
                  <span>{selectedProject.error_message}</span>
                  {selectedProject.status === "failed" && onRetryProject && (
                    <button
                      type="button"
                      onClick={() => void onRetryProject(selectedProject.id)}
                      className="flex items-center gap-1 rounded-lg border border-rose-500/30 bg-rose-500/15 px-2.5 py-1 font-medium text-rose-100 hover:bg-rose-500/25"
                    >
                      <RefreshCw className="h-3 w-3" />
                      Повторить обработку
                    </button>
                  )}
                </div>
              )}
            </div>
          )}

          {/* Grouped Blocks + Editor + PhonePreview */}
          <div className="grid gap-6 xl:grid-cols-[1fr_330px]">
            <div className="space-y-4">
              {clipGroups.map((group) => {
                const readyIds = group.clips.filter((c) => c.status === "ready").map((c) => c.id);
                return (
                  <div key={group.key} className="rounded-2xl border border-white/[0.08] bg-[#121215] p-4">
                    <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                      <div className="flex items-center gap-2">
                        <Layers className="h-4 w-4 text-zinc-400" />
                        <span className="text-sm font-semibold text-zinc-100">{group.title}</span>
                        <span className="rounded-md bg-zinc-800 px-2 py-0.5 font-mono text-[11px] text-zinc-300">
                          {formatClock(group.startTime)} — {formatClock(group.endTime)} · {group.clips.length} ч.
                        </span>
                      </div>

                      {onQueueBlock && readyIds.length > 0 && (
                        <button
                          type="button"
                          onClick={() => onQueueBlock(readyIds)}
                          className="flex items-center gap-1.5 rounded-lg border border-white/10 bg-[#09090B] px-2.5 py-1 text-xs font-medium text-zinc-200 hover:bg-zinc-800"
                        >
                          <CalendarPlus className="h-3.5 w-3.5" />
                          Весь блок в очередь ({readyIds.length})
                        </button>
                      )}
                    </div>

                    <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
                      {group.clips.map((clip) => (
                        <button
                          key={clip.id}
                          type="button"
                          onClick={() => setSelectedClipId(clip.id)}
                          className={`rounded-xl border p-3 text-left transition ${
                            selectedClip?.id === clip.id
                              ? "border-white/35 bg-zinc-800/80"
                              : "border-white/[0.06] bg-[#09090B] hover:border-white/15"
                          }`}
                        >
                          <div className="flex items-center justify-between gap-2">
                            <span className="truncate text-xs font-semibold text-zinc-100">
                              {clip.part_index ? `Часть ${clip.part_index}/${clip.part_total}` : clip.title}
                            </span>
                            <span className="shrink-0 rounded bg-zinc-800 px-1.5 py-0.5 font-mono text-[10px] text-zinc-300">
                              {clip.viral_score}
                            </span>
                          </div>
                          <div className="mt-1 line-clamp-1 text-[11px] text-zinc-400">
                            {clip.description || clip.hook_text || clip.reason}
                          </div>
                          <div className="mt-2 flex items-center justify-between font-mono text-[10px] text-zinc-500">
                            <span>
                              {formatClock(clip.start_time)}–{formatClock(clip.end_time)}
                            </span>
                            <span
                              className={
                                clip.status === "ready"
                                  ? "text-emerald-300"
                                  : clip.status === "published_cleaned"
                                    ? "text-zinc-400"
                                    : "text-amber-300"
                              }
                            >
                              {clip.status === "published_cleaned"
                                ? "очищен"
                                : clip.status === "deleted_file"
                                  ? "удалён"
                                  : clip.status}
                            </span>
                          </div>
                        </button>
                      ))}
                    </div>
                  </div>
                );
              })}

              {selectedClip && (
                <div className="space-y-4 rounded-2xl border border-white/[0.08] bg-[#121215] p-5">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <h4 className="text-sm font-semibold text-zinc-100">Редактор отрезка, описания, тегов и субтитров</h4>
                    <div className="flex flex-wrap gap-2">
                      {selectedClip.status === "ready" && (
                        <a
                          href={`/api/v1/clips/${selectedClip.id}/download`}
                          className="flex items-center gap-1.5 rounded-xl border border-white/10 bg-[#09090B] px-3 py-1.5 text-xs font-medium text-zinc-200 hover:bg-zinc-800"
                        >
                          <Download className="h-3.5 w-3.5" />
                          Скачать MP4
                        </a>
                      )}
                      <button
                        type="button"
                        onClick={() => void handleSaveMetadataOnly()}
                        disabled={saving}
                        className="flex items-center gap-1.5 rounded-xl border border-white/15 bg-zinc-900 px-3 py-1.5 text-xs font-medium text-zinc-100 hover:bg-zinc-800 disabled:opacity-50"
                      >
                        <Save className="h-3.5 w-3.5" />
                        Сохранить текст и теги
                      </button>
                      <button
                        type="button"
                        onClick={handleSaveAndRerender}
                        disabled={saving}
                        className="flex items-center gap-1.5 rounded-xl bg-zinc-100 px-3.5 py-1.5 text-xs font-semibold text-zinc-950 hover:bg-white disabled:opacity-50"
                      >
                        <RefreshCw className="h-3.5 w-3.5" />
                        {saving ? "Рендер..." : "Перерендерить"}
                      </button>
                    </div>
                  </div>

                  {metaNotice && (
                    <div className="rounded-lg border border-white/15 bg-[#09090B] px-3 py-1.5 text-xs text-zinc-200">
                      {metaNotice}
                    </div>
                  )}

                  <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
                    <div className="sm:col-span-2">
                      <label className="mb-1 block text-xs text-zinc-400">Заголовок для YouTube Shorts / TikTok</label>
                      <input
                        value={draftTitle}
                        onChange={(e) => setDraftTitle(e.target.value)}
                        className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs text-zinc-400">Начало (сек)</label>
                      <input
                        type="number"
                        step="0.5"
                        value={draftStart}
                        onChange={(e) => setDraftStart(Number(e.target.value))}
                        className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
                      />
                    </div>
                    <div>
                      <label className="mb-1 block text-xs text-zinc-400">Конец (сек)</label>
                      <input
                        type="number"
                        step="0.5"
                        value={draftEnd}
                        onChange={(e) => setDraftEnd(Number(e.target.value))}
                        className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
                      />
                    </div>
                  </div>

                  {/* Description */}
                  <div>
                    <div className="mb-1 flex items-center justify-between text-xs text-zinc-400">
                      <label>Описание ролика (TikTok и YouTube Shorts)</label>
                      {selectedClip.block_index !== null && (
                        <button
                          type="button"
                          onClick={() => void handleApplyToBlock()}
                          disabled={saving}
                          className="text-[11px] text-zinc-300 underline decoration-zinc-600 hover:text-white"
                        >
                          Применить описание и теги ко всему блоку ({`{part}`} авто)
                        </button>
                      )}
                    </div>
                    <textarea
                      rows={2}
                      value={draftDescription}
                      onChange={(e) => setDraftDescription(e.target.value)}
                      placeholder="Описание, призыв перейти по ссылке / промокод VPN..."
                      className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-xs text-zinc-100 placeholder:text-zinc-500"
                    />
                  </div>

                  {/* Tags & Suggest */}
                  <div className="space-y-2.5 rounded-xl border border-white/[0.06] bg-[#09090B] p-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="flex items-center gap-1.5 text-xs font-medium text-zinc-300">
                        <Tag className="h-3.5 w-3.5 text-zinc-400" />
                        Хештеги ({draftTags.length})
                      </span>
                      <button
                        type="button"
                        onClick={() => void handleSuggestTags()}
                        disabled={suggestingTags}
                        className="flex items-center gap-1 rounded-lg border border-white/15 bg-zinc-900 px-2.5 py-1 text-[11px] font-medium text-zinc-200 hover:bg-zinc-800"
                      >
                        <Sparkles className="h-3 w-3" />
                        {suggestingTags ? "Подбор..." : "Предложить теги (+VPN)"}
                      </button>
                    </div>

                    <div className="flex flex-wrap gap-1.5">
                      {draftTags.map((tag) => (
                        <span
                          key={tag}
                          className="inline-flex items-center gap-1 rounded-lg border border-white/10 bg-[#121215] px-2 py-0.5 text-[11px] text-zinc-200"
                        >
                          {tag}
                          <button
                            type="button"
                            onClick={() => setDraftTags((prev) => prev.filter((t) => t !== tag))}
                            className="text-zinc-500 hover:text-zinc-200"
                          >
                            <X className="h-3 w-3" />
                          </button>
                        </span>
                      ))}
                    </div>

                    <div className="flex gap-2">
                      <input
                        value={newTagInput}
                        onChange={(e) => setNewTagInput(e.target.value)}
                        onKeyDown={(e) => {
                          if (e.key === "Enter") {
                            e.preventDefault();
                            addTag(newTagInput);
                            setNewTagInput("");
                          }
                        }}
                        placeholder="#тег или слово (Enter)"
                        className="flex-1 rounded-lg border border-white/10 bg-[#121215] px-2.5 py-1 text-xs text-zinc-100 placeholder:text-zinc-500"
                      />
                      <button
                        type="button"
                        onClick={() => {
                          addTag(newTagInput);
                          setNewTagInput("");
                        }}
                        className="flex items-center gap-1 rounded-lg border border-white/10 bg-zinc-900 px-2.5 py-1 text-xs text-zinc-200 hover:bg-zinc-800"
                      >
                        <Plus className="h-3 w-3" />
                        Добавить
                      </button>
                    </div>

                    {tagSuggestions && (
                      <div className="space-y-1.5 border-t border-white/[0.06] pt-2">
                        <div className="flex items-center justify-between text-[11px] text-zinc-400">
                          <span>Предложения (нажмите чтобы добавить):</span>
                          <button
                            type="button"
                            onClick={() => {
                              const merged = [...draftTags];
                              for (const t of [
                                ...tagSuggestions.content_tags,
                                ...tagSuggestions.vpn_tags,
                                ...tagSuggestions.base_tags,
                              ]) {
                                if (!merged.includes(t)) merged.push(t);
                              }
                              setDraftTags(merged);
                            }}
                            className="text-zinc-200 underline decoration-zinc-600 hover:text-white"
                          >
                            Добавить все
                          </button>
                        </div>
                        <div className="flex flex-wrap gap-1.5">
                          {tagSuggestions.content_tags.map((t) => (
                            <button
                              key={`c-${t}`}
                              type="button"
                              onClick={() => addTag(t)}
                              className="rounded-md border border-white/10 bg-[#121215] px-2 py-0.5 text-[11px] text-zinc-300 hover:border-white/30"
                            >
                              + {t}
                            </button>
                          ))}
                          {tagSuggestions.vpn_tags.map((t) => (
                            <button
                              key={`v-${t}`}
                              type="button"
                              onClick={() => addTag(t)}
                              className="rounded-md border border-white/25 bg-zinc-800 px-2 py-0.5 text-[11px] font-medium text-zinc-100 hover:bg-zinc-700"
                            >
                              + {t} · VPN
                            </button>
                          ))}
                          {tagSuggestions.base_tags.map((t) => (
                            <button
                              key={`b-${t}`}
                              type="button"
                              onClick={() => addTag(t)}
                              className="rounded-md border border-white/10 bg-[#121215] px-2 py-0.5 text-[11px] text-zinc-400 hover:border-white/30"
                            >
                              + {t}
                            </button>
                          ))}
                        </div>
                      </div>
                    )}
                  </div>

                  <div className="grid gap-3 sm:grid-cols-3">
                    <div>
                      <label className="mb-1 block text-xs text-zinc-400">Кадрирование</label>
                      <select
                        value={draftCrop}
                        onChange={(e) => setDraftCrop(e.target.value as typeof draftCrop)}
                        className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
                      >
                        <option value="cinema_blur">Кино (размытый фон)</option>
                        <option value="cinema_dark">Кино (тёмный фон)</option>
                        <option value="smart_crop">Стрим (умный кроп)</option>
                      </select>
                    </div>
                    <div>
                      <label className="mb-1 block text-xs text-zinc-400">Баннер</label>
                      <select
                        value={draftBannerId}
                        onChange={(e) => setDraftBannerId(e.target.value)}
                        className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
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
                      <label className="mb-1 block text-xs text-zinc-400">Стиль субтитров</label>
                      <select
                        value={draftPreset}
                        onChange={(e) => setDraftPreset(e.target.value)}
                        className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
                      >
                        <option value="viral_yellow">Вирусный жёлтый</option>
                        <option value="neon_cyan">Бело-голубой</option>
                        <option value="clean_white">Чистый белый</option>
                        <option value="bold_vpn">Лайм</option>
                      </select>
                    </div>
                  </div>

                  <div>
                    <div className="mb-1.5 text-xs font-medium text-zinc-400">Реплики субтитров</div>
                    <div className="max-h-40 space-y-2 overflow-y-auto pr-1">
                      {draftSubs.map((seg, idx) => (
                        <div key={idx} className="flex items-center gap-2">
                          <span className="w-20 shrink-0 font-mono text-[11px] text-zinc-500">
                            {seg.start.toFixed(1)}–{seg.end.toFixed(1)}s
                          </span>
                          <input
                            value={seg.text}
                            onChange={(e) => {
                              const next = [...draftSubs];
                              next[idx] = { ...seg, text: e.target.value, words: [] };
                              setDraftSubs(next);
                            }}
                            className="w-full rounded-lg border border-white/10 bg-[#09090B] px-2.5 py-1.5 text-xs text-zinc-100"
                          />
                        </div>
                      ))}
                    </div>
                  </div>

                  <div className="space-y-2.5 border-t border-white/[0.06] pt-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <select
                        aria-label="Аккаунт для публикации"
                        value={publishAccountId || accounts[0]?.id || ""}
                        onChange={(e) => setPublishAccountId(e.target.value)}
                        className="rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-xs text-zinc-100"
                      >
                        {accounts.length === 0 && <option value="">Нет подключённых аккаунтов</option>}
                        {accounts.map((a) => (
                          <option key={a.id} value={a.id}>
                            {a.platform.toUpperCase()} — {a.account_name}
                            {a.platform === "tiktok"
                              ? a.tiktok_publish_mode === "INBOX_DRAFT"
                                ? " (Черновик)"
                                : " (Прямой пост)"
                              : ""}
                          </option>
                        ))}
                      </select>

                      {selectedAccount?.platform === "tiktok" && onToggleTiktokMode && (
                        <select
                          aria-label="Режим публикации TikTok"
                          value={selectedAccount.tiktok_publish_mode}
                          onChange={(e) =>
                            void onToggleTiktokMode(
                              selectedAccount.id,
                              e.target.value as "INBOX_DRAFT" | "DIRECT_POST",
                            )
                          }
                          className="rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-xs text-zinc-100"
                        >
                          <option value="INBOX_DRAFT">Режим: Черновик (Inbox)</option>
                          <option value="DIRECT_POST">Режим: Прямой пост</option>
                        </select>
                      )}

                      {selectedAccount?.platform === "tiktok" &&
                        selectedAccount.tiktok_publish_mode === "DIRECT_POST" && (
                          <select
                            aria-label="Видимость TikTok"
                            value={publishPrivacy}
                            onChange={(e) => setPublishPrivacy(e.target.value)}
                            className="rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-xs text-zinc-100"
                          >
                            <option value="PUBLIC_TO_EVERYONE">Видимость: Всем</option>
                            <option value="SELF_ONLY">Видимость: Только мне (SELF_ONLY)</option>
                            <option value="MUTUAL_FOLLOW_FRIENDS">Видимость: Друзья</option>
                          </select>
                        )}

                      {selectedAccount?.platform === "youtube" && (
                        <select
                          aria-label="Видимость YouTube"
                          value={publishPrivacy}
                          onChange={(e) => setPublishPrivacy(e.target.value)}
                          className="rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-xs text-zinc-100"
                        >
                          <option value="public">Видимость: Публично</option>
                          <option value="unlisted">Видимость: По ссылке</option>
                          <option value="private">Видимость: Приватно</option>
                        </select>
                      )}

                      <button
                        type="button"
                        onClick={handleCopyCaption}
                        className="flex items-center gap-1.5 rounded-xl border border-white/10 bg-zinc-900 px-3 py-2 text-xs text-zinc-200 hover:bg-zinc-800"
                        title="Скопировать описание и хештеги для вставки вручную"
                      >
                        {copiedCaption ? (
                          <Check className="h-3.5 w-3.5 text-emerald-400" />
                        ) : (
                          <Copy className="h-3.5 w-3.5" />
                        )}
                        {copiedCaption ? "Скопировано" : "Скопировать описание и теги"}
                      </button>

                      <button
                        type="button"
                        disabled={!selectedAccount || selectedClip.status !== "ready" || publishing}
                        onClick={handlePublishSelectedClip}
                        className="flex items-center gap-1.5 rounded-xl bg-zinc-100 px-3.5 py-2 text-xs font-semibold text-zinc-950 hover:bg-white disabled:opacity-40"
                      >
                        <Send className="h-3.5 w-3.5" />
                        {publishing
                          ? "Отправка..."
                          : selectedAccount?.platform === "tiktok" &&
                              selectedAccount.tiktok_publish_mode === "INBOX_DRAFT"
                            ? "Отправить в черновик"
                            : "Опубликовать сейчас"}
                      </button>
                    </div>

                    {selectedAccount?.platform === "tiktok" &&
                      selectedAccount.tiktok_publish_mode === "INBOX_DRAFT" && (
                        <p className="text-[11px] text-zinc-400">
                          Режим <span className="text-zinc-200">Черновик (Inbox)</span> отправляет видео сразу в
                          черновики TikTok, но TikTok API не принимает описание и #теги для черновиков — скопируйте
                          их кнопкой выше и вставьте в приложении, либо переключитесь на «Прямой пост».
                        </p>
                      )}
                    {selectedAccount?.platform === "tiktok" &&
                      selectedAccount.tiktok_publish_mode === "DIRECT_POST" && (
                        <p className="text-[11px] text-zinc-400">
                          Режим <span className="text-zinc-200">Прямой пост</span> автоматически передаёт описание и
                          #теги (с автосохранением). Если приложение TikTok ещё в Sandbox без аудита, выберите
                          «Только мне (SELF_ONLY)» на приватном аккаунте.
                        </p>
                      )}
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
