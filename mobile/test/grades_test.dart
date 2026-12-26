import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/core/router.dart';
import 'package:mit_college/data/grade_models.dart';
import 'package:mit_college/data/models.dart';
import 'package:mit_college/features/auth/auth_controller.dart';

import 'admin_test.dart' show offering, session, tap;
import 'assignments_test.dart' show assignmentJson, person, resultJson, rulesJson;
import 'support.dart';

Finder byKey(String k) => find.byKey(Key(k));

// ---------- sample data: this college's example (72.8 -> C) ----------
const parts = [
  {'id': null, 'name': 'Attendance', 'type': 'attendance', 'max_marks': 68, 'typed': false},
  {'id': 1, 'name': 'DQ', 'type': 'discussion', 'max_marks': 10, 'typed': false},
  {'id': 2, 'name': 'Assignments', 'type': 'assignment', 'max_marks': 12, 'typed': false},
  {'id': 3, 'name': 'Class activity', 'type': 'other', 'max_marks': 10, 'typed': true},
];

const gradeC = {
  'total': 72.8,
  'max_total': 100,
  'percent': 72.8,
  'letter': 'C',
  'points': 2.0,
  'description': 'The student met minimum class requirements satisfactorily.',
};

Map<String, dynamic> item(int id, String kind, String label, num? marks, {bool counted = true, bool outside = false}) =>
    {
      'assignment_id': id,
      'kind': kind,
      'label': label,
      'week_no': 1,
      'title': 'Work $id',
      'max_marks': 10,
      'marks': marks,
      'status': marks == null ? 'missing' : 'graded',
      'outside_app': outside,
      'counted': counted,
    };

Map<String, dynamic> studentGradesJson() => {
  'offering': offering(21),
  'student': {'id': 31, 'student_no': '115472', 'full_name': 'Asha Rai'},
  'dqs': [item(5, 'discussion', 'W1 DQ1', 9), item(6, 'discussion', 'W1 DQ2', 7, outside: true)],
  'assignments': [
    item(7, 'assignment', 'Week 1', 8),
    item(8, 'assignment', 'Week 2', null),
    item(9, 'assignment', 'Week 3', null, counted: false),
  ],
  'parts': [
    {
      'component_id': null,
      'name': 'Attendance',
      'type': 'attendance',
      'max_marks': 68,
      'earned': 51,
      'note': '75% of 4 days',
    },
    {
      'component_id': 1,
      'name': 'DQ',
      'type': 'discussion',
      'max_marks': 10,
      'earned': 8,
      'note': '16 of 20 marks so far',
    },
    {
      'component_id': 2,
      'name': 'Assignments',
      'type': 'assignment',
      'max_marks': 12,
      'earned': 4.8,
      'note': '8 of 20 marks so far',
    },
    {'component_id': 3, 'name': 'Class activity', 'type': 'other', 'max_marks': 10, 'earned': 9, 'note': null},
  ],
  'attendance': {
    'days': 4,
    'present': 3,
    'late': 0,
    'absent': 1,
    'late_as_absent': 0,
    'points': 3,
    'percent': 75,
    'marks': 51,
  },
  'grade': gradeC,
  'session_ended': true,
  'published': true,
};

/// During the session: no letter, but the total so far.
Map<String, dynamic> duringSessionJson() {
  final j = studentGradesJson();
  return {
    ...j,
    'so_far': {'total': 72.8, 'max_total': 100},
    'grade': null,
    'session_ended': false,
    'published': false,
  };
}

Map<String, dynamic> gradebookJson({num? activity = 9, bool ended = true, bool published = false}) => {
  'offering': offering(21),
  'parts': parts,
  'students': [
    {
      'student': {'id': 31, 'student_no': '115472', 'full_name': 'Asha Rai'},
      'parts': [51, 8, 4.8, activity],
      'grade': gradeC,
    },
    {
      'student': {'id': 32, 'student_no': '115473', 'full_name': 'Bikash Lama'},
      'parts': [68, null, null, null],
      'grade': {'total': 68, 'max_total': 100, 'percent': 68, 'letter': 'D', 'points': 1.0, 'description': null},
    },
  ],
  'can_edit': true,
  'session_ended': ended,
  'published': published,
  'published_at': published ? '2027-03-01T10:00:00' : null,
  'can_publish': ended,
};

FakeServer server(Role role) => FakeServer()
  ..on('GET', '/me', (_) => (200, userJson(role)))
  ..on('GET', '/academic-sessions', (_) => (200, [session(11, 'Jan-Feb 2027', 'current')]))
  ..on('GET', '/offerings/mine', (_) => (200, [offering(21)]))
  ..on('GET', '/offerings/21', (_) => (200, offering(21)))
  ..on('GET', '/assignment-rules', (_) => (200, rulesJson))
  ..on(
    'GET',
    '/me/grades',
    (_) => (
      200,
      [
        {'offering': offering(21), 'grade': gradeC},
      ],
    ),
  )
  ..on('GET', '/me/grades/21', (_) => (200, studentGradesJson()))
  ..on('GET', '/offerings/21/grades', (_) => (200, gradebookJson()))
  ..on('PUT', '/offerings/21/grades', (_) => (200, gradebookJson(activity: 9.5)))
  ..on('GET', '/offerings/21/grades/students/31', (_) => (200, studentGradesJson()));

Future<FakeServer> start(WidgetTester tester, Role role, [FakeServer? s]) async {
  final fake = s ?? server(role);
  await pumpApp(tester, server: fake, saved: sessionFor(role));
  return fake;
}

/// Open a screen by its path (as the app's buttons do).
Future<void> go(WidgetTester tester, String path) async {
  final container = ProviderScope.containerOf(tester.element(find.byKey(const Key('tile_grid'))));
  container.read(routerProvider).push(path);
  await tester.pumpAndSettle();
}

void main() {
  group('rules in the app', () {
    test('grade text and numbers', () {
      expect(Grade.fromJson(gradeC).text, '72.8 / 100 · 72.8% · C (2.00)');
      expect(num2(4.8), '4.8');
      expect(num2(76.0), '76');
      expect(num2(1 / 3 * 10), '3.33');
    });

    test('students cannot open the gradebook; staff cannot open student grade pages', () {
      final student = LoggedIn(sessionFor(Role.student));
      final teacher = LoggedIn(sessionFor(Role.teacher));
      expect(redirectFor(student, '/grades/class/21'), '/');
      expect(redirectFor(student, '/grades/my/21'), isNull);
      expect(redirectFor(teacher, '/grades/my/21'), '/');
      expect(redirectFor(teacher, '/course/my/21'), '/');
      expect(redirectFor(teacher, '/grades/class/21/enter/3'), isNull);
      expect(redirectFor(teacher, '/admin/grade-scale'), '/');
    });
  });

  group('student', () {
    testWidgets('Grade tile: subjects with letter, then every DQ, assignments, class activity, attendance, total', (
      tester,
    ) async {
      await start(tester, Role.student);
      await tap(tester, byKey('tile_grade'));
      expect(find.text('72.8 / 100 · 72.8% · C (2.00)', findRichText: true), findsNothing); // inside the subtitle
      expect(find.textContaining('72.8 / 100 · 72.8% · C (2.00)'), findsOneWidget);
      await tap(tester, byKey('my_grade_21'));

      expect(tester.widget<Text>(byKey('grade_letter')).data, 'C');
      expect(tester.widget<Text>(byKey('grade_total')).data, 'Total 72.8 / 100');
      expect(tester.widget<Text>(byKey('work_totals')).data, 'DQ 8 / 10 · Assignments 4.8 / 12');
      // week 1: every DQ separately, in order, then the assignment
      final labels = tester
          .widgetList<Text>(find.descendant(of: byKey('block_week_1'), matching: find.byType(Text)))
          .map((t) => t.data)
          .toList();
      expect(labels.indexOf('DQ 1') < labels.indexOf('DQ 2'), isTrue);
      expect(labels.indexOf('DQ 2') < labels.indexOf('Assignment'), isTrue);
      expect(find.textContaining('marked outside the app'), findsOneWidget);
      // never handed in and closed = 0; open work has no mark: "–"
      expect(tester.widget<Text>(byKey('item_marks_8')).data, '0');
      expect(find.textContaining('not handed in'), findsOneWidget);
      expect(tester.widget<Text>(byKey('item_marks_9')).data, '–');
      expect(tester.widget<Text>(byKey('block_week_1_total')).data, '24 / 50');
      await tester.scrollUntilVisible(byKey('block_week_2'), 200, scrollable: find.byType(Scrollable).last);
      expect(find.descendant(of: byKey('block_week_2'), matching: find.text('Not added yet')), findsOneWidget);
      await tester.scrollUntilVisible(byKey('block_attendance'), 200, scrollable: find.byType(Scrollable).last);
      expect(tester.widget<Text>(byKey('block_part_3_total')).data, '9 / 10');
      expect(tester.widget<Text>(byKey('block_attendance_total')).data, '51 / 68');
    });

    testWidgets('during the session: the total so far, no letter', (tester) async {
      final s = server(Role.student)
        ..on(
          'GET',
          '/me/grades',
          (_) => (
            200,
            [
              {
                'offering': offering(21),
                'grade': null,
                'so_far': {'total': 72.8, 'max_total': 100},
              },
            ],
          ),
        )
        ..on('GET', '/me/grades/21', (_) => (200, duringSessionJson()));
      await start(tester, Role.student, s);
      await tap(tester, byKey('tile_grade'));
      expect(find.textContaining('Total so far 72.8 / 100'), findsOneWidget);
      await tap(tester, byKey('my_grade_21'));
      expect(byKey('grade_waiting'), findsOneWidget);
      expect(tester.widget<Text>(byKey('grade_letter')).data, '–');
      expect(tester.widget<Text>(byKey('grade_total')).data, 'Total so far 72.8 / 100');
      expect(tester.widget<Text>(byKey('item_marks_5')).data, '9'); // shows right away
      await tester.scrollUntilVisible(byKey('block_attendance'), 200, scrollable: find.byType(Scrollable).last);
      expect(tester.widget<Text>(byKey('block_part_3_total')).data, '9 / 10');
      expect(tester.widget<Text>(byKey('block_attendance_total')).data, '51 / 68');
    });

    testWidgets('Course tile: one subject shows attendance and each mark', (tester) async {
      final s = server(Role.student)
        ..on('GET', '/me/attendance/21', (_) => (404, {'detail': 'not in this test'}))
        ..on(
          'GET',
          '/offerings/21/assignments',
          (_) => (
            200,
            [
              assignmentJson(
                staff: false,
                mine: resultJson(
                  status: 'graded',
                  at: '2027-01-23T15:00:00',
                  late: 2,
                  marks: 95,
                  penalty: 20,
                  finalMarks: 76,
                ),
              ),
            ],
          ),
        );
      await start(tester, Role.student, s);
      await tap(tester, byKey('tile_course'));
      await tap(tester, byKey('course_21'));
      expect(find.text('Marks 76 / 100 · −20% late'), findsOneWidget);
      await tap(tester, byKey('course_grade'));
      expect(byKey('grades_view'), findsOneWidget);
    });
  });

  group('teacher', () {
    testWidgets('gradebook: one row per student, then type class activity for the class', (tester) async {
      final s = await start(tester, Role.teacher);
      await tap(tester, byKey('tile_grade'));
      await tap(tester, byKey('grade_class_21'));
      expect(
        tester.widget<Text>(byKey('gradebook_parts')).data,
        'Parts: Attendance 68 + DQ 10 + Assignments 12 + Class activity 10',
      );
      expect(find.textContaining('Total 68 / 100 · 68% · D (1.00)'), findsOneWidget);

      await tap(tester, byKey('enter_button_3'));
      expect(tester.widget<TextField>(byKey('enter_mark_31')).controller!.text, '9');
      await tester.enterText(byKey('enter_mark_31'), '11');
      await tap(tester, byKey('save_marks'));
      expect(find.text('Marks must be from 0 to 10'), findsOneWidget);
      expect(s.calls('PUT', '/offerings/21/grades'), isEmpty);

      await tester.enterText(byKey('enter_mark_31'), '9.5');
      await tester.enterText(byKey('enter_mark_32'), '7');
      await tester.pump(const Duration(seconds: 5));
      await tap(tester, byKey('save_marks'));
      expect(bodyOf(s.calls('PUT', '/offerings/21/grades').single), {
        'component_id': 3,
        'marks': [
          {'student_id': 31, 'marks': 9.5},
          {'student_id': 32, 'marks': 7.0},
        ],
      });
    });

    testWidgets('a corrected mark stays (1.27); the menu has the change history', (tester) async {
      final j = gradebookJson(ended: false);
      const by = {'by': 'College Office', 'locked': true};
      final book = {
        ...j,
        'students': [
          for (final (i, s) in (j['students'] as List).indexed)
            {
              ...(s as Map<String, dynamic>),
              'corrections': [null, null, null, if (i == 0) by else null],
            },
        ],
      };
      final s = server(Role.teacher)
        ..on('GET', '/offerings/21/grades', (_) => (200, book))
        ..on('GET', '/changes', (_) => (200, <Object>[]));
      await start(tester, Role.teacher, s);
      await tap(tester, byKey('tile_grade'));
      await tap(tester, byKey('grade_class_21'));
      expect(find.textContaining('Set by College Office'), findsOneWidget);
      await tap(tester, byKey('enter_button_3'));
      expect(tester.widget<TextField>(byKey('enter_mark_31')).enabled, isFalse);
      expect(tester.widget<TextField>(byKey('enter_mark_32')).enabled, isTrue);
      await tap(tester, byKey('mark_locked_31'));
      expect(find.textContaining('Ask College Office if it is wrong'), findsOneWidget);
      await tester.pageBack();
      await tester.pumpAndSettle();
      await tap(tester, byKey('gradebook_menu'));
      await tap(tester, byKey('grade_changes'));
      expect(s.calls('GET', '/changes').single.queryParameters['offering_id'], 21);
    });

    testWidgets('adds an extra part to this class; removing one with marks asks first', (tester) async {
      final j = gradebookJson(ended: false);
      const mine = {'id': 9, 'name': 'Quiz', 'type': 'other', 'max_marks': 5, 'typed': true, 'class_only': true};
      final book = {
        ...j,
        'parts': [...parts, mine],
        'students': [
          for (final (i, s) in (j['students'] as List).indexed)
            {
              ...(s as Map<String, dynamic>),
              'parts': [...(s['parts'] as List), if (i == 0) 4 else null],
              'so_far': {'total': 76.8, 'max_total': 105},
              'grade': null,
            },
        ],
      };
      final s = server(Role.teacher)
        ..on('GET', '/offerings/21/grades', (_) => (200, book))
        ..on('PUT', '/offerings/21/grade-parts', (_) => (200, {'subject_id': 3, 'parts': parts, 'total_max': 100}));
      await start(tester, Role.teacher, s);
      await tap(tester, byKey('tile_grade'));
      await tap(tester, byKey('grade_class_21'));
      expect(find.textContaining('Total so far 76.8 / 105'), findsWidgets);
      await tap(tester, byKey('class_parts'));
      expect(tester.widget<TextField>(byKey('class_part_name_0')).controller!.text, 'Quiz'); // not the subject's parts
      await tap(tester, byKey('class_part_remove_0'));
      await tap(tester, byKey('class_part_add'));
      await tap(tester, byKey('class_parts_save'));
      expect(find.text('Each part needs a name and full marks'), findsOneWidget);
      await tester.pump(const Duration(seconds: 5));
      await tester.enterText(byKey('class_part_name_0'), 'Class participation');
      await tester.enterText(byKey('class_part_max_0'), '10');
      await tap(tester, byKey('class_parts_save'));
      expect(find.text('Remove Quiz?'), findsOneWidget);
      expect(s.calls('PUT', '/offerings/21/grade-parts'), isEmpty);
      await tap(tester, byKey('remove_part_confirm'));
      expect(bodyOf(s.calls('PUT', '/offerings/21/grade-parts').single), {
        'remove_marks': true,
        'parts': [
          {'id': null, 'name': 'Class participation', 'max_marks': 10.0},
        ],
      });
      expect(find.text('Parts saved'), findsOneWidget);
    });

    testWidgets('during the session there is no publish button', (tester) async {
      final s = server(Role.teacher)..on('GET', '/offerings/21/grades', (_) => (200, gradebookJson(ended: false)));
      await start(tester, Role.teacher, s);
      await tap(tester, byKey('tile_grade'));
      await tap(tester, byKey('grade_class_21'));
      expect(byKey('publish_waiting'), findsOneWidget);
      expect(byKey('publish_grades'), findsNothing);
    });

    testWidgets('after the session ends: publish to students, then unpublish', (tester) async {
      var published = false;
      final s = server(Role.teacher)
        ..on('GET', '/offerings/21/grades', (_) => (200, gradebookJson(published: published)))
        ..on('POST', '/offerings/21/grades/publish', (r) {
          published = bodyOf(r)['publish'] as bool;
          return (200, gradebookJson(published: published));
        });
      await start(tester, Role.teacher, s);
      await tap(tester, byKey('tile_grade'));
      await tap(tester, byKey('grade_class_21'));
      expect(find.text('Not published to students yet'), findsOneWidget);
      await tap(tester, byKey('publish_grades'));
      expect(bodyOf(s.calls('POST', '/offerings/21/grades/publish').single), {'publish': true});
      expect(find.text('Published to students'), findsOneWidget);

      await tester.pump(const Duration(seconds: 5));
      await tap(tester, byKey('unpublish_grades'));
      await tap(tester, byKey('unpublish_confirm'));
      expect(bodyOf(s.calls('POST', '/offerings/21/grades/publish').last), {'publish': false});
      expect(find.text('Not published to students yet'), findsOneWidget);
    });

    testWidgets('taps a student who handed in nothing and types a mark for outside work', (tester) async {
      final s = server(Role.teacher)
        ..on('GET', '/offerings/21/assignments', (_) => (200, [assignmentJson()]))
        ..on('GET', '/assignments/5', (_) => (200, assignmentJson()))
        ..on(
          'GET',
          '/assignments/5/submissions',
          (_) => (
            200,
            [
              {
                'student': person(32, '115473', 'Bikash Lama'),
                'enrolled': true,
                'submission_id': null,
                'result': resultJson(),
              },
            ],
          ),
        )
        ..on(
          'PUT',
          '/assignments/5/students/32/grade',
          (_) => (
            200,
            {
              'id': 80,
              'assignment_id': 5,
              'student': person(32, '115473', 'Bikash Lama'),
              'answer_text': null,
              'files': <Object>[],
              'result': resultJson(status: 'graded', at: '2027-01-23T15:00:00', marks: 7, finalMarks: 7),
            },
          ),
        );
      await start(tester, Role.teacher, s);
      await tap(tester, byKey('tile_assignments'));
      await tap(tester, byKey('as_class_21'));
      await tap(tester, byKey('as_5'));
      await tap(tester, byKey('row_32'));
      expect(byKey('outside_dialog'), findsOneWidget);
      await tester.enterText(byKey('outside_marks'), '7');
      await tester.enterText(byKey('outside_feedback'), 'Sent on WhatsApp');
      await tap(tester, byKey('outside_save'));
      expect(bodyOf(s.calls('PUT', '/assignments/5/students/32/grade').single), {
        'marks': 7.0,
        'feedback': 'Sent on WhatsApp',
      });
      expect(find.text('Mark saved for Bikash Lama'), findsOneWidget);
    });
  });

  group('admin', () {
    testWidgets('sets the mark parts of a subject: attendance is fixed, total adds up', (tester) async {
      final s = server(Role.admin)
        ..on(
          'GET',
          '/admin/subjects/3/grade-components',
          (_) => (
            200,
            {
              'subject_id': 3,
              'parts': [parts.first],
              'total_max': 68,
            },
          ),
        )
        ..on(
          'PUT',
          '/admin/subjects/3/grade-components',
          (_) => (200, {'subject_id': 3, 'parts': parts, 'total_max': 100}),
        );
      await start(tester, Role.admin, s);
      await go(tester, '/admin/subjects/3/parts?name=IT101');
      expect(byKey('part_attendance'), findsOneWidget);
      await tap(tester, byKey('part_add')); // DQ
      await tester.enterText(byKey('part_max_0'), '10');
      await tap(tester, byKey('part_add')); // Assignments
      await tester.enterText(byKey('part_max_1'), '12');
      await tap(tester, byKey('part_add')); // Class activity
      await tester.enterText(byKey('part_max_2'), '10');
      await tester.pumpAndSettle();
      expect(tester.widget<Text>(byKey('parts_total')).data, 'Total out of 100');
      await tap(tester, byKey('parts_save'));
      final body = bodyOf(s.calls('PUT', '/admin/subjects/3/grade-components').single);
      expect(
        [for (final c in body['components'] as List) ((c as Map)['name'], c['type'], c['max_marks'])],
        [('DQ', 'discussion', 10.0), ('Assignments', 'assignment', 12.0), ('Class activity', 'other', 10.0)],
      );
      expect(find.text('Saved: total out of 100'), findsOneWidget);
    });

    testWidgets('edits the letter table', (tester) async {
      final s = server(Role.admin)
        ..on(
          'GET',
          '/grade-scale',
          (_) => (
            200,
            [
              {'letter': 'A', 'min_percent': 90, 'points': 4, 'description': null},
              {'letter': 'F', 'min_percent': 0, 'points': 0, 'description': null},
            ],
          ),
        )
        ..on('PUT', '/admin/grade-scale', (r) => (200, bodyOf(r)['rows']));
      await start(tester, Role.admin, s);
      await tap(tester, byKey('tile_grade'));
      await tap(tester, byKey('open_scale'));
      await tester.enterText(byKey('scale_min_0'), '85');
      await tap(tester, byKey('scale_save'));
      final rows = bodyOf(s.calls('PUT', '/admin/grade-scale').single)['rows'] as List;
      expect((rows.first as Map)['min_percent'], 85.0);
      expect(find.text('Letter grades saved'), findsOneWidget);
    });
  });
}
