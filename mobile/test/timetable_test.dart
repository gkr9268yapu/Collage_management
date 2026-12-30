/// Stage 15: the timetable, the times of a class, the class hours, Class control, and the class of a substitute.
library;

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/core/push.dart';
import 'package:mit_college/core/router.dart';
import 'package:mit_college/data/admin_models.dart' show ymd;
import 'package:mit_college/data/models.dart';
import 'package:mit_college/features/auth/auth_controller.dart';

import 'support.dart';

Finder byKey(String key) => find.byKey(Key(key));
Future<void> tap(WidgetTester tester, Finder f) async {
  await tester.ensureVisible(f);
  await tester.pumpAndSettle();
  await tester.tap(f);
  await tester.pumpAndSettle();
}

/// Chooses [text] in the dropdown [box].
Future<void> choose(WidgetTester tester, Finder box, String text) async {
  await tap(tester, box);
  await tester.tap(find.text(text).last);
  await tester.pumpAndSettle();
}

Session saved(Role role, {List<String> levels = const [], Map<String, dynamic>? head}) => Session(
  accessToken: 'access-0',
  refreshToken: 'refresh-0',
  expiresAt: farFuture,
  user: AppUser.fromJson({...userJson(role), 'levels': levels, 'head': head}),
);

const hari = {'id': 2, 'login_id': 'T001', 'full_name': 'Sita Sharma', 'photo_id': null};
const maya = {'id': 12, 'login_id': 'T003', 'full_name': 'Maya Gurung', 'photo_id': null};
Map<String, dynamic> meeting(String forDay, [Map<String, dynamic> more = const {}]) => {
  'offering_id': 21,
  'for_day': forDay,
  'day': forDay,
  'start': '10:30:00',
  'end': '11:30:00',
  'room': '204',
  'state': 'usual',
  'holiday': null,
  'reason': null,
  'subject': {'id': 5, 'code': 'DB', 'name': 'Database'},
  'program': 'BIT',
  'section': {'id': 3, 'name': 'N', 'batch_year': null},
  'session_id': 1,
  'session_status': 'current',
  'teachers': [hari],
  'substitute': null,
  'substitute_change_id': null,
  'change_id': null,
  'usual_start': '10:30:00',
  'usual_end': '11:30:00',
  'usual_room': '204',
  'saved': false,
  ...more,
};
const movedToSaturday = {
  'day': '2027-01-02',
  'state': 'moved',
  'start': '14:00:00',
  'end': '15:00:00',
  'room': 'Lab 1',
  'change_id': 3,
};
const python = {
  'offering_id': 22,
  'subject': {'id': 6, 'code': 'PY', 'name': 'Python'},
};
Map<String, dynamic> week(List<Map<String, dynamic>> classes, {List<Object> noTime = const [], String? today}) => {
  'first': '2026-12-27',
  'last': '2027-01-02',
  'today': today ?? '2026-12-30',
  'days': [
    for (final d in ['2026-12-27', '2026-12-28', '2026-12-29', '2026-12-30', '2026-12-31', '2027-01-01', '2027-01-02'])
      {'date': d, 'holiday': d == '2027-01-01' ? 'New Year' : null},
  ],
  'classes': classes,
  'no_time': noTime,
};
final choices = {
  'sections': [
    {'id': 3, 'name': 'BIT-N'},
    {'id': 4, 'name': 'BIT-M'},
  ],
  'teachers': [hari, maya],
  'rooms': ['204', 'Lab 1'],
  'start_day': '2026-12-30',
  'hours': [
    {'id': 1, 'shift': 'Day', 'number': 1, 'start': '10:30:00', 'end': '11:30:00', 'used': 1},
    {'id': 2, 'shift': 'Day', 'number': 2, 'start': '11:35:00', 'end': '12:35:00', 'used': 0},
  ],
};

FakeServer serverFor(Session s) => FakeServer()
  ..on('GET', '/me', (_) => (200, s.user.toJson()))
  ..on('GET', '/timetable/choices', (_) => (200, choices));

/// Opens the row [tile] of the home screen.
Future<void> openTile(WidgetTester tester, String tile) async {
  await tester.scrollUntilVisible(byKey('tile_$tile'), 100, scrollable: find.byType(Scrollable).first);
  await tap(tester, byKey('tile_$tile'));
}

void main() {
  group('who can open what', () {
    test('the timetable, Class control and the page of a substitute', () {
      String? go(Session s, String page) => redirectFor(LoggedIn(s), page);
      final student = sessionFor(Role.student), teacher = sessionFor(Role.teacher), admin = sessionFor(Role.admin);
      final founder = saved(Role.staff, levels: ['founder']);
      final management = saved(Role.staff, levels: ['management']);
      for (final s in [student, teacher, admin, founder]) {
        expect(go(s, '/timetable'), isNull);
      }
      expect(go(management, '/timetable'), '/');
      expect([admin, founder].map((s) => go(s, '/office/class-control')), [null, null]);
      expect([student, teacher, management].map((s) => go(s, '/office/class-control')), ['/', '/', '/']);
      expect(go(student, '/attendance/cover/21'), '/');
      expect(go(teacher, '/attendance/cover/21'), isNull);
      expect(go(founder, '/admin/class-hours'), '/');
    });

    test('a notification about a class opens its week, and the week takes it off the bell', () {
      final route = routeForPush({'type': 'class_change', 'day': '2027-01-02'}, Role.student);
      expect(route, '/timetable?day=2027-01-02');
      expect(pageForBell('/timetable'), ('timetable', null));
    });

    test('a head sees the program only with the tick', () {
      Map<String, dynamic> head(List<String> may) => {
        'program': {'id': 1, 'code': 'BIT', 'name': 'BIT'},
        'may': may,
      };
      expect(saved(Role.teacher, levels: ['head'], head: head(['see'])).user.headSees, 'BIT');
      final without = saved(Role.teacher, levels: ['head'], head: head(['move'])).user;
      expect([without.headSees, without.seesAllClasses], [null, false]);
      expect(AppUser.fromJson(saved(Role.teacher, head: head(['see'])).user.toJson()).headSees, 'BIT'); // kept offline
    });
  });

  group('my own week', () {
    testWidgets('a student sees a moved class on both days, and turns the weeks', (tester) async {
      final s = sessionFor(Role.student);
      final server = serverFor(s)
        ..on(
          'GET',
          '/me/timetable',
          (_) => (200, week([meeting('2026-12-28'), meeting('2026-12-31', movedToSaturday)])),
        );
      await pumpApp(tester, saved: s, server: server);
      await openTile(tester, 'timetable');
      expect(find.text('27 Dec to 2 Jan'), findsOneWidget);
      expect(find.text('Moved to Sat 2 Jan'), findsOneWidget);
      expect(find.text('Holiday: New Year'), findsOneWidget);
      expect(byKey('open_control'), findsNothing);
      await tester.scrollUntilVisible(byKey('week_2027-01-02'), 200, scrollable: find.byType(Scrollable).last);
      expect(find.text('Moved from Thu 31 Dec'), findsOneWidget);
      expect(find.text('14:00'), findsOneWidget);
      expect(find.text('Lab 1 · BIT-N · Sita Sharma'), findsOneWidget);
      await tester.drag(byKey('week_list'), const Offset(0, 2000));
      await tester.pumpAndSettle();
      await tap(tester, byKey('step_next'));
      expect(server.calls('GET', '/me/timetable').last.queryParameters, {'day': '2027-01-03'});
    });

    testWidgets('a substitute opens the names of today, and nothing else of the class', (tester) async {
      final s = saved(Role.teacher), today = ymd(DateTime.now());
      final cover = {
        'teachers': [maya],
        'substitute': hari,
      };
      final server = serverFor(s)
        ..on(
          'GET',
          '/offerings/21/attendance/day',
          (_) => (
            200,
            {
              'offering_id': 21,
              'subject': 'Database',
              'section': 'BIT-N',
              'date': today,
              'for_day': today,
              'start': '10:30:00',
              'end': '11:30:00',
              'room': '204',
              'substitute': 'Sita Sharma',
              'classes': <Object>[],
              'today': today,
              'session_start': '2026-12-07',
              'session_end': '2099-01-29',
              'saved': false,
              'taken_by': null,
              'can_edit': true,
              'reason': null,
              'students': [
                {'student_id': 11, 'student_no': '1', 'full_name': 'Asha Rai', 'status': null, 'enrolled': true},
              ],
            },
          ),
        );
      server.on('GET', '/me/timetable', (_) {
        final w = week([meeting(today, cover)], today: today);
        w['days'] = [
          {'date': today, 'holiday': null},
        ];
        return (200, w);
      });
      await pumpApp(tester, saved: s, server: server);
      await openTile(tester, 'timetable');
      await tap(tester, byKey('meeting_21:${today}_$today'));
      expect(find.text('10:30 to 11:30 · Room 204 · You take this class today'), findsOneWidget);
      expect(server.calls('GET', '/offerings/21/attendance/day').single.queryParameters, {'for_day': today});
      expect(server.calls('GET', '/offerings/21'), isEmpty);
      await tap(tester, byKey('sheet_menu'));
      expect(byKey('menu_all_present'), findsOneWidget);
      expect(byKey('menu_history'), findsNothing);
    });

    testWidgets('a head who teaches switches between the own week and the program', (tester) async {
      final s = saved(
        Role.teacher,
        levels: ['head'],
        head: {
          'program': {'id': 1, 'code': 'BIT', 'name': 'BIT'},
          'may': ['see'],
        },
      );
      final server = serverFor(s)
        ..on('GET', '/me/timetable', (_) => (200, week([])))
        ..on('GET', '/timetable/week', (_) => (200, week([meeting('2026-12-28')])));
      await pumpApp(tester, saved: s, server: server);
      await openTile(tester, 'timetable');
      expect(find.text('No classes in this week.'), findsOneWidget);
      await tap(tester, find.text('BIT'));
      expect(server.calls('GET', '/timetable/week').last.queryParameters, {'section_id': '3', 'day': '2026-12-30'});
      await tap(tester, find.text('Database')); // only to look
      expect(byKey('go_times'), findsNothing);
    });
  });

  group('the admin', () {
    final admin = sessionFor(Role.admin);
    Map<String, dynamic> offering() => {
      'id': 21,
      'program': {'id': 1, 'code': 'BIT', 'name': 'BIT'},
      'subject': {'id': 5, 'code': 'DB', 'name': 'Database'},
      'section': {'id': 3, 'name': 'N'},
      'academic_session': {'id': 1, 'name': 'Dec-Jan', 'status': 'current', 'weeks': 8},
      'teachers': [hari],
    };

    testWidgets('changes the time of a class; a clash warns first', (tester) async {
      var puts = 0;
      final server = serverFor(admin)
        ..on('GET', '/timetable/week', (_) => (200, week([meeting('2026-12-28')])))
        ..on('GET', '/offerings/21', (_) => (200, offering()))
        ..on(
          'GET',
          '/admin/offerings/21/times',
          (_) => (
            200,
            {
              'offering_id': 21,
              'class_weekdays': [1, 2, 3, 4, 5],
              'usual': {'hour_id': 1, 'start': '10:30:00', 'end': '11:30:00', 'room': '204'},
              'days': <Object>[],
            },
          ),
        )
        ..on('PUT', '/admin/offerings/21/times', (_) {
          if (puts++ > 0) return (200, <String, Object>{});
          return (
            409,
            {
              'detail': {
                'message': 'Please check',
                'warnings': ['Room Lab 1 is used by Python'],
              },
            },
          );
        });
      await pumpApp(tester, saved: admin, server: server);
      await openTile(tester, 'timetable');
      await tap(tester, find.text('Database'));
      await tap(tester, byKey('go_times'));
      await choose(tester, byKey('hour_0'), 'Day 2, 11:35 to 12:35');
      await tester.enterText(find.descendant(of: byKey('room_0'), matching: find.byType(TextFormField)), 'Lab 1');
      await tester.pumpAndSettle();
      await tap(tester, byKey('add_day_5'));
      await tap(tester, byKey('save_times'));
      expect(find.text('Room Lab 1 is used by Python'), findsOneWidget);
      await tap(tester, find.text('Save anyway'));
      expect(byKey('times_form'), findsNothing);
      final body = {
        'usual': {'hour_id': 2, 'room': 'Lab 1'},
        'days': [
          {'weekday': 5, 'hour_id': 2, 'room': 'Lab 1'},
        ],
      };
      expect(server.calls('PUT', '/admin/offerings/21/times').map(bodyOf), [
        {...body, 'anyway': false},
        {...body, 'anyway': true},
      ]);
    });

    testWidgets('removes a class hour and saves the list', (tester) async {
      final server = serverFor(admin)
        ..on('GET', '/timetable/week', (_) => (200, week([])))
        ..on('GET', '/admin/class-hours', (_) => (200, choices['hours']))
        ..on('PUT', '/admin/class-hours', (_) => (200, <Object>[]));
      await pumpApp(tester, saved: admin, server: server);
      await openTile(tester, 'timetable');
      await tap(tester, byKey('open_hours'));
      expect(find.text('Used by 1 class'), findsOneWidget);
      await tap(tester, byKey('hour_remove_1'));
      await tap(tester, byKey('save_hours'));
      expect(bodyOf(server.calls('PUT', '/admin/class-hours').single), {
        'hours': [
          {'id': 1, 'shift': 'Day', 'start': '10:30', 'end': '11:30'},
        ],
      });
    });

    // ---------- Class control ----------
    final check = {
      'classes': 2,
      'warnings': <String>[],
      'notes': ['The number of classes stays the same'],
      'message': 'Notice from the college office',
      'messages': 2,
      'needs_reason': true,
    };
    final decision = {
      'id': 3,
      'kind': 'move',
      'day': '2026-12-31',
      'reason': 'Festival',
      'made_by': 'College Office',
      'made_at': '2026-12-30T05:00:00',
      'warned': false,
      'can_take_back': true,
      'classes': [
        for (final (id, name) in [(7, 'Database'), (8, 'Python')])
          {
            'change_id': id,
            'offering_id': id,
            'for_day': '2026-12-31',
            'subject': name,
            'section': 'BIT-N',
            'to_day': '2027-01-02',
            'start': null,
            'end': null,
            'room': null,
            'teacher': null,
            'open': true,
            'ended_by': null,
            'end_reason': null,
          },
      ],
    };
    FakeServer control(Session s, {List<String> warnings = const [], bool needsReason = true}) => serverFor(s)
      ..on(
        'GET',
        '/class-control',
        (r) => (
          200,
          {
            'day': r.queryParameters['day'] ?? '2026-12-31',
            'today': '2026-12-30',
            'holiday': null,
            'classes': [
              meeting('2026-12-31'),
              meeting('2026-12-31', python),
              meeting('2026-12-31', {
                'offering_id': 23,
                'section': {'id': 4, 'name': 'M'},
              }),
            ],
          },
        ),
      )
      ..on(
        'GET',
        '/class-control/record',
        (_) => (
          200,
          {
            'waiting': [
              {
                'day': '2026-12-25',
                'holiday': 'Christmas',
                'reason': null,
                'classes': [meeting('2026-12-25')],
              },
            ],
            'decisions': [decision],
            'more': false,
          },
        ),
      )
      ..on(
        'POST',
        '/class-control/free-days',
        (_) => (
          200,
          [
            {'date': '2026-12-30', 'clashes': 2, 'holiday': null},
            {'date': '2027-01-01', 'clashes': 0, 'holiday': 'New Year'},
            {'date': '2027-01-02', 'clashes': 0, 'holiday': null},
          ],
        ),
      )
      ..on(
        'POST',
        '/class-control/free-teachers',
        (_) => (
          200,
          [
            {'teacher': maya, 'busy': null},
          ],
        ),
      )
      ..on(
        'POST',
        '/class-control/preview',
        (_) => (200, {...check, 'warnings': warnings, 'needs_reason': needsReason}),
      )
      ..on('POST', '/class-control', (_) => (200, {'classes': 2, 'told': 28}))
      ..on('POST', '/class-control/3/preview-back', (_) => (200, check))
      ..on('POST', '/class-control/3/take-back', (_) => (200, {'classes': 1, 'told': 14}));

    /// The page asks the server a moment after the last change.
    Future<void> wait(WidgetTester tester) async {
      await tester.pump(const Duration(milliseconds: 400));
      await tester.pumpAndSettle();
    }

    Map<String, dynamic> key(int id) => {'offering_id': id, 'for_day': '2026-12-31'};

    testWidgets('moves a whole section to the first free day', (tester) async {
      final server = control(admin);
      await pumpApp(tester, saved: admin, server: server);
      await openTile(tester, 'control');
      await tap(tester, byKey('group_BIT-N'));
      await tap(tester, find.text('2 classes chosen, next'));
      await wait(tester);
      expect(find.text('Sat 2 Jan, free'), findsOneWidget); // not the one with clashes, not the holiday
      expect(tester.widget<FilledButton>(byKey('decide_save')).onPressed, isNull); // no reason yet
      await tester.enterText(byKey('decide_reason'), 'Festival');
      await wait(tester);
      expect(find.text('Messages to 2 classes'), findsOneWidget);
      await tap(tester, byKey('decide_save'));
      expect(bodyOf(server.calls('POST', '/class-control').single), {
        'classes': [key(21), key(22)],
        'kind': 'move',
        'to_day': '2027-01-02',
        'reason': 'Festival',
        'anyway': false,
      });
      expect(find.text('Saved. 28 people got a notification'), findsOneWidget);
      expect(byKey('control_next'), findsNothing);
    });

    testWidgets('cancels after a warning; gives a class to another teacher without a reason', (tester) async {
      final server = control(admin, warnings: ['39 classes and not 40'], needsReason: false);
      await pumpApp(tester, saved: admin, server: server);
      await openTile(tester, 'control');
      await tap(tester, byKey('group_Python'));
      await tap(tester, byKey('control_next'));
      await tap(tester, byKey('kind_cancel'));
      await wait(tester);
      expect(find.text('39 classes and not 40'), findsOneWidget);
      await tap(tester, find.text('Save anyway'));
      expect(bodyOf(server.calls('POST', '/class-control').last), {
        'classes': [key(22)],
        'kind': 'cancel',
        'reason': null,
        'anyway': true,
      });
      await tap(tester, byKey('control_21:2026-12-31'));
      await tap(tester, byKey('control_next'));
      await tap(tester, byKey('kind_substitute'));
      await choose(tester, byKey('decide_teacher'), 'Maya Gurung, free');
      await wait(tester);
      await tap(tester, byKey('decide_save'));
      expect(bodyOf(server.calls('POST', '/class-control').last), {
        'classes': [key(21)],
        'kind': 'substitute',
        'teacher_id': 12,
        'reason': null,
        'anyway': true,
      });
    });

    testWidgets('takes one class out of a decision, and opens what waits for a new day', (tester) async {
      final server = control(admin);
      await pumpApp(tester, saved: admin, server: server);
      await openTile(tester, 'control');
      await tap(tester, find.text('Record (1 waiting)'));
      await tap(tester, byKey('decision_3'));
      await tap(tester, byKey('take_back_3'));
      await tap(tester, byKey('back_8'));
      await tester.enterText(byKey('decide_reason'), 'The teacher can come');
      await wait(tester);
      await tap(tester, byKey('decide_save'));
      expect(bodyOf(server.calls('POST', '/class-control/3/take-back').single), {
        'changes': [7],
        'reason': 'The teacher can come',
        'anyway': false,
      });
      await tap(tester, byKey('waiting_2026-12-25'));
      expect(server.calls('GET', '/class-control').last.queryParameters, {'day': '2026-12-25'});
    });

    testWidgets('the founder only looks', (tester) async {
      final founder = saved(Role.staff, levels: ['founder']);
      await pumpApp(tester, saved: founder, server: control(founder));
      await openTile(tester, 'control');
      expect(byKey('group_all'), findsNothing);
      await tap(tester, byKey('control_21:2026-12-31'));
      expect(byKey('control_next'), findsNothing);
      await tap(tester, find.text('Record (1 waiting)'));
      await tap(tester, byKey('decision_3'));
      expect(byKey('take_back_3'), findsNothing);
    });
  });
}
