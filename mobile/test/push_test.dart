import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/app.dart';
import 'package:mit_college/core/push.dart';
import 'package:mit_college/core/router.dart';
import 'package:mit_college/data/models.dart';
import 'package:mit_college/features/auth/auth_controller.dart';
import 'package:mit_college/features/notifications/in_app_banner.dart';

import 'support.dart';

/// Stands in for Firebase: the test decides the token, taps and incoming notifications.
class FakePush implements PushPlatform {
  FakePush({this.available = true, this.firstTap});
  final bool available;
  final PushMessage? firstTap;
  int starts = 0;
  final _refresh = StreamController<String>.broadcast();
  final _opened = StreamController<PushMessage>.broadcast();
  final _foreground = StreamController<PushMessage>.broadcast();

  void arrive(PushMessage m) => _foreground.add(m);

  @override
  Future<bool> start() async {
    starts++;
    return available;
  }

  @override
  Future<String?> token() async => 'phone-token-1';
  @override
  Stream<String> get tokenRefresh => _refresh.stream;
  @override
  Stream<PushMessage> get opened => _opened.stream;
  @override
  Future<PushMessage?> initialOpen() async => firstTap;
  @override
  Stream<PushMessage> get foreground => _foreground.stream;
}

const chatTap = PushMessage(
  title: 'IT101 · N',
  body: 'Mr. Sharma: Class moved to room 4',
  data: {'type': 'chat', 'offering_id': '21'},
);

FakeServer server(Role role) => FakeServer()
  ..on('GET', '/me', (_) => (200, userJson(role)))
  ..on('GET', '/me/due-soon', (_) => (200, <Object>[]))
  ..on('POST', '/me/devices', (_) => (204, null))
  ..on('POST', '/auth/logout', (_) => (204, null));

Future<FakeServer> open(WidgetTester tester, FakePush push, {Role role = Role.student, Session? saved}) async {
  final s = server(role);
  await pumpApp(
    tester,
    server: s,
    saved: saved ?? sessionFor(role),
    overrides: [pushPlatformProvider.overrideWithValue(push)],
  );
  return s;
}

void main() {
  testWidgets('after login the phone is registered for notifications', (tester) async {
    final push = FakePush();
    final s = await open(tester, push);
    expect(push.starts, 1);
    expect(s.calls('POST', '/me/devices').single.data, {'token': 'phone-token-1', 'platform': 'android'});

    push._refresh.add('phone-token-2'); // Firebase changed the token
    await tester.pumpAndSettle();
    expect(s.calls('POST', '/me/devices').last.data, {'token': 'phone-token-2', 'platform': 'android'});
  });

  testWidgets('logout tells the server to stop notifying this phone', (tester) async {
    final s = await open(tester, FakePush());
    final container = ProviderScope.containerOf(tester.element(find.byType(MitApp)));
    final done = container.read(authControllerProvider.notifier).logout();
    await tester.pumpAndSettle(); // lets the fake server answer
    await done;
    expect(s.calls('POST', '/auth/logout').single.data, {
      'refresh_token': 'refresh-0',
      'device_token': 'phone-token-1',
    });
  });

  testWidgets('a build without Firebase just has no notifications', (tester) async {
    final s = await open(tester, FakePush(available: false));
    expect(s.calls('POST', '/me/devices'), isEmpty);
    expect(find.byKey(const Key('tile_grid')), findsOneWidget);
  });

  testWidgets('tapping a notification opens its chat', (tester) async {
    final push = FakePush();
    final s = await open(tester, push);
    push._opened.add(chatTap);
    await tester.pumpAndSettle();
    expect(s.calls('GET', '/offerings/21/messages'), isNotEmpty); // the chat screen is loading
  });

  testWidgets('a notification that started the app opens its screen', (tester) async {
    final s = await open(tester, FakePush(firstTap: chatTap));
    expect(s.calls('GET', '/offerings/21/messages'), isNotEmpty);
  });

  Future<void> arrive(WidgetTester tester, FakePush push, PushMessage m) async {
    push._foreground.add(m);
    await tester.pump(); // the notification arrives
    await tester.pump(); // the banner is added
    await tester.pump(const Duration(milliseconds: 300)); // and slides down
  }

  testWidgets('while the app is open, a banner slides down; tapping it opens the chat', (tester) async {
    final push = FakePush();
    final s = await open(tester, push);
    await arrive(tester, push, chatTap);
    expect(find.byKey(const Key('push_banner')), findsOneWidget);
    expect(find.text('IT101 · N'), findsOneWidget);
    expect(find.text('Mr. Sharma: Class moved to room 4'), findsOneWidget);
    await tester.tap(find.byKey(const Key('push_banner')));
    await tester.pumpAndSettle();
    expect(s.calls('GET', '/offerings/21/messages'), isNotEmpty);
    expect(find.byKey(const Key('push_banner')), findsNothing);
  });

  testWidgets('the banner goes away by itself after a few seconds', (tester) async {
    final push = FakePush();
    await open(tester, push);
    await arrive(tester, push, chatTap);
    await tester.pump(InAppBanner.showFor);
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('push_banner')), findsNothing);
  });

  testWidgets('the banner goes away when changing screen, or swiped up', (tester) async {
    final push = FakePush();
    await open(tester, push);
    await arrive(tester, push, chatTap);
    await tester.tap(find.byKey(const Key('nav_bell')));
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('push_banner')), findsNothing);

    await arrive(tester, push, chatTap);
    await tester.fling(find.byKey(const Key('push_banner')), const Offset(0, -300), 1500);
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('push_banner')), findsNothing);
  });

  testWidgets('a new notification replaces the one showing', (tester) async {
    final push = FakePush();
    await open(tester, push);
    await arrive(tester, push, chatTap);
    await arrive(
      tester,
      push,
      const PushMessage(title: 'New DQ in IT101', body: 'DQ 1.2', data: {'type': 'assignment', 'assignment_id': '9'}),
    );
    expect(find.byKey(const Key('push_banner')), findsOneWidget);
    expect(find.text('New DQ in IT101'), findsOneWidget);
    expect(find.text('IT101 · N'), findsNothing);
    await tester.pump(InAppBanner.showFor);
    await tester.pumpAndSettle();
  });

  testWidgets('already in that chat: no pop-up, and no second copy of the chat', (tester) async {
    final push = FakePush();
    await open(tester, push);
    final router = ProviderScope.containerOf(tester.element(find.byType(MitApp))).read(routerProvider);
    push._opened.add(chatTap); // open the chat from a notification
    await tester.pumpAndSettle();
    expect(router.state.uri.path, '/announcements/chat/21');

    push._foreground.add(chatTap); // a new message for the same chat arrives
    for (var i = 0; i < 5; i++) {
      await tester.pump(const Duration(milliseconds: 200));
    }
    expect(find.byKey(const Key('push_banner')), findsNothing);

    push._opened.add(chatTap); // tapped again from the phone's notification list
    await tester.pumpAndSettle();
    router.pop(); // one Back is enough to leave the chat
    await tester.pumpAndSettle();
    expect(router.state.uri.path, '/');
  });

  test('which screen each notification opens', () {
    expect(routeForPush({'type': 'chat', 'offering_id': '21'}, Role.teacher), '/announcements/chat/21');
    expect(
      routeForPush({'type': 'assignment', 'offering_id': '21', 'assignment_id': '7'}, Role.student),
      '/assignments/7',
    );
    expect(routeForPush({'type': 'grades', 'offering_id': '21'}, Role.student), '/grades/my/21');
    expect(routeForPush({'type': 'grades', 'offering_id': '21'}, Role.admin), '/grades/class/21');
    expect(routeForPush({'type': 'resource', 'offering_id': '21'}, Role.student), '/resources/class/21');
    expect(routeForPush({'type': 'request', 'request_id': '12'}, Role.admin), '/office/requests/12');
    expect(routeForPush({'type': 'my_request', 'request_id': '12'}, Role.student), '/requests');
    expect(routeForPush({'type': 'approval', 'request_id': '12'}, Role.staff), '/office/approvals/12');
    expect(routeForPush({'type': 'break_ends', 'student_id': '3'}, Role.admin), '/students/3');
    expect(routeForPush({'type': 'something new'}, Role.student), isNull);
    expect(routeForPush({'type': 'chat'}, Role.student), isNull);
  });
}
