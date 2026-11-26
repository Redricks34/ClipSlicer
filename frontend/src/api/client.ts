import type {
  AppSettings,
  Banner,
  BannerGeneratePayload,
  Clip,
  HealthStatus,
  Project,
  PublicationJob,
  SocialAccount,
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
  deleteBanner: (id: string) =>
    request<void>(`/banners/${id}`, { method: "DELETE" }),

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
    interval_hours: number;
    privacy_status?: string;
    start_at?: string | null;
  }) =>
    request<PublicationJob[]>("/publications/batch", {
      method: "POST",
      body: JSON.stringify(body),
    }),
  publishNow: (jobId: string) =>
    request<PublicationJob>(`/publications/${jobId}/publish-now`, { method: "POST" }),
  cancelPublication: (jobId: string) =>
    request<PublicationJob>(`/publications/${jobId}/cancel`, { method: "POST" }),
  retryPublication: (jobId: string) =>
    request<PublicationJob>(`/publications/${jobId}/retry`, { method: "POST" }),

  getSettings: () => request<AppSettings>("/settings"),
  updateSettings: (body: Record<string, string>) =>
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
