import type {
  AppSettings,
  ContentDraftData,
  ContentIdeaData,
  ContentOverviewSummaryData,
  SourceData,
  SourceItemData,
  Strategy,
  AABExperimentData,
  WeeklyReportData,
  OAuthConnectionData,
  ScheduledJob,
  ResearchRunData,
  WorkspaceMemoryData,
} from "../types";

import { supabase } from "./supabase";

const API_BASE_URL = (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000").replace(/\/$/, "");

export async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const { data: { session } } = await supabase.auth.getSession();
  const token = session?.access_token;

  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...init?.headers as Record<string, string>,
  };

  if (token) {
    headers["Authorization"] = `Bearer ${token}`;
  }

  const fullUrl = path.startsWith("http") ? path : `${API_BASE_URL}${path}`;

  const response = await fetch(fullUrl, {
    ...init,
    headers,
  });

  if (!response.ok) {
    const errorBody = (await response.json().catch(() => null)) as
      | { detail?: string | Array<{ msg?: string }> }
      | null;
    const detail = errorBody?.detail;
    const message = Array.isArray(detail)
      ? detail.map((item) => item.msg ?? "Invalid value").join(". ")
      : detail ?? `Request failed with status ${response.status}`;
    throw new Error(message);
  }

  return response.json() as Promise<T>;
}

export function getStrategy(): Promise<Strategy> {
  return request<Strategy>("/api/strategy");
}

export function saveStrategy(strategy: Strategy): Promise<Strategy> {
  return request<Strategy>("/api/strategy", {
    method: "PUT",
    body: JSON.stringify(strategy),
  });
}

export function getSettings(): Promise<AppSettings> {
  return request<AppSettings>("/api/settings");
}

export function saveSettings(settings: AppSettings): Promise<AppSettings> {
  return request<AppSettings>("/api/settings", {
    method: "PUT",
    body: JSON.stringify(settings),
  });
}

// Sources API
export function getSources(): Promise<SourceData[]> {
  return request<SourceData[]>("/api/sources");
}

export function createSource(payload: {
  name: string;
  source_type: string;
  uri_or_content: string;
}): Promise<SourceData> {
  return request<SourceData>("/api/sources", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getSourceItems(): Promise<SourceItemData[]> {
  return request<SourceItemData[]>("/api/sources/items");
}

export function syncSource(sourceId: number): Promise<SourceItemData[]> {
  return request<SourceItemData[]>(`/api/sources/${sourceId}/sync`, {
    method: "POST",
  });
}

export function deleteSource(sourceId: number): Promise<{ message: string; deleted_items: number }> {
  return request<{ message: string; deleted_items: number }>(`/api/sources/${sourceId}`, {
    method: "DELETE",
  });
}

export function getWorkspaceMemory(): Promise<WorkspaceMemoryData> {
  return request<WorkspaceMemoryData>("/api/research/memory");
}

export function saveWorkspaceMemory(content: string): Promise<WorkspaceMemoryData> {
  return request<WorkspaceMemoryData>("/api/research/memory", {
    method: "PUT",
    body: JSON.stringify({ content }),
  });
}

export function syncOwnXResearchPosts(): Promise<{
  account_name: string;
  username: string;
  posts_observed: number;
  observed_at: string;
}> {
  return request("/api/research/x/sync", { method: "POST" });
}

export function deleteOwnXResearchData(): Promise<{
  deleted: boolean;
  posts_deleted: number;
  research_runs_deleted: number;
}> {
  return request("/api/research/x/data", { method: "DELETE" });
}

export function getWebSearchStatus(): Promise<{ available: boolean }> {
  return request<{ available: boolean }>("/api/research/web-search/status");
}

export function runWorkspaceResearch(payload: {
  question: string;
  source_item_ids: number[];
  include_own_x_posts: boolean;
  include_web_search: boolean;
}): Promise<ResearchRunData> {
  return request<ResearchRunData>("/api/research/runs", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function getResearchHistory(): Promise<ResearchRunData[]> {
  return request<ResearchRunData[]>("/api/research/runs");
}

export function deleteResearchRun(runId: number): Promise<{ deleted: boolean }> {
  return request<{ deleted: boolean }>(`/api/research/runs/${runId}`, {
    method: "DELETE",
  });
}

export function rateResearchRun(
  runId: number,
  rating: "useful" | "not_useful",
  note = "",
): Promise<{ run_id: number; rating: "useful" | "not_useful"; note: string; created_at: string }> {
  return request(`/api/research/runs/${runId}/feedback`, {
    method: "PUT",
    body: JSON.stringify({ rating, note }),
  });
}

export function createIdeaFromResearch(
  runId: number,
  recommendationIndex: number,
): Promise<{ idea_id: number }> {
  return request(
    `/api/research/runs/${runId}/recommendations/${recommendationIndex}/idea`,
    { method: "POST" },
  );
}

// Ideas API
export function getIdeas(
  limit?: number,
  cursorId?: number,
): Promise<ContentIdeaData[]> {
  const query = new URLSearchParams();
  if (limit !== undefined) query.set("limit", String(limit));
  if (cursorId !== undefined) query.set("cursor_id", String(cursorId));
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<ContentIdeaData[]>(`/api/content/ideas${suffix}`);
}

export function removeIdea(ideaId: number): Promise<{ archived: boolean }> {
  return request<{ archived: boolean }>(`/api/content/ideas/${ideaId}`, {
    method: "DELETE",
  });
}

export function generateIdeas(payload: {
  source_item_id?: number;
  topic_title?: string;
  topic_content?: string;
}): Promise<ContentIdeaData[]> {
  return request<ContentIdeaData[]>("/api/content/ideas/generate", {
    method: "POST",
    body: JSON.stringify(payload),
  });
}

export function generateDraftsForIdea(ideaId: number): Promise<ContentDraftData[]> {
  return request<ContentDraftData[]>(`/api/content/ideas/${ideaId}/generate-drafts`, {
    method: "POST",
  });
}

// Content Drafts API
export function getDrafts(
  limit?: number,
  cursorId?: number,
  platform?: "x" | "linkedin",
): Promise<ContentDraftData[]> {
  const query = new URLSearchParams();
  if (limit !== undefined) query.set("limit", String(limit));
  if (cursorId !== undefined) query.set("cursor_id", String(cursorId));
  if (platform) query.set("platform", platform);
  const suffix = query.toString() ? `?${query.toString()}` : "";
  return request<ContentDraftData[]>(`/api/content/drafts${suffix}`);
}

export function getContentOverviewSummary(): Promise<ContentOverviewSummaryData> {
  return request<ContentOverviewSummaryData>("/api/content/summary");
}

export function deleteDraft(draftId: number): Promise<{ deleted: boolean }> {
  return request<{ deleted: boolean }>(`/api/content/drafts/${draftId}`, {
    method: "DELETE",
  });
}

export function updateDraftStatus(draftId: number, status: string): Promise<ContentDraftData> {
  return request<ContentDraftData>(`/api/content/drafts/${draftId}/transition`, {
    method: "POST",
    body: JSON.stringify({ status }),
  });
}

export function checkDraftQuality(draftId: number): Promise<{ score: number; warnings: string[] }> {
  return request<{ score: number; warnings: string[] }>(`/api/content/drafts/${draftId}/check`, {
    method: "POST",
  });
}

export function updateDraft(draftId: number, data: { title?: string; body?: string, image_path?: string, experiment_id?: number, experiment_variant?: string }): Promise<ContentDraftData> {
  return request<ContentDraftData>(`/api/content/drafts/${draftId}`, {
    method: "PUT",
    body: JSON.stringify(data),
  });
}

export type DraftImageUploadResult = {
  draft: ContentDraftData;
  storage: "supabase" | "local" | "local_fallback" | "unknown";
  notice: string;
};

export async function uploadDraftImage(
  draftId: number,
  file: File,
  onProgress: (percent: number) => void,
): Promise<DraftImageUploadResult> {
  const formData = new FormData();
  formData.append("file", file);

  const { data: { session } } = await supabase.auth.getSession();
  const xhr = new XMLHttpRequest();
  const result = new Promise<DraftImageUploadResult>((resolve, reject) => {
    xhr.open("POST", `${API_BASE_URL}/api/content/drafts/${draftId}/image`);
    if (session?.access_token) {
      xhr.setRequestHeader("Authorization", `Bearer ${session.access_token}`);
    }

    xhr.upload.addEventListener("progress", (event) => {
      if (event.lengthComputable) {
        onProgress(Math.max(1, Math.min(99, Math.floor((event.loaded / event.total) * 100))));
      }
    });

    xhr.addEventListener("load", () => {
      if (xhr.status < 200 || xhr.status >= 300) {
        let message = `Image upload failed (HTTP ${xhr.status}).`;
        try {
          const body = JSON.parse(xhr.responseText) as { detail?: string };
          if (body.detail) message = body.detail;
        } catch {
          // Keep the explicit HTTP error when the response isn't JSON.
        }
        reject(new Error(message));
        return;
      }

      try {
        const draft = JSON.parse(xhr.responseText) as ContentDraftData;
        resolve({
          draft,
          storage:
            (xhr.getResponseHeader("X-Image-Storage") as DraftImageUploadResult["storage"]) ??
            "unknown",
          notice:
            xhr.getResponseHeader("X-Image-Notice") ?? "Image upload completed successfully.",
        });
      } catch {
        reject(new Error("Image was stored, but Canta returned an invalid upload response."));
      }
    });
    xhr.addEventListener("error", () => reject(new Error("Could not reach Canta to upload the image.")));
    xhr.addEventListener("abort", () => reject(new Error("Image upload was cancelled.")));

    xhr.send(formData);
  });

  return result;
}

export async function getDraftImage(draftId: number): Promise<Blob> {
  const { data: { session } } = await supabase.auth.getSession();
  if (!session?.access_token) {
    throw new Error("Sign in again to view this draft image.");
  }

  const response = await fetch(
    `${API_BASE_URL}/api/content/drafts/${draftId}/image`,
    { headers: { Authorization: `Bearer ${session.access_token}` } },
  );
  if (!response.ok) {
    let message = `Could not load the draft image (HTTP ${response.status}).`;
    try {
      const body = await response.json() as { detail?: string };
      if (body.detail) message = body.detail;
    } catch {
      // Keep the explicit HTTP error if the response isn't JSON.
    }
    throw new Error(message);
  }
  return response.blob();
}

export function publishManual(draftId: number): Promise<ContentDraftData> {
  return request<ContentDraftData>(`/api/content/drafts/${draftId}/publish-manual`, {
    method: "POST",
  });
}

export function confirmManualXPublication(
  draftId: number,
  postUrl: string,
): Promise<{ draft_id: number; platform_post_id: string; platform_post_url: string }> {
  return request<{ draft_id: number; platform_post_id: string; platform_post_url: string }>(
    `/api/content/drafts/${draftId}/confirm-x-manual`,
    {
      method: "POST",
      body: JSON.stringify({ post_url: postUrl }),
    },
  );
}

export function getScheduledJobs(): Promise<ScheduledJob[]> {
  return request<ScheduledJob[]>("/api/schedule");
}

export function scheduleDraft(draftId: number, platform: string, scheduledAt: string): Promise<ScheduledJob> {
  return request<ScheduledJob>("/api/schedule", {
    method: "POST",
    body: JSON.stringify({ draft_id: draftId, platform, scheduled_at: scheduledAt }),
  });
}

export function cancelScheduledJob(jobId: number): Promise<{ message: string }> {
  return request<{ message: string }>(`/api/schedule/${jobId}`, {
    method: "DELETE",
  });
}

export function getOAuthStatus(platform: string): Promise<OAuthConnectionData> {
  return request<OAuthConnectionData>(`/api/oauth/${platform}/status`);
}

export function refreshXOAuth(): Promise<OAuthConnectionData> {
  return request<OAuthConnectionData>("/api/oauth/x/refresh", {
    method: "POST",
  });
}

export function disconnectOAuth(platform: string): Promise<{ disconnected: boolean; platform: string }> {
  return request<{ disconnected: boolean; platform: string }>(`/api/oauth/${platform}`, {
    method: "DELETE",
  });
}

export async function connectOAuth(platform: string): Promise<string> {
  const result = await request<{ authorization_url: string }>(
    `/api/oauth/${platform}/login`,
    { method: "POST" },
  );
  return result.authorization_url;
}

export function getExperiments(): Promise<AABExperimentData[]> {
  return request<AABExperimentData[]>("/api/analytics/experiments");
}

export function createExperiment(data: { name: string; hypothesis: string; end_date?: string }): Promise<AABExperimentData> {
  return request<AABExperimentData>("/api/analytics/experiments", {
    method: "POST",
    body: JSON.stringify(data),
  });
}

export function getWeeklyReports(): Promise<WeeklyReportData[]> {
  return request<WeeklyReportData[]>("/api/analytics/reports");
}
