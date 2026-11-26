import { Cpu, Film, FolderOpen, LayoutTemplate, Scissors, Send, Settings, Zap } from "lucide-react";
import type { HealthStatus } from "../types";

export type NavTab = "projects" | "banners" | "publish" | "files" | "settings";

interface SidebarProps {
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  health: HealthStatus | null;
  renderDevice: "cpu" | "gpu";
  onChangeRenderDevice: (device: "cpu" | "gpu") => Promise<void>;
}

const NAV_ITEMS: { id: NavTab; label: string; icon: typeof Film }[] = [
  { id: "projects", label: "Проекты и нарезка", icon: Film },
  { id: "banners", label: "Баннер-студия", icon: LayoutTemplate },
  { id: "publish", label: "Аккаунты и публикации", icon: Send },
  { id: "files", label: "Файловый менеджер", icon: FolderOpen },
  { id: "settings", label: "Настройки", icon: Settings },
];

export function Sidebar({
  activeTab,
  onSelectTab,
  health,
  renderDevice,
  onChangeRenderDevice,
}: SidebarProps) {
  const gpuEncoderLabel = health?.gpu_encoder
    ? health.gpu_encoder.replace("h264_", "").toUpperCase()
    : null;

  return (
    <aside className="flex w-72 shrink-0 flex-col justify-between border-r border-white/[0.08] bg-[#101013] p-5">
      <div>
        <div className="mb-8 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-white/15 bg-zinc-100 text-zinc-950">
            <Scissors className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-base font-semibold tracking-tight text-zinc-100">AutoTTVideo</h1>
            <p className="text-xs text-zinc-400">Shorts &amp; Reels Studio</p>
          </div>
        </div>

        <nav className="space-y-1">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onSelectTab(item.id)}
                className={`flex w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-left text-sm font-medium transition-[background-color,color,transform] duration-150 active:scale-[0.98] ${
                  active
                    ? "bg-zinc-800/90 text-zinc-50 ring-1 ring-white/15"
                    : "text-zinc-400 hover:bg-zinc-900 hover:text-zinc-100"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>
      </div>

      <div className="space-y-3">
        {/* CPU / GPU Render Mode Toggle */}
        <div className="rounded-xl border border-white/[0.08] bg-[#09090B] p-3">
          <div className="mb-2 flex items-center justify-between text-xs">
            <span className="font-medium text-zinc-300">Режим рендера</span>
            <span className="text-[11px] text-zinc-500">
              {gpuEncoderLabel ? `GPU: ${gpuEncoderLabel}` : "x264"}
            </span>
          </div>
          <div className="grid grid-cols-2 gap-1 rounded-lg bg-zinc-900 p-1">
            <button
              type="button"
              onClick={() => void onChangeRenderDevice("cpu")}
              className={`flex items-center justify-center gap-1.5 rounded-md py-1.5 text-xs font-medium transition-[background-color,color] duration-150 ${
                renderDevice === "cpu"
                  ? "bg-zinc-100 text-zinc-950"
                  : "text-zinc-400 hover:text-zinc-100"
              }`}
            >
              <Cpu className="h-3.5 w-3.5" />
              CPU
            </button>
            <button
              type="button"
              onClick={() => void onChangeRenderDevice("gpu")}
              className={`flex items-center justify-center gap-1.5 rounded-md py-1.5 text-xs font-medium transition-[background-color,color] duration-150 ${
                renderDevice === "gpu"
                  ? "bg-zinc-100 text-zinc-950"
                  : "text-zinc-400 hover:text-zinc-100"
              }`}
              title={gpuEncoderLabel ? `Аппаратный кодек: ${gpuEncoderLabel}` : "Автопереключение на CPU при отсутствии GPU"}
            >
              <Zap className="h-3.5 w-3.5" />
              GPU
            </button>
          </div>
        </div>

        {/* Engine Diagnostics */}
        <div className="rounded-xl border border-white/[0.08] bg-[#09090B] p-3.5 text-xs">
          <div className="mb-2 font-medium text-zinc-300">Движок</div>
          <div className="space-y-1.5 text-zinc-400">
            <div className="flex items-center justify-between">
              <span>FFmpeg</span>
              <span className={health?.ffmpeg_available ? "text-zinc-200" : "text-zinc-500"}>
                {health?.ffmpeg_available ? "Готов" : "Проверка..."}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span>Whisper ASR</span>
              <span className={health?.whisper_available ? "text-zinc-200" : "text-zinc-500"}>
                {health?.whisper_available ? "Локально" : "Выкл"}
              </span>
            </div>
            <div className="flex items-center justify-between">
              <span>Очередь / БД</span>
              <span className="text-zinc-300">
                {health?.queue_backend || "—"} · {health?.database_backend || "—"}
              </span>
            </div>
          </div>
        </div>
      </div>
    </aside>
  );
}
