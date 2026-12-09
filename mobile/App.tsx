import React, { useEffect, useState } from "react";
import { StatusBar } from "expo-status-bar";
import { SafeAreaProvider, SafeAreaView } from "react-native-safe-area-context";
import { StyleSheet } from "react-native";
import { getEnvApiUrl, isLocalhostUrl, resolveApiUrl } from "./src/config";
import { ConnectScreen } from "./src/screens/ConnectScreen";
import { ProcessingScreen } from "./src/screens/ProcessingScreen";
import { DashboardScreen } from "./src/screens/DashboardScreen";
import { InboxMode, ScreenName, TriageResponse } from "./src/types";

export default function App() {
  const envApiUrl = getEnvApiUrl();
  const [screen, setScreen] = useState<ScreenName>("connect");
  const [mode, setMode] = useState<InboxMode>("demo");
  const [accessToken, setAccessToken] = useState<string | null>(null);
  const [apiUrl, setApiUrl] = useState<string>(() => resolveApiUrl());
  const [lastTriage, setLastTriage] = useState<TriageResponse | null>(null);

  useEffect(() => {
    setApiUrl((prev) => {
      if (isLocalhostUrl(prev) && !isLocalhostUrl(envApiUrl)) {
        return envApiUrl;
      }
      return resolveApiUrl(prev);
    });
  }, [envApiUrl]);

  const effectiveApiUrl = resolveApiUrl(apiUrl);

  return (
    <SafeAreaProvider>
      <SafeAreaView style={styles.container}>
        <StatusBar style="dark" />
        {screen === "connect" && (
          <ConnectScreen
            apiUrl={effectiveApiUrl}
            onChangeApiUrl={(nextUrl) => setApiUrl(resolveApiUrl(nextUrl))}
            onConnectGmailToken={(token) => {
              setAccessToken(token);
              setMode("gmail");
              setScreen("processing");
            }}
            onStartDemoMode={() => {
              setAccessToken(null);
              setMode("demo");
              setScreen("processing");
            }}
          />
        )}

        {screen === "processing" && (
          <ProcessingScreen
            apiUrl={effectiveApiUrl}
            mode={mode}
            accessToken={accessToken}
            onUpdateApiUrl={(nextUrl) => setApiUrl(resolveApiUrl(nextUrl))}
            onComplete={(result) => {
              setLastTriage(result);
              setScreen("dashboard");
            }}
            onBack={() => setScreen("connect")}
          />
        )}

        {screen === "dashboard" && (
          <DashboardScreen
            apiUrl={effectiveApiUrl}
            mode={mode}
            lastTriage={lastTriage}
            onRescan={() => setScreen("processing")}
            onDisconnect={() => {
              setAccessToken(null);
              setScreen("connect");
            }}
          />
        )}
      </SafeAreaView>
    </SafeAreaProvider>
  );
}

const styles = StyleSheet.create({
  container: {
    flex: 1,
    backgroundColor: "#F8FAFC",
  },
});
