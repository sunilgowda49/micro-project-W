class TaskItem {
  const TaskItem({
    required this.id,
    required this.task,
    required this.deadline,
    required this.priority,
    required this.sender,
    required this.subject,
    required this.status,
    required this.createdAt,
    required this.dueWithin48h,
    required this.deadlineLabel,
    required this.isUrgent,
  });

  final int id;
  final String task;
  final String deadline;
  final String priority;
  final String sender;
  final String subject;
  final String status;
  final String createdAt;
  final bool dueWithin48h;
  final String deadlineLabel;
  final bool isUrgent;

  bool get isCompleted => status == 'Completed';

  TaskItem copyWith({String? status, bool? isUrgent}) {
    return TaskItem(
      id: id,
      task: task,
      deadline: deadline,
      priority: priority,
      sender: sender,
      subject: subject,
      status: status ?? this.status,
      createdAt: createdAt,
      dueWithin48h: dueWithin48h,
      deadlineLabel: deadlineLabel,
      isUrgent: isUrgent ?? this.isUrgent,
    );
  }

  factory TaskItem.fromJson(Map<String, dynamic> json) {
    return TaskItem(
      id: (json['id'] as num?)?.toInt() ?? 0,
      task: (json['task'] ?? '').toString(),
      deadline: (json['deadline'] ?? 'None').toString(),
      priority: (json['priority'] ?? 'Medium').toString(),
      sender: (json['sender'] ?? 'Unknown Sender').toString(),
      subject: (json['subject'] ?? '(No Subject)').toString(),
      status: (json['status'] ?? 'Pending').toString(),
      createdAt: (json['created_at'] ?? '').toString(),
      dueWithin48h: json['due_within_48h'] == true,
      deadlineLabel: (json['deadline_label'] ?? '').toString(),
      isUrgent: json['is_urgent'] == true,
    );
  }
}

class IgnoredEmail {
  const IgnoredEmail({
    required this.subject,
    required this.sender,
    required this.reason,
  });

  final String subject;
  final String sender;
  final String reason;

  factory IgnoredEmail.fromJson(Map<String, dynamic> json) {
    return IgnoredEmail(
      subject: (json['subject'] ?? '(No Subject)').toString(),
      sender: (json['sender'] ?? '').toString(),
      reason: (json['reason'] ?? 'Filtered email').toString(),
    );
  }
}

class TriageResponse {
  const TriageResponse({
    required this.newTasks,
    required this.urgentAlerts,
    required this.ignoredCount,
    required this.emailsScanned,
    required this.duplicatesSkipped,
    required this.ignoredEmails,
    required this.modelUsed,
    required this.usedFallback,
    required this.summary,
  });

  final List<TaskItem> newTasks;
  final List<TaskItem> urgentAlerts;
  final int ignoredCount;
  final int emailsScanned;
  final int duplicatesSkipped;
  final List<IgnoredEmail> ignoredEmails;
  final String modelUsed;
  final bool usedFallback;
  final String summary;

  factory TriageResponse.fromJson(Map<String, dynamic> json) {
    final rawNew = (json['new_tasks'] as List<dynamic>?) ?? const [];
    final rawUrgent = (json['urgent_alerts'] as List<dynamic>?) ?? const [];
    final rawIgnored = (json['ignored_emails'] as List<dynamic>?) ?? const [];
    return TriageResponse(
      newTasks: rawNew
          .whereType<Map<String, dynamic>>()
          .map(TaskItem.fromJson)
          .toList(),
      urgentAlerts: rawUrgent
          .whereType<Map<String, dynamic>>()
          .map(TaskItem.fromJson)
          .toList(),
      ignoredCount: (json['ignored_count'] as num?)?.toInt() ?? 0,
      emailsScanned: (json['emails_scanned'] as num?)?.toInt() ?? 0,
      duplicatesSkipped: (json['duplicates_skipped'] as num?)?.toInt() ?? 0,
      ignoredEmails: rawIgnored
          .whereType<Map<String, dynamic>>()
          .map(IgnoredEmail.fromJson)
          .toList(),
      modelUsed: (json['model_used'] ?? '').toString(),
      usedFallback: json['used_fallback'] == true,
      summary: (json['summary'] ?? '').toString(),
    );
  }
}

class TasksListResponse {
  const TasksListResponse({
    required this.tasks,
    required this.urgentAlerts,
    required this.totalActive,
    required this.totalCompleted,
  });

  final List<TaskItem> tasks;
  final List<TaskItem> urgentAlerts;
  final int totalActive;
  final int totalCompleted;

  factory TasksListResponse.fromJson(Map<String, dynamic> json) {
    final rawTasks = (json['tasks'] as List<dynamic>?) ?? const [];
    final rawUrgent = (json['urgent_alerts'] as List<dynamic>?) ?? const [];
    return TasksListResponse(
      tasks: rawTasks
          .whereType<Map<String, dynamic>>()
          .map(TaskItem.fromJson)
          .toList(),
      urgentAlerts: rawUrgent
          .whereType<Map<String, dynamic>>()
          .map(TaskItem.fromJson)
          .toList(),
      totalActive: (json['total_active'] as num?)?.toInt() ?? 0,
      totalCompleted: (json['total_completed'] as num?)?.toInt() ?? 0,
    );
  }
}
