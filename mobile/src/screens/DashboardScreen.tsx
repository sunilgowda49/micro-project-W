import React, { useCallback, useEffect, useMemo, useState } from "react";
import {
  Alert,
  Modal,
  RefreshControl,
  ScrollView,
  StyleSheet,
  Text,
  TextInput,
  TouchableOpacity,
  View,
} from "react-native";
import { Ionicons } from "@expo/vector-icons";
import {
  clearAllTasks,
  createManualTask,
  fetchTasks,
  toggleTaskStatus,
} from "../api";
import { InboxMode, TaskItem, TaskPriority, TriageResponse } from "../types";

interface DashboardScreenProps {
  apiUrl: string;
  mode: InboxMode;
  lastTriage: TriageResponse | null;
  onRescan: () => void;
  onDisconnect: () => void;
}

const PRIORITY_STYLE: Record<
  TaskPriority,
  { bg: string; text: string; border: string }
> = {
  High: { bg: "#FEE2E2", text: "#B91C1C", border: "#FCA5A5" },
  Medium: { bg: "#FEF3C7", text: "#B45309", border: "#FCD34D" },
  Low: { bg: "#ECFDF5", text: "#047857", border: "#A7F3D0" },
};

export function DashboardScreen({
  apiUrl,
  mode,
  lastTriage,
  onRescan,
  onDisconnect,
}: DashboardScreenProps) {
  const [tasks, setTasks] = useState<TaskItem[]>([]);
  const [urgentAlerts, setUrgentAlerts] = useState<TaskItem[]>(
    lastTriage?.urgent_alerts || []
  );
  const [refreshing, setRefreshing] = useState(false);
  const [statusFilter, setStatusFilter] = useState<"All" | "Pending" | "Completed">("All");
  const [priorityFilter, setPriorityFilter] = useState<"All" | TaskPriority>("All");
  const [showAddModal, setShowAddModal] = useState(false);
  const [showFilteredEmails, setShowFilteredEmails] = useState(false);

  // Manual Task Form state
  const [newTaskTitle, setNewTaskTitle] = useState("");
  const [newDeadline, setNewDeadline] = useState("");
  const [newPriority, setNewPriority] = useState<TaskPriority>("Medium");
  const [savingManual, setSavingManual] = useState(false);

  const loadTasks = useCallback(async () => {
    setRefreshing(true);
    try {
      const data = await fetchTasks(apiUrl, mode);
      setTasks(data.tasks);
      setUrgentAlerts(data.urgent_alerts);
    } catch (err: unknown) {
      const msg = err instanceof Error ? err.message : "Could not load tasks.";
      Alert.alert("Sync Error", msg);
    } finally {
      setRefreshing(false);
    }
  }, [apiUrl, mode]);

  useEffect(() => {
    loadTasks();
  }, [loadTasks]);

  const handleToggle = async (item: TaskItem) => {
    const nextStatus = item.status === "Pending" ? "Completed" : "Pending";
    setTasks((prev) =>
      prev.map((t) =>
        t.id === item.id
          ? { ...t, status: nextStatus, is_urgent: nextStatus === "Pending" && (t.priority === "High" || t.due_within_48h) }
          : t
      )
    );

    try {
      const updated = await toggleTaskStatus(apiUrl, item.id, nextStatus, mode);
      setUrgentAlerts(updated.urgent_alerts);
      setTasks((prev) =>
        prev.map((t) => (t.id === item.id ? updated.task : t))
      );
    } catch (err: unknown) {
      loadTasks();
      Alert.alert(
        "Update Failed",
        err instanceof Error ? err.message : "Could not update task status."
      );
    }
  };

  const handleAddManualTask = async () => {
    const cleaned = newTaskTitle.trim();
    if (!cleaned) {
      Alert.alert("Missing Title", "Please enter a task description.");
      return;
    }
    setSavingManual(true);
    try {
      const res = await createManualTask(apiUrl, {
        task: cleaned,
        deadline: newDeadline.trim() || "None",
        priority: newPriority,
        source: mode,
      });
      setTasks((prev) => [res.task, ...prev]);
      setUrgentAlerts(res.urgent_alerts);
      setNewTaskTitle("");
      setNewDeadline("");
      setNewPriority("Medium");
      setShowAddModal(false);
    } catch (err: unknown) {
      Alert.alert(
        "Add Task Failed",
        err instanceof Error ? err.message : "Could not create task."
      );
    } finally {
      setSavingManual(false);
    }
  };

  const handleResetDemo = async () => {
    try {
      await clearAllTasks(apiUrl, mode);
      onRescan();
    } catch (err: unknown) {
      Alert.alert(
        "Reset Failed",
        err instanceof Error ? err.message : "Could not reset tasks."
      );
    }
  };

  const filteredTasks = useMemo(() => {
    return tasks.filter((item) => {
      if (statusFilter !== "All" && item.status !== statusFilter) return false;
      if (priorityFilter !== "All" && item.priority !== priorityFilter) return false;
      return true;
    });
  }, [tasks, statusFilter, priorityFilter]);

  const activeCount = tasks.filter((t) => t.status === "Pending").length;
  const ignoredCount = lastTriage?.ignored_count ?? 0;

  return (
    <View style={styles.root}>
      <ScrollView
        contentContainerStyle={styles.scroll}
        refreshControl={
          <RefreshControl refreshing={refreshing} onRefresh={loadTasks} tintColor="#4F46E5" />
        }
      >
        {/* Top Bar */}
        <View style={styles.header}>
          <View style={styles.headerLeft}>
            <View style={styles.modePill}>
              <Text style={styles.modePillText}>
                {mode === "demo" ? "Demo Mode" : "Gmail Read-Only"}
              </Text>
            </View>
            <Text style={styles.headerTitle}>Inbox-to-Task Dashboard</Text>
          </View>
          <TouchableOpacity style={styles.switchBtn} onPress={onDisconnect}>
            <Ionicons name="log-out-outline" size={18} color="#475569" />
          </TouchableOpacity>
        </View>

        {lastTriage?.used_fallback && (
          <View style={styles.fallbackNotice}>
            <Text style={styles.fallbackText}>
              Demo Preview active (set GEMINI_API_KEY in backend/.env to run live Gemini AI).
            </Text>
          </View>
        )}

        {/* Urgent Alert Banner */}
        {urgentAlerts.length > 0 ? (
          <View style={styles.urgentCard}>
            <View style={styles.urgentHeader}>
              <Ionicons name="warning" size={18} color="#DC2626" />
              <Text style={styles.urgentTitle}>
                Urgent Alerts ({urgentAlerts.length})
              </Text>
            </View>
            {urgentAlerts.map((alert) => (
              <View key={alert.id} style={styles.urgentItem}>
                <Text style={styles.urgentTask}>{alert.task}</Text>
                <Text style={styles.urgentMeta}>
                  {alert.priority} Priority • {alert.deadline_label} ({alert.deadline})
                </Text>
              </View>
            ))}
          </View>
        ) : (
          <View style={styles.calmCard}>
            <Ionicons name="checkmark-circle" size={18} color="#059669" />
            <Text style={styles.calmText}>No urgent High-priority or &lt;48h tasks pending.</Text>
          </View>
        )}

        {/* Summary Metrics Strip */}
        <View style={styles.metricsRow}>
          <View style={styles.metricBox}>
            <Text style={styles.metricVal}>{activeCount}</Text>
            <Text style={styles.metricLabel}>Active Tasks</Text>
          </View>
          <View style={styles.metricBox}>
            <Text style={[styles.metricVal, urgentAlerts.length > 0 && { color: "#DC2626" }]}>
              {urgentAlerts.length}
            </Text>
            <Text style={styles.metricLabel}>Urgent</Text>
          </View>
          <View style={styles.metricBox}>
            <Text style={styles.metricVal}>{ignoredCount}</Text>
            <Text style={styles.metricLabel}>Filtered Out</Text>
          </View>
        </View>

        {/* Action Row */}
        <View style={styles.actionRow}>
          <TouchableOpacity style={styles.rescanBtn} onPress={onRescan}>
            <Ionicons name="refresh" size={16} color="#FFFFFF" />
            <Text style={styles.rescanText}>Re-scan Inbox</Text>
          </TouchableOpacity>
          <TouchableOpacity style={styles.addBtn} onPress={() => setShowAddModal(true)}>
            <Ionicons name="add" size={18} color="#4F46E5" />
            <Text style={styles.addBtnText}>Add Task</Text>
          </TouchableOpacity>
        </View>

        {/* Filters */}
        <View style={styles.filterRow}>
          {(["All", "Pending", "Completed"] as const).map((s) => (
            <TouchableOpacity
              key={s}
              style={[styles.chip, statusFilter === s && styles.chipActive]}
              onPress={() => setStatusFilter(s)}
            >
              <Text style={[styles.chipText, statusFilter === s && styles.chipTextActive]}>
                {s}
              </Text>
            </TouchableOpacity>
          ))}
        </View>

        <View style={styles.filterRow}>
          {(["All", "High", "Medium", "Low"] as const).map((p) => (
            <TouchableOpacity
              key={p}
              style={[styles.chip, priorityFilter === p && styles.chipActive]}
              onPress={() => setPriorityFilter(p)}
            >
              <Text style={[styles.chipText, priorityFilter === p && styles.chipTextActive]}>
                {p === "All" ? "All Priorities" : p}
              </Text>
            </TouchableOpacity>
          ))}
        </View>

        {/* Task Cards */}
        {filteredTasks.length === 0 ? (
          <View style={styles.emptyCard}>
            <Text style={styles.emptyTitle}>
              {mode === "gmail" && lastTriage
                ? `Scanned ${lastTriage.emails_scanned} real Gmail emails — 0 actionable tasks`
                : "No tasks in this view"}
            </Text>
            <Text style={styles.emptySub}>
              {mode === "gmail" && lastTriage
                ? `Gemini filtered ${lastTriage.ignored_count} promotional/notification emails. Tap below to inspect them or pull down to refresh.`
                : "Pull down to refresh or tap Re-scan Inbox."}
            </Text>
          </View>
        ) : (
          filteredTasks.map((item) => {
            const done = item.status === "Completed";
            const prioColors = PRIORITY_STYLE[item.priority] || PRIORITY_STYLE.Medium;
            return (
              <TouchableOpacity
                key={item.id}
                style={[styles.taskCard, done && styles.taskCardDone]}
                activeOpacity={0.8}
                onPress={() => handleToggle(item)}
              >
                <View style={styles.taskTopRow}>
                  <Ionicons
                    name={done ? "checkbox" : "square-outline"}
                    size={22}
                    color={done ? "#059669" : "#4F46E5"}
                  />
                  <Text style={[styles.taskTitle, done && styles.taskTitleDone]}>
                    {item.task}
                  </Text>
                </View>

                <View style={styles.taskMetaRow}>
                  <View
                    style={[
                      styles.prioBadge,
                      { backgroundColor: prioColors.bg, borderColor: prioColors.border },
                    ]}
                  >
                    <Text style={[styles.prioText, { color: prioColors.text }]}>
                      {item.priority}
                    </Text>
                  </View>

                  <Text
                    style={[
                      styles.deadlineText,
                      item.due_within_48h && !done && { color: "#DC2626", fontWeight: "700" },
                    ]}
                  >
                    Due: {item.deadline} • {item.deadline_label}
                  </Text>
                </View>

                <Text style={styles.senderText} numberOfLines={1}>
                  From: {item.sender}
                </Text>
                <Text style={styles.subjectText} numberOfLines={1}>
                  Email: {item.subject}
                </Text>
              </TouchableOpacity>
            );
          })
        )}

        {lastTriage && lastTriage.ignored_emails.length > 0 && (
          <View style={styles.filteredWrap}>
            <TouchableOpacity
              style={styles.filteredToggle}
              onPress={() => setShowFilteredEmails((prev) => !prev)}
            >
              <Ionicons
                name={showFilteredEmails ? "chevron-up" : "chevron-down"}
                size={16}
                color="#475569"
              />
              <Text style={styles.filteredToggleText}>
                {showFilteredEmails ? "Hide" : "View"} {lastTriage.ignored_emails.length} Filtered{" "}
                {mode === "gmail" ? "Gmail" : "Sample"} Emails ({lastTriage.emails_scanned} scanned)
              </Text>
            </TouchableOpacity>

            {showFilteredEmails && (
              <View style={styles.filteredList}>
                {lastTriage.ignored_emails.map((ig, idx) => (
                  <View key={`${ig.subject}-${idx}`} style={styles.filteredItem}>
                    <Text style={styles.filteredSubj} numberOfLines={2}>
                      {ig.subject}
                    </Text>
                    <Text style={styles.filteredMeta} numberOfLines={1}>
                      {ig.sender}
                    </Text>
                    <Text style={styles.filteredReason}>{ig.reason}</Text>
                  </View>
                ))}
              </View>
            )}
          </View>
        )}

        {mode === "demo" && (
          <TouchableOpacity style={styles.resetLink} onPress={handleResetDemo}>
            <Text style={styles.resetLinkText}>Reset Demo Database & Re-scan</Text>
          </TouchableOpacity>
        )}
      </ScrollView>

      {/* Manual Task Modal */}
      <Modal
        visible={showAddModal}
        animationType="slide"
        transparent
        onRequestClose={() => setShowAddModal(false)}
      >
        <View style={styles.modalOverlay}>
          <View style={styles.modalCard}>
            <Text style={styles.modalTitle}>Add Manual Task</Text>

            <Text style={styles.fieldLabel}>Task Description</Text>
            <TextInput
              style={styles.modalInput}
              placeholder="e.g., Submit capstone slides"
              value={newTaskTitle}
              onChangeText={setNewTaskTitle}
            />

            <Text style={styles.fieldLabel}>Due Date (YYYY-MM-DD or blank)</Text>
            <TextInput
              style={styles.modalInput}
              placeholder="2026-12-12"
              value={newDeadline}
              onChangeText={setNewDeadline}
              autoCapitalize="none"
            />

            <Text style={styles.fieldLabel}>Priority</Text>
            <View style={styles.prioSelectRow}>
              {(["High", "Medium", "Low"] as TaskPriority[]).map((p) => (
                <TouchableOpacity
                  key={p}
                  style={[
                    styles.prioOption,
                    newPriority === p && styles.prioOptionActive,
                  ]}
                  onPress={() => setNewPriority(p)}
                >
                  <Text
                    style={[
                      styles.prioOptionText,
                      newPriority === p && styles.prioOptionTextActive,
                    ]}
                  >
                    {p}
                  </Text>
                </TouchableOpacity>
              ))}
            </View>

            <View style={styles.modalActions}>
              <TouchableOpacity
                style={styles.modalCancel}
                onPress={() => setShowAddModal(false)}
              >
                <Text style={styles.modalCancelText}>Cancel</Text>
              </TouchableOpacity>
              <TouchableOpacity
                style={styles.modalSave}
                disabled={savingManual}
                onPress={handleAddManualTask}
              >
                <Text style={styles.modalSaveText}>
                  {savingManual ? "Saving..." : "Save Task"}
                </Text>
              </TouchableOpacity>
            </View>
          </View>
        </View>
      </Modal>
    </View>
  );
}

const styles = StyleSheet.create({
  root: {
    flex: 1,
    backgroundColor: "#F8FAFC",
  },
  scroll: {
    padding: 16,
    paddingBottom: 40,
  },
  header: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "space-between",
    marginBottom: 14,
  },
  headerLeft: {
    flex: 1,
  },
  modePill: {
    alignSelf: "flex-start",
    backgroundColor: "#EEF2FF",
    paddingHorizontal: 10,
    paddingVertical: 3,
    borderRadius: 999,
    marginBottom: 4,
  },
  modePillText: {
    fontSize: 11,
    fontWeight: "700",
    color: "#3730A3",
  },
  headerTitle: {
    fontSize: 22,
    fontWeight: "800",
    color: "#0F172A",
  },
  switchBtn: {
    padding: 10,
    borderRadius: 10,
    backgroundColor: "#FFFFFF",
    borderWidth: 1,
    borderColor: "#E2E8F0",
  },
  fallbackNotice: {
    backgroundColor: "#FFFBEB",
    borderColor: "#FDE68A",
    borderWidth: 1,
    borderRadius: 10,
    padding: 10,
    marginBottom: 12,
  },
  fallbackText: {
    color: "#92400E",
    fontSize: 12,
    fontWeight: "600",
  },
  urgentCard: {
    backgroundColor: "#FEF2F2",
    borderColor: "#FECACA",
    borderWidth: 1,
    borderLeftWidth: 5,
    borderLeftColor: "#DC2626",
    borderRadius: 14,
    padding: 14,
    marginBottom: 14,
  },
  urgentHeader: {
    flexDirection: "row",
    alignItems: "center",
    gap: 6,
    marginBottom: 8,
  },
  urgentTitle: {
    color: "#991B1B",
    fontSize: 15,
    fontWeight: "800",
  },
  urgentItem: {
    paddingTop: 6,
    borderTopWidth: 1,
    borderTopColor: "#FEE2E2",
    marginTop: 4,
  },
  urgentTask: {
    color: "#7F1D1D",
    fontWeight: "700",
    fontSize: 13.5,
  },
  urgentMeta: {
    color: "#B91C1C",
    fontSize: 12,
    marginTop: 2,
  },
  calmCard: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    backgroundColor: "#ECFDF5",
    borderColor: "#A7F3D0",
    borderWidth: 1,
    borderRadius: 12,
    padding: 12,
    marginBottom: 14,
  },
  calmText: {
    color: "#065F46",
    fontWeight: "600",
    fontSize: 13,
  },
  metricsRow: {
    flexDirection: "row",
    gap: 10,
    marginBottom: 14,
  },
  metricBox: {
    flex: 1,
    backgroundColor: "#FFFFFF",
    borderRadius: 12,
    borderWidth: 1,
    borderColor: "#E2E8F0",
    paddingVertical: 12,
    alignItems: "center",
  },
  metricVal: {
    fontSize: 22,
    fontWeight: "800",
    color: "#0F172A",
  },
  metricLabel: {
    fontSize: 11.5,
    fontWeight: "600",
    color: "#64748B",
    marginTop: 2,
  },
  actionRow: {
    flexDirection: "row",
    gap: 10,
    marginBottom: 12,
  },
  rescanBtn: {
    flex: 1.4,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
    backgroundColor: "#4F46E5",
    paddingVertical: 12,
    borderRadius: 11,
  },
  rescanText: {
    color: "#FFFFFF",
    fontWeight: "700",
    fontSize: 14,
  },
  addBtn: {
    flex: 1,
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 5,
    backgroundColor: "#EEF2FF",
    borderColor: "#C7D2FE",
    borderWidth: 1,
    paddingVertical: 12,
    borderRadius: 11,
  },
  addBtnText: {
    color: "#3730A3",
    fontWeight: "700",
    fontSize: 14,
  },
  filterRow: {
    flexDirection: "row",
    gap: 8,
    marginBottom: 8,
    flexWrap: "wrap",
  },
  chip: {
    paddingHorizontal: 12,
    paddingVertical: 6,
    borderRadius: 999,
    backgroundColor: "#FFFFFF",
    borderWidth: 1,
    borderColor: "#E2E8F0",
  },
  chipActive: {
    backgroundColor: "#0F172A",
    borderColor: "#0F172A",
  },
  chipText: {
    fontSize: 12,
    fontWeight: "600",
    color: "#475569",
  },
  chipTextActive: {
    color: "#FFFFFF",
  },
  taskCard: {
    backgroundColor: "#FFFFFF",
    borderRadius: 14,
    borderWidth: 1,
    borderColor: "#E2E8F0",
    padding: 14,
    marginTop: 8,
  },
  taskCardDone: {
    opacity: 0.72,
    backgroundColor: "#F8FAFC",
  },
  taskTopRow: {
    flexDirection: "row",
    alignItems: "flex-start",
    gap: 10,
    marginBottom: 8,
  },
  taskTitle: {
    flex: 1,
    fontSize: 15,
    fontWeight: "700",
    color: "#0F172A",
    lineHeight: 21,
  },
  taskTitleDone: {
    textDecorationLine: "line-through",
    color: "#94A3B8",
  },
  taskMetaRow: {
    flexDirection: "row",
    alignItems: "center",
    gap: 8,
    marginBottom: 8,
    flexWrap: "wrap",
  },
  prioBadge: {
    paddingHorizontal: 9,
    paddingVertical: 3,
    borderRadius: 999,
    borderWidth: 1,
  },
  prioText: {
    fontSize: 11,
    fontWeight: "700",
  },
  deadlineText: {
    fontSize: 12,
    color: "#475569",
    fontWeight: "600",
  },
  senderText: {
    fontSize: 12,
    color: "#334155",
    marginBottom: 2,
  },
  subjectText: {
    fontSize: 11.5,
    color: "#64748B",
  },
  emptyCard: {
    backgroundColor: "#FFFFFF",
    borderRadius: 14,
    borderWidth: 1,
    borderColor: "#E2E8F0",
    padding: 24,
    alignItems: "center",
    marginTop: 10,
  },
  emptyTitle: {
    fontSize: 15,
    fontWeight: "700",
    color: "#0F172A",
    marginBottom: 4,
  },
  emptySub: {
    fontSize: 13,
    color: "#64748B",
  },
  resetLink: {
    marginTop: 20,
    alignItems: "center",
    paddingVertical: 8,
  },
  resetLinkText: {
    fontSize: 13,
    color: "#64748B",
    textDecorationLine: "underline",
  },
  modalOverlay: {
    flex: 1,
    backgroundColor: "rgba(15, 23, 42, 0.45)",
    justifyContent: "flex-end",
  },
  modalCard: {
    backgroundColor: "#FFFFFF",
    borderTopLeftRadius: 20,
    borderTopRightRadius: 20,
    padding: 20,
    paddingBottom: 28,
  },
  modalTitle: {
    fontSize: 18,
    fontWeight: "800",
    color: "#0F172A",
    marginBottom: 14,
  },
  fieldLabel: {
    fontSize: 12.5,
    fontWeight: "700",
    color: "#475569",
    marginBottom: 6,
  },
  modalInput: {
    borderWidth: 1,
    borderColor: "#CBD5E1",
    borderRadius: 10,
    paddingHorizontal: 12,
    paddingVertical: 10,
    fontSize: 14,
    marginBottom: 12,
    color: "#0F172A",
  },
  prioSelectRow: {
    flexDirection: "row",
    gap: 8,
    marginBottom: 18,
  },
  prioOption: {
    flex: 1,
    paddingVertical: 10,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: "#CBD5E1",
    alignItems: "center",
  },
  prioOptionActive: {
    backgroundColor: "#4F46E5",
    borderColor: "#4F46E5",
  },
  prioOptionText: {
    fontWeight: "700",
    color: "#334155",
    fontSize: 13,
  },
  prioOptionTextActive: {
    color: "#FFFFFF",
  },
  modalActions: {
    flexDirection: "row",
    gap: 10,
  },
  modalCancel: {
    flex: 1,
    paddingVertical: 12,
    borderRadius: 10,
    borderWidth: 1,
    borderColor: "#CBD5E1",
    alignItems: "center",
  },
  modalCancelText: {
    color: "#334155",
    fontWeight: "700",
  },
  modalSave: {
    flex: 1,
    paddingVertical: 12,
    borderRadius: 10,
    backgroundColor: "#4F46E5",
    alignItems: "center",
  },
  modalSaveText: {
    color: "#FFFFFF",
    fontWeight: "700",
  },
  filteredWrap: {
    marginTop: 16,
  },
  filteredToggle: {
    flexDirection: "row",
    alignItems: "center",
    justifyContent: "center",
    gap: 6,
    paddingVertical: 10,
    backgroundColor: "#FFFFFF",
    borderRadius: 10,
    borderWidth: 1,
    borderColor: "#E2E8F0",
  },
  filteredToggleText: {
    fontSize: 13,
    fontWeight: "700",
    color: "#334155",
  },
  filteredList: {
    marginTop: 8,
    backgroundColor: "#FFFFFF",
    borderRadius: 12,
    borderWidth: 1,
    borderColor: "#E2E8F0",
    padding: 12,
    gap: 10,
  },
  filteredItem: {
    borderBottomWidth: 1,
    borderBottomColor: "#F1F5F9",
    paddingBottom: 8,
  },
  filteredSubj: {
    fontSize: 13,
    fontWeight: "700",
    color: "#0F172A",
  },
  filteredMeta: {
    fontSize: 11.5,
    color: "#64748B",
    marginTop: 2,
  },
  filteredReason: {
    fontSize: 11.5,
    color: "#4F46E5",
    marginTop: 2,
    fontWeight: "600",
  },
});
