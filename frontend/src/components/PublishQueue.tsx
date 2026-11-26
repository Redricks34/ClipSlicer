import { useEffect, useMemo, useState } from "react";
import {
  ArrowDown,
  ArrowUp,
  CalendarClock,
  ExternalLink,
  Layers,
  Link2,
  RefreshCw,
  Send,
  Trash2,
  XCircle,
} from "lucide-react";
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
    startAt?: string | null;
  }) => Promise<void>;
  onReorderJobs: (jobIds: string[]) => Promise<void>;
  onUpdateJobSchedule: (jobId: string, scheduledAt: string) => Promise<void>;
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
  onUpdateJobSchedule,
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
  const [startAt, setStartAt] = useState("");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (preselectedClipIds && preselectedClipIds.length > 0) {
      setSelectedClips(preselectedClipIds);
    }
  }, [preselectedClipIds]);

  const handleBatch = async () => {
    setError(null);
    try {
      await onBatchSchedule({
        clipIds: selectedClips,
        accountIds: selectedAccounts,
        intervalMinutes,
        blockGapMinutes,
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

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-zinc-100">Подключённые аккаунты TikTok и YouTube</h2>
          <p className="text-sm text-zinc-400">
            Настройка очереди публикаций по блокам и отдельным кускам. Готовые файлы очищаются после отправки автоматически.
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
                <div className="mt-3 flex items-center justify-between border-t border-white/[0.06] pt-3 text-xs">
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
            Очередь публикаций: блоки и отдельные фрагменты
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

        {/* Intervals & start */}
        <div className="flex flex-wrap items-center gap-3 border-t border-white/[0.06] pt-3">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-xs text-zinc-400">Шаг между частями (мин):</span>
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

      {/* Queue list */}
      <div className="overflow-hidden rounded-2xl border border-white/[0.08] bg-[#121215]">
        <div className="border-b border-white/[0.06] px-5 py-3 text-sm font-semibold text-zinc-100">
          Очередь публикаций ({publications.length})
        </div>
        <div className="divide-y divide-white/[0.06]">
          {publications.length === 0 ? (
            <div className="p-6 text-center text-sm text-zinc-500">Очередь пуста</div>
          ) : (
            publications.map((job) => (
              <div key={job.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 text-xs">
                <div className="min-w-0 flex-1">
                  <div className="truncate font-medium text-zinc-100">
                    [{job.platform.toUpperCase()}] {job.title}
                  </div>
                  <div className="mt-0.5 flex flex-wrap items-center gap-2 text-zinc-400">
                    <span className="font-mono text-zinc-300">{job.status}</span>
                    {job.status === "scheduled" ? (
                      <input
                        type="datetime-local"
                        value={toDatetimeLocalValue(job.scheduled_at)}
                        onChange={(e) => {
                          if (e.target.value) {
                            void onUpdateJobSchedule(job.id, new Date(e.target.value).toISOString());
                          }
                        }}
                        className="rounded border border-white/10 bg-[#09090B] px-2 py-0.5 text-[11px] text-zinc-200"
                      />
                    ) : (
                      job.scheduled_at && <span>{new Date(job.scheduled_at).toLocaleString()}</span>
                    )}
                    {job.error_message && <span className="text-rose-300">{job.error_message}</span>}
                  </div>
                </div>

                <div className="flex items-center gap-1.5">
                  {job.remote_url && (
                    <a
                      href={job.remote_url}
                      target="_blank"
                      rel="noreferrer"
                      className="flex items-center gap-1 rounded-lg border border-white/10 px-2.5 py-1 text-zinc-200"
                    >
                      <ExternalLink className="h-3 w-3" />
                      Открыть
                    </a>
                  )}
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
                        className="flex items-center gap-1 rounded-lg border border-white/10 bg-[#09090B] px-2.5 py-1 text-zinc-300"
                      >
                        <XCircle className="h-3 w-3" />
                        Отмена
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
            ))
          )}
        </div>
      </div>
    </div>
  );
}
