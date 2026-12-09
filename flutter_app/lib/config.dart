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

/// Web Application OAuth Client ID (required on Android by `google_sign_in` v7+
/// as `serverClientId`). Pass `--dart-define=GOOGLE_SERVER_CLIENT_ID=...` at
/// build time to override without editing source code.
const String googleServerClientId = String.fromEnvironment(
  'GOOGLE_SERVER_CLIENT_ID',
  defaultValue:
      '284433541941-2779m4oga22uaoo2qclft7mm14ukuvu2.apps.googleusercontent.com',
);

String normalizeBaseUrl(String raw) {
  final trimmed = raw.trim();
  if (trimmed.isEmpty) {
    return apiBaseUrl;
  }
  return trimmed.replaceAll(RegExp(r'/+$'), '');
}
