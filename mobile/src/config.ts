import Constants from "expo-constants";

export const GMAIL_READONLY_SCOPE = "https://www.googleapis.com/auth/gmail.readonly";

export function normalizeApiUrl(rawUrl: string): string {
  const trimmed = (rawUrl || "").trim();
  if (!trimmed) {
    return "";
  }
  return trimmed.replace(/\/+$/, "");
}

export function isLocalhostUrl(url: string): boolean {
  const lower = (url || "").trim().toLowerCase();
  return (
    lower.startsWith("http://localhost") ||
    lower.startsWith("https://localhost") ||
    lower.startsWith("http://127.0.0.1") ||
    lower.startsWith("https://127.0.0.1")
  );
}

export function getMetroFallbackApiUrl(): string | null {
  try {
    const rawHost =
      Constants.expoConfig?.hostUri ||
      (Constants as unknown as { expoGoConfig?: { debuggerHost?: string } }).expoGoConfig
        ?.debuggerHost ||
      "";
    const host = String(rawHost).split(":")[0]?.trim();
    if (!host || host === "localhost" || host === "127.0.0.1") {
      return null;
    }
    return `http://${host}:8000`;
  } catch {
    return null;
  }
}

export function getEnvApiUrl(): string {
  const fromEnv = normalizeApiUrl(process.env.EXPO_PUBLIC_API_URL || "");
  return fromEnv || "http://localhost:8000";
}

export function resolveApiUrl(cachedOrManualUrl?: string | null): string {
  const envUrl = getEnvApiUrl();
  const hasExplicitEnv = Boolean(normalizeApiUrl(process.env.EXPO_PUBLIC_API_URL || ""));
  const candidate = normalizeApiUrl(cachedOrManualUrl || "");

  if (!candidate) {
    return envUrl;
  }
  // Always let EXPO_PUBLIC_API_URL from .env override any cached localhost URL.
  if (hasExplicitEnv && isLocalhostUrl(candidate) && !isLocalhostUrl(envUrl)) {
    return envUrl;
  }
  return candidate;
}

export const DEFAULT_API_URL = getEnvApiUrl();

export const GOOGLE_OAUTH_IDS = {
  webClientId: (process.env.EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID || "").trim(),
  androidClientId: (process.env.EXPO_PUBLIC_GOOGLE_ANDROID_CLIENT_ID || "").trim(),
  iosClientId: (process.env.EXPO_PUBLIC_GOOGLE_IOS_CLIENT_ID || "").trim(),
};

export function hasGoogleWebClientId(): boolean {
  return Boolean(GOOGLE_OAUTH_IDS.webClientId);
}

export function hasGoogleOAuthClientId(): boolean {
  return Boolean(
    GOOGLE_OAUTH_IDS.webClientId ||
      GOOGLE_OAUTH_IDS.androidClientId ||
      GOOGLE_OAUTH_IDS.iosClientId
  );
}
