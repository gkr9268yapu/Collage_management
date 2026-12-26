import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/data/models.dart';
import 'package:mit_college/features/admin/admin_common.dart' show fileAccessProvider;

import 'admin_test.dart' show FakeFiles, offering, tap;
import 'assignments_test.dart' show resultJson;
import 'attendance_test.dart' show scoreJson;
import 'grades_test.dart' show byKey, go, server, start;
import 'history_test.dart' show course;
import 'support.dart';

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
            'address': null,
            'details': detailsJson(),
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
      'offering': {
        ...offering(21),
        if (ended) 'academic_session': {'id': 9, 'name': 'Nov-Dec 2026', 'status': 'completed'},
      },
      'enrolled': true,
      'attendance': {
        'score': scoreJson(
          days: 2,
          p: 1,
          lp: 0,
          a: 1,
          lateAsAbsent: 0,
          percent: 2.5,
          marks: ended ? 1.7 : null,
          classDays: 40,
          points: 1,
        ),
        'days': [
          {'date': '2027-01-18', 'status': 'P'},
          {'date': '2027-01-19', 'status': 'A'},
        ],
        'session_start': '2027-01-04',
        'session_end': '2027-01-29',
        'today': '2027-01-20',
        'class_weekdays': [1, 2, 3, 4, 5],
        'holidays': [
          {'date': '2027-01-15', 'name': 'Maghe Sankranti'},
        ],
        'joined_on': '2027-01-04',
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

/// The academic history: one finished session, and the one that is running.
Map<String, dynamic> timelineJson() => {
  'student': {'id': 31, 'student_no': '115472', 'full_name': 'Asha Rai'},
  'program': {'code': 'BIT', 'name': 'Bachelor of IT', 'total_credits': 120, 'started': '2026-09-07', 'active': true},
  'gpa': 3.5,
  'letter': 'B',
  'credits': 6,
  'credits_missing': false,
  'sessions': [
    {
      'name': 'Sep-Oct 2026',
      'start_date': '2026-09-07',
      'end_date': '2026-10-30',
      'running': false,
      'courses': [course('INT 100', 'Introduction to IT', letter: 'A', points: 4)],
      'credits': 6,
      'gpa': 4,
      'letter': 'A',
      'gpa_in_all': 3.5,
    },
    {
      'name': 'Jan-Feb 2027',
      'start_date': '2027-01-04',
      'end_date': '2027-01-29',
      'running': true,
      'courses': [course('CSE 215', 'Data Structures', status: 'enrolled')],
      'credits': 0,
      'gpa': null,
      'letter': null,
      'gpa_in_all': 3.5,
    },
  ],
};

void main() {
  String textOf(WidgetTester tester, String key) => tester.widget<Text>(byKey(key)).data!;

  testWidgets('a teacher sees their classes, but no GPA, history or private details', (tester) async {
    final server = await start(tester, Role.teacher);
    server.on('GET', '/students/31', (_) => (200, detailJson()));
    await go(tester, '/students/31');

    expect(find.text('115472 · BIT · Section N'), findsOneWidget);
    expect(byKey('student_edit'), findsNothing);
    expect(textOf(tester, 'student_present'), '50%'); // 1 of the 2 days taken
    expect(textOf(tester, 'student_missing'), '0');
    expect(byKey('student_gpa'), findsNothing);
    expect(byKey('student_tab_history'), findsNothing);
    expect(textOf(tester, 'student_att_text_21'), 'Attendance: 1 of 2 days');
    expect(find.text('15.2 / 20'), findsOneWidget); // the assignments together
    expect(textOf(tester, 'student_total_21'), '16.9 / 88');

    expect(find.textContaining('Essay'), findsNothing); // opens with a tap on the subject
    await tap(tester, byKey('student_class_21'));
    expect(find.textContaining('Marks 76 / 100 · 2 days late · −20%'), findsOneWidget);

    await tap(tester, byKey('student_tab_details'));
    expect(find.text('asha@example.com'), findsOneWidget);
    expect(byKey('detail_guardian_name'), findsNothing); // private: admin only
    expect(find.text('Identity'), findsNothing);
    expect(server.calls('GET', '/students/31').single.uri.queryParameters, {'academic_session': 'current'});
  });

  testWidgets('attendance: every day of the session, and the absent days written out', (tester) async {
    final server = await start(tester, Role.teacher);
    server.on('GET', '/students/31', (_) => (200, detailJson()));
    await go(tester, '/students/31');
    await tap(tester, byKey('student_tab_attendance'));

    expect(textOf(tester, 'student_counts_21'), '1 present · 0 late · 1 absent');
    expect(byKey('week_table'), findsOneWidget);
    Finder inDay(String day, String text) => find.descendant(of: byKey('my_day_$day'), matching: find.text(text));
    expect(inDay('2027-01-18', 'P'), findsOneWidget);
    expect(inDay('2027-01-19', 'A'), findsOneWidget);
    expect(inDay('2027-01-15', 'H'), findsOneWidget);
    expect(inDay('2027-01-05', '–'), findsOneWidget); // not taken
    expect(textOf(tester, 'student_a_dates_21'), 'Tue 19 Jan');
    expect(textOf(tester, 'student_session_text_21'), 'Of the whole session: 2.5% (1 of 40 class days).');

    await tap(tester, find.text('50%').last); // the same tap closes it again
    expect(byKey('week_table'), findsNothing);
  });

  testWidgets('the admin sees the numbers, the history by session and the private details, on a small phone', (
    tester,
  ) async {
    tester.view
      ..physicalSize = const Size(320, 640)
      ..devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final server = await start(tester, Role.admin);
    server
      ..on('GET', '/students/31', (r) => (200, detailJson(admin: true, ended: true, sessionId: 9)))
      ..on('GET', '/admin/students/31/history', (_) => (200, timelineJson()));
    await go(tester, '/students/31');

    expect(textOf(tester, 'student_gpa'), '3.50');
    expect(textOf(tester, 'student_credits'), '6 of 120');
    expect(textOf(tester, 'student_missing'), '0');
    expect(textOf(tester, 'student_present'), '3%'); // the session ended: of all its class days
    expect(byKey('student_edit'), findsOneWidget);
    await tester.ensureVisible(byKey('student_total_21'));
    expect(textOf(tester, 'student_total_21'), '16.9 / 88 · F');

    await tap(tester, byKey('student_session'));
    await tap(tester, find.text('Jan-Feb 2027').last);
    expect(server.calls('GET', '/students/31').last.uri.queryParameters, {'academic_session': '11'});

    await tap(tester, byKey('student_tab_history'));
    final now = tester.getTopLeft(byKey('history_session_Jan-Feb 2027')).dy;
    expect(tester.getTopLeft(byKey('history_session_Sep-Oct 2026')).dy, greaterThan(now)); // newest first
    expect(find.text('Running now'), findsOneWidget);
    expect(find.text('GPA 4.00'), findsOneWidget);
    expect(find.text('6 credits, GPA in all 3.50'), findsOneWidget);
    expect(find.text('7 Sep to 30 Oct'), findsOneWidget);

    await tap(tester, byKey('student_tab_details'));
    expect(find.text('Mon 7 Sep 2026'), findsOneWidget);
    for (final (group, value) in [('identity', 'Sun 1 May 2005'), ('contact', '9811111111'), ('contact1', 'Ram Rai')]) {
      final card = byKey('details_$group');
      await tester.dragUntilVisible(card, byKey('student_detail'), const Offset(0, -150));
      await tester.pumpAndSettle();
      expect(find.descendant(of: card, matching: find.text(value)), findsOneWidget);
      // a detail without a value keeps its line, with a dash
      expect(find.descendant(of: card, matching: find.text('–')), findsOneWidget);
    }
    expect(tester.takeException(), isNull);
  });

  testWidgets('the history of a student is saved as a PDF', (tester) async {
    final files = FakeFiles();
    final fake = server(Role.admin)
      ..on('GET', '/students/31', (_) => (200, detailJson(admin: true)))
      ..on('GET', '/admin/students/31/history', (_) => (200, timelineJson()))
      ..on('GET', '/admin/students/31/history/pdf', (_) => (200, Uint8List.fromList([37, 80, 68, 70])));
    await pumpApp(
      tester,
      server: fake,
      saved: sessionFor(Role.admin),
      overrides: [fileAccessProvider.overrideWithValue(files)],
    );
    await go(tester, '/students/31');
    await tap(tester, byKey('student_tab_history'));
    await tap(tester, byKey('history_pdf'));
    expect(files.savedName, 'academic_history_115472.pdf');
  });

  testWidgets('a refused student shows the server message', (tester) async {
    final server = await start(tester, Role.teacher);
    server.on('GET', '/students/33', (_) => (403, {'detail': 'This student is not in any of your classes'}));
    await go(tester, '/students/33');
    expect(find.text('This student is not in any of your classes'), findsOneWidget);
  });
}
