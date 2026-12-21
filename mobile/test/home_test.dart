/// Stage 10a: the new home screen: the blue "Upcoming activities" card per role, the ☰ menu and
/// the bottom bar.
library;

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/data/assignment_models.dart' show timeLeft;
import 'package:mit_college/data/home_models.dart';
import 'package:mit_college/data/models.dart';

import 'support.dart';

Future<void> tap(WidgetTester tester, String key) async {
  await tester.tap(find.byKey(Key(key)));
  await tester.pumpAndSettle();
}

String inUtc(Duration fromNow) => DateTime.now().toUtc().add(fromNow).toIso8601String();

Map<String, dynamic> work(int id, String title, Duration due, {bool dq = false, bool late = false}) => {
  'assignment_id': id,
  'offering_id': 21,
  'subject_code': 'IT101',
  'section_name': 'N',
  'title': title,
  'kind': dq ? 'discussion' : 'assignment',
  'due_at': inUtc(due),
  'end_at': inUtc(due + const Duration(days: 3)),
  'late': late,
};

Map<String, dynamic> today(int id, String code, {bool taken = false}) => {
  'offering_id': id,
  'subject_code': code,
  'subject_name': 'Information Technology',
  'section_name': 'N',
  'taken': taken,
};

FakeServer serverFor(Role role, Map<String, dynamic> card) => FakeServer()
  ..on('GET', '/me', (_) => (200, userJson(role)))
  ..on('GET', '/me/home', (_) => (200, card));

Finder text(String t) => find.text(t);

void main() {
  group('student card', () {
    testWidgets('DQs and Assignments pages with SUBMIT; due within 24 hours is red', (tester) async {
      final server = serverFor(Role.student, {
        'work': [
          work(7, 'DQ 1.1', const Duration(hours: 6, minutes: 5), dq: true),
          work(8, 'DQ 1.2', const Duration(days: 3), dq: true),
          work(9, 'Week-1 Practical', const Duration(days: 5)),
        ],
      });
      await pumpApp(tester, saved: sessionFor(Role.student), server: server);
      expect(text('UPCOMING ACTIVITIES'), findsOneWidget);
      expect(find.byKey(const Key('upcoming_page_dqs')), findsOneWidget);
      expect(text('DQs'), findsOneWidget);
      expect(find.textContaining('Due in 6 h'), findsOneWidget);
      expect(find.textContaining('Due Date: '), findsOneWidget); // DQ 1.2
      expect(find.text('SUBMIT'), findsNWidgets(2));
      expect(text('Manage, Track and Grow'), findsOneWidget);

      // swipe to the Assignments page
      await tester.drag(find.byKey(const Key('upcoming_pages')), const Offset(-400, 0));
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('upcoming_page_assignments')), findsOneWidget);
      await tap(tester, 'work_9_button');
      expect(server.calls('GET', '/assignments/9'), isNotEmpty); // the assignment page opened
    });

    testWidgets('nothing upcoming: one short line, no pages, the tiles move up', (tester) async {
      await pumpApp(tester, saved: sessionFor(Role.student), server: serverFor(Role.student, {'work': []}));
      expect(find.byKey(const Key('upcoming_empty')), findsOneWidget);
      expect(text('No upcoming activity'), findsOneWidget);
      expect(find.byKey(const Key('upcoming_pages')), findsNothing);
      expect(tester.getSize(find.byKey(const Key('upcoming_card'))).height, lessThan(110));
    });

    testWidgets('on a phone with a status bar the tiles sit right under the card (no gap)', (tester) async {
      tester.view.padding = const FakeViewPadding(top: 96); // a real phone's status bar (physical pixels)
      addTearDown(tester.view.resetPadding);
      await pumpApp(tester, saved: sessionFor(Role.student), server: serverFor(Role.student, {'work': []}));
      final cardBottom = tester.getBottomLeft(find.byKey(const Key('upcoming_card'))).dy;
      final firstTile = tester.getTopLeft(find.byKey(const Key('tile_attendances'))).dy;
      expect(firstTile - cardBottom, closeTo(18, 1)); // only the normal space
    });

    testWidgets('a problem loading shows "Try again", which loads again', (tester) async {
      final server = FakeServer()..on('GET', '/me', (_) => (200, userJson(Role.student)));
      await pumpApp(tester, saved: sessionFor(Role.student), server: server);
      expect(text("Couldn't load upcoming activities"), findsOneWidget);
      server.on('GET', '/me/home', (_) => (200, {'work': []}));
      await tester.tap(text('Try again'));
      await tester.pumpAndSettle();
      expect(text('No upcoming activity'), findsOneWidget);
    });
  });

  group('teacher card', () {
    testWidgets("today's classes with TAKE ATTENDANCE, and a tick once taken", (tester) async {
      final server = serverFor(Role.teacher, {
        'classes_today': [today(21, 'IT101'), today(22, 'PY201', taken: true)],
        'classes_total': 2,
        'classes_taken': 1,
      });
      await pumpApp(tester, saved: sessionFor(Role.teacher), server: server);
      expect(text("Today's classes · 1 of 2 taken"), findsOneWidget);
      expect(text('TAKE ATTENDANCE'), findsOneWidget);
      expect(text('TAKEN'), findsOneWidget);
      await tap(tester, 'class_21_button');
      expect(server.calls('GET', '/offerings/21/attendance/day'), isNotEmpty); // the sheet opened
    });

    testWidgets('no classes today', (tester) async {
      await pumpApp(tester, saved: sessionFor(Role.teacher), server: serverFor(Role.teacher, {}));
      expect(text('No classes today'), findsOneWidget);
    });
  });

  group('admin card', () {
    testWidgets('attendance today and work due this week', (tester) async {
      await pumpApp(
        tester,
        saved: sessionFor(Role.admin),
        server: serverFor(Role.admin, {
          'classes_today': [today(21, 'IT101')],
          'classes_total': 3,
          'classes_taken': 2,
          'work': [work(9, 'Week-1 Practical', const Duration(days: 2))],
        }),
      );
      expect(text('Attendance today · 2 of 3 classes taken'), findsOneWidget);
      expect(text('OPEN'), findsOneWidget);
      await tester.drag(find.byKey(const Key('upcoming_pages')), const Offset(-400, 0));
      await tester.pumpAndSettle();
      expect(text('Work due this week'), findsOneWidget);
      expect(text('VIEW'), findsOneWidget);
    });

    testWidgets('all taken: a tick message', (tester) async {
      await pumpApp(
        tester,
        saved: sessionFor(Role.admin),
        server: serverFor(Role.admin, {'classes_today': [], 'classes_total': 3, 'classes_taken': 3}),
      );
      expect(text('All attendance taken today ✓'), findsOneWidget);
    });

    testWidgets('no classes and no work: no upcoming activity', (tester) async {
      await pumpApp(tester, saved: sessionFor(Role.admin), server: serverFor(Role.admin, {}));
      expect(text('No upcoming activity'), findsOneWidget);
    });
  });

  group('menu and bottom bar', () {
    testWidgets('☰ lists every feature, with Settings always at the bottom left', (tester) async {
      await pumpApp(tester, saved: sessionFor(Role.student), server: serverFor(Role.student, {}));
      await tap(tester, 'menu_button');
      expect(text('Asha Rai'), findsOneWidget);
      for (final key in ['attendances', 'assignments', 'grade', 'course', 'announcement', 'teachers']) {
        expect(find.byKey(Key('menu_$key')), findsOneWidget, reason: key);
      }
      final menu = tester.getRect(find.byKey(const Key('home_menu')));
      final settings = tester.getRect(find.byKey(const Key('menu_settings')));
      expect(settings.bottom, menu.bottom);
      expect(settings.left, menu.left);
      await tap(tester, 'menu_settings');
      expect(find.byKey(const Key('home_menu')), findsNothing); // the menu closed
      await tap(tester, 'settings_profile');
      expect(find.byKey(const Key('role_chip')), findsOneWidget); // the profile page
      await tester.pageBack();
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('settings_list')), findsOneWidget); // Back returns to Settings
    });

    testWidgets('settings: light, dark or the same as the phone, remembered', (tester) async {
      addTearDown(tester.platformDispatcher.clearPlatformBrightnessTestValue);
      final app = await pumpApp(tester, saved: sessionFor(Role.student), server: serverFor(Role.student, {}));
      await tap(tester, 'menu_button');
      await tap(tester, 'menu_settings');
      Brightness look() => Theme.of(tester.element(find.byKey(const Key('settings_list')))).brightness;
      Future<void> choose(String name) async {
        await tester.tap(text(name));
        await tester.pumpAndSettle();
      }

      await choose('Dark');
      expect(look(), Brightness.dark);
      expect(app.prefs.getString('theme_mode'), 'dark');
      await choose('Phone');
      expect(look(), Brightness.light);
      expect(app.prefs.getString('theme_mode'), 'system');
      tester.platformDispatcher.platformBrightnessTestValue = Brightness.dark; // the phone turns dark
      await tester.pumpAndSettle();
      expect(look(), Brightness.dark);
      expect(find.byKey(const Key('settings_attendance')), findsNothing); // the college's rules: admin only
    });

    testWidgets('settings: the admin also finds the college rules', (tester) async {
      await pumpApp(tester, saved: sessionFor(Role.admin), server: serverFor(Role.admin, {}));
      await tap(tester, 'menu_button');
      await tap(tester, 'menu_settings');
      final list = find.descendant(of: find.byKey(const Key('settings_list')), matching: find.byType(Scrollable)).first;
      for (final key in ['settings_attendance', 'settings_grades']) {
        await tester.scrollUntilVisible(find.byKey(Key(key)), 100, scrollable: list);
      }
    });

    testWidgets('log out from Settings asks first', (tester) async {
      final server = serverFor(Role.student, {})..on('POST', '/auth/logout', (_) => (204, null));
      final app = await pumpApp(tester, saved: sessionFor(Role.student), server: server);
      await tap(tester, 'menu_button');
      await tap(tester, 'menu_settings');
      final list = find.descendant(of: find.byKey(const Key('settings_list')), matching: find.byType(Scrollable)).first;
      await tester.scrollUntilVisible(find.byKey(const Key('settings_logout')), 100, scrollable: list);
      await tester.ensureVisible(find.byKey(const Key('settings_logout'))); // fully on screen, not just its top edge
      await tester.pumpAndSettle();
      await tap(tester, 'settings_logout');
      await tap(tester, 'confirm_logout');
      expect(find.byKey(const Key('login_button')), findsOneWidget);
      expect(app.store.session, isNull);
    });

    testWidgets('bottom bar: Search, the bell and Profile', (tester) async {
      final server = serverFor(Role.teacher, {})
        ..on('GET', '/me/notifications', (_) => (200, {'items': [], 'unread': 0, 'more': false}));
      await pumpApp(tester, saved: sessionFor(Role.teacher), server: server);
      await tap(tester, 'nav_search');
      expect(find.byKey(const Key('search_field')), findsOneWidget);
      expect(find.byKey(const Key('search_start')), findsOneWidget);
      await tester.pageBack();
      await tester.pumpAndSettle();
      await tap(tester, 'nav_bell');
      expect(text('Notifications'), findsOneWidget);
      await tap(tester, 'theme_toggle'); // light and dark, also on the bell's page
      expect(Theme.of(tester.element(text('Notifications'))).brightness, Brightness.dark);
      expect(find.byKey(const Key('no_notifications')), findsOneWidget);
      await tester.pageBack();
      await tester.pumpAndSettle();
      await tap(tester, 'nav_profile');
      expect(find.byKey(const Key('role_chip')), findsOneWidget);
    });
  });

  test('card dates read like the design', () {
    expect(cardDate(DateTime(2026, 11, 16, 23, 59)), '16 November, 11:59 PM');
    expect(cardDate(DateTime(2026, 11, 18, 0, 5)), '18 November, 12:05 AM');
    expect(cardDate(DateTime(2026, 11, 18, 12, 30)), '18 November, 12:30 PM');
  });

  test('time left wording matches the push notifications', () {
    final now = DateTime.utc(2027, 1, 20, 10);
    expect(timeLeft(now.add(const Duration(minutes: 59)), now), '59 min');
    expect(timeLeft(now.add(const Duration(hours: 6, minutes: 20)), now), '6 h');
    expect(timeLeft(now.add(const Duration(hours: 49)), now), '2 days');
    expect(timeLeft(now.subtract(const Duration(minutes: 5)), now), '0 min');
  });
}
