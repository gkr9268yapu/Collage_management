/// Requests of students in the app (Stage 12b): asking for leave, the answer of the admin, and the attendance sheet.
library;

import 'package:dio/dio.dart' show FormData, RequestOptions;
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart' show Scrollable, Size;
import 'package:mit_college/data/assignment_repository.dart' show PickedFile;
import 'package:mit_college/data/models.dart';
import 'package:mit_college/features/assignments/assignment_providers.dart' show attachmentAccessProvider;

import 'admin_test.dart' show student, tap;
import 'assignments_test.dart' show FakeAttachments;
import 'attendance_test.dart' show asha, bikash, byKey, dayJson, markOf, openSheet, teacherServer;
import 'grades_test.dart' show go;
import 'office_test.dart' as office show saved;
import 'support.dart';

Map<String, dynamic> request({
  int id = 12,
  String status = 'waiting',
  String? answer,
  bool late = false,
  bool admin = false,
}) => {
  'id': id,
  'kind': 'leave',
  'status': status,
  'reason': 'Family wedding',
  'first_day': '2027-01-21',
  'last_day': '2027-01-22',
  'whole_days': true,
  'classes': <Object>[],
  'sent_at': '2027-01-20T04:00:00',
  'sent_late': late,
  'file': null,
  'from_section': null,
  'to_section': null,
  'takes_effect': null,
  'by_office': false,
  'advice': null,
  'started': false,
  'answer': answer,
  'answered_at': status == 'waiting' ? null : '2027-01-20T05:00:00',
  if (admin) ...{
    'student': {
      'id': 3,
      'login_id': '115472',
      'full_name': 'Asha Rai',
      'photo_id': null,
      'program': 'BIT',
      'section': 'N',
      'study_status': 'studying',
    },
    'asked_by': null,
    'checked_by': null,
    'checked_at': null,
    'to_section_id': null,
    'marks_rule': null,
    'breaks': null,
    'why_not': null,
    'answered_by': status == 'waiting' ? null : 'Gobinda Admin',
    'change_id': status == 'waiting' ? null : 77,
  },
};

/// A section change or a study break, for the admin or the founder.
Map<String, dynamic> other(String kind, {String status = 'waiting', Map<String, Object?> more = const {}}) => {
  ...request(admin: true),
  'kind': kind,
  'status': status,
  'answered_at': status == 'approved' || status == 'refused' ? '2027-01-20T05:00:00' : null,
  if (kind == 'section_change') ...{'from_section': 'BIT-N', 'to_section': 'BIT-M', 'to_section_id': 2},
  if (kind != 'section_change') ...{'first_day': '2027-02-01', 'last_day': '2027-04-01'},
  ...more,
};

final moves = {
  'to_section': 'BIT-M',
  'classes': [
    {
      'subject': 'Database',
      'session': 'Jan-Feb 2027',
      'planned': false,
      'from_section': 'BIT-N',
      'moves': true,
      'attendance_days': 5,
      'marks': [
        {'what': 'Week 1: Essay', 'old': 7.5, 'old_max': 10, 'new': 15.0, 'new_max': 20},
      ],
      'left': ['Week 2: Poster (BIT-M has no such work)'],
      'to_type': ['Week 3: Quiz'],
    },
    {
      'subject': 'Web Design',
      'session': 'Jan-Feb 2027',
      'planned': false,
      'from_section': 'BIT-N',
      'moves': false,
      'attendance_days': 3,
      'marks': <Object>[],
      'left': <Object>[],
      'to_type': <Object>[],
    },
  ],
  'also': ['Maths, Jan-Feb 2027'],
};

const breaks = {
  'breaks': [
    {'first_day': '2026-03-01', 'back_on': '2026-04-01', 'ended_on': '2026-04-02', 'came_back': true, 'days': 32},
  ],
  'days': 32,
};

final decider = office.saved(Role.staff, levels: ['management'], rights: ['decide_section']);

Map<String, dynamic> mine(
  List<Object> requests, {
  List<String> may = const ['leave', 'section_change', 'study_break'],
}) => {
  'requests': requests,
  'may_ask': may,
  'sections': [
    {'id': 2, 'name': 'M'},
  ],
  'max_break_days': 180,
  'today': '2027-01-20',
  'earliest': '2027-01-13',
};

Map<String, String> fieldsOf(RequestOptions r) => {for (final f in (r.data as FormData).fields) f.key: f.value};

Future<void> openMine(WidgetTester tester, FakeServer server, {FakeAttachments? files}) async {
  await pumpApp(
    tester,
    server: server,
    saved: sessionFor(Role.student),
    overrides: [attachmentAccessProvider.overrideWithValue(files ?? FakeAttachments())],
  );
  expect(byKey('tile_requests'), findsNothing); // the home screen of the students keeps its design
  await tap(tester, byKey('menu_button'));
  await tap(tester, byKey('menu_requests'));
}

void main() {
  group('the student', () {
    testWidgets('asks for some classes of today, with a photo', (tester) async {
      final server = FakeServer()
        ..on('GET', '/me/requests', (_) => (200, mine([])))
        ..on(
          'GET',
          '/me/requests/classes',
          (_) => (
            200,
            [
              {'offering_id': 21, 'subject_code': 'IT', 'subject_name': 'Database', 'section_name': 'N', 'taken': true},
              {'offering_id': 22, 'subject_code': 'M', 'subject_name': 'Maths', 'section_name': 'N', 'taken': false},
            ],
          ),
        )
        ..on('POST', '/me/requests/leave', (_) => (201, mine([request()])));
      await openMine(tester, server, files: FakeAttachments()..nextPhoto = const PickedFile('note.jpg', [1, 2]));
      expect(find.textContaining('You have not asked for anything yet.'), findsOneWidget);
      await tap(tester, byKey('ask'));
      await tap(tester, byKey('ask_leave'));
      await tap(tester, find.text('Some classes'));
      expect(byKey('leave_last'), findsNothing);
      await tester.enterText(byKey('leave_reason'), 'Doctor');
      await tap(tester, byKey('leave_photo'));
      expect(byKey('leave_file'), findsOneWidget);
      await tap(tester, byKey('leave_send'));
      expect(find.text('Choose at least one class'), findsOneWidget);
      await tap(tester, byKey('leave_class_22'));
      expect(byKey('leave_late'), findsNothing);
      await tap(tester, byKey('leave_class_21')); // its attendance was taken already
      expect(byKey('leave_late'), findsOneWidget);
      await tap(tester, byKey('leave_class_21'));
      await tap(tester, byKey('leave_send'));
      final sent = server.calls('POST', '/me/requests/leave').single;
      expect(fieldsOf(sent), {
        'first_day': '2027-01-20',
        'last_day': '2027-01-20',
        'reason': 'Doctor',
        'classes': '22',
      });
      expect((sent.data as FormData).files.single.value.filename, 'note.jpg');
      expect(byKey('my_requests'), findsOneWidget); // back in the list
    });

    testWidgets('the server says no: the form stays with what was typed', (tester) async {
      final server = FakeServer()
        ..on('GET', '/me/requests', (_) => (200, mine([])))
        ..on('GET', '/me/requests/classes', (_) => (200, <Object>[]))
        ..on(
          'POST',
          '/me/requests/leave',
          (_) => (409, {'detail': 'You already have a leave request for 20 Jan 2027'}),
        );
      await openMine(tester, server);
      await tap(tester, byKey('ask'));
      await tap(tester, byKey('ask_leave'));
      await tester.enterText(byKey('leave_reason'), 'Doctor');
      await tap(tester, byKey('leave_send'));
      expect(find.text('You already have a leave request for 20 Jan 2027'), findsOneWidget);
      expect(find.text('Doctor'), findsOneWidget);
    });

    testWidgets('reads the answer, and takes back what still waits', (tester) async {
      var back = false;
      final server = FakeServer()
        ..on(
          'GET',
          '/me/requests',
          (_) => (
            200,
            mine([
              request(status: back ? 'taken_back' : 'waiting'),
              request(id: 11, status: 'refused', answer: 'A test'),
            ]),
          ),
        )
        ..on('POST', '/me/requests/12/take-back', (_) {
          back = true;
          return (200, mine([]));
        });
      await openMine(tester, server);
      expect(find.text('Answer of the college: A test'), findsOneWidget);
      expect(byKey('take_back_11'), findsNothing);
      await tap(tester, byKey('take_back_12'));
      await tap(tester, byKey('confirm_yes'));
      expect(find.text('Taken back'), findsWidgets);
      expect(byKey('take_back_12'), findsNothing);
    });

    testWidgets('who has passed out only reads', (tester) async {
      final user = userJson(Role.student);
      (user['student'] as Map)['study_status'] = 'passed_out';
      final server = FakeServer()
        ..on('GET', '/me', (_) => (200, user))
        ..on('GET', '/me/requests', (_) => (200, mine([], may: [])));
      await openMine(tester, server);
      expect(byKey('my_requests'), findsOneWidget);
      expect(byKey('ask'), findsNothing);
    });

    testWidgets('asks for a section change', (tester) async {
      final server = FakeServer()
        ..on('GET', '/me/requests', (_) => (200, mine([])))
        ..on('POST', '/me/requests/section-change', (_) => (201, mine([])));
      await openMine(tester, server);
      await tap(tester, byKey('ask'));
      await tap(tester, byKey('ask_section_change'));
      await tap(tester, byKey('ask_send'));
      expect(find.text('Write the reason'), findsOneWidget);
      expect(server.calls('POST', '/me/requests/section-change'), isEmpty);
      await tap(tester, byKey('ask_section'));
      await tap(tester, find.text('Section M').last);
      await tester.enterText(byKey('ask_reason'), 'I work in the morning');
      await tap(tester, byKey('ask_send'));
      expect(bodyOf(server.calls('POST', '/me/requests/section-change').single), {
        'section_id': 2,
        'reason': 'I work in the morning',
      });
      expect(byKey('my_requests'), findsOneWidget);
    });

    testWidgets('asks for a study break, and needs the day to come back', (tester) async {
      final server = FakeServer()
        ..on('GET', '/me/requests', (_) => (200, mine([])))
        ..on('POST', '/me/requests/study-break', (_) => (201, mine([])));
      await openMine(tester, server);
      await tap(tester, byKey('ask'));
      await tap(tester, byKey('ask_study_break'));
      expect(find.text('At most 180 days'), findsOneWidget);
      await tester.enterText(byKey('ask_reason'), 'Family');
      await tap(tester, byKey('ask_send'));
      expect(find.text('Choose the day you want to come back'), findsOneWidget);
      await tap(tester, byKey('ask_back'));
      await tap(tester, find.text('28'));
      await tap(tester, find.text('OK'));
      await tap(tester, byKey('ask_send'));
      expect(bodyOf(server.calls('POST', '/me/requests/study-break').single), {
        'first_day': '2027-01-20',
        'back_on': '2027-01-28',
        'reason': 'Family',
      });
    });

    testWidgets('on a study break the only thing to ask for is coming back', (tester) async {
      final server = FakeServer()
        ..on(
          'GET',
          '/me/requests',
          (_) => (
            200,
            mine(
              [
                {
                  ...request(status: 'approved', answer: 'Get well'),
                  'kind': 'study_break',
                  'advice': 'Bring a letter',
                  'started': true,
                },
                {...request(id: 11), 'kind': 'study_break', 'status': 'with_office'},
                {...request(id: 10), 'by_office': true},
              ],
              may: ['come_back'],
            ),
          ),
        )
        ..on('POST', '/me/requests/come-back', (_) => (201, mine([])));
      await openMine(tester, server);
      expect(find.text('What you should do: Bring a letter'), findsOneWidget);
      expect(find.text('With the office'), findsOneWidget);
      expect(byKey('take_back_11'), findsOneWidget);
      expect(byKey('take_back_12'), findsNothing);
      await tester.scrollUntilVisible(byKey('request_10'), 200, scrollable: find.byType(Scrollable).first);
      expect(byKey('take_back_10'), findsNothing); // the college asked, not the student
      await tap(tester, byKey('ask')); // no choice: the page opens at once
      await tester.enterText(byKey('ask_reason'), 'I am well');
      await tap(tester, byKey('ask_send'));
      expect(bodyOf(server.calls('POST', '/me/requests/come-back').single), {
        'back_on': '2027-01-20',
        'reason': 'I am well',
      });
    });
  });

  group('section change and study break', () {
    FakeServer adminWith(Map<String, dynamic> Function() r) => FakeServer()
      ..on('GET', '/admin/requests', (q) => (200, q.queryParameters['state'] == r()['status'] ? [r()] : <Object>[]))
      ..on('GET', '/admin/requests/12', (_) => (200, r()))
      ..on('GET', '/admin/students/3', (_) => (200, {...student(3, '115472', 'Asha Rai'), 'details': <Object>[]}))
      ..on('GET', '/admin/students/3/section-moves', (_) => (200, moves))
      ..on(
        'GET',
        '/admin/programs/1/sections',
        (_) => (
          200,
          [
            {'id': 7, 'program_id': 1, 'name': 'N', 'batch_year': null, 'is_active': true},
            {'id': 2, 'program_id': 1, 'name': 'M', 'batch_year': null, 'is_active': true},
          ],
        ),
      );

    testWidgets('the admin sees what moves, chooses, and sends it on', (tester) async {
      var status = 'waiting';
      final server = adminWith(() => other('section_change', status: status))
        ..on('POST', '/admin/requests/12/send-on', (_) {
          status = 'with_office';
          return (200, other('section_change', status: status));
        });
      await pumpApp(tester, server: server, saved: sessionFor(Role.admin));
      await tap(tester, byKey('tile_requests'));
      expect(find.textContaining('Section change, BIT-N to BIT-M'), findsOneWidget);
      await tap(tester, byKey('request_12'));
      expect(byKey('request_approve'), findsNothing); // only the founder or management agrees
      await tap(tester, byKey('request_send_on'));
      final list = find.byType(Scrollable).first;
      await tester.scrollUntilVisible(find.textContaining('does not have this subject'), 200, scrollable: list);
      expect(find.text('Stays in BIT-N until the session ends.'), findsOneWidget);
      await tester.scrollUntilVisible(byKey('from_now'), -200, scrollable: list);
      await tap(tester, byKey('from_now'));
      await tester.scrollUntilVisible(find.text('Week 1: Essay: 7.5 / 10 → 15 / 20'), 200, scrollable: list);
      expect(find.text('Goes to BIT-M, with 5 days of attendance and 1 mark.'), findsOneWidget);
      expect(find.textContaining('Can’t go along: Week 2: Poster'), findsOneWidget);
      expect(find.text('The new teacher types: Week 3: Quiz.'), findsOneWidget);
      await tester.scrollUntilVisible(byKey('marks_typed'), -200, scrollable: list);
      await tap(tester, byKey('marks_typed'));
      await tester.scrollUntilVisible(
        find.text('The new teacher types: Week 1: Essay, Week 3: Quiz.'),
        200,
        scrollable: list,
      );
      await tester.scrollUntilVisible(byKey('send_advice'), 200, scrollable: list);
      await tester.enterText(byKey('send_advice'), 'See the office');
      await tester.scrollUntilVisible(byKey('send_on_save'), 200, scrollable: list);
      await tap(tester, byKey('send_on_save'));
      expect(bodyOf(server.calls('POST', '/admin/requests/12/send-on').single), {
        'advice': 'See the office',
        'section_id': 2,
        'takes_effect': 'now',
        'marks_rule': 'attendance_only',
      });
      expect(find.textContaining('The founder or management answers this'), findsOneWidget);
      expect(byKey('request_send_on'), findsNothing);
    });

    testWidgets('the admin asks for a study break for a student', (tester) async {
      final server = adminWith(() => other('study_break'))
        ..on('GET', '/admin/students/3', (_) => (200, {...student(3, '115472', 'Asha Rai'), 'details': <Object>[]}))
        ..on('POST', '/admin/requests', (_) => (201, other('study_break', status: 'with_office')));
      await pumpApp(tester, server: server, saved: sessionFor(Role.admin));
      await go(tester, '/admin/students/3');
      final list = find.byType(Scrollable).first;
      await tester.scrollUntilVisible(byKey('ask_study_break'), 200, scrollable: list);
      expect(byKey('ask_section_change'), findsOneWidget);
      await tester.ensureVisible(byKey('ask_study_break'));
      await tester.pumpAndSettle();
      await tap(tester, byKey('ask_study_break'));
      await tap(tester, byKey('send_on_save'));
      expect(find.text('Choose both days'), findsOneWidget);
      expect(server.calls('POST', '/admin/requests'), isEmpty);
    });

    testWidgets('coming back is answered by the admin, with a section', (tester) async {
      final server = adminWith(() => other('come_back', more: {'breaks': breaks}))
        ..on('POST', '/admin/requests/12/decision', (_) => (200, other('come_back', status: 'approved')));
      await pumpApp(tester, server: server, saved: sessionFor(Role.admin));
      await tap(tester, byKey('tile_requests'));
      await tap(tester, byKey('request_12'));
      expect(find.text('1 study break, 32 days in all'), findsOneWidget);
      await tester.scrollUntilVisible(byKey('request_approve'), 200, scrollable: find.byType(Scrollable).first);
      await tap(tester, byKey('request_approve'));
      await tap(tester, byKey('form_save'));
      expect(bodyOf(server.calls('POST', '/admin/requests/12/decision').single), {
        'approve': true,
        'answer': null,
        'section_id': 7,
      });
    });

    testWidgets('management with this right agrees on the page Approvals', (tester) async {
      var status = 'with_office';
      Map<String, dynamic> now() => other(
        'section_change',
        status: status,
        more: {
          'takes_effect': 'now',
          'marks_rule': 'by_week',
          'checked_by': 'Gobinda Admin',
          'checked_at': '2027-01-20T04:30:00',
          'answered_by': status == 'approved' ? 'Hari Founder' : null,
          'change_id': 77,
        },
      );
      final server = FakeServer()
        ..on(
          'GET',
          '/approvals',
          (q) => (200, q.queryParameters['answered'] == (status == 'approved') ? [now()] : <Object>[]),
        )
        ..on('GET', '/approvals/12', (_) => (200, now()))
        ..on('GET', '/approvals/12/section-moves', (_) => (200, moves))
        ..on('POST', '/approvals/12/decision', (_) {
          status = 'approved';
          return (200, now());
        });
      await pumpApp(tester, server: server, saved: decider);
      await tester.pumpAndSettle();
      expect(byKey('tile_requests'), findsNothing);
      expect(byKey('tile_access'), findsNothing);
      await tap(tester, byKey('tile_approvals'));
      await tap(tester, byKey('request_12'));
      final list = find.byType(Scrollable).first;
      expect(find.textContaining('Gobinda Admin'), findsWidgets);
      await tester.scrollUntilVisible(find.text('Week 1: Essay: 7.5 / 10 → 15 / 20'), 200, scrollable: list);
      await tester.scrollUntilVisible(byKey('request_approve'), 200, scrollable: list);
      await tap(tester, byKey('request_approve'));
      expect(find.textContaining('The classes change at once'), findsOneWidget);
      await tap(tester, byKey('form_save'));
      expect(bodyOf(server.calls('POST', '/approvals/12/decision').single), {'approve': true, 'answer': null});
      await tester.scrollUntilVisible(byKey('request_change'), 200, scrollable: list);
      expect(byKey('request_approve'), findsNothing);
    });

    testWidgets('Home shows what waits for my approval, what is new, and the last answers', (tester) async {
      var answered = false;
      Map<String, dynamic> r() => other(
        'study_break',
        status: answered ? 'refused' : 'with_office',
        more: {
          'checked_by': 'Gobinda Admin',
          'checked_at': '2027-01-20T04:30:00',
          'answered_by': answered ? 'Hari Founder' : null,
          'breaks': breaks,
        },
      );
      final coming = other('section_change', more: {'id': 13})
        ..removeWhere((k, _) => {'status', 'reason', 'classes', 'whole_days', 'sent_late', 'file'}.contains(k));
      final server = FakeServer()
        ..on(
          'GET',
          '/approvals/board',
          (_) => (
            200,
            {
              'waiting': [if (!answered) r()],
              'waiting_total': answered ? 0 : 1,
              'for_others': 2,
              'with_admin': [coming],
              'with_admin_total': 4,
              'answered': [if (answered) r()],
            },
          ),
        )
        ..on('GET', '/approvals/12', (_) => (200, r()))
        ..on('POST', '/approvals/12/decision', (_) {
          answered = true;
          return (200, r());
        });
      await pumpApp(tester, server: server, saved: decider);
      tester.view.physicalSize = const Size(1080, 3400); // the whole card is seen
      await tester.pumpAndSettle();
      expect(byKey('approvals_card'), findsOneWidget);
      expect(find.textContaining('Checked by Gobinda Admin'), findsOneWidget);
      expect(find.text('2 more requests wait for somebody else. Approvals says why.'), findsOneWidget);
      expect(find.text('Section change, BIT-N to BIT-M'), findsOneWidget);
      expect(find.text('And 3 more.'), findsOneWidget);
      expect(byKey('board_13_button'), findsNothing); // still with the admin
      await tap(tester, byKey('board_13'));
      expect(byKey('approvals_card'), findsOneWidget); // it opens nothing
      await tap(tester, byKey('board_12_button'));
      await tester.scrollUntilVisible(byKey('request_refuse'), 200, scrollable: find.byType(Scrollable).first);
      await tap(tester, byKey('request_refuse'));
      await tester.enterText(byKey('box_answer'), 'Not now');
      await tap(tester, byKey('form_save'));
      await tester.pageBack();
      await tester.pumpAndSettle();
      expect(find.text('Nothing waits for your approval now.'), findsOneWidget); // asked again by itself
      expect(find.textContaining('By Hari Founder'), findsOneWidget);
    });

    testWidgets('the card of requests can be tried again after an error', (tester) async {
      var down = true;
      final board = {
        'waiting': <Object>[],
        'waiting_total': 0,
        'for_others': 0,
        'with_admin': <Object>[],
        'with_admin_total': 0,
        'answered': <Object>[],
      };
      final server = FakeServer()
        ..on('GET', '/approvals/board', (_) => down ? (500, <String, dynamic>{'detail': 'x'}) : (200, board));
      await pumpApp(tester, server: server, saved: decider);
      await tester.pumpAndSettle();
      expect(byKey('approvals_error'), findsOneWidget);
      down = false;
      await tap(tester, find.text('Try again'));
      expect(find.text('No new requests.'), findsOneWidget);
    });

    testWidgets('an admin who does not answer requests has no card of requests', (tester) async {
      final admin = FakeServer();
      await pumpApp(tester, server: admin, saved: sessionFor(Role.admin));
      await tester.pumpAndSettle();
      expect(byKey('approvals_card'), findsNothing);
      expect(admin.calls('GET', '/approvals/board'), isEmpty);
    });

    testWidgets('nobody agrees to their own request: the reason instead of the buttons', (tester) async {
      final r = other('study_break', status: 'with_office', more: {'breaks': breaks, 'why_not': 'You sent this on'});
      final server = FakeServer()
        ..on('GET', '/approvals', (_) => (200, [r]))
        ..on('GET', '/approvals/12', (_) => (200, r));
      await pumpApp(tester, server: server, saved: decider);
      await tester.pumpAndSettle();
      await tap(tester, byKey('tile_approvals'));
      await tap(tester, byKey('request_12'));
      await tester.scrollUntilVisible(find.text('You sent this on.'), 200, scrollable: find.byType(Scrollable).first);
      expect(byKey('request_approve'), findsNothing);
      expect(byKey('request_refuse'), findsNothing);
    });
  });

  group('the admin', () {
    testWidgets('opens a request and refuses it with a reason', (tester) async {
      var status = 'waiting';
      final server = FakeServer()
        ..on('GET', '/admin/requests', (r) {
          final answered = r.queryParameters['state'] == 'answered';
          return (
            200,
            answered == (status != 'waiting') ? [request(status: status, late: true, admin: true)] : <Object>[],
          );
        })
        ..on('GET', '/admin/requests/12', (_) => (200, request(status: status, late: true, admin: true)))
        ..on('POST', '/admin/requests/12/decision', (_) {
          status = 'refused';
          return (200, request(status: status, admin: true));
        });
      await pumpApp(tester, server: server, saved: sessionFor(Role.admin));
      await tap(tester, byKey('tile_requests'));
      await tap(tester, byKey('request_12'));
      expect(find.textContaining('Sent late: the class had already started'), findsOneWidget);
      await tap(tester, byKey('request_refuse'));
      await tap(tester, byKey('form_save'));
      expect(find.text('Please fill this in'), findsOneWidget);
      await tester.enterText(byKey('box_answer'), 'There is a test');
      await tap(tester, byKey('form_save'));
      expect(bodyOf(server.calls('POST', '/admin/requests/12/decision').single), {
        'approve': false,
        'answer': 'There is a test',
      });
      expect(byKey('request_refuse'), findsNothing); // answered: now only the way back
      expect(byKey('request_change'), findsOneWidget);
      await tester.pageBack();
      await tester.pumpAndSettle();
      expect(find.text('No request is waiting.'), findsOneWidget);
      await tap(tester, find.text('Answered'));
      expect(byKey('request_12'), findsOneWidget);
    });

    testWidgets('approves without a message', (tester) async {
      final server = FakeServer()
        ..on('GET', '/admin/requests', (_) => (200, [request(admin: true)]))
        ..on('GET', '/admin/requests/12', (_) => (200, request(admin: true)))
        ..on('POST', '/admin/requests/12/decision', (_) => (200, request(status: 'approved', admin: true)));
      await pumpApp(tester, server: server, saved: sessionFor(Role.admin));
      await tap(tester, byKey('tile_requests'));
      await tap(tester, byKey('request_12'));
      await tap(tester, byKey('request_approve'));
      await tap(tester, byKey('form_save'));
      expect(bodyOf(server.calls('POST', '/admin/requests/12/decision').single), {'approve': true, 'answer': null});
    });
  });

  group('the attendance sheet', () {
    testWidgets('a student on leave starts as absent, the others as present; the teacher can change it', (
      tester,
    ) async {
      final server = teacherServer(day: dayJson(ashaOnLeave: true));
      await openSheet(tester, server: server);
      expect(byKey('mark_leave_$asha'), findsOneWidget);
      expect(byKey('mark_leave_$bikash'), findsNothing);
      expect(markOf(tester, asha), 'A');
      expect(markOf(tester, bikash), 'P');
      await tap(tester, byKey('mark_$bikash')); // LP
      await tap(tester, byKey('sheet_menu'));
      await tap(tester, find.text('Mark the others present'));
      expect(markOf(tester, asha), 'A');
      expect(markOf(tester, bikash), 'P');
      await tap(tester, byKey('mark_$asha')); // came anyway
      expect(markOf(tester, asha), 'P');
      await tap(tester, byKey('save_attendance'));
      final records = bodyOf(server.calls('PUT', '/offerings/21/attendance/day').single)['records'] as List;
      expect([for (final r in records) (r as Map)['status']], ['P', 'P']);
    });
  });
}
