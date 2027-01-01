/// Stage 18: salary. My salary, the list of HR, the approvals, and the tab Salary of one employee.
library;

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/core/push.dart';
import 'package:mit_college/core/router.dart';
import 'package:mit_college/data/models.dart';
import 'package:mit_college/data/salary_models.dart';
import 'package:mit_college/features/admin/admin_common.dart';
import 'package:mit_college/features/auth/auth_controller.dart';

import 'employees_test.dart' show employee, founder, full, hr, manager, maya, open, ram, saved, sent, serverFor, tap;
import 'support.dart';
import 'timetable_test.dart' show byKey, openTile;

Map<String, dynamic> salary(Map<String, dynamic> who, [Map<String, dynamic> more = const {}]) => {
  'employee': who,
  'kind': 'teacher',
  'position': 'Lecturer',
  'department': null,
  'slip_id': null,
  'month': '2026-11-01',
  'state': 'ready',
  'pay_kind': 'month',
  'lines': [
    {'key': 'base', 'kind': 'base', 'name': 'Monthly salary', 'amount': 40000.0, 'note': null, 'details': <Object>[]},
    {
      'key': 'leave',
      'kind': 'leave',
      'name': 'Leave with deduction',
      'amount': -1333.33,
      'note': '1 day',
      'details': [
        {'day': '2026-11-12', 'text': 'A day at home'},
      ],
    },
  ],
  'tax': 0.0,
  'total': 38666.67,
  'carry': 0.0,
  'open': <Object>[],
  'special': <String>[],
  'choices': <Object>[],
  'questions': <Object>[],
  'sent_by': null,
  'sent_at': null,
  'agreed_by': null,
  'agreed_at': null,
  'paid_on': null,
  'may_send': false,
  'may_take_back': false,
  'may_pay': false,
  'may_undo_paid': false,
  'may_agree': false,
  'why_not_agree': null,
  'may_undo_agree': false,
  ...more,
};
Map<String, dynamic> list(List<Object> people, {bool hr = true}) => {
  'month': '2026-11-01',
  'over': true,
  'people': people,
  'may_prepare': hr,
  'may_download': hr,
};
Map<String, dynamic> question(int id, [Map<String, dynamic> more = const {}]) => {
  'id': id,
  'of_employee': true,
  'question': 'Why no transport?',
  'asked_by': 'Maya Gurung',
  'asked_at': '2026-12-03T04:00:00',
  'answer': null,
  'answered_by': null,
  'answered_at': null,
  ...more,
};
Map<String, dynamic> salaryOf([Map<String, dynamic> more = const {}]) => {
  'employee': maya,
  'pay_kind': 'class',
  'terms': [
    {
      'id': 3,
      'from_month': '2026-01-01',
      'pay_kind': 'class',
      'amount': 500.0,
      'rates': [
        {'subject_id': 9, 'subject': 'Python', 'amount': 650.0},
      ],
      'may_delete': false,
    },
  ],
  'fixed': [
    {
      'id': 8,
      'kind': 'add',
      'name': 'Transport',
      'amount': 2000.0,
      'first_month': '2026-01-01',
      'last_month': null,
      'may_delete': false,
    },
  ],
  'account': null,
  'shows_account': true,
  'months': <Object>[],
  'sent_until': '2026-11-01',
  'subjects': [
    {'id': 9, 'name': 'Python', 'code': 'PY1'},
    {'id': 10, 'name': 'Networks', 'code': 'NE1'},
  ],
  'why_not_change': null,
  ...more,
};
const bank = {'bank': 'Nabil Bank', 'account_name': 'Maya Gurung', 'account_number': '0012'};
const ready = {'may_send': true};
final pays = saved(Role.staff, levels: ['management'], rights: ['decide_salaries']);

class SavedFiles extends DeviceFileAccess {
  final names = <String>[];
  @override
  Future<bool> saveBytes(String fileName, List<int> bytes, String mimeType) async {
    names.add(fileName);
    return true;
  }
}

/// Chooses [text] in the box [key].
Future<void> choose(WidgetTester tester, String key, String text) async {
  await tap(tester, byKey(key));
  await tester.tap(find.text(text).last);
  await tester.pumpAndSettle();
}

void main() {
  test('who can open what', () {
    String? go(Session s, String page) => redirectFor(LoggedIn(s), page);
    final looks = saved(Role.staff, levels: ['management'], rights: ['see_salaries']);
    final both = saved(Role.staff, levels: ['hr', 'management'], rights: ['decide_salaries']);
    final teacher = saved(Role.teacher), admin = saved(Role.admin), desk = saved(Role.staff, levels: ['reception']);
    for (final s in [teacher, admin, desk, hr, manager]) {
      expect(go(s, '/my-salary'), isNull);
    }
    for (final s in [founder, saved(Role.student)]) {
      expect(go(s, '/my-salary'), '/');
    }
    for (final s in [hr, founder, looks, both]) {
      expect(go(s, '/office/salary'), isNull);
    }
    for (final s in [teacher, admin, desk, manager, pays, saved(Role.student)]) {
      expect(go(s, '/office/salary'), '/');
    }
    for (final s in [founder, pays]) {
      expect(go(s, '/office/salary-approvals'), isNull);
    }
    // HR makes the list, so HR never agrees to it
    for (final s in [hr, both, looks, teacher, admin, manager]) {
      expect(go(s, '/office/salary-approvals'), '/');
    }
    expect(go(pays, '/office/approvals'), '/office/salary-approvals'); // the tile Approvals
    expect(pays.user.seesChanges, isTrue);
  });

  test('a notification opens its page, and the page takes it away', () {
    String? to(Map<String, dynamic> data) => routeForPush(data, Role.staff);
    expect(to({'type': 'my_salary'}), '/my-salary');
    expect(to({'type': 'salary_approval'}), '/office/salary-approvals');
    expect(to({'type': 'salary_hr', 'month': '2026-11-01'}), '/office/salary?month=2026-11-01');
    expect(to({'type': 'salary_hr'}), '/office/salary');
    expect(to({'type': 'salary_question', 'month': '2026-11-01'}), '/office/salary?show=questions');
    expect(pageForBell('/my-salary'), ('my_salary', null));
    expect(pageForBell('/office/salary'), ('salary', null));
    expect(pageForBell('/office/salary-approvals'), ('salary_approvals', null));
  });

  test('money as in Nepal, and what a person types', () {
    expect(
      [money(0), money(950.5), money(1000), money(150000), money(-1333.33), money(12345678.9), money(-0.001)],
      ['0.00', '950.50', '1,000.00', '1,50,000.00', '-1,333.33', '1,23,45,678.90', '0.00'],
    );
    expect([amountFrom('1,50,000.5'), amountFrom(' 500 '), amountFrom('0')], [150000.5, 500, 0]);
    expect([amountFrom('-5'), amountFrom('5.123'), amountFrom('abc'), amountFrom('')], everyElement(isNull));
    expect([amountText(40000), amountText(500.5)], ['40000', '500.50']);
    expect(
      together([
        SalaryPerson(salary(maya, {'total': 0.1})),
        SalaryPerson(salary(ram, {'total': 0.2})),
      ]),
      0.3,
    );
  });

  group('my salary', () {
    final paid = salary(maya, {'slip_id': 5, 'state': 'paid', 'paid_on': '2026-12-02'});

    testWidgets('a teacher finds it in the menu, sees the lines, saves the slip', (tester) async {
      final s = saved(Role.teacher), files = SavedFiles();
      final server = serverFor(s)
        ..on(
          'GET',
          '/me/salary',
          (_) => (
            200,
            {
              'account': bank,
              'months': [paid],
            },
          ),
        )
        ..on('GET', '/me/salary/5/pdf', (_) => (200, [37, 80, 68, 70]));
      await pumpApp(tester, saved: s, server: server, overrides: [fileAccessProvider.overrideWithValue(files)]);
      expect(byKey('tile_my_salary'), findsNothing); // the home screen of teachers keeps its design
      await tap(tester, byKey('menu_button'));
      await tap(tester, byKey('menu_my_salary'));
      expect(find.text('Rs 38,666.67'), findsNWidgets(2));
      expect(find.textContaining('A day at home'), findsNothing);
      await tap(tester, byKey('line_leave'));
      expect(find.textContaining('A day at home'), findsOneWidget);
      await tap(tester, byKey('slip_5'));
      expect(files.names, ['salary_2026-11_T003.pdf']);
      await tester.ensureVisible(byKey('my_account'));
      expect(find.text('Nabil Bank'), findsOneWidget);
    });

    testWidgets('asks HR, and can take the question back', (tester) async {
      final s = saved(Role.staff);
      var asked = false;
      final server = serverFor(s)
        ..on(
          'GET',
          '/me/salary',
          (_) => (
            200,
            {
              'account': null,
              'months': [
                {
                  ...paid,
                  'questions': [if (asked) question(7)],
                },
              ],
            },
          ),
        )
        ..on('POST', '/me/salary/5/questions', (_) {
          asked = true;
          return (200, <String, dynamic>{});
        })
        ..on('DELETE', '/me/salary/questions/7', (_) {
          asked = false;
          return (204, null);
        });
      await open(tester, s, server);
      await openTile(tester, 'my_salary');
      expect(find.text('No bank account is written. Please tell HR.'), findsOneWidget);
      await tap(tester, byKey('ask_5'));
      await tester.enterText(byKey('box_text'), 'Why no transport?');
      await tester.tap(byKey('form_save'));
      await tester.pumpAndSettle();
      expect(sent(server, 'POST', '/me/salary/5/questions'), {'question': 'Why no transport?'});
      expect(byKey('ask_5'), findsNothing); // one question at a time
      await tap(tester, byKey('question_back_7'));
      expect(byKey('ask_5'), findsOneWidget);
    });
  });

  group('the list of HR', () {
    Future<FakeServer> openList(WidgetTester tester, Session s, Map<String, dynamic> month) async {
      final server = serverFor(s)
        ..on('GET', '/salaries', (_) => (200, month))
        ..on('GET', '/salaries/questions', (_) => (200, <Object>[]))
        ..on('GET', '/salary-approvals', (_) => (200, <Object>[]));
      for (final path in ['send', 'take-back', 'paid', 'paid/undo', 'teacher', 'lines', 'questions/7/answer']) {
        server.on('POST', '/salaries/$path', (_) => (204, null));
      }
      await open(tester, s, server);
      await openTile(tester, 'salary');
      return server;
    }

    testWidgets('sends who is ready; somebody can be taken out', (tester) async {
      final server = await openList(tester, hr, list([salary(maya, ready), salary(ram, ready)]));
      await tap(tester, byKey('salary_ready'));
      expect(find.text('2 people, Rs 77,333.34'), findsOneWidget);
      await tap(tester, byKey('tick_31'));
      await tester.tap(byKey('send_all'));
      await tester.pumpAndSettle();
      expect(server.calls('POST', '/salaries/send'), isEmpty); // asks first
      await tester.tap(find.widgetWithText(FilledButton, 'Send').last);
      await tester.pumpAndSettle();
      expect(sent(server, 'POST', '/salaries/send'), {
        'month': '2026-11-01',
        'user_ids': [12],
        'total': 38666.67,
      });
    });

    testWidgets('one person with an open question: where to answer, and send anyway', (tester) async {
      final server = await openList(
        tester,
        hr,
        list([
          salary(maya, {
            ...ready,
            'state': 'open',
            'open': [
              {
                'kind': 'scan',
                'text': '1 day without a scan',
                'days': ['2026-11-03'],
                'must': false,
              },
            ],
          }),
        ]),
      );
      server.on(
        'GET',
        '/times/missing',
        (_) => (
          200,
          {
            'month': '2026-11-01',
            'since': '2026-11-01',
            for (final k in ['asked', 'no_scan', 'taken', 'classes']) k: <Object>[],
            'before': 0,
          },
        ),
      );
      await tap(tester, byKey('salary_person_12'));
      await tap(tester, byKey('open_scan'));
      expect(server.calls('GET', '/times/missing').last.queryParameters['month'], '2026-11-01');
      await tester.pageBack();
      await tester.pumpAndSettle();
      await tap(tester, byKey('send_one'));
      expect(server.calls('POST', '/salaries/send'), isEmpty);
      await tester.tap(find.widgetWithText(FilledButton, 'Send anyway').last);
      await tester.pumpAndSettle();
      expect(sent(server, 'POST', '/salaries/send')['anyway'], isTrue);
    });

    testWidgets('marks as paid; the server says why when it does not work', (tester) async {
      final server = await openList(
        tester,
        hr,
        list([
          salary(maya, {'slip_id': 5, 'state': 'agreed', 'may_pay': true}),
        ]),
      );
      server.on('POST', '/salaries/paid', (_) => (409, {'detail': 'Somebody was faster'}));
      await tap(tester, byKey('salary_agreed'));
      await tester.tap(byKey('pay_all'));
      await tester.pumpAndSettle();
      await tester.tap(byKey('form_save'));
      await tester.pumpAndSettle();
      expect(find.text('Somebody was faster.'), findsOneWidget);
      final body = sent(server, 'POST', '/salaries/paid');
      expect(body['slip_ids'], [5]);
      expect(body['paid_on'], matches(r'^\d{4}-\d\d-\d\d$'));
    });

    testWidgets('it was not paid: with a reason', (tester) async {
      final server = await openList(
        tester,
        hr,
        list([
          salary(maya, {'slip_id': 5, 'state': 'paid', 'paid_on': '2026-12-02', 'may_undo_paid': true}),
        ]),
      );
      await tap(tester, byKey('salary_person_12'));
      await tap(tester, byKey('not_paid'));
      await tester.enterText(byKey('box_text'), 'Wrong person');
      await tester.tap(byKey('form_save'));
      await tester.pumpAndSettle();
      expect(sent(server, 'POST', '/salaries/paid/undo'), {
        'slip_ids': [5],
        'reason': 'Wrong person',
      });
    });

    testWidgets('says who taught a class of two teachers, and answers the founder', (tester) async {
      final server = await openList(
        tester,
        hr,
        list([
          salary(maya, {
            'slip_id': 5,
            'state': 'asked',
            'may_send': true,
            'questions': [
              question(7, {'of_employee': false, 'asked_by': 'Founder'}),
            ],
            'choices': [
              {
                'offering_id': 4,
                'for_day': '2026-11-05',
                'day': '2026-11-05',
                'text': 'Python, BIT-N',
                'teachers': [
                  {'id': 12, 'full_name': 'Maya Gurung'},
                  {'id': 13, 'full_name': 'Asha Rai'},
                ],
                'teacher_id': null,
              },
            ],
          }),
        ]),
      );
      await tap(tester, byKey('salary_person_12'));
      await choose(tester, 'choose_4_5', 'Asha Rai');
      expect(sent(server, 'POST', '/salaries/teacher'), {'offering_id': 4, 'for_day': '2026-11-05', 'teacher_id': 13});
      await tap(tester, byKey('answer_7'));
      await tester.enterText(byKey('box_text'), 'It starts in December');
      await tester.tap(byKey('form_save'));
      await tester.pumpAndSettle();
      expect(sent(server, 'POST', '/salaries/questions/7/answer'), {'answer': 'It starts in December'});
      expect(byKey('send_one'), findsNothing); // the question of the founder comes first
    });

    testWidgets('one line for many people', (tester) async {
      final server = await openList(tester, hr, list([salary(maya), salary(ram)]));
      await tap(tester, byKey('line_for_many'));
      await tap(tester, byKey('line_save'));
      expect(server.calls('POST', '/salaries/lines'), isEmpty); // no name, no amount
      await tester.enterText(byKey('line_name'), 'Dashain');
      await tester.enterText(byKey('line_amount'), '5000');
      await tap(tester, byKey('line_person_31'));
      await tap(tester, byKey('line_save'));
      expect(sent(server, 'POST', '/salaries/lines'), {
        'user_ids': [12],
        'kind': 'add',
        'name': 'Dashain',
        'amount': 5000.0,
        'first_month': '2026-11-01',
        'last_month': '2026-11-01',
      });
      expect(byKey('salary_list'), findsOneWidget);
    });

    testWidgets('questions of employees', (tester) async {
      final server = await openList(tester, hr, list([salary(maya)]));
      server.on(
        'GET',
        '/salaries/questions',
        (_) => (
          200,
          [
            {'employee': maya, 'month': '2026-10-01', 'question': question(7), 'may_answer': true},
          ],
        ),
      );
      await tap(tester, byKey('salary_questions'));
      expect(find.text('Why no transport?'), findsOneWidget);
      expect(byKey('answer_7'), findsOneWidget);
    });

    testWidgets('who only looks has no button', (tester) async {
      final looks = saved(Role.staff, levels: ['management'], rights: ['see_salaries']);
      final server = await openList(tester, looks, list([salary(maya)], hr: false));
      expect(byKey('line_for_many'), findsNothing);
      expect(byKey('salary_questions'), findsNothing);
      expect(server.calls('GET', '/salaries/questions'), isEmpty);
      await tap(tester, byKey('salary_ready'));
      expect(byKey('send_all'), findsNothing);
      expect(byKey('tick_12'), findsNothing);
    });
  });

  group('approvals', () {
    final waits = salary(maya, {
      'slip_id': 5,
      'state': 'sent',
      'may_agree': true,
      'special': ['First salary in the system'],
      'sent_by': 'Hira Rai',
      'sent_at': '2026-12-01T04:00:00',
    });
    final own = salary(ram, {'slip_id': 6, 'state': 'sent', 'why_not_agree': 'Nobody agrees to the own salary'});
    FakeServer server(Session s, List<Object> people) => serverFor(s)
      ..on(
        'GET',
        '/salary-approvals',
        (o) => (
          200,
          [
            if (people.isNotEmpty) {'month': '2026-11-01', 'people': people},
          ],
        ),
      )
      ..on('POST', '/salary-approvals/agree', (_) => (204, null))
      ..on('POST', '/salary-approvals/undo', (_) => (204, null))
      ..on('POST', '/salary-approvals/5/ask', (_) => (204, null));

    testWidgets('from Home: agrees to all that are allowed, never the own', (tester) async {
      final srv = server(pays, [waits, own]);
      await open(tester, pays, srv);
      expect(find.textContaining('1 to look at first'), findsOneWidget);
      await tap(tester, byKey('waiting_2026-11-01'));
      expect(byKey('approvals_kind'), findsNothing); // only salaries
      await tap(tester, byKey('agree_2026-11-01'));
      expect(find.textContaining('1 person with a special case'), findsOneWidget);
      await tester.tap(find.widgetWithText(FilledButton, 'Agree'));
      await tester.pumpAndSettle();
      expect(sent(srv, 'POST', '/salary-approvals/agree'), {
        'slip_ids': [5],
        'total': 38666.67,
      });
      await tap(tester, byKey('approve_6'));
      expect(find.text('Nobody agrees to the own salary.'), findsOneWidget);
      expect(byKey('agree_one'), findsNothing);
    });

    testWidgets('asks HR about one person', (tester) async {
      final srv = server(pays, [waits]);
      await open(tester, pays, srv);
      await openTile(tester, 'approvals');
      await tap(tester, byKey('approve_5'));
      expect(byKey('special'), findsOneWidget);
      await tap(tester, byKey('ask_hr'));
      await tester.enterText(byKey('box_text'), 'Why so much?');
      await tester.tap(byKey('form_save'));
      await tester.pumpAndSettle();
      expect(sent(srv, 'POST', '/salary-approvals/5/ask'), {'question': 'Why so much?'});
      expect(byKey('salary_approvals'), findsOneWidget); // back on the list
    });

    testWidgets('the founder switches between the three kinds, and takes an answer back', (tester) async {
      final agreed = {...waits, 'state': 'agreed', 'may_agree': false, 'may_undo_agree': true, 'agreed_by': 'Founder'};
      final srv = server(founder, [
        {...agreed, 'agreed_at': '2026-12-01T05:00:00'},
      ])..on('GET', '/approvals', (_) => (200, <Object>[]));
      await open(tester, founder, srv);
      await openTile(tester, 'approvals');
      await tap(tester, find.descendant(of: byKey('approvals_kind'), matching: find.text('Salaries')));
      await tap(tester, find.text('Answered'));
      expect(srv.calls('GET', '/salary-approvals').last.queryParameters['answered'], true);
      await tap(tester, byKey('approve_5'));
      await tap(tester, byKey('undo_agree'));
      expect(sent(srv, 'POST', '/salary-approvals/undo'), {
        'slip_ids': [5],
      });
    });
  });

  group('the tab of one employee', () {
    Future<FakeServer> openTab(WidgetTester tester, Session s, Map<String, dynamic> data) async {
      final server = serverFor(s)
        ..on('GET', '/salary-approvals', (_) => (200, <Object>[]))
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
        ..on(
          'GET',
          '/employees/12',
          (_) => (
            200,
            full(maya, {
              'tabs': ['overview', 'timetable', 'times', 'leave', 'salary'],
            }),
          ),
        )
        ..on('GET', '/employees/12/salary', (_) => (200, data))
        ..on('PUT', '/employees/12/salary', (_) => (200, data))
        ..on('PUT', '/employees/12/bank-account', (_) => (200, data))
        ..on('PATCH', '/salaries/lines/8', (_) => (204, null));
      await open(tester, s, server);
      await openTile(tester, 'employees');
      await tap(tester, find.text('Maya Gurung'));
      await tap(tester, find.text('Salary'));
      return server;
    }

    testWidgets('a new amount, with another one for a subject', (tester) async {
      final server = await openTab(tester, hr, salaryOf());
      await tap(tester, byKey('write_amount'));
      await tester.enterText(byKey('amount'), '550');
      await tap(tester, byKey('add_rate'));
      await choose(tester, 'rate_subject_1', 'Networks (NE1)');
      await tester.enterText(byKey('rate_amount_1'), '700');
      await tester.pumpAndSettle();
      await tap(tester, byKey('amount_save'));
      final body = sent(server, 'PUT', '/employees/12/salary');
      expect(body['from_month'], endsWith('-01'));
      expect(body['amount'], 550);
      expect(body['rates'], [
        {'subject_id': 9, 'amount': 650.0},
        {'subject_id': 10, 'amount': 700.0},
      ]);
    });

    testWidgets('a line that was used can only end; the bank account', (tester) async {
      final server = await openTab(tester, hr, salaryOf());
      expect(byKey('delete_line_8'), findsNothing);
      await tap(tester, byKey('change_line_8'));
      final amount = find.descendant(of: byKey('line_amount'), matching: find.byType(TextFormField));
      expect(tester.widget<TextFormField>(amount).enabled, isFalse);
      await tap(tester, find.text('Every month'));
      await tester.tap(find.text('Only one month').last);
      await tester.pumpAndSettle();
      await tap(tester, byKey('line_save'));
      expect(sent(server, 'PATCH', '/salaries/lines/8'), {'last_month': '2026-01-01'});
      await tap(tester, byKey('change_account'));
      await tester.enterText(byKey('box_bank'), 'Nabil Bank');
      await tester.enterText(byKey('box_account_number'), '0012');
      await tester.tap(byKey('form_save'));
      await tester.pumpAndSettle();
      expect(sent(server, 'PUT', '/employees/12/bank-account'), bank);
    });

    testWidgets('who may not change it sees no button, and management no account', (tester) async {
      await openTab(tester, founder, salaryOf({'why_not_change': 'Only HR changes salaries', 'shows_account': false}));
      expect(find.text('Only HR changes salaries.'), findsOneWidget);
      for (final key in ['write_amount', 'add_line', 'change_line_8', 'bank_account']) {
        expect(byKey(key), findsNothing);
      }
    });
  });

  testWidgets('nothing is cut on a small phone with big letters', (tester) async {
    final s = hr;
    final server = serverFor(s)
      ..on(
        'GET',
        '/salaries',
        (_) => (
          200,
          list([
            salary({...maya, 'full_name': 'Maya Kumari Gurung Shrestha'}, {...ready, 'total': 12345678.9}),
          ]),
        ),
      );
    await open(tester, s, server);
    await openTile(tester, 'salary');
    tester.view.physicalSize = const Size(960, 1920); // 320 wide
    tester.platformDispatcher.textScaleFactorTestValue = 1.3;
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    await tester.pumpAndSettle();
    await tap(tester, byKey('salary_ready'));
    expect(tester.takeException(), isNull);
    await tap(tester, byKey('salary_person_12'));
    expect(find.text('Rs 1,23,45,678.90'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });
}
