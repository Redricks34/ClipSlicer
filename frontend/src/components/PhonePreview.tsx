import { mediaUrl } from "../api/client";
import type { Banner, Clip } from "../types";

interface PhonePreviewProps {
  clip: Clip | null;
  banner: Banner | null;
}

export function PhonePreview({ clip, banner }: PhonePreviewProps) {
  if (!clip) {
    return (
      <div className="flex h-[540px] w-[304px] items-center justify-center rounded-[2.2rem] border-4 border-slate-800 bg-slate-950 p-6 text-center text-sm text-slate-500">
        Выберите клип слева, чтобы увидеть 9:16 превью с верхним баннером и субтитрами
      </div>
    );
  }

  return (
    <div className="flex flex-col items-center gap-3">
      <div className="relative h-[540px] w-[304px] overflow-hidden rounded-[2.2rem] border-4 border-slate-700 bg-black shadow-2xl">
        {clip.status === "ready" && clip.media_url ? (
          <video
            key={clip.media_url + clip.updated_at}
            src={mediaUrl(clip.media_url)}
            controls
            playsInline
            loop
            className="h-full w-full object-cover"
          />
        ) : (
          <div className="relative flex h-full w-full flex-col items-center justify-center bg-gradient-to-b from-slate-900 via-slate-950 to-slate-900 p-4">
            {/* Top VPN banner zone preview */}
            <div
              className="absolute inset-x-3 rounded-xl border border-cyan-400/50 bg-slate-900/90 px-3 py-2 text-center shadow-lg"
              style={{ top: `${Math.round((banner?.top_margin ?? 64) * 0.28)}px` }}
            >
              <div className="text-[11px] font-bold text-cyan-300">
                {banner ? banner.name : "Верхний VPN-баннер"}
              </div>
              <div className="text-[10px] text-slate-300">Safe-zone сверху</div>
            </div>

            <div className="w-full rounded-lg border border-slate-700/70 bg-slate-800/80 py-14 text-center">
              <div className="text-xs font-medium text-slate-300">
                {clip.crop_mode === "smart_crop" ? "9:16 Умный кроп" : "16:9 Кино-кадр по центру"}
              </div>
              <div className="mt-1 text-[11px] text-amber-300">
                {clip.status === "rendering" ? "Идёт рендер FFmpeg..." : clip.status}
              </div>
            </div>

            <div className="mt-6 rounded-md bg-black/70 px-3 py-1.5 text-center text-xs font-extrabold text-yellow-300">
              {clip.subtitles_json[0]?.text || "Караоке-субтитры"}
            </div>
          </div>
        )}
      </div>
      <div className="text-xs text-slate-400">
        Формат: 1080×1920 (9:16) · Баннер сверху ({banner?.top_margin ?? 64}px)
      </div>
    </div>
  );
}
