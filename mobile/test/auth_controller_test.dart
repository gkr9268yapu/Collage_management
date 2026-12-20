import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:mit_college/core/router.dart';
import 'package:mit_college/core/session_store.dart';
import 'package:mit_college/data/models.dart';
import 'package:mit_college/features/auth/auth_controller.dart';

import 'support.dart';

/// Builds the login logic with a fake server and an in-memory phone storage.
(ProviderContainer, MemorySessionStore, FakeServer) setup({Session? saved, DateTime? now}) {
  final store = MemorySessionStore(saved);
  final server = FakeServer();
  final container = ProviderContainer(
    overrides: [
      sessionStoreProvider.overrideWithValue(store),
      httpAdapterProvider.overrideWithValue(server),
      if (now != null) clockProvider.overrideWithValue(() => now),
    ],
  );
  addTearDown(container.dispose);
  return (container, store, server);
}

void main() {
  group('opening the app', () {
    test('nothing saved -> logged out', () async {
      final (c, _, _) = setup();
      expect(c.read(authControllerProvider), isA<AuthLoading>());
      await settle();
      expect(c.read(authControllerProvider), isA<LoggedOut>());
    });

    test('saved session older than 30 days -> logged out and forgotten', () async {
      final (c, store, _) = setup(
        saved: sessionFor(Role.student, expiresAt: DateTime.utc(2027, 1, 1)),
        now: DateTime.utc(2027, 1, 2),
      );
      c.read(authControllerProvider);
      await settle();
      final state = c.read(authControllerProvider);
      expect(state, isA<LoggedOut>());
      expect((state as LoggedOut).message, sessionEndedMessage);
      expect(store.session, isNull);
    });

    test('valid saved session works WITHOUT internet', () async {
      final (c, _, server) = setup(saved: sessionFor(Role.teacher));
      server.offline = true;
      c.read(authControllerProvider);
      await settle();
      final state = c.read(authControllerProvider);
      expect(state, isA<LoggedIn>());
      expect((state as LoggedIn).offline, isTrue);
      expect(state.user.fullName, 'Sita Sharma');
    });

    test('when online, the profile is refreshed from the server', () async {
      final (c, store, server) = setup(saved: sessionFor(Role.student));
      server.on('GET', '/me', (_) => (200, userJson(Role.student, name: 'Asha K. Rai')));
      c.read(authControllerProvider);
      await settle();
      final state = c.read(authControllerProvider) as LoggedIn;
      expect(state.offline, isFalse);
      expect(state.user.fullName, 'Asha K. Rai');
      expect(store.session!.user.fullName, 'Asha K. Rai');
      expect(server.calls('GET', '/me').single.headers['Authorization'], 'Bearer access-0');
    });

    test('expired access token is refreshed and the request retried', () async {
      final (c, store, server) = setup(saved: sessionFor(Role.student));
      server.on(
        'GET',
        '/me',
        (r) => r.headers['Authorization'] == 'Bearer access-2'
            ? (200, userJson(Role.student))
            : (401, {'detail': 'Not logged in or session expired'}),
      );
      server.on('POST', '/auth/refresh', (r) {
        expect(bodyOf(r)['refresh_token'], 'refresh-0');
        return (200, tokensJson(access: 'access-2', refresh: 'refresh-2'));
      });
      c.read(authControllerProvider);
      await settle();
      expect(c.read(authControllerProvider), isA<LoggedIn>());
      expect(store.session!.accessToken, 'access-2');
      expect(store.session!.refreshToken, 'refresh-2');
      expect(server.calls('GET', '/me'), hasLength(2));
    });

    test('refresh refused (e.g. account deactivated) -> logged out', () async {
      final (c, store, server) = setup(saved: sessionFor(Role.student));
      server.on('GET', '/me', (_) => (401, {'detail': 'Not logged in or session expired'}));
      server.on('POST', '/auth/refresh', (_) => (401, {'detail': 'Session expired, please log in again'}));
      c.read(authControllerProvider);
      await settle();
      final state = c.read(authControllerProvider);
      expect(state, isA<LoggedOut>());
      expect((state as LoggedOut).message, sessionEndedMessage);
      expect(store.session, isNull);
    });
  });

  group('login', () {
    test('success saves the session; role comes from the server', () async {
      final (c, store, server) = setup();
      server.on('POST', '/auth/login', (r) {
        expect(bodyOf(r).containsKey('role'), isFalse); // the app never sends a role
        return (200, loginJson(Role.admin));
      });
      c.read(authControllerProvider);
      await settle();
      final error = await c.read(authControllerProvider.notifier).login(' admin ', 'secret-pass');
      expect(error, isNull);
      expect(bodyOf(server.calls('POST', '/auth/login').single)['login_id'], 'admin'); // trimmed
      expect((c.read(authControllerProvider) as LoggedIn).user.role, Role.admin);
      expect(store.session!.expiresAt, DateTime.utc(2099));
    });

    test('wrong password shows the server message', () async {
      final (c, store, server) = setup();
      server.on('POST', '/auth/login', (_) => (401, {'detail': 'Wrong login ID or password'}));
      c.read(authControllerProvider);
      await settle();
      expect(await c.read(authControllerProvider.notifier).login('x', 'y'), 'Wrong login ID or password');
      expect(c.read(authControllerProvider), isA<LoggedOut>());
      expect(store.session, isNull);
    });

    test('no internet gives a clear message', () async {
      final (c, _, server) = setup();
      server.offline = true;
      c.read(authControllerProvider);
      await settle();
      expect(await c.read(authControllerProvider.notifier).login('x', 'y'), contains("Can't reach the server"));
    });
  });

  test('password change stores the new tokens and clears the temporary flag', () async {
    final (c, store, server) = setup(saved: sessionFor(Role.student, mustChange: true));
    server.on('GET', '/me', (_) => (200, userJson(Role.student, mustChange: true)));
    server.on('PUT', '/me/password', (_) => (200, tokensJson(access: 'access-9', refresh: 'refresh-9')));
    c.read(authControllerProvider); // start the app logic, then let it finish opening
    await settle();
    expect(await c.read(authControllerProvider.notifier).changePassword('temp-pass', 'my-new-pass'), isNull);
    final state = c.read(authControllerProvider) as LoggedIn;
    expect(state.user.mustChangePassword, isFalse);
    expect(store.session!.accessToken, 'access-9');
  });

  test('logout works even when offline', () async {
    final (c, store, server) = setup(saved: sessionFor(Role.student));
    server.offline = true;
    c.read(authControllerProvider);
    await settle();
    await c.read(authControllerProvider.notifier).logout();
    expect(c.read(authControllerProvider), isA<LoggedOut>());
    expect(store.session, isNull);
  });

  group('which screen is allowed', () {
    final student = LoggedIn(sessionFor(Role.student));
    final temp = LoggedIn(sessionFor(Role.student, mustChange: true));
    test('loading -> splash', () => expect(redirectFor(const AuthLoading(), '/'), '/splash'));
    test('logged out -> login only', () {
      expect(redirectFor(const LoggedOut(), '/'), '/login');
      expect(redirectFor(const LoggedOut(), '/profile'), '/login');
      expect(redirectFor(const LoggedOut(), '/login'), isNull);
    });
    test('temporary password -> set password only', () {
      expect(redirectFor(temp, '/'), '/set-password');
      expect(redirectFor(temp, '/feature/grade'), '/set-password');
      expect(redirectFor(temp, '/set-password'), isNull);
    });
    test('logged in -> no login screens', () {
      expect(redirectFor(student, '/login'), '/');
      expect(redirectFor(student, '/set-password'), '/');
      expect(redirectFor(student, '/profile'), isNull);
    });
  });
}
