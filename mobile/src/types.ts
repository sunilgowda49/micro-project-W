export type TaskPriority = "High" | "Medium" | "Low";
export type TaskStatus = "Pending" | "Completed";
export type ScreenName = "connect" | "processing" | "dashboard";
export type InboxMode = "demo" | "gmail";

export interface TaskItem {
  id: number;
  task: string;
  deadline: string;
  priority: TaskPriority;
  sender: string;
  subject: string;
  status: TaskStatus;
  created_at: string;
  due_within_48h: boolean;
  deadline_label: string;
  is_urgent: boolean;
}

export interface IgnoredEmail {
  subject: string;
  sender: string;
  reason: string;
}

export interface TriageResponse {
  new_tasks: TaskItem[];
  urgent_alerts: TaskItem[];
  ignored_count: number;
  emails_scanned: number;
  duplicates_skipped: number;
  ignored_emails: IgnoredEmail[];
  model_used: string;
  used_fallback: boolean;
  summary: string;
}

export interface TasksListResponse {
  tasks: TaskItem[];
  urgent_alerts: TaskItem[];
  total_active: number;
  total_completed: number;
}
