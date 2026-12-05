import { useEffect, useState } from "react";
import { Save } from "lucide-react";
import type { AppSettings } from "../types";

interface SettingsPanelProps {
  settings: AppSettings | null;
  onSave: (patch: Record<string, string | boolean>) => Promise<void>;
}

export function SettingsPanel({ settings, onSave }: SettingsPanelProps) {
  const [llmProvider, setLlmProvider] = useState("none");
  const [llmModel, setLlmModel] = useState("gpt-4o-mini");
  const [llmBaseUrl, setLlmBaseUrl] = useState("");
  const [llmApiKey, setLlmApiKey] = useState("");
  const [whisperModel, setWhisperModel] = useState("small");
  const [renderDevice, setRenderDevice] = useState<"cpu" | "gpu">("cpu");
  const [autoDeletePublished, setAutoDeletePublished] = useState(true);
  const [skipSeriesIntro, setSkipSeriesIntro] = useState(true);

  const [autoGenerateTags, setAutoGenerateTags] = useState(true);
  const [autoIncludeVpnTag, setAutoIncludeVpnTag] = useState(true);
  const [defaultBaseTags, setDefaultBaseTags] = useState("#shorts,#рек,#fyp,#рекомендации");
  const [vpnPromoTags, setVpnPromoTags] = useState("#vpn,#впн,#обходблокировок");
  const [defaultDescTemplate, setDefaultDescTemplate] = useState("");

  const [ytdlpProxy, setYtdlpProxy] = useState("");

  const [ytId, setYtId] = useState("");
  const [ytSecret, setYtSecret] = useState("");
  const [ytRedirect, setYtRedirect] = useState("");

  const [ttKey, setTtKey] = useState("");
  const [ttSecret, setTtSecret] = useState("");
  const [ttRedirect, setTtRedirect] = useState("");
  const [savedNotice, setSavedNotice] = useState(false);

  useEffect(() => {
    if (!settings) return;
    setLlmProvider(settings.llm_provider);
    setLlmModel(settings.llm_model);
    setLlmBaseUrl(settings.llm_base_url);
    setWhisperModel(settings.whisper_model);
    setRenderDevice(settings.render_device || "cpu");
    setAutoDeletePublished(settings.auto_delete_published_clips ?? true);
    setSkipSeriesIntro(settings.skip_series_intro ?? true);
    setAutoGenerateTags(settings.auto_generate_tags ?? true);
    setAutoIncludeVpnTag(settings.auto_include_vpn_tag ?? true);
    setDefaultBaseTags(settings.default_base_tags ?? "#shorts,#рек,#fyp,#рекомендации");
    setVpnPromoTags(settings.vpn_promo_tags ?? "#vpn,#впн,#обходблокировок");
    setDefaultDescTemplate(settings.default_description_template ?? "");
    setYtdlpProxy(settings.ytdlp_proxy || "");
    setYtId(settings.youtube_client_id);
    setYtRedirect(settings.youtube_redirect_uri);
    setTtKey(settings.tiktok_client_key);
    setTtRedirect(settings.tiktok_redirect_uri);
  }, [settings]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavedNotice(false);
    await onSave({
      llm_provider: llmProvider,
      llm_model: llmModel,
      llm_base_url: llmBaseUrl,
      llm_api_key: llmApiKey,
      whisper_model: whisperModel,
      render_device: renderDevice,
      auto_delete_published_clips: autoDeletePublished,
      skip_series_intro: skipSeriesIntro,
      auto_generate_tags: autoGenerateTags,
      auto_include_vpn_tag: autoIncludeVpnTag,
      default_base_tags: defaultBaseTags,
      vpn_promo_tags: vpnPromoTags,
      default_description_template: defaultDescTemplate,
      ytdlp_proxy: ytdlpProxy,
      youtube_client_id: ytId,
      youtube_client_secret: ytSecret,
      youtube_redirect_uri: ytRedirect,
      tiktok_client_key: ttKey,
      tiktok_client_secret: ttSecret,
      tiktok_redirect_uri: ttRedirect,
    });
    setLlmApiKey("");
    setYtSecret("");
    setTtSecret("");
    setSavedNotice(true);
  };

  return (
    <form onSubmit={handleSubmit} className="max-w-3xl space-y-6">
      <div>
        <h2 className="text-xl font-semibold text-zinc-100">ИИ-провайдер для поиска моментов и рендер</h2>
        <p className="text-sm text-zinc-400">
          Выбор CPU/GPU кодирования, авто-выдача тегов (+VPN), шаблон описаний и автоочистка.
        </p>
      </div>

      {savedNotice && (
        <div className="rounded-xl border border-white/20 bg-zinc-900 px-4 py-2.5 text-sm text-zinc-100">
          Настройки сохранены
        </div>
      )}

      {/* Render & Storage automation */}
      <div className="space-y-4 rounded-2xl border border-white/[0.08] bg-[#121215] p-5">
        <h3 className="text-sm font-semibold text-zinc-100">Производительность и автоочистка</h3>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs text-zinc-400">Устройство рендера (FFmpeg + Whisper)</label>
            <select
              value={renderDevice}
              onChange={(e) => setRenderDevice(e.target.value as "cpu" | "gpu")}
              className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
            >
              <option value="cpu">CPU (x264 — максимальная совместимость)</option>
              <option value="gpu">GPU (NVENC / QSV / AMF с авто-откатом на CPU)</option>
            </select>
          </div>

          <div className="flex flex-col justify-center gap-2.5 pt-2">
            <label className="flex cursor-pointer items-center gap-2.5 text-xs text-zinc-200">
              <input
                type="checkbox"
                checked={autoDeletePublished}
                onChange={(e) => setAutoDeletePublished(e.target.checked)}
                className="h-4 w-4 accent-zinc-100"
              />
              Автоматически удалять фрагменты с диска после отправки во все аккаунты
            </label>
            <label className="flex cursor-pointer items-center gap-2.5 text-xs text-zinc-200">
              <input
                type="checkbox"
                checked={skipSeriesIntro}
                onChange={(e) => setSkipSeriesIntro(e.target.checked)}
                className="h-4 w-4 accent-zinc-100"
              />
              Игнорировать заставки сериалов, опенинги и титры при поиске моментов
            </label>
          </div>
        </div>
      </div>

      {/* Automatic Tagging & VPN Promo Tag Settings */}
      <div className="space-y-4 rounded-2xl border border-white/[0.08] bg-[#121215] p-5">
        <h3 className="text-sm font-semibold text-zinc-100">Автоматическая выдача тегов и описаний</h3>
        <div className="flex flex-wrap gap-6 text-xs text-zinc-200">
          <label className="flex cursor-pointer items-center gap-2">
            <input
              type="checkbox"
              checked={autoGenerateTags}
              onChange={(e) => setAutoGenerateTags(e.target.checked)}
              className="h-4 w-4 accent-zinc-100"
            />
            Автоматически подбирать теги для новых отрезков
          </label>
          <label className="flex cursor-pointer items-center gap-2">
            <input
              type="checkbox"
              checked={autoIncludeVpnTag}
              onChange={(e) => setAutoIncludeVpnTag(e.target.checked)}
              className="h-4 w-4 accent-zinc-100"
            />
            Автоматически добавлять теги рекламы VPN (при активном баннере)
          </label>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs text-zinc-400">Базовые теги по умолчанию</label>
            <input
              value={defaultBaseTags}
              onChange={(e) => setDefaultBaseTags(e.target.value)}
              placeholder="#shorts, #рек, #fyp"
              className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-zinc-400">Настраиваемые VPN-теги</label>
            <input
              value={vpnPromoTags}
              onChange={(e) => setVpnPromoTags(e.target.value)}
              placeholder="#vpn, #впн, #обходблокировок"
              className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
            />
          </div>
        </div>

        <div>
          <label className="mb-1 block text-xs text-zinc-400">
            Шаблон авто-описания клипов (переменные: {"{project}"}, {"{part}"}, {"{hook}"}, {"{promo}"})
          </label>
          <input
            value={defaultDescTemplate}
            onChange={(e) => setDefaultDescTemplate(e.target.value)}
            placeholder="Например: {project} · {part} · {promo}"
            className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
          />
        </div>
      </div>

      <div className="space-y-4 rounded-2xl border border-white/[0.08] bg-[#121215] p-5">
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs text-zinc-400">Провайдер LLM</label>
            <select
              value={llmProvider}
              onChange={(e) => setLlmProvider(e.target.value)}
              className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
            >
              <option value="none">Локальные эвристики + бесплатный ИИ-чат (без API)</option>
              <option value="openai">OpenAI</option>
              <option value="openrouter">OpenRouter</option>
              <option value="gemini">Google Gemini (OpenAI-совм.)</option>
              <option value="ollama">Ollama (локальный сервер)</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs text-zinc-400">Модель LLM</label>
            <input
              value={llmModel}
              onChange={(e) => setLlmModel(e.target.value)}
              className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
            />
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs text-zinc-400">
              API Key {settings?.llm_api_key_set ? "(сохранён)" : ""}
            </label>
            <input
              type="password"
              value={llmApiKey}
              onChange={(e) => setLlmApiKey(e.target.value)}
              placeholder={settings?.llm_api_key_set ? "••••••••••••" : "sk-..."}
              className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-zinc-400">Модель Whisper (ASR)</label>
            <select
              value={whisperModel}
              onChange={(e) => setWhisperModel(e.target.value)}
              className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
            >
              <option value="tiny">tiny (мало ОЗУ, быстрая)</option>
              <option value="base">base</option>
              <option value="small">small (рекомендуется)</option>
              <option value="medium">medium</option>
            </select>
          </div>
        </div>

        <div>
          <label className="mb-1 block text-xs text-zinc-400">Custom Base URL (для Ollama / прокси)</label>
          <input
            value={llmBaseUrl}
            onChange={(e) => setLlmBaseUrl(e.target.value)}
            placeholder="http://localhost:11434/v1"
            className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
          />
        </div>

        <div>
          <label className="mb-1 block text-xs text-zinc-400">
            Прокси для скачивания и поиска видео (yt-dlp / YouTube)
          </label>
          <input
            value={ytdlpProxy}
            onChange={(e) => setYtdlpProxy(e.target.value)}
            placeholder="http://127.0.0.1:10809 или socks5://127.0.0.1:10808"
            className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
          />
        </div>
      </div>

      <div className="space-y-4 rounded-2xl border border-white/[0.08] bg-[#121215] p-5">
        <h3 className="text-sm font-semibold text-zinc-100">OAuth2 ключи YouTube &amp; TikTok</h3>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs text-zinc-400">YouTube Client ID</label>
            <input
              value={ytId}
              onChange={(e) => setYtId(e.target.value)}
              className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-zinc-400">
              YouTube Client Secret {settings?.youtube_client_secret_set ? "(сохранён)" : ""}
            </label>
            <input
              type="password"
              value={ytSecret}
              onChange={(e) => setYtSecret(e.target.value)}
              placeholder={settings?.youtube_client_secret_set ? "••••••••" : ""}
              className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
            />
          </div>
        </div>
        <div>
          <label className="mb-1 block text-xs text-zinc-400">YouTube Redirect URI</label>
          <input
            value={ytRedirect}
            onChange={(e) => setYtRedirect(e.target.value)}
            className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
          />
        </div>

        <div className="grid gap-4 border-t border-white/[0.06] pt-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs text-zinc-400">TikTok Client Key</label>
            <input
              value={ttKey}
              onChange={(e) => setTtKey(e.target.value)}
              className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-zinc-400">
              TikTok Client Secret {settings?.tiktok_client_secret_set ? "(сохранён)" : ""}
            </label>
            <input
              type="password"
              value={ttSecret}
              onChange={(e) => setTtSecret(e.target.value)}
              placeholder={settings?.tiktok_client_secret_set ? "••••••••" : ""}
              className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
            />
          </div>
        </div>
        <div>
          <label className="mb-1 block text-xs text-zinc-400">TikTok Redirect URI</label>
          <input
            value={ttRedirect}
            onChange={(e) => setTtRedirect(e.target.value)}
            className="w-full rounded-xl border border-white/10 bg-[#09090B] px-3 py-2 text-sm text-zinc-100"
          />
        </div>
      </div>

      <button
        type="submit"
        className="flex items-center gap-2 rounded-xl bg-zinc-100 px-5 py-2.5 text-sm font-semibold text-zinc-950 hover:bg-white"
      >
        <Save className="h-4 w-4" />
        Сохранить настройки
      </button>
    </form>
  );
}
