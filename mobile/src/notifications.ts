import { Platform } from "react-native";
import * as Notifications from "expo-notifications";
import { TaskItem } from "./types";

if (Platform.OS !== "web") {
  Notifications.setNotificationHandler({
    handleNotification: async () => ({
      shouldShowBanner: true,
      shouldShowList: true,
      shouldPlaySound: true,
      shouldSetBadge: true,
    }),
  });
}

export async function registerForLocalNotificationsAsync(): Promise<boolean> {
  if (Platform.OS === "web") {
    return false;
  }
  try {
    if (Platform.OS === "android") {
      await Notifications.setNotificationChannelAsync("urgent-tasks", {
        name: "Urgent Task Alerts",
        importance: Notifications.AndroidImportance.HIGH,
        vibrationPattern: [0, 250, 250, 250],
        lightColor: "#DC2626",
      });
    }

    const existing = await Notifications.getPermissionsAsync();
    let finalStatus = existing.status;
    if (finalStatus !== "granted") {
      const requested = await Notifications.requestPermissionsAsync();
      finalStatus = requested.status;
    }
    return finalStatus === "granted";
  } catch {
    return false;
  }
}

export async function notifyUrgentTasksAsync(urgentAlerts: TaskItem[]): Promise<void> {
  if (Platform.OS === "web" || !urgentAlerts.length) {
    return;
  }
  try {
    const granted = await registerForLocalNotificationsAsync();
    if (!granted) {
      return;
    }

    const top = urgentAlerts[0];
    const count = urgentAlerts.length;
    const title =
      count === 1
        ? "Urgent Task Alert"
        : `${count} Urgent Tasks Need Attention`;
    const body =
      count === 1
        ? `${top.task} (${top.deadline_label})`
        : `${top.task} (${top.deadline_label}) + ${count - 1} more`;

    await Notifications.scheduleNotificationAsync({
      content: {
        title,
        body,
        sound: true,
        data: { urgentCount: count, topTaskId: top.id },
      },
      trigger: null,
    });
  } catch {
    // Gracefully skip if device simulator cannot display notifications
  }
}
