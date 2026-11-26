import { useState } from "react";
import { Link2, Play, Upload } from "lucide-react";
import type { Banner, SocialAccount } from "../types";

interface ProjectCreatorProps {
  banners: Banner[];
  accounts: SocialAccount[];
  onCreateFromUrl: (payload: {
    title: string;
    source_url: string;
    crop_mode: string;
    subtitle_preset: string;
    language: string;
    max_clips: number;
    min_clip_sec: number;
    max_clip_sec: number;
    banner_id: string | null;
    autopilot_enabled: boolean;
    autopilot_account_ids: string[];
    autopilot_interval_hours: number;
  }) => Promise<void>;
  onCreateUpload: (formData: FormData) => Promise<void>;
}

export function ProjectCreator({ banners, accounts, onCreateFromUrl, onCreateUpload }: ProjectCreatorProps) {
  const [sourceMode, setSourceMode] = useState<"url" | "upload">("url");
  const [title, setTitle] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);
  const [cropMode, setCropMode] = useState<"cinema_blur" | "cinema_dark" | "smart_crop">("cinema_blur");
  const [subtitlePreset, setSubtitlePreset] = useState("viral_yellow");
  const [language, setLanguage] = useState("auto");
  const [maxClips, setMaxClips] = useState(5);
  const [minSec, setMinSec] = useState(15);
  const [maxSec, setMaxSec] = useState(55);
  const [bannerId, setBannerId] = useState<string>(banners[0]?.id || "");
  const [autopilotEnabled, setAutopilotEnabled] = useState(false);
  const [selectedAccounts, setSelectedAccounts] = useState<string[]>([]);
  const [intervalHours, setIntervalHours] = useState(3);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const toggleAccount = (id: string) => {
    setSelectedAccounts((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const effectiveBannerId = bannerId || banners[0]?.id || null;
      if (sourceMode === "url") {
        await onCreateFromUrl({
          title,
          source_url: sourceUrl,
          crop_mode: cropMode,
          subtitle_preset: subtitlePreset,
          language,
          max_clips: maxClips,
          min_clip_sec: minSec,
          max_clip_sec: maxSec,
          banner_id: effectiveBannerId,
          autopilot_enabled: autopilotEnabled,
          autopilot_account_ids: selectedAccounts,
          autopilot_interval_hours: intervalHours,
        });
        setSourceUrl("");
        setTitle("");
      } else {
        if (!file) throw new Error("Выберите видеофайл");
        const fd = new FormData();
        fd.append("file", file);
        fd.append("title", title);
        fd.append("crop_mode", cropMode);
        fd.append("subtitle_preset", subtitlePreset);
        fd.append("language", language);
        fd.append("max_clips", String(maxClips));
        fd.append("min_clip_sec", String(minSec));
        fd.append("max_clip_sec", String(maxSec));
        if (effectiveBannerId) fd.append("banner_id", effectiveBannerId);
        fd.append("autopilot_enabled", String(autopilotEnabled));
        fd.append("autopilot_account_ids", selectedAccounts.join(","));
        fd.append("autopilot_interval_hours", String(intervalHours));
        await onCreateUpload(fd);
        setFile(null);
        setTitle("");
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка создания проекта");
    } finally {
      setBusy(false);
    }
  };

  return (
    <form onSubmit={handleSubmit} className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h3 className="text-lg font-semibold text-white">Новая нарезка клипов</h3>
        <div className="flex rounded-xl border border-slate-800 bg-slate-950 p-1">
          <button
            type="button"
            onClick={() => setSourceMode("url")}
            className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium ${
              sourceMode === "url" ? "bg-cyan-500 text-slate-950" : "text-slate-300"
            }`}
          >
            <Link2 className="h-3.5 w-3.5" />
            По ссылке
          </button>
          <button
            type="button"
            onClick={() => setSourceMode("upload")}
            className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium ${
              sourceMode === "upload" ? "bg-cyan-500 text-slate-950" : "text-slate-300"
            }`}
          >
            <Upload className="h-3.5 w-3.5" />
            Видеофайл
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
          {error}
        </div>
      )}

      <div className="grid gap-4 md:grid-cols-2">
        <div>
          <label className="mb-1 block text-xs text-slate-300">Название проекта (необязательно)</label>
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Например: Нарезка фильма / Стрим"
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          />
        </div>

        {sourceMode === "url" ? (
          <div>
            <label className="mb-1 block text-xs text-slate-300">Ссылка на видео (YouTube, Twitch, Kick, прямая)</label>
            <input
              required
              value={sourceUrl}
              onChange={(e) => setSourceUrl(e.target.value)}
              placeholder="https://www.youtube.com/watch?v=..."
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            />
          </div>
        ) : (
          <div>
            <label className="mb-1 block text-xs text-slate-300">Файл фильма, мультфильма или стрима</label>
            <input
              type="file"
              accept="video/*"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="block w-full text-xs text-slate-300 file:mr-3 file:rounded-xl file:border-0 file:bg-slate-800 file:px-3 file:py-2 file:text-white"
            />
          </div>
        )}
      </div>

      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div>
          <label className="mb-1 block text-xs text-slate-300">Режим кадрирования 9:16</label>
          <select
            value={cropMode}
            onChange={(e) => setCropMode(e.target.value as typeof cropMode)}
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          >
            <option value="cinema_blur">Кино/мульт (размытый фон)</option>
            <option value="cinema_dark">Кино/мульт (тёмный фон)</option>
            <option value="smart_crop">Стрим/подкаст (умный кроп)</option>
          </select>
        </div>

        <div>
          <label className="mb-1 block text-xs text-slate-300">Верхний VPN-баннер</label>
          <select
            value={bannerId}
            onChange={(e) => setBannerId(e.target.value)}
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
          <label className="mb-1 block text-xs text-slate-300">Стиль караоке-субтитров</label>
          <select
            value={subtitlePreset}
            onChange={(e) => setSubtitlePreset(e.target.value)}
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          >
            <option value="viral_yellow">Вирусный жёлтый</option>
            <option value="neon_cyan">Неон-циан</option>
            <option value="clean_white">Чистый белый</option>
            <option value="bold_vpn">Дерзкий лайм</option>
          </select>
        </div>

        <div>
          <label className="mb-1 block text-xs text-slate-300">Язык и кол-во клипов</label>
          <div className="flex gap-2">
            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              className="w-1/2 rounded-xl border border-slate-700 bg-slate-950 px-2 py-2 text-sm text-white"
            >
              <option value="auto">Авто</option>
              <option value="ru">RU</option>
              <option value="en">EN</option>
            </select>
            <input
              type="number"
              min={1}
              max={20}
              value={maxClips}
              onChange={(e) => setMaxClips(Number(e.target.value))}
              title="Макс. клипов"
              className="w-1/2 rounded-xl border border-slate-700 bg-slate-950 px-2 py-2 text-sm text-white"
            />
          </div>
        </div>
      </div>

      <div className="flex flex-wrap items-center justify-between gap-4 rounded-xl border border-slate-800/80 bg-slate-950/60 p-3">
        <div className="flex flex-wrap items-center gap-4">
          <label className="flex items-center gap-2 text-xs font-medium text-slate-200">
            <input
              type="checkbox"
              checked={autopilotEnabled}
              onChange={(e) => setAutopilotEnabled(e.target.checked)}
              className="h-4 w-4 accent-cyan-400"
            />
            Автопилот публикации после рендера
          </label>
          {autopilotEnabled && (
            <>
              <div className="flex flex-wrap gap-2">
                {accounts.length === 0 ? (
                  <span className="text-xs text-amber-300">Сначала подключите аккаунт TikTok/YouTube</span>
                ) : (
                  accounts.map((acc) => (
                    <label key={acc.id} className="flex items-center gap-1.5 rounded-lg bg-slate-900 px-2 py-1 text-xs text-slate-300">
                      <input
                        type="checkbox"
                        checked={selectedAccounts.includes(acc.id)}
                        onChange={() => toggleAccount(acc.id)}
                      />
                      <span>{acc.platform.toUpperCase()}: {acc.account_name}</span>
                    </label>
                  ))
                )}
              </div>
              <label className="flex items-center gap-1.5 text-xs text-slate-400">
                Шаг (ч):
                <input
                  type="number"
                  min={1}
                  max={72}
                  value={intervalHours}
                  onChange={(e) => setIntervalHours(Number(e.target.value))}
                  className="w-14 rounded-lg border border-slate-700 bg-slate-900 px-2 py-1 text-white"
                />
              </label>
            </>
          )}
        </div>

        <div className="flex items-center gap-3 text-xs text-slate-400">
          <span>Длина (сек):</span>
          <input
            type="number"
            min={2}
            max={120}
            value={minSec}
            onChange={(e) => setMinSec(Number(e.target.value))}
            className="w-14 rounded-lg border border-slate-700 bg-slate-950 px-2 py-1 text-white"
          />
          <span>—</span>
          <input
            type="number"
            min={4}
            max={180}
            value={maxSec}
            onChange={(e) => setMaxSec(Number(e.target.value))}
            className="w-14 rounded-lg border border-slate-700 bg-slate-950 px-2 py-1 text-white"
          />
          <button
            type="submit"
            disabled={busy}
            className="ml-2 flex items-center gap-2 rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
          >
            <Play className="h-4 w-4" />
            {busy ? "Запуск..." : "Нарезать клипы"}
          </button>
        </div>
      </div>
    </form>
  );
}
