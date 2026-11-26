import { useState } from "react";
import { ChevronDown, ChevronUp, Link2, MessageSquare, Play, Search } from "lucide-react";
import { api } from "../api/client";
import type { VideoSearchCandidate } from "../types";

interface VideoFinderChatProps {
  onSelectUrl: (url: string, title?: string) => void;
  onQuickStartUrl: (url: string, title?: string) => Promise<void>;
}

interface ChatEntry {
  id: string;
  role: "user" | "assistant";
  content: string;
  videos?: VideoSearchCandidate[];
}

const EXAMPLE_PROMPTS = [
  "Найди ролик интернов на час и больше",
  "Найди стрим или подкаст от 2 часов",
  "Найди смешную нарезку или сериал от 30 минут",
];

export function VideoFinderChat({ onSelectUrl, onQuickStartUrl }: VideoFinderChatProps) {
  const [expanded, setExpanded] = useState(true);
  const [input, setInput] = useState("");
  const [busy, setBusy] = useState(false);
  const [startingId, setStartingId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatEntry[]>([
    {
      id: "welcome",
      role: "assistant",
      content:
        "Бесплатный встроенный ИИ-поиск: опишите, какое видео найти и какой длительности (например, «найди ролик интернов на час и больше»).",
    },
  ]);

  const sendMessage = async (text: string) => {
    const trimmed = text.trim();
    if (!trimmed || busy) return;
    setError(null);
    const userTurn: ChatEntry = { id: `u-${Date.now()}`, role: "user", content: trimmed };
    const nextHistory = [...messages, userTurn];
    setMessages(nextHistory);
    setInput("");
    setBusy(true);
    try {
      const res = await api.assistantChat({
        message: trimmed,
        history: nextHistory.slice(-8).map((m) => ({ role: m.role, content: m.content })),
      });
      setMessages((prev) => [
        ...prev,
        {
          id: `a-${Date.now()}`,
          role: "assistant",
          content: res.reply,
          videos: res.videos,
        },
      ]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Ошибка поиска видео");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="rounded-2xl border border-white/[0.08] bg-[#121215]">
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="flex w-full items-center justify-between px-5 py-3.5 text-left"
      >
        <div className="flex items-center gap-2.5">
          <div className="flex h-7 w-7 items-center justify-center rounded-lg border border-white/10 bg-zinc-900 text-zinc-200">
            <MessageSquare className="h-3.5 w-3.5" />
          </div>
          <div>
            <div className="text-sm font-semibold text-zinc-100">ИИ-подбор видео для скачивания</div>
            <div className="text-xs text-zinc-400">Бесплатный локальный ассистент без ключей API</div>
          </div>
        </div>
        {expanded ? (
          <ChevronUp className="h-4 w-4 text-zinc-400" />
        ) : (
          <ChevronDown className="h-4 w-4 text-zinc-400" />
        )}
      </button>

      {expanded && (
        <div className="space-y-3 border-t border-white/[0.06] px-5 py-4">
          <div className="flex flex-wrap gap-2">
            {EXAMPLE_PROMPTS.map((prompt) => (
              <button
                key={prompt}
                type="button"
                onClick={() => void sendMessage(prompt)}
                className="rounded-lg border border-white/10 bg-[#09090B] px-2.5 py-1 text-xs text-zinc-300 transition hover:border-white/25 hover:text-zinc-100"
              >
                {prompt}
              </button>
            ))}
          </div>

          <div className="max-h-72 space-y-3 overflow-y-auto pr-1">
            {messages.map((msg) => (
              <div
                key={msg.id}
                className={`rounded-xl px-3.5 py-2.5 text-xs ${
                  msg.role === "user"
                    ? "ml-auto max-w-[85%] border border-white/15 bg-zinc-800 text-zinc-100"
                    : "border border-white/[0.06] bg-[#09090B] text-zinc-300"
                }`}
              >
                <div className="leading-relaxed">{msg.content}</div>
                {msg.videos && msg.videos.length > 0 && (
                  <div className="mt-3 grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
                    {msg.videos.map((v) => (
                      <div
                        key={v.id}
                        className="flex flex-col justify-between rounded-xl border border-white/[0.08] bg-[#121215] p-2.5"
                      >
                        <div>
                          {v.thumbnail_url && (
                            <img
                              src={v.thumbnail_url}
                              alt={v.title}
                              className="mb-2 h-24 w-full rounded-lg bg-zinc-950 object-cover outline outline-1 -outline-offset-1 outline-white/10"
                            />
                          )}
                          <div className="line-clamp-2 text-xs font-medium text-zinc-100">{v.title}</div>
                          <div className="mt-1 flex items-center justify-between text-[11px] text-zinc-400">
                            <span className="truncate">{v.channel}</span>
                            <span className="shrink-0 rounded bg-zinc-800 px-1.5 py-0.5 font-mono text-[10px] text-zinc-200">
                              {v.duration_label}
                            </span>
                          </div>
                        </div>

                        <div className="mt-2.5 flex gap-1.5">
                          <button
                            type="button"
                            onClick={() => onSelectUrl(v.url, v.title)}
                            className="flex flex-1 items-center justify-center gap-1 rounded-lg border border-white/10 bg-zinc-900 px-2 py-1.5 text-[11px] font-medium text-zinc-200 hover:bg-zinc-800"
                          >
                            <Link2 className="h-3 w-3" />
                            В форму
                          </button>
                          <button
                            type="button"
                            disabled={startingId === v.id}
                            onClick={async () => {
                              setStartingId(v.id);
                              try {
                                await onQuickStartUrl(v.url, v.title);
                              } finally {
                                setStartingId(null);
                              }
                            }}
                            className="flex flex-1 items-center justify-center gap-1 rounded-lg bg-zinc-100 px-2 py-1.5 text-[11px] font-semibold text-zinc-950 hover:bg-white disabled:opacity-50"
                          >
                            <Play className="h-3 w-3" />
                            {startingId === v.id ? "..." : "Нарезать"}
                          </button>
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>

          {error && (
            <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-200">
              {error}
            </div>
          )}

          <form
            onSubmit={(e) => {
              e.preventDefault();
              void sendMessage(input);
            }}
            className="flex gap-2"
          >
            <input
              value={input}
              onChange={(e) => setInput(e.target.value)}
              placeholder="Например: найди ролик интернов на час и больше..."
              className="flex-1 rounded-xl border border-white/10 bg-[#09090B] px-3.5 py-2 text-sm text-zinc-100 placeholder:text-zinc-500 focus:border-zinc-400 focus:outline-none"
            />
            <button
              type="submit"
              disabled={busy || !input.trim()}
              className="flex items-center gap-1.5 rounded-xl bg-zinc-100 px-4 py-2 text-xs font-semibold text-zinc-950 transition hover:bg-white active:scale-[0.98] disabled:opacity-45"
            >
              <Search className="h-3.5 w-3.5" />
              {busy ? "Поиск..." : "Найти"}
            </button>
          </form>
        </div>
      )}
    </div>
  );
}
