import 'dart:async';
import 'package:flutter/material.dart';
import 'package:flutter/services.dart' show MissingPluginException;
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
  String? _authError;
  String _apiUrl = normalizeBaseUrl(apiBaseUrl);
  TriageResponse? _lastTriage;
  StreamSubscription<Uri>? _linkSubscription;

  @override
  void initState() {
    super.initState();
    _initDeepLinks();
  }

  @override
  void dispose() {
    _linkSubscription?.cancel();
    super.dispose();
  }

  Future<void> _initDeepLinks() async {
    _linkSubscription = AuthService.instance.uriLinkStream.listen(
      _handleIncomingUri,
      onError: (Object err) {
        if (!mounted || err is MissingPluginException) return;
        setState(() {
          _authError = 'Deep link error: $err';
          _screen = _AppScreen.connect;
        });
      },
    );

    try {
      final initialUri = await AuthService.instance.getInitialAuthLink();
      if (initialUri != null && mounted) {
        _handleIncomingUri(initialUri);
      }
    } on MissingPluginException {
      // Ignore when running inside headless widget tests without platform channels.
    } catch (err) {
      if (!mounted) return;
      setState(() {
        _authError = 'Initial deep link error: $err';
        _screen = _AppScreen.connect;
      });
    }
  }

  void _handleIncomingUri(Uri uri) {
    final result = AuthService.instance.parseAuthDeepLink(uri);
    if (result == null || !mounted) return;

    final err = result.error;
    if (err != null) {
      setState(() {
        _authError = err;
        _accessToken = null;
        _screen = _AppScreen.connect;
      });
      return;
    }

    final token = result.accessToken;
    if (token != null) {
      if (_screen == _AppScreen.processing &&
          !_demoMode &&
          _accessToken == token) {
        return;
      }
      setState(() {
        _authError = null;
        _accessToken = token;
        _demoMode = false;
        _screen = _AppScreen.processing;
      });
    }
  }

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
                authError: _authError,
                onClearAuthError: () => setState(() => _authError = null),
                onAuthError: (msg) => setState(() => _authError = msg),
                onChangeApiUrl: (next) => setState(() => _apiUrl = next),
                onStartDemoMode: () {
                  setState(() {
                    _authError = null;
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
                onDisconnect: () {
                  setState(() {
                    _authError = null;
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
