import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/core/router.dart';
import 'package:mit_college/data/admin_models.dart' show classDayCount;
import 'package:mit_college/data/attendance_models.dart';
import 'package:mit_college/data/models.dart';
import 'package:mit_college/features/admin/admin_common.dart';
import 'package:mit_college/features/auth/auth_controller.dart';

import 'admin_test.dart' show FakeFiles, offering, session, tap;
import 'office_test.dart' show change, detail;
import 'students_test.dart' show detailJson;
import 'support.dart';

// ---------- sample data ----------
const asha = 31, bikash = 32;

Map<String, dynamic> dayJson({
  String date = '2027-01-20',
  bool saved = false,
  bool canEdit = true,
  String? reason,
  Map<int, String?> marks = const {asha: null, bikash: null},
  Map<String, Object>? ashaCorrected,
  bool ashaOnLeave = false,
}) => {
  'offering_id': 21,
  'date': date,
  'today': '2027-01-20',
  'session_start': '2027-01-04',
  'session_end': '2027-02-26',
  'saved': saved,
  'taken_by': saved ? 'Sita Sharma' : null,
  'updated_at': null,
  'can_edit': canEdit,
  'reason': reason,
  'counts': {'P': 0, 'LP': 0, 'A': 0},
  'students': [
    {
      'student_id': asha,
      'student_no': '115472',
      'full_name': 'Asha Rai',
      'status': marks[asha],
      'enrolled': true,
      'correction': ashaCorrected,
      'on_leave': ashaOnLeave,
    },
    {
      'student_id': bikash,
      'student_no': '115473',
      'full_name': 'Bikash Lama',
      'status': marks[bikash],
      'enrolled': true,
    },
  ],
};

Map<String, dynamic> scoreJson({
  int days = 4,
  int p = 1,
  int lp = 3,
  int a = 0,
  int lateAsAbsent = 1,
  num percent = 75.0,
  num? marks = 51.0,
  int? classDays,
  num points = 3.0,
}) => {
  'days': days,
  'present': p,
  'late': lp,
  'absent': a,
  'late_as_absent': lateAsAbsent,
  'class_days': classDays ?? days,
  'points': points,
  'percent': percent,
  'marks': marks,
};

const rule = {'lp_weight': 1.0, 'max_marks': 68.0, 'late_streak': 3};

/// A teacher with one class (IT101 · BIT-N) of two students.
FakeServer teacherServer({Map<String, dynamic>? day}) => FakeServer()
  ..on('GET', '/me', (_) => (200, userJson(Role.teacher)))
  ..on('GET', '/academic-sessions', (_) => (200, [session(11, 'Jan-Feb 2027', 'current')]))
  ..on('GET', '/offerings/mine', (_) => (200, [offering(21)]))
  ..on('GET', '/offerings/21', (_) => (200, offering(21)))
  ..on(
    'GET',
    '/offerings/21/attendance/day',
    (r) => (200, day ?? dayJson(date: r.queryParameters['date'] as String? ?? '2027-01-20')),
  )
  ..on('PUT', '/offerings/21/attendance/day', (r) {
    final body = bodyOf(r);
    final marks = {for (final m in body['records'] as List) (m as Map)['student_id'] as int: m['status'] as String?};
    return (200, dayJson(date: body['date'] as String, saved: true, marks: marks));
  })
  ..on(
    'GET',
    '/offerings/21/attendance',
    (_) => (
      200,
      [
        {
          'date': '2027-01-19',
          'taken_by': 'Sita Sharma',
          'counts': {'P': 1, 'LP': 0, 'A': 1},
        },
        {
          'date': '2027-01-18',
          'taken_by': 'Sita Sharma',
          'counts': {'P': 0, 'LP': 2, 'A': 0},
        },
      ],
    ),
  )
  ..on(
    'GET',
    '/offerings/21/attendance/summary',
    (_) => (
      200,
      {
        'offering_id': 21,
        'total_days': 4,
        'rule': rule,
        'students': [
          {'student_id': asha, 'student_no': '115472', 'full_name': 'Asha Rai', 'enrolled': true, ...scoreJson()},
        ],
      },
    ),
  )
  ..on('GET', '/offerings/21/attendance/export', (_) => (200, 'student_no,name\n115472,Asha Rai\n'));

Finder byKey(String k) => find.byKey(Key(k));

String markOf(WidgetTester tester, int id) => tester.widget<Text>(byKey('mark_code_$id')).data!;

Future<FakeServer> openSheet(WidgetTester tester, {FakeServer? server, FakeFiles? files}) async {
  final s = server ?? teacherServer();
  await pumpApp(
    tester,
    server: s,
    saved: sessionFor(Role.teacher),
    overrides: [if (files != null) fileAccessProvider.overrideWithValue(files)],
  );
  await tap(tester, byKey('tile_attendances'));
  await tap(tester, byKey('class_21'));
  return s;
}

void main() {
  group('marks rule text', () {
    test('explains this college rule', () {
      const r = MarksRule(lpWeight: 1, maxMarks: 68, lateStreak: 3);
      expect(r.explain, 'LP counts as present · 3 LP in a row = 1 absent · 100% = 68 marks');
      expect(const MarksRule(lpWeight: 0.5, maxMarks: 68, lateStreak: 0).explain, 'LP counts as 0.5 · 100% = 68 marks');
    });

    test('week table: every week of the session, Mon-Fri, from the week it starts', () {
      // session starts on a Wednesday; today is the Tuesday of week 2
      final weeks = schoolWeeks(DateTime(2027, 1, 6), DateTime(2027, 2, 26), DateTime(2027, 1, 12), [
        DayMark(DateTime(2027, 1, 6), Mark.p),
        DayMark(DateTime(2027, 1, 11), Mark.a),
      ]);
      expect(weeks.map((w) => w.number), [1, 2, 3, 4, 5, 6, 7, 8]); // all weeks, not only up to today
      expect(weeks[0].days.map((d) => d.date.day), [4, 5, 6, 7, 8]); // Mon 4 .. Fri 8
      expect(weeks[0].days.map((d) => d.inSession), [false, false, true, true, true]);
      expect(weeks[0].days[2].marks.single.mark, Mark.p);
      expect(weeks[1].days[0].marks.single.mark, Mark.a);
      expect(weeks[1].days.map((d) => d.future), [false, false, true, true, true]);
      expect(weeks.last.days.map((d) => d.date.day), [22, 23, 24, 25, 26]); // Mon 22 .. Fri 26 Feb
    });

    test('the days with an approved leave are read apart', () {
      final d = DayByDay.fromJson({
        'days': [
          {'date': '2027-01-11', 'status': 'A', 'on_leave': true},
          {'date': '2027-01-12', 'status': 'A', 'on_leave': false},
        ],
        'session_start': '2027-01-04',
        'session_end': '2027-02-26',
        'today': '2027-01-20',
      });
      expect(d.days.map((x) => x.code), ['A*', 'A']);
      expect(d.days, hasLength(2));
    });

    test('week table follows the class weekdays, holidays and the day the student joined', () {
      // Sun-Thu classes; a holiday on Thu 7 Jan; joined on Tue 5 Jan
      final weeks = schoolWeeks(
        DateTime(2027, 1, 3),
        DateTime(2027, 1, 14),
        DateTime(2027, 1, 12),
        const [],
        weekdays: [7, 1, 2, 3, 4],
        holidays: {'2027-01-07': 'Maghe Sankranti'},
        joined: DateTime(2027, 1, 5),
      );
      expect(weekColumns([7, 1, 2, 3, 4]), [7, 1, 2, 3, 4]); // a week starts on Sunday
      expect(weekColumns([1, 2, 3, 4, 5]), [1, 2, 3, 4, 5]);
      expect(weeks.length, 2);
      expect(weeks[0].days.map((d) => d.date.day), [3, 4, 5, 6, 7]); // Sun 3 .. Thu 7
      expect(weeks[0].days.map((d) => d.classes), [0, 0, 1, 1, 0]); // before joining, holiday
      expect(weeks[0].days[4].holiday, 'Maghe Sankranti');
    });

    test('week table: a moved class counts on its new day, a cancelled one does not', () {
      // Fri 8 Jan moved to Sat 9 Jan; Thu 7 Jan moved to Mon 11 Jan, which has its own class; Tue 12 Jan cancelled
      final d = DayByDay.fromJson({
        'days': [
          {'date': '2027-01-09', 'for_day': '2027-01-08', 'status': 'P', 'on_leave': false},
          {'date': '2027-01-11', 'for_day': '2027-01-07', 'status': 'LP', 'on_leave': false},
          {'date': '2027-01-11', 'for_day': '2027-01-11', 'status': 'A', 'on_leave': false},
        ],
        'changes': [
          {'day': '2027-01-07', 'state': 'moved', 'to_day': '2027-01-11'},
          {'day': '2027-01-08', 'state': 'moved', 'to_day': '2027-01-09'},
          {'day': '2027-01-12', 'state': 'cancelled', 'to_day': null},
          {'day': '2027-01-13', 'state': 'moved', 'to_day': '2027-01-13'}, // only another time
        ],
        'session_start': '2027-01-04',
        'session_end': '2027-01-15',
        'today': '2027-01-14',
      });
      expect(d.columns, [1, 2, 3, 4, 5, 6]); // Saturday, only because a class came there
      expect(d.weeks[0].days.map((x) => x.classes), [1, 1, 1, 0, 0, 1]);
      expect(d.weeks[1].days.map((x) => x.classes), [2, 0, 1, 1, 1, 0]);
      expect(d.weeks[1].days[0].marks.map((m) => m.mark), [Mark.lp, Mark.a]);
      expect(d.weeks[1].days[1].gone!.text, 'cancelled');
      expect(d.weeks[1].days[5].inSession, isFalse); // the next Saturday is free
      expect(d.heldSoFar, 8);
    });

    test('the session counts the same class days as the server', () {
      expect(classDayCount(DateTime(2027, 1, 4), DateTime(2027, 2, 26), [1, 2, 3, 4, 5], const []), 40);
      expect(classDayCount(DateTime(2027, 1, 4), DateTime(2027, 2, 19), [1, 2, 3, 4, 5], [DateTime(2027, 1, 15)]), 34);
    });

    test('a tap moves P -> LP -> A -> P', () {
      expect([Mark.p.next, Mark.lp.next, Mark.a.next], [Mark.lp, Mark.a, Mark.p]);
    });
  });

  group('who can open what', () {
    test('students cannot open the teacher pages, staff cannot open student pages', () {
      final student = LoggedIn(sessionFor(Role.student));
      final teacher = LoggedIn(sessionFor(Role.teacher));
      expect(redirectFor(student, '/attendance/class/21'), '/');
      expect(redirectFor(student, '/attendance/my/21'), isNull);
      expect(redirectFor(teacher, '/attendance/my/21'), '/');
      expect(redirectFor(teacher, '/attendance/class/21'), isNull);
      expect(redirectFor(student, '/attendance'), isNull);
    });
  });

  group('teacher takes attendance', () {
    testWidgets("the class opens on today's sheet with everyone present", (tester) async {
      final server = await openSheet(tester);
      expect(find.text('Today · Wed 20 Jan 2027'), findsOneWidget);
      expect(byKey('sheet_unsaved'), findsOneWidget);
      expect([markOf(tester, asha), markOf(tester, bikash)], ['P', 'P']);
      expect(find.text('P 2'), findsOneWidget);
      // asked the server for today (no date sent); the class list also saved it for offline use
      expect(server.calls('GET', '/offerings/21/attendance/day').last.queryParameters, isEmpty);
    });

    testWidgets('long-press can open the student details page', (tester) async {
      final server = await openSheet(tester);
      server.on('GET', '/students/$asha', (_) => (200, detailJson()));
      await tester.longPress(byKey('mark_$asha'));
      await tester.pumpAndSettle();
      await tap(tester, byKey('choose_details'));
      expect(find.byKey(const Key('student_detail')), findsOneWidget);
    });

    testWidgets('tap cycles P -> LP -> A, long-press chooses, Save sends every student', (tester) async {
      final server = await openSheet(tester);
      await tap(tester, byKey('mark_$asha'));
      expect(markOf(tester, asha), 'LP');
      await tap(tester, byKey('mark_$asha'));
      expect(markOf(tester, asha), 'A');

      await tester.longPress(byKey('mark_$bikash'));
      await tester.pumpAndSettle();
      await tap(tester, byKey('choose_LP'));
      expect(markOf(tester, bikash), 'LP');
      expect(find.text('A 1'), findsOneWidget);
      expect(find.text('LP 1'), findsOneWidget);

      await tap(tester, byKey('save_attendance'));
      final body = bodyOf(server.calls('PUT', '/offerings/21/attendance/day').single);
      expect(body['date'], '2027-01-20');
      expect(body['records'], [
        {'student_id': asha, 'status': 'A'},
        {'student_id': bikash, 'status': 'LP'},
      ]);
      expect(find.text('Attendance saved'), findsOneWidget);
      expect(byKey('sheet_saved'), findsOneWidget);
      expect(find.text('Saved'), findsOneWidget); // nothing left to save
    });

    testWidgets('a locked day shows why and cannot be changed', (tester) async {
      final server = teacherServer(
        day: dayJson(
          date: '2027-01-05',
          saved: true,
          canEdit: false,
          reason: 'Teachers can change only the last 7 days; ask the admin',
          marks: {asha: 'A', bikash: 'P'},
        ),
      );
      await openSheet(tester, server: server);
      expect(find.text('Teachers can change only the last 7 days; ask the admin'), findsOneWidget);
      expect(byKey('save_attendance'), findsNothing);
      await tap(tester, byKey('mark_$asha'));
      expect(markOf(tester, asha), 'A'); // unchanged
    });

    testWidgets('what the admin corrected stays; the others are open (1.27)', (tester) async {
      final server = teacherServer(
        day: dayJson(
          saved: true,
          marks: {asha: 'A', bikash: 'A'},
          ashaCorrected: {'by': 'College Office', 'locked': true},
        ),
      );
      await openSheet(tester, server: server);
      expect(byKey('mark_locked_$asha'), findsOneWidget);
      expect(byKey('mark_locked_$bikash'), findsNothing);
      await tap(tester, byKey('mark_$asha'));
      expect(find.text('College Office set this, so it stays. Ask College Office if it is wrong.'), findsOneWidget);
      await tap(tester, byKey('sheet_menu'));
      await tap(tester, byKey('menu_all_present'));
      expect([markOf(tester, asha), markOf(tester, bikash)], ['A', 'P']);
      await tester.longPress(byKey('mark_$asha'));
      await tester.pumpAndSettle();
      expect(byKey('choose_details'), findsOneWidget);
      expect(byKey('choose_P'), findsNothing);
    });

    testWidgets('menu: the change history of this class only, and a revert is seen on the sheet', (tester) async {
      final took = change(9, 'Changed the attendance of Asha Rai', actor: 'Sita Sharma', level: 'Teacher');
      var mark = 'A';
      final server = teacherServer()
        ..on(
          'GET',
          '/offerings/21/attendance/day',
          (_) => (200, dayJson(saved: true, marks: {asha: mark, bikash: 'P'})),
        )
        ..on('GET', '/changes', (_) => (200, [took]))
        ..on('GET', '/changes/9', (_) => (200, detail(took)))
        ..on('POST', '/changes/9/revert', (_) {
          mark = 'P';
          return (200, detail(took, can: false));
        });
      await openSheet(tester, server: server);
      expect(markOf(tester, asha), 'A');
      await tap(tester, byKey('sheet_menu'));
      await tap(tester, byKey('menu_changes'));
      expect(server.calls('GET', '/changes').last.queryParameters, {'offering_id': 21, 'limit': 50, 'offset': 0});
      expect(byKey('changes_area'), findsNothing);
      await tap(tester, byKey('change_9'));
      await tap(tester, byKey('revert'));
      await tester.enterText(byKey('box_reason'), 'wrong student');
      await tap(tester, byKey('form_save'));
      expect(server.calls('POST', '/changes/9/revert'), hasLength(1));
      await tester.pageBack();
      await tester.pumpAndSettle();
      await tester.pageBack();
      await tester.pumpAndSettle();
      expect(markOf(tester, asha), 'P');
    });

    testWidgets('leaving with unsaved changes asks first', (tester) async {
      await openSheet(tester);
      await tap(tester, byKey('mark_$asha'));
      await tester.pageBack();
      await tester.pumpAndSettle();
      expect(find.text('Discard changes?'), findsOneWidget);
      await tap(tester, byKey('confirm_yes'));
      expect(byKey('class_21'), findsOneWidget); // back on the class list
    });

    testWidgets('menu: mark all present', (tester) async {
      await openSheet(tester);
      await tap(tester, byKey('mark_$asha'));
      await tap(tester, byKey('mark_$bikash'));
      await tap(tester, byKey('sheet_menu'));
      await tap(tester, byKey('menu_all_present'));
      expect([markOf(tester, asha), markOf(tester, bikash)], ['P', 'P']);
    });

    testWidgets('See all lists saved days; choosing one opens it on the sheet', (tester) async {
      final server = await openSheet(tester);
      await tap(tester, byKey('sheet_menu'));
      await tap(tester, byKey('menu_history'));
      expect(find.text('Tue 19 Jan 2027'), findsOneWidget);
      expect(find.text('P 1 · LP 0 · A 1 · by Sita Sharma'), findsOneWidget);
      await tap(tester, byKey('day_2027-01-18'));
      expect(find.text('Mon 18 Jan 2027'), findsOneWidget);
      expect(server.calls('GET', '/offerings/21/attendance/day').last.queryParameters['date'], '2027-01-18');
    });

    testWidgets('summary shows the rule, percent and marks', (tester) async {
      await openSheet(tester);
      await tap(tester, byKey('sheet_menu'));
      await tap(tester, byKey('menu_summary'));
      expect(find.textContaining('3 LP in a row = 1 absent'), findsOneWidget);
      expect(find.text('75%'), findsOneWidget);
      expect(find.text('51 / 68'), findsOneWidget);
      expect(find.textContaining('(1 A from lates)'), findsOneWidget);
    });

    testWidgets('during the session the summary has no marks', (tester) async {
      final server = teacherServer()
        ..on(
          'GET',
          '/offerings/21/attendance/summary',
          (_) => (
            200,
            {
              'offering_id': 21,
              'total_days': 1,
              'rule': rule,
              'students': [
                {
                  'student_id': asha,
                  'student_no': '115472',
                  'full_name': 'Asha Rai',
                  'enrolled': true,
                  ...scoreJson(days: 1, p: 1, lp: 0, lateAsAbsent: 0, percent: 100, marks: null),
                },
              ],
            },
          ),
        );
      await openSheet(tester, server: server);
      await tap(tester, byKey('sheet_menu'));
      await tap(tester, byKey('menu_summary'));
      expect(find.text('100%'), findsOneWidget);
      expect(find.text('68 / 68'), findsNothing); // 1 day present is not 68 marks
    });

    testWidgets('export saves the CSV file', (tester) async {
      final files = FakeFiles();
      await openSheet(tester, files: files);
      await tap(tester, byKey('sheet_menu'));
      await tap(tester, byKey('menu_export'));
      expect(files.savedName, 'attendance_test.csv');
      expect(files.savedText, startsWith('student_no,name'));
    });
  });

  group('student', () {
    FakeServer studentServer() => FakeServer()
      ..on('GET', '/me', (_) => (200, userJson(Role.student)))
      ..on('GET', '/academic-sessions', (_) => (200, [session(11, 'Jan-Feb 2027', 'current')]))
      ..on(
        'GET',
        '/me/attendance',
        (_) => (
          200,
          [
            {'offering': offering(21), 'score': scoreJson(marks: null, classDays: 40, percent: 7.5)},
          ],
        ),
      )
      ..on(
        'GET',
        '/me/attendance/21',
        (_) => (
          200,
          {
            'offering': offering(21),
            'score': scoreJson(marks: null, classDays: 40, percent: 7.5),
            'rule': rule,
            'session_start': '2027-01-04',
            'session_end': '2027-02-26',
            'today': '2027-01-20',
            'class_weekdays': [1, 2, 3, 4, 5],
            'holidays': [
              {'date': '2027-01-15', 'name': 'Maghe Sankranti'},
            ],
            'joined_on': '2027-01-04',
            'days': [
              {'date': '2027-01-18', 'status': 'LP'},
              {'date': '2027-01-19', 'status': 'P'},
            ],
          },
        ),
      );

    testWidgets('sees their classes with percent, then the day-by-day list', (tester) async {
      final server = studentServer();
      await pumpApp(tester, server: server, saved: sessionFor(Role.student));
      await tap(tester, byKey('tile_attendances'));
      expect(find.text('My attendance'), findsOneWidget);
      expect(find.text('7.5%'), findsOneWidget); // out of the whole session, so it grows
      expect(find.textContaining('marks'), findsNothing); // days and %, never marks
      expect(find.textContaining('3 of 40 class days · P 1 · LP 3 · A 0'), findsOneWidget);
      expect(server.calls('GET', '/offerings/mine'), isEmpty); // students never ask for the class list

      await tap(tester, byKey('my_21'));
      expect(find.textContaining('marks'), findsNothing);
      expect(find.text('LP counts as present · 3 LP in a row = 1 absent'), findsOneWidget);
      expect(byKey('my_late_note'), findsOneWidget);
      expect(tester.widget<Text>(byKey('my_out_of')).data, 'Present 3 of 40 class days');
      // held so far: Mon 4 - Wed 20 Jan = 13 weekdays - the holiday on 15 Jan = 12
      expect(tester.widget<Text>(byKey('my_held')).data, '12 classes held so far · P 1 · LP 3 · A 0');
      // all 8 weeks of the session (4 Jan - 26 Feb), not only up to today
      expect(byKey('week_1'), findsOneWidget);
      await tester.scrollUntilVisible(byKey('week_8'), 200, scrollable: find.byType(Scrollable).first);
      expect(byKey('week_8'), findsOneWidget);
      await tester.scrollUntilVisible(byKey('week_3'), -200, scrollable: find.byType(Scrollable).first);
      String boxText(String day) => tester
          .widgetList<Text>(find.descendant(of: byKey('my_day_$day'), matching: find.byType(Text)))
          .map((t) => t.data)
          .join(' ');
      expect(boxText('2027-01-18'), '18 LP');
      expect(boxText('2027-01-19'), '19 P');
      expect(boxText('2027-01-20'), '20 –'); // today, not taken yet
      expect(boxText('2027-01-21'), '21 '); // future: the date, nothing marked
      expect(boxText('2027-01-15'), '15 H'); // holiday
      expect(find.textContaining('Maghe Sankranti'), findsOneWidget);
    });
  });

  group('admin', () {
    FakeServer adminAttendanceServer() => teacherServer()
      ..on('GET', '/me', (_) => (200, userJson(Role.admin)))
      ..on(
        'GET',
        '/admin/settings',
        (_) => (
          200,
          [
            {'key': 'lp_weight', 'value': '1', 'description': null},
            {'key': 'late_streak_absent', 'value': '3', 'description': null},
            {'key': 'attendance_max_marks', 'value': '68', 'description': null},
            {'key': 'past_edit_days', 'value': '7', 'description': null},
          ],
        ),
      )
      ..on(
        'PUT',
        '/admin/settings',
        (r) => (
          200,
          [
            for (final e in bodyOf(r).entries) {'key': e.key, 'value': '${e.value}', 'description': null},
          ],
        ),
      );

    testWidgets('sees every class with its teacher and can search', (tester) async {
      await pumpApp(tester, server: adminAttendanceServer(), saved: sessionFor(Role.admin));
      await tap(tester, byKey('tile_attendances'));
      expect(find.textContaining('Sita Sharma'), findsOneWidget);
      await tester.enterText(byKey('class_search'), 'python');
      await tester.pumpAndSettle();
      expect(byKey('class_21'), findsNothing);
      expect(find.text('No class matches "python".'), findsOneWidget);
    });

    testWidgets('changes attendance settings; bad values are stopped', (tester) async {
      final server = adminAttendanceServer();
      await pumpApp(tester, server: server, saved: sessionFor(Role.admin));
      await tap(tester, byKey('tile_attendances'));
      await tap(tester, byKey('att_settings'));

      await tester.enterText(byKey('set_lp_weight'), '2');
      await tap(tester, byKey('save_settings'));
      expect(find.text('Between 0 and 1'), findsOneWidget);
      expect(server.calls('PUT', '/admin/settings'), isEmpty);

      await tester.enterText(byKey('set_lp_weight'), '0.5');
      await tester.enterText(byKey('set_late_streak_absent'), '0');
      await tap(tester, byKey('save_settings'));
      expect(bodyOf(server.calls('PUT', '/admin/settings').single), {'lp_weight': 0.5, 'late_streak_absent': 0});
      expect(find.text('Settings saved'), findsOneWidget);
    });
  });
}
