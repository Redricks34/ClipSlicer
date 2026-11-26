import { useState } from "react";
import { Sparkles, Trash2, Upload } from "lucide-react";
import { mediaUrl } from "../api/client";
import type { Banner, BannerGeneratePayload } from "../types";

interface BannerStudioProps {
  banners: Banner[];
  onGenerate: (payload: BannerGeneratePayload) => Promise<void>;
  onUpload: (formData: FormData) => Promise<void>;
  onDelete: (id: string) => Promise<void>;
}

const EFFECTS: { id: BannerGeneratePayload["effect"]; label: string }[] = [
  { id: "shimmer", label: "Блик (Shimmer)" },
  { id: "pulse", label: "Пульсация кнопки" },
  { id: "glow", label: "Неоновое свечение" },
  { id: "marquee", label: "Движение текста" },
  { id: "bounce", label: "Плавный прыжок" },
];

export function BannerStudio({ banners, onGenerate, onUpload, onDelete }: BannerStudioProps) {
  const [mode, setMode] = useState<"builder" | "upload">("builder");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [form, setForm] = useState<BannerGeneratePayload>({
    name: "VPN Верхний Баннер #1",
    brand_name: "Template",
    headline: "Быстрый VPN без блокировок и лагов",
    promo_code: "CLIP30",
    cta_text: "ЗАБРАТЬ",
    primary_color: "#0F172A",
    secondary_color: "#1E1B4B",
    accent_color: "#22D3EE",
    text_color: "#F8FAFC",
    effect: "shimmer",
    width: 980,
    height: 170,
    top_margin: 64,
    opacity: 0.96,
    duration_sec: 3.0,
    fps: 20,
    logo_base64: null,
  });

  const [uploadName, setUploadName] = useState("Мой анимированный баннер");
  const [uploadTopMargin, setUploadTopMargin] = useState(64);
  const [uploadFile, setUploadFile] = useState<File | null>(null);

  const handleLogoFile = (file: File | null) => {
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      setForm((prev) => ({ ...prev, logo_base64: String(reader.result || "") }));
    };
    reader.readAsDataURL(file);
  };

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      await onGenerate(form);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка генерации баннера");
    } finally {
      setBusy(false);
    }
  };

  const handleUpload = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!uploadFile) {
      setError("Выберите файл баннера");
      return;
    }
    setError(null);
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append("file", uploadFile);
      fd.append("name", uploadName);
      fd.append("top_margin", String(uploadTopMargin));
      await onUpload(fd);
      setUploadFile(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка загрузки баннера");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-2xl font-bold text-white">Конструктор верхнего VPN-баннера</h2>
          <p className="text-sm text-slate-400">
            Баннер крепится в безопасной верхней зоне ролика (не перекрывает видео и субтитры).
          </p>
        </div>

        <div className="flex rounded-xl border border-slate-800 bg-slate-900 p-1">
          <button
            type="button"
            onClick={() => setMode("builder")}
            className={`rounded-lg px-4 py-1.5 text-sm font-medium transition ${
              mode === "builder" ? "bg-cyan-500 text-slate-950" : "text-slate-300 hover:text-white"
            }`}
          >
            Встроенный генератор
          </button>
          <button
            type="button"
            onClick={() => setMode("upload")}
            className={`rounded-lg px-4 py-1.5 text-sm font-medium transition ${
              mode === "upload" ? "bg-cyan-500 text-slate-950" : "text-slate-300 hover:text-white"
            }`}
          >
            Загрузить свой файл
          </button>
        </div>
      </div>

      {error && (
        <div className="rounded-xl border border-rose-500/40 bg-rose-500/10 px-4 py-3 text-sm text-rose-200">
          {error}
        </div>
      )}

      {mode === "builder" ? (
        <div className="grid gap-6 lg:grid-cols-2">
          <form onSubmit={handleGenerate} className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
            <div className="grid gap-4 sm:grid-cols-2">
              <div>
                <label htmlFor="banner-name-input" className="mb-1 block text-xs font-medium text-slate-300">
                  Название шаблона
                </label>
                <input
                  id="banner-name-input"
                  value={form.name}
                  onChange={(e) => setForm({ ...form, name: e.target.value })}
                  className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                />
              </div>
              <div>
                <label htmlFor="vpn-brand-input" className="mb-1 block text-xs font-medium text-slate-300">
                  Название VPN
                </label>
                <input
                  id="vpn-brand-input"
                  value={form.brand_name}
                  onChange={(e) => setForm({ ...form, brand_name: e.target.value })}
                  className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                />
              </div>
            </div>

            <div>
              <label htmlFor="vpn-headline-input" className="mb-1 block text-xs font-medium text-slate-300">
                Слоган / оффер
              </label>
              <input
                id="vpn-headline-input"
                value={form.headline}
                onChange={(e) => setForm({ ...form, headline: e.target.value })}
                className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
              />
            </div>

            <div className="grid gap-4 sm:grid-cols-3">
              <div>
                <label htmlFor="vpn-promo-input" className="mb-1 block text-xs font-medium text-slate-300">
                  Промокод
                </label>
                <input
                  id="vpn-promo-input"
                  value={form.promo_code}
                  onChange={(e) => setForm({ ...form, promo_code: e.target.value })}
                  className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                />
              </div>
              <div>
                <label htmlFor="vpn-cta-input" className="mb-1 block text-xs font-medium text-slate-300">
                  Текст кнопки
                </label>
                <input
                  id="vpn-cta-input"
                  value={form.cta_text}
                  onChange={(e) => setForm({ ...form, cta_text: e.target.value })}
                  className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                />
              </div>
              <div>
                <label htmlFor="vpn-effect-select" className="mb-1 block text-xs font-medium text-slate-300">
                  Эффект анимации
                </label>
                <select
                  id="vpn-effect-select"
                  value={form.effect}
                  onChange={(e) =>
                    setForm({ ...form, effect: e.target.value as BannerGeneratePayload["effect"] })
                  }
                  className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
                >
                  {EFFECTS.map((ef) => (
                    <option key={ef.id} value={ef.id}>
                      {ef.label}
                    </option>
                  ))}
                </select>
              </div>
            </div>

            <div className="grid grid-cols-4 gap-3">
              <label className="text-xs text-slate-300">
                Фон 1
                <input
                  type="color"
                  value={form.primary_color}
                  onChange={(e) => setForm({ ...form, primary_color: e.target.value })}
                  className="mt-1 h-9 w-full cursor-pointer rounded-lg border border-slate-700 bg-slate-950"
                />
              </label>
              <label className="text-xs text-slate-300">
                Фон 2
                <input
                  type="color"
                  value={form.secondary_color}
                  onChange={(e) => setForm({ ...form, secondary_color: e.target.value })}
                  className="mt-1 h-9 w-full cursor-pointer rounded-lg border border-slate-700 bg-slate-950"
                />
              </label>
              <label className="text-xs text-slate-300">
                Акцент
                <input
                  type="color"
                  value={form.accent_color}
                  onChange={(e) => setForm({ ...form, accent_color: e.target.value })}
                  className="mt-1 h-9 w-full cursor-pointer rounded-lg border border-slate-700 bg-slate-950"
                />
              </label>
              <label className="text-xs text-slate-300">
                Отступ сверху (px)
                <input
                  type="number"
                  min={0}
                  max={400}
                  value={form.top_margin}
                  onChange={(e) => setForm({ ...form, top_margin: Number(e.target.value) })}
                  className="mt-1 h-9 w-full rounded-lg border border-slate-700 bg-slate-950 px-2 text-sm text-white"
                />
              </label>
            </div>

            <div>
              <label className="mb-1 block text-xs font-medium text-slate-300">
                Логотип VPN (PNG/JPG, опционально)
              </label>
              <input
                type="file"
                accept="image/*"
                onChange={(e) => handleLogoFile(e.target.files?.[0] || null)}
                className="block w-full text-xs text-slate-400 file:mr-3 file:rounded-lg file:border-0 file:bg-slate-800 file:px-3 file:py-1.5 file:text-slate-200"
              />
            </div>

            <button
              type="submit"
              disabled={busy}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-cyan-500 px-4 py-2.5 text-sm font-semibold text-slate-950 transition hover:bg-cyan-400 disabled:opacity-50"
            >
              <Sparkles className="h-4 w-4" />
              {busy ? "Генерация WebM-баннера..." : "Сгенерировать баннер"}
            </button>
          </form>

          {/* Live animated preview */}
          <div className="flex flex-col items-center justify-center rounded-2xl border border-slate-800 bg-slate-900/40 p-6">
            <div className="mb-4 text-xs font-medium uppercase tracking-wider text-slate-400">
              Live-превью анимации ({form.effect})
            </div>
            <div className="relative flex h-[340px] w-[260px] flex-col items-center rounded-[2rem] border-4 border-slate-700 bg-slate-950 p-3">
              <div
                className={`relative mt-3 flex w-full items-center justify-between overflow-hidden rounded-2xl border-2 px-3 py-2.5 ${
                  form.effect === "bounce" ? "anim-bounce-card" : ""
                } ${form.effect === "glow" ? "anim-glow-card" : ""}`}
                style={{
                  background: `linear-gradient(110deg, ${form.primary_color}, ${form.secondary_color})`,
                  borderColor: form.accent_color,
                  opacity: form.opacity,
                }}
              >
                {form.effect === "shimmer" && (
                  <div className="anim-shimmer-sweep pointer-events-none absolute inset-y-0 w-10 bg-white/25 blur-[1px]" />
                )}
                <div className="min-w-0 pr-2">
                  <div className="flex items-center gap-1.5">
                    <span className="truncate text-xs font-bold" style={{ color: form.text_color }}>
                      {form.brand_name}
                    </span>
                    {form.promo_code && (
                      <span
                        className="rounded px-1 py-0.5 text-[9px] font-bold"
                        style={{
                          color: form.accent_color,
                          border: `1px solid ${form.accent_color}`,
                        }}
                      >
                        {form.promo_code}
                      </span>
                    )}
                  </div>
                  <div
                    className={`truncate text-[10px] opacity-85 ${
                      form.effect === "marquee" ? "anim-marquee-text" : ""
                    }`}
                    style={{ color: form.text_color }}
                  >
                    {form.headline}
                  </div>
                </div>
                <span
                  className={`shrink-0 rounded-lg px-2 py-1 text-[10px] font-extrabold text-slate-950 ${
                    form.effect === "pulse" ? "anim-pulse-btn" : ""
                  }`}
                  style={{ backgroundColor: form.accent_color }}
                >
                  {form.cta_text}
                </span>
              </div>

              <div className="mt-14 w-full rounded-lg border border-slate-800 bg-slate-900/80 py-10 text-center text-xs text-slate-500">
                Основное видео (16:9 / 9:16)
              </div>
            </div>
          </div>
        </div>
      ) : (
        <form onSubmit={handleUpload} className="max-w-xl space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
          <div className="text-sm text-slate-300">
            Поддерживаются готовые анимированные баннеры: <span className="font-semibold text-cyan-300">MP4, WebM с альфа-каналом или GIF</span>.
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Название</label>
            <input
              value={uploadName}
              onChange={(e) => setUploadName(e.target.value)}
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs font-medium text-slate-300">Отступ сверху (px)</label>
            <input
              type="number"
              min={0}
              max={400}
              value={uploadTopMargin}
              onChange={(e) => setUploadTopMargin(Number(e.target.value))}
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            />
          </div>
          <div>
            <input
              type="file"
              accept=".mp4,.webm,.mov,.gif,.png,.webp"
              onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
              className="block w-full text-sm text-slate-300 file:mr-4 file:rounded-xl file:border-0 file:bg-slate-800 file:px-4 file:py-2 file:text-sm file:font-medium file:text-white"
            />
          </div>
          <button
            type="submit"
            disabled={busy}
            className="flex items-center gap-2 rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400 disabled:opacity-50"
          >
            <Upload className="h-4 w-4" />
            {busy ? "Загрузка..." : "Загрузить баннер"}
          </button>
        </form>
      )}

      {/* Gallery */}
      <div>
        <h3 className="mb-3 text-base font-semibold text-white">Сохранённые баннеры ({banners.length})</h3>
        {banners.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-slate-800 p-8 text-center text-sm text-slate-500">
            Пока нет баннеров. Сгенерируйте VPN-баннер сверху или загрузите свой файл.
          </div>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {banners.map((b) => (
              <div key={b.id} className="rounded-2xl border border-slate-800 bg-slate-900/60 p-4">
                {b.preview_url && (
                  <img
                    src={mediaUrl(b.preview_url)}
                    alt={b.name}
                    className="mb-3 h-20 w-full rounded-xl bg-slate-950 object-contain p-1"
                  />
                )}
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="font-medium text-white">{b.name}</div>
                    <div className="text-xs text-slate-400">
                      {b.width}×{b.height} · отступ сверху {b.top_margin}px · {b.mime_type}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => onDelete(b.id)}
                    aria-label={`Удалить ${b.name}`}
                    className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-500/15 hover:text-rose-300"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}
