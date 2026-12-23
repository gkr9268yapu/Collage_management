import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/data/models.dart';

import 'admin_test.dart' show offering, tap;
import 'assignments_test.dart' show resultJson;
import 'attendance_test.dart' show scoreJson;
import 'grades_test.dart' show go, start;

/// Student details (Stage 6) as the server sends them.
Map<String, dynamic> detailJson({bool admin = false, bool ended = false, int? sessionId = 11}) => {
  'student': {
    'id': 31,
    'login_id': '115472',
    'student_no': '115472',
    'full_name': 'Asha Rai',
    'email': 'asha@example.com',
    'phone': '9811111111',
    'program': {'id': 1, 'code': 'BIT', 'name': 'Bachelor of IT'},
    'section': {'id': 7, 'name': 'N'},
    'batch_year': 2026,
    'is_active': true,
    'private': admin
        ? {
            'date_of_birth': '2005-05-01',
            'guardian_name': 'Ram Rai',
            'guardian_phone': '9800000000',
            'address': 'Pokhara',
          }
        : null,
  },
  'sessions': [
    {'id': 11, 'name': 'Jan-Feb 2027', 'status': 'current'},
    {'id': 9, 'name': 'Nov-Dec 2026', 'status': 'completed'},
  ],
  'academic_session_id': sessionId,
  'classes': [
    {
      'offering': offering(21),
      'enrolled': true,
      'attendance': {
        'score': scoreJson(
          days: 2,
          p: 1,
          lp: 0,
          a: 1,
          percent: 2.5,
          marks: ended ? 1.7 : null,
          classDays: 40,
          points: 1,
        ),
        'days': [
          {'date': '2027-01-18', 'status': 'P'},
          {'date': '2027-01-19', 'status': 'A'},
        ],
      },
      'work': [
        {
          'assignment_id': 5,
          'kind': 'assignment',
          'week_no': 1,
          'title': 'Essay',
          'max_marks': 100,
          'due_at': '2027-01-18T10:00:00Z',
          'submission_id': 50,
          'result': resultJson(
            status: 'graded',
            at: '2027-01-20T10:00:00',
            late: 2,
            marks: 95,
            penalty: 20,
            finalMarks: 76,
          ),
        },
      ],
      'parts': [
        {
          'component_id': null,
          'name': 'Attendance',
          'type': 'attendance',
          'max_marks': 68,
          'earned': ended ? 1.7 : null,
        },
        {'component_id': 3, 'name': 'Assignment', 'type': 'assignment', 'max_marks': 20, 'earned': 15.2},
      ],
      'so_far': {'total': 16.9, 'max_total': 88},
      'grade': ended
          ? {'total': 16.9, 'max_total': 88, 'percent': 19.2, 'letter': 'F', 'points': 0, 'description': 'Fail'}
          : null,
    },
  ],
};

void main() {
  testWidgets('a teacher sees basic details, attendance, work and no total during the session', (tester) async {
    final server = await start(tester, Role.teacher);
    server.on('GET', '/students/31', (_) => (200, detailJson()));
    await go(tester, '/students/31');

    expect(find.text('115472 · BIT · Section N'), findsOneWidget);
    expect(find.byKey(const Key('student_email')), findsOneWidget);
    expect(find.byKey(const Key('student_guardian')), findsNothing); // private: admin only
    expect(find.byKey(const Key('student_edit')), findsNothing);
    expect(find.text('2.5%'), findsOneWidget);
    expect(find.text('1 of 40 class days · P 1 · LP 0 · A 1'), findsOneWidget); // no marks yet
    expect(find.text('18/1 P'), findsOneWidget);
    expect(find.textContaining('Marks 76 / 100 · 2 days late · −20%'), findsOneWidget);
    expect(find.text('So far 16.9 / 88'), findsOneWidget);
    expect(server.calls('GET', '/students/31').single.uri.queryParameters, {'academic_session': 'current'});
  });

  testWidgets('the admin sees private details, marks after the end, and can pick a session', (tester) async {
    final server = await start(tester, Role.admin);
    server
      ..on('GET', '/students/31', (r) => (200, detailJson(admin: true, ended: true, sessionId: 9)))
      ..on('GET', '/admin/students/31', (_) => (200, {}));
    await go(tester, '/students/31');

    expect(find.text('Ram Rai'), findsOneWidget);
    expect(find.text('Pokhara'), findsOneWidget);
    expect(find.byKey(const Key('student_edit')), findsOneWidget);
    expect(find.byKey(const Key('open_history')), findsOneWidget);
    final list = find.descendant(of: find.byKey(const Key('student_detail')), matching: find.byType(Scrollable)).first;
    await tester.scrollUntilVisible(find.text('16.9 / 88 · F'), 150, scrollable: list);
    expect(find.text('1 of 40 class days · P 1 · LP 0 · A 1 · 1.7 marks'), findsOneWidget);
    await tester.scrollUntilVisible(find.byKey(const Key('student_session')), -150, scrollable: list);

    await tap(tester, find.byKey(const Key('student_session')));
    await tap(tester, find.text('Jan-Feb 2027').last);
    expect(server.calls('GET', '/students/31').last.uri.queryParameters, {'academic_session': '11'});
  });

  testWidgets('a refused student shows the server message', (tester) async {
    final server = await start(tester, Role.teacher);
    server.on('GET', '/students/33', (_) => (403, {'detail': 'This student is not in any of your classes'}));
    await go(tester, '/students/33');
    expect(find.text('This student is not in any of your classes'), findsOneWidget);
  });
}
