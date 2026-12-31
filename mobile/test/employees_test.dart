/// Stage 16: employees and leave. My leave, the pages of HR, the approval, Class control, and the own details.
library;

import 'dart:convert';

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/core/device_lock.dart';
import 'package:mit_college/core/push.dart';
import 'package:mit_college/core/router.dart';
import 'package:mit_college/data/employee_models.dart';
import 'package:mit_college/data/models.dart';
import 'package:mit_college/features/auth/auth_controller.dart';

import 'support.dart';
import 'timetable_test.dart' show byKey, meeting, openTile, week;

Session saved(Role role, {List<String> levels = const [], List<String> rights = const []}) => Session(
  accessToken: 'access-0',
  refreshToken: 'refresh-0',
  expiresAt: farFuture,
  user: AppUser.fromJson({...userJson(role), 'levels': levels, 'rights': rights}),
);
final hr = saved(Role.staff, levels: ['hr']);
final founder = saved(Role.staff, levels: ['founder']);
final manager = saved(Role.staff, levels: ['management'], rights: ['decide_leave']);

const maya = {'id': 12, 'login_id': 'T003', 'full_name': 'Maya Gurung', 'photo_id': null};
const ram = {'id': 31, 'login_id': 'E-1002', 'full_name': 'Ram Thapa', 'photo_id': null};

Map<String, dynamic> balance({double used = 3, double left = 9, double waiting = 0}) => {
  'first': '2027-01-01',
  'last': '2027-12-31',
  'paid': 12.0,
  'paid_used': used,
  'paid_waiting': waiting,
  'paid_left': left,
  'sick': 0.0,
  'sick_used': 0.0,
  'sick_waiting': 0.0,
  'sick_left': 0.0,
  'unpaid': 0.0,
};
Map<String, dynamic> split([double paid = 2, double unpaid = 0]) => {'paid': paid, 'sick': 0.0, 'unpaid': unpaid};
Map<String, dynamic> plan(String kind, double paid, double unpaid) => {
  'kind': kind,
  'days': split(paid, unpaid),
  'enough': kind == 'unpaid' || unpaid == 0,
};
Map<String, dynamic> leave(int id, [Map<String, dynamic> more = const {}]) => {
  'id': id,
  'employee': maya,
  'employee_kind': 'teacher',
  'position': 'Lecturer',
  'part_time': false,
  'status': 'waiting',
  'asked_kind': 'paid',
  'kind': null,
  'first_day': '2027-01-07',
  'last_day': '2027-01-08',
  'part': 'day',
  'days': 2.0,
  'split': split(),
  'reason': 'A wedding at home',
  'sent_late': false,
  'asked_at': '2027-01-02T04:00:00',
  'asked_by': null,
  'extra_reason': null,
  'note': null,
  'checked_by': null,
  'checked_at': null,
  'answer': null,
  'answered_by': null,
  'answered_at': null,
  'may_take_back': false,
  'may_check': false,
  'may_undo_check': false,
  'may_answer': false,
  'why_not_answer': null,
  'may_undo_answer': false,
  'balances': [balance()],
  'plans': [plan('paid', 2, 0), plan('unpaid', 0, 2)],
  'classes': <Object>[],
  ...more,
};
const checked = {'status': 'sent', 'kind': 'paid', 'checked_by': 'Gita Office', 'checked_at': '2027-01-02T05:00:00'};

Map<String, dynamic> employee(Map<String, dynamic> who, [Map<String, dynamic> more = const {}]) => {
  ...who,
  'kind': 'teacher',
  'position': 'Lecturer',
  'department': null,
  'program': 'BIT',
  'part_time': false,
  'phone': null,
  'email': null,
  'state': 'working',
  'last_day': null,
  'is_active': true,
  'waits_for_login': false,
  'missing': <String>[],
  ...more,
};
const details = [
  {
    'key': 'contact',
    'title': 'Contact',
    'fields': [
      {'key': 'phone', 'label': 'Phone', 'kind': 'text', 'value': '9800000000', 'max': 20, 'options': <String>[]},
      {'key': 'pan', 'label': 'PAN', 'kind': 'text', 'value': null, 'max': 20, 'options': <String>[]},
    ],
  },
];
Map<String, dynamic> full(Map<String, dynamic> who, [Map<String, dynamic> more = const {}]) => {
  ...employee(who),
  'details': details,
  'department_id': null,
  'program_id': 1,
  'weekdays': null,
  'usual_weekdays': [7, 1, 2, 3, 4, 5],
  'work_start': null,
  'work_end': null,
  'usual_start': '10:00:00',
  'usual_end': '17:00:00',
  'first_day': '2025-01-05',
  'paid_days': null,
  'college_paid_days': 12.0,
  'left_reason': null,
  'classes': <Object>[],
  'tabs': ['overview', 'timetable', 'times', 'leave'],
  'may_change': true,
  'why_not_leave': null,
  'may_give_password': true,
  ...more,
};
Map<String, dynamic> list(List<Object> rows) => {
  'employees': rows,
  'total': rows.length,
  'teachers': 1,
  'others': 1,
  'missing': 1,
};
const employeeChoices = {
  'departments': [
    {'id': 5, 'name': 'Accounts', 'people': 2},
  ],
  'programs': [
    {'id': 1, 'code': 'BIT', 'name': 'Bachelor of IT'},
  ],
  'usual_weekdays': [7, 1, 2, 3, 4, 5],
  'usual_start': '10:00:00',
  'usual_end': '17:00:00',
  'details': details,
  'college_paid_days': 12.0,
};
Map<String, dynamic> count({double days = 1, List<Object>? plans, int classes = 0, String? problem}) => {
  'days': days,
  'dates': <String>[],
  'plans': plans ?? [plan('paid', days, 0), plan('unpaid', 0, days)],
  'classes': classes,
  'late': false,
  'problem': problem,
};
Map<String, dynamic> board({
  List<Object> check = const [],
  List<Object> now = const [],
  List<Object> sent = const [],
}) => {'check': check, 'now': now, 'coming': <Object>[], 'sent': sent};
Map<String, dynamic> mine({List<Object> leaves = const [], bool partTime = false}) => {
  'part_time': partTime,
  'kinds': partTime ? <String>[] : ['paid', 'unpaid'],
  'balance': partTime ? null : balance(),
  'leaves': leaves,
  'why_not_ask': null,
};

FakeServer serverFor(Session s) => FakeServer()
  ..on('GET', '/me', (_) => (200, s.user.toJson()))
  ..on('GET', '/employees/choices', (_) => (200, employeeChoices))
  ..on('GET', '/leave-approvals', (_) => (200, <Object>[]));

Future<void> open(WidgetTester tester, Session s, FakeServer server) =>
    pumpApp(tester, saved: s, server: server, lock: FakeLock(LockAnswer.yes));

/// Scrolls to it first, also when the list has not built it yet, and waits until the message below is gone.
Future<void> tap(WidgetTester tester, Finder f) async {
  if (find.byType(SnackBar).evaluate().isNotEmpty) {
    await tester.pump(const Duration(seconds: 6));
    await tester.pumpAndSettle();
  }
  if (f.evaluate().isEmpty) await tester.scrollUntilVisible(f, 150, scrollable: find.byType(Scrollable).last);
  await tester.ensureVisible(f);
  await tester.pumpAndSettle();
  await tester.tap(f);
  await tester.pumpAndSettle();
}

/// What the app sent last to this address.
Map<String, dynamic> sent(FakeServer server, String method, String path) {
  final data = server.calls(method, path).last.data;
  return (data is String ? jsonDecode(data) : data) as Map<String, dynamic>;
}

void main() {
  group('who can open what', () {
    String? go(Session s, String page) => redirectFor(LoggedIn(s), page);
    final student = saved(Role.student), teacher = saved(Role.teacher), admin = saved(Role.admin);
    final desk = saved(Role.staff, levels: ['reception']);
    final looks = saved(Role.staff, levels: ['management'], rights: ['see_employees']);

    test('the own pages: everybody who works here', () {
      for (final s in [teacher, admin, desk, hr, manager]) {
        expect(go(s, '/my-leave'), isNull);
        expect(go(s, '/profile/work'), isNull);
      }
      expect(go(founder, '/my-leave'), '/'); // the founder does not ask for leave
      expect(go(student, '/my-leave'), '/');
      expect(go(student, '/profile/work'), '/');
    });

    test('employees: HR works, others look, the admin opens teachers', () {
      for (final s in [hr, founder, looks]) {
        expect(go(s, '/office/employees'), isNull);
      }
      expect(go(admin, '/office/employees'), '/');
      expect(go(admin, '/office/employees/12'), isNull);
      expect(go(hr, '/office/employees/new'), isNull);
      for (final s in [founder, looks, admin]) {
        expect(go(s, '/office/employees/new'), '/');
        expect(go(s, '/office/employees/12/edit'), '/');
      }
      for (final s in [student, teacher, desk, manager]) {
        expect(go(s, '/office/employees'), '/');
        expect(go(s, '/office/employees/12'), '/');
      }
    });

    test('leave: HR checks, the founder and this tick answer', () {
      expect(go(hr, '/office/leave/3'), isNull);
      expect(go(founder, '/office/leave'), isNull);
      expect(go(hr, '/office/leave-approvals'), '/');
      for (final s in [founder, manager]) {
        expect(go(s, '/office/leave-approvals/3'), isNull);
      }
      for (final s in [student, teacher, admin, desk, looks, manager]) {
        expect(go(s, '/office/leave'), '/');
      }
      expect(go(manager, '/office/approvals'), '/office/leave-approvals'); // the tile Approvals
      expect(go(manager, '/office/approvals/4'), '/');
      expect(go(founder, '/office/approvals'), isNull);
    });

    test('a notification opens its page, and the page takes it away', () {
      String? to(Map<String, dynamic> data) => routeForPush(data, Role.staff);
      expect(to({'type': 'leave_check', 'leave_id': '3'}), '/office/leave/3');
      expect(to({'type': 'leave_approval', 'leave_id': '3'}), '/office/leave-approvals/3');
      expect(to({'type': 'my_leave', 'leave_id': '3'}), '/my-leave');
      expect(to({'type': 'leave_classes', 'leave_id': '3'}), '/office/class-control');
      expect(to({'type': 'teacher_left', 'employee_id': '12'}), '/office/employees/12');
      expect(pageForBell('/office/leave/3'), ('leave', 3));
      expect(pageForBell('/office/leave-approvals/3'), ('leave_approvals', 3));
      expect(pageForBell('/my-leave'), ('my_leave', null));
      expect(pageForBell('/office/class-control'), ('class_control', null));
      expect(pageForBell('/office/employees/12'), ('employee', 12));
      expect(pageForBell('/office/employees'), isNull);
    });

    test('words', () {
      expect(weekdaysText([7, 1, 2, 3, 4, 5]), 'Sun to Fri');
      expect(weekdaysText([1, 3]), 'Mon, Wed');
      expect(leaveDays(0.5), '0.5 leave day');
      expect(leaveDays(2.5), '2.5 leave days');
      expect(leaveDates(DateTime(2027, 1, 7), DateTime(2027, 1, 7), 'first'), 'Thu 7 Jan 2027, first half');
    });
  });

  group('my leave', () {
    testWidgets('a teacher finds it in the menu; the home screen keeps its design', (tester) async {
      final s = saved(Role.teacher);
      await open(tester, s, serverFor(s)..on('GET', '/me/leave', (_) => (200, mine())));
      expect(byKey('tile_my_leave'), findsNothing);
      await tap(tester, byKey('menu_button'));
      await tap(tester, byKey('menu_my_leave'));
      expect(byKey('leave_balance'), findsOneWidget);
      expect(find.text('9'), findsOneWidget); // days left
    });

    testWidgets('ask: the server counts the days, then it is sent', (tester) async {
      final s = saved(Role.staff);
      final server = serverFor(s)
        ..on('GET', '/me/leave', (_) => (200, mine()))
        ..on('POST', '/me/leave/preview', (_) => (200, count(classes: 2)))
        ..on('POST', '/me/leave', (_) => (201, mine(leaves: [leave(3)])));
      await open(tester, s, server);
      await openTile(tester, 'my_leave');
      await tap(tester, byKey('ask_leave'));
      expect(find.textContaining('1 leave day.'), findsOneWidget);
      expect(find.textContaining('2 classes need another teacher'), findsOneWidget);
      await tap(tester, byKey('leave_send'));
      expect(server.calls('POST', '/me/leave'), isEmpty); // no kind, no reason
      await tester.pump(const Duration(seconds: 5));
      await tap(tester, byKey('kind_paid'));
      await tester.enterText(byKey('leave_reason'), 'A wedding at home');
      await tap(tester, byKey('leave_send'));
      final body = sent(server, 'POST', '/me/leave');
      expect(body['kind'], 'paid');
      expect(body['reason'], 'A wedding at home');
      expect(body['part'], 'day');
      expect(body.containsKey('employee_id'), isFalse);
      expect(byKey('my_leave'), findsOneWidget); // back on the list
    });

    testWidgets('half a day, and a problem closes the button', (tester) async {
      final s = saved(Role.staff);
      final server = serverFor(s)
        ..on('GET', '/me/leave', (_) => (200, mine()))
        ..on('POST', '/me/leave/preview', (_) => (200, count(days: 0, plans: [], problem: 'These are free days')));
      await open(tester, s, server);
      await openTile(tester, 'my_leave');
      await tap(tester, byKey('ask_leave'));
      expect(find.text('These are free days.'), findsOneWidget);
      expect(tester.widget<FilledButton>(byKey('leave_send')).onPressed, isNull);
      await tap(tester, find.text('First half'));
      expect(byKey('leave_last'), findsNothing);
      await tester.pump(const Duration(milliseconds: 300));
      expect(sent(server, 'POST', '/me/leave/preview')['part'], 'first');
    });

    testWidgets('the answer is shown, and it can be taken back', (tester) async {
      final s = saved(Role.staff);
      final server = serverFor(s)
        ..on(
          'GET',
          '/me/leave',
          (_) => (
            200,
            mine(
              leaves: [
                leave(3, {
                  ...checked,
                  'status': 'approved',
                  'answer': 'Enjoy',
                  'answered_by': 'Hari Founder',
                  'answered_at': '2027-01-03T05:00:00',
                  'may_take_back': true,
                }),
              ],
            ),
          ),
        )
        ..on('POST', '/me/leave/3/take-back', (_) => (200, mine()));
      await open(tester, s, server);
      await openTile(tester, 'my_leave');
      expect(find.text('Answer of Hari Founder: Enjoy'), findsOneWidget);
      await tap(tester, byKey('take_back_3'));
      await tap(tester, byKey('confirm_yes'));
      expect(server.calls('POST', '/me/leave/3/take-back'), hasLength(1));
    });

    testWidgets('part time: no paid days, no kind', (tester) async {
      final s = saved(Role.staff);
      final server = serverFor(s)
        ..on('GET', '/me/leave', (_) => (200, mine(partTime: true)))
        ..on('POST', '/me/leave/preview', (_) => (200, count(plans: [])))
        ..on('POST', '/me/leave', (_) => (201, mine(partTime: true)));
      await open(tester, s, server);
      await openTile(tester, 'my_leave');
      expect(byKey('leave_balance'), findsNothing);
      await tap(tester, byKey('ask_leave'));
      expect(find.text('Kind of leave'), findsNothing);
      await tester.enterText(byKey('leave_reason'), 'An exam');
      await tap(tester, byKey('leave_send'));
      expect(sent(server, 'POST', '/me/leave')['kind'], isNull);
    });
  });

  group('HR', () {
    testWidgets('no paid days left: with deduction is chosen, more needs a reason', (tester) async {
      final waiting = leave(3, {
        'may_check': true,
        'balances': [balance(used: 12, left: 0)],
        'plans': [plan('paid', 0, 2), plan('unpaid', 0, 2)],
      });
      final server = serverFor(hr)
        ..on('GET', '/leave', (_) => (200, board(check: [waiting])))
        ..on('GET', '/leave/3', (_) => (200, waiting))
        ..on('POST', '/leave/3/send', (_) => (200, leave(3, checked)));
      await open(tester, hr, server);
      await openTile(tester, 'leave');
      await tap(tester, byKey('leave_3'));
      await tester.scrollUntilVisible(byKey('leave_send_on'), 200, scrollable: find.byType(Scrollable).last);
      expect(find.textContaining('need a reason'), findsNothing); // with deduction
      expect(find.text('Refuse'), findsNothing); // HR does not refuse
      await tap(tester, byKey('kind_paid'));
      expect(find.textContaining('All 12 paid days are used'), findsOneWidget);
      await tap(tester, byKey('leave_send_on'));
      expect(server.calls('POST', '/leave/3/send'), isEmpty);
      await tester.pump(const Duration(seconds: 5));
      await tester.enterText(byKey('leave_extra'), 'Worked on holidays');
      await tap(tester, byKey('leave_send_on'));
      expect(sent(server, 'POST', '/leave/3/send'), {
        'kind': 'paid',
        'extra_reason': 'Worked on holidays',
        'note': null,
      });
    });

    testWidgets('writes a leave for somebody', (tester) async {
      final server = serverFor(hr)
        ..on('GET', '/leave', (_) => (200, board()))
        ..on('GET', '/employees', (_) => (200, list([employee(maya)])))
        ..on('POST', '/employees/12/leave/preview', (_) => (200, count()))
        ..on('POST', '/leave', (_) => (201, leave(4, checked)));
      await open(tester, hr, server);
      await openTile(tester, 'leave');
      await tap(tester, byKey('write_leave'));
      await tap(tester, byKey('employee_12'));
      expect(find.textContaining('For Maya Gurung'), findsOneWidget);
      await tap(tester, byKey('kind_unpaid'));
      await tester.enterText(byKey('leave_reason'), 'Called in ill');
      await tap(tester, byKey('leave_send'));
      final body = sent(server, 'POST', '/leave');
      expect((body['employee_id'], body['kind'], body['reason']), (12, 'unpaid', 'Called in ill'));
    });

    testWidgets('the list, its filters, and a new employee with the first password', (tester) async {
      final server = serverFor(hr)
        ..on(
          'GET',
          '/employees',
          (r) => (
            200,
            list([
              r.queryParameters['kind'] == 'other'
                  ? employee(ram, {
                      'kind': 'other',
                      'position': 'Guard',
                      'program': null,
                      'missing': ['PAN'],
                    })
                  : employee(maya),
            ]),
          ),
        )
        ..on(
          'POST',
          '/employees',
          (_) => (
            201,
            {
              'employee': full(ram),
              'temporary_password': 'Abc-123-xyz',
              'temporary_password_expires_at': '2027-01-09T00:00:00',
            },
          ),
        );
      await open(tester, hr, server);
      await openTile(tester, 'employees');
      expect(byKey('employee_12'), findsOneWidget);
      await tap(tester, find.textContaining('Others'));
      expect(byKey('employee_31'), findsOneWidget);
      await tap(tester, byKey('show_missing'));
      expect(find.text('Missing: PAN'), findsOneWidget);
      expect(server.calls('GET', '/employees').last.queryParameters['show'], 'missing');

      await tap(tester, byKey('add_employee'));
      await tap(tester, byKey('save_employee'));
      expect(find.text('Choose the kind'), findsOneWidget);
      expect(find.text('Please fill this in'), findsOneWidget);
      await tap(tester, find.text('Other employee'));
      await tester.enterText(byKey('f_name'), 'Ram Thapa');
      await tap(tester, byKey('weekday_1'));
      await tap(tester, byKey('save_employee'));
      final body = sent(server, 'POST', '/employees');
      expect((body['kind'], body['full_name'], body['program_id']), ('other', 'Ram Thapa', null));
      expect(body['weekdays'], [1]);
      expect(find.text('Abc-123-xyz'), findsOneWidget);
    });

    testWidgets('one employee: week, leave, change only what is new, left the college', (tester) async {
      final server = serverFor(hr)
        ..on('GET', '/employees', (_) => (200, list([employee(maya)])))
        ..on('GET', '/employees/12', (_) => (200, full(maya)))
        ..on('GET', '/employees/12/timetable', (_) => (200, week([meeting('2026-12-30')])))
        ..on(
          'GET',
          '/employees/12/leave',
          (_) => (
            200,
            {
              'part_time': false,
              'balance': balance(),
              'leaves': [leave(3, checked)],
            },
          ),
        )
        ..on('PATCH', '/employees/12', (_) => (200, full(maya)))
        ..on('GET', '/employees/12/leaving', (_) => (200, {'closes_now': false, 'classes': <Object>[]}))
        ..on('POST', '/employees/12/left', (_) => (200, full(maya)));
      await open(tester, hr, server);
      await openTile(tester, 'employees');
      await tap(tester, byKey('employee_12'));
      expect(find.text('Sun to Fri'), findsOneWidget);
      await tap(tester, find.text('Timetable'));
      expect(find.text('Database'), findsOneWidget);
      await tap(tester, find.descendant(of: byKey('employee_tabs'), matching: find.text('Leave')));
      expect(byKey('leave_balance'), findsOneWidget);
      expect(find.text('Waiting for approval'), findsOneWidget);

      await tap(tester, byKey('edit_employee'));
      await tester.enterText(byKey('f_position'), 'Senior lecturer');
      await tester.pumpAndSettle(); // the page moves to the box that is typed in
      await tap(tester, byKey('save_employee'));
      expect(sent(server, 'PATCH', '/employees/12'), {'position': 'Senior lecturer', 'details': <String, Object?>{}});

      await tap(tester, byKey('employee_menu'));
      await tap(tester, byKey('menu_left'));
      await tap(tester, byKey('left_save'));
      expect(server.calls('POST', '/employees/12/left'), isEmpty); // the reason is missing
      await tester.pump(const Duration(seconds: 5));
      await tester.enterText(byKey('left_reason'), 'Another job');
      await tap(tester, byKey('left_save'));
      expect(sent(server, 'POST', '/employees/12/left')['reason'], 'Another job');
    });

    testWidgets('departments', (tester) async {
      final server = serverFor(hr)
        ..on('GET', '/employees', (_) => (200, list([])))
        ..on('GET', '/departments', (_) => (200, employeeChoices['departments']))
        ..on('PUT', '/departments', (_) => (200, <Object>[]));
      await open(tester, hr, server);
      await openTile(tester, 'employees');
      await tap(tester, byKey('employees_menu'));
      await tap(tester, byKey('menu_departments'));
      await tap(tester, byKey('department_add'));
      await tester.enterText(byKey('department_name_1'), 'Security');
      await tap(tester, byKey('departments_save'));
      expect(sent(server, 'PUT', '/departments'), {
        'departments': [
          {'id': 5, 'name': 'Accounts'},
          {'id': null, 'name': 'Security'},
        ],
      });
    });
  });

  group('the approval', () {
    testWidgets('home shows what waits; refusing needs a reason', (tester) async {
      final waiting = leave(3, {...checked, 'may_answer': true, 'note': 'Exam week is over'});
      final server = serverFor(manager)
        ..on('GET', '/leave-approvals', (_) => (200, [waiting]))
        ..on('GET', '/leave-approvals/3', (_) => (200, waiting))
        ..on('POST', '/leave-approvals/3/decision', (_) => (200, waiting));
      await open(tester, manager, server);
      expect(byKey('leave_waiting'), findsOneWidget);
      await tap(tester, byKey('leave_3'));
      expect(find.textContaining('Exam week is over'), findsOneWidget);
      await tap(tester, byKey('leave_refuse'));
      await tap(tester, byKey('form_save'));
      expect(server.calls('POST', '/leave-approvals/3/decision'), isEmpty);
      await tester.enterText(byKey('box_answer'), 'Too many are away');
      await tap(tester, byKey('form_save'));
      expect(sent(server, 'POST', '/leave-approvals/3/decision'), {'approve': false, 'answer': 'Too many are away'});
    });

    testWidgets('the tile Approvals of who answers only leave; correct the days and take back', (tester) async {
      final answered = leave(3, {
        ...checked,
        'status': 'approved',
        'answered_by': 'Hari Founder',
        'answered_at': '2027-01-03T05:00:00',
        'may_undo_answer': true,
      });
      final server = serverFor(manager)
        ..on('GET', '/leave-approvals', (r) => (200, r.queryParameters['answered'] == true ? [answered] : <Object>[]))
        ..on('GET', '/leave-approvals/3', (_) => (200, answered))
        ..on('POST', '/leave-approvals/3/days', (_) => (200, answered))
        ..on('POST', '/leave-approvals/3/undo', (_) => (200, answered));
      await open(tester, manager, server);
      await openTile(tester, 'approvals');
      expect(byKey('approvals_kind'), findsNothing); // no requests of students
      await tap(tester, find.text('Answered'));
      await tap(tester, byKey('leave_3'));
      await tap(tester, byKey('leave_days'));
      await tap(tester, find.text('First half'));
      await tap(tester, byKey('save_days'));
      expect(sent(server, 'POST', '/leave-approvals/3/days'), {
        'first_day': '2027-01-07',
        'last_day': '2027-01-07',
        'part': 'first',
      });
      await tap(tester, byKey('leave_answer_back'));
      await tap(tester, byKey('confirm_yes'));
      expect(server.calls('POST', '/leave-approvals/3/undo'), hasLength(1));
    });
  });

  testWidgets('Class control: one touch chooses the classes of a teacher on leave', (tester) async {
    final admin = saved(Role.admin);
    final away = meeting('2026-12-30', {'leave': 'waiting'});
    Map<String, dynamic> day(String d, List<Object> classes) => {
      'day': d,
      'today': '2026-12-29',
      'holiday': null,
      'classes': classes,
    };
    final server = serverFor(admin)
      ..on(
        'GET',
        '/class-control/record',
        (_) => (200, {'waiting': <Object>[], 'decisions': <Object>[], 'more': false}),
      )
      ..on(
        'GET',
        '/class-control',
        (r) => (200, r.queryParameters['day'] == '2026-12-30' ? day('2026-12-30', [away]) : day('2026-12-29', [])),
      )
      ..on(
        'GET',
        '/class-control/leaves',
        (_) => (
          200,
          [
            {
              'leave_id': 3,
              'teacher': userJson(Role.teacher)..['photo_id'] = null,
              'first_day': '2026-12-30',
              'last_day': '2026-12-30',
              'part': 'day',
              'confirmed': false,
              'classes': [away],
            },
          ],
        ),
      )
      ..on('POST', '/class-control/free-days', (_) => (200, <Object>[]))
      ..on(
        'POST',
        '/class-control/free-teachers',
        (_) => (
          200,
          [
            {'teacher': maya, 'busy': 'Asked for leave on this day'},
          ],
        ),
      );
    await open(tester, admin, server);
    await openTile(tester, 'control');
    expect(find.text('Leave not confirmed'), findsOneWidget);
    await tap(tester, byKey('away_3_2026-12-30'));
    expect(find.text('1 class chosen, next'), findsOneWidget);
    await tap(tester, byKey('control_next'));
    expect(byKey('decide_teacher'), findsOneWidget); // another teacher takes it: already chosen
    await tap(tester, byKey('decide_teacher'));
    expect(find.text('Maya Gurung, asked for leave on this day'), findsWidgets);
  });

  testWidgets('my details: I change my phone, HR the rest', (tester) async {
    final s = saved(Role.teacher);
    final server = serverFor(s)
      ..on(
        'GET',
        '/me/employee',
        (_) => (
          200,
          {
            'details': details,
            'may_change': ['phone'],
            'position': 'Lecturer',
            'department': null,
            'program': 'BIT',
            'part_time': true,
            'weekdays': [1, 3],
            'first_day': null,
            'last_day': null,
          },
        ),
      )
      ..on('PUT', '/me/employee', (_) => (200, <String, Object>{}));
    await open(tester, s, server);
    await tap(tester, byKey('avatar'));
    await tap(tester, byKey('my_work_link'));
    expect(find.text('Part time'), findsOneWidget);
    expect(find.text('Mon, Wed'), findsOneWidget);
    await tap(tester, byKey('edit_my_work'));
    await tap(tester, find.text('Contact'));
    expect(find.text('PAN'), findsNothing);
    await tester.enterText(find.byType(TextFormField).first, '9811111111');
    await tap(tester, byKey('save_my_work'));
    expect(sent(server, 'PUT', '/me/employee'), {
      'details': {'phone': '9811111111'},
    });
  });
}
