import 'dart:convert';
import 'package:http/http.dart' as http;
import '../config.dart';
import '../models/task_models.dart';

class ApiService {
  const ApiService(this.baseUrl);

  final String baseUrl;

  String get _cleanBase => normalizeBaseUrl(baseUrl);

  Map<String, dynamic> _decodeResponse(http.Response response) {
    final raw = response.body.trim();
    Map<String, dynamic> decoded = {};
    if (raw.isNotEmpty) {
      final parsed = jsonDecode(raw);
      if (parsed is Map<String, dynamic>) {
        decoded = parsed;
      }
    }
    if (response.statusCode < 200 || response.statusCode >= 300) {
      final detail = decoded['detail']?.toString();
      throw Exception(
        detail != null && detail.isNotEmpty
            ? detail
            : 'Backend returned HTTP ${response.statusCode}',
      );
    }
    return decoded;
  }

  Future<TriageResponse> triageInbox({
    required bool demoMode,
    String? accessToken,
    int limit = 10,
  }) async {
    final uri = Uri.parse('$_cleanBase/api/triage');
    final response = await http
        .post(
          uri,
          headers: const {'Content-Type': 'application/json'},
          body: jsonEncode({
            'demo_mode': demoMode,
            'access_token': demoMode ? null : accessToken,
            'limit': limit,
          }),
        )
        .timeout(const Duration(seconds: 60));
    return TriageResponse.fromJson(_decodeResponse(response));
  }

  Future<TasksListResponse> fetchTasks({String? source}) async {
    final query = source != null ? '?source=$source' : '';
    final uri = Uri.parse('$_cleanBase/api/tasks$query');
    final response = await http.get(uri).timeout(const Duration(seconds: 20));
    return TasksListResponse.fromJson(_decodeResponse(response));
  }

  Future<({TaskItem task, List<TaskItem> urgentAlerts})> toggleTaskStatus(
    int taskId, {
    String? status,
    String? source,
  }) async {
    final query = source != null ? '?source=$source' : '';
    final uri = Uri.parse('$_cleanBase/api/tasks/$taskId$query');
    final response = await http
        .patch(
          uri,
          headers: const {'Content-Type': 'application/json'},
          body: jsonEncode(status != null ? {'status': status} : {}),
        )
        .timeout(const Duration(seconds: 20));
    final data = _decodeResponse(response);
    final rawUrgent = (data['urgent_alerts'] as List<dynamic>?) ?? const [];
    return (
      task: TaskItem.fromJson(data['task'] as Map<String, dynamic>),
      urgentAlerts: rawUrgent
          .whereType<Map<String, dynamic>>()
          .map(TaskItem.fromJson)
          .toList(),
    );
  }

  Future<({TaskItem task, List<TaskItem> urgentAlerts})> createManualTask({
    required String task,
    String deadline = 'None',
    String priority = 'Medium',
    String source = 'manual',
  }) async {
    final uri = Uri.parse('$_cleanBase/api/tasks');
    final response = await http
        .post(
          uri,
          headers: const {'Content-Type': 'application/json'},
          body: jsonEncode({
            'task': task,
            'deadline': deadline.trim().isEmpty ? 'None' : deadline.trim(),
            'priority': priority,
            'source': source,
          }),
        )
        .timeout(const Duration(seconds: 20));
    final data = _decodeResponse(response);
    final rawUrgent = (data['urgent_alerts'] as List<dynamic>?) ?? const [];
    return (
      task: TaskItem.fromJson(data['task'] as Map<String, dynamic>),
      urgentAlerts: rawUrgent
          .whereType<Map<String, dynamic>>()
          .map(TaskItem.fromJson)
          .toList(),
    );
  }

  Future<void> clearTasks({String? source}) async {
    final query = source != null ? '?source=$source' : '';
    final uri = Uri.parse('$_cleanBase/api/tasks$query');
    final response =
        await http.delete(uri).timeout(const Duration(seconds: 20));
    _decodeResponse(response);
  }
}
