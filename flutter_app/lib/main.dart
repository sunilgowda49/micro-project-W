import 'package:flutter/material.dart';
import 'config.dart';
import 'models/task_models.dart';
import 'screens/connect_screen.dart';
import 'screens/dashboard_screen.dart';
import 'screens/processing_screen.dart';
import 'services/auth_service.dart';
import 'services/notification_service.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  await NotificationService.instance.initialize();
  runApp(const InboxOrganizerApp());
}

enum _AppScreen { connect, processing, dashboard }

class InboxOrganizerApp extends StatefulWidget {
  const InboxOrganizerApp({super.key});

  @override
  State<InboxOrganizerApp> createState() => _InboxOrganizerAppState();
}

class _InboxOrganizerAppState extends State<InboxOrganizerApp> {
  _AppScreen _screen = _AppScreen.connect;
  bool _demoMode = true;
  String? _accessToken;
  String _apiUrl = normalizeBaseUrl(apiBaseUrl);
  TriageResponse? _lastTriage;

  @override
  Widget build(BuildContext context) {
    return MaterialApp(
      title: 'Agentic Inbox-to-Task Organizer',
      debugShowCheckedModeBanner: false,
      theme: ThemeData(
        useMaterial3: true,
        colorScheme: ColorScheme.fromSeed(
          seedColor: const Color(0xFF4F46E5),
          surface: const Color(0xFFF8FAFC),
        ),
        scaffoldBackgroundColor: const Color(0xFFF8FAFC),
      ),
      home: Scaffold(
        body: SafeArea(
          child: switch (_screen) {
            _AppScreen.connect => ConnectScreen(
                apiUrl: _apiUrl,
                onChangeApiUrl: (next) => setState(() => _apiUrl = next),
                onConnectGmailToken: (token) {
                  setState(() {
                    _accessToken = token;
                    _demoMode = false;
                    _screen = _AppScreen.processing;
                  });
                },
                onStartDemoMode: () {
                  setState(() {
                    _accessToken = null;
                    _demoMode = true;
                    _screen = _AppScreen.processing;
                  });
                },
              ),
            _AppScreen.processing => ProcessingScreen(
                apiUrl: _apiUrl,
                demoMode: _demoMode,
                accessToken: _accessToken,
                onComplete: (result) {
                  setState(() {
                    _lastTriage = result;
                    _screen = _AppScreen.dashboard;
                  });
                },
                onBack: () => setState(() => _screen = _AppScreen.connect),
              ),
            _AppScreen.dashboard => DashboardScreen(
                apiUrl: _apiUrl,
                demoMode: _demoMode,
                lastTriage: _lastTriage,
                onRescan: () =>
                    setState(() => _screen = _AppScreen.processing),
                onDisconnect: () async {
                  if (!_demoMode) {
                    await AuthService.instance.disconnect();
                  }
                  if (!mounted) return;
                  setState(() {
                    _accessToken = null;
                    _screen = _AppScreen.connect;
                  });
                },
              ),
          },
        ),
      ),
    );
  }
}
