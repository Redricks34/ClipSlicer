import { useState } from "react";
import { ImagePlus, Layers, Move, Sparkles, Trash2, Upload } from "lucide-react";
import { mediaUrl } from "../api/client";
import type { Banner, BannerGeneratePayload, BannerLayer, LayerAnimation } from "../types";

interface BannerStudioProps {
  banners: Banner[];
  onGenerate: (payload: BannerGeneratePayload) => Promise<void>;
  onUpload: (formData: FormData) => Promise<void>;
  onDelete: (id: string) => Promise<void>;
}

const EFFECTS: { id: BannerGeneratePayload["effect"]; label: string }[] = [
  { id: "shimmer", label: "Блик (Shimmer)" },
  { id: "pulse", label: "Пульсация кнопки" },
  { id: "glow", label: "Свечение рамки" },
  { id: "marquee", label: "Движение текста" },
  { id: "bounce", label: "Плавный прыжок" },
  { id: "none", label: "Без эффекта" },
];

const LAYER_ANIMATIONS: { id: LayerAnimation; label: string }[] = [
  { id: "float", label: "Плавное парение" },
  { id: "pulse", label: "Пульсация" },
  { id: "spin", label: "Вращение 360°" },
  { id: "swing", label: "Маятник (качание)" },
  { id: "slide_in", label: "Скольжение" },
  { id: "shake", label: "Дрожание" },
  { id: "blink", label: "Мерцание альфы" },
  { id: "none", label: "Статичная картинка" },
];

const POSITION_PRESETS: { label: string; topMargin: number; x: number | null }[] = [
  { label: "Самый верх", topMargin: 48, x: null },
  { label: "Над видео", topMargin: 320, x: null },
  { label: "Под видео", topMargin: 1320, x: null },
  { label: "Снизу", topMargin: 1580, x: null },
];

export function BannerStudio({ banners, onGenerate, onUpload, onDelete }: BannerStudioProps) {
  const [mode, setMode] = useState<"builder" | "upload">("builder");
  const [editorTab, setEditorTab] = useState<"content" | "layers" | "position">("content");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [form, setForm] = useState<BannerGeneratePayload>({
    name: "Баннер #1",
    brand_name: "Template",
    headline: "Быстрый VPN без блокировок и лагов",
    promo_code: "CLIP30",
    cta_text: "ЗАБРАТЬ",
    primary_color: "#111114",
    secondary_color: "#27272A",
    accent_color: "#F4F4F5",
    text_color: "#FAFAFA",
    effect: "shimmer",
    width: 980,
    height: 170,
    top_margin: 64,
    placement_x: null,
    opacity: 0.96,
    duration_sec: 3.0,
    fps: 20,
    logo_base64: null,
    show_background: true,
    show_cta: true,
    border_radius: 28,
    layers: [],
  });

  const [uploadName, setUploadName] = useState("Мой анимированный баннер");
  const [uploadWidth, setUploadWidth] = useState(980);
  const [uploadHeight, setUploadHeight] = useState(260);
  const [uploadTopMargin, setUploadTopMargin] = useState(64);
  const [uploadPlacementX, setUploadPlacementX] = useState<string>("");
  const [uploadFile, setUploadFile] = useState<File | null>(null);

  const handleLogoFile = (file: File | null) => {
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      setForm((prev) => ({ ...prev, logo_base64: String(reader.result || "") }));
    };
    reader.readAsDataURL(file);
  };

  const handleAddAlphaLayer = (file: File | null) => {
    if (!file) return;
    const reader = new FileReader();
    reader.onload = () => {
      const layer: BannerLayer = {
        id: `layer-${Date.now()}`,
        name: file.name.replace(/\.[^.]+$/, "").slice(0, 32) || "PNG слой",
        image_base64: String(reader.result || ""),
        x_pct: 50,
        y_pct: 50,
        scale_pct: 70,
        opacity: 1.0,
        animation: "float",
      };
      setForm((prev) => ({ ...prev, layers: [...prev.layers, layer] }));
      setEditorTab("layers");
    };
    reader.readAsDataURL(file);
  };

  const updateLayer = (id: string, patch: Partial<BannerLayer>) => {
    setForm((prev) => ({
      ...prev,
      layers: prev.layers.map((l) => (l.id === id ? { ...l, ...patch } : l)),
    }));
  };

  const removeLayer = (id: string) => {
    setForm((prev) => ({
      ...prev,
      layers: prev.layers.filter((l) => l.id !== id),
    }));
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
      fd.append("width", String(uploadWidth));
      fd.append("height", String(uploadHeight));
      fd.append("top_margin", String(uploadTopMargin));
      if (uploadPlacementX.trim() !== "") {
        fd.append("placement_x", uploadPlacementX.trim());
      }
      await onUpload(fd);
      setUploadFile(null);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка загрузки баннера");
    } finally {
      setBusy(false);
    }
  };

  // Normalized coordinates inside the 9:16 live canvas (304x540 represents 1080x1920)
  const previewW = (form.width / 1080) * 100;
  const previewH = (form.height / 1920) * 100;
  const previewTop = (form.top_margin / 1920) * 100;
  const previewLeft = form.placement_x !== null ? (form.placement_x / 1080) * 100 : (100 - previewW) / 2;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <div>
          <h2 className="text-xl font-semibold text-zinc-100">Конструктор верхнего VPN-баннера</h2>
          <p className="text-sm text-zinc-400">
            Мини-редактор: размер до 1080×960, свои PNG с альфа-каналом и анимацией, свободное размещение на экране 9:16.
          </p>
        </div>

        <div className="flex rounded-xl border border-white/[0.08] bg-[#121215] p-1">
          <button
            type="button"
            onClick={() => setMode("builder")}
            className={`rounded-lg px-4 py-1.5 text-xs font-medium transition ${
              mode === "builder" ? "bg-zinc-100 text-zinc-950" : "text-zinc-400 hover:text-zinc-100"
            }`}
          >
            Встроенный генератор
          </button>
          <button
            type="button"
            onClick={() => setMode("upload")}
            className={`rounded-lg px-4 py-1.5 text-xs font-medium transition ${
              mode === "upload" ? "bg-zinc-100 text-zinc-950" : "text-zinc-400 hover:text-zinc-100"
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
        <div className="grid gap-6 xl:grid-cols-[1fr_340px]">
          <form onSubmit={handleGenerate} className="space-y-4 rounded-2xl border border-white/[0.08] bg-[#121215] p-5">
            {/* Sub-tabs */}
            <div className="flex flex-wrap gap-1.5 border-b border-white/[0.06] pb-3">
              <button
                type="button"
                onClick={() => setEditorTab("content")}
                className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium ${
                  editorTab === "content" ? "bg-zinc-800 text-zinc-100" : "text-zinc-400 hover:text-zinc-200"
                }`}
              >
                <Sparkles className="h-3.5 w-3.5" />
                Текст и стиль
              </button>
              <button
                type="button"
                onClick={() => setEditorTab("layers")}
                className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium ${
                  editorTab === "layers" ? "bg-zinc-800 text-zinc-100" : "text-zinc-400 hover:text-zinc-200"
                }`}
              >
                <Layers className="h-3.5 w-3.5" />
                Картинки с альфа-каналом ({form.layers.length})
              </button>
              <button
                type="button"
                onClick={() => setEditorTab("position")}
                className={`flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-medium ${
                  editorTab === "position" ? "bg-zinc-800 text-zinc-100" : "text-zinc-400 hover:text-zinc-200"
                }`}
              >
                <Move className="h-3.5 w-3.5" />
                Размер и позиция ({form.width}×{form.height})
              </button>
            </div>

            {editorTab === "content" && (
              <div className="space-y-4">
                <div className="grid gap-4 sm:grid-cols-2">
                  <div>
                    <label htmlFor="banner-name-input" className="mb-1 block text-xs text-zinc-400">
                      Название шаблона
                    </label>
                    <input
                      id="banner-name-input"
                      value={form.name}
                      onChange={(e) => setForm({ ...form, name: e.target.value })}
                      className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
                    />
                  </div>
                  <div>
                    <label htmlFor="vpn-brand-input" className="mb-1 block text-xs text-zinc-400">
                      Название VPN / заголовок (можно пустым)
                    </label>
                    <input
                      id="vpn-brand-input"
                      value={form.brand_name}
                      onChange={(e) => setForm({ ...form, brand_name: e.target.value })}
                      className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
                    />
                  </div>
                </div>

                <div>
                  <label htmlFor="vpn-headline-input" className="mb-1 block text-xs text-zinc-400">
                    Слоган / оффер
                  </label>
                  <input
                    id="vpn-headline-input"
                    value={form.headline}
                    onChange={(e) => setForm({ ...form, headline: e.target.value })}
                    className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
                  />
                </div>

                <div className="grid gap-4 sm:grid-cols-3">
                  <div>
                    <label htmlFor="vpn-promo-input" className="mb-1 block text-xs text-zinc-400">
                      Промокод
                    </label>
                    <input
                      id="vpn-promo-input"
                      value={form.promo_code}
                      onChange={(e) => setForm({ ...form, promo_code: e.target.value })}
                      className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
                    />
                  </div>
                  <div>
                    <label htmlFor="vpn-cta-input" className="mb-1 block text-xs text-zinc-400">
                      Текст кнопки
                    </label>
                    <input
                      id="vpn-cta-input"
                      value={form.cta_text}
                      onChange={(e) => setForm({ ...form, cta_text: e.target.value })}
                      className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
                    />
                  </div>
                  <div>
                    <label htmlFor="vpn-effect-select" className="mb-1 block text-xs text-zinc-400">
                      Анимация карточки
                    </label>
                    <select
                      id="vpn-effect-select"
                      value={form.effect}
                      onChange={(e) =>
                        setForm({ ...form, effect: e.target.value as BannerGeneratePayload["effect"] })
                      }
                      className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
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
                  <label className="text-xs text-zinc-400">
                    Фон 1
                    <input
                      type="color"
                      value={form.primary_color}
                      onChange={(e) => setForm({ ...form, primary_color: e.target.value })}
                      className="mt-1 h-9 w-full cursor-pointer rounded-lg border border-white/10 bg-[#09090B]"
                    />
                  </label>
                  <label className="text-xs text-zinc-400">
                    Фон 2
                    <input
                      type="color"
                      value={form.secondary_color}
                      onChange={(e) => setForm({ ...form, secondary_color: e.target.value })}
                      className="mt-1 h-9 w-full cursor-pointer rounded-lg border border-white/10 bg-[#09090B]"
                    />
                  </label>
                  <label className="text-xs text-zinc-400">
                    Акцент
                    <input
                      type="color"
                      value={form.accent_color}
                      onChange={(e) => setForm({ ...form, accent_color: e.target.value })}
                      className="mt-1 h-9 w-full cursor-pointer rounded-lg border border-white/10 bg-[#09090B]"
                    />
                  </label>
                  <label className="text-xs text-zinc-400">
                    Текст
                    <input
                      type="color"
                      value={form.text_color}
                      onChange={(e) => setForm({ ...form, text_color: e.target.value })}
                      className="mt-1 h-9 w-full cursor-pointer rounded-lg border border-white/10 bg-[#09090B]"
                    />
                  </label>
                </div>

                <div className="flex flex-wrap gap-5 pt-1 text-xs text-zinc-300">
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={form.show_background}
                      onChange={(e) => setForm({ ...form, show_background: e.target.checked })}
                      className="accent-zinc-100"
                    />
                    Показывать фон-плашку (снять для чистого PNG-оверлея)
                  </label>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={form.show_cta}
                      onChange={(e) => setForm({ ...form, show_cta: e.target.checked })}
                      className="accent-zinc-100"
                    />
                    Кнопка CTA
                  </label>
                </div>

                <div>
                  <label className="mb-1 block text-xs text-zinc-400">Иконка / логотип (PNG с альфа)</label>
                  <input
                    type="file"
                    accept="image/*"
                    onChange={(e) => handleLogoFile(e.target.files?.[0] || null)}
                    className="block w-full text-xs text-zinc-400 file:mr-3 file:rounded-lg file:border-0 file:bg-zinc-800 file:px-3 file:py-1.5 file:text-zinc-200"
                  />
                </div>
              </div>
            )}

            {editorTab === "layers" && (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-dashed border-white/15 bg-[#09090B] p-4">
                  <div className="text-xs text-zinc-300">
                    Добавьте одну или несколько картинок PNG / WebP с прозрачным фоном (альфа-каналом) и задайте анимацию.
                  </div>
                  <label className="flex cursor-pointer items-center gap-1.5 rounded-xl bg-zinc-100 px-3.5 py-2 text-xs font-semibold text-zinc-950 hover:bg-white">
                    <ImagePlus className="h-3.5 w-3.5" />
                    Добавить PNG слой
                    <input
                      type="file"
                      accept=".png,.webp,image/png,image/webp"
                      className="hidden"
                      onChange={(e) => handleAddAlphaLayer(e.target.files?.[0] || null)}
                    />
                  </label>
                </div>

                {form.layers.length === 0 ? (
                  <div className="py-6 text-center text-xs text-zinc-500">
                    Слоёв пока нет. Загрузите PNG/WebP стикер или картинку сверху.
                  </div>
                ) : (
                  <div className="space-y-3">
                    {form.layers.map((layer) => (
                      <div
                        key={layer.id}
                        className="space-y-3 rounded-xl border border-white/[0.08] bg-[#09090B] p-3.5"
                      >
                        <div className="flex items-center justify-between gap-3">
                          <div className="flex items-center gap-2.5">
                            {(layer.image_base64 || layer.image_url) && (
                              <img
                                src={layer.image_base64 || mediaUrl(layer.image_url)}
                                alt={layer.name}
                                className="h-9 w-9 rounded-lg border border-white/10 bg-zinc-900 object-contain p-0.5"
                              />
                            )}
                            <span className="text-xs font-medium text-zinc-100">{layer.name}</span>
                          </div>
                          <button
                            type="button"
                            onClick={() => removeLayer(layer.id)}
                            className="rounded-lg p-1 text-zinc-500 hover:text-rose-300"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        </div>

                        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
                          <label className="text-[11px] text-zinc-400">
                            Анимация
                            <select
                              value={layer.animation}
                              onChange={(e) =>
                                updateLayer(layer.id, { animation: e.target.value as LayerAnimation })
                              }
                              className="mt-1 w-full rounded-lg border border-white/10 bg-[#121215] px-2 py-1.5 text-xs text-zinc-100"
                            >
                              {LAYER_ANIMATIONS.map((a) => (
                                <option key={a.id} value={a.id}>
                                  {a.label}
                                </option>
                              ))}
                            </select>
                          </label>
                          <label className="text-[11px] text-zinc-400">
                            X: {Math.round(layer.x_pct)}%
                            <input
                              type="range"
                              min={0}
                              max={100}
                              value={layer.x_pct}
                              onChange={(e) => updateLayer(layer.id, { x_pct: Number(e.target.value) })}
                              className="mt-2 w-full accent-zinc-100"
                            />
                          </label>
                          <label className="text-[11px] text-zinc-400">
                            Y: {Math.round(layer.y_pct)}%
                            <input
                              type="range"
                              min={0}
                              max={100}
                              value={layer.y_pct}
                              onChange={(e) => updateLayer(layer.id, { y_pct: Number(e.target.value) })}
                              className="mt-2 w-full accent-zinc-100"
                            />
                          </label>
                          <label className="text-[11px] text-zinc-400">
                            Масштаб: {Math.round(layer.scale_pct)}%
                            <input
                              type="range"
                              min={15}
                              max={140}
                              value={layer.scale_pct}
                              onChange={(e) => updateLayer(layer.id, { scale_pct: Number(e.target.value) })}
                              className="mt-2 w-full accent-zinc-100"
                            />
                          </label>
                          <label className="text-[11px] text-zinc-400">
                            Прозрачность: {Math.round(layer.opacity * 100)}%
                            <input
                              type="range"
                              min={15}
                              max={100}
                              value={Math.round(layer.opacity * 100)}
                              onChange={(e) => updateLayer(layer.id, { opacity: Number(e.target.value) / 100 })}
                              className="mt-2 w-full accent-zinc-100"
                            />
                          </label>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {editorTab === "position" && (
              <div className="space-y-4">
                <div className="flex flex-wrap gap-2">
                  {POSITION_PRESETS.map((preset) => (
                    <button
                      key={preset.label}
                      type="button"
                      onClick={() =>
                        setForm((prev) => ({
                          ...prev,
                          top_margin: preset.topMargin,
                          placement_x: preset.x,
                        }))
                      }
                      className="rounded-lg border border-white/10 bg-[#09090B] px-3 py-1.5 text-xs text-zinc-300 hover:border-white/25 hover:text-zinc-100"
                    >
                      {preset.label}
                    </button>
                  ))}
                  <button
                    type="button"
                    onClick={() => setForm((prev) => ({ ...prev, width: 1020, height: 340 }))}
                    className="rounded-lg border border-white/10 bg-[#09090B] px-3 py-1.5 text-xs text-zinc-300 hover:border-white/25 hover:text-zinc-100"
                  >
                    Крупный (1020×340)
                  </button>
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  <label className="text-xs text-zinc-400">
                    Ширина (px): <span className="font-mono text-zinc-200">{form.width}</span>
                    <input
                      type="range"
                      min={240}
                      max={1080}
                      step={10}
                      value={form.width}
                      onChange={(e) => setForm({ ...form, width: Number(e.target.value) })}
                      className="mt-2 w-full accent-zinc-100"
                    />
                  </label>
                  <label className="text-xs text-zinc-400">
                    Высота (px): <span className="font-mono text-zinc-200">{form.height}</span>
                    <input
                      type="range"
                      min={80}
                      max={960}
                      step={10}
                      value={form.height}
                      onChange={(e) => setForm({ ...form, height: Number(e.target.value) })}
                      className="mt-2 w-full accent-zinc-100"
                    />
                  </label>
                  <label className="text-xs text-zinc-400">
                    Позиция сверху Y (px): <span className="font-mono text-zinc-200">{form.top_margin}</span>
                    <input
                      type="range"
                      min={0}
                      max={1800}
                      step={10}
                      value={form.top_margin}
                      onChange={(e) => setForm({ ...form, top_margin: Number(e.target.value) })}
                      className="mt-2 w-full accent-zinc-100"
                    />
                  </label>
                  <label className="text-xs text-zinc-400">
                    Смещение X (пусто = по центру):{" "}
                    <span className="font-mono text-zinc-200">
                      {form.placement_x === null ? "центр" : `${form.placement_x}px`}
                    </span>
                    <div className="mt-1 flex items-center gap-2">
                      <input
                        type="range"
                        min={0}
                        max={Math.max(0, 1080 - form.width)}
                        value={form.placement_x ?? Math.round((1080 - form.width) / 2)}
                        onChange={(e) => setForm({ ...form, placement_x: Number(e.target.value) })}
                        className="w-full accent-zinc-100"
                      />
                      <button
                        type="button"
                        onClick={() => setForm({ ...form, placement_x: null })}
                        className="shrink-0 rounded-md border border-white/10 px-2 py-1 text-[10px] text-zinc-300"
                      >
                        Центр
                      </button>
                    </div>
                  </label>
                </div>

                <div className="grid gap-4 sm:grid-cols-2">
                  <label className="text-xs text-zinc-400">
                    Прозрачность фона: {Math.round(form.opacity * 100)}%
                    <input
                      type="range"
                      min={20}
                      max={100}
                      value={Math.round(form.opacity * 100)}
                      onChange={(e) => setForm({ ...form, opacity: Number(e.target.value) / 100 })}
                      className="mt-2 w-full accent-zinc-100"
                    />
                  </label>
                  <label className="text-xs text-zinc-400">
                    Скругление углов: {form.border_radius}px
                    <input
                      type="range"
                      min={0}
                      max={64}
                      value={form.border_radius}
                      onChange={(e) => setForm({ ...form, border_radius: Number(e.target.value) })}
                      className="mt-2 w-full accent-zinc-100"
                    />
                  </label>
                </div>
              </div>
            )}

            <button
              type="submit"
              disabled={busy}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-zinc-100 px-4 py-2.5 text-sm font-semibold text-zinc-950 transition hover:bg-white active:scale-[0.98] disabled:opacity-50"
            >
              <Sparkles className="h-4 w-4" />
              {busy ? "Генерация WebM-баннера..." : "Сгенерировать баннер"}
            </button>
          </form>

          {/* Interactive 9:16 screen preview */}
          <div className="flex flex-col items-center rounded-2xl border border-white/[0.08] bg-[#121215] p-5">
            <div className="mb-3 text-[11px] font-medium uppercase tracking-wider text-zinc-400">
              Превью на экране 9:16 ({form.width}×{form.height})
            </div>
            <div className="relative h-[480px] w-[270px] overflow-hidden rounded-[2rem] border-4 border-zinc-800 bg-[#09090B]">
              {/* Simulated 16:9 movie strip in the middle */}
              <div className="absolute inset-x-0 top-[34%] flex h-[32%] items-center justify-center border-y border-white/10 bg-zinc-900/70 text-xs text-zinc-500">
                Видео 16:9
              </div>

              {/* Banner positioned on screen */}
              <div
                className={`absolute overflow-hidden ${
                  form.effect === "bounce" ? "anim-bounce-card" : ""
                } ${form.effect === "glow" ? "anim-glow-card" : ""}`}
                style={{
                  top: `${previewTop}%`,
                  left: `${previewLeft}%`,
                  width: `${previewW}%`,
                  height: `${previewH}%`,
                  borderRadius: form.show_background ? `${Math.round(form.border_radius * 0.25)}px` : "0px",
                  background: form.show_background
                    ? `linear-gradient(110deg, ${form.primary_color}, ${form.secondary_color})`
                    : "transparent",
                  border: form.show_background ? `1.5px solid ${form.accent_color}` : "1px dashed rgba(255,255,255,0.2)",
                  opacity: form.opacity,
                }}
              >
                {form.effect === "shimmer" && form.show_background && (
                  <div className="anim-shimmer-sweep pointer-events-none absolute inset-y-0 w-10 bg-white/25 blur-[1px]" />
                )}

                {/* PNG alpha layers */}
                {form.layers.map((layer) => (
                  <img
                    key={layer.id}
                    src={layer.image_base64 || mediaUrl(layer.image_url)}
                    alt={layer.name}
                    className={`pointer-events-none absolute object-contain layer-anim-${layer.animation}`}
                    style={{
                      left: `${layer.x_pct}%`,
                      top: `${layer.y_pct}%`,
                      height: `${layer.scale_pct}%`,
                      opacity: layer.opacity,
                    }}
                  />
                ))}

                {/* Text & CTA overlay */}
                {(form.brand_name || form.headline || (form.show_cta && form.cta_text)) && (
                  <div className="relative z-10 flex h-full items-center justify-between px-2.5">
                    <div className="min-w-0 pr-1.5">
                      <div className="flex items-center gap-1">
                        <span className="truncate text-[10px] font-bold" style={{ color: form.text_color }}>
                          {form.brand_name}
                        </span>
                        {form.promo_code && (
                          <span
                            className="rounded px-1 text-[8px] font-bold"
                            style={{ color: form.accent_color, border: `1px solid ${form.accent_color}` }}
                          >
                            {form.promo_code}
                          </span>
                        )}
                      </div>
                      <div
                        className={`truncate text-[9px] opacity-85 ${
                          form.effect === "marquee" ? "anim-marquee-text" : ""
                        }`}
                        style={{ color: form.text_color }}
                      >
                        {form.headline}
                      </div>
                    </div>
                    {form.show_cta && form.cta_text && (
                      <span
                        className={`shrink-0 rounded-md px-1.5 py-0.5 text-[9px] font-bold text-zinc-950 ${
                          form.effect === "pulse" ? "anim-pulse-btn" : ""
                        }`}
                        style={{ backgroundColor: form.accent_color }}
                      >
                        {form.cta_text}
                      </span>
                    )}
                  </div>
                )}
              </div>
            </div>
          </div>
        </div>
      ) : (
        <form onSubmit={handleUpload} className="max-w-xl space-y-4 rounded-2xl border border-white/[0.08] bg-[#121215] p-5">
          <div className="text-sm text-zinc-300">
            Поддерживаются готовые баннеры и картинки: <span className="font-semibold text-zinc-100">MP4, WebM с альфа-каналом или GIF</span>, а также PNG/WebP.
          </div>
          <div>
            <label className="mb-1 block text-xs text-zinc-400">Название</label>
            <input
              value={uploadName}
              onChange={(e) => setUploadName(e.target.value)}
              className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
            />
          </div>
          <div className="grid gap-3 sm:grid-cols-2">
            <div>
              <label className="mb-1 block text-xs text-zinc-400">Ширина (px)</label>
              <input
                type="number"
                min={100}
                max={1080}
                value={uploadWidth}
                onChange={(e) => setUploadWidth(Number(e.target.value))}
                className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-zinc-400">Высота (px)</label>
              <input
                type="number"
                min={60}
                max={960}
                value={uploadHeight}
                onChange={(e) => setUploadHeight(Number(e.target.value))}
                className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-zinc-400">Позиция сверху Y (px)</label>
              <input
                type="number"
                min={0}
                max={1860}
                value={uploadTopMargin}
                onChange={(e) => setUploadTopMargin(Number(e.target.value))}
                className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
              />
            </div>
            <div>
              <label className="mb-1 block text-xs text-zinc-400">Позиция X (пусто = центр)</label>
              <input
                type="number"
                min={0}
                max={980}
                value={uploadPlacementX}
                onChange={(e) => setUploadPlacementX(e.target.value)}
                placeholder="по центру"
                className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
              />
            </div>
          </div>
          <div>
            <input
              type="file"
              accept=".mp4,.webm,.mov,.gif,.png,.webp"
              onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
              className="block w-full text-sm text-zinc-300 file:mr-4 file:rounded-xl file:border-0 file:bg-zinc-800 file:px-4 file:py-2 file:text-sm file:font-medium file:text-zinc-100"
            />
          </div>
          <button
            type="submit"
            disabled={busy}
            className="flex items-center gap-2 rounded-xl bg-zinc-100 px-5 py-2.5 text-sm font-semibold text-zinc-950 hover:bg-white disabled:opacity-50"
          >
            <Upload className="h-4 w-4" />
            {busy ? "Загрузка..." : "Загрузить баннер"}
          </button>
        </form>
      )}

      {/* Gallery */}
      <div>
        <h3 className="mb-3 text-sm font-semibold text-zinc-200">Сохранённые баннеры ({banners.length})</h3>
        {banners.length === 0 ? (
          <div className="rounded-2xl border border-dashed border-white/15 p-8 text-center text-sm text-zinc-500">
            Пока нет баннеров. Сгенерируйте баннер сверху или загрузите свой файл.
          </div>
        ) : (
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {banners.map((b) => (
              <div key={b.id} className="rounded-2xl border border-white/[0.08] bg-[#121215] p-4">
                {b.preview_url && (
                  <img
                    src={mediaUrl(b.preview_url)}
                    alt={b.name}
                    className="mb-3 h-20 w-full rounded-xl bg-[#09090B] object-contain p-1"
                  />
                )}
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <div className="text-sm font-medium text-zinc-100">{b.name}</div>
                    <div className="font-mono text-[11px] text-zinc-400">
                      {b.width}×{b.height} · Y={b.top_margin}px · {b.mime_type}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => onDelete(b.id)}
                    aria-label={`Удалить ${b.name}`}
                    className="rounded-lg p-1.5 text-zinc-400 hover:bg-rose-500/15 hover:text-rose-300"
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
