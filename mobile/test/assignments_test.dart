import 'dart:convert';

import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/features/rich_text/rich_answer.dart';
import 'package:mit_college/features/rich_text/rich_editor.dart';
import 'package:mit_college/features/rich_text/rich_fonts.dart';
import 'package:mit_college/features/rich_text/rich_model.dart' show fonts;
import 'package:mit_college/core/router.dart';
import 'package:mit_college/data/assignment_models.dart';
import 'package:mit_college/data/assignment_repository.dart';
import 'package:mit_college/data/models.dart';
import 'package:mit_college/features/assignments/assignment_providers.dart';
import 'package:mit_college/features/auth/auth_controller.dart';

import 'admin_test.dart' show offering, session, tap;
import 'support.dart';

/// Types into the answer editor (it is not a normal text field).
Future<void> writeAnswer(WidgetTester tester, String text) async {
  final c = tester.widget<RichEditor>(find.byKey(const Key('answer_text'))).controller;
  c.quill.replaceText(0, 0, text, TextSelection.collapsed(offset: text.length));
  await tester.pumpAndSettle();
}

Finder byKey(String k) => find.byKey(Key(k));

// ---------- sample data (server time: Sat 23 Jan 2027 15:00 UTC) ----------
const nowUtc = '2027-01-23T15:00:00';

Map<String, dynamic> resultJson({
  String status = 'missing',
  String? at,
  int late = 0,
  num? marks,
  num penalty = 0,
  bool waived = false,
  num? finalMarks,
  String? feedback,
  bool returned = false,
  String? note,
}) => {
  'returned': returned,
  'return_note': note,
  'status': status,
  'submitted_at': at,
  'late_days': late,
  'marks': marks,
  'penalty_percent': penalty,
  'penalty_waived': waived,
  'waive_reason': null,
  'final_marks': finalMarks,
  'feedback': feedback,
};

Map<String, dynamic> assignmentJson({
  int id = 5,
  String kind = 'assignment',
  int week = 3,
  String title = 'Week 3 essay',
  bool published = true,
  String due = '2027-01-22T10:00:00',
  bool open = true,
  bool staff = true,
  Map<String, dynamic>? mine,
  int submitted = 1,
}) => {
  'id': id,
  'offering_id': 21,
  'kind': kind,
  'week_no': week,
  'title': title,
  'description': 'Write about networks',
  'max_marks': 100,
  'due_at': due,
  'end_at': '2027-01-25T10:00:00',
  'published': published,
  'questions': ['What is a network?'],
  'now': nowUtc,
  'open': open,
  'penalty_per_day': 10,
  'counts': staff ? {'students': 2, 'submitted': submitted, 'late': 1, 'graded': 0} : null,
  'mine': staff ? null : (mine ?? resultJson()),
};

Map<String, dynamic> person(int id, String login, String name, [String role = 'student']) => {
  'id': id,
  'login_id': login,
  'full_name': name,
  'role': role,
};

Map<String, dynamic> submissionJson({
  int id = 70,
  String text = 'My essay',
  List<Map<String, dynamic>>? format,
  Map<String, dynamic>? result,
  List<Map<String, dynamic>> replies = const [],
  List<Map<String, dynamic>> written = const [],
  bool canChange = false,
  List<Map<String, dynamic>> versions = const [],
}) => {
  'can_change': canChange,
  'versions': versions,
  'id': id,
  'assignment_id': 5,
  'student': person(31, '115472', 'Asha Rai'),
  'answer_text': text,
  'answer_format': format,
  'files': [
    {'id': 9, 'name': 'essay.pdf', 'mime_type': 'application/pdf', 'size_bytes': 2048},
  ],
  'result': result ?? resultJson(status: 'late', at: '2027-01-23T15:00:00', late: 2),
  'replies': replies,
  'replies_written': written,
};

const rulesJson = {
  'assignments_per_week': 1,
  'dq_per_week_min': 2,
  'dq_per_week_max': 3,
  'late_penalty_percent': 10,
  'late_days': 3,
};

FakeServer baseServer(Role role) => FakeServer()
  ..on('GET', '/me', (_) => (200, userJson(role)))
  ..on('GET', '/academic-sessions', (_) => (200, [session(11, 'Jan-Feb 2027', 'current')]))
  ..on('GET', '/offerings/mine', (_) => (200, [offering(21)]))
  ..on('GET', '/offerings/21', (_) => (200, offering(21)))
  ..on('GET', '/assignment-rules', (_) => (200, rulesJson));

FakeServer teacherServer() => baseServer(Role.teacher)
  ..on(
    'GET',
    '/offerings/21/assignments',
    (_) => (
      200,
      [assignmentJson(), assignmentJson(id: 6, kind: 'discussion', title: 'DQ 1', published: false, submitted: 0)],
    ),
  )
  ..on('GET', '/assignments/5', (_) => (200, assignmentJson()))
  ..on(
    'GET',
    '/assignments/5/submissions',
    (_) => (
      200,
      [
        {
          'student': person(31, '115472', 'Asha Rai'),
          'enrolled': true,
          'submission_id': 70,
          'result': resultJson(status: 'late', at: '2027-01-23T15:00:00', late: 2),
        },
        {
          'student': person(32, '115473', 'Bikash Lama'),
          'enrolled': true,
          'submission_id': null,
          'result': resultJson(),
        },
      ],
    ),
  )
  ..on('GET', '/submissions/70', (_) => (200, submissionJson()))
  ..on('PUT', '/submissions/70/grade', (r) {
    final b = bodyOf(r);
    final marks = b['marks'] as num;
    final waived = b['waive_penalty'] as bool;
    return (
      200,
      submissionJson(
        result: resultJson(
          status: 'graded',
          at: '2027-01-23T15:00:00',
          late: 2,
          marks: marks,
          penalty: waived ? 0 : 20,
          waived: waived,
          finalMarks: waived ? marks : marks * 0.8,
        ),
      ),
    );
  });

class FakeAttachments implements AttachmentAccess {
  List<PickedFile> next = [];
  final saved = <String>[];
  PickedFile? nextPhoto;
  @override
  Future<List<PickedFile>> pickFiles() async => next;
  @override
  Future<PickedFile?> pickPhoto() async => nextPhoto;
  @override
  Future<bool> save(String name, List<int> bytes, String mimeType) async {
    saved.add(name);
    return true;
  }
}

Future<FakeServer> open(WidgetTester tester, Role role, FakeServer server, {FakeAttachments? files}) async {
  await pumpApp(
    tester,
    server: server,
    saved: sessionFor(role),
    overrides: [attachmentAccessProvider.overrideWithValue(files ?? FakeAttachments())],
  );
  await tap(tester, byKey('tile_assignments'));
  await tap(tester, byKey('as_class_21'));
  return server;
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  setUpAll(() => loadFonts(fonts)); // so that they don't arrive in the middle of a test

  group('rules in the app', () {
    test('late penalty: 10% of the given marks per late day, can be removed', () {
      expect(finalAfterPenalty(95, 2, 10), 76);
      expect(finalAfterPenalty(95, 2, 10, waived: true), 95);
      expect(finalAfterPenalty(8, 0, 10), 8);
      expect(finalAfterPenalty(50, 12, 10), 0); // never below 0
    });

    test('late days counted from the due time (each started day)', () {
      final a = Assignment.fromJson(assignmentJson()); // due 22 Jan 10:00, now 23 Jan 15:00
      expect(a.lateDaysNow, 2);
      expect(Assignment.fromJson(assignmentJson(due: '2027-01-24T10:00:00')).lateDaysNow, 0);
      expect(const AssignmentRules().weekPlan, '1 assignment and 2–3 DQ');
    });

    test('students cannot open teacher pages and teachers cannot hand in', () {
      final student = LoggedIn(sessionFor(Role.student));
      final teacher = LoggedIn(sessionFor(Role.teacher));
      expect(redirectFor(student, '/assignments/class/21/new'), '/');
      expect(redirectFor(student, '/assignments/5/edit'), '/');
      expect(redirectFor(student, '/submissions/70'), '/');
      expect(redirectFor(student, '/assignments/5/hand-in'), isNull);
      expect(redirectFor(teacher, '/assignments/5/hand-in'), '/');
      expect(redirectFor(teacher, '/submissions/70'), isNull);
      expect(redirectFor(student, '/assignments/5/discussion'), isNull);
    });
  });

  group('teacher', () {
    testWidgets('a mark that the admin corrected can be read, not changed (1.27)', (tester) async {
      final result = {
        ...resultJson(status: 'graded', at: '2027-01-23T15:00:00', marks: 60, finalMarks: 60),
        'correction': {'by': 'College Office', 'locked': true},
      };
      final server = teacherServer()..on('GET', '/submissions/70', (_) => (200, submissionJson(result: result)));
      await open(tester, Role.teacher, server);
      await tap(tester, byKey('as_5'));
      await tap(tester, byKey('row_31'));
      expect(find.textContaining('College Office set this, so it stays.'), findsOneWidget);
      expect(tester.widget<TextField>(byKey('grade_marks')).enabled, isFalse);
      expect(tester.widget<FilledButton>(byKey('grade_save')).onPressed, isNull);
    });

    testWidgets('sees every week with what it has and what is expected', (tester) async {
      await open(tester, Role.teacher, teacherServer());
      expect(find.text('Each week: 1 assignment and 2–3 DQ.'), findsOneWidget);
      expect(byKey('week_1'), findsOneWidget);
      expect(tester.widget<Text>(byKey('week_count_3')).data, '1 assignment · 1 DQ');
      expect(find.text('1/2 in'), findsOneWidget);
      expect(find.text('Draft'), findsOneWidget);
      await tester.scrollUntilVisible(byKey('week_8'), 200, scrollable: find.byType(Scrollable).last);
      expect(byKey('week_8'), findsOneWidget);
    });

    testWidgets('creates an assignment: needs a due date, closing date = due + 3 days', (tester) async {
      final server = teacherServer()
        ..on(
          'POST',
          '/offerings/21/assignments',
          (r) => (201, assignmentJson(id: 7, title: bodyOf(r)['title'] as String)),
        )
        ..on('GET', '/assignments/7', (_) => (200, assignmentJson(id: 7, title: 'Networks')))
        ..on('GET', '/assignments/7/submissions', (_) => (200, <Object>[]));
      await open(tester, Role.teacher, server);
      await tap(tester, byKey('add_week_4'));
      await tester.enterText(byKey('as_title'), 'Networks');
      await tap(tester, byKey('as_add_question'));
      await tester.enterText(byKey('as_q_0'), 'What is TCP?');
      await tap(tester, byKey('as_publish'));
      expect(find.text('Choose the due date'), findsOneWidget);
      expect(server.calls('POST', '/offerings/21/assignments'), isEmpty);
      await tester.pump(const Duration(seconds: 5)); // let the message go away
      await tester.pumpAndSettle();

      await tap(tester, byKey('as_due'));
      await tap(tester, find.text('OK')); // date
      await tap(tester, find.text('OK')); // time
      expect(find.textContaining('(due + 3 days)'), findsOneWidget);
      await tap(tester, byKey('as_publish'));
      final body = bodyOf(server.calls('POST', '/offerings/21/assignments').single);
      expect(body['week_no'], 4);
      expect(body['kind'], 'assignment');
      expect(body['questions'], ['What is TCP?']);
      expect(body['publish'], true);
      expect(body['due_at'], isNotNull);
      expect(body['end_at'], isNull); // the server sets due + 3 days
      expect(find.text('Networks'), findsWidgets); // now on the new assignment's page
    });

    testWidgets('marks a late answer: 20% is cut, and can be removed with a reason', (tester) async {
      final files = FakeAttachments();
      final server = await open(tester, Role.teacher, teacherServer(), files: files);
      await tap(tester, byKey('as_5'));
      expect(find.text('1 of 2 handed in · 1 late · 0 marked'), findsOneWidget);
      await tap(tester, byKey('row_31'));
      expect(find.textContaining('2 days late'), findsWidgets);

      server.on('GET', '/files/9', (_) => (200, 'pdf'));
      await tap(tester, byKey('download_9'));
      expect(files.saved, ['essay.pdf']);

      await tester.enterText(byKey('grade_marks'), '95');
      await tester.pumpAndSettle();
      expect(tester.widget<Text>(byKey('grade_final')).data, 'Final: 76 / 100');

      await tap(tester, byKey('grade_waive'));
      expect(tester.widget<Text>(byKey('grade_final')).data, 'Final: 95 / 100');
      await tap(tester, byKey('grade_save'));
      expect(find.text('Write the reason for removing the late penalty'), findsOneWidget);
      expect(server.calls('PUT', '/submissions/70/grade'), isEmpty);

      await tester.enterText(byKey('grade_reason'), 'Medical note');
      await tester.enterText(byKey('grade_feedback'), 'Well done');
      await tap(tester, byKey('grade_save'));
      final body = bodyOf(server.calls('PUT', '/submissions/70/grade').single);
      expect(body, {'marks': 95.0, 'feedback': 'Well done', 'waive_penalty': true, 'waive_reason': 'Medical note'});
      expect(find.text('Marks saved: 95 / 100  (late penalty removed)'), findsOneWidget);
    });

    testWidgets('gives work back with a message', (tester) async {
      final server = await open(tester, Role.teacher, teacherServer())
        ..on('POST', '/submissions/70/give-back', (_) => (200, submissionJson()));
      await tap(tester, byKey('as_5'));
      await tap(tester, byKey('row_31'));
      await tester.scrollUntilVisible(byKey('give_back'), 200, scrollable: find.byType(Scrollable).first);
      await tap(tester, byKey('give_back'));
      await tester.enterText(byKey('give_back_note'), ' Wrong file ');
      await tap(tester, byKey('give_back_yes'));
      expect(bodyOf(server.calls('POST', '/submissions/70/give-back').single), {'note': 'Wrong file'});
      expect(find.text('Given back to Asha Rai'), findsOneWidget);
    });

    testWidgets('work that was given back says so, and is not given back twice', (tester) async {
      final server = teacherServer()
        ..on(
          'GET',
          '/submissions/70',
          (_) => (
            200,
            submissionJson(
              result: resultJson(status: 'submitted', at: nowUtc, returned: true, note: 'Wrong file'),
            ),
          ),
        );
      await open(tester, Role.teacher, server);
      await tap(tester, byKey('as_5'));
      await tap(tester, byKey('row_31'));
      await tester.scrollUntilVisible(byKey('grade_save'), 200, scrollable: find.byType(Scrollable).first);
      expect(find.textContaining('Wrong file'), findsOneWidget);
      expect(byKey('give_back'), findsNothing);
    });

    testWidgets('the change history of the class opens from its work', (tester) async {
      await open(tester, Role.teacher, teacherServer()..on('GET', '/changes', (_) => (200, <Object>[])));
      await tap(tester, byKey('work_changes'));
      expect(find.text('Change history'), findsOneWidget);
    });
  });

  group('student', () {
    FakeServer studentServer({Map<String, dynamic>? a, Map<String, dynamic>? mine}) {
      final json = a ?? assignmentJson(staff: false, due: '2027-01-24T10:00:00');
      return baseServer(Role.student)
        ..on('GET', '/offerings/21/assignments', (_) => (200, [json]))
        ..on('GET', '/assignments/5', (_) => (200, json))
        ..on('GET', '/assignments/5/submission/mine', (_) => (200, mine))
        ..on(
          'POST',
          '/assignments/5/submission',
          (_) => (
            200,
            submissionJson(
              result: resultJson(status: 'submitted', at: nowUtc),
            ),
          ),
        );
    }

    for (final (name, work, empty) in [('nothing given yet', 0, 8), ('one assignment in week 3', 1, 7)]) {
      testWidgets('Course: the subject page lists every week ($name)', (tester) async {
        final json = assignmentJson(staff: false, due: '2027-01-24T10:00:00');
        final server = studentServer()..on('GET', '/offerings/21/assignments', (_) => (200, [if (work == 1) json]));
        await pumpApp(tester, server: server, saved: sessionFor(Role.student));
        await tap(tester, byKey('tile_course'));
        await tap(tester, byKey('course_21'));
        for (var w = 1; w <= 8; w++) {
          expect(find.text('Week $w'), findsOneWidget);
        }
        expect(find.text('Not added yet'), findsNWidgets(empty));
        expect(
          find.descendant(of: byKey('week_3'), matching: byKey('course_item_5')),
          work == 1 ? findsOneWidget : findsNothing,
        );
      });
    }

    testWidgets('hands in text and a file', (tester) async {
      final files = FakeAttachments()
        ..next = [
          const PickedFile('answer.pdf', [1, 2, 3]),
        ];
      final server = await open(tester, Role.student, studentServer(), files: files);
      expect(find.text('Not submitted'), findsOneWidget);
      expect(find.text('Not added yet'), findsWidgets); // the other weeks are listed too
      await tap(tester, byKey('as_5'));
      expect(find.text('You have not handed in yet.'), findsOneWidget);
      await tap(tester, byKey('hand_in'));
      await writeAnswer(tester, 'A network links computers.');
      await tap(tester, byKey('attach'));
      expect(byKey('new_answer.pdf'), findsOneWidget);
      await tap(tester, byKey('send_answer'));

      final form = server.calls('POST', '/assignments/5/submission').single.data as FormData;
      final fields = Map.fromEntries(form.fields);
      expect((fields['answer_text'], fields['keep_file_ids']), ('A network links computers.', ''));
      expect(fields['answer_format'], contains('Times New Roman')); // a new answer starts in APA 7
      expect(form.files.single.value.filename, 'answer.pdf');
      expect(find.text('Handed in'), findsOneWidget);
    });

    testWidgets('a formatted answer is sent with its format, and shown formatted', (tester) async {
      const format = [
        {
          'insert': 'Point',
          'attributes': {'bold': true},
        },
        {
          'insert': '\n',
          'attributes': {'list': 'bullet'},
        },
      ];
      final server = await open(tester, Role.student, studentServer());
      await tap(tester, byKey('as_5'));
      await tap(tester, byKey('hand_in'));
      tester.widget<RichEditor>(byKey('answer_text')).controller.pasteHtml('<ul><li><b>Point</b></li></ul>');
      await tester.pumpAndSettle();
      server.on('GET', '/assignments/5/submission/mine', (_) => (200, submissionJson(text: 'Point', format: format)));
      await tap(tester, byKey('send_answer'));
      final form = server.calls('POST', '/assignments/5/submission').single.data as FormData;
      expect(jsonDecode(Map.fromEntries(form.fields)['answer_format']!), format);
      expect(find.byType(RichAnswer), findsOneWidget);
    });

    testWidgets('is warned before handing in late', (tester) async {
      final server = await open(tester, Role.student, studentServer(a: assignmentJson(staff: false)));
      await tap(tester, byKey('as_5'));
      expect(tester.widget<Text>(byKey('late_warning')).data, contains('2 days late (−20% of your marks)'));
      await tap(tester, byKey('hand_in'));
      await writeAnswer(tester, 'Sorry, late');
      await tap(tester, byKey('send_answer'));
      expect(find.text('Hand in late?'), findsOneWidget);
      await tap(tester, find.text('Cancel'));
      expect(server.calls('POST', '/assignments/5/submission'), isEmpty);
    });

    testWidgets('sees why work was given back, and may hand in after the closing date', (tester) async {
      final back = resultJson(status: 'submitted', at: nowUtc, returned: true, note: 'This is the wrong file');
      await open(
        tester,
        Role.student,
        studentServer(
          a: assignmentJson(staff: false, mine: back),
          mine: submissionJson(result: back, canChange: true),
        ),
      );
      expect(find.text('Given back'), findsOneWidget); // in the list
      await tap(tester, byKey('as_5'));
      expect(find.textContaining('This is the wrong file'), findsOneWidget);
      expect(byKey('late_warning'), findsOneWidget);
      expect(find.text('Hand in again'), findsOneWidget);
      await tester.ensureVisible(byKey('hand_in'));
      await tester.pumpAndSettle();
      await tap(tester, byKey('hand_in'));
      expect(byKey('answer_text'), findsOneWidget);
    });

    testWidgets('puts an earlier version back', (tester) async {
      final version = {
        'id': 4,
        'answer_text': 'My first words',
        'answer_format': null,
        'files': <Object>[],
        'submitted_at': '2027-01-20T10:00:00',
      };
      final sub = submissionJson(
        result: resultJson(status: 'submitted', at: nowUtc),
        canChange: true,
        versions: [version],
      );
      final server = await open(tester, Role.student, studentServer(mine: sub))
        ..on('POST', '/assignments/5/submission/versions/4/restore', (_) => (200, sub));
      await tap(tester, byKey('as_5'));
      await tester.scrollUntilVisible(byKey('version_4'), 200, scrollable: find.byType(Scrollable).first);
      await tap(tester, byKey('version_4'));
      expect(find.text('My first words'), findsOneWidget);
      await tester.ensureVisible(byKey('put_back_4'));
      await tester.pumpAndSettle();
      await tap(tester, byKey('put_back_4'));
      expect(find.text('Put this version back?'), findsOneWidget);
      await tap(tester, byKey('confirm_yes'));
      expect(server.calls('POST', '/assignments/5/submission/versions/4/restore'), hasLength(1));
      expect(find.text('This is your answer again'), findsOneWidget);
    });

    testWidgets('sees marks with the late cut and feedback; cannot change marked work', (tester) async {
      final marked = resultJson(
        status: 'graded',
        at: nowUtc,
        late: 2,
        marks: 95,
        penalty: 20,
        finalMarks: 76,
        feedback: 'Good work',
      );
      await open(
        tester,
        Role.student,
        studentServer(
          a: assignmentJson(staff: false, mine: marked),
          mine: submissionJson(result: marked),
        ),
      );
      expect(find.textContaining('Marks: 76 / 100'), findsOneWidget);
      await tap(tester, byKey('as_5'));
      expect(tester.widget<Text>(byKey('my_marks')).data, 'Marks: 76 / 100  (95 − 20% late)');
      expect(find.text('Good work'), findsOneWidget);
      expect(byKey('hand_in'), findsNothing);
    });

    testWidgets('DQ: after posting, reads classmates and replies', (tester) async {
      final dq = assignmentJson(
        staff: false,
        kind: 'discussion',
        title: 'DQ 1',
        due: '2027-01-24T10:00:00',
        mine: resultJson(status: 'submitted', at: nowUtc),
      );
      final server =
          studentServer(
              a: dq,
              mine: submissionJson(
                text: 'My view',
                result: resultJson(status: 'submitted', at: nowUtc),
              ),
            )
            ..on(
              'GET',
              '/assignments/5/discussion',
              (_) => (
                200,
                [
                  {
                    ...submissionJson(
                      id: 71,
                      text: "Bikash's view",
                      result: resultJson(status: 'submitted', at: nowUtc),
                    ),
                    'student': person(32, '115473', 'Bikash Lama'),
                    'replies': [
                      {
                        'id': 1,
                        'submission_id': 71,
                        'author': person(2, 'T001', 'Sita Sharma', 'teacher'),
                        'body': 'Good start',
                        'created_at': nowUtc,
                      },
                    ],
                  },
                ],
              ),
            )
            ..on(
              'POST',
              '/submissions/71/replies',
              (r) => (
                201,
                {
                  'id': 2,
                  'submission_id': 71,
                  'author': person(3, '115472', 'Asha Rai'),
                  'body': bodyOf(r)['body'],
                  'created_at': nowUtc,
                },
              ),
            );
      await open(tester, Role.student, server);
      await tap(tester, byKey('as_5'));
      await tap(tester, byKey('open_discussion'));
      expect(find.text("Bikash's view"), findsOneWidget);
      expect(find.text('Good start'), findsOneWidget);
      expect(find.textContaining('Sita Sharma (teacher)'), findsOneWidget);
      await tap(tester, byKey('reply_71'));
      await tester.enterText(byKey('reply_text'), 'I agree');
      await tap(tester, byKey('reply_send'));
      expect(bodyOf(server.calls('POST', '/submissions/71/replies').single), {'body': 'I agree'});
    });
  });
}
