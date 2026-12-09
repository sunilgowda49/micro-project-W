import 'package:google_sign_in/google_sign_in.dart';
import '../config.dart';

class AuthCancelledException implements Exception {
  const AuthCancelledException();
}

class AuthConfigurationException implements Exception {
  const AuthConfigurationException(this.message);
  final String message;

  @override
  String toString() => message;
}

class AuthService {
  AuthService._();

  static final AuthService instance = AuthService._();
  bool _initialized = false;

  Future<void> _ensureInitialized() async {
    if (_initialized) return;
    final serverClientId = googleServerClientId.trim();
    if (serverClientId.isEmpty) {
      throw const AuthConfigurationException(
        'Missing Web OAuth Client ID (GOOGLE_SERVER_CLIENT_ID).',
      );
    }
    await GoogleSignIn.instance.initialize(serverClientId: serverClientId);
    _initialized = true;
  }

  Future<String> connectGmailReadOnly() async {
    const scopes = <String>[gmailReadOnlyScope];

    try {
      await _ensureInitialized();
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
      final detail = exc.description?.trim();
      final base = (detail != null && detail.isNotEmpty)
          ? detail
          : 'Google sign-in failed (${exc.code.name}).';
      if (exc.code == GoogleSignInExceptionCode.clientConfigurationError) {
        throw AuthConfigurationException(
          '$base\nRegister Android package com.agentic.inboxorganizer + APK SHA-1 in Google Cloud Console.',
        );
      }
      throw AuthConfigurationException(base);
    }
  }

  Future<void> disconnect() async {
    try {
      await _ensureInitialized();
      await GoogleSignIn.instance.disconnect();
    } catch (_) {}
  }
}
