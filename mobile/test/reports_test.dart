/// The page Reports in the app (Stage 13): who has it, the numbers, and the filters.
library;

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/core/router.dart';
import 'package:mit_college/data/models.dart';
import 'package:mit_college/features/auth/auth_controller.dart';

import 'attendance_test.dart' show byKey;
import 'office_test.dart' show founder, saved, serverFor, tap;
import 'support.dart';

Map<String, dynamic> counts(String? name, int studying, [int added = 0, int dropped = 0, int passed = 0]) => {
  'name': name,
  'studying': studying,
  'added': added,
  'dropped_out': dropped,
  'passed_out': passed,
};

Map<String, dynamic> session(int id, String name, int studying, int added, int dropped, int passed) => {
  'id': id,
  'name': name,
  'studying': studying,
  'added': added,
  'dropped_out': dropped,
  'passed_out': passed,
};

Map<String, dynamic> report({int? program, int sessionId = 5}) => {
  'sessions': [
    {'id': 5, 'name': 'Nov-Dec 2026', 'running': true},
    {'id': 4, 'name': 'Sep-Oct 2026', 'running': false},
  ],
  'programs': [
    {'id': 1, 'code': 'BIT', 'name': 'Bachelor of IT'},
    {'id': 2, 'code': 'BBA', 'name': 'Bachelor of Business'},
  ],
  'session_id': sessionId,
  'program_id': program,
  'studying': {'total': 10, 'women': 6, 'men': 3, 'other': 0, 'unknown': 1, 'on_break': 2, 'no_class': 1},
  'by_session': [session(4, 'Sep-Oct 2026', 6, 8, 3, 0), if (sessionId == 5) session(5, 'Nov-Dec 2026', 9, 4, 1, 2)],
  'provinces': [
    {
      'name': 'Bagmati',
      'kind': 'nepal',
      'count': 7,
      'places': [
        {'name': 'Kathmandu', 'count': 5},
        {'name': 'Kavrepalanchok', 'count': 2},
        {'name': 'Dhading', 'count': 0},
      ],
    },
    {'name': 'Karnali', 'kind': 'nepal', 'count': 0, 'places': <Object>[]},
    {'name': 'Not filled in', 'kind': 'unknown', 'count': 3, 'places': <Object>[]},
  ],
  'by_program': [
    {
      'id': 1,
      'code': 'BIT',
      'name': 'Bachelor of IT',
      'sections': [counts('N', 5, 2), counts(null, 1)],
    },
    if (program == null)
      {
        'id': 2,
        'code': 'BBA',
        'name': 'Bachelor of Business',
        'sections': [counts('A', 4, 2, 1, 2)],
      },
  ],
};

void main() {
  test('who has Reports in the app', () {
    String? go(Session s) => redirectFor(LoggedIn(s), '/office/reports');
    for (final s in [
      founder,
      saved(Role.admin),
      saved(Role.teacher, levels: ['admin']),
      saved(Role.staff, levels: ['management'], rights: ['decide_access', 'see_reports']),
    ]) {
      expect(go(s), isNull);
    }
    for (final s in [
      saved(Role.student),
      saved(Role.teacher),
      saved(Role.staff, levels: ['management'], rights: ['decide_access']),
      saved(Role.staff, levels: ['management'], rights: ['see_reports']), // only looks: the website
      saved(Role.staff, levels: ['numbers']),
    ]) {
      expect(go(s), '/');
    }
  });

  testWidgets('the founder sees the numbers and opens a province and a program', (tester) async {
    final server = serverFor(founder)..on('GET', '/reports', (_) => (200, report()));
    await pumpApp(tester, saved: founder, server: server);
    await tap(tester, byKey('tile_reports'));
    Finder within(String card, Finder f) => find.descendant(of: byKey(card), matching: f);

    expect(within('studying_now', find.text('10')), findsOneWidget);
    expect(within('studying_now', find.text('60%')), findsOneWidget);
    expect(within('studying_now', find.text('Other')), findsNothing); // 0 is not shown
    expect(find.text('2 more on a study break.'), findsOneWidget);
    expect(find.text('1 is not in a class yet, and is not counted as added.'), findsOneWidget);

    final list = find.byType(Scrollable).first;
    await tester.scrollUntilVisible(find.text('3 more than the session before.'), 200, scrollable: list);
    expect(find.bySemanticsLabel('Sep-Oct 2026: 6, Nov-Dec 2026: 9'), findsOneWidget);
    expect(find.text('Studying at the end of each session (1 more not in a class yet)'), findsOneWidget);
    await tester.scrollUntilVisible(byKey('came_and_left'), 200, scrollable: list);
    await tester.drag(list, const Offset(0, -250));
    await tester.pumpAndSettle();
    expect(find.bySemanticsLabel('Sep-Oct 2026: 8'), findsOneWidget);
    await tap(tester, byKey('show_1')); // dropped out
    expect(find.bySemanticsLabel('Sep-Oct 2026: 3'), findsOneWidget);
    expect(find.bySemanticsLabel('Nov-Dec 2026: 1'), findsOneWidget);

    await tester.scrollUntilVisible(find.text('7 of 10 students'), 200, scrollable: list);
    expect(find.descendant(of: byKey('address_filled'), matching: find.text('70%')), findsOneWidget);
    await tester.scrollUntilVisible(byKey('province_Bagmati'), 200, scrollable: list);
    expect(find.text('Kathmandu'), findsNothing);
    await tap(tester, find.text('Bagmati'));
    expect(find.text('Kathmandu'), findsOneWidget);
    expect(find.text('Dhading'), findsNothing); // nobody from there
    await tester.scrollUntilVisible(find.text('Nobody from Karnali.'), 200, scrollable: list);

    await tester.scrollUntilVisible(byKey('program_1'), 200, scrollable: list);
    await tap(tester, find.text('BIT'));
    await tester.scrollUntilVisible(find.text('None yet'), 200, scrollable: list);
    expect(find.text('All'), findsOneWidget);
  });

  testWidgets('chooses a program and a session', (tester) async {
    final server = serverFor(founder)
      ..on('GET', '/reports', (r) {
        final program = r.queryParameters['program_id'] as int?;
        return (200, report(program: program, sessionId: r.queryParameters['session_id'] as int? ?? 5));
      });
    await pumpApp(tester, saved: founder, server: server);
    await tap(tester, byKey('tile_reports'));
    expect(find.text('All programs'), findsOneWidget);
    expect(find.descendant(of: byKey('choose_session'), matching: find.text('Nov-Dec 2026')), findsOneWidget);
    await tap(tester, byKey('choose_program'));
    await tap(tester, byKey('choice_1'));
    await tap(tester, byKey('choose_session'));
    await tap(tester, byKey('choice_4'));
    expect(server.calls('GET', '/reports').last.queryParameters, {'session_id': 4, 'program_id': 1});
    final list = find.byType(Scrollable).first;
    await tester.scrollUntilVisible(find.textContaining('From the second session on'), 200, scrollable: list);
    await tester.scrollUntilVisible(find.text('In Sep-Oct 2026'), 200, scrollable: list);
    await tester.scrollUntilVisible(find.text('None yet'), 200, scrollable: list);
  });

  testWidgets('a problem can be tried again', (tester) async {
    var down = true;
    final server = serverFor(founder)
      ..on('GET', '/reports', (_) => down ? (500, <String, dynamic>{'detail': 'x'}) : (200, report()));
    await pumpApp(tester, saved: founder, server: server);
    await tap(tester, byKey('tile_reports'));
    down = false;
    await tap(tester, find.text('Try again'));
    expect(byKey('studying_now'), findsOneWidget);
  });

  testWidgets('a new college, on a small phone with large letters', (tester) async {
    tester.view.physicalSize = const Size(320, 640);
    tester.view.devicePixelRatio = 1;
    tester.platformDispatcher.textScaleFactorTestValue = 1.3;
    addTearDown(tester.view.reset);
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    final empty = {
      ...report(),
      'sessions': <Object>[],
      'programs': <Object>[],
      'session_id': null,
      'studying': {'total': 0, 'women': 0, 'men': 0, 'other': 0, 'unknown': 0, 'on_break': 0, 'no_class': 0},
      'by_session': <Object>[],
      'provinces': <Object>[],
      'by_program': <Object>[],
    };
    var now = empty;
    final server = serverFor(founder)..on('GET', '/reports', (_) => (200, now));
    await pumpApp(tester, saved: founder, server: server);
    await tap(tester, byKey('tile_reports'));
    final list = find.byType(Scrollable).first;
    expect(find.text('No session has started yet.', skipOffstage: false), findsWidgets);
    await tester.scrollUntilVisible(find.text('No programs yet.'), 200, scrollable: list);
    now = report();
    await tester.drag(list, const Offset(0, 3000));
    await tester.pumpAndSettle();
    await tester.drag(list, const Offset(0, 500)); // pull down: ask again
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(byKey('program_1'), 200, scrollable: list);
    await tap(tester, find.text('BIT'));
    expect(tester.takeException(), isNull); // nothing runs over its edge
  });
}
