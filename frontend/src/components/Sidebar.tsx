import { Film, LayoutTemplate, Send, Settings, Sparkles } from "lucide-react";
import type { HealthStatus } from "../types";

export type NavTab = "projects" | "banners" | "publish" | "settings";

interface SidebarProps {
  activeTab: NavTab;
  onSelectTab: (tab: NavTab) => void;
  health: HealthStatus | null;
}

const NAV_ITEMS: { id: NavTab; label: string; icon: typeof Film }[] = [
  { id: "projects", label: "Проекты и нарезка", icon: Film },
  { id: "banners", label: "Баннер-студия", icon: LayoutTemplate },
  { id: "publish", label: "Аккаунты и публикации", icon: Send },
  { id: "settings", label: "Настройки", icon: Settings },
];

export function Sidebar({ activeTab, onSelectTab, health }: SidebarProps) {
  return (
    <aside className="flex w-72 shrink-0 flex-col justify-between border-r border-slate-800/80 bg-slate-900/70 p-5">
      <div>
        <div className="mb-8 flex items-center gap-3">
          <div className="flex h-10 w-10 items-center justify-center rounded-xl bg-gradient-to-br from-cyan-400 to-indigo-500 text-slate-950 shadow-lg shadow-cyan-500/20">
            <Sparkles className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-lg font-bold tracking-tight text-white">AutoTTVideo</h1>
            <p className="text-xs text-slate-400">AI Shorts + VPN Banner Studio</p>
          </div>
        </div>

        <nav className="space-y-1.5">
          {NAV_ITEMS.map((item) => {
            const Icon = item.icon;
            const active = activeTab === item.id;
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onSelectTab(item.id)}
                className={`flex w-full items-center gap-3 rounded-xl px-3.5 py-2.5 text-left text-sm font-medium transition ${
                  active
                    ? "bg-cyan-500/15 text-cyan-300 ring-1 ring-cyan-500/30"
                    : "text-slate-300 hover:bg-slate-800/70 hover:text-white"
                }`}
              >
                <Icon className="h-4 w-4 shrink-0" />
                <span>{item.label}</span>
              </button>
            );
          })}
        </nav>
      </div>

      <div className="rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 text-xs">
        <div className="mb-2 font-semibold text-slate-300">Состояние движка</div>
        <div className="space-y-1.5 text-slate-400">
          <div className="flex items-center justify-between">
            <span>API & FFmpeg</span>
            <span className={health?.ffmpeg_available ? "text-emerald-400" : "text-amber-400"}>
              {health?.ffmpeg_available ? "Готов" : "Проверка..."}
            </span>
          </div>
          <div className="flex items-center justify-between">
            <span>Whisper ASR</span>
            <span className={health?.whisper_available ? "text-emerald-400" : "text-slate-400"}>
              {health?.whisper_available ? "Локально" : "Опционально"}
            </span>
          </div>
          <div className="flex items-center justify-between">
            <span>Очередь</span>
            <span className="text-cyan-300">{health?.queue_backend || "—"}</span>
          </div>
          <div className="flex items-center justify-between">
            <span>БД</span>
            <span className="text-slate-300">{health?.database_backend || "—"}</span>
          </div>
        </div>
      </div>
    </aside>
  );
}
