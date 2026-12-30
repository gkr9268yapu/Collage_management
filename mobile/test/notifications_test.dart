/// Stage 10b: the bell (red number, list, read, mark all) and the notification switches.
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/app.dart';
import 'package:mit_college/core/push.dart';
import 'package:mit_college/core/router.dart';
import 'package:mit_college/data/models.dart';
import 'package:mit_college/data/notification_models.dart';
import 'package:mit_college/features/notifications/notification_providers.dart';
import 'package:mit_college/features/rich_text/rich_fonts.dart';
import 'package:mit_college/features/rich_text/rich_model.dart' show fonts;

import 'support.dart';

Future<void> tap(WidgetTester tester, String key) async {
  await tester.tap(find.byKey(Key(key)));
  await tester.pumpAndSettle();
}

String ago(Duration d) => DateTime.now().toUtc().subtract(d).toIso8601String();

Map<String, dynamic> note(int id, String title, {bool read = false, String kind = 'work', Map<String, String>? data}) =>
    {
      'id': id,
      'kind': kind,
      'title': title,
      'body': 'IT101 · N',
      'data': data ?? {'type': 'assignment', 'offering_id': '21', 'assignment_id': '9'},
      'created_at': ago(const Duration(hours: 2)),
      'read': read,
    };

FakeServer bellServer(Role role, List<Map<String, dynamic>> items, {int? unread, bool more = false}) {
  final count = unread ?? items.where((n) => n['read'] != true).length;
  return FakeServer()
    ..on('GET', '/me', (_) => (200, userJson(role)))
    ..on('GET', '/me/home', (_) => (200, <String, dynamic>{}))
    ..on('GET', '/me/notifications/unread', (_) => (200, {'unread': count}))
    ..on('GET', '/me/notifications', (_) => (200, {'items': items, 'unread': count, 'more': more}))
    ..on('POST', '/me/notifications/read-all', (_) => (204, null));
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  setUpAll(() => loadFonts(fonts)); // the answer page needs them; not in the middle of a test

  group('the bell', () {
    testWidgets('red number on the bell; the list shows unread ones first in bold with a dot', (tester) async {
      final server = bellServer(Role.student, [
        note(5, 'New assignment in IT101'),
        note(4, 'Grades published', kind: 'grades', read: true),
      ], unread: 1);
      await pumpApp(tester, saved: sessionFor(Role.student), server: server);
      expect(find.byKey(const Key('nav_bell_badge')), findsOneWidget);
      expect(find.text('1'), findsOneWidget);

      await tap(tester, 'nav_bell');
      expect(find.text('New assignment in IT101'), findsOneWidget);
      expect(find.textContaining('2 h ago'), findsNWidgets(2));
      expect(find.byKey(const Key('unread_dot_5')), findsOneWidget);
      expect(find.byKey(const Key('unread_dot_4')), findsNothing);
      final title = tester.widget<Text>(find.text('New assignment in IT101'));
      expect(title.style?.fontWeight, FontWeight.w700);
    });

    testWidgets('tapping one opens its screen; its dot goes away', (tester) async {
      final server = bellServer(Role.student, [note(5, 'New assignment in IT101'), note(4, 'Another')]);
      await pumpApp(tester, saved: sessionFor(Role.student), server: server);
      await tap(tester, 'nav_bell');
      await tap(tester, 'notification_5');
      expect(server.calls('GET', '/assignments/9'), isNotEmpty); // the assignment page opened
      await tester.pageBack();
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('unread_dot_5')), findsNothing);
      expect(find.byKey(const Key('unread_dot_4')), findsOneWidget);
    });

    testWidgets('opening the bell takes the number away; a new one shows while it is open', (tester) async {
      final items = [
        note(3, 'IT101 · N', kind: 'messages', data: {'type': 'chat', 'offering_id': '21'}),
      ];
      final server = bellServer(Role.teacher, items);
      int unread() => items.where((n) => n['read'] != true).length;
      server
        ..on('GET', '/me/notifications/unread', (_) => (200, {'unread': unread()}))
        ..on(
          'GET',
          '/me/notifications',
          (_) => (
            200,
            {
              'items': [
                for (final n in items) {...n},
              ],
              'unread': unread(),
              'more': false,
            },
          ),
        )
        ..on('POST', '/me/notifications/read-all', (_) {
          for (final n in items) {
            n['read'] = true;
          }
          return (204, null);
        });
      await pumpApp(tester, saved: sessionFor(Role.teacher), server: server);
      final badge = find.byKey(const Key('nav_bell_badge'));
      expect(badge, findsOneWidget);
      await tester.tap(find.byKey(const Key('nav_bell')));
      await tester.pumpAndSettle();
      expect(badge, findsNothing);
      expect(find.byKey(const Key('unread_dot_3')), findsOneWidget); // still shown as new on this visit
      expect(server.calls('POST', '/me/notifications/read-all'), hasLength(1));

      items.insert(0, note(5, 'Asha Rai submitted DQ 1.1', kind: 'submitted'));
      final screen = tester.element(find.byKey(const Key('notification_list')));
      ProviderScope.containerOf(screen).invalidate(unreadCountProvider); // what an arriving push does
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('unread_dot_5')), findsOneWidget);
      expect(find.byKey(const Key('unread_dot_3')), findsOneWidget);
      expect(server.calls('POST', '/me/notifications/read-all'), hasLength(2));

      await tester.pageBack();
      await tester.pumpAndSettle();
      expect(badge, findsNothing); // on Home too
      await tap(tester, 'nav_bell');
      expect(find.byKey(const Key('unread_dot_5')), findsNothing); // the next visit: not new any more
    });

    testWidgets('nothing yet', (tester) async {
      await pumpApp(tester, saved: sessionFor(Role.student), server: bellServer(Role.student, []));
      expect(find.byKey(const Key('nav_bell_badge')), findsNothing);
      await tap(tester, 'nav_bell');
      expect(find.byKey(const Key('no_notifications')), findsOneWidget);
      final hint = find.byKey(const Key('no_notifications_hint')); // centred, with space at both sides
      expect(tester.widget<Text>(hint).textAlign, TextAlign.center);
      expect(tester.getTopLeft(hint).dx, greaterThanOrEqualTo(40));
    });

    testWidgets('older ones load on "Show older"', (tester) async {
      final server = bellServer(Role.student, [note(5, 'Newest')], more: true);
      await pumpApp(tester, saved: sessionFor(Role.student), server: server);
      await tap(tester, 'nav_bell');
      await tap(tester, 'load_more');
      expect(server.calls('GET', '/me/notifications').last.queryParameters['before_id'], 5);
    });
  });

  group('the bottom bar', () {
    testWidgets('the bell stays in the same place when a number shows', (tester) async {
      await pumpApp(tester, saved: sessionFor(Role.student), server: bellServer(Role.student, []));
      final without = tester.getCenter(find.byKey(const Key('nav_bell_icon')));
      await tester.pumpWidget(const SizedBox()); // a fresh app with 3 unread
      await pumpApp(tester, saved: sessionFor(Role.student), server: bellServer(Role.student, [], unread: 3));
      expect(find.byKey(const Key('nav_bell_badge')), findsOneWidget);
      expect(tester.getCenter(find.byKey(const Key('nav_bell_icon'))), without);
      expect(tester.getCenter(find.byKey(const Key('nav_search_icon'))).dy, without.dy);
    });

    testWidgets('stays under the inside pages, and does not move while a page opens', (tester) async {
      tester.view.padding = const FakeViewPadding(top: 90, bottom: 60); // a phone with its own bottom edge
      addTearDown(tester.view.reset);
      await pumpApp(tester, saved: sessionFor(Role.student), server: bellServer(Role.student, []));
      final icon = find.byKey(const Key('nav_search_icon'));
      final place = tester.getCenter(icon);
      await tester.tap(find.byKey(const Key('tile_course')));
      await tester.pump();
      for (var i = 0; i < 8; i++) {
        await tester.pump(const Duration(milliseconds: 50));
        expect((tester.getCenter(icon.last) - place).distance, lessThan(0.5));
      }
      await tester.pumpAndSettle();
      expect(find.byType(AppBar), findsOneWidget);
      expect((tester.getCenter(icon) - place).distance, lessThan(0.5));
      final page = tester.getRect(find.byType(Scaffold));
      expect(page.bottom, lessThanOrEqualTo(tester.getRect(find.byKey(const Key('nav_home'))).top));

      await tap(tester, 'nav_bell');
      await tester.pageBack(); // back to the page where the bell was tapped
      await tester.pumpAndSettle();
      expect(find.text('Course'), findsWidgets);
      expect(find.byKey(const Key('tile_grid')), findsNothing);

      tester.view.viewInsets = const FakeViewPadding(bottom: 900); // the keyboard opens
      await tester.pumpAndSettle();
      expect(icon, findsNothing);
      tester.view.viewInsets = FakeViewPadding.zero;
      await tester.pumpAndSettle();
      await tap(tester, 'nav_home');
      expect(find.byKey(const Key('tile_grid')), findsOneWidget);
      expect(tester.takeException(), isNull);
    });

    testWidgets('is not on pages for writing', (tester) async {
      await pumpApp(tester, saved: sessionFor(Role.student), server: bellServer(Role.student, []));
      final router = GoRouter.of(tester.element(find.byKey(const Key('tile_grid'))));
      for (final (path, bar) in [
        ('/assignments/1', findsOneWidget),
        ('/assignments/1/discussion', findsOneWidget),
        ('/assignments/1/hand-in', findsNothing),
        ('/announcements/chat/1', findsNothing),
        ('/profile/edit', findsNothing),
        ('/grades', findsOneWidget),
      ]) {
        router.go(path);
        await tester.pumpAndSettle();
        expect(find.byKey(const Key('nav_home')), bar, reason: path);
      }
    });

    testWidgets('stays on Search and the bell; Back from either returns Home; Profile has none', (tester) async {
      final server = bellServer(Role.student, [])
        ..on('GET', '/search', (r) => (200, {'query': '', 'hits': <dynamic>[]}));
      await pumpApp(tester, saved: sessionFor(Role.student), server: server);
      await tap(tester, 'nav_search');
      expect(find.byKey(const Key('search_field')), findsOneWidget);
      expect(find.byKey(const Key('nav_bell')), findsOneWidget); // the bar is here too
      await tap(tester, 'nav_bell');
      expect(find.byKey(const Key('no_notifications')), findsOneWidget);
      expect(find.byKey(const Key('nav_search')), findsOneWidget);
      await tap(tester, 'nav_search');
      await tap(tester, 'nav_bell');
      await tester.pageBack(); // one Back: straight Home, not through every screen visited
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('tile_grid')), findsOneWidget);

      await tap(tester, 'nav_bell');
      await tap(tester, 'nav_home');
      expect(find.byKey(const Key('tile_grid')), findsOneWidget);

      await tap(tester, 'nav_profile');
      expect(find.byKey(const Key('role_chip')), findsOneWidget);
      expect(find.byKey(const Key('nav_home')), findsNothing); // no bar on Profile
      await tester.pageBack();
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('tile_grid')), findsOneWidget);
    });
  });

  group('notification settings (☰ menu)', () {
    Future<FakeServer> open(WidgetTester tester, Role role) async {
      final server = bellServer(role, [])
        ..on('GET', '/me/notification-settings', (_) => (200, {'messages': true, 'work': true, 'grades': true}))
        ..on('PUT', '/me/notification-settings', (r) => (200, {'messages': false, 'work': true, 'grades': true}));
      await pumpApp(tester, saved: sessionFor(role), server: server);
      await tap(tester, 'menu_button');
      final menu = find.descendant(of: find.byKey(const Key('home_menu')), matching: find.byType(Scrollable)).first;
      await tester.scrollUntilVisible(find.byKey(const Key('menu_notification_settings')), 100, scrollable: menu);
      await tester.pumpAndSettle();
      await tap(tester, 'menu_notification_settings');
      return server;
    }

    testWidgets('student: three switches; turning one off saves it on the server', (tester) async {
      final server = await open(tester, Role.student);
      for (final k in ['messages', 'work', 'grades']) {
        expect(find.byKey(Key('switch_$k')), findsOneWidget, reason: k);
      }
      await tap(tester, 'switch_messages');
      expect(bodyOf(server.calls('PUT', '/me/notification-settings').single), {'messages': false});
      expect(tester.widget<SwitchListTile>(find.byKey(const Key('switch_messages'))).value, isFalse);
    });

    testWidgets('teacher: messages only, hand-ins are bell only', (tester) async {
      await open(tester, Role.teacher);
      expect(find.byKey(const Key('switch_messages')), findsOneWidget);
      expect(find.byKey(const Key('switch_work')), findsNothing);
      expect(find.byKey(const Key('info_submitted')), findsOneWidget);
    });

    testWidgets('admin: no pop-ups at all, so no switches', (tester) async {
      await open(tester, Role.admin);
      expect(find.byType(SwitchListTile), findsNothing);
      expect(find.byKey(const Key('info_admin')), findsOneWidget);
    });
  });

  testWidgets('a page opened directly takes its notifications off the bell', (tester) async {
    var unread = 2;
    final server = bellServer(Role.student, [])
      ..on('GET', '/me/notifications/unread', (_) => (200, {'unread': unread}))
      ..on('POST', '/me/notifications/opened', (_) {
        unread--;
        return (200, {'unread': unread});
      });
    await pumpApp(tester, saved: sessionFor(Role.student), server: server);
    expect(find.text('2'), findsOneWidget);
    final router = ProviderScope.containerOf(tester.element(find.byType(MitApp))).read(routerProvider);

    router.push('/assignments/9');
    await tester.pumpAndSettle();
    expect(bodyOf(server.calls('POST', '/me/notifications/opened').single), {
      'page': 'work',
      'ids': [9],
    });
    router.pop();
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('nav_bell_badge')), findsOneWidget);
    expect(find.text('1'), findsOneWidget);

    router.push('/resources/class/21');
    await tester.pumpAndSettle();
    router.pop();
    await tester.pumpAndSettle();
    expect(server.calls('POST', '/me/notifications/opened'), hasLength(2));
    expect(find.text('1'), findsNothing);
  });

  test('every notification leads to a page that takes it off the bell again (a chat does it itself)', () {
    const data = {'offering_id': '21', 'assignment_id': '9', 'request_id': '5', 'student_id': '3'};
    (String, int?)? page(String type, Role role) => pageForBell(routeForPush({...data, 'type': type}, role)!);
    for (final t in ['assignment', 'marked', 'given_back', 'submitted']) {
      expect(page(t, Role.student), ('work', 9), reason: t);
    }
    expect(page('grades', Role.student), ('grades', 21));
    expect(page('grades', Role.teacher), ('grades', 21));
    expect(page('resource', Role.student), ('resources', 21));
    expect(page('my_request', Role.student), ('requests', null));
    expect(page('request', Role.admin), ('requests', 5));
    expect(page('approval', Role.admin), ('approvals', 5));
    expect(page('break_ends', Role.admin), ('student', 3));
    expect(page('chat', Role.student), isNull);
    expect(pageForBell('/assignments'), isNull); // the list is not the work itself
    expect(pageForBell('/grades/class/21/parts'), isNull);
  });

  test('a hand-in opens the assignment for the teacher; marked work opens it for the student', () {
    expect(routeForPush({'type': 'submitted', 'assignment_id': '9'}, Role.teacher), '/assignments/9');
    expect(routeForPush({'type': 'marked', 'offering_id': '21', 'assignment_id': '9'}, Role.student), '/assignments/9');
  });

  test('ago text', () {
    final now = DateTime.utc(2027, 1, 20, 10);
    expect(agoText(now.subtract(const Duration(seconds: 20)), now), 'just now');
    expect(agoText(now.subtract(const Duration(minutes: 5)), now), '5 min ago');
    expect(agoText(now.subtract(const Duration(hours: 3)), now), '3 h ago');
    expect(agoText(now.subtract(const Duration(hours: 30)), now), 'yesterday');
    expect(agoText(now.subtract(const Duration(days: 4)), now), '4 days ago');
  });
}
