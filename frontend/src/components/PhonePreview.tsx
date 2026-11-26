import { mediaUrl } from "../api/client";
import type { Banner, Clip } from "../types";

interface PhonePreviewProps {
  clip: Clip | null;
  banner: Banner | null;
}

export function PhonePreview({ clip, banner }: PhonePreviewProps) {
  if (!clip) {
    return (
      <div className="flex h-[540px] w-[304px] items-center justify-center rounded-[2.2rem] border-4 border-zinc-800 bg-[#09090B] p-6 text-center text-sm text-zinc-500">
        Выберите клип слева, чтобы увидеть 9:16 превью с баннером и субтитрами
      </div>
    );
  }

  const topPct = Math.max(0, Math.min(92, ((banner?.top_margin ?? 64) / 1920) * 100));
  const leftPct = banner?.placement_x !== null && banner?.placement_x !== undefined
    ? Math.max(0, Math.min(85, (banner.placement_x / 1080) * 100))
    : null;
  const widthPct = Math.max(18, Math.min(100, ((banner?.width ?? 980) / 1080) * 100));

  return (
    <div className="flex flex-col items-center gap-3">
      <div className="relative h-[540px] w-[304px] overflow-hidden rounded-[2.2rem] border-4 border-zinc-800 bg-black shadow-2xl">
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
          <div className="relative flex h-full w-full flex-col items-center justify-center bg-[#0D0D10] p-4">
            <div
              className="absolute rounded-xl border border-white/20 bg-zinc-900/90 px-3 py-2 text-center"
              style={{
                top: `${topPct}%`,
                width: `${widthPct}%`,
                left: leftPct !== null ? `${leftPct}%` : "50%",
                transform: leftPct !== null ? undefined : "translateX(-50%)",
              }}
            >
              <div className="truncate text-[11px] font-semibold text-zinc-100">
                {banner ? banner.name : "Баннер"}
              </div>
              <div className="text-[10px] text-zinc-400">
                {banner ? `${banner.width}×${banner.height} (y=${banner.top_margin})` : "Safe-zone"}
              </div>
            </div>

            <div className="w-full rounded-lg border border-white/10 bg-zinc-900/80 py-14 text-center">
              <div className="text-xs font-medium text-zinc-300">
                {clip.crop_mode === "smart_crop" ? "9:16 Умный кроп" : "16:9 Кино-кадр по центру"}
              </div>
              <div className="mt-1 text-[11px] text-zinc-400">
                {clip.status === "rendering"
                  ? "Идёт рендер FFmpeg..."
                  : clip.status === "published_cleaned"
                    ? "Опубликован · файл очищен"
                    : clip.status}
              </div>
            </div>

            <div className="mt-6 rounded-md bg-black/75 px-3 py-1.5 text-center text-xs font-bold text-zinc-100">
              {clip.subtitles_json[0]?.text || "Караоке-субтитры"}
            </div>
          </div>
        )}
      </div>
      <div className="font-mono text-[11px] text-zinc-400">
        1080×1920 · Позиция Y: {banner?.top_margin ?? 64}px
      </div>
    </div>
  );
}
