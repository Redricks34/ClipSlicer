import type {
  AppSettings,
  AssistantChatResponse,
  Banner,
  BannerGeneratePayload,
  Clip,
  HealthStatus,
  Project,
  PublicationJob,
  SocialAccount,
  StorageSummary,
  TagSuggestionResult,
} from "../types";

const API_BASE = ((import.meta as unknown as { env?: Record<string, string> }).env?.VITE_API_BASE_URL || "").replace(/\/$/, "");

export function mediaUrl(path: string | null | undefined): string {
  if (!path) return "";
  if (path.startsWith("http://") || path.startsWith("https://")) return path;
  return `${API_BASE}${path}`;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const isFormData = typeof FormData !== "undefined" && init?.body instanceof FormData;
  const headers: Record<string, string> = isFormData ? {} : { "Content-Type": "application/json" };
  const res = await fetch(`${API_BASE}/api/v1${path}`, {
    ...init,
    headers: {
      ...headers,
      ...(init?.headers as Record<string, string> | undefined),
    },
  });

  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    try {
      const txt = await res.text();
      if (txt) {
        const parsed = JSON.parse(txt);
        message = parsed.detail || parsed.message || txt;
      }
    } catch {
      // keep fallback message
    }
    throw new Error(message);
  }

  if (res.status === 204) {
    return undefined as T;
  }
  return (await res.json()) as T;
}

export const api = {
  getHealth: () => request<HealthStatus>("/health"),

  listProjects: () => request<Project[]>("/projects"),
  getProject: (id: string) => request<Project>(`/projects/${id}`),
  startProject: (id: string) => request<Project>(`/projects/${id}/start`, { method: "POST" }),
  deleteProject: (id: string) => request<void>(`/projects/${id}`, { method: "DELETE" }),
  createProjectFromUrl: (body: {
    title: string;
    source_url: string;
    crop_mode: string;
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
    autopilot_account_ids: string[];
    autopilot_interval_hours: number;
  }) =>
    request<Project>("/projects/from-url", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  createProjectUpload: (formData: FormData) =>
    request<Project>("/projects/upload", {
      method: "POST",
      body: formData,
    }),

  updateClip: (id: string, body: Partial<Clip>) =>
    request<Clip>(`/clips/${id}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  rerenderClip: (id: string) =>
    request<Clip>(`/clips/${id}/render`, { method: "POST" }),
  suggestClipTags: (id: string) =>
    request<TagSuggestionResult>(`/clips/${id}/suggest-tags`, { method: "POST" }),
  applyBlockMeta: (body: {
    project_id: string;
    block_index: number | null;
    description?: string;
    hashtags_json?: string[];
  }) =>
    request<{ updated_count: number }>("/clips/apply-block-meta", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  deleteClip: (id: string) =>
    request<void>(`/clips/${id}`, { method: "DELETE" }),

  listBanners: () => request<Banner[]>("/banners"),
  generateBanner: (body: BannerGeneratePayload) =>
    request<Banner>("/banners/generate", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  uploadBanner: (formData: FormData) =>
    request<Banner>("/banners/upload", {
      method: "POST",
      body: formData,
    }),
  updateBanner: (id: string, body: Partial<Banner>) =>
    request<Banner>(`/banners/${id}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  deleteBanner: (id: string) =>
    request<void>(`/banners/${id}`, { method: "DELETE" }),

  assistantChat: (body: { message: string; history: { role: "user" | "assistant"; content: string }[] }) =>
    request<AssistantChatResponse>("/assistant/chat", {
      method: "POST",
      body: JSON.stringify(body),
    }),

  listAccounts: () => request<SocialAccount[]>("/social/accounts"),
  updateAccountMode: (id: string, tiktok_publish_mode: "INBOX_DRAFT" | "DIRECT_POST") =>
    request<SocialAccount>(`/social/accounts/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ tiktok_publish_mode }),
    }),
  deleteAccount: (id: string) =>
    request<void>(`/social/accounts/${id}`, { method: "DELETE" }),
  getYoutubeAuthUrl: () => request<{ platform: string; auth_url: string }>("/social/youtube/auth-url"),
  getTiktokAuthUrl: () => request<{ platform: string; auth_url: string }>("/social/tiktok/auth-url"),

  listPublications: () => request<PublicationJob[]>("/publications"),
  createPublication: (body: {
    clip_id: string;
    account_id: string;
    title?: string;
    description?: string;
    tags?: string[];
    privacy_status?: string;
    scheduled_at?: string | null;
    publish_now?: boolean;
  }) =>
    request<PublicationJob>("/publications", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  batchSchedule: (body: {
    clip_ids: string[];
    account_ids: string[];
    interval_hours?: number;
    interval_minutes?: number;
    block_gap_minutes?: number;
    privacy_status?: string;
    start_at?: string | null;
  }) =>
    request<PublicationJob[]>("/publications/batch", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  reorderPublications: (jobIds: string[]) =>
    request<PublicationJob[]>("/publications/reorder", {
      method: "POST",
      body: JSON.stringify({ job_ids: jobIds }),
    }),
  updatePublication: (
    jobId: string,
    body: { title?: string; description?: string; tags_json?: string[]; scheduled_at?: string; queue_order?: number },
  ) =>
    request<PublicationJob>(`/publications/${jobId}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  deletePublication: (jobId: string) =>
    request<void>(`/publications/${jobId}`, { method: "DELETE" }),
  publishNow: (jobId: string) =>
    request<PublicationJob>(`/publications/${jobId}/publish-now`, { method: "POST" }),
  cancelPublication: (jobId: string) =>
    request<PublicationJob>(`/publications/${jobId}/cancel`, { method: "POST" }),
  retryPublication: (jobId: string) =>
    request<PublicationJob>(`/publications/${jobId}/retry`, { method: "POST" }),

  listFiles: () => request<StorageSummary>("/files"),
  deleteFiles: (paths: string[], deleteDbRecords = false) =>
    request<{ deleted_count: number; freed_bytes: number }>("/files/delete", {
      method: "POST",
      body: JSON.stringify({ paths, delete_db_records: deleteDbRecords }),
    }),
  cleanupOrphans: () =>
    request<{ deleted_count: number; freed_bytes: number }>("/files/cleanup-orphans", {
      method: "POST",
    }),

  getSettings: () => request<AppSettings>("/settings"),
  updateSettings: (body: Record<string, string | boolean>) =>
    request<AppSettings>("/settings", {
      method: "PUT",
      body: JSON.stringify(body),
    }),
};

export function subscribeProjectEvents(
  projectId: string,
  onEvent: (ev: {
    project_id: string;
    status: string;
    progress_pct?: number;
    stage_message?: string;
    error_message?: string | null;
  }) => void,
): () => void {
  const source = new EventSource(`${API_BASE}/api/v1/projects/${projectId}/events`);
  source.onmessage = (msg) => {
    try {
      onEvent(JSON.parse(msg.data));
    } catch {
      // ignore malformed event
    }
  };
  return () => source.close();
}
