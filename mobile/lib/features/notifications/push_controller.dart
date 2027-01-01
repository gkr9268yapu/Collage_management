import 'dart:async';

import 'package:flutter/foundation.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/push.dart';
import '../../core/router.dart';
import '../../data/models.dart';
import '../announcements/notices_screens.dart' show noticesChatProvider;
import '../auth/auth_controller.dart';
import '../home/home_providers.dart' show homeCardProvider;
import '../requests/my_requests_screens.dart' show myRequestsProvider;
import 'in_app_banner.dart';
import 'notification_providers.dart';

/// Shows small messages from anywhere (a notification that arrives while the app is open).
final scaffoldMessengerKey = GlobalKey<ScaffoldMessengerState>();

/// Connects the phone's push service with the logged-in user:
/// - after login (online): asks for permission, sends this phone's token to the server
///   (again whenever Firebase changes the token);
/// - a tapped notification opens its screen (also when it started the app);
/// - a page opened directly takes its notifications off the bell;
/// - while the app is open, a notification slides down from the top for a few seconds (tap = open).
/// Logout sends the token with the logout, so the server stops notifying this phone.
class PushController extends Notifier<void> {
  PushPlatform get _platform => ref.read(pushPlatformProvider);
  bool _started = false;
  bool _available = false;
  String? _registered; // "user id:token" last sent, so one login registers the phone only once
  final _subscriptions = <StreamSubscription<Object?>>[];

  @override
  void build() {
    ref.onDispose(() {
      for (final s in _subscriptions) {
        s.cancel();
      }
    });
    // changing screen (or opening the bell) puts away a notification banner that is showing
    final delegate = ref.read(routerProvider).routerDelegate;
    void screenChanged() {
      InAppBanner.hide();
      _noteOpened(delegate.currentConfiguration.isEmpty ? '' : _currentScreen);
    }

    delegate.addListener(screenChanged);
    ref.onDispose(() {
      delegate.removeListener(screenChanged);
      InAppBanner.hide();
    });
    ref.listen(authControllerProvider, (_, next) {
      if (next is LoggedIn && !next.offline && !next.user.mustChangePassword) unawaited(_onLogin(next.user));
    }, fireImmediately: true);
  }

  Role? get _role => switch (ref.read(authControllerProvider)) {
    LoggedIn(:final user) => user.role,
    _ => null,
  };

  Future<void> _onLogin(AppUser user) async {
    if (!_started) {
      _started = true;
      _available = await _platform.start();
      _log(_available ? 'started' : 'not available in this build');
      if (!ref.mounted || !_available) return;
      _subscriptions
        ..add(_platform.tokenRefresh.listen(_send))
        ..add(_platform.opened.listen(_open))
        ..add(_platform.foreground.listen(_showInApp));
      final first = await _platform.initialOpen();
      if (first != null) _open(first);
    }
    if (!_available) return;
    final token = await _platform.token();
    _log(token == null ? 'no token from the phone (Google Play services?)' : 'got a token');
    if (token != null) await _send(token);
  }

  Future<void> _send(String token) async {
    if (!ref.mounted) return;
    ref.read(deviceTokenProvider).value = token;
    final auth = ref.read(authControllerProvider);
    if (auth is! LoggedIn) return;
    final key = '${auth.user.id}:$token';
    if (_registered == key) return; // opening the app reports "logged in" twice (saved, then refreshed)
    _registered = key;
    try {
      await ref.read(authRepositoryProvider).registerDevice(token);
      _log('phone registered with the server');
    } catch (_) {
      _log('could not register the phone now');
      _registered = null; // no internet right now: sent again at the next login / app start
    }
  }

  String _lastScreen = '';

  /// A page opened directly takes its notifications off the bell, the same as opening it from the bell.
  void _noteOpened(String screen) {
    if (screen == _lastScreen) return;
    _lastScreen = screen;
    final page = _role == null ? null : pageForBell(screen);
    if (page != null) unawaited(ref.read(pageOpenedProvider)(page.$1, page.$2 == null ? null : [page.$2!]));
  }

  /// The screen the user is on now, e.g. /announcements/chat/21.
  String get _currentScreen => ref.read(routerProvider).state.uri.path;

  /// Opens [route], unless the user is already on it (Back would otherwise show the same screen twice).
  void _go(String route) {
    if (_currentScreen != route) ref.read(routerProvider).push(route);
  }

  void _open(PushMessage m) {
    final role = _role;
    final route = role == null ? null : routeForPush(m.data, role);
    if (route != null) _go(route);
  }

  void _showInApp(PushMessage m) {
    ref.invalidate(unreadCountProvider); // the bell's red number
    if (m.data['type'] == 'my_request') ref.invalidate(myRequestsProvider);
    if (const {'notice', 'class_notice', 'question'}.contains(m.data['type'])) {
      ref.invalidate(homeCardProvider);
      ref.invalidate(noticesChatProvider);
    }
    final role = _role;
    final route = role == null ? null : routeForPush(m.data, role);
    // already looking at it (e.g. the chat the message is for): no pop-up, the screen updates itself
    if (route != null && route == _currentScreen) return;
    final overlay = ref.read(routerProvider).routerDelegate.navigatorKey.currentState?.overlay;
    if (overlay == null) return;
    InAppBanner.show(
      overlay,
      title: m.title,
      body: m.body,
      icon: _iconFor('${m.data['type']}'),
      onTap: route == null ? null : () => _go(route),
    );
  }

  static IconData _iconFor(String type) => switch (type) {
    'chat' => Icons.chat_rounded,
    'notice' || 'class_notice' => Icons.campaign_rounded,
    'question' || 'answer' => Icons.forum_rounded,
    'grades' || 'marked' => Icons.workspace_premium_rounded,
    'submitted' => Icons.assignment_turned_in_rounded,
    'resource' => Icons.folder_rounded,
    'request' || 'my_request' => Icons.mail_rounded,
    'class_change' => Icons.event_repeat_rounded,
    _ => Icons.description_rounded,
  };
}

/// Debug builds only; never prints the token.
void _log(String text) {
  if (kDebugMode) debugPrint('push: $text');
}

final pushControllerProvider = NotifierProvider<PushController, void>(PushController.new);
