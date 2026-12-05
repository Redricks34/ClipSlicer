export interface HealthStatus {
  status: string;
  app_name: string;
  ffmpeg_available: boolean;
  ffprobe_available: boolean;
  gpu_encoder: string | null;
  render_device: "cpu" | "gpu";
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

export type LayerAnimation =
  | "none"
  | "float"
  | "pulse"
  | "spin"
  | "swing"
  | "slide_in"
  | "shake"
  | "blink";

export interface BannerLayer {
  id: string;
  name: string;
  image_base64?: string | null;
  image_url?: string | null;
  x_pct: number;
  y_pct: number;
  scale_pct: number;
  opacity: number;
  animation: LayerAnimation;
}

export interface Banner {
  id: string;
  name: string;
  source_type: "generated" | "uploaded";
  mime_type: string;
  width: number;
  height: number;
  top_margin: number;
  placement_x: number | null;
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
  effect: "pulse" | "shimmer" | "glow" | "marquee" | "bounce" | "none";
  width: number;
  height: number;
  top_margin: number;
  placement_x: number | null;
  opacity: number;
  duration_sec: number;
  fps: number;
  logo_base64?: string | null;
  show_background: boolean;
  show_cta: boolean;
  border_radius: number;
  layers: BannerLayer[];
}

export interface Clip {
  id: string;
  project_id: string;
  banner_id: string | null;
  title: string;
  description: string;
  hook_text: string;
  reason: string;
  viral_score: number;
  block_index: number | null;
  block_title: string;
  part_index: number | null;
  part_total: number | null;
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
  slicing_mode: "blocks" | "single";
  block_duration_sec: number;
  part_duration_sec: number;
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
  batch_group_id: string | null;
  queue_order: number;
  attempts: number;
  remote_post_id: string | null;
  remote_url: string | null;
  error_message: string | null;
  clip_thumbnail_url: string | null;
  clip_media_url: string | null;
  clip_duration_sec: number | null;
  block_index: number | null;
  part_index: number | null;
  part_total: number | null;
  created_at: string;
  updated_at: string;
}

export interface TagSuggestionResult {
  suggested_tags: string[];
  content_tags: string[];
  base_tags: string[];
  vpn_tags: string[];
}

export interface AppSettings {
  llm_provider: string;
  llm_base_url: string;
  llm_model: string;
  llm_api_key_set: boolean;
  whisper_model: string;
  render_device: "cpu" | "gpu";
  auto_delete_published_clips: boolean;
  skip_series_intro: boolean;
  auto_generate_tags: boolean;
  auto_include_vpn_tag: boolean;
  default_base_tags: string;
  vpn_promo_tags: string;
  default_description_template: string;
  ytdlp_proxy: string;
  youtube_client_id: string;
  youtube_redirect_uri: string;
  youtube_client_secret_set: boolean;
  tiktok_client_key: string;
  tiktok_redirect_uri: string;
  tiktok_client_secret_set: boolean;
}

export interface VideoSearchCandidate {
  id: string;
  title: string;
  url: string;
  duration_sec: number | null;
  duration_label: string;
  channel: string;
  view_count: number | null;
  thumbnail_url: string;
}

export interface AssistantChatResponse {
  reply: string;
  search_query: string;
  parsed_min_duration_sec: number | null;
  parsed_max_duration_sec: number | null;
  videos: VideoSearchCandidate[];
}

export interface StorageFileItem {
  relative_path: string;
  name: string;
  category: "clips" | "uploads" | "banners" | "temp";
  size_bytes: number;
  modified_at: string;
  media_url: string | null;
  project_id: string | null;
  project_title: string | null;
  clip_id: string | null;
  clip_title: string | null;
  status: string;
  is_orphan: boolean;
}

export interface StorageSummary {
  total_bytes: number;
  free_disk_bytes: number;
  uploads_bytes: number;
  clips_bytes: number;
  banners_bytes: number;
  temp_bytes: number;
  items: StorageFileItem[];
}
