import 'package:app_links/app_links.dart';
import 'package:url_launcher/url_launcher.dart';
import '../config.dart';

class AuthResult {
  const AuthResult({this.accessToken, this.error});

  final String? accessToken;
  final String? error;
}

class AuthService {
  AuthService._();

  static final AuthService instance = AuthService._();
  final AppLinks _appLinks = AppLinks();

  Uri buildLoginUri(String apiUrl) {
    final base = normalizeBaseUrl(apiUrl);
    return Uri.parse('$base/auth/login');
  }

  Future<void> launchBackendOAuth(String apiUrl) async {
    final loginUri = buildLoginUri(apiUrl);
    final launched = await launchUrl(
      loginUri,
      mode: LaunchMode.externalApplication,
    );
    if (!launched) {
      throw Exception('Failed to open external browser for $loginUri');
    }
  }

  Future<Uri?> getInitialAuthLink() async {
    return _appLinks.getInitialLink();
  }

  Stream<Uri> get uriLinkStream => _appLinks.uriLinkStream;

  AuthResult? parseAuthDeepLink(Uri uri) {
    if (uri.scheme != authDeepLinkScheme || uri.host != authDeepLinkHost) {
      return null;
    }

    final error = uri.queryParameters['error']?.trim();
    if (error != null && error.isNotEmpty) {
      final desc = uri.queryParameters['error_description']?.trim();
      final fullError = (desc != null && desc.isNotEmpty)
          ? '$error: $desc'
          : error;
      return AuthResult(error: fullError);
    }

    final accessToken = uri.queryParameters['access_token']?.trim();
    if (accessToken != null && accessToken.isNotEmpty) {
      return AuthResult(accessToken: accessToken);
    }

    return AuthResult(
      error:
          'OAuth redirect did not contain an access_token or error. Received URI: $uri',
    );
  }
}
