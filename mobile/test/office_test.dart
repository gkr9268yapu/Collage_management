/// The office pages in the app (Stage 11b): who gets them, the lock of the phone, People and access, Change history.
library;

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/core/device_lock.dart';
import 'package:mit_college/core/router.dart';
import 'package:mit_college/data/models.dart';
import 'package:mit_college/features/auth/auth_controller.dart';
import 'package:mit_college/features/home/tiles.dart';

import 'support.dart';

Map<String, dynamic> person(Role role, {List<String> levels = const [], List<String> rights = const []}) => {
  ...userJson(role),
  'levels': levels,
  'rights': rights,
  'job_title': role == Role.staff ? 'Principal' : null,
};

Session saved(Role role, {List<String> levels = const [], List<String> rights = const []}) => Session(
  accessToken: 'access-0',
  refreshToken: 'refresh-0',
  expiresAt: farFuture,
  user: AppUser.fromJson(person(role, levels: levels, rights: rights)),
);

final founder = saved(Role.staff, levels: ['founder'], rights: ['decide_access']);

Map<String, dynamic> row(
  int id,
  String name, {
  String role = 'staff',
  String? job = 'Office',
  bool active = true,
  List<String> levels = const [],
  List<String> rights = const [],
  Map<String, dynamic>? head,
  String? noChange,
  String? noLogin,
}) => {
  'id': id,
  'login_id': 'E-$id',
  'full_name': name,
  'role': role,
  'job_title': job,
  'is_active': active,
  'must_change_password': false,
  'levels': levels,
  'rights': rights,
  'head': head,
  'why_not_change': noChange,
  'why_not_login': noLogin,
  'email_step': levels.any(const {'founder', 'management', 'admin', 'hr'}.contains),
};

const bit = {'id': 1, 'code': 'BIT', 'name': 'Bachelor of IT'};

Map<String, dynamic> accessJson(List<Map<String, dynamic>> people, {bool founder = true}) => {
  'people': people,
  'levels': [
    for (final e in levelNames.entries)
      {'key': e.key, 'name': e.value, 'why_not': founder || e.key == 'hr' ? null : 'Only the founder gives this level'},
  ],
  'programs': [bit],
  'answered_by': 'both',
  'can_choose_answers': founder,
};

Map<String, dynamic> change(
  int id,
  String title, {
  Object? revertedBy,
  String? reason,
  String actor = 'Gobinda Admin',
  String level = 'Admin',
}) => {
  'id': id,
  'made_at': '2026-12-26T05:30:00',
  'actor_name': actor,
  'level': level,
  'kind': 'programs',
  'title': title,
  'reason': reason,
  'reverted_by': revertedBy,
};

Map<String, dynamic> detail(
  Map<String, dynamic> c, {
  bool can = true,
  String? whyNot,
  List<String> warnings = const [],
  List<Object> also = const [],
}) => {
  'change': c,
  'reverts': null,
  'items': [
    {
      'what': 'Program',
      'label': 'BIT',
      'action': 'changed',
      'fields': [
        {'name': 'Name', 'old': 'Bachelor of IT', 'new': 'BSc IT'},
      ],
    },
  ],
  'items_total': 1,
  'can_revert': can,
  'why_not': whyNot,
  'warnings': warnings,
  'also': also,
};

FakeServer serverFor(Session s) => FakeServer()
  ..on('GET', '/me', (_) => (200, s.user.toJson()))
  ..on('GET', '/me/notifications/unread', (_) => (200, {'unread': 0}));

Future<void> tap(WidgetTester tester, Finder f) async {
  if (f.evaluate().isEmpty) {
    await tester.scrollUntilVisible(f, 200, scrollable: find.byType(Scrollable).last); // further down the list
  }
  await tester.ensureVisible(f);
  await tester.pump(); // the list has to move first
  await tester.tap(f);
  await tester.pumpAndSettle();
}

final lockScreen = find.byKey(const Key('lock_screen'));

Future<void> away(WidgetTester tester) async {
  for (final s in [AppLifecycleState.inactive, AppLifecycleState.hidden, AppLifecycleState.paused]) {
    tester.binding.handleAppLifecycleStateChanged(s);
  }
}

Future<void> back(WidgetTester tester) async {
  for (final s in [AppLifecycleState.hidden, AppLifecycleState.inactive, AppLifecycleState.resumed]) {
    tester.binding.handleAppLifecycleStateChanged(s);
  }
  await tester.pumpAndSettle();
}

void main() {
  group('who gets which page', () {
    test('the levels decide, not the position', () {
      expect(founder.user.givesAccess && founder.user.seesChanges, isTrue);
      expect(saved(Role.staff, levels: ['management'], rights: ['decide_access']).user.givesAccess, isTrue);
      final looks = saved(Role.staff, levels: ['management'], rights: ['see_salaries', 'see_employees']).user;
      expect(looks.givesAccess || looks.seesChanges, isFalse);
      final leave = saved(Role.staff, levels: ['management'], rights: ['decide_leave']).user; // Stage 16
      expect(leave.seesChanges && leave.answersLeave, isTrue);
      expect(leave.givesAccess || leave.answersRequests, isFalse);
      expect(saved(Role.staff, levels: ['hr'], rights: ['decide_leave']).user.answersLeave, isFalse);
      // a tick left over without the level counts for nothing
      expect(saved(Role.staff, levels: ['hr'], rights: ['decide_access']).user.givesAccess, isFalse);
      final admin = saved(Role.admin, levels: ['admin']).user;
      expect(admin.seesChanges, isTrue);
      expect(admin.givesAccess, isFalse);
      expect(saved(Role.teacher, levels: ['admin']).user.seesChanges, isTrue);
      expect(saved(Role.teacher, levels: ['head']).user.seesChanges, isFalse);
      expect(saved(Role.student).user.seesChanges, isFalse);
      final decides = saved(Role.staff, levels: ['management'], rights: ['decide_section']).user;
      expect(decides.answersRequests && decides.seesChanges, isTrue);
      expect(decides.givesAccess, isFalse);
      expect(founder.user.answersRequests, isTrue);
      expect(admin.answersRequests, isFalse);
      expect(saved(Role.staff, levels: ['hr'], rights: ['decide_section']).user.answersRequests, isFalse);
    });

    test('a login saved by an older app still opens', () {
      final old = founder.toJson();
      (old['user'] as Map)
        ..remove('levels')
        ..remove('rights')
        ..remove('job_title')
        ..['role'] = 'admin';
      final user = Session.fromJson(old).user;
      expect(user.levels, isEmpty);
      expect(user.seesChanges, isTrue); // an admin is an admin
      expect(user.roleName, 'Admin');
      expect(Session.fromJson(founder.toJson()).user.levels, ['founder']); // and the levels are remembered
    });

    test('nobody opens a page of somebody else', () {
      String? go(Session s, String to) => redirectFor(LoggedIn(s), to);
      final admin = saved(Role.admin, levels: ['admin']);
      for (final page in ['/office/access', '/office/access/5', '/office/changes', '/office/changes/3']) {
        expect(go(founder, page), isNull);
        expect(go(saved(Role.student), page), '/');
        expect(go(saved(Role.teacher, levels: ['head']), page), '/');
        expect(go(admin, page), page.contains('access') ? '/' : isNull);
      }
      for (final page in ['/office/requests', '/office/requests/3']) {
        expect(go(admin, page), isNull);
        expect(go(saved(Role.teacher, levels: ['admin']), page), isNull);
        for (final s in [founder, saved(Role.teacher), saved(Role.student)]) {
          expect(go(s, page), '/');
        }
      }
      for (final page in ['/office/approvals', '/office/approvals/3']) {
        expect(go(founder, page), isNull);
        expect(go(saved(Role.staff, levels: ['management'], rights: ['decide_section']), page), isNull);
        for (final s in [
          admin,
          saved(Role.staff, levels: ['management']),
          saved(Role.teacher),
          saved(Role.student),
        ]) {
          expect(go(s, page), '/');
        }
      }
      expect(go(saved(Role.student), '/requests/new/study_break'), isNull);
      expect(go(admin, '/requests/new/study_break'), '/');
      expect(go(saved(Role.student), '/requests/new'), isNull);
      for (final s in [founder, admin, saved(Role.teacher)]) {
        expect(go(s, '/requests'), '/');
      }
      for (final page in [
        '/admin/students',
        '/attendance',
        '/attendance/class/2',
        '/attendance/class/2/changes',
        '/grades/class/2',
        '/students/3',
        '/assignments/4',
        '/announcements',
        '/search',
        '/submissions/3',
      ]) {
        expect(go(founder, page), '/', reason: page);
      }
      for (final page in ['/', '/profile', '/profile/password', '/notifications']) {
        expect(go(founder, page), isNull);
      }
    });

    testWidgets('the founder: twelve rows, no classes card and no search', (tester) async {
      final server = serverFor(founder);
      await pumpApp(tester, saved: founder, server: server);
      tester.view.physicalSize = const Size(1080, 3600); // tall enough for all rows
      await tester.pumpAndSettle();
      expect(tileKeys(tester), [
        'notices',
        'timetable',
        'control',
        'approvals',
        'employees',
        'today',
        'missing',
        'leave',
        'salary',
        'reports',
        'access',
        'changes',
      ]);
      expect(find.byKey(const Key('upcoming_card')), findsNothing);
      expect(find.byKey(const Key('nav_search')), findsNothing);
      expect(server.calls('GET', '/home'), isEmpty);
      await tap(tester, find.byKey(const Key('menu_button')));
      expect(find.text('Founder · E-1001'), findsOneWidget);
      expect(find.byKey(const Key('menu_access')), findsOneWidget);
      expect(find.byKey(const Key('menu_notification_settings')), findsNothing);
    });

    testWidgets('a teacher who is also an admin keeps the teacher pages', (tester) async {
      final s = saved(Role.teacher, levels: ['admin']);
      await pumpApp(tester, saved: s, server: serverFor(s));
      expect(tileKeys(tester).sublist(5, 7), ['scan', 'timetable']);
      expect(tilesOf(s.user).map((t) => t.key), [
        'attendances',
        'assignments',
        'grade',
        'course',
        'announcement',
        'scan',
        'timetable',
        'control',
        'new_students',
        'requests',
        'reports',
        'changes',
      ]);
    });

    testWidgets('an admin who is also the founder has both', (tester) async {
      final s = saved(Role.admin, levels: ['founder', 'admin'], rights: ['decide_access']);
      await pumpApp(tester, saved: s, server: serverFor(s));
      tester.view.physicalSize = const Size(1080, 3400); // two cards stand above the tiles
      await tester.pumpAndSettle();
      expect(tileKeys(tester).sublist(6, 8), ['teachers', 'timetable']);
      expect(find.byKey(const Key('approvals_card')), findsOneWidget);
      await tester.scrollUntilVisible(
        find.byKey(const Key('tile_access')),
        100,
        scrollable: find.byType(Scrollable).first,
      );
      await tester.scrollUntilVisible(
        find.byKey(const Key('tile_changes')),
        100,
        scrollable: find.byType(Scrollable).first,
      );
    });

    testWidgets('when the tick goes, the pages go', (tester) async {
      final now = saved(Role.staff, levels: ['management']);
      final before = saved(Role.staff, levels: ['management'], rights: ['decide_access']);
      await pumpApp(tester, saved: before, server: serverFor(now));
      expect(tileKeys(tester), [
        'scan',
        'notices',
        'my_times',
        'my_leave',
        'my_salary',
      ]); // everybody who works here has the own pages (Stage 16)
    });
  });

  group('the lock', () {
    testWidgets('students and teachers notice nothing', (tester) async {
      for (final role in [Role.student, Role.teacher]) {
        final lock = FakeLock(LockAnswer.no);
        await tester.pumpWidget(const SizedBox());
        await pumpApp(tester, saved: saved(role), server: serverFor(saved(role)), lock: lock);
        expect(lockScreen, findsNothing);
        await away(tester);
        await back(tester);
        expect(lock.asked, 0);
      }
    });

    testWidgets('asks when the app opens; without a yes nothing is seen', (tester) async {
      final lock = FakeLock(LockAnswer.no);
      await pumpApp(tester, saved: founder, server: serverFor(founder), lock: lock);
      expect(lock.asked, 1);
      expect(lockScreen, findsOneWidget);
      expect(find.text('People and access'), findsNothing);
      await tap(tester, find.byKey(const Key('unlock')));
      expect(lock.asked, 2); // asked again only after a tap
      expect(lockScreen, findsOneWidget);
      lock.answer = LockAnswer.yes;
      await tap(tester, find.byKey(const Key('unlock')));
      expect(lockScreen, findsNothing);
      expect(find.text('People and access'), findsOneWidget);
    });

    testWidgets('an admin is asked too, and somebody whose level is new', (tester) async {
      final lock = FakeLock(LockAnswer.no);
      final admin = sessionFor(Role.admin);
      await pumpApp(tester, saved: admin, server: serverFor(admin), lock: lock);
      expect(lockScreen, findsOneWidget);
      await tester.pumpWidget(const SizedBox());
      final now = saved(Role.teacher, levels: ['founder'], rights: ['decide_access']);
      await pumpApp(tester, saved: saved(Role.teacher), server: serverFor(now), lock: lock);
      expect(lockScreen, findsOneWidget); // the server said it after the app had opened
    });

    testWidgets('not right after typing the password; again after a minute away, on the same page', (tester) async {
      var now = DateTime.utc(2026, 12, 26, 9);
      final lock = FakeLock(LockAnswer.no);
      final server = serverFor(founder)
        ..on(
          'POST',
          '/auth/login',
          (_) => (200, {...tokensJson(), 'user': founder.user.toJson(), 'device_key': 'phone-key-1'}),
        )
        ..on('GET', '/changes', (_) => (200, [change(7, 'Changed the program BIT')]));
      await pumpApp(tester, server: server, lock: lock, overrides: [clockProvider.overrideWithValue(() => now)]);
      await tester.enterText(find.byType(TextField).first, 'E-1001');
      await tester.enterText(find.byType(TextField).last, 'Some-pass-1');
      await tester.tap(find.byType(FilledButton));
      await tester.pumpAndSettle();
      expect(lock.asked, 0);
      await tap(tester, find.byKey(const Key('tile_changes')));
      await tester.enterText(find.byKey(const Key('changes_search')), 'BIT');
      await tester.pumpAndSettle(const Duration(milliseconds: 500));

      await away(tester);
      now = now.add(const Duration(seconds: 40));
      await back(tester);
      expect(lock.asked, 0); // a short trip

      await away(tester);
      now = now.add(const Duration(minutes: 2));
      await back(tester);
      expect(lock.asked, 1);
      expect(find.text('Changed the program BIT'), findsNothing);

      // Back leaves the app; the page behind the lock stays
      final calls = <String>[];
      tester.binding.defaultBinaryMessenger.setMockMethodCallHandler(SystemChannels.platform, (c) async {
        calls.add(c.method);
        return null;
      });
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      expect(calls, contains('SystemNavigator.pop'));

      lock.answer = LockAnswer.yes;
      await tap(tester, find.byKey(const Key('unlock')));
      expect(find.text('Changed the program BIT'), findsOneWidget);
      expect(find.widgetWithText(TextField, 'BIT'), findsOneWidget); // what was typed is still there
    });

    testWidgets('turning the clock back does not help', (tester) async {
      var now = DateTime.utc(2026, 12, 26, 9);
      final lock = FakeLock();
      await pumpApp(
        tester,
        saved: founder,
        server: serverFor(founder),
        lock: lock,
        overrides: [clockProvider.overrideWithValue(() => now)],
      );
      await away(tester);
      now = now.subtract(const Duration(hours: 1));
      await back(tester);
      expect(lock.asked, 2);
    });

    testWidgets('a phone without a screen lock asks for the password', (tester) async {
      final server = serverFor(founder)
        ..on('POST', '/auth/login', (r) {
          return bodyOf(r)['password'] == 'Right-pass-1'
              ? (200, {...tokensJson(), 'user': founder.user.toJson(), 'device_key': 'phone-key-1'})
              : (401, {'detail': 'Wrong login ID or password'});
        });
      final app = await pumpApp(tester, saved: founder, server: server, lock: FakeLock(LockAnswer.none));
      expect(lockScreen, findsOneWidget);
      await tester.enterText(find.byKey(const Key('lock_password')), 'guess');
      await tap(tester, find.byKey(const Key('unlock')));
      expect(find.text('Wrong login ID or password'), findsOneWidget);
      expect(lockScreen, findsOneWidget);
      expect(app.store.session, isNotNull); // still logged in, only locked
      await tester.enterText(find.byKey(const Key('lock_password')), 'Right-pass-1');
      await tap(tester, find.byKey(const Key('unlock')));
      expect(lockScreen, findsNothing);
      expect(bodyOf(server.calls('POST', '/auth/login').last)['login_id'], 'E-1001');
    });

    testWidgets('Log out on the lock really logs out', (tester) async {
      final server = serverFor(founder)..on('POST', '/auth/logout', (_) => (204, null));
      final app = await pumpApp(tester, saved: founder, server: server, lock: FakeLock(LockAnswer.no));
      await tap(tester, find.byKey(const Key('lock_logout')));
      expect(app.store.session, isNull);
      expect(lockScreen, findsNothing);
      expect(server.calls('POST', '/auth/logout'), hasLength(1));
    });
  });

  group('Change history', () {
    late FakeServer server;
    setUp(() {
      server = serverFor(founder)
        ..on('GET', '/changes', (_) => (200, [change(7, 'Changed the program BIT')]))
        ..on(
          'GET',
          '/changes/7',
          (_) => (200, detail(change(7, 'Changed the program BIT'), warnings: ['Two classes use it'])),
        );
    });

    Future<void> open(WidgetTester tester) async {
      await pumpApp(tester, saved: founder, server: server);
      await tap(tester, find.byKey(const Key('tile_changes')));
    }

    testWidgets('search and kind go to the server', (tester) async {
      await open(tester);
      expect(find.textContaining('Gobinda Admin, Admin'), findsOneWidget);
      await tester.enterText(find.byKey(const Key('changes_search')), ' BIT ');
      await tester.pump(const Duration(milliseconds: 500));
      await tester.pumpAndSettle();
      await tap(tester, find.byKey(const Key('changes_kind')));
      await tester.tap(find.text('Settings').last);
      await tester.pumpAndSettle();
      final asked = server.calls('GET', '/changes').last.queryParameters;
      expect(asked, {'search': 'BIT', 'kind': 'settings', 'area': 'office', 'limit': 50, 'offset': 0});
    });

    testWidgets('the work in classes has its own list and its own kinds', (tester) async {
      final took = change(9, 'Took the attendance of 20 Jan 2027', actor: 'Sita Sharma', level: 'Teacher');
      server.on('GET', '/changes', (r) {
        return (200, [r.queryParameters['area'] == 'classes' ? took : change(7, 'Changed the program BIT')]);
      });
      await open(tester);
      await tester.tap(find.byKey(const Key('changes_kind')));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Settings').last);
      await tester.pumpAndSettle();
      await tap(tester, find.text('Classes'));
      expect(find.text('Took the attendance of 20 Jan 2027'), findsOneWidget);
      expect(find.text('Changed the program BIT'), findsNothing);
      expect(server.calls('GET', '/changes').last.queryParameters, {'area': 'classes', 'limit': 50, 'offset': 0});
      await tap(tester, find.byKey(const Key('changes_kind_classes')));
      expect(find.text('Marks'), findsWidgets);
      expect(find.text('Settings'), findsNothing);
    });

    testWidgets('management sees only its own level: nothing to switch', (tester) async {
      final boss = saved(Role.staff, levels: ['management'], rights: ['decide_access']);
      await pumpApp(tester, saved: boss, server: serverFor(boss)..on('GET', '/changes', (_) => (200, <Object>[])));
      await tap(tester, find.byKey(const Key('tile_changes')));
      expect(find.byKey(const Key('changes_area')), findsNothing);
    });

    testWidgets('older changes are added below', (tester) async {
      server.on('GET', '/changes', (r) {
        final from = r.queryParameters['offset'] as int;
        return (200, [for (var i = from; i < (from == 0 ? 50 : 53); i++) change(1000 - i, 'Change number $i')]);
      });
      await open(tester);
      await tap(tester, find.byKey(const Key('load_more')));
      await tester.scrollUntilVisible(find.text('Change number 52'), 300, scrollable: find.byType(Scrollable).last);
      expect(server.calls('GET', '/changes').last.queryParameters['offset'], 50);
    });

    testWidgets('a revert needs a reason; the page then says it is reverted', (tester) async {
      server.on('POST', '/changes/7/revert', (_) {
        final done = change(
          7,
          'Changed the program BIT',
          revertedBy: {'id': 8, 'title': 'Reverted', 'actor_name': 'Hari Founder', 'made_at': '2026-12-26T06:00:00'},
        );
        server.on('GET', '/changes/7', (_) => (200, detail(done, can: false)));
        return (200, detail(done, can: false));
      });
      await open(tester);
      await tap(tester, find.byKey(const Key('change_7')));
      expect(find.text('Program: BIT'), findsOneWidget);
      expect(find.text('Bachelor of IT  →  BSc IT', findRichText: true), findsOneWidget);
      expect(find.text('Two classes use it.'), findsOneWidget);
      await tap(tester, find.byKey(const Key('revert')));
      await tap(tester, find.byKey(const Key('form_save')));
      expect(find.text('Please fill this in'), findsOneWidget);
      expect(server.calls('POST', '/changes/7/revert'), isEmpty);
      await tester.enterText(find.byKey(const Key('box_reason')), ' wrong name ');
      await tap(tester, find.byKey(const Key('form_save')));
      expect(bodyOf(server.calls('POST', '/changes/7/revert').single), {'reason': 'wrong name'});
      expect(find.byKey(const Key('revert')), findsNothing);
      expect(find.textContaining('Hari Founder already reverted this'), findsOneWidget);
    });

    testWidgets('when the server says no, the reason stays on the screen', (tester) async {
      server.on('POST', '/changes/7/revert', (_) => (409, {'detail': 'The code is used by another program'}));
      await open(tester);
      await tap(tester, find.byKey(const Key('change_7')));
      await tap(tester, find.byKey(const Key('revert')));
      await tester.enterText(find.byKey(const Key('box_reason')), 'wrong name');
      await tap(tester, find.byKey(const Key('form_save')));
      expect(find.text('The code is used by another program.'), findsOneWidget);
      expect(find.text('wrong name'), findsOneWidget);
    });

    testWidgets('a change of the founder has no button for others', (tester) async {
      const why = 'Only the founder reverts what the founder did';
      server.on('GET', '/changes/7', (_) => (200, detail(change(7, 'Gave a level'), can: false, whyNot: why)));
      await open(tester);
      await tap(tester, find.byKey(const Key('change_7')));
      expect(find.text('$why.'), findsOneWidget);
      expect(find.byKey(const Key('revert')), findsNothing);
    });
  });

  group('People and access', () {
    late FakeServer server;
    late List<Map<String, dynamic>> people;
    setUp(() {
      people = [
        row(4, 'Hari Founder', levels: ['founder'], rights: [], noLogin: 'This is your own login'),
        row(5, 'Mina Office', levels: ['management'], rights: ['decide_salaries', 'see_salaries']),
        row(6, 'Nabin New', job: 'Front office'),
        row(7, 'Sita Sharma', role: 'teacher', job: null),
        row(8, 'Old Person', active: false, levels: ['hr']),
      ];
      server = serverFor(founder)..on('GET', '/access', (_) => (200, accessJson(people)));
    });

    Future<void> open(WidgetTester tester, {int? id, Session? as}) async {
      await pumpApp(tester, saved: as ?? founder, server: server);
      await tap(tester, find.byKey(const Key('tile_access')));
      if (id != null) await tap(tester, find.byKey(Key('person_$id')));
    }

    testWidgets('teachers without a level are found by name or with the filter', (tester) async {
      await open(tester);
      expect(find.byKey(const Key('person_7')), findsNothing);
      expect(find.text('No access yet'), findsOneWidget);
      expect(find.text('Login is off'), findsOneWidget);
      await tester.enterText(find.byKey(const Key('access_search')), 'sita');
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('person_7')), findsOneWidget);
      expect(find.byKey(const Key('person_5')), findsNothing);
      await tester.enterText(find.byKey(const Key('access_search')), '');
      await tester.pumpAndSettle();
      await tap(tester, find.byKey(const Key('access_show')));
      await tester.tap(find.text('Inactive (login is off)').last);
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('person_8')), findsOneWidget);
      expect(find.byKey(const Key('person_5')), findsNothing);
    });

    testWidgets('a new person: the first password, then the page of the access', (tester) async {
      server.on('POST', '/access/people', (r) {
        final p = row(9, 'Rita Desk', job: 'Reception');
        people.add(p);
        return (
          201,
          {'person': p, 'temporary_password': 'Temp-1234', 'temporary_password_expires_at': '2027-01-02T00:00:00'},
        );
      });
      await open(tester);
      await tap(tester, find.byKey(const Key('add_person')));
      await tester.enterText(find.byKey(const Key('box_name')), 'Rita Desk');
      await tester.enterText(find.byKey(const Key('box_job')), 'Reception');
      await tap(tester, find.byKey(const Key('form_save')));
      expect(bodyOf(server.calls('POST', '/access/people').single), {
        'full_name': 'Rita Desk',
        'job_title': 'Reception',
      });
      expect(find.text('Temp-1234'), findsOneWidget);
      await tap(tester, find.text('Done'));
      expect(find.byKey(const PageStorageKey('access_person')), findsOneWidget);
      expect(find.text('Rita Desk'), findsOneWidget);
    });

    testWidgets('a first important level: the person must log in again, with a code', (tester) async {
      await open(tester, id: 6);
      expect(find.text('Works at once'), findsOneWidget);
      await tap(tester, find.byKey(const Key('check_management')));
      expect(find.text('After saving this person logs in again, with a code by email'), findsOneWidget);
    });

    testWidgets('HR does not decide salaries: the tick goes, and it says why', (tester) async {
      server.on('PUT', '/access/people/5/levels', (r) {
        people[1] = row(5, 'Mina Office', levels: ['management', 'hr'], rights: ['see_salaries']);
        return (200, people[1]);
      });
      await open(tester, id: 5);
      await tap(tester, find.byKey(const Key('check_hr')));
      expect(find.textContaining('logs in again'), findsNothing); // they already need the code
      await tester.scrollUntilVisible(
        find.byKey(const Key('check_decide_salaries')),
        200,
        scrollable: find.byType(Scrollable).last,
      );
      expect(find.textContaining('Not with HR'), findsOneWidget);
      await tester.tap(find.byKey(const Key('save_access')));
      await tester.pumpAndSettle();
      final sent = bodyOf(server.calls('PUT', '/access/people/5/levels').single);
      expect((sent['levels'] as List).toSet(), {'management', 'hr'});
      expect(sent['rights'], ['see_salaries']);
      expect(sent['head'], isNull);
      expect(tester.widget<FilledButton>(find.byKey(const Key('save_access'))).onPressed, isNull); // saved
    });

    for (final (level, rights, text) in [
      (
        'management',
        ['see_ratings'],
        'On the website. This app has only the own pages: details, times, leave and salary.',
      ),
      ('management', ['see_salaries'], 'In this app and on the website.'),
      ('hr', <String>[], 'In this app and on the website.'),
    ]) {
      testWidgets('it says where the person works: $level $rights', (tester) async {
        people[1] = row(5, 'Mina Office', levels: [level], rights: rights);
        await open(tester, id: 5);
        final where = find.byKey(const Key('works_where'));
        await tester.scrollUntilVisible(where, 300, scrollable: find.byType(Scrollable).last);
        expect(tester.widget<Text>(where).data, text);
      });
    }

    testWidgets('a head of program needs a program, and ticks bring "see"', (tester) async {
      server.on('PUT', '/access/people/7/levels', (_) => (200, people[3]));
      await open(tester);
      await tester.enterText(find.byKey(const Key('access_search')), 'sita');
      await tester.pumpAndSettle();
      await tap(tester, find.byKey(const Key('person_7')));
      await tap(tester, find.byKey(const Key('check_head')));
      expect(find.text('Choose the program first'), findsOneWidget);
      expect(tester.widget<FilledButton>(find.byKey(const Key('save_access'))).onPressed, isNull);
      await tap(tester, find.byKey(const Key('program_1')));
      await tap(tester, find.byKey(const Key('check_head_see'))); // off: all off
      await tap(tester, find.byKey(const Key('check_head_correct')));
      await tester.tap(find.byKey(const Key('save_access')));
      await tester.pumpAndSettle();
      final head = bodyOf(server.calls('PUT', '/access/people/7/levels').single)['head'] as Map;
      expect(head['program_id'], 1);
      expect((head['may'] as List).toSet(), {'see', 'correct'});
    });

    testWidgets('leaving with something unsaved asks first', (tester) async {
      await open(tester, id: 6);
      await tap(tester, find.byKey(const Key('check_reception')));
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      expect(find.text('Leave without saving?'), findsOneWidget);
      await tap(tester, find.text('Cancel'));
      expect(find.byKey(const PageStorageKey('access_person')), findsOneWidget);
      await tester.binding.handlePopRoute();
      await tester.pumpAndSettle();
      await tap(tester, find.byKey(const Key('confirm_yes')));
      expect(find.byKey(const PageStorageKey('access_person')), findsNothing);
      expect(find.byKey(const Key('access_list')), findsOneWidget);
    });

    testWidgets('management can look at the founder but change nothing', (tester) async {
      final boss = saved(Role.staff, levels: ['management'], rights: ['decide_access']);
      const why = 'Only the founder changes the access of this person';
      people[0] = row(14, 'Hari Founder', levels: ['founder'], noChange: why, noLogin: 'Only the founder can do this');
      server
        ..on('GET', '/me', (_) => (200, boss.user.toJson()))
        ..on('GET', '/access', (_) => (200, accessJson(people, founder: false)));
      await open(tester, id: 14, as: boss);
      expect(find.text('$why.'), findsOneWidget);
      expect(find.byKey(const Key('save_access')), findsNothing);
      expect(find.byKey(const Key('edit_name')), findsNothing);
      expect(tester.widget<CheckboxListTile>(find.byKey(const Key('check_founder'))).onChanged, isNull);
      await tester.scrollUntilVisible(
        find.text('Only the founder can do this.'),
        200,
        scrollable: find.byType(Scrollable).last,
      );
      expect(find.byKey(const Key('new_password')), findsNothing);
    });

    testWidgets('lost email and lost backup codes: the email step is cleared', (tester) async {
      server.on('POST', '/access/people/6/clear-email-step', (_) => (200, people[2]));
      await open(tester, id: 6);
      expect(find.byKey(const Key('clear_email_step')), findsNothing); // logs in without a code
      people[2] = {...people[2], 'email_step': true};
      await tester.pumpWidget(const SizedBox());
      await open(tester, id: 6);
      await tap(tester, find.byKey(const Key('clear_email_step')));
      await tap(tester, find.byKey(const Key('confirm_yes')));
      expect(server.calls('POST', '/access/people/6/clear-email-step'), hasLength(1));
    });

    testWidgets('a new password, and the login off and on', (tester) async {
      server
        ..on(
          'POST',
          '/access/people/6/reset-password',
          (_) => (200, {'temporary_password': 'Temp-9', 'temporary_password_expires_at': '2027-01-02T00:00:00'}),
        )
        ..on('PATCH', '/access/people/6/active', (r) {
          people[2] = {...people[2], 'is_active': bodyOf(r)['is_active']};
          return (200, people[2]);
        });
      await open(tester, id: 6);
      await tap(tester, find.byKey(const Key('new_password')));
      await tap(tester, find.byKey(const Key('confirm_yes')));
      expect(find.text('Temp-9'), findsOneWidget);
      await tap(tester, find.text('Done'));
      await tap(tester, find.byKey(const Key('switch_login')));
      await tap(tester, find.byKey(const Key('confirm_yes')));
      expect(find.text('Turn login on'), findsOneWidget);
      await tap(tester, find.byKey(const Key('switch_login'))); // back on needs no question
      expect(find.text('Turn login off'), findsOneWidget);
    });

    testWidgets('giving up the own level Founder is asked first', (tester) async {
      await open(tester, id: 4);
      await tap(tester, find.byKey(const Key('check_founder')));
      await tester.tap(find.byKey(const Key('save_access')));
      await tester.pumpAndSettle();
      expect(find.text('Give up your own level Founder?'), findsOneWidget);
      await tap(tester, find.text('Cancel'));
      expect(server.calls('PUT', '/access/people/4/levels'), isEmpty);
    });

    testWidgets('who answers the requests', (tester) async {
      server.on('PUT', '/access/answers', (_) => (200, {'answered_by': 'management'}));
      await open(tester);
      await tap(tester, find.byKey(const Key('answers_management')));
      expect(bodyOf(server.calls('PUT', '/access/answers').single), {'answered_by': 'management'});
    });
  });
}
