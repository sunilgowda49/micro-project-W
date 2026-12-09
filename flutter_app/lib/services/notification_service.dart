import 'package:flutter_local_notifications/flutter_local_notifications.dart';
import '../models/task_models.dart';

class NotificationService {
  NotificationService._();

  static final NotificationService instance = NotificationService._();

  final FlutterLocalNotificationsPlugin _plugin =
      FlutterLocalNotificationsPlugin();
  bool _initialized = false;

  Future<void> initialize() async {
    if (_initialized) return;
    const settings = InitializationSettings(
      android: AndroidInitializationSettings('@mipmap/ic_launcher'),
    );
    await _plugin.initialize(settings: settings);
    await _plugin
        .resolvePlatformSpecificImplementation<
          AndroidFlutterLocalNotificationsPlugin
        >()
        ?.requestNotificationsPermission();
    _initialized = true;
  }

  Future<void> showUrgentAlerts(List<TaskItem> urgentAlerts) async {
    if (urgentAlerts.isEmpty) return;
    try {
      await initialize();
      final top = urgentAlerts.first;
      final count = urgentAlerts.length;
      final title = count == 1
          ? 'Urgent Task Alert'
          : '$count Urgent Tasks Need Attention';
      final body = count == 1
          ? '${top.task} (${top.deadlineLabel})'
          : '${top.task} (${top.deadlineLabel}) + ${count - 1} more';

      const details = NotificationDetails(
        android: AndroidNotificationDetails(
          'urgent_tasks_channel',
          'Urgent Task Alerts',
          channelDescription:
              'Instant alerts for High priority or <48h deadline tasks.',
          importance: Importance.max,
          priority: Priority.high,
        ),
      );

      await _plugin.show(
        id: 1001,
        title: title,
        body: body,
        notificationDetails: details,
      );
    } catch (_) {
      // Do not block UI flow if OS notification permission was declined.
    }
  }
}
