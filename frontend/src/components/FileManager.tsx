import { useCallback, useEffect, useMemo, useState } from "react";
import { RefreshCw, Sparkles, Trash2 } from "lucide-react";
import { api } from "../api/client";
import type { StorageFileItem, StorageSummary } from "../types";

function formatBytes(bytes: number): string {
  if (!bytes || bytes <= 0) return "0 МБ";
  const gb = bytes / (1024 * 1024 * 1024);
  if (gb >= 1) return `${gb.toFixed(2)} ГБ`;
  const mb = bytes / (1024 * 1024);
  if (mb >= 1) return `${mb.toFixed(1)} МБ`;
  return `${Math.max(1, Math.round(bytes / 1024))} КБ`;
}

const CATEGORY_LABELS: Record<StorageFileItem["category"], string> = {
  clips: "Фрагменты",
  uploads: "Исходники",
  banners: "Баннеры",
  temp: "Временные",
};

export function FileManager() {
  const [summary, setSummary] = useState<StorageSummary | null>(null);
  const [category, setCategory] = useState<"all" | StorageFileItem["category"]>("all");
  const [search, setSearch] = useState("");
  const [selected, setSelected] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const loadFiles = useCallback(async () => {
    setBusy(true);
    try {
      const data = await api.listFiles();
      setSummary(data);
    } finally {
      setBusy(false);
    }
  }, []);

  useEffect(() => {
    void loadFiles();
  }, [loadFiles]);

  const filteredItems = useMemo(() => {
    if (!summary) return [];
    return summary.items.filter((item) => {
      if (category !== "all" && item.category !== category) return false;
      if (search.trim()) {
        const q = search.toLowerCase();
        const hay = `${item.name} ${item.clip_title || ""} ${item.project_title || ""}`.toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }, [summary, category, search]);

  const handleDelete = async (paths: string[]) => {
    if (paths.length === 0) return;
    setBusy(true);
    setNotice(null);
    try {
      const res = await api.deleteFiles(paths, false);
      setSelected((prev) => prev.filter((p) => !paths.includes(p)));
      setNotice(`Удалено файлов: ${res.deleted_count} · освобождено ${formatBytes(res.freed_bytes)}`);
      await loadFiles();
    } finally {
      setBusy(false);
    }
  };

  const handleCleanupOrphans = async () => {
    setBusy(true);
    setNotice(null);
    try {
      const res = await api.cleanupOrphans();
      setNotice(`Очищено временных/сиротских файлов: ${res.deleted_count} (${formatBytes(res.freed_bytes)})`);
      await loadFiles();
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-zinc-100">Файловый менеджер и память</h2>
          <p className="text-sm text-zinc-400">
            Просмотр и ручное удаление готовых фрагментов, исходных видео и временного кэша.
          </p>
        </div>
        <div className="flex flex-wrap gap-2">
          <button
            type="button"
            onClick={() => void loadFiles()}
            disabled={busy}
            className="flex items-center gap-1.5 rounded-xl border border-white/10 bg-zinc-900 px-3.5 py-2 text-xs font-medium text-zinc-200 hover:bg-zinc-800"
          >
            <RefreshCw className="h-3.5 w-3.5" />
            Обновить
          </button>
          <button
            type="button"
            onClick={() => void handleCleanupOrphans()}
            disabled={busy}
            className="flex items-center gap-1.5 rounded-xl border border-white/10 bg-zinc-900 px-3.5 py-2 text-xs font-medium text-zinc-200 hover:bg-zinc-800"
          >
            <Sparkles className="h-3.5 w-3.5" />
            Очистить кэш / лишнее
          </button>
          {selected.length > 0 && (
            <button
              type="button"
              onClick={() => void handleDelete(selected)}
              disabled={busy}
              className="flex items-center gap-1.5 rounded-xl bg-zinc-100 px-3.5 py-2 text-xs font-semibold text-zinc-950 hover:bg-white"
            >
              <Trash2 className="h-3.5 w-3.5" />
              Удалить выбранные ({selected.length})
            </button>
          )}
        </div>
      </div>

      {notice && (
        <div className="rounded-xl border border-white/15 bg-zinc-900 px-4 py-2.5 text-xs text-zinc-200">
          {notice}
        </div>
      )}

      {/* Storage summary cards */}
      {summary && (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
          <div className="rounded-2xl border border-white/[0.08] bg-[#121215] p-4">
            <div className="text-xs text-zinc-400">Всего в хранилище</div>
            <div className="mt-1 text-lg font-semibold text-zinc-100">{formatBytes(summary.total_bytes)}</div>
          </div>
          <div className="rounded-2xl border border-white/[0.08] bg-[#121215] p-4">
            <div className="text-xs text-zinc-400">Фрагменты клипов</div>
            <div className="mt-1 text-lg font-semibold text-zinc-100">{formatBytes(summary.clips_bytes)}</div>
          </div>
          <div className="rounded-2xl border border-white/[0.08] bg-[#121215] p-4">
            <div className="text-xs text-zinc-400">Исходные видео</div>
            <div className="mt-1 text-lg font-semibold text-zinc-100">{formatBytes(summary.uploads_bytes)}</div>
          </div>
          <div className="rounded-2xl border border-white/[0.08] bg-[#121215] p-4">
            <div className="text-xs text-zinc-400">Баннеры</div>
            <div className="mt-1 text-lg font-semibold text-zinc-100">{formatBytes(summary.banners_bytes)}</div>
          </div>
          <div className="rounded-2xl border border-white/[0.08] bg-[#121215] p-4">
            <div className="text-xs text-zinc-400">Свободно на диске</div>
            <div className="mt-1 text-lg font-semibold text-zinc-100">{formatBytes(summary.free_disk_bytes)}</div>
          </div>
        </div>
      )}

      {/* Filters */}
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex flex-wrap gap-1 rounded-xl border border-white/[0.08] bg-[#121215] p-1">
          {(["all", "clips", "uploads", "banners", "temp"] as const).map((cat) => (
            <button
              key={cat}
              type="button"
              onClick={() => setCategory(cat)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                category === cat ? "bg-zinc-100 text-zinc-950" : "text-zinc-400 hover:text-zinc-100"
              }`}
            >
              {cat === "all" ? "Все" : CATEGORY_LABELS[cat]}
            </button>
          ))}
        </div>

        <input
          value={search}
          onChange={(e) => setSearch(e.target.value)}
          placeholder="Фильтр по названию..."
          className="w-64 rounded-xl border border-white/10 bg-[#09090B] px-3 py-1.5 text-xs text-zinc-100 placeholder:text-zinc-500 focus:border-zinc-400 focus:outline-none"
        />
      </div>

      {/* Files list */}
      <div className="overflow-hidden rounded-2xl border border-white/[0.08] bg-[#121215]">
        {filteredItems.length === 0 ? (
          <div className="p-8 text-center text-sm text-zinc-500">Файлы не найдены</div>
        ) : (
          <div className="divide-y divide-white/[0.06]">
            {filteredItems.map((item) => {
              const checked = selected.includes(item.relative_path);
              return (
                <div
                  key={item.relative_path}
                  className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 text-xs"
                >
                  <div className="flex min-w-0 flex-1 items-center gap-3">
                    <input
                      type="checkbox"
                      checked={checked}
                      onChange={() =>
                        setSelected((prev) =>
                          prev.includes(item.relative_path)
                            ? prev.filter((p) => p !== item.relative_path)
                            : [...prev, item.relative_path],
                        )
                      }
                      className="h-4 w-4 accent-zinc-100"
                    />
                    <div className="min-w-0">
                      <div className="truncate font-medium text-zinc-100">
                        {item.clip_title || item.project_title || item.name}
                      </div>
                      <div className="mt-0.5 flex flex-wrap items-center gap-2 text-[11px] text-zinc-400">
                        <span className="rounded bg-zinc-800 px-1.5 py-0.5 text-zinc-300">
                          {CATEGORY_LABELS[item.category]}
                        </span>
                        <span className="truncate font-mono text-zinc-500">{item.relative_path}</span>
                      </div>
                    </div>
                  </div>

                  <div className="flex items-center gap-3">
                    <span className="font-mono text-zinc-300">{formatBytes(item.size_bytes)}</span>
                    <button
                      type="button"
                      onClick={() => void handleDelete([item.relative_path])}
                      disabled={busy}
                      title="Удалить файл"
                      className="rounded-lg border border-white/10 p-1.5 text-zinc-400 hover:border-rose-500/40 hover:bg-rose-500/10 hover:text-rose-300"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              );
            })}
          </div>
        )}
      </div>
    </div>
  );
}
