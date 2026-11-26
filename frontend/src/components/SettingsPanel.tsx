import { useEffect, useState } from "react";
import { Save } from "lucide-react";
import type { AppSettings } from "../types";

interface SettingsPanelProps {
  settings: AppSettings | null;
  onSave: (patch: Record<string, string>) => Promise<void>;
}

export function SettingsPanel({ settings, onSave }: SettingsPanelProps) {
  const [llmProvider, setLlmProvider] = useState("none");
  const [llmModel, setLlmModel] = useState("gpt-4o-mini");
  const [llmBaseUrl, setLlmBaseUrl] = useState("");
  const [llmApiKey, setLlmApiKey] = useState("");
  const [whisperModel, setWhisperModel] = useState("small");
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
        <h2 className="text-2xl font-bold text-white">ИИ-провайдер для поиска моментов</h2>
        <p className="text-sm text-slate-400">
          Секретные ключи и токены шифруются через Fernet и никогда не отдаются обратно в открытом виде.
        </p>
      </div>

      {savedNotice && (
        <div className="rounded-xl border border-emerald-500/40 bg-emerald-500/10 px-4 py-2.5 text-sm text-emerald-300">
          Настройки сохранены
        </div>
      )}

      <div className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs text-slate-300">Провайдер LLM</label>
            <select
              value={llmProvider}
              onChange={(e) => setLlmProvider(e.target.value)}
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            >
              <option value="none">Локальные эвристики (без API)</option>
              <option value="openai">OpenAI</option>
              <option value="openrouter">OpenRouter</option>
              <option value="gemini">Google Gemini (OpenAI-совм.)</option>
              <option value="ollama">Ollama (локальный сервер)</option>
            </select>
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-300">Модель LLM</label>
            <input
              value={llmModel}
              onChange={(e) => setLlmModel(e.target.value)}
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            />
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs text-slate-300">
              API Key {settings?.llm_api_key_set ? "(сохранён)" : ""}
            </label>
            <input
              type="password"
              value={llmApiKey}
              onChange={(e) => setLlmApiKey(e.target.value)}
              placeholder={settings?.llm_api_key_set ? "••••••••••••" : "sk-..."}
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-300">Модель Whisper (ASR)</label>
            <select
              value={whisperModel}
              onChange={(e) => setWhisperModel(e.target.value)}
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            >
              <option value="tiny">tiny (самая быстрая)</option>
              <option value="base">base</option>
              <option value="small">small (рекомендуется)</option>
              <option value="medium">medium</option>
            </select>
          </div>
        </div>

        <div>
          <label className="mb-1 block text-xs text-slate-300">Custom Base URL (для Ollama / прокси)</label>
          <input
            value={llmBaseUrl}
            onChange={(e) => setLlmBaseUrl(e.target.value)}
            placeholder="http://host.docker.internal:11434/v1"
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          />
        </div>

        <div>
          <label className="mb-1 block text-xs text-slate-300">
            Прокси для скачивания видео (yt-dlp / YouTube)
          </label>
          <input
            value={ytdlpProxy}
            onChange={(e) => setYtdlpProxy(e.target.value)}
            placeholder="http://host.docker.internal:10808 или socks5://host.docker.internal:10808"
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          />
          <p className="mt-1 text-[11px] text-slate-500">
            Укажите локальный HTTP/SOCKS5 порт вашего VPN-клиента на хосте, если YouTube недоступен из Docker напрямую.
          </p>
        </div>
      </div>

      <div className="space-y-4 rounded-2xl border border-slate-800 bg-slate-900/60 p-5">
        <h3 className="font-semibold text-white">OAuth2 ключи YouTube & TikTok</h3>
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="mb-1 block text-xs text-slate-300">YouTube Client ID</label>
            <input
              value={ytId}
              onChange={(e) => setYtId(e.target.value)}
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-300">
              YouTube Client Secret {settings?.youtube_client_secret_set ? "(сохранён)" : ""}
            </label>
            <input
              type="password"
              value={ytSecret}
              onChange={(e) => setYtSecret(e.target.value)}
              placeholder={settings?.youtube_client_secret_set ? "••••••••" : ""}
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            />
          </div>
        </div>
        <div>
          <label className="mb-1 block text-xs text-slate-300">YouTube Redirect URI</label>
          <input
            value={ytRedirect}
            onChange={(e) => setYtRedirect(e.target.value)}
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          />
        </div>

        <div className="grid gap-4 sm:grid-cols-2 border-t border-slate-800 pt-4">
          <div>
            <label className="mb-1 block text-xs text-slate-300">TikTok Client Key</label>
            <input
              value={ttKey}
              onChange={(e) => setTtKey(e.target.value)}
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            />
          </div>
          <div>
            <label className="mb-1 block text-xs text-slate-300">
              TikTok Client Secret {settings?.tiktok_client_secret_set ? "(сохранён)" : ""}
            </label>
            <input
              type="password"
              value={ttSecret}
              onChange={(e) => setTtSecret(e.target.value)}
              placeholder={settings?.tiktok_client_secret_set ? "••••••••" : ""}
              className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
            />
          </div>
        </div>
        <div>
          <label className="mb-1 block text-xs text-slate-300">TikTok Redirect URI</label>
          <input
            value={ttRedirect}
            onChange={(e) => setTtRedirect(e.target.value)}
            className="w-full rounded-xl border border-slate-700 bg-slate-950 px-3 py-2 text-sm text-white"
          />
        </div>
      </div>

      <button
        type="submit"
        className="flex items-center gap-2 rounded-xl bg-cyan-500 px-5 py-2.5 text-sm font-semibold text-slate-950 hover:bg-cyan-400"
      >
        <Save className="h-4 w-4" />
        Сохранить настройки
      </button>
    </form>
  );
}
