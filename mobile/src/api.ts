import { resolveApiUrl } from "./config";
import { TaskItem, TaskPriority, TaskStatus, TasksListResponse, TriageResponse } from "./types";

async function requestJson<T>(
  baseUrl: string,
  path: string,
  options: RequestInit & { timeoutMs?: number } = {}
): Promise<T> {
  const { timeoutMs = 15000, ...fetchOptions } = options;
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);

  const url = `${resolveApiUrl(baseUrl)}${path}`;
  try {
    const response = await fetch(url, {
      ...fetchOptions,
      signal: controller.signal,
      headers: {
        "Content-Type": "application/json",
        ...(fetchOptions.headers || {}),
      },
    });

    const text = await response.text();
    let parsed: Record<string, unknown> = {};
    if (text) {
      try {
        parsed = JSON.parse(text) as Record<string, unknown>;
      } catch {
        parsed = { detail: text };
      }
    }

    if (!response.ok) {
      const detail =
        typeof parsed.detail === "string"
          ? parsed.detail
          : `Request failed with status ${response.status}`;
      throw new Error(detail);
    }

    return parsed as unknown as T;
  } catch (err: unknown) {
    if (err instanceof Error && err.name === "AbortError") {
      throw new Error(
        `Request to ${url} timed out. Ensure FastAPI is running and reachable from this device.`
      );
    }
    throw err;
  } finally {
    clearTimeout(timer);
  }
}

export async function triageInbox(
  apiUrl: string,
  params: { demo_mode?: boolean; access_token?: string; limit?: number }
): Promise<TriageResponse> {
  return requestJson<TriageResponse>(apiUrl, "/api/triage", {
    method: "POST",
    body: JSON.stringify({
      demo_mode: Boolean(params.demo_mode),
      access_token: params.access_token || null,
      limit: params.limit ?? 10,
    }),
    timeoutMs: 60000,
  });
}

export async function fetchTasks(
  apiUrl: string,
  source?: "demo" | "gmail"
): Promise<TasksListResponse> {
  const qs = source ? `?source=${source}` : "";
  return requestJson<TasksListResponse>(apiUrl, `/api/tasks${qs}`, {
    method: "GET",
  });
}

export async function toggleTaskStatus(
  apiUrl: string,
  taskId: number,
  status?: TaskStatus,
  source?: "demo" | "gmail"
): Promise<{ task: TaskItem; urgent_alerts: TaskItem[] }> {
  const qs = source ? `?source=${source}` : "";
  return requestJson<{ task: TaskItem; urgent_alerts: TaskItem[] }>(
    apiUrl,
    `/api/tasks/${taskId}${qs}`,
    {
      method: "PATCH",
      body: JSON.stringify(status ? { status } : {}),
    }
  );
}

export async function createManualTask(
  apiUrl: string,
  payload: {
    task: string;
    deadline: string;
    priority: TaskPriority;
    sender?: string;
    subject?: string;
    source?: "demo" | "gmail" | "manual";
  }
): Promise<{ task: TaskItem; urgent_alerts: TaskItem[] }> {
  return requestJson<{ task: TaskItem; urgent_alerts: TaskItem[] }>(
    apiUrl,
    "/api/tasks",
    {
      method: "POST",
      body: JSON.stringify(payload),
    }
  );
}

export async function clearAllTasks(
  apiUrl: string,
  source?: "demo" | "gmail"
): Promise<void> {
  const qs = source ? `?source=${source}` : "";
  await requestJson<{ status: string }>(apiUrl, `/api/tasks${qs}`, {
    method: "DELETE",
  });
}

export interface PcOAuthResponse {
  status: "connected" | "waiting" | "idle" | "cancelled" | "error";
  access_token?: string;
  auth_url?: string;
  port?: number;
  error?: string;
}

export async function startPcGoogleOAuth(
  apiUrl: string,
  forceNew = false
): Promise<PcOAuthResponse> {
  return requestJson<PcOAuthResponse>(
    apiUrl,
    `/api/auth/google/start?force_new=${forceNew ? "true" : "false"}`,
    { method: "POST", timeoutMs: 10000 }
  );
}

export async function getPcGoogleOAuthStatus(apiUrl: string): Promise<PcOAuthResponse> {
  return requestJson<PcOAuthResponse>(apiUrl, "/api/auth/google/status", {
    method: "GET",
    timeoutMs: 8000,
  });
}

export async function cancelPcGoogleOAuth(apiUrl: string): Promise<void> {
  await requestJson<{ status: string }>(apiUrl, "/api/auth/google/cancel", {
    method: "POST",
    timeoutMs: 5000,
  });
}
