import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/data/models.dart';
import 'package:mit_college/features/auth/auth_controller.dart';

import 'support.dart';

Future<void> enter(WidgetTester tester, String key, String text) => tester.enterText(find.byKey(Key(key)), text);

Future<void> tap(WidgetTester tester, String key) async {
  await tester.tap(find.byKey(Key(key)));
  await tester.pumpAndSettle();
}

void main() {
  group('login screen', () {
    testWidgets('empty fields show what is missing', (tester) async {
      await pumpApp(tester);
      await tap(tester, 'login_button');
      expect(find.text('Enter your ID'), findsOneWidget);
      expect(find.text('Enter your password'), findsOneWidget);
    });

    testWidgets('there is no role choice on the login page', (tester) async {
      await pumpApp(tester);
      expect(find.text('Student'), findsNothing);
      expect(find.text('Teacher'), findsNothing);
      expect(find.text('Admin'), findsNothing);
    });

    testWidgets('wrong password shows the server message', (tester) async {
      final server = FakeServer()..on('POST', '/auth/login', (_) => (401, {'detail': 'Wrong login ID or password'}));
      await pumpApp(tester, server: server);
      await enter(tester, 'login_id', '115472');
      await enter(tester, 'password', 'nope-nope');
      await tap(tester, 'login_button');
      expect(find.text('Wrong login ID or password'), findsOneWidget);
    });

    testWidgets('student logs in and sees 5 tiles in 3 columns and the Teachers row', (tester) async {
      final server = FakeServer()
        ..on('POST', '/auth/login', (_) => (200, loginJson(Role.student)))
        ..on('GET', '/me', (_) => (200, userJson(Role.student)));
      final app = await pumpApp(tester, server: server);
      await enter(tester, 'login_id', '115472');
      await enter(tester, 'password', 'student-pass');
      await tap(tester, 'login_button');
      expect(tileKeys(tester), [
        'attendances',
        'assignments',
        'grade',
        'course',
        'announcement',
        'teachers',
        'timetable',
      ]);
      expect(gridColumns(tester), 3);
      expect(find.text('MIT'), findsOneWidget); // no header logo in tests: the short name
      expect(find.text('AR'), findsOneWidget); // avatar initials
      expect(app.store.session, isNotNull);
    });

    testWidgets('a message is shown when the session ended', (tester) async {
      await pumpApp(
        tester,
        saved: sessionFor(Role.student, expiresAt: DateTime.utc(2027)),
        now: DateTime.utc(2028),
      );
      expect(find.text(sessionEndedMessage), findsOneWidget);
    });
  });

  group('home screen per role (same as docs/ui designs)', () {
    testWidgets(
      'admin: 6 tiles in 3 columns, and the rows Teachers, Scan, Timetable, Class control, New students, Requests, Reports, Change history, My times, My leave and My salary',
      (tester) async {
        await pumpApp(tester, saved: sessionFor(Role.admin));
        tester.view.physicalSize = const Size(1080, 3700); // tall enough for all rows: a list builds only what is seen
        await tester.pumpAndSettle();
        expect(tileKeys(tester), [
          'attendances',
          'assignments',
          'grade',
          'course',
          'announcement',
          'students',
          'teachers',
          'scan',
          'timetable',
          'control',
          'new_students',
          'requests',
          'reports',
          'changes',
          'my_times',
          'my_leave',
          'my_salary',
        ]);
        expect(gridColumns(tester), 3);
      },
    );

    testWidgets('teacher: 6 tiles in 3 columns (Scan is the last) and the row Timetable, no Teachers row', (
      tester,
    ) async {
      await pumpApp(tester, saved: sessionFor(Role.teacher));
      expect(tileKeys(tester), ['attendances', 'assignments', 'grade', 'course', 'announcement', 'scan', 'timetable']);
      expect(gridColumns(tester), 3);
    });

    testWidgets('the Announcement tile opens the class chats (every tile is built now)', (tester) async {
      await pumpApp(tester, saved: sessionFor(Role.teacher));
      await tap(tester, 'tile_announcement');
      expect(find.byKey(const Key('chat_home')), findsOneWidget);
      expect(find.textContaining('Coming in Stage'), findsNothing);
    });

    testWidgets('offline start shows the saved profile and a notice', (tester) async {
      final server = FakeServer()..offline = true;
      await pumpApp(tester, server: server, saved: sessionFor(Role.student));
      expect(find.byKey(const Key('offline_banner')), findsOneWidget);
      expect(tileKeys(tester), hasLength(7));
      expect(find.byKey(const Key('upcoming_card')), findsNothing); // needs the server
    });
  });

  group('theme', () {
    testWidgets('toggle switches light/dark and is remembered', (tester) async {
      final app = await pumpApp(tester, saved: sessionFor(Role.student));
      BuildContext ctx() => tester.element(find.byKey(const Key('tile_grid')));
      expect(Theme.of(ctx()).brightness, Brightness.light);
      await tap(tester, 'theme_toggle');
      expect(Theme.of(ctx()).brightness, Brightness.dark);
      expect(app.prefs.getString('theme_mode'), 'dark');
      await tap(tester, 'theme_toggle');
      expect(Theme.of(ctx()).brightness, Brightness.light);
    });

    testWidgets('app starts in the saved mode', (tester) async {
      await pumpApp(tester, saved: sessionFor(Role.student), prefs: {'theme_mode': 'dark'});
      expect(Theme.of(tester.element(find.byKey(const Key('tile_grid')))).brightness, Brightness.dark);
    });
  });

  group('profile', () {
    testWidgets('student sees their details', (tester) async {
      await pumpApp(tester, saved: sessionFor(Role.student));
      await tap(tester, 'avatar');
      expect(find.text('Asha Rai'), findsOneWidget);
      expect(find.text('Student'), findsOneWidget);
      expect(find.text('BIT – Bachelor of IT'), findsOneWidget);
      expect(find.text('Section'), findsOneWidget);
      expect(find.text('Designation'), findsNothing);
    });

    testWidgets('student reads all their details; a teacher has no such page', (tester) async {
      final server = FakeServer()
        ..on('GET', '/me', (_) => (200, userJson(Role.student)))
        ..on('GET', '/me/details', (_) => (200, detailsJson()));
      await pumpApp(tester, server: server, saved: sessionFor(Role.student));
      await tap(tester, 'avatar');
      await tester.ensureVisible(find.byKey(const Key('my_details')));
      await tap(tester, 'my_details');
      expect(find.text('Sun 1 May 2005'), findsOneWidget);
      expect(find.text('Emergency contact 1'), findsOneWidget);
      expect(find.text('–'), findsWidgets);
      expect(find.byType(TextField), findsNothing); // only to read
    });

    testWidgets('teacher sees their details', (tester) async {
      await pumpApp(tester, saved: sessionFor(Role.teacher));
      await tap(tester, 'avatar');
      expect(find.text('Teacher'), findsOneWidget);
      expect(find.text('Lecturer'), findsOneWidget);
      expect(find.byKey(const Key('my_details')), findsNothing);
      expect(find.text('Student number'), findsNothing);
    });

    testWidgets('logout asks first, then returns to login and tells the server', (tester) async {
      final server = FakeServer()..on('POST', '/auth/logout', (_) => (204, null));
      final app = await pumpApp(tester, server: server, saved: sessionFor(Role.student));
      await tap(tester, 'avatar');
      await tester.scrollUntilVisible(find.byKey(const Key('logout')), 100); // below Edit profile, Privacy
      await tester.pumpAndSettle();
      await tap(tester, 'logout');
      await tap(tester, 'confirm_logout');
      expect(find.byKey(const Key('login_button')), findsOneWidget);
      expect(app.store.session, isNull);
      expect(bodyOf(server.calls('POST', '/auth/logout').single)['refresh_token'], 'refresh-0');
    });

    testWidgets('change password from the profile', (tester) async {
      final server = FakeServer()..on('PUT', '/me/password', (_) => (200, tokensJson(access: 'access-5')));
      final app = await pumpApp(tester, server: server, saved: sessionFor(Role.student));
      await tap(tester, 'avatar');
      await tester.scrollUntilVisible(find.byKey(const Key('change_password')), 200);
      await tester.ensureVisible(find.byKey(const Key('change_password')));
      await tester.pumpAndSettle();
      await tap(tester, 'change_password');
      await enter(tester, 'current_password', 'old-password');
      await enter(tester, 'new_password', 'new-password-1');
      await enter(tester, 'repeat_password', 'new-password-1');
      await tap(tester, 'save_password');
      expect(find.text('Password changed'), findsOneWidget);
      expect(app.store.session!.accessToken, 'access-5');
    });
  });

  group('temporary password', () {
    testWidgets('must be changed before anything else', (tester) async {
      final server = FakeServer()
        ..on('POST', '/auth/login', (_) => (200, loginJson(Role.teacher, mustChange: true)))
        ..on('GET', '/me', (_) => (200, userJson(Role.teacher, mustChange: true)))
        ..on('PUT', '/me/password', (r) {
          expect(bodyOf(r), {'current_password': 'Temp-123456', 'new_password': 'my-own-pass'});
          return (200, tokensJson(access: 'access-7'));
        });
      await pumpApp(tester, server: server);
      await enter(tester, 'login_id', 'T001');
      await enter(tester, 'password', 'Temp-123456');
      await tap(tester, 'login_button');
      expect(find.byKey(const Key('forced_note')), findsOneWidget);
      expect(find.byKey(const Key('tile_grid')), findsNothing);

      // checks in the form
      await enter(tester, 'current_password', 'Temp-123456');
      await enter(tester, 'new_password', 'short');
      await enter(tester, 'repeat_password', 'other');
      await tap(tester, 'save_password');
      expect(find.text('At least 8 characters'), findsOneWidget);
      expect(find.text("Passwords don't match"), findsOneWidget);

      await enter(tester, 'new_password', 'my-own-pass');
      await enter(tester, 'repeat_password', 'my-own-pass');
      await tap(tester, 'save_password');
      expect(tileKeys(tester), hasLength(7)); // teacher home
    });
  });
}
