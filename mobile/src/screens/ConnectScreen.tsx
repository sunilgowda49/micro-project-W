import React, { useEffect, useState } from "react";
import {
  ActivityIndicator,
  Platform,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
  ScrollView,
} from "react-native";
import * as WebBrowser from "expo-web-browser";
import * as Google from "expo-auth-session/providers/google";
import { Ionicons } from "@expo/vector-icons";
import {
  cancelPcGoogleOAuth,
  getPcGoogleOAuthStatus,
  startPcGoogleOAuth,
} from "../api";
import {
  getMetroFallbackApiUrl,
  GMAIL_READONLY_SCOPE,
  GOOGLE_OAUTH_IDS,
  hasGoogleOAuthClientId,
  hasGoogleWebClientId,
  resolveApiUrl,
} from "../config";

WebBrowser.maybeCompleteAuthSession();

interface ConnectScreenProps {
  apiUrl: string;
  onChangeApiUrl: (url: string) => void;
  onConnectGmailToken: (accessToken: string) => void;
  onStartDemoMode: () => void;
}

function ConfiguredGoogleButton({
  onToken,
  onError,
}: {
  onToken: (token: string) => void;
  onError: (msg: string) => void;
}) {
  const [request, response, promptAsync] = Google.useAuthRequest({
    clientId:
      GOOGLE_OAUTH_IDS.webClientId ||
      GOOGLE_OAUTH_IDS.androidClientId ||
      GOOGLE_OAUTH_IDS.iosClientId ||
      undefined,
    webClientId: GOOGLE_OAUTH_IDS.webClientId || undefined,
    androidClientId: GOOGLE_OAUTH_IDS.androidClientId || undefined,
    iosClientId: GOOGLE_OAUTH_IDS.iosClientId || undefined,
    scopes: [GMAIL_READONLY_SCOPE],
  });

  useEffect(() => {
    if (!response) return;
    if (response.type === "success") {
      const token = response.authentication?.accessToken;
      if (token) {
        onToken(token);
      } else {
        onError("Google OAuth succeeded, but no access token was returned.");
      }
    } else if (response.type === "error") {
      onError(response.error?.message || "Google sign-in failed.");
    }
  }, [response, onToken, onError]);

  return (
    <TouchableOpacity
      style={[styles.primaryBtn, !request && styles.btnDisabled]}
      activeOpacity={0.85}
      disabled={!request}
      onPress={() => {
        onError("");
        promptAsync();
      }}
    >
      {!request ? (
        <ActivityIndicator color="#FFFFFF" size="small" />
      ) : (
        <Ionicons name="logo-google" size={18} color="#FFFFFF" />
      )}
      <Text style={styles.primaryBtnText}>Connect Gmail</Text>
    </TouchableOpacity>
  );
}

export function ConnectScreen({
  apiUrl,
  onChangeApiUrl,
  onConnectGmailToken,
  onStartDemoMode,
}: ConnectScreenProps) {
  const [oauthError, setOauthError] = useState("");
  const [showSetupInfo, setShowSetupInfo] = useState(false);
  const [showServerConfig, setShowServerConfig] = useState(false);
  const [draftUrl, setDraftUrl] = useState(apiUrl);
  const [pcConnecting, setPcConnecting] = useState(false);
  const [pcWaiting, setPcWaiting] = useState(false);
  const [activeOAuthApiUrl, setActiveOAuthApiUrl] = useState(apiUrl);

  useEffect(() => {
    setDraftUrl(apiUrl);
  }, [apiUrl]);

  // On Android/iOS inside Expo Go, Google rejects host.exp.exponent redirects;
  // route mobile OAuth through the PC backend (InstalledAppFlow) unless on Web.
  const usePcAssistedOAuth = Platform.OS !== "web";

  const oauthConfigured = hasGoogleOAuthClientId();
  const missingWebClientId = !hasGoogleWebClientId();

  useEffect(() => {
    if (!pcWaiting) return;
    let cancelled = false;
    const timer = setInterval(async () => {
      try {
        const res = await getPcGoogleOAuthStatus(activeOAuthApiUrl);
        if (cancelled) return;
        if (res.status === "connected" && res.access_token) {
          setPcWaiting(false);
          onConnectGmailToken(res.access_token);
        } else if (res.status === "error" || res.status === "cancelled") {
          setPcWaiting(false);
          if (res.error && res.status === "error") {
            setOauthError(res.error);
          }
        }
      } catch {
        // Keep polling briefly while user completes sign-in on PC
      }
    }, 1500);

    return () => {
      cancelled = true;
      clearInterval(timer);
    };
  }, [pcWaiting, activeOAuthApiUrl, onConnectGmailToken]);

  const handleExpoGoConnect = async () => {
    setOauthError("");
    setPcConnecting(true);
    let targetUrl = apiUrl;
    try {
      let res;
      try {
        res = await startPcGoogleOAuth(targetUrl, false);
      } catch (primaryErr: unknown) {
        const metroFallback = getMetroFallbackApiUrl();
        if (metroFallback && metroFallback !== targetUrl) {
          res = await startPcGoogleOAuth(metroFallback, false);
          targetUrl = metroFallback;
          onChangeApiUrl(metroFallback);
        } else {
          throw primaryErr;
        }
      }

      if (res.status === "connected" && res.access_token) {
        onConnectGmailToken(res.access_token);
      } else if (res.status === "waiting") {
        setActiveOAuthApiUrl(targetUrl);
        setPcWaiting(true);
      } else {
        setOauthError(res.error || "Could not start Gmail sign-in on backend.");
      }
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Could not reach backend for Gmail OAuth.";
      if (msg.toLowerCase().includes("not found") || msg.includes("404")) {
        setOauthError(
          "Restart your FastAPI server (uvicorn main:app --host 0.0.0.0 --port 8000) to enable Gmail OAuth from Expo Go."
        );
      } else {
        setOauthError(msg);
      }
    } finally {
      setPcConnecting(false);
    }
  };

  return (
    <ScrollView contentContainerStyle={styles.scroll}>
      <View style={styles.card}>
        <View style={styles.badgeRow}>
          <View style={styles.readOnlyBadge}>
            <Ionicons name="lock-closed" size={13} color="#065F46" />
            <Text style={styles.readOnlyText}>Read-Only Access</Text>
          </View>
          <View style={styles.scopeBadge}>
            <Text style={styles.scopeText}>gmail.readonly</Text>
          </View>
        </View>

        <View style={styles.iconCircle}>
          <Ionicons name="mail-open-outline" size={32} color="#4F46E5" />
        </View>

        <Text style={styles.title}>Agentic Inbox-to-Task Organizer</Text>
        <Text style={styles.subtitle}>
          Autonomous Gemini AI triage turns unread emails into prioritized tasks, resolves
          deadlines, filters promo spam, and sends urgent mobile alerts without marking emails as
          read.
        </Text>

        {usePcAssistedOAuth ? (
          <TouchableOpacity
            style={[styles.primaryBtn, (pcConnecting || pcWaiting) && styles.btnDisabled]}
            activeOpacity={0.85}
            disabled={pcConnecting || pcWaiting}
            onPress={handleExpoGoConnect}
          >
            {pcConnecting || pcWaiting ? (
              <ActivityIndicator color="#FFFFFF" size="small" />
            ) : (
              <Ionicons name="logo-google" size={18} color="#FFFFFF" />
            )}
            <Text style={styles.primaryBtnText}>
              {pcWaiting ? "Approve in PC Browser..." : "Connect Gmail"}
            </Text>
          </TouchableOpacity>
        ) : oauthConfigured ? (
          <ConfiguredGoogleButton onToken={onConnectGmailToken} onError={setOauthError} />
        ) : (
          <TouchableOpacity
            style={styles.primaryBtn}
            activeOpacity={0.85}
            onPress={() => setShowSetupInfo((prev) => !prev)}
          >
            <Ionicons name="logo-google" size={18} color="#FFFFFF" />
            <Text style={styles.primaryBtnText}>Connect Gmail</Text>
          </TouchableOpacity>
        )}

        {pcWaiting && (
          <View style={styles.pcWaitBox}>
            <Text style={styles.pcWaitTitle}>Google Sign-In Opened on Your PC</Text>
            <Text style={styles.pcWaitText}>
              Approve read-only Gmail access in the Google window on your computer — your phone will
              advance automatically.
            </Text>
            <TouchableOpacity
              style={styles.pcCancelBtn}
              onPress={() => {
                setPcWaiting(false);
                cancelPcGoogleOAuth(activeOAuthApiUrl).catch(() => {});
              }}
            >
              <Text style={styles.pcCancelText}>Cancel</Text>
            </TouchableOpacity>
          </View>
        )}

        <TouchableOpacity
          style={styles.secondaryBtn}
          activeOpacity={0.85}
          onPress={onStartDemoMode}
        >
          <Ionicons name="sparkles-outline" size={18} color="#4F46E5" />
          <Text style={styles.secondaryBtnText}>Try Demo Mode</Text>
        </TouchableOpacity>

        {Boolean(oauthError) && (
          <View style={styles.errorBox}>
            <Text style={styles.errorTitle}>Gmail Sign-In Issue</Text>
            <Text style={styles.errorText}>{oauthError}</Text>
          </View>
        )}

        {missingWebClientId && showSetupInfo && (
          <View style={styles.infoBox}>
            <Text style={styles.infoTitle}>Google OAuth Setup Required for Live Gmail</Text>
            <Text style={styles.infoText}>
              <Text style={styles.mono}>EXPO_PUBLIC_GOOGLE_WEB_CLIENT_ID</Text> is missing in{" "}
              <Text style={styles.mono}>mobile/.env</Text>. Add your Google Cloud Web OAuth Client
              ID (see <Text style={styles.mono}>README.md</Text>) and restart Expo with{" "}
              <Text style={styles.mono}>npx expo start -c</Text>.
              {"\n\n"}Or tap <Text style={styles.bold}>Try Demo Mode</Text> above to test immediately
              with 5 realistic sample emails!
            </Text>
          </View>
        )}

        <View style={styles.stepsSection}>
          <View style={styles.stepPill}>
            <Text style={styles.stepNum}>1</Text>
            <Text style={styles.stepLabel}>Read-Only Connect</Text>
          </View>
          <View style={styles.stepPill}>
            <Text style={styles.stepNum}>2</Text>
            <Text style={styles.stepLabel}>Gemini AI Triage</Text>
          </View>
          <View style={styles.stepPill}>
            <Text style={styles.stepNum}>3</Text>
            <Text style={styles.stepLabel}>Urgent Push Alerts</Text>
          </View>
        </View>

        <TouchableOpacity
          style={styles.serverToggle}
          onPress={() => setShowServerConfig((prev) => !prev)}
        >
          <Ionicons name="server-outline" size={14} color="#64748B" />
          <Text style={styles.serverToggleText}>
            Backend API: {apiUrl} ({showServerConfig ? "Hide" : "Edit"})
          </Text>
        </TouchableOpacity>

        {showServerConfig && (
          <View style={styles.serverBox}>
            <Text style={styles.serverHelp}>
              On a physical phone in Expo Go, use your PC&apos;s LAN IP (e.g.
              http://192.168.1.25:8000).
            </Text>
            <View style={styles.serverInputRow}>
              <TextInput
                style={styles.serverInput}
                value={draftUrl}
                onChangeText={setDraftUrl}
                autoCapitalize="none"
                autoCorrect={false}
                placeholder="http://192.168.1.25:8000"
              />
              <TouchableOpacity
                style={styles.saveUrlBtn}
                onPress={() => {
                  const resolved = resolveApiUrl(draftUrl);
                  setDraftUrl(resolved);
                  onChangeApiUrl(resolved);
                  setShowServerConfig(false);
                }}
              >
                <Text style={styles.saveUrlText}>Save</Text>
              </TouchableOpacity>
            </View>
          </View>
        )}
      </View>
    </ScrollView>
  );
}

const styles = StyleSheet.create({
  scroll: {
    flexGrow: 1,
    justifyContent: "center",
    padding: 20,
    backgroundColor: "#F8FAFC",
  },
  card: {
    backgroundColor: "#FFFFFF",
    borderRadius: 20,
    padding: 22,
    borderWidth: 1,
    borderColor: "#E2E8F0",
    shadowColor: "#0F172A",
    shadowOpacity: 0.06,
    shadowRadius: 12,
    shadowOffset: { width: 0, height: 4 },
    elevation: 3,
  },
  badgeRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    marginBottom: 16,
    flexWrap: "wrap",
  },
  readOnlyBadge: {
    flexDirection: "row",
    alignItems: "center",
    gap: 5,
    backgroundColor: "#ECFDF5",
    borderColor: "#A7F3D0",
    borderWidth: 1,
    paddingHorizontal: 10,
    paddingVertical: 5,
    borderRadius: 999,
  },
  readOnlyText: {
    color: "#065F46",
    fontSize: 12,
    fontWeight: "700",
  },
  scopeBadge: {
    backgroundColor: "#F1F5F9",
    paddingHorizontal: 9,
    paddingVertical: 5,
    borderRadius: 999,
  },
  scopeText: {
    color: "#475569",
    fontSize: 11,
    fontWeight: "600",
  },
  iconCircle: {
    width: 60,
    height: 60,
    borderRadius: 16,
    backgroundColor: "#EEF2FF",
    alignItems: "center",
    justifyContent: "center",
    marginBottom: 14,
  },
  title: {
    fontSize: 24,
    fontWeight: "800",
    color: "#0F172A",
    marginBottom: 8,
  },
  subtitle: {
    fontSize: 14,
    color: "#475569",
    lineHeight: 21,
    marginBottom: 22,
  },
  primaryBtn: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 10,
    backgroundColor: "#4F46E5",
    paddingVertical: 14,
    borderRadius: 12,
    marginBottom: 12,
  },
  btnDisabled: {
    opacity: 0.7,
  },
  primaryBtnText: {
    color: "#FFFFFF",
    fontSize: 16,
    fontWeight: "700",
  },
  secondaryBtn: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 8,
    backgroundColor: "#EEF2FF",
    borderWidth: 1,
    borderColor: "#C7D2FE",
    paddingVertical: 14,
    borderRadius: 12,
  },
  secondaryBtnText: {
    color: "#3730A3",
    fontSize: 16,
    fontWeight: "700",
  },
  errorBox: {
    marginTop: 14,
    backgroundColor: "#FEF2F2",
    borderColor: "#FECACA",
    borderWidth: 1,
    borderRadius: 12,
    padding: 12,
  },
  errorTitle: {
    color: "#991B1B",
    fontWeight: "700",
    fontSize: 13,
    marginBottom: 4,
  },
  errorText: {
    color: "#7F1D1D",
    fontSize: 13,
    lineHeight: 18,
  },
  infoBox: {
    marginTop: 14,
    backgroundColor: "#FFFBEB",
    borderColor: "#FDE68A",
    borderWidth: 1,
    borderRadius: 12,
    padding: 12,
  },
  infoTitle: {
    color: "#92400E",
    fontWeight: "700",
    fontSize: 13,
    marginBottom: 6,
  },
  infoText: {
    color: "#78350F",
    fontSize: 12.5,
    lineHeight: 18,
  },
  mono: {
    fontWeight: "700",
  },
  bold: {
    fontWeight: "700",
  },
  stepsSection: {
    flexDirection: "row",
    justifyContent: "space-between",
    gap: 8,
    marginTop: 22,
    paddingTop: 16,
    borderTopWidth: 1,
    borderTopColor: "#F1F5F9",
  },
  stepPill: {
    flex: 1,
    backgroundColor: "#F8FAFC",
    borderRadius: 10,
    padding: 8,
    alignItems: "center",
    borderWidth: 1,
    borderColor: "#E2E8F0",
  },
  stepNum: {
    fontSize: 11,
    fontWeight: "800",
    color: "#4F46E5",
    marginBottom: 2,
  },
  stepLabel: {
    fontSize: 11,
    fontWeight: "600",
    color: "#334155",
    textAlign: "center",
  },
  serverToggle: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
    marginTop: 16,
  },
  serverToggleText: {
    fontSize: 12,
    color: "#64748B",
  },
  serverBox: {
    marginTop: 10,
    backgroundColor: "#F8FAFC",
    borderRadius: 10,
    padding: 10,
    borderWidth: 1,
    borderColor: "#E2E8F0",
  },
  serverHelp: {
    fontSize: 11.5,
    color: "#475569",
    marginBottom: 8,
  },
  serverInputRow: {
    flexDirection: "row",
    gap: 8,
  },
  serverInput: {
    flex: 1,
    backgroundColor: "#FFFFFF",
    borderWidth: 1,
    borderColor: "#CBD5E1",
    borderRadius: 8,
    paddingHorizontal: 10,
    paddingVertical: 8,
    fontSize: 13,
    color: "#0F172A",
  },
  saveUrlBtn: {
    backgroundColor: "#0F172A",
    paddingHorizontal: 14,
    justifyContent: "center",
    borderRadius: 8,
  },
  saveUrlText: {
    color: "#FFFFFF",
    fontSize: 13,
    fontWeight: "700",
  },
  pcWaitBox: {
    marginTop: 12,
    backgroundColor: "#EEF2FF",
    borderColor: "#C7D2FE",
    borderWidth: 1,
    borderRadius: 12,
    padding: 12,
  },
  pcWaitTitle: {
    color: "#312E81",
    fontSize: 13,
    fontWeight: "700",
    marginBottom: 4,
  },
  pcWaitText: {
    color: "#3730A3",
    fontSize: 12.5,
    lineHeight: 18,
    marginBottom: 10,
  },
  pcCancelBtn: {
    alignSelf: "flex-start",
    backgroundColor: "#FFFFFF",
    borderColor: "#A5B4FC",
    borderWidth: 1,
    borderRadius: 8,
    paddingHorizontal: 12,
    paddingVertical: 6,
  },
  pcCancelText: {
    color: "#3730A3",
    fontSize: 12,
    fontWeight: "700",
  },
});
