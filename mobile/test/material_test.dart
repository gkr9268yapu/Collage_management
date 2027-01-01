/// What belongs to a document or a link (Stage 19): who opened it, emojis, questions, and the tab in Reports.
library;

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/core/push.dart';
import 'package:mit_college/core/router.dart';
import 'package:mit_college/data/models.dart';
import 'package:mit_college/features/auth/auth_controller.dart';
import 'package:mit_college/features/profile/profile_screen.dart' show openLinkProvider;

import 'admin_test.dart' show offering;
import 'attendance_test.dart' show byKey;
import 'notices_test.dart' show asha, bina, go, sita;
import 'office_test.dart' show founder, saved, serverFor, tap;
import 'reports_test.dart' show report;
import 'support.dart';

Map<String, dynamic> resource(int id, {bool link = false, Map<String, dynamic> more = const {}}) => {
  'id': id,
  'offering_id': 21,
  'title': link ? 'Online compiler' : 'Week 1 slides',
  'description': null,
  'file': link ? null : {'id': 71, 'name': 'slides.pptx', 'mime_type': 'application/x', 'size_bytes': 2048},
  'url': link ? 'https://www.programiz.com/c' : null,
  'created_at': '2026-12-20T04:00:00',
  'reactions': {'counts': <String, int>{}, 'mine': null},
  'questions': 0,
  'open_questions': 0,
  ...more,
};

Map<String, dynamic> post(
  int id,
  Map<String, dynamic> author,
  String? body, {
  bool right = false,
  bool removed = false,
  bool change = false,
  bool remove = false,
}) => {
  'id': id,
  'author': author,
  'body': body,
  'created_at': '2027-01-02T04:00:00',
  'changed_at': null,
  'from_teacher': author['role'] != 'student',
  'is_right': right,
  'removed': removed,
  'can_change': change,
  'can_remove': remove,
};

Map<String, dynamic> questions(List<Object> all, {bool ask = false, bool answer = true, bool mark = false}) => {
  'resource_id': 1,
  'title': 'Week 1 slides',
  'questions': all,
  'can_ask': ask,
  'can_answer': answer,
  'can_mark': mark,
};

FakeServer server(Session s, List<Map<String, dynamic>> documents, {List<Map<String, dynamic>> links = const []}) =>
    serverFor(s)
      ..on('GET', '/me/home', (_) => (200, <String, dynamic>{}))
      ..on('GET', '/offerings/21', (_) => (200, offering(21)))
      ..on(
        'GET',
        '/offerings/21/resources',
        (_) => (
          200,
          {
            'documents': documents,
            'links': links,
            'can_edit': s.user.role != Role.student,
            'can_react': s.user.role == Role.student,
            'other_classes': <Object>[],
            'max_file_mb': 1,
          },
        ),
      );

void main() {
  final student = saved(Role.student), teacher = saved(Role.teacher), office = saved(Role.admin);

  test('pages and notifications', () {
    String? to(Session s, String page) => redirectFor(LoggedIn(s), page);
    expect(to(student, '/resources/1/questions'), isNull);
    expect(to(teacher, '/resources/1/questions'), isNull);
    expect(to(student, '/opened/resource/1'), '/');
    for (final s in [teacher, office, founder]) {
      expect(to(s, '/opened/resource/1'), isNull);
    }
    expect(to(founder, '/office/reports/material/21'), isNull);
    expect(to(office, '/office/reports/material/21'), isNull);
    final management = saved(Role.staff, levels: ['management'], rights: ['decide_access', 'see_reports']);
    expect(to(management, '/office/reports'), isNull);
    expect(to(management, '/office/reports/material/21'), '/'); // names of teachers

    for (final type in ['question', 'answer']) {
      final data = {'type': type, 'offering_id': '21', 'resource_id': '7'};
      expect(routeForPush(data, Role.student), '/resources/7/questions');
    }
    expect(pageForBell('/resources/7/questions'), ('questions', 7));
    expect(pageForBell('/resources/class/21'), ('resources', 21));
  });

  testWidgets('a student: the own tick, emojis, and a link counts when it is opened', (tester) async {
    final link = resource(2, link: true, more: {'i_opened': false});
    final s =
        server(
            student,
            [
              resource(
                1,
                more: {
                  'i_opened': true,
                  'reactions': {
                    'counts': {'heart': 3},
                    'mine': 'heart',
                  },
                },
              ),
            ],
            links: [link],
          )
          ..on('PUT', '/resources/1/reaction', (_) => (200, {'counts': <String, int>{}, 'mine': null}))
          ..on('PUT', '/resources/2/reaction', (_) => (200, {'counts': <String, int>{}, 'mine': null}))
          ..on('POST', '/resources/2/opened', (_) {
            link['i_opened'] = true;
            return (204, null);
          });
    await pumpApp(
      tester,
      saved: student,
      server: s,
      overrides: [openLinkProvider.overrideWithValue((_) async => true)],
    );
    await go(tester, '/resources/class/21');
    expect(byKey('teacher_sees'), findsOneWidget);
    expect(byKey('i_opened_1'), findsOneWidget);
    expect(byKey('i_opened_2'), findsNothing);
    expect(find.textContaining('Opened by'), findsNothing); // only the teacher sees how many
    await tap(tester, byKey('resource_2'));
    expect(s.calls('POST', '/resources/2/opened'), hasLength(1));
    expect(byKey('i_opened_2'), findsOneWidget);

    expect(find.text('❤️ 3'), findsOneWidget);
    expect(byKey('react_1'), findsNothing); // one emoji each
    await tap(tester, byKey('react_1_heart')); // again: taken away
    expect(bodyOf(s.calls('PUT', '/resources/1/reaction').single), {'emoji': null});
    await tap(tester, byKey('react_2'));
    await tap(tester, byKey('emoji_idea'));
    expect(bodyOf(s.calls('PUT', '/resources/2/reaction').single), {'emoji': 'idea'});
  });

  testWidgets('a teacher sees who opened it and reminds the others', (tester) async {
    var reminded = false;
    final s =
        server(teacher, [
            resource(
              1,
              more: {
                'opened': 1,
                'students': 2,
                'questions': 2,
                'open_questions': 1,
                'reactions': {
                  'counts': {'like': 1},
                  'mine': null,
                },
              },
            ),
          ])
          ..on(
            'GET',
            '/resources/1/opened',
            (_) => (
              200,
              {
                'id': 1,
                'title': 'Week 1 slides',
                'opened': [
                  {
                    'student': asha,
                    'first_at': '2027-01-01T04:15:00',
                    'last_at': '2027-01-02T04:15:00',
                    'emoji': 'like',
                  },
                ],
                'not_opened': [
                  {'student': bina, 'first_at': null, 'last_at': null, 'emoji': null},
                ],
                'can_remind': !reminded,
                'reminded_at': reminded ? '2027-01-02T05:00:00' : null,
              },
            ),
          )
          ..on('POST', '/resources/1/remind', (_) {
            reminded = true;
            return (204, null);
          });
    await pumpApp(tester, saved: teacher, server: s);
    await go(tester, '/resources/class/21');
    expect(byKey('teacher_sees'), findsNothing);
    expect(find.text('1 without an answer'), findsOneWidget);
    await tap(tester, byKey('react_1_like')); // a teacher only looks at the emojis
    expect(byKey('react_1'), findsNothing);
    await tap(tester, find.text('Opened by 1 of 2'));
    expect(find.text('Not opened yet, 1'), findsOneWidget);
    expect(find.textContaining('First Fri 1 Jan 2027'), findsOneWidget);
    expect(find.textContaining('Last Sat 2 Jan 2027'), findsOneWidget);
    expect(find.text('👍'), findsOneWidget);
    await tap(tester, find.text('Remind 1 student'));
    expect(s.calls('POST', '/resources/1/remind'), hasLength(1));
    expect(byKey('remind'), findsNothing);
    expect(find.textContaining('One reminder a day.'), findsOneWidget);
  });

  testWidgets('a student asks, answers a classmate, changes and removes the own text', (tester) async {
    final s = server(student, [resource(1)])
      ..on(
        'GET',
        '/resources/1/questions',
        (_) => (
          200,
          questions([
            {
              'question': post(10, bina, 'What is a loop?'),
              'answers': [
                post(11, sita, 'It repeats.', right: true),
                post(12, asha, 'For and while', change: true, remove: true),
              ],
              'answered': true,
            },
            {
              'question': post(13, bina, null, removed: true),
              'answers': [post(14, sita, 'Yes')],
              'answered': true,
            },
          ], ask: true),
        ),
      )
      ..on('POST', '/resources/1/questions', (_) => (201, post(20, asha, 'x')))
      ..on('POST', '/questions/10/answers', (_) => (201, post(21, asha, 'x')))
      ..on('PUT', '/questions/12', (_) => (200, post(12, asha, 'x')))
      ..on('DELETE', '/questions/12', (_) => (204, null));
    await pumpApp(tester, saved: student, server: s);
    await go(tester, '/resources/class/21');
    await tap(tester, byKey('questions_1'));
    expect(find.text('Answered'), findsOneWidget);
    expect(find.text('Right answer'), findsOneWidget);
    expect(find.text('Asha Rai (you)'), findsOneWidget);
    expect(find.text('This question was removed by the student who asked it.'), findsOneWidget);
    expect(byKey('post_menu_11'), findsNothing);
    expect(find.text('The whole class reads it with your name.'), findsOneWidget);

    Future<void> send(String text) async {
      await tester.enterText(byKey('question_text'), text);
      await tap(tester, byKey('question_send'));
    }

    await tap(tester, byKey('question_send')); // nothing written: nothing sent
    await send(' Is there a video? ');
    expect(bodyOf(s.calls('POST', '/resources/1/questions').single), {'body': 'Is there a video?'});
    await tap(tester, byKey('answer_10'));
    expect(find.text('Answer to Bina Thapa'), findsOneWidget);
    await send('Look at page 4');
    expect(bodyOf(s.calls('POST', '/questions/10/answers').single), {'body': 'Look at page 4'});
    expect(byKey('writing_about'), findsNothing); // the next text is a new question again

    await tap(tester, byKey('post_menu_12'));
    await tap(tester, find.text('Change'));
    expect(find.widgetWithText(TextField, 'For and while'), findsOneWidget);
    await send('For, while and do');
    expect(bodyOf(s.calls('PUT', '/questions/12').single), {'body': 'For, while and do'});

    await tap(tester, byKey('post_menu_12'));
    await tap(tester, find.text('Remove'));
    expect(find.text('You cannot bring it back.'), findsOneWidget);
    await tap(tester, byKey('confirm_yes'));
    expect(s.calls('DELETE', '/questions/12'), hasLength(1));
  });

  testWidgets('a problem keeps what was typed', (tester) async {
    final s = server(student, [])
      ..on('GET', '/resources/1/questions', (_) => (200, questions([], ask: true)))
      ..on('POST', '/resources/1/questions', (_) => (409, {'detail': 'This session is over'}));
    await pumpApp(tester, saved: student, server: s);
    await go(tester, '/resources/1/questions');
    expect(find.text('No questions yet. Ask the first one.'), findsOneWidget);
    await tester.enterText(byKey('question_text'), 'Hello?');
    await tap(tester, byKey('question_send'));
    expect(find.text('This session is over'), findsOneWidget);
    expect(find.text('Hello?'), findsOneWidget);
  });

  testWidgets('a teacher has the open questions on Home, answers, and marks the right answer', (tester) async {
    Map<String, dynamic> open(int id) => {
      'id': id,
      'resource_id': 1,
      'offering_id': 21,
      'title': 'Week 1 slides',
      'body': 'Question $id',
      'author': 'Bina Thapa',
      'subject_code': 'IT101',
      'section_name': 'N',
      'created_at': '2027-01-02T04:00:00',
    };
    var waiting = [for (var i = 10; i < 15; i++) open(i)];
    final s = server(teacher, [])
      ..on('GET', '/me/home', (_) => (200, {'questions': waiting}))
      ..on(
        'GET',
        '/resources/1/questions',
        (_) => (
          200,
          questions([
            {
              'question': post(10, bina, 'Question 10', remove: true),
              'answers': [post(12, asha, 'For and while', remove: true)],
              'answered': false,
            },
          ], mark: true),
        ),
      )
      ..on('PUT', '/questions/12/right', (_) => (200, post(12, asha, 'x')));
    await pumpApp(tester, saved: teacher, server: s);
    expect(find.descendant(of: byKey('open_questions'), matching: find.text('5')), findsOneWidget);
    expect(byKey('open_question_13'), findsNothing);
    await tap(tester, find.text('Show all 5'));
    expect(byKey('open_question_14'), findsOneWidget);
    expect(find.textContaining('Bina Thapa, IT101, section N. Week 1 slides'), findsWidgets);

    await tester.ensureVisible(byKey('open_question_10'));
    await tap(tester, byKey('open_question_10'));
    expect(find.text('Open'), findsOneWidget);
    expect(byKey('question_text'), findsNothing); // a teacher answers, and does not ask
    await tap(tester, byKey('answer_10'));
    expect(byKey('question_text'), findsOneWidget);
    await tap(tester, byKey('writing_cancel'));
    expect(byKey('question_text'), findsNothing);
    await tap(tester, byKey('post_menu_12'));
    waiting = [];
    await tap(tester, find.text('Mark as right'));
    expect(bodyOf(s.calls('PUT', '/questions/12/right').single), {'right': true});
    await tap(tester, find.byType(BackButton));
    expect(byKey('open_questions'), findsNothing);
  });

  group('Reports, study material', () {
    Map<String, dynamic> numbers({int? percent = 40}) => {
      'documents': 3,
      'links': 1,
      'opened_percent': percent,
      'questions': 2,
      'open_questions': 1,
    };
    Map<String, dynamic> oneClass() => {
      'offering': offering(21),
      'students': 2,
      'opened': 3,
      'possible': 8,
      ...numbers(),
    };

    testWidgets('by teacher and by course, down to the names', (tester) async {
      final s = serverFor(founder)
        ..on('GET', '/reports', (_) => (200, report()))
        ..on('GET', '/academic-sessions', (_) => (200, <Object>[]))
        ..on(
          'GET',
          '/reports/material',
          (_) => (
            200,
            {
              'session_id': 5,
              'session': 'Nov-Dec 2026',
              'teachers': [
                {
                  'id': 2,
                  'name': 'Sita Sharma',
                  ...numbers(),
                  'classes': [oneClass()],
                },
                {'id': 6, 'name': 'Ram Karki', ...numbers(percent: null), 'classes': <Object>[]},
              ],
              'subjects': [
                {
                  'id': 3,
                  'name': 'Information Technology (IT101)',
                  ...numbers(),
                  'classes': [oneClass()],
                },
              ],
            },
          ),
        )
        ..on(
          'GET',
          '/reports/material/21',
          (_) => (
            200,
            [
              {
                'id': 7,
                'title': 'Week 1 slides',
                'is_link': false,
                'created_at': '2026-12-20T04:00:00',
                'opened': 1,
                'students': 2,
                'questions': 2,
                'open_questions': 1,
              },
            ],
          ),
        )
        ..on(
          'GET',
          '/resources/7/opened',
          (_) => (
            200,
            {
              'id': 7,
              'title': 'Week 1 slides',
              'opened': <Object>[],
              'not_opened': [
                {'student': bina, 'first_at': null, 'last_at': null, 'emoji': null},
              ],
              'can_remind': false,
              'reminded_at': null,
            },
          ),
        );
      await pumpApp(tester, saved: founder, server: s);
      await go(tester, '/office/reports');
      await tap(tester, find.text('Material'));
      expect(byKey('choose_program'), findsNothing);
      expect(find.text('40%'), findsOneWidget);
      expect(find.text('–'), findsOneWidget); // nothing to open yet
      await tap(tester, byKey('material_2'));
      expect(byKey('material_class_21'), findsOneWidget);
      await tap(tester, find.text('By course'));
      await tap(tester, byKey('material_3'));
      await tap(tester, byKey('material_class_21'));
      expect(find.text('1 of 2'), findsOneWidget);
      await tap(tester, byKey('material_resource_7'));
      expect(find.text('Bina Thapa'), findsOneWidget);
      expect(byKey('remind'), findsNothing); // the founder only looks
    });

    testWidgets('management does not have this tab', (tester) async {
      final m = saved(Role.staff, levels: ['management'], rights: ['decide_access', 'see_reports']);
      await pumpApp(tester, saved: m, server: serverFor(m)..on('GET', '/reports', (_) => (200, report())));
      await go(tester, '/office/reports');
      expect(find.text('Admission'), findsOneWidget);
      expect(find.text('Material'), findsNothing);
    });
  });
}
