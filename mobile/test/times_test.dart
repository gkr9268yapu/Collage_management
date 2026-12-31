/// Stage 17: arrival times by QR code. Scan, My times, Today, Missing records and the tab Times of one employee.
library;

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/core/device_lock.dart';
import 'package:mit_college/core/push.dart';
import 'package:mit_college/core/router.dart';
import 'package:mit_college/data/models.dart';
import 'package:mit_college/data/time_models.dart';
import 'package:mit_college/features/auth/auth_controller.dart';
import 'package:mit_college/features/employees/scan_screen.dart';

import 'employees_test.dart' show employee, founder, full, hr, manager, maya, ram, saved, sent, serverFor, tap;
import 'support.dart';
import 'timetable_test.dart' show byKey, openTile;

Map<String, dynamic> day(String on, [Map<String, dynamic> more = const {}]) => {
  'day': on,
  'state': 'here',
  'arrived': '${on}T10:25:00',
  'left': '${on}T17:02:00',
  'starts': '10:00:00',
  'ends': '17:00:00',
  'late': 25,
  'leave': null,
  'holiday': null,
  'classes': 1,
  'typed_by': null,
  'typed_at': null,
  'reason': null,
  'scans': ['${on}T10:25:00', '${on}T17:02:00'],
  'other_phone': false,
  'request': null,
  'may_ask': false,
  'may_correct': false,
  ...more,
};
const none = {'state': 'missing', 'arrived': null, 'left': null, 'late': null, 'scans': <String>[]};
Map<String, dynamic> request(int id, String on, [Map<String, dynamic> more = const {}]) => {
  'id': id,
  'day': on,
  'arrived': '${on}T10:05:00',
  'left': null,
  'reason': 'The phone was empty',
  'status': 'waiting',
  'asked_at': '2026-12-22T04:00:00',
  'answer': null,
  ...more,
};
Map<String, dynamic> month(List<Object> days, [Map<String, dynamic> more = const {}]) => {
  'month': '2026-12-01',
  'days': days,
  'total': {'here': 1, 'late': 1, 'late_minutes': 25, 'missing': 1, 'absent': 0, 'leave': 0.5},
  'starts': '10:00:00',
  'ends': '17:00:00',
  'part_time': false,
  'allowed': 10,
  'since': '2026-12-10',
  ...more,
};
Map<String, dynamic> missing([Map<String, dynamic> more = const {}]) => {
  'month': '2026-12-01',
  'since': '2026-12-01',
  'asked': <Object>[],
  'no_scan': <Object>[],
  'taken': <Object>[],
  'classes': <Object>[],
  'before': 0,
  ...more,
};
Map<String, dynamic> person(Map<String, dynamic> who, String state, [Map<String, dynamic> more = const {}]) => {
  'employee': who,
  'kind': 'teacher',
  'position': 'Lecturer',
  'department_id': null,
  'department': null,
  'part_time': false,
  'state': state,
  'arrived': null,
  'left': null,
  'starts': '10:00:00',
  'late': null,
  'leave': null,
  'other_phone': false,
  'may_correct': true,
  ...more,
};

final teacher = saved(Role.teacher);

void main() {
  test('who can open what', () {
    String? go(Session s, String page) => redirectFor(LoggedIn(s), page);
    final desk = saved(Role.staff, levels: ['reception']), student = saved(Role.student);
    final looks = saved(Role.staff, levels: ['management'], rights: ['see_employees']);
    for (final page in ['/scan', '/my-times']) {
      for (final s in [teacher, saved(Role.admin), desk, hr, manager]) {
        expect(go(s, page), isNull);
      }
      for (final s in [founder, student]) {
        expect(go(s, page), '/');
      }
    }
    for (final page in ['/office/today', '/office/missing']) {
      for (final s in [hr, founder, looks, manager]) {
        expect(go(s, page), isNull);
      }
      for (final s in [teacher, student, desk, saved(Role.admin)]) {
        expect(go(s, page), '/');
      }
    }
  });

  test('a notification opens its page, and the page takes it away', () {
    String? to(Map<String, dynamic> data) => routeForPush(data, Role.staff);
    expect(to({'type': 'scan_reminder', 'day': '2027-01-20'}), '/my-times?month=2027-01-01');
    expect(to({'type': 'my_times', 'day': '2026-12-22'}), '/my-times?month=2026-12-01');
    expect(to({'type': 'time_request', 'day': '2026-12-22'}), '/office/missing');
    expect(to({'type': 'scan_missing'}), '/office/missing');
    expect(
      to({'type': 'class_taught', 'offering_id': '7', 'day': '2026-12-08'}),
      '/attendance/class/7?date=2026-12-08',
    );
    expect(pageForBell('/my-times'), ('my_times', null));
    expect(pageForBell('/office/missing'), ('missing', null));
    expect(pageForBell('/attendance/class/7'), ('attendance', 7));
    expect(pageForBell('/attendance/class/7/history'), isNull);
  });

  test('words', () {
    final d = DateTime(2027, 1, 20);
    expect(clockOn(DateTime(2027, 1, 20, 9, 5), d), '09:05');
    expect(clockOn(DateTime(2027, 1, 21, 6), d), '06:00, 21 Jan'); // a night guard
    expect(clockOn(null, d), '–');
    expect([lateText(12), lateText(60), lateText(65)], ['12 min late', '1 h late', '1 h 5 min late']);
  });

  group('scan', () {
    Future<void> openScan(WidgetTester tester, FakeServer server, List<String> codes) async {
      await pumpApp(
        tester,
        saved: teacher,
        server: server,
        overrides: [
          scanCameraProvider.overrideWithValue(
            (found) => Row(
              children: [
                for (final c in codes)
                  Expanded(
                    child: ElevatedButton(key: Key('see_$c'), onPressed: () => found(c), child: Text(c)),
                  ),
              ],
            ),
          ),
        ],
      );
      await openTile(tester, 'scan'); // the empty place in the grid of the teachers
    }

    testWidgets('arrived, with the minutes; another QR code is not sent', (tester) async {
      final server = serverFor(teacher)
        ..on(
          'POST',
          '/me/scan',
          (_) => (
            200,
            {
              'kind': 'arrived',
              'at': '2027-01-20T10:25:00',
              'day': '2027-01-20',
              'arrived': '2027-01-20T10:25:00',
              'late': 25,
              'other_phone': false,
            },
          ),
        );
      await openScan(tester, server, ['https://x', 'MITC:1:2:3']);
      await tap(tester, byKey('see_https://x'));
      expect(find.textContaining('This is another QR code'), findsOneWidget);
      expect(server.calls('POST', '/me/scan'), isEmpty);
      await tap(tester, byKey('see_MITC:1:2:3'));
      expect(sent(server, 'POST', '/me/scan'), {'code': 'MITC:1:2:3'});
      expect(find.textContaining('Good morning'), findsOneWidget);
      expect(find.text('Arrived 10:25'), findsOneWidget);
      expect(find.text('25 min late'), findsOneWidget);
      await tap(tester, byKey('scan_ok'));
      expect(byKey('tile_scan'), findsOneWidget);
    });

    testWidgets('refused: the app says why, and scans again', (tester) async {
      var home = true;
      final server = serverFor(teacher)
        ..on(
          'POST',
          '/me/scan',
          (_) => home
              ? (403, {'detail': 'You are not on the network of the college'})
              : (
                  200,
                  {
                    'kind': 'left',
                    'at': '2027-01-20T17:04:00',
                    'day': '2027-01-20',
                    'arrived': '2027-01-20T09:52:00',
                    'late': null,
                    'other_phone': false,
                  },
                ),
        );
      await openScan(tester, server, ['MITC:1:2:3']);
      await tap(tester, byKey('see_MITC:1:2:3'));
      expect(find.textContaining('You are not on the network of the college'), findsOneWidget);
      home = false;
      await tap(tester, byKey('scan_again'));
      await tap(tester, byKey('see_MITC:1:2:3'));
      expect(find.text('Left 17:04'), findsOneWidget);
    });

    testWidgets('without a camera (the browser) it says what to do', (tester) async {
      await pumpApp(
        tester,
        saved: teacher,
        server: serverFor(teacher),
        overrides: [scanCameraProvider.overrideWithValue(null)],
      );
      await openTile(tester, 'scan');
      expect(byKey('scan_no_camera'), findsOneWidget);
    });
  });

  testWidgets('My times: the month, "I forgot to scan", and taking it back', (tester) async {
    final server = serverFor(teacher)
      ..on(
        'GET',
        '/me/times',
        (_) => (
          200,
          month(
            [
              day('2026-12-22'),
              day('2026-12-21', {...none, 'may_ask': true}),
              day('2026-12-20', {...none, 'state': 'free'}),
              day('2026-12-18', {...none, 'request': request(9, '2026-12-18')}),
            ],
            {
              'today': day('2027-01-20', {...none, 'state': 'open'}),
              'why_not_scan': null,
            },
          ),
        ),
      )
      ..on('POST', '/me/times/requests', (_) => (201, month([])))
      ..on('POST', '/me/times/requests/9/take-back', (_) => (204, null));
    await pumpApp(tester, saved: teacher, server: server);
    expect(byKey('tile_my_times'), findsNothing); // in the menu of a teacher
    await tap(tester, byKey('menu_button'));
    await tap(tester, byKey('menu_my_times'));
    expect(find.text('Not scanned yet'), findsOneWidget);
    expect(find.text('10:25 to 17:02'), findsOneWidget);
    expect(find.text('Sun 20 Dec'), findsNothing); // a free day without anything

    await tap(tester, byKey('time_ask_2026-12-21'));
    expect(find.text('10:00'), findsOneWidget); // the start of the work stands there
    await tap(tester, byKey('time_save'));
    expect(server.calls('POST', '/me/times/requests'), isEmpty); // the reason is missing
    await tester.enterText(byKey('time_reason'), 'Forgot it at home');
    await tap(tester, byKey('time_save'));
    expect(sent(server, 'POST', '/me/times/requests'), {
      'day': '2026-12-21',
      'arrived': '10:00',
      'left': null,
      'reason': 'Forgot it at home',
    });

    await tap(tester, byKey('time_back_9'));
    expect(server.calls('POST', '/me/times/requests/9/take-back'), hasLength(1));
    await tap(tester, byKey('month_back'));
    expect(server.calls('GET', '/me/times').last.queryParameters, {'month': '2026-11-01'});
  });

  testWidgets('Today: who is here, late and on leave', (tester) async {
    final server = serverFor(hr)
      ..on(
        'GET',
        '/times/today',
        (_) => (
          200,
          {
            'day': '2027-01-20',
            'now': '2027-01-20T10:40:00',
            'since': '2026-12-10',
            'people': [
              person(maya, 'here', {'arrived': '2027-01-20T10:25:00', 'late': 25, 'other_phone': true}),
              person(ram, 'late', {'kind': 'other', 'position': 'Guard'}),
            ],
          },
        ),
      )
      ..on('GET', '/employees/12', (_) => (200, full(maya)))
      ..on('GET', '/employees/12/times', (_) => (200, month([], {'phone': null, 'why_not_correct': null})));
    await pumpApp(tester, saved: hr, server: server, lock: FakeLock(LockAnswer.yes));
    await openTile(tester, 'today');
    expect(find.text('25 min late'), findsOneWidget);
    expect(find.text('Other phone'), findsOneWidget);
    expect(find.text('Not here yet'), findsOneWidget);
    await tap(tester, byKey('today_late'));
    expect(find.text('Maya Gurung'), findsNothing);
    await tap(tester, byKey('today_all'));
    await tester.enterText(byKey('today_search'), 'maya');
    await tester.pumpAndSettle();
    expect(find.text('Ram Thapa'), findsNothing);
    await tap(tester, byKey('today_person_12'));
    expect(byKey('employee_times'), findsOneWidget); // open on Times
  });

  testWidgets('Missing records: confirm, refuse, another time, and a class that was taught', (tester) async {
    const cls = {
      'offering_id': 7,
      'for_day': '2026-12-08',
      'day': '2026-12-08',
      'start': '10:30:00',
      'end': '11:30:00',
      'subject': 'Database',
      'section': 'BIT-N',
    };
    final server = serverFor(hr)
      ..on(
        'GET',
        '/times/missing',
        (_) => (
          200,
          missing({
            'before': 2,
            'asked': [
              {
                'employee': maya,
                'request': request(9, '2026-12-21'),
                'scans': <String>[],
                'may_correct': true,
                'why_not': null,
              },
            ],
            'taken': [
              {
                'employee': maya,
                'kind': 'teacher',
                'day': '2026-12-17',
                'starts': '10:00:00',
                'classes': [cls],
                'may_correct': true,
                'why_not': null,
              },
            ],
            'classes': [
              {
                ...cls,
                'teachers': [maya, ram],
                'until': '2026-12-15',
                'taught': null,
                'may_confirm': true,
                'may_undo': false,
                'why_not': null,
              },
            ],
          }),
        ),
      )
      ..on('POST', '/time-requests/9/answer', (_) => (204, null))
      ..on('PUT', '/employees/12/times/2026-12-21', (_) => (204, null))
      ..on('PUT', '/employees/12/times/2026-12-17', (_) => (204, null))
      ..on('POST', '/classes-taught', (_) => (204, null));
    await pumpApp(tester, saved: hr, server: server, lock: FakeLock(LockAnswer.yes));
    await openTile(tester, 'missing');
    expect(find.textContaining('2 records are still open in the month before'), findsOneWidget);
    await tap(tester, byKey('missing_before'));
    expect(server.calls('GET', '/times/missing').last.queryParameters, {'month': '2026-11-01'});
    await tap(tester, byKey('time_confirm_9'));
    expect(sent(server, 'POST', '/time-requests/9/answer'), {'accept': true, 'answer': null});
    await tap(tester, byKey('time_refuse_9'));
    await tester.enterText(find.byType(TextFormField), 'You were not here');
    await tap(tester, byKey('form_save'));
    expect(sent(server, 'POST', '/time-requests/9/answer'), {'accept': false, 'answer': 'You were not here'});

    await tap(tester, byKey('time_other_9'));
    expect(find.text('10:05'), findsOneWidget);
    await tester.enterText(byKey('time_reason'), 'Seen at 9:55');
    await tap(tester, byKey('time_save'));
    expect(sent(server, 'PUT', '/employees/12/times/2026-12-21'), {
      'arrived': '10:05',
      'left': null,
      'reason': 'Seen at 9:55',
    });

    await tap(tester, byKey('write_12_17'));
    await tap(tester, byKey('time_absent'));
    expect(byKey('time_arrived'), findsNothing);
    await tester.enterText(byKey('time_reason'), 'Was ill');
    await tap(tester, byKey('time_save'));
    expect(sent(server, 'PUT', '/employees/12/times/2026-12-17'), {'absent': true, 'reason': 'Was ill'});

    await tap(tester, byKey('taught_7'));
    await tester.enterText(find.byType(TextFormField), 'The students confirm it');
    await tap(tester, byKey('form_save'));
    expect(server.calls('POST', '/classes-taught'), isEmpty); // who?
    await tap(tester, byKey('taught_by'));
    await tester.tap(find.text('Ram Thapa').last);
    await tester.pumpAndSettle();
    await tap(tester, byKey('form_save'));
    expect(sent(server, 'POST', '/classes-taught'), {
      'offering_id': 7,
      'for_day': '2026-12-08',
      'teacher_id': 31,
      'reason': 'The students confirm it',
    });
  });

  testWidgets('one employee: take back, answer again, a new phone, and other work hours', (tester) async {
    final server = serverFor(hr)
      ..on(
        'GET',
        '/employees',
        (_) => (
          200,
          {
            'employees': [employee(maya)],
            'teachers': 1,
            'others': 0,
            'missing': 0,
          },
        ),
      )
      ..on('GET', '/employees/12', (_) => (200, full(maya)))
      ..on('PATCH', '/employees/12', (_) => (200, full(maya)))
      ..on(
        'GET',
        '/employees/12/times',
        (_) => (
          200,
          month(
            [
              day('2026-12-22', {'typed_by': 'Hira Rai', 'reason': 'Seen at the door', 'may_correct': true}),
              day('2026-12-21', {
                ...none,
                'may_correct': true,
                'request': request(9, '2026-12-21', {'status': 'refused', 'answer': 'Not here'}),
              }),
            ],
            {
              'phone': {'name': 'App on Android', 'since': '2026-12-10'},
              'why_not_correct': null,
            },
          ),
        ),
      )
      ..on('POST', '/employees/12/times/2026-12-22/undo', (_) => (204, null))
      ..on('POST', '/time-requests/9/reopen', (_) => (204, null))
      ..on('DELETE', '/employees/12/phone', (_) => (204, null));
    await pumpApp(tester, saved: hr, server: server, lock: FakeLock(LockAnswer.yes));
    await openTile(tester, 'employees');
    await tap(tester, byKey('employee_12'));
    expect(find.text('10:00 to 17:00'), findsOneWidget);
    await tap(tester, find.text('Times'));
    expect(find.text('Written by Hira Rai: Seen at the door (scanned 10:25, 17:02)'), findsOneWidget);
    expect(find.text('10:05 was not confirmed: Not here'), findsOneWidget);
    await tap(tester, byKey('time_undo_22'));
    expect(server.calls('POST', '/employees/12/times/2026-12-22/undo'), hasLength(1));
    await tap(tester, byKey('time_reopen_9'));
    expect(server.calls('POST', '/time-requests/9/reopen'), hasLength(1));
    await tap(tester, byKey('new_phone'));
    await tap(tester, find.text('Yes, a new phone'));
    expect(server.calls('DELETE', '/employees/12/phone'), hasLength(1));

    await tap(tester, byKey('edit_employee'));
    await tap(tester, byKey('f_work_start'));
    await tester.tap(find.text('OK')); // the time of the clock now
    await tester.pumpAndSettle();
    await tap(tester, byKey('save_employee'));
    final body = sent(server, 'PATCH', '/employees/12');
    expect(body.keys, unorderedEquals(['work_start', 'work_end', 'details'])); // both together
    expect(body['work_end'], '17:00');
  });
}
