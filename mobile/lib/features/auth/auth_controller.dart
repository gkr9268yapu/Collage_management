import '../../core/push.dart';

import 'dart:async';

import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/api_client.dart';
import '../../core/session_store.dart';
import '../../data/auth_repository.dart';
import '../../data/login_models.dart';
import '../../data/models.dart';

// ---------- what the app knows about the login ----------
sealed class AuthState {
  const AuthState();
}

/// Reading the saved session at app start.
class AuthLoading extends AuthState {
  const AuthLoading();
}

class LoggedOut extends AuthState {
  const LoggedOut([this.message]);

  /// Shown on the login screen, e.g. "Your session ended".
  final String? message;
}

class LoggedIn extends AuthState {
  const LoggedIn(this.session, {this.offline = false});

  final Session session;

  /// true = we could not reach the server; showing the profile saved on the phone.
  final bool offline;

  AppUser get user => session.user;
}

/// The password was right, but this phone is new: the page for the code (Stage 11d).
class NeedsCode extends AuthState {
  const NeedsCode(this.step);
  final CodeStep step;
}

/// The first login with a code is done. The backup codes are shown once, before anything else.
class SaveCodes extends AuthState {
  const SaveCodes(this.session, this.codes);
  final Session session;
  final List<String> codes;
}

// ---------- the parts it is built from (tests replace them) ----------
final sessionStoreProvider = Provider<SessionStore>((ref) => SecureSessionStore());

/// Lets tests answer HTTP requests without a real server.
final httpAdapterProvider = Provider<HttpClientAdapter?>((ref) => null);

/// Current time in UTC. Tests can fake it to check session expiry.
final clockProvider = Provider<DateTime Function()>(
  (ref) =>
      () => DateTime.now().toUtc(),
);

final apiClientProvider = Provider<ApiClient>((ref) {
  return ApiClient(
    store: ref.read(sessionStoreProvider),
    adapter: ref.read(httpAdapterProvider),
    onSessionEnded: () => ref.read(authControllerProvider.notifier).sessionEnded(),
  );
});

final authRepositoryProvider = Provider<AuthRepository>((ref) => AuthRepository(ref.read(apiClientProvider)));

/// Did the person show who they are since the app was opened: with their password, or with the lock of the
/// phone? Only the office people are asked (see LockGate).
class Proved extends Notifier<bool> {
  @override
  bool build() => false;
  void set(bool value) => state = value;
}

final provedProvider = NotifierProvider<Proved, bool>(Proved.new);

/// true = the app shows the lock and nothing else.
final lockedProvider = Provider<bool>((ref) {
  final auth = ref.watch(authControllerProvider);
  return auth is LoggedIn && auth.user.seesChanges && !ref.watch(provedProvider);
});

const sessionEndedMessage = 'Your session has ended. Please log in again.';

/// Login, logout, password change, and opening the app with a saved session.
class AuthController extends Notifier<AuthState> {
  SessionStore get _store => ref.read(sessionStoreProvider);
  AuthRepository get _repo => ref.read(authRepositoryProvider);

  @override
  AuthState build() {
    Future.microtask(restore);
    return const AuthLoading();
  }

  /// App start: use the saved session if it has not passed its 30-day end.
  /// This works without internet ("verifies the login offline").
  Future<void> restore() async {
    final saved = await _store.read();
    if (!ref.mounted) return; // the app was closed meanwhile
    if (saved == null) {
      state = const LoggedOut();
      return;
    }
    if (saved.isExpired(ref.read(clockProvider)())) {
      await _store.clear();
      if (!ref.mounted) return;
      state = const LoggedOut(sessionEndedMessage);
      return;
    }
    state = LoggedIn(saved);
    unawaited(syncProfile());
  }

  /// When online: get the latest profile (and refresh the token if needed).
  /// If the admin deactivated the account, the refresh fails and the user is logged out.
  Future<void> syncProfile() async {
    try {
      final me = await _repo.fetchMe();
      final current = await _store.read(); // tokens may have been refreshed meanwhile
      if (!ref.mounted || current == null || state is! LoggedIn) return;
      final updated = current.withUser(me);
      await _store.write(updated);
      if (ref.mounted) state = LoggedIn(updated);
    } on ApiException catch (e) {
      if (!ref.mounted) return;
      final current = state;
      if (e.isNetworkError && current is LoggedIn) state = LoggedIn(current.session, offline: true);
      // a 401 is handled by ApiClient -> sessionEnded()
    }
  }

  /// Returns an error message to show, or null when login worked.
  Future<String?> login(String loginId, String password) async {
    try {
      final result = await _repo.login(loginId.trim(), password, deviceKey: await _store.readDeviceKey());
      await _store.writeDeviceKey(result.deviceKey);
      switch (result) {
        case LoginNeedsCode(:final step):
          if (ref.mounted) state = NeedsCode(step);
        case LoginDone():
          await _enter(result);
      }
      return null;
    } on ApiException catch (e) {
      return e.message;
    }
  }

  Future<void> _enter(LoginDone done) async {
    await _store.write(done.session);
    if (!ref.mounted) return;
    ref.read(provedProvider.notifier).set(true); // the password was typed just now
    final codes = done.backupCodes;
    state = codes == null ? LoggedIn(done.session) : SaveCodes(done.session, codes);
  }

  // ---------- the code on a new phone ----------
  Future<String?> _withStep(Future<void> Function(CodeStep step) work) async {
    final current = state;
    if (current is! NeedsCode) return null;
    try {
      await work(current.step);
      return null;
    } on ApiException catch (e) {
      if (e.statusCode == 410 && ref.mounted) {
        await leaveCode(e.message); // it took too long, or too many wrong codes: the password again
        return null;
      }
      return e.message;
    }
  }

  Future<String?> setCodeEmail(String email) => _withStep((step) async {
    final next = await _repo.setCodeEmail(step.ticket, email);
    if (ref.mounted) state = NeedsCode(next);
  });

  Future<String?> resendCode() => _withStep((step) async {
    final next = await _repo.resendCode(step.ticket);
    if (ref.mounted) state = NeedsCode(next);
  });

  Future<String?> finishLogin(String code) => _withStep((step) async {
    final done = await _repo.finishLogin(step.ticket, code, await _store.readDeviceKey() ?? '');
    await _store.writeDeviceKey(done.deviceKey);
    await _enter(done);
  });

  /// Back to the login page. A login that was still saved (the password was typed on the lock) ends too.
  Future<void> leaveCode([String? message]) async {
    await logout();
    if (ref.mounted && message != null) state = LoggedOut(message);
  }

  void codesSaved() {
    if (state case SaveCodes(:final session)) state = LoggedIn(session);
  }

  /// The lock of a phone without a screen lock: the password again. It is a normal login, so the server counts
  /// wrong passwords as always.
  Future<String?> provePassword(String password) async {
    final current = state;
    return current is LoggedIn ? login(current.user.loginId, password) : null;
  }

  /// Returns an error message to show, or null when the password was changed.
  Future<String?> changePassword(String current, String newPassword) async {
    try {
      final tokens = await _repo.changePassword(current, newPassword);
      final saved = await _store.read();
      if (saved == null) return sessionEndedMessage;
      final updated = saved.withTokens(tokens);
      await _store.write(updated);
      if (ref.mounted) state = LoggedIn(updated);
      return null;
    } on ApiException catch (e) {
      return e.message;
    }
  }

  /// After I changed my phone, email or photo: remember the new profile (also for the next start).
  Future<void> updateUser(AppUser user) async {
    final saved = await _store.read();
    if (saved == null) return;
    final updated = saved.withUser(user);
    await _store.write(updated);
    if (ref.mounted) state = LoggedIn(updated);
  }

  /// Ends the session on the server (if reachable) and always on the phone.
  Future<void> logout() async {
    final saved = await _store.read();
    if (saved != null) {
      try {
        await _repo.logout(saved.refreshToken, deviceToken: ref.read(deviceTokenProvider).value);
      } on ApiException {
        // offline: the phone forgets the session anyway
      }
    }
    await _store.clear();
    if (!ref.mounted) return;
    state = const LoggedOut();
    ref.read(provedProvider.notifier).set(false);
  }

  /// Called when the server refuses our refresh token (expired, revoked, deactivated).
  void sessionEnded() {
    unawaited(_store.clear());
    state = const LoggedOut(sessionEndedMessage);
    ref.read(provedProvider.notifier).set(false);
  }
}

final authControllerProvider = NotifierProvider<AuthController, AuthState>(AuthController.new);
