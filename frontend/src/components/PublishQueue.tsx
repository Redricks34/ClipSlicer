import { useEffect, useMemo, useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  CalendarClock,
  Check,
  Copy,
  ExternalLink,
  Film,
  GripVertical,
  Layers,
  Link2,
  Pencil,
  RefreshCw,
  Send,
  Trash2,
  XCircle,
} from "lucide-react";
import { mediaUrl } from "../api/client";
import type { Clip, Project, PublicationJob, SocialAccount } from "../types";

interface PublishQueueProps {
  accounts: SocialAccount[];
  publications: PublicationJob[];
  projects: Project[];
  preselectedClipIds?: string[];
  onConnectYoutube: () => Promise<void>;
  onConnectTiktok: () => Promise<void>;
  onToggleTiktokMode: (accountId: string, mode: "INBOX_DRAFT" | "DIRECT_POST") => Promise<void>;
  onDeleteAccount: (accountId: string) => Promise<void>;
  onBatchSchedule: (payload: {
    clipIds: string[];
    accountIds: string[];
    intervalMinutes: number;
    blockGapMinutes: number;
    privacyStatus: string;
    startAt?: string | null;
  }) => Promise<void>;
  onReorderJobs: (jobIds: string[]) => Promise<void>;
  onUpdateJob: (
    jobId: string,
    patch: { title?: string; description?: string; tags_json?: string[]; scheduled_at?: string },
  ) => Promise<void>;
  onDeleteJob: (jobId: string) => Promise<void>;
  onPublishNow: (jobId: string) => Promise<void>;
  onCancelJob: (jobId: string) => Promise<void>;
  onRetryJob: (jobId: string) => Promise<void>;
}

const INTERVAL_PRESETS: { label: string; minutes: number }[] = [
  { label: "15 мин", minutes: 15 },
  { label: "30 мин", minutes: 30 },
  { label: "1 час", minutes: 60 },
  { label: "3 часа", minutes: 180 },
  { label: "6 часов", minutes: 360 },
  { label: "24 часа", minutes: 1440 },
];

function toDatetimeLocalValue(iso: string | null): string {
  if (!iso) return "";
  const d = new Date(iso);
  if (Number.isNaN(d.getTime())) return "";
  const pad = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`;
}

export function PublishQueue({
  accounts,
  publications,
  projects,
  preselectedClipIds,
  onConnectYoutube,
  onConnectTiktok,
  onToggleTiktokMode,
  onDeleteAccount,
  onBatchSchedule,
  onReorderJobs,
  onUpdateJob,
  onDeleteJob,
  onPublishNow,
  onCancelJob,
  onRetryJob,
}: PublishQueueProps) {
  const readyClips = useMemo(
    () => projects.flatMap((p) => p.clips.filter((c) => c.status === "ready")),
    [projects],
  );

  const blocks = useMemo(() => {
    const map = new Map<string, { id: string; label: string; clips: Clip[] }>();
    for (const p of projects) {
      for (const c of p.clips) {
        if (c.status !== "ready") continue;
        const bKey =
          c.block_index !== null && c.block_index !== undefined
            ? `${p.id}-b-${c.block_index}`
            : `${p.id}-single`;
        const bLabel =
          c.block_index !== null && c.block_index !== undefined
            ? `${p.title} · ${c.block_title || `Блок #${c.block_index}`}`
            : `${p.title} · Одиночные`;
        const cur = map.get(bKey);
        if (cur) {
          cur.clips.push(c);
        } else {
          map.set(bKey, { id: bKey, label: bLabel, clips: [c] });
        }
      }
    }
    return Array.from(map.values());
  }, [projects]);

  const [pickMode, setPickMode] = useState<"blocks" | "clips">("blocks");
  const [selectedClips, setSelectedClips] = useState<string[]>([]);
  const [selectedAccounts, setSelectedAccounts] = useState<string[]>([]);
  const [intervalMinutes, setIntervalMinutes] = useState(60);
  const [blockGapMinutes, setBlockGapMinutes] = useState(180);
  const [privacyStatus, setPrivacyStatus] = useState("public");
  const [startAt, setStartAt] = useState("");
  const [copiedPreview, setCopiedPreview] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Drag & Drop + Preview + Inline Edit state
  const [draggedJobId, setDraggedJobId] = useState<string | null>(null);
  const [dragOverJobId, setDragOverJobId] = useState<string | null>(null);
  const [previewJobId, setPreviewJobId] = useState<string>("");
  const [editingJobId, setEditingJobId] = useState<string | null>(null);
  const [editDesc, setEditDesc] = useState("");
  const [editTagsText, setEditTagsText] = useState("");

  useEffect(() => {
    if (preselectedClipIds && preselectedClipIds.length > 0) {
      setSelectedClips(preselectedClipIds);
    }
  }, [preselectedClipIds]);

  const previewJob =
    publications.find((j) => j.id === previewJobId) || publications[0] || null;

  const handleBatch = async () => {
    setError(null);
    try {
      await onBatchSchedule({
        clipIds: selectedClips,
        accountIds: selectedAccounts,
        intervalMinutes,
        blockGapMinutes,
        privacyStatus,
        startAt: startAt ? new Date(startAt).toISOString() : null,
      });
      setSelectedClips([]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка планирования");
    }
  };

  const toggleBlock = (clipsInBlock: Clip[]) => {
    const ids = clipsInBlock.map((c) => c.id);
    const allSelected = ids.every((id) => selectedClips.includes(id));
    if (allSelected) {
      setSelectedClips((prev) => prev.filter((id) => !ids.includes(id)));
    } else {
      setSelectedClips((prev) => [...prev, ...ids.filter((id) => !prev.includes(id))]);
    }
  };

  const scheduledJobs = useMemo(
    () => publications.filter((j) => j.status === "scheduled"),
    [publications],
  );

  const moveScheduled = async (jobId: string, delta: -1 | 1) => {
    const ids = scheduledJobs.map((j) => j.id);
    const idx = ids.indexOf(jobId);
    const target = idx + delta;
    if (idx < 0 || target < 0 || target >= ids.length) return;
    const next = [...ids];
    [next[idx], next[target]] = [next[target], next[idx]];
    await onReorderJobs(next);
  };

  const handleDropOnJob = async (targetJobId: string) => {
    if (!draggedJobId || draggedJobId === targetJobId) {
      setDraggedJobId(null);
      setDragOverJobId(null);
      return;
    }
    const ids = scheduledJobs.map((j) => j.id);
    const fromIdx = ids.indexOf(draggedJobId);
    const toIdx = ids.indexOf(targetJobId);
    if (fromIdx === -1 || toIdx === -1) {
      setDraggedJobId(null);
      setDragOverJobId(null);
      return;
    }
    const reordered = [...ids];
    const [moved] = reordered.splice(fromIdx, 1);
    reordered.splice(toIdx, 0, moved);
    setDraggedJobId(null);
    setDragOverJobId(null);
    await onReorderJobs(reordered);
  };

  const openEditDrawer = (job: PublicationJob) => {
    if (editingJobId === job.id) {
      setEditingJobId(null);
      return;
    }
    setEditingJobId(job.id);
    setEditDesc(job.description || "");
    setEditTagsText((job.tags_json || []).join(", "));
  };

  const saveEditDrawer = async (jobId: string) => {
    const tags = editTagsText
      .split(/[\s,;]+/)
      .map((t) => t.trim().replace(/^#+/, "").toLowerCase())
      .filter(Boolean)
      .map((t) => `#${t}`);
    await onUpdateJob(jobId, { description: editDesc, tags_json: tags });
    setEditingJobId(null);
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-zinc-100">Подключённые аккаунты TikTok и YouTube</h2>
          <p className="text-sm text-zinc-400">
            Настройка очереди по блокам и отдельным кускам с перетаскиванием и превью.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => onConnectYoutube().catch((e) => setError(e.message))}
            className="flex items-center gap-2 rounded-xl border border-white/10 bg-[#121215] px-4 py-2 text-xs font-semibold text-zinc-100 hover:bg-zinc-800"
          >
            <Link2 className="h-4 w-4" />
            Подключить YouTube
          </button>
          <button
            type="button"
            onClick={() => onConnectTiktok().catch((e) => setError(e.message))}
            className="flex items-center gap-2 rounded-xl bg-zinc-100 px-4 py-2 text-xs font-semibold text-zinc-950 hover:bg-white"
          >
            <Link2 className="h-4 w-4" />
            Подключить TikTok
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
          {error}
        </div>
      )}

      {/* Accounts list */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        {accounts.length === 0 ? (
          <div className="col-span-full rounded-2xl border border-dashed border-white/15 p-6 text-center text-sm text-zinc-500">
            Аккаунты не подключены. Настройте OAuth-ключи в «Настройках» и нажмите кнопку подключения.
          </div>
        ) : (
          accounts.map((acc) => (
            <div key={acc.id} className="rounded-2xl border border-white/[0.08] bg-[#121215] p-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className="rounded-md bg-zinc-800 px-2 py-0.5 font-mono text-[10px] font-bold uppercase text-zinc-200">
                    {acc.platform}
                  </span>
                  <div className="mt-1.5 font-semibold text-zinc-100">{acc.account_name}</div>
                  <div className="text-xs text-zinc-500">ID: {acc.external_id}</div>
                </div>
                <button
                  type="button"
                  onClick={() => onDeleteAccount(acc.id)}
                  className="rounded-lg p-1.5 text-zinc-500 hover:text-rose-300"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
              {acc.platform === "tiktok" && (
                <div className="mt-3 space-y-1.5 border-t border-white/[0.06] pt-3 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="text-zinc-400">Режим TikTok:</span>
                    <select
                      value={acc.tiktok_publish_mode}
                      onChange={(e) =>
                        onToggleTiktokMode(acc.id, e.target.value as "INBOX_DRAFT" | "DIRECT_POST")
                      }
                      className="rounded-lg border border-white/10 bg-[#09090B] px-2 py-1 text-zinc-100"
                    >
                      <option value="INBOX_DRAFT">Черновик (Inbox)</option>
                      <option value="DIRECT_POST">Прямой пост</option>
                    </select>
                  </div>
                  <div className="text-[11px] text-zinc-500">
                    {acc.tiktok_publish_mode === "INBOX_DRAFT"
                      ? "API черновиков отправляет только видео; подпись и #теги вставляются в TikTok."
                      : "Прямой пост передаёт описание и #теги автоматически."}
                  </div>
                </div>
              )}
            </div>
          ))
        )}
      </div>

      {/* Block / Clip Queue Scheduler */}
      <div className="space-y-4 rounded-2xl border border-white/[0.08] bg-[#121215] p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex items-center gap-2 font-semibold text-zinc-100">
            <CalendarClock className="h-4 w-4 text-zinc-300" />
            Поставить в очередь
          </div>

          <div className="flex rounded-xl border border-white/[0.08] bg-[#09090B] p-1">
            <button
              type="button"
              onClick={() => setPickMode("blocks")}
              className={`rounded-lg px-3 py-1 text-xs font-medium transition ${
                pickMode === "blocks" ? "bg-zinc-100 text-zinc-950" : "text-zinc-400"
              }`}
            >
              Целыми блоками ({blocks.length})
            </button>
            <button
              type="button"
              onClick={() => setPickMode("clips")}
              className={`rounded-lg px-3 py-1 text-xs font-medium transition ${
                pickMode === "clips" ? "bg-zinc-100 text-zinc-950" : "text-zinc-400"
              }`}
            >
              Отдельными кусками ({readyClips.length})
            </button>
          </div>
        </div>

        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <div className="mb-1.5 text-xs text-zinc-400">
              {pickMode === "blocks" ? "Выберите блоки для очереди" : "Выберите отдельные фрагменты"}
            </div>
            <div className="max-h-40 space-y-1.5 overflow-y-auto rounded-xl border border-white/10 bg-[#09090B] p-2.5">
              {pickMode === "blocks" ? (
                blocks.length === 0 ? (
                  <div className="py-3 text-center text-xs text-zinc-500">Нет готовых блоков</div>
                ) : (
                  blocks.map((b) => {
                    const checked = b.clips.every((c) => selectedClips.includes(c.id));
                    return (
                      <label
                        key={b.id}
                        className="flex cursor-pointer items-center justify-between gap-2 rounded-lg px-2 py-1 text-xs text-zinc-200 hover:bg-zinc-900"
                      >
                        <span className="flex min-w-0 items-center gap-2">
                          <input
                            type="checkbox"
                            checked={checked}
                            onChange={() => toggleBlock(b.clips)}
                            className="accent-zinc-100"
                          />
                          <Layers className="h-3.5 w-3.5 shrink-0 text-zinc-400" />
                          <span className="truncate">{b.label}</span>
                        </span>
                        <span className="shrink-0 font-mono text-[11px] text-zinc-400">
                          {b.clips.length} ч.
                        </span>
                      </label>
                    );
                  })
                )
              ) : readyClips.length === 0 ? (
                <div className="py-3 text-center text-xs text-zinc-500">Нет готовых кусков</div>
              ) : (
                readyClips.map((c) => (
                  <label
                    key={c.id}
                    className="flex cursor-pointer items-center gap-2 rounded-lg px-2 py-1 text-xs text-zinc-300 hover:bg-zinc-900"
                  >
                    <input
                      type="checkbox"
                      checked={selectedClips.includes(c.id)}
                      onChange={() =>
                        setSelectedClips((prev) =>
                          prev.includes(c.id) ? prev.filter((x) => x !== c.id) : [...prev, c.id],
                        )
                      }
                      className="accent-zinc-100"
                    />
                    <span className="truncate">{c.title}</span>
                  </label>
                ))
              )}
            </div>
          </div>

          <div>
            <div className="mb-1.5 text-xs text-zinc-400">Целевые аккаунты</div>
            <div className="max-h-40 space-y-1.5 overflow-y-auto rounded-xl border border-white/10 bg-[#09090B] p-2.5">
              {accounts.map((a) => (
                <label key={a.id} className="flex items-center gap-2 rounded-lg px-2 py-1 text-xs text-zinc-300 hover:bg-zinc-900">
                  <input
                    type="checkbox"
                    checked={selectedAccounts.includes(a.id)}
                    onChange={() =>
                      setSelectedAccounts((prev) =>
                        prev.includes(a.id) ? prev.filter((x) => x !== a.id) : [...prev, a.id],
                      )
                    }
                    className="accent-zinc-100"
                  />
                  <span>
                    {a.platform.toUpperCase()}: {a.account_name}
                  </span>
                </label>
              ))}
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-3 border-t border-white/[0.06] pt-3">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-xs text-zinc-400">Шаг (мин):</span>
            <input
              type="number"
              min={1}
              max={10080}
              value={intervalMinutes}
              onChange={(e) => setIntervalMinutes(Number(e.target.value))}
              className="w-20 rounded-lg border border-white/10 bg-[#09090B] px-2 py-1 text-xs text-zinc-100"
            />
            {INTERVAL_PRESETS.map((p) => (
              <button
                key={p.minutes}
                type="button"
                onClick={() => setIntervalMinutes(p.minutes)}
                className={`rounded-md border px-2 py-0.5 text-[11px] ${
                  intervalMinutes === p.minutes
                    ? "border-white/30 bg-zinc-800 text-zinc-100"
                    : "border-white/10 bg-[#09090B] text-zinc-400"
                }`}
              >
                {p.label}
              </button>
            ))}
          </div>

          <label className="flex items-center gap-1.5 text-xs text-zinc-400">
            Пауза между блоками (мин):
            <input
              type="number"
              min={0}
              max={10080}
              value={blockGapMinutes}
              onChange={(e) => setBlockGapMinutes(Number(e.target.value))}
              className="w-20 rounded-lg border border-white/10 bg-[#09090B] px-2 py-1 text-xs text-zinc-100"
            />
          </label>

          <label className="flex items-center gap-1.5 text-xs text-zinc-400">
            Видимость:
            <select
              value={privacyStatus}
              onChange={(e) => setPrivacyStatus(e.target.value)}
              className="rounded-lg border border-white/10 bg-[#09090B] px-2 py-1 text-xs text-zinc-100"
            >
              <option value="public">Публично</option>
              <option value="private">Приватно / SELF_ONLY</option>
              <option value="unlisted">По ссылке (YT)</option>
            </select>
          </label>

          <label className="flex items-center gap-1.5 text-xs text-zinc-400">
            Старт:
            <input
              type="datetime-local"
              value={startAt}
              onChange={(e) => setStartAt(e.target.value)}
              className="rounded-lg border border-white/10 bg-[#09090B] px-2 py-1 text-xs text-zinc-100"
            />
          </label>

          <button
            type="button"
            disabled={selectedClips.length === 0 || selectedAccounts.length === 0}
            onClick={handleBatch}
            className="ml-auto rounded-xl bg-zinc-100 px-4 py-2 text-xs font-semibold text-zinc-950 hover:bg-white disabled:opacity-40"
          >
            Запланировать ({selectedClips.length * selectedAccounts.length})
          </button>
        </div>
      </div>

      {/* Drag-and-Drop Queue + Live 9:16 Preview */}
      <div className="grid gap-6 xl:grid-cols-[1fr_300px]">
        <div className="overflow-hidden rounded-2xl border border-white/[0.08] bg-[#121215]">
          <div className="flex items-center justify-between border-b border-white/[0.06] px-5 py-3">
            <span className="text-sm font-semibold text-zinc-100">Очередь публикаций ({publications.length})</span>
            <span className="text-[11px] text-zinc-400">Перетаскивайте строки ⠿ для смены порядка</span>
          </div>
          <div className="divide-y divide-white/[0.06]">
            {publications.length === 0 ? (
              <div className="p-8 text-center text-sm text-zinc-500">Очередь пуста</div>
            ) : (
              publications.map((job) => {
                const isSelected = previewJob?.id === job.id;
                const isDragOver = dragOverJobId === job.id && draggedJobId !== job.id;
                return (
                  <div
                    key={job.id}
                    draggable={job.status === "scheduled"}
                    onDragStart={() => setDraggedJobId(job.id)}
                    onDragOver={(e) => {
                      if (job.status === "scheduled") {
                        e.preventDefault();
                        setDragOverJobId(job.id);
                      }
                    }}
                    onDragLeave={() => {
                      if (dragOverJobId === job.id) setDragOverJobId(null);
                    }}
                    onDrop={(e) => {
                      e.preventDefault();
                      void handleDropOnJob(job.id);
                    }}
                    onDragEnd={() => {
                      setDraggedJobId(null);
                      setDragOverJobId(null);
                    }}
                    onClick={() => setPreviewJobId(job.id)}
                    className={`cursor-pointer px-4 py-3 text-xs transition ${
                      isDragOver
                        ? "bg-zinc-800/90 ring-1 ring-inset ring-zinc-300"
                        : isSelected
                          ? "bg-zinc-900/90"
                          : "hover:bg-zinc-900/50"
                    }`}
                  >
                    <div className="flex flex-wrap items-center justify-between gap-3">
                      <div className="flex min-w-0 flex-1 items-center gap-3">
                        <span
                          className={`shrink-0 ${
                            job.status === "scheduled" ? "cursor-grab text-zinc-400" : "text-zinc-700"
                          }`}
                          title="Перетащить"
                        >
                          <GripVertical className="h-4 w-4" />
                        </span>

                        {job.clip_thumbnail_url ? (
                          <img
                            src={mediaUrl(job.clip_thumbnail_url)}
                            alt={job.title}
                            className="h-14 w-8 shrink-0 rounded-md border border-white/10 bg-zinc-950 object-cover"
                          />
                        ) : (
                          <div className="flex h-14 w-8 shrink-0 items-center justify-center rounded-md border border-white/10 bg-zinc-950 text-zinc-600">
                            <Film className="h-3.5 w-3.5" />
                          </div>
                        )}

                        <div className="min-w-0 flex-1">
                          <div className="truncate font-medium text-zinc-100">
                            [{job.platform.toUpperCase()}] {job.title}
                          </div>
                          {job.description && (
                            <div className="mt-0.5 line-clamp-1 text-[11px] text-zinc-400">{job.description}</div>
                          )}
                          <div className="mt-1 flex flex-wrap items-center gap-2 text-zinc-400">
                            <span className="rounded bg-zinc-800 px-1.5 py-0.5 font-mono text-[10px] text-zinc-200">
                              {job.status}
                            </span>
                            {job.clip_duration_sec && (
                              <span className="font-mono text-[10px] text-zinc-500">{job.clip_duration_sec}с</span>
                            )}
                            {job.status === "scheduled" ? (
                              <input
                                type="datetime-local"
                                value={toDatetimeLocalValue(job.scheduled_at)}
                                onClick={(e) => e.stopPropagation()}
                                onChange={(e) => {
                                  if (e.target.value) {
                                    void onUpdateJob(job.id, { scheduled_at: new Date(e.target.value).toISOString() });
                                  }
                                }}
                                className="rounded border border-white/10 bg-[#09090B] px-2 py-0.5 text-[11px] text-zinc-200"
                              />
                            ) : (
                              job.scheduled_at && <span>{new Date(job.scheduled_at).toLocaleString()}</span>
                            )}
                          </div>
                        </div>
                      </div>

                      <div className="flex items-center gap-1" onClick={(e) => e.stopPropagation()}>
                        {job.remote_url && (
                          <a
                            href={job.remote_url}
                            target="_blank"
                            rel="noreferrer"
                            className="flex items-center gap-1 rounded-lg border border-white/10 px-2 py-1 text-zinc-200"
                          >
                            <ExternalLink className="h-3 w-3" />
                          </a>
                        )}
                        <button
                          type="button"
                          onClick={() => openEditDrawer(job)}
                          title="Редактировать описание и теги"
                          className="rounded-lg border border-white/10 p-1 text-zinc-300 hover:bg-zinc-800"
                        >
                          <Pencil className="h-3.5 w-3.5" />
                        </button>
                        {job.status === "scheduled" && (
                          <>
                            <button
                              type="button"
                              onClick={() => void moveScheduled(job.id, -1)}
                              title="Выше в очереди"
                              className="rounded-lg border border-white/10 p-1 text-zinc-300 hover:bg-zinc-800"
                            >
                              <ArrowUp className="h-3.5 w-3.5" />
                            </button>
                            <button
                              type="button"
                              onClick={() => void moveScheduled(job.id, 1)}
                              title="Ниже в очереди"
                              className="rounded-lg border border-white/10 p-1 text-zinc-300 hover:bg-zinc-800"
                            >
                              <ArrowDown className="h-3.5 w-3.5" />
                            </button>
                            <button
                              type="button"
                              onClick={() => onPublishNow(job.id)}
                              className="flex items-center gap-1 rounded-lg bg-zinc-100 px-2.5 py-1 font-medium text-zinc-950 hover:bg-white"
                            >
                              <Send className="h-3 w-3" />
                              Сейчас
                            </button>
                            <button
                              type="button"
                              onClick={() => onCancelJob(job.id)}
                              title="Отменить"
                              className="rounded-lg border border-white/10 bg-[#09090B] p-1 text-zinc-300"
                            >
                              <XCircle className="h-3.5 w-3.5" />
                            </button>
                          </>
                        )}
                        {job.status === "failed" && (
                          <button
                            type="button"
                            onClick={() => onRetryJob(job.id)}
                            className="flex items-center gap-1 rounded-lg border border-white/10 bg-zinc-800 px-2.5 py-1 text-zinc-200"
                          >
                            <RefreshCw className="h-3 w-3" />
                            Повтор
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => void onDeleteJob(job.id)}
                          title="Удалить из очереди"
                          className="rounded-lg p-1 text-zinc-500 hover:text-rose-300"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    </div>

                    {editingJobId === job.id && (
                      <div
                        className="mt-3 space-y-2 rounded-xl border border-white/10 bg-[#09090B] p-3"
                        onClick={(e) => e.stopPropagation()}
                      >
                        <textarea
                          rows={2}
                          value={editDesc}
                          onChange={(e) => setEditDesc(e.target.value)}
                          placeholder="Описание для публикации..."
                          className="w-full rounded-lg border border-white/10 bg-[#121215] px-2.5 py-1.5 text-xs text-zinc-100"
                        />
                        <div className="flex gap-2">
                          <input
                            value={editTagsText}
                            onChange={(e) => setEditTagsText(e.target.value)}
                            placeholder="#shorts, #vpn, #интерны"
                            className="flex-1 rounded-lg border border-white/10 bg-[#121215] px-2.5 py-1 text-xs text-zinc-100"
                          />
                          <button
                            type="button"
                            onClick={() => void saveEditDrawer(job.id)}
                            className="rounded-lg bg-zinc-100 px-3 py-1 text-xs font-semibold text-zinc-950 hover:bg-white"
                          >
                            Сохранить
                          </button>
                        </div>
                      </div>
                    )}
                  </div>
                );
              })
            )}
          </div>
        </div>

        {/* Queue 9:16 Preview Panel */}
        <div className="rounded-2xl border border-white/[0.08] bg-[#121215] p-4">
          <div className="mb-3 text-xs font-semibold uppercase tracking-wider text-zinc-400">
            Предпоказ превью очереди
          </div>
          {!previewJob ? (
            <div className="flex h-[420px] items-center justify-center rounded-2xl border border-dashed border-white/10 bg-[#09090B] p-4 text-center text-xs text-zinc-500">
              Нажмите на элемент очереди слева для просмотра видео, описания и тегов.
            </div>
          ) : (
            <div className="space-y-3">
              <div className="relative mx-auto h-[440px] w-[248px] overflow-hidden rounded-[1.8rem] border-4 border-zinc-800 bg-black">
                {previewJob.clip_media_url ? (
                  <video
                    key={previewJob.id}
                    src={mediaUrl(previewJob.clip_media_url)}
                    poster={previewJob.clip_thumbnail_url ? mediaUrl(previewJob.clip_thumbnail_url) : undefined}
                    controls
                    playsInline
                    className="h-full w-full object-cover"
                  />
                ) : previewJob.clip_thumbnail_url ? (
                  <img
                    src={mediaUrl(previewJob.clip_thumbnail_url)}
                    alt={previewJob.title}
                    className="h-full w-full object-cover"
                  />
                ) : (
                  <div className="flex h-full items-center justify-center px-4 text-center text-xs text-zinc-500">
                    Медиафайл очищен или ещё рендерится
                  </div>
                )}
              </div>
              <div className="space-y-1.5 text-xs">
                <div className="font-semibold text-zinc-100">{previewJob.title}</div>
                {previewJob.description && (
                  <div className="whitespace-pre-line text-[11px] text-zinc-300">{previewJob.description}</div>
                )}
                {previewJob.tags_json.length > 0 && (
                  <div className="flex flex-wrap gap-1 pt-1">
                    {previewJob.tags_json.map((tag) => (
                      <span key={tag} className="rounded bg-zinc-800 px-1.5 py-0.5 text-[10px] text-zinc-300">
                        {tag}
                      </span>
                    ))}
                  </div>
                )}
                <button
                  type="button"
                  onClick={async () => {
                    const body = (previewJob.description || previewJob.title || "").trim();
                    const tagLine = (previewJob.tags_json || [])
                      .map((t) => (t.startsWith("#") ? t : `#${t}`))
                      .join(" ");
                    const text = body && tagLine ? `${body}\n\n${tagLine}` : body || tagLine;
                    try {
                      if (navigator.clipboard?.writeText) {
                        await navigator.clipboard.writeText(text);
                      }
                      setCopiedPreview(true);
                      window.setTimeout(() => setCopiedPreview(false), 2000);
                    } catch {
                      // ignore clipboard permission errors
                    }
                  }}
                  className="mt-2 inline-flex items-center gap-1.5 rounded-lg border border-white/10 bg-zinc-900 px-2.5 py-1.5 text-[11px] text-zinc-200 hover:bg-zinc-800"
                >
                  {copiedPreview ? (
                    <Check className="h-3.5 w-3.5 text-emerald-400" />
                  ) : (
                    <Copy className="h-3.5 w-3.5" />
                  )}
                  {copiedPreview ? "Скопировано!" : "Скопировать описание и теги"}
                </button>
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
