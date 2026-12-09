import 'package:google_sign_in/google_sign_in.dart';
import '../config.dart';

class AuthCancelledException implements Exception {
  const AuthCancelledException();
}

class AuthService {
  AuthService._();

  static final AuthService instance = AuthService._();
  bool _initialized = false;

  Future<void> _ensureInitialized() async {
    if (_initialized) return;
    await GoogleSignIn.instance.initialize();
    _initialized = true;
  }

  Future<String> connectGmailReadOnly() async {
    await _ensureInitialized();
    const scopes = <String>[gmailReadOnlyScope];

    try {
      final GoogleSignInAccount user = await GoogleSignIn.instance.authenticate(
        scopeHint: scopes,
      );
      final GoogleSignInClientAuthorization? existing = await user
          .authorizationClient
          .authorizationForScopes(scopes);
      final GoogleSignInClientAuthorization auth =
          existing ?? await user.authorizationClient.authorizeScopes(scopes);
      return auth.accessToken;
    } on GoogleSignInException catch (exc) {
      if (exc.code == GoogleSignInExceptionCode.canceled) {
        throw const AuthCancelledException();
      }
      throw Exception(
        exc.description ?? 'Google sign-in failed (${exc.code.name}).',
      );
    }
  }

  Future<void> disconnect() async {
    try {
      await _ensureInitialized();
      await GoogleSignIn.instance.disconnect();
    } catch (_) {}
  }
}
