import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/core/router.dart';
import 'package:mit_college/data/models.dart';
import 'package:mit_college/features/admin/admin_common.dart';
import 'package:mit_college/features/auth/auth_controller.dart';

import 'admin_test.dart' show FakeFiles, tap;
import 'grades_test.dart' show byKey, go, server;
import 'support.dart';

Map<String, dynamic> course(
  String code,
  String name, {
  num? credits = 3,
  String? letter,
  num? points,
  String? status,
}) => {
  'code': code,
  'name': name,
  'credits': credits,
  'earned': letter == null ? 0 : credits ?? 0,
  'letter': letter,
  'points': points,
  'status': status ?? 'completed',
};

Map<String, dynamic> historyJson({num? total = 120, bool missing = false}) => {
  'student': {'id': 31, 'student_no': '115 472', 'full_name': 'Asha Rai'},
  'program': {
    'code': 'BIT',
    'name': 'Bachelor of Information Technology',
    'total_credits': total,
    'started': '2025-03-03',
    'active': true,
  },
  'gpa': 3.8,
  'letter': 'B',
  'credits': 45,
  'credits_missing': missing,
  'sessions': [
    {
      'name': '2025 Spring Session 2',
      'start_date': '2025-03-03',
      'courses': [
        course('INT 100', 'Introduction to Information Technology', letter: 'A', points: 4),
        course('COM 200', 'Public Speaking', letter: 'B', points: 3),
      ],
      'credits': 6,
      'gpa': 3.5,
      'letter': 'B',
    },
    {
      'name': '2026 Fall Session 1',
      'start_date': '2026-10-05',
      'courses': [
        course('CSE 220', 'Principles of Software Engineering', status: 'enrolled'),
        course('CSE 215', 'Data Structures', status: 'waiting', credits: null),
      ],
      'credits': 0,
      'gpa': null,
      'letter': null,
    },
  ],
};

void main() {
  testWidgets('student: GPA, credits, sessions and the PDF, on a small phone', (tester) async {
    tester.view
      ..physicalSize = const Size(320, 640)
      ..devicePixelRatio = 1;
    addTearDown(tester.view.reset);
    final files = FakeFiles();
    final fake = server(Role.student)
      ..on('GET', '/me/history', (_) => (200, historyJson()))
      ..on('GET', '/me/history/pdf', (_) => (200, Uint8List.fromList([37, 80, 68, 70])));
    await pumpApp(
      tester,
      server: fake,
      saved: sessionFor(Role.student),
      overrides: [fileAccessProvider.overrideWithValue(files)],
    );
    await go(tester, '/grades');
    await tap(tester, byKey('open_history'));

    expect(tester.widget<Text>(byKey('history_gpa')).data, '3.80 GPA (B)');
    expect(tester.widget<Text>(byKey('history_credits')).data, '45 / 120');
    expect(find.text('BIT – Bachelor of Information Technology'), findsOneWidget);
    expect(find.text('Started Mon 3 Mar 2025'), findsOneWidget);
    expect(byKey('history_credits_missing'), findsNothing);
    expect(byKey('nav_home'), findsOneWidget); // the bottom bar stays

    await tap(tester, byKey('history_pdf'));
    expect(files.savedName, 'academic_history_115_472.pdf');
    expect(files.savedBytes, [37, 80, 68, 70]);
    expect(files.savedMime, 'application/pdf');

    final list = find.descendant(of: byKey('history'), matching: find.byType(Scrollable));
    await tester.scrollUntilVisible(find.text('Total · 6 credits earned'), 150, scrollable: list);
    expect(find.text('3.50 GPA (B)'), findsOneWidget);
    expect(find.text('INT 100 · 3 credits'), findsOneWidget);
    await tester.scrollUntilVisible(find.text('Total · 0 credits earned'), 150, scrollable: list);
    expect(find.text('Enrolled'), findsOneWidget);
    expect(find.text('Waiting for grade'), findsOneWidget);
    expect(find.text('CSE 215 · credits not set'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets('admin: any student, without program credits, and a note about missing credits', (tester) async {
    final fake = server(Role.admin)
      ..on('GET', '/admin/students/31/history', (_) => (200, historyJson(total: null, missing: true)));
    await pumpApp(tester, server: fake, saved: sessionFor(Role.admin));
    await go(tester, '/admin/students/31/history');
    expect(find.text('Asha Rai · 115 472'), findsOneWidget);
    expect(tester.widget<Text>(byKey('history_credits')).data, '45');
    expect(byKey('history_credits_missing'), findsOneWidget);
    expect(fake.calls('GET', '/me/history'), isEmpty);
  });

  test('teachers cannot open it; a student cannot open another student', () {
    final teacher = LoggedIn(sessionFor(Role.teacher));
    final student = LoggedIn(sessionFor(Role.student));
    expect(redirectFor(teacher, '/history'), '/');
    expect(redirectFor(teacher, '/admin/students/31/history'), '/');
    expect(redirectFor(student, '/admin/students/31/history'), '/');
    expect(redirectFor(student, '/history'), isNull);
  });
}
