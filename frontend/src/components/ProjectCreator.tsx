import { useEffect, useState } from "react";
import { ChevronDown, ChevronUp, Link2, Play, Upload } from "lucide-react";
import type { Banner, SocialAccount } from "../types";

interface ProjectCreatorProps {
  banners: Banner[];
  accounts: SocialAccount[];
  externalUrl?: { url: string; title?: string; nonce: number } | null;
  onCreateFromUrl: (payload: {
    title: string;
    source_url: string;
    crop_mode: string;
    subtitle_preset: string;
    language: string;
    slicing_mode: "blocks" | "single";
    block_duration_sec: number;
    part_duration_sec: number;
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

export function ProjectCreator({
  banners,
  accounts,
  externalUrl,
  onCreateFromUrl,
  onCreateUpload,
}: ProjectCreatorProps) {
  const [sourceMode, setSourceMode] = useState<"url" | "upload">("url");
  const [title, setTitle] = useState("");
  const [sourceUrl, setSourceUrl] = useState("");
  const [file, setFile] = useState<File | null>(null);

  const [slicingMode, setSlicingMode] = useState<"blocks" | "single">("blocks");
  const [blockMinutes, setBlockMinutes] = useState(3);
  const [partSec, setPartSec] = useState(30);
  const [maxClips, setMaxClips] = useState(2);
  const [minSec, setMinSec] = useState(15);
  const [maxSec, setMaxSec] = useState(55);

  const [cropMode, setCropMode] = useState<"cinema_blur" | "cinema_dark" | "smart_crop">("cinema_blur");
  const [subtitlePreset, setSubtitlePreset] = useState("viral_yellow");
  const [language, setLanguage] = useState("auto");
  const [bannerId, setBannerId] = useState<string>(banners[0]?.id || "");
  const [showAdvanced, setShowAdvanced] = useState(false);

  const [autopilotEnabled, setAutopilotEnabled] = useState(false);
  const [selectedAccounts, setSelectedAccounts] = useState<string[]>([]);
  const [intervalHours, setIntervalHours] = useState(3);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!externalUrl) return;
    setSourceMode("url");
    setSourceUrl(externalUrl.url);
    if (externalUrl.title) {
      setTitle(externalUrl.title.slice(0, 180));
    }
  }, [externalUrl]);

  useEffect(() => {
    if (!bannerId && banners[0]?.id) {
      setBannerId(banners[0].id);
    }
  }, [banners, bannerId]);

  const toggleAccount = (id: string) => {
    setSelectedAccounts((prev) => (prev.includes(id) ? prev.filter((x) => x !== id) : [...prev, id]));
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      const effectiveBannerId = bannerId || banners[0]?.id || null;
      const blockDurationSec = Math.max(30, Math.round(blockMinutes * 60));
      if (sourceMode === "url") {
        await onCreateFromUrl({
          title,
          source_url: sourceUrl,
          crop_mode: cropMode,
          subtitle_preset: subtitlePreset,
          language,
          slicing_mode: slicingMode,
          block_duration_sec: blockDurationSec,
          part_duration_sec: partSec,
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
        fd.append("slicing_mode", slicingMode);
        fd.append("block_duration_sec", String(blockDurationSec));
        fd.append("part_duration_sec", String(partSec));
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
    <form onSubmit={handleSubmit} className="space-y-4 rounded-2xl border border-white/[0.08] bg-[#121215] p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h3 className="text-base font-semibold text-zinc-100">Новая нарезка</h3>
          <p className="text-xs text-zinc-400">
            {slicingMode === "blocks"
              ? `Ищет ~${blockMinutes} мин сцены и режет каждую на части по ~${partSec} сек`
              : `Находит до ${maxClips} отдельных моментов по ${minSec}–${maxSec} сек`}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {/* Slicing mode switch */}
          <div className="flex rounded-xl border border-white/[0.08] bg-[#09090B] p-1">
            <button
              type="button"
              onClick={() => setSlicingMode("blocks")}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                slicingMode === "blocks" ? "bg-zinc-100 text-zinc-950" : "text-zinc-400 hover:text-zinc-100"
              }`}
            >
              Блоки по {blockMinutes} мин → {partSec}с
            </button>
            <button
              type="button"
              onClick={() => setSlicingMode("single")}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                slicingMode === "single" ? "bg-zinc-100 text-zinc-950" : "text-zinc-400 hover:text-zinc-100"
              }`}
            >
              Одиночные клипы
            </button>
          </div>

          {/* Source switch */}
          <div className="flex rounded-xl border border-white/[0.08] bg-[#09090B] p-1">
            <button
              type="button"
              onClick={() => setSourceMode("url")}
              className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                sourceMode === "url" ? "bg-zinc-800 text-zinc-100" : "text-zinc-400 hover:text-zinc-100"
              }`}
            >
              <Link2 className="h-3.5 w-3.5" />
              По ссылке
            </button>
            <button
              type="button"
              onClick={() => setSourceMode("upload")}
              className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                sourceMode === "upload" ? "bg-zinc-800 text-zinc-100" : "text-zinc-400 hover:text-zinc-100"
              }`}
            >
              <Upload className="h-3.5 w-3.5" />
              Файл
            </button>
          </div>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
          {error}
        </div>
      )}

      {/* Primary row */}
      <div className="grid gap-3 md:grid-cols-2">
        <div>
          <label className="mb-1 block text-xs text-zinc-400">Название проекта</label>
          <input
            value={title}
            onChange={(e) => setTitle(e.target.value)}
            placeholder="Например: Интерны или Стрим"
            className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-500 focus:border-zinc-400 focus:outline-none"
          />
        </div>

        {sourceMode === "url" ? (
          <div>
            <label className="mb-1 block text-xs text-zinc-400">Ссылка на видео (YouTube, Twitch, Kick)</label>
            <input
              required
              value={sourceUrl}
              onChange={(e) => setSourceUrl(e.target.value)}
              placeholder="https://www.youtube.com/watch?v=..."
              className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100 placeholder:text-zinc-500 focus:border-zinc-400 focus:outline-none"
            />
          </div>
        ) : (
          <div>
            <label className="mb-1 block text-xs text-zinc-400">Видеофайл</label>
            <input
              type="file"
              accept="video/*"
              onChange={(e) => setFile(e.target.files?.[0] || null)}
              className="block w-full text-xs text-zinc-300 file:mr-3 file:rounded-xl file:border-0 file:bg-zinc-800 file:px-3 file:py-2 file:text-zinc-100"
            />
          </div>
        )}
      </div>

      {/* Format & slicing row */}
      <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div>
          <label className="mb-1 block text-xs text-zinc-400">Кадрирование 9:16</label>
          <select
            value={cropMode}
            onChange={(e) => setCropMode(e.target.value as typeof cropMode)}
            className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100 focus:border-zinc-400 focus:outline-none"
          >
            <option value="cinema_blur">Кино (размытый фон)</option>
            <option value="cinema_dark">Кино (тёмный фон)</option>
            <option value="smart_crop">Стрим (умный кроп)</option>
          </select>
        </div>

        <div>
          <label className="mb-1 block text-xs text-zinc-400">Баннер / оверлей</label>
          <select
            value={bannerId}
            onChange={(e) => setBannerId(e.target.value)}
            className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100 focus:border-zinc-400 focus:outline-none"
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
          <label className="mb-1 block text-xs text-zinc-400">Субтитры и язык</label>
          <div className="flex gap-2">
            <select
              value={subtitlePreset}
              onChange={(e) => setSubtitlePreset(e.target.value)}
              className="w-2/3 rounded-xl border border-white/10 bg-[#09090B] px-2.5 py-2 text-sm text-zinc-100 focus:border-zinc-400 focus:outline-none"
            >
              <option value="viral_yellow">Жёлтый</option>
              <option value="neon_cyan">Бело-голубой</option>
              <option value="clean_white">Белый</option>
              <option value="bold_vpn">Лайм</option>
            </select>
            <select
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              className="w-1/3 rounded-xl border border-white/10 bg-[#09090B] px-2 py-2 text-sm text-zinc-100 focus:border-zinc-400 focus:outline-none"
            >
              <option value="auto">Авто</option>
              <option value="ru">RU</option>
              <option value="en">EN</option>
            </select>
          </div>
        </div>

        {slicingMode === "blocks" ? (
          <div>
            <label className="mb-1 block text-xs text-zinc-400">Блоков · мин · часть (с)</label>
            <div className="grid grid-cols-3 gap-1.5">
              <input
                type="number"
                min={1}
                max={20}
                value={maxClips}
                onChange={(e) => setMaxClips(Number(e.target.value))}
                title="Количество блоков"
                className="rounded-xl border border-white/10 bg-[#09090B] px-2 py-2 text-center text-sm text-zinc-100"
              />
              <input
                type="number"
                min={1}
                max={10}
                value={blockMinutes}
                onChange={(e) => setBlockMinutes(Number(e.target.value))}
                title="Длина блока (мин)"
                className="rounded-xl border border-white/10 bg-[#09090B] px-2 py-2 text-center text-sm text-zinc-100"
              />
              <input
                type="number"
                min={10}
                max={120}
                value={partSec}
                onChange={(e) => setPartSec(Number(e.target.value))}
                title="Длина части (сек)"
                className="rounded-xl border border-white/10 bg-[#09090B] px-2 py-2 text-center text-sm text-zinc-100"
              />
            </div>
          </div>
        ) : (
          <div>
            <label className="mb-1 block text-xs text-zinc-400">Клипов · от · до (сек)</label>
            <div className="grid grid-cols-3 gap-1.5">
              <input
                type="number"
                min={1}
                max={20}
                value={maxClips}
                onChange={(e) => setMaxClips(Number(e.target.value))}
                className="rounded-xl border border-white/10 bg-[#09090B] px-2 py-2 text-center text-sm text-zinc-100"
              />
              <input
                type="number"
                min={2}
                max={120}
                value={minSec}
                onChange={(e) => setMinSec(Number(e.target.value))}
                className="rounded-xl border border-white/10 bg-[#09090B] px-2 py-2 text-center text-sm text-zinc-100"
              />
              <input
                type="number"
                min={4}
                max={180}
                value={maxSec}
                onChange={(e) => setMaxSec(Number(e.target.value))}
                className="rounded-xl border border-white/10 bg-[#09090B] px-2 py-2 text-center text-sm text-zinc-100"
              />
            </div>
          </div>
        )}
      </div>

      {/* Footer & collapsible autopilot */}
      <div className="flex flex-wrap items-center justify-between gap-3 border-t border-white/[0.06] pt-3">
        <button
          type="button"
          onClick={() => setShowAdvanced((v) => !v)}
          className="flex items-center gap-1.5 text-xs text-zinc-400 hover:text-zinc-200"
        >
          {showAdvanced ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
          Автопостинг после нарезки {autopilotEnabled ? "(вкл)" : ""}
        </button>

        <button
          type="submit"
          disabled={busy}
          className="flex items-center gap-2 rounded-xl bg-zinc-100 px-5 py-2.5 text-sm font-semibold text-zinc-950 transition-[background-color,transform] duration-150 hover:bg-white active:scale-[0.98] disabled:opacity-45"
        >
          <Play className="h-4 w-4" />
          {busy ? "Запуск..." : "Нарезать клипы"}
        </button>
      </div>

      {showAdvanced && (
        <div className="flex flex-wrap items-center gap-4 rounded-xl border border-white/[0.06] bg-[#09090B] p-3">
          <label className="flex items-center gap-2 text-xs font-medium text-zinc-200">
            <input
              type="checkbox"
              checked={autopilotEnabled}
              onChange={(e) => setAutopilotEnabled(e.target.checked)}
              className="h-4 w-4 accent-zinc-100"
            />
            Автоматически поставить в очередь после рендера
          </label>
          {autopilotEnabled && (
            <>
              <div className="flex flex-wrap gap-2">
                {accounts.length === 0 ? (
                  <span className="text-xs text-zinc-400">Подключите аккаунт во вкладке «Аккаунты и публикации»</span>
                ) : (
                  accounts.map((acc) => (
                    <label
                      key={acc.id}
                      className="flex items-center gap-1.5 rounded-lg border border-white/10 bg-[#121215] px-2.5 py-1 text-xs text-zinc-300"
                    >
                      <input
                        type="checkbox"
                        checked={selectedAccounts.includes(acc.id)}
                        onChange={() => toggleAccount(acc.id)}
                        className="accent-zinc-100"
                      />
                      <span>
                        {acc.platform.toUpperCase()}: {acc.account_name}
                      </span>
                    </label>
                  ))
                )}
              </div>
              <label className="flex items-center gap-1.5 text-xs text-zinc-400">
                Шаг (ч):
                <input
                  type="number"
                  min={1}
                  max={72}
                  value={intervalHours}
                  onChange={(e) => setIntervalHours(Number(e.target.value))}
                  className="w-14 rounded-lg border border-white/10 bg-[#121215] px-2 py-1 text-zinc-100"
                />
              </label>
            </>
          )}
        </div>
      )}
    </form>
  );
}
