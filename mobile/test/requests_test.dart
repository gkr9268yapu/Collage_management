/// Requests of students in the app (Stage 12b): asking for leave, the answer of the admin, and the attendance sheet.
library;

import 'package:dio/dio.dart' show FormData, RequestOptions;
import 'package:flutter_test/flutter_test.dart';
import 'package:mit_college/data/assignment_repository.dart' show PickedFile;
import 'package:mit_college/data/models.dart';
import 'package:mit_college/features/assignments/assignment_providers.dart' show attachmentAccessProvider;

import 'admin_test.dart' show tap;
import 'assignments_test.dart' show FakeAttachments;
import 'attendance_test.dart' show asha, bikash, byKey, dayJson, markOf, openSheet, teacherServer;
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
    'answered_by': status == 'waiting' ? null : 'Gobinda Admin',
    'change_id': status == 'waiting' ? null : 77,
  },
};

Map<String, dynamic> mine(List<Object> requests) => {
  'requests': requests,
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
        ..on('GET', '/me/requests', (_) => (200, mine([])));
      await openMine(tester, server);
      expect(byKey('my_requests'), findsOneWidget);
      expect(byKey('ask_leave'), findsNothing);
    });
  });

  group('the admin', () {
    testWidgets('opens a request and refuses it with a reason', (tester) async {
      var status = 'waiting';
      final server = FakeServer()
        ..on('GET', '/admin/requests', (r) {
          final answered = r.queryParameters['answered'] == true;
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
