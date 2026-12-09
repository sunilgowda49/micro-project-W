import React, { useCallback, useEffect, useRef, useState } from "react";
import {
  ActivityIndicator,
  Animated,
  StyleSheet,
  Text,
  TouchableOpacity,
  View,
} from "react-native";
import { Ionicons } from "@expo/vector-icons";
import { triageInbox } from "../api";
import { getMetroFallbackApiUrl } from "../config";
import { notifyUrgentTasksAsync } from "../notifications";
import { InboxMode, TriageResponse } from "../types";

interface ProcessingScreenProps {
  apiUrl: string;
  mode: InboxMode;
  accessToken: string | null;
  onUpdateApiUrl: (url: string) => void;
  onComplete: (result: TriageResponse) => void;
  onBack: () => void;
}

const STEPS = [
  { key: "fetch", label: "Fetching Unread Emails", icon: "mail-unread-outline" as const },
  { key: "filter", label: "Filtering Spam & Noise", icon: "shield-checkmark-outline" as const },
  { key: "extract", label: "Extracting Tasks & Deadlines", icon: "calendar-outline" as const },
];

export function ProcessingScreen({
  apiUrl,
  mode,
  accessToken,
  onUpdateApiUrl,
  onComplete,
  onBack,
}: ProcessingScreenProps) {
  const [activeStep, setActiveStep] = useState(0);
  const [errorMsg, setErrorMsg] = useState("");
  const [runCounter, setRunCounter] = useState(0);
  const pulseAnim = useRef(new Animated.Value(1)).current;

  useEffect(() => {
    const loop = Animated.loop(
      Animated.sequence([
        Animated.timing(pulseAnim, {
          toValue: 1.12,
          duration: 750,
          useNativeDriver: true,
        }),
        Animated.timing(pulseAnim, {
          toValue: 1,
          duration: 750,
          useNativeDriver: true,
        }),
      ])
    );
    loop.start();
    return () => loop.stop();
  }, [pulseAnim]);

  const executeTriage = useCallback(async () => {
    setErrorMsg("");
    setActiveStep(0);

    const stepTimer1 = setTimeout(() => setActiveStep(1), 650);
    const stepTimer2 = setTimeout(() => setActiveStep(2), 1400);

    try {
      let result: TriageResponse;
      try {
        result = await triageInbox(apiUrl, {
          demo_mode: mode === "demo",
          access_token: mode === "gmail" ? accessToken || undefined : undefined,
          limit: 10,
        });
      } catch (primaryErr: unknown) {
        const metroFallback = getMetroFallbackApiUrl();
        if (metroFallback && metroFallback !== apiUrl) {
          result = await triageInbox(metroFallback, {
            demo_mode: mode === "demo",
            access_token: mode === "gmail" ? accessToken || undefined : undefined,
            limit: 10,
          });
          onUpdateApiUrl(metroFallback);
        } else {
          throw primaryErr;
        }
      }

      clearTimeout(stepTimer1);
      clearTimeout(stepTimer2);
      setActiveStep(3);

      // Fire native phone push alert if urgent tasks exist
      const alertsToNotify = result.urgent_alerts.length
        ? result.urgent_alerts
        : result.new_tasks.filter((t) => t.is_urgent);
      if (alertsToNotify.length > 0) {
        await notifyUrgentTasksAsync(alertsToNotify);
      }

      setTimeout(() => onComplete(result), 450);
    } catch (err: unknown) {
      clearTimeout(stepTimer1);
      clearTimeout(stepTimer2);
      const message =
        err instanceof Error ? err.message : "Failed to reach FastAPI triage endpoint.";
      setErrorMsg(message);
    }
  }, [apiUrl, mode, accessToken, onUpdateApiUrl, onComplete]);

  useEffect(() => {
    executeTriage();
  }, [executeTriage, runCounter]);

  return (
    <View style={styles.container}>
      <View style={styles.card}>
        <View style={styles.modeTag}>
          <Text style={styles.modeTagText}>
            {mode === "demo" ? "Demo Mode • sample_inbox.json" : "Live Gmail • Read-Only"}
          </Text>
        </View>

        {!errorMsg ? (
          <Animated.View style={[styles.pulseCircle, { transform: [{ scale: pulseAnim }] }]}>
            <ActivityIndicator size="large" color="#4F46E5" />
          </Animated.View>
        ) : (
          <View style={styles.errorCircle}>
            <Ionicons name="alert-circle-outline" size={38} color="#DC2626" />
          </View>
        )}

        <Text style={styles.title}>
          {errorMsg ? "Triage Paused" : "AI Agent Triaging Inbox..."}
        </Text>
        <Text style={styles.subtitle}>
          {errorMsg
            ? "Could not complete inbox scan."
            : "Gemini AI is scanning unread messages, checking SQLite duplicates, and resolving dates."}
        </Text>

        <View style={styles.stepsList}>
          {STEPS.map((step, index) => {
            const done = activeStep > index;
            const current = activeStep === index && !errorMsg;
            return (
              <View
                key={step.key}
                style={[
                  styles.stepRow,
                  done && styles.stepRowDone,
                  current && styles.stepRowCurrent,
                ]}
              >
                <Ionicons
                  name={done ? "checkmark-circle" : step.icon}
                  size={20}
                  color={done ? "#059669" : current ? "#4F46E5" : "#94A3B8"}
                />
                <Text
                  style={[
                    styles.stepText,
                    done && styles.stepTextDone,
                    current && styles.stepTextCurrent,
                  ]}
                >
                  {step.label}
                </Text>
                {current && <ActivityIndicator size="small" color="#4F46E5" />}
              </View>
            );
          })}
        </View>

        {Boolean(errorMsg) && (
          <View style={styles.errorCard}>
            <Text style={styles.errorBody}>{errorMsg}</Text>
            <Text style={styles.errorHint}>
              Tip: Verify FastAPI is running on <Text style={styles.bold}>{apiUrl}</Text> (use your
              computer&apos;s LAN IP on a physical phone).
            </Text>
            <View style={styles.errorActions}>
              <TouchableOpacity
                style={styles.retryBtn}
                onPress={() => setRunCounter((c) => c + 1)}
              >
                <Text style={styles.retryText}>Retry</Text>
              </TouchableOpacity>
              <TouchableOpacity style={styles.backBtn} onPress={onBack}>
                <Text style={styles.backText}>Back</Text>
              </TouchableOpacity>
            </View>
          </View>
        )}
      </View>
    </View>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    justifyContent: "center",
    padding: 20,
    backgroundColor: "#F8FAFC",
  },
  card: {
    backgroundColor: "#FFFFFF",
    borderRadius: 20,
    padding: 24,
    borderWidth: 1,
    borderColor: "#E2E8F0",
    alignItems: "center",
  },
  modeTag: {
    backgroundColor: "#EEF2FF",
    paddingHorizontal: 12,
    paddingVertical: 5,
    borderRadius: 999,
    marginBottom: 20,
  },
  modeTagText: {
    color: "#3730A3",
    fontSize: 12,
    fontWeight: "700",
  },
  pulseCircle: {
    width: 78,
    height: 78,
    borderRadius: 39,
    backgroundColor: "#EEF2FF",
    alignItems: "center",
    justifyContent: "center",
    marginBottom: 18,
  },
  errorCircle: {
    width: 78,
    height: 78,
    borderRadius: 39,
    backgroundColor: "#FEF2F2",
    alignItems: "center",
    justifyContent: "center",
    marginBottom: 18,
  },
  title: {
    fontSize: 21,
    fontWeight: "800",
    color: "#0F172A",
    textAlign: "center",
    marginBottom: 6,
  },
  subtitle: {
    fontSize: 13.5,
    color: "#64748B",
    textAlign: "center",
    lineHeight: 20,
    marginBottom: 22,
  },
  stepsList: {
    width: "100%",
    gap: 10,
  },
  stepRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 12,
    backgroundColor: "#F8FAFC",
    borderWidth: 1,
    borderColor: "#E2E8F0",
    borderRadius: 12,
    paddingVertical: 13,
    paddingHorizontal: 14,
  },
  stepRowCurrent: {
    backgroundColor: "#EEF2FF",
    borderColor: "#A5B4FC",
  },
  stepRowDone: {
    backgroundColor: "#ECFDF5",
    borderColor: "#A7F3D0",
  },
  stepText: {
    flex: 1,
    fontSize: 14,
    fontWeight: "600",
    color: "#64748B",
  },
  stepTextCurrent: {
    color: "#312E81",
    fontWeight: "700",
  },
  stepTextDone: {
    color: "#065F46",
    fontWeight: "700",
  },
  errorCard: {
    width: "100%",
    marginTop: 18,
    backgroundColor: "#FEF2F2",
    borderWidth: 1,
    borderColor: "#FECACA",
    borderRadius: 12,
    padding: 14,
  },
  errorBody: {
    color: "#991B1B",
    fontSize: 13,
    fontWeight: "600",
    marginBottom: 6,
  },
  errorHint: {
    color: "#7F1D1D",
    fontSize: 12,
    lineHeight: 17,
    marginBottom: 12,
  },
  bold: {
    fontWeight: "700",
  },
  errorActions: {
    flexDirection: "row",
    gap: 10,
  },
  retryBtn: {
    flex: 1,
    backgroundColor: "#DC2626",
    paddingVertical: 10,
    borderRadius: 9,
    alignItems: "center",
  },
  retryText: {
    color: "#FFFFFF",
    fontWeight: "700",
    fontSize: 14,
  },
  backBtn: {
    flex: 1,
    backgroundColor: "#FFFFFF",
    borderWidth: 1,
    borderColor: "#CBD5E1",
    paddingVertical: 10,
    borderRadius: 9,
    alignItems: "center",
  },
  backText: {
    color: "#334155",
    fontWeight: "700",
    fontSize: 14,
  },
});
