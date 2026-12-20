/// Stage 10c: search (grouped results, each opens its screen) and the student's My teachers list.
library;

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/data/models.dart';
import 'package:mit_college/data/search_models.dart';
import 'package:mit_college/features/profile/profile_screen.dart';
import 'package:mit_college/features/search/search_screen.dart';

import 'support.dart';

Future<void> tap(WidgetTester tester, String key) async {
  await tester.tap(find.byKey(Key(key)));
  await tester.pumpAndSettle();
}

Future<void> type(WidgetTester tester, String text) async {
  await tester.enterText(find.byKey(const Key('search_field')), text);
  await tester.pump(SearchScreen.wait + const Duration(milliseconds: 50));
  await tester.pumpAndSettle();
}

Map<String, dynamic> hit(String kind, int id, String title, {String subtitle = '', int? offering, int? program}) => {
  'kind': kind,
  'id': id,
  'title': title,
  'subtitle': subtitle,
  'offering_id': offering,
  'program_id': program,
};

FakeServer searchServer(Role role, List<Map<String, dynamic>> hits) => FakeServer()
  ..on('GET', '/me', (_) => (200, userJson(role)))
  ..on('GET', '/me/home', (_) => (200, <String, dynamic>{}))
  ..on('GET', '/me/notifications/unread', (_) => (200, {'unread': 0}))
  ..on('GET', '/search', (r) => (200, {'query': r.queryParameters['q'], 'hits': hits}));

void main() {
  group('search', () {
    testWidgets('waits for 2 letters, then shows the hits in groups', (tester) async {
      final server = searchServer(Role.teacher, [
        hit('assignment', 9, 'Network essay', subtitle: 'Assignment · IT101 · N', offering: 21),
        hit('class', 21, 'IT101 · N', subtitle: 'Information Technology · Jan-Feb 2027'),
        hit('student', 7, 'Asha Rai', subtitle: 'S001'),
      ]);
      await pumpApp(tester, saved: sessionFor(Role.teacher), server: server);
      await tap(tester, 'nav_search');
      await type(tester, 'n');
      expect(server.calls('GET', '/search'), isEmpty);
      expect(find.byKey(const Key('search_start')), findsOneWidget);

      await type(tester, 'ne');
      expect(server.calls('GET', '/search').single.queryParameters['q'], 'ne');
      // the groups come in a fixed order: Students, ..., Classes, Assignments
      final headings = ['group_student', 'group_class', 'group_assignment'];
      final ys = [for (final k in headings) tester.getTopLeft(find.byKey(Key(k))).dy];
      expect(ys, [...ys]..sort());
      expect(find.text('Asha Rai'), findsOneWidget);
      expect(find.text('Assignment · IT101 · N'), findsOneWidget);
    });

    testWidgets('typing fast asks the server only once', (tester) async {
      final server = searchServer(Role.student, []);
      await pumpApp(tester, saved: sessionFor(Role.student), server: server);
      await tap(tester, 'nav_search');
      for (final text in ['ne', 'net', 'netw']) {
        await tester.enterText(find.byKey(const Key('search_field')), text);
        await tester.pump(const Duration(milliseconds: 100));
      }
      await tester.pump(SearchScreen.wait);
      await tester.pumpAndSettle();
      expect(server.calls('GET', '/search').map((r) => r.queryParameters['q']), ['netw']);
      expect(find.byKey(const Key('search_nothing')), findsOneWidget);
    });

    testWidgets('a hit opens its screen', (tester) async {
      final server = searchServer(Role.student, [hit('dq', 9, 'DQ 1.1', subtitle: 'DQ · IT101 · N', offering: 21)]);
      await pumpApp(tester, saved: sessionFor(Role.student), server: server);
      await tap(tester, 'nav_search');
      await type(tester, 'dq');
      await tap(tester, 'hit_dq_9');
      expect(server.calls('GET', '/assignments/9'), isNotEmpty);
    });
  });

  test('where each hit goes, per role', () {
    SearchHit h(String kind, {int? program}) =>
        SearchHit(kind: kind, id: 5, title: '', subtitle: '', programId: program);
    expect(h('class').routeFor(Role.student), '/course/my/5');
    expect(h('class').routeFor(Role.teacher), '/assignments/class/5');
    expect(h('class').routeFor(Role.admin), '/admin/classes/5');
    expect(h('assignment').routeFor(Role.student), '/assignments/5');
    expect(h('student').routeFor(Role.teacher), '/students/5');
    expect(h('student').routeFor(Role.admin), '/admin/students/5');
    expect(h('teacher').routeFor(Role.admin), '/admin/teachers/5');
    expect(h('subject', program: 2).routeFor(Role.admin), '/admin/programs/2');
    expect(h('teacher').routeFor(Role.student), isNull);
  });

  group('My teachers (student)', () {
    Map<String, dynamic> teacher(int id, String name, {String? email = 'anita@college.edu'}) => {
      'teacher_id': id,
      'full_name': name,
      'designation': 'Lecturer',
      'email': email,
      'offering_id': 21,
      'subject_code': 'IT101',
      'subject_name': 'Information Technology',
      'section_name': 'N',
    };

    testWidgets('the Teachers tile lists them; tap opens the class chat; ✉ opens the mail app', (tester) async {
      final opened = <Uri>[];
      final server = searchServer(
        Role.student,
        [],
      )..on('GET', '/me/teachers', (_) => (200, [teacher(3, 'Anita Sharma'), teacher(4, 'Rajesh Thapa', email: null)]));
      await pumpApp(
        tester,
        saved: sessionFor(Role.student),
        server: server,
        overrides: [
          openLinkProvider.overrideWithValue((uri) async {
            opened.add(uri);
            return true;
          }),
        ],
      );
      await tester.ensureVisible(find.byKey(const Key('tile_teachers')));
      await tester.pumpAndSettle();
      await tap(tester, 'tile_teachers');
      expect(find.text('My teachers'), findsOneWidget);
      expect(find.textContaining('IT101 · N · Information Technology'), findsNWidgets(2));
      expect(find.textContaining('anita@college.edu'), findsOneWidget);
      expect(find.byKey(const Key('email_4_21')), findsNothing); // no email: no button

      await tap(tester, 'email_3_21');
      expect(opened.single.toString(), 'mailto:anita@college.edu');

      await tap(tester, 'teacher_3_21');
      expect(server.calls('GET', '/offerings/21/messages'), isNotEmpty);
    });

    testWidgets('no classes: a short message', (tester) async {
      final server = searchServer(Role.student, [])..on('GET', '/me/teachers', (_) => (200, <dynamic>[]));
      await pumpApp(tester, saved: sessionFor(Role.student), server: server);
      await tester.ensureVisible(find.byKey(const Key('tile_teachers')));
      await tester.pumpAndSettle();
      await tap(tester, 'tile_teachers');
      expect(find.byKey(const Key('no_teachers')), findsOneWidget);
    });
  });
}
