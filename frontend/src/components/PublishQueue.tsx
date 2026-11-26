import { useState } from "react";
import { CalendarClock, ExternalLink, Link2, RefreshCw, Send, Trash2, XCircle } from "lucide-react";
import type { Project, PublicationJob, SocialAccount } from "../types";

interface PublishQueueProps {
  accounts: SocialAccount[];
  publications: PublicationJob[];
  projects: Project[];
  onConnectYoutube: () => Promise<void>;
  onConnectTiktok: () => Promise<void>;
  onToggleTiktokMode: (accountId: string, mode: "INBOX_DRAFT" | "DIRECT_POST") => Promise<void>;
  onDeleteAccount: (accountId: string) => Promise<void>;
  onBatchSchedule: (clipIds: string[], accountIds: string[], intervalHours: number) => Promise<void>;
  onPublishNow: (jobId: string) => Promise<void>;
  onCancelJob: (jobId: string) => Promise<void>;
  onRetryJob: (jobId: string) => Promise<void>;
}

export function PublishQueue({
  accounts,
  publications,
  projects,
  onConnectYoutube,
  onConnectTiktok,
  onToggleTiktokMode,
  onDeleteAccount,
  onBatchSchedule,
  onPublishNow,
  onCancelJob,
  onRetryJob,
}: PublishQueueProps) {
  const readyClips = projects.flatMap((p) => p.clips.filter((c) => c.status === "ready"));
  const [selectedClips, setSelectedClips] = useState<string[]>([]);
  const [selectedAccounts, setSelectedAccounts] = useState<string[]>([]);
  const [intervalHours, setIntervalHours] = useState(3);
  const [error, setError] = useState<string | null>(null);

  const handleBatch = async () => {
    setError(null);
    try {
      await onBatchSchedule(selectedClips, selectedAccounts, intervalHours);
      setSelectedClips([]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка планирования");
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-white">Подключённые аккаунты TikTok и YouTube</h2>
          <p className="text-sm text-slate-400">
            Авторизация через официальные OAuth2 API, хранение токенов в зашифрованном виде и автопостинг по расписанию.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => onConnectYoutube().catch((e) => setError(e.message))}
            className="flex items-center gap-2 rounded-xl bg-rose-600 px-4 py-2 text-sm font-semibold text-white hover:bg-rose-500"
          >
            <Link2 className="h-4 w-4" />
            Подключить YouTube
          </button>
          <button
            type="button"
            onClick={() => onConnectTiktok().catch((e) => setError(e.message))}
            className="flex items-center gap-2 rounded-xl bg-slate-100 px-4 py-2 text-sm font-semibold text-slate-950 hover:bg-white"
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
          <div className="col-span-full rounded-2xl border border-dashed border-slate-800 p-6 text-center text-sm text-slate-500">
            Аккаунты не подключены. Настройте OAuth-ключи в разделе «Настройки» и нажмите кнопку подключения.
          </div>
        ) : (
          accounts.map((acc) => (
            <div key={acc.id} className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
              <div className="flex items-start justify-between gap-2">
                <div>
                  <span className="rounded-md bg-slate-800 px-2 py-0.5 text-[10px] font-bold uppercase text-cyan-300">
                    {acc.platform}
                  </span>
                  <div className="mt-1.5 font-semibold text-white">{acc.account_name}</div>
                  <div className="text-xs text-slate-500">ID: {acc.external_id}</div>
                </div>
                <button
                  type="button"
                  onClick={() => onDeleteAccount(acc.id)}
                  className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-500/15 hover:text-rose-300"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
              {acc.platform === "tiktok" && (
                <div className="mt-3 flex items-center justify-between border-t border-slate-800 pt-3 text-xs">
                  <span className="text-slate-400">Режим TikTok:</span>
                  <select
                    value={acc.tiktok_publish_mode}
                    onChange={(e) =>
                      onToggleTiktokMode(acc.id, e.target.value as "INBOX_DRAFT" | "DIRECT_POST")
                    }
                    className="rounded-lg border border-slate-700 bg-slate-950 px-2 py-1 text-white"
                  >
                    <option value="INBOX_DRAFT">Черновик (Inbox)</option>
                    <option value="DIRECT_POST">Прямой пост (Direct)</option>
                  </select>
                </div>
              )}
            </div>
          ))
        )}
      </div>

      {/* Batch scheduler */}
      <div className="space-y-3 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
        <div className="flex items-center gap-2 font-semibold text-white">
          <CalendarClock className="h-4 w-4 text-cyan-400" />
          Пакетное планирование клипов по интервалу
        </div>
        <div className="grid gap-4 md:grid-cols-2">
          <div>
            <div className="mb-1.5 text-xs text-slate-400">Готовые клипы ({readyClips.length})</div>
            <div className="max-h-32 space-y-1 overflow-y-auto rounded-xl border border-slate-800 bg-slate-950 p-2">
              {readyClips.map((c) => (
                <label key={c.id} className="flex items-center gap-2 text-xs text-slate-300">
                  <input
                    type="checkbox"
                    checked={selectedClips.includes(c.id)}
                    onChange={() =>
                      setSelectedClips((prev) =>
                        prev.includes(c.id) ? prev.filter((x) => x !== c.id) : [...prev, c.id],
                      )
                    }
                  />
                  <span className="truncate">{c.title}</span>
                </label>
              ))}
            </div>
          </div>
          <div>
            <div className="mb-1.5 text-xs text-slate-400">Целевые аккаунты</div>
            <div className="max-h-32 space-y-1 overflow-y-auto rounded-xl border border-slate-800 bg-slate-950 p-2">
              {accounts.map((a) => (
                <label key={a.id} className="flex items-center gap-2 text-xs text-slate-300">
                  <input
                    type="checkbox"
                    checked={selectedAccounts.includes(a.id)}
                    onChange={() =>
                      setSelectedAccounts((prev) =>
                        prev.includes(a.id) ? prev.filter((x) => x !== a.id) : [...prev, a.id],
                      )
                    }
                  />
                  <span>{a.platform.toUpperCase()}: {a.account_name}</span>
                </label>
              ))}
            </div>
          </div>
        </div>
        <div className="flex items-center gap-3">
          <label className="flex items-center gap-2 text-xs text-slate-300">
            Интервал между постами (часов):
            <input
              type="number"
              min={1}
              max={72}
              value={intervalHours}
              onChange={(e) => setIntervalHours(Number(e.target.value))}
              className="w-16 rounded-lg border border-slate-700 bg-slate-950 px-2 py-1 text-white"
            />
          </label>
          <button
            type="button"
            disabled={selectedClips.length === 0 || selectedAccounts.length === 0}
            onClick={handleBatch}
            className="rounded-xl bg-cyan-500 px-4 py-2 text-xs font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-40"
          >
            Запланировать серию ({selectedClips.length * selectedAccounts.length})
          </button>
        </div>
      </div>

      {/* Queue table */}
      <div className="overflow-hidden rounded-2xl border border-slate-800 bg-slate-900/60">
        <div className="border-b border-slate-800 px-5 py-3 text-sm font-semibold text-white">
          Очередь публикаций ({publications.length})
        </div>
        <div className="divide-y divide-slate-800/80">
          {publications.length === 0 ? (
            <div className="p-6 text-center text-sm text-slate-500">Очередь пуста</div>
          ) : (
            publications.map((job) => (
              <div key={job.id} className="flex flex-wrap items-center justify-between gap-3 px-5 py-3 text-xs">
                <div>
                  <div className="font-semibold text-white">
                    [{job.platform.toUpperCase()}] {job.title}
                  </div>
                  <div className="text-slate-400">
                    Статус: <span className="text-cyan-300">{job.status}</span>
                    {job.scheduled_at && ` · План: ${new Date(job.scheduled_at).toLocaleString()}`}
                    {job.error_message && <span className="ml-2 text-rose-300">{job.error_message}</span>}
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  {job.remote_url && (
                    <a
                      href={job.remote_url}
                      target="_blank"
                      rel="noreferrer"
                      className="flex items-center gap-1 rounded-lg border border-slate-700 px-2.5 py-1 text-emerald-300"
                    >
                      <ExternalLink className="h-3 w-3" />
                      Открыть
                    </a>
                  )}
                  {job.status === "scheduled" && (
                    <>
                      <button
                        type="button"
                        onClick={() => onPublishNow(job.id)}
                        className="flex items-center gap-1 rounded-lg bg-emerald-500/20 px-2.5 py-1 text-emerald-300 hover:bg-emerald-500/30"
                      >
                        <Send className="h-3 w-3" />
                        Сейчас
                      </button>
                      <button
                        type="button"
                        onClick={() => onCancelJob(job.id)}
                        className="flex items-center gap-1 rounded-lg bg-slate-800 px-2.5 py-1 text-slate-300"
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
                      className="flex items-center gap-1 rounded-lg bg-amber-500/20 px-2.5 py-1 text-amber-300"
                    >
                      <RefreshCw className="h-3 w-3" />
                      Повтор
                    </button>
                  )}
                </div>
              </div>
            ))
          )}
        </div>
      </div>
    </div>
  );
}
