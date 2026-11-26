export interface HealthStatus {
  status: string;
  app_name: string;
  ffmpeg_available: boolean;
  ffprobe_available: boolean;
  whisper_available: boolean;
  queue_backend: string;
  database_backend: string;
}

export interface SubtitleWord {
  word: string;
  start: number;
  end: number;
}

export interface SubtitleSegment {
  start: number;
  end: number;
  text: string;
  words: SubtitleWord[];
}

export interface Banner {
  id: string;
  name: string;
  source_type: "generated" | "uploaded";
  mime_type: string;
  width: number;
  height: number;
  top_margin: number;
  opacity: number;
  media_url: string;
  preview_url: string | null;
  config_json: Record<string, unknown>;
  created_at: string;
}

export interface BannerGeneratePayload {
  name: string;
  brand_name: string;
  headline: string;
  promo_code: string;
  cta_text: string;
  primary_color: string;
  secondary_color: string;
  accent_color: string;
  text_color: string;
  effect: "pulse" | "shimmer" | "glow" | "marquee" | "bounce";
  width: number;
  height: number;
  top_margin: number;
  opacity: number;
  duration_sec: number;
  fps: number;
  logo_base64?: string | null;
}

export interface Clip {
  id: string;
  project_id: string;
  banner_id: string | null;
  title: string;
  hook_text: string;
  reason: string;
  viral_score: number;
  start_time: number;
  end_time: number;
  crop_mode: "cinema_blur" | "cinema_dark" | "smart_crop";
  subtitle_preset: string;
  subtitles_json: SubtitleSegment[];
  hashtags_json: string[];
  media_url: string | null;
  thumbnail_url: string | null;
  status: string;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface Project {
  id: string;
  title: string;
  source_type: "upload" | "url";
  source_url: string | null;
  duration_sec: number | null;
  width: number | null;
  height: number | null;
  crop_mode: "cinema_blur" | "cinema_dark" | "smart_crop";
  subtitle_preset: string;
  language: string;
  max_clips: number;
  min_clip_sec: number;
  max_clip_sec: number;
  banner_id: string | null;
  autopilot_enabled: boolean;
  autopilot_account_ids_json: string[];
  autopilot_interval_hours: number;
  status: string;
  progress_pct: number;
  stage_message: string;
  error_message: string | null;
  created_at: string;
  updated_at: string;
  clips: Clip[];
}

export interface SocialAccount {
  id: string;
  platform: "youtube" | "tiktok";
  account_name: string;
  external_id: string;
  avatar_url: string | null;
  tiktok_publish_mode: "INBOX_DRAFT" | "DIRECT_POST";
  expires_at: string | null;
  created_at: string;
}

export interface PublicationJob {
  id: string;
  clip_id: string;
  account_id: string;
  platform: "youtube" | "tiktok";
  title: string;
  description: string;
  tags_json: string[];
  privacy_status: string;
  scheduled_at: string | null;
  status: string;
  attempts: number;
  remote_post_id: string | null;
  remote_url: string | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface AppSettings {
  llm_provider: string;
  llm_base_url: string;
  llm_model: string;
  llm_api_key_set: boolean;
  whisper_model: string;
  ytdlp_proxy: string;
  youtube_client_id: string;
  youtube_redirect_uri: string;
  youtube_client_secret_set: boolean;
  tiktok_client_key: string;
  tiktok_redirect_uri: string;
  tiktok_client_secret_set: boolean;
}
