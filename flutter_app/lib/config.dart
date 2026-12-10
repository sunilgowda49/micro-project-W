/// Configurable backend API URL and OAuth scopes for Agentic Inbox-to-Task Organizer.
///
/// Replace the default URL below with your deployed Render.com URL (e.g.
/// `https://your-service.onrender.com`), or pass `--dart-define=API_BASE_URL=...`
/// at build time, or edit it directly inside the app's Backend Settings panel.
const String apiBaseUrl = String.fromEnvironment(
  'API_BASE_URL',
  defaultValue: 'https://agentic-inbox-backend.onrender.com',
);

const String gmailReadOnlyScope =
    'https://www.googleapis.com/auth/gmail.readonly';

const String authDeepLinkScheme = 'agenticinbox';
const String authDeepLinkHost = 'auth';

String normalizeBaseUrl(String raw) {
  final trimmed = raw.trim();
  if (trimmed.isEmpty) {
    return apiBaseUrl;
  }
  return trimmed.replaceAll(RegExp(r'/+$'), '');
}
