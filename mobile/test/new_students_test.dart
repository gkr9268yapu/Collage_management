/// Stage 14 in the app: the page New students of the admin, students without a login, the seats of a section, and
/// the tab Admission in Reports.
library;

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/core/router.dart';
import 'package:mit_college/data/models.dart';
import 'package:mit_college/features/auth/auth_controller.dart';

import 'admin_test.dart' show adminServer, program, sectionN, student;
import 'attendance_test.dart' show byKey;
import 'office_test.dart' show founder, saved, serverFor, tap;
import 'reports_test.dart' show report;
import 'students_test.dart' show detailJson;
import 'support.dart';

Map<String, dynamic> accepted(int id, String name, {int program = 1}) => {
  'applicant_id': id,
  'student_id': null,
  'student_no': null,
  'full_name': name,
  'phone': '9800000000',
  'program_id': program,
  'program': 'BIT',
  'session': 'Jan-Feb 2027',
  'wish': 'With a friend',
  'reason': null,
  'old_section': null,
  'since': '2026-12-20T05:30:00',
};

Map<String, dynamic> returned(int id, String name) => {
  ...accepted(0, name),
  'applicant_id': null,
  'student_id': id,
  'student_no': '115472',
  'session': null,
  'wish': null,
  'reason': 'Moved back',
  'old_section': 'N',
};

Map<String, dynamic> choice(int id, String name, int students, int? seats, [List<String> classes = const []]) => {
  'id': id,
  'program_id': 1,
  'name': name,
  'students': students,
  'seats': seats,
  'classes': classes,
};

Map<String, dynamic> page({List<Object>? students, List<Object> placed = const []}) => {
  'programs': [
    {'id': 2, 'code': 'BBA', 'name': 'Business', 'waiting': 0},
    {'id': 1, 'code': 'BIT', 'name': 'Bachelor of IT', 'waiting': 3},
  ],
  'sections': [
    choice(7, 'N', 30, 30, ['Jan-Feb 2027: IT101']),
    choice(8, 'M', 12, null),
  ],
  'students': students ?? [accepted(1, 'Asha Rai'), accepted(2, 'Bikash Lama'), returned(31, 'Chandra Karki')],
  'placed': placed,
};

Map<String, dynamic> placed(int id, String name, {String? stays}) => {
  'student_id': id,
  'full_name': name,
  'program': 'BIT',
  'section': 'N',
  'placed_at': '2026-12-28T05:30:00',
  'came_back': false,
  'stays': stays,
};

Map<String, dynamic> steps(int id, String name, int asked, int applied, int accepted, int enrolled, {String? code}) => {
  'id': id,
  'name': name,
  'code': ?code,
  'asked': asked,
  'applied': applied,
  'accepted': accepted,
  'enrolled': enrolled,
};

Map<String, dynamic> admission({bool empty = false}) => {
  'sessions': empty
      ? <Object>[]
      : [
          {'id': 6, 'name': 'Jan-Feb 2027', 'running': false},
          {'id': 5, 'name': 'Nov-Dec 2026', 'running': true},
        ],
  'programs': [
    {'id': 1, 'code': 'BIT', 'name': 'Bachelor of IT'},
  ],
  'session_id': empty ? null : 6,
  'program_id': null,
  'by_session': empty ? <Object>[] : [steps(5, 'Nov-Dec 2026', 20, 12, 10, 9), steps(6, 'Jan-Feb 2027', 40, 30, 20, 5)],
  'by_program': empty
      ? <Object>[]
      : [steps(1, 'Bachelor of IT', 30, 24, 16, 3, code: 'BIT'), steps(2, 'Business', 10, 6, 4, 2, code: 'BBA')],
  'genders': empty
      ? {'women': 0, 'men': 0, 'other': 0, 'unknown': 0}
      : {'women': 22, 'men': 16, 'other': 0, 'unknown': 2},
  'provinces': empty
      ? <Object>[]
      : [
          {
            'name': 'Bagmati',
            'kind': 'nepal',
            'count': 30,
            'places': [
              {'name': 'Kathmandu', 'count': 30},
            ],
          },
          {'name': 'Not filled in', 'kind': 'unknown', 'count': 10, 'places': <Object>[]},
        ],
  'not_coming': empty
      ? <Object>[]
      : [
          {'why': 'too_expensive', 'count': 3},
          {'why': 'other', 'count': 1},
        ],
  'waiting': {'calls': 4, 'applications': 7, 'sections': 2, 'logins': 1},
  'no_session': empty ? 0 : 1,
};

void main() {
  final admin = saved(Role.admin);

  test('only an admin has the page New students in the app', () {
    String? go(Session s) => redirectFor(LoggedIn(s), '/office/new-students');
    for (final s in [
      admin,
      saved(Role.teacher, levels: ['admin']),
      saved(Role.staff, levels: ['admin']),
    ]) {
      expect(go(s), isNull);
    }
    for (final s in [
      founder, // only looks: the website
      saved(Role.staff, levels: ['enrollment']),
      saved(Role.teacher),
      saved(Role.student),
    ]) {
      expect(go(s), '/');
    }
  });

  testWidgets('ticks two people and puts them in a section', (tester) async {
    var list = page();
    final server = serverFor(admin)
      ..on('GET', '/new-students', (_) => (200, list))
      ..on('POST', '/new-students/section', (_) {
        list = page(students: [accepted(2, 'Bikash Lama')], placed: [placed(50, 'Asha Rai')]);
        return (
          200,
          {
            'section': 'M',
            'students': ['Asha Rai', 'Chandra Karki'],
            'classes': <String>[],
          },
        );
      });
    await pumpApp(tester, saved: admin, server: server);
    await tap(tester, byKey('tile_new_students'));
    expect(find.text('BIT (3)'), findsOneWidget); // opens where somebody waits
    expect(find.text('ID 115472, was in N'), findsOneWidget);
    expect(find.text('Moved back'), findsOneWidget);
    expect(byKey('choose_section'), findsNothing);
    await tap(tester, byKey('new_a1'));
    await tap(tester, byKey('new_s31'));
    await tap(tester, byKey('choose_section'));
    expect(find.text('30 of 30'), findsOneWidget);
    expect(find.text('Full'), findsOneWidget);
    await tap(tester, byKey('section_choice_8'));
    expect(find.textContaining('Section M has no classes now'), findsOneWidget);
    await tap(tester, byKey('put_in_section'));
    expect(bodyOf(server.calls('POST', '/new-students/section').single), {
      'applicant_ids': [1],
      'student_ids': [31],
      'section_id': 8,
      'full_ok': false,
    });
    expect(
      find.text('2 students joined section M. They are in no class yet. Enrollment got a notification'),
      findsOneWidget,
    );
    expect(find.text('Chandra Karki'), findsNothing);
    expect(byKey('put_back_50'), findsOneWidget);
  });

  testWidgets('a full section: asks first, and Cancel changes nothing', (tester) async {
    final server = serverFor(admin)
      ..on('GET', '/new-students', (_) => (200, page()))
      ..on(
        'POST',
        '/new-students/section',
        (r) => bodyOf(r)['full_ok'] == true
            ? (
                200,
                {
                  'section': 'N',
                  'students': ['Asha Rai'],
                  'classes': ['Jan-Feb 2027: IT101'],
                },
              )
            : (409, {'detail': 'Section N has 30 seats and 30 students. 1 more would be too many'}),
      );
    await pumpApp(tester, saved: admin, server: server);
    await tap(tester, byKey('tile_new_students'));
    Future<void> put() async {
      await tap(tester, byKey('choose_section'));
      await tap(tester, byKey('section_choice_7'));
      await tap(tester, byKey('put_in_section'));
    }

    await tap(tester, byKey('new_a1'));
    await put();
    expect(find.textContaining('Put them in anyway?'), findsOneWidget);
    await tap(tester, find.text('Cancel'));
    expect(server.calls('POST', '/new-students/section'), hasLength(1));
    await put(); // still ticked
    await tap(tester, byKey('confirm_yes'));
    expect(bodyOf(server.calls('POST', '/new-students/section').last)['full_ok'], true);
    expect(find.text('1 student joined section N. Enrollment got a notification'), findsOneWidget);
  });

  testWidgets('another problem is shown and the list is loaded again', (tester) async {
    final server = serverFor(admin)
      ..on('GET', '/new-students', (_) => (200, page()))
      ..on(
        'POST',
        '/new-students/section',
        (_) => (409, {'detail': 'Asha Rai does not wait for a section any more. Open the page again'}),
      );
    await pumpApp(tester, saved: admin, server: server);
    await tap(tester, byKey('tile_new_students'));
    await tap(tester, byKey('new_a1'));
    await tap(tester, byKey('choose_section'));
    await tap(tester, byKey('section_choice_8'));
    await tap(tester, byKey('put_in_section'));
    expect(find.textContaining('does not wait for a section any more'), findsOneWidget);
    expect(server.calls('GET', '/new-students'), hasLength(2));
  });

  testWidgets('the ways back: put back in the list, and does not come back', (tester) async {
    final server = serverFor(admin)
      ..on(
        'GET',
        '/new-students',
        (_) => (
          200,
          page(
            placed: [
              placed(50, 'Dipa Shah'),
              placed(51, 'Esha Magar', stays: 'Attendance was taken'),
            ],
          ),
        ),
      )
      ..on('POST', '/new-students/50/put-back', (_) => (204, null))
      ..on('DELETE', '/new-students/31', (_) => (204, null));
    await pumpApp(tester, saved: admin, server: server);
    await tap(tester, byKey('tile_new_students'));
    await tap(tester, byKey('not_back_31'));
    await tap(tester, byKey('confirm_yes'));
    expect(server.calls('DELETE', '/new-students/31'), hasLength(1));
    await tap(tester, byKey('put_back_50'));
    expect(find.text('Put Dipa Shah back in the list?'), findsOneWidget);
    await tap(tester, byKey('confirm_yes'));
    expect(server.calls('POST', '/new-students/50/put-back'), hasLength(1));
    expect(byKey('put_back_51'), findsNothing);
    expect(find.text('Attendance was taken'), findsOneWidget);
  });

  testWidgets('a student without a login: no password, no login switch, and the ID is locked', (tester) async {
    final waits = {...student(31, 'No ID yet', 'Asha Rai', active: false), 'no_login': true, 'details': <Object>[]};
    final full = detailJson(admin: true);
    full['student'] = {...full['student'] as Map<String, dynamic>, 'no_login': true, 'is_active': false};
    final server = adminServer()
      ..on('GET', '/admin/students', (_) => (200, [waits]))
      ..on('GET', '/admin/students/31', (_) => (200, waits))
      ..on('GET', '/students/31', (_) => (200, full))
      ..on('PUT', '/admin/students/31', (_) => (200, waits));
    await pumpApp(tester, saved: sessionFor(Role.admin), server: server);
    await tap(tester, byKey('tile_students'));
    expect(find.text('No login yet'), findsOneWidget);
    await tap(tester, byKey('person_31'));
    expect(find.text('No login yet'), findsOneWidget);
    expect(find.text('Login is off'), findsNothing);
    await tap(tester, byKey('student_edit'));
    await tester.scrollUntilVisible(byKey('mark_passed_out'), 200);
    for (final key in ['reset_password', 'toggle_active', 'delete_person']) {
      expect(byKey(key), findsNothing);
    }
    await tap(tester, byKey('edit_person'));
    expect(find.text('Enrollment makes the ID and the login'), findsOneWidget);
    await tester.enterText(byKey('f_name'), 'Asha Rai Limbu');
    await tap(tester, byKey('save_person'));
    final sent = bodyOf(server.calls('PUT', '/admin/students/31').single);
    expect(sent.containsKey('student_no'), isFalse);
    expect(sent['full_name'], 'Asha Rai Limbu');
  });

  testWidgets('a student who comes back leads to New students', (tester) async {
    final left = {
      ...student(31, '115472', 'Asha Rai'),
      'study_status': 'dropped_out',
      'coming_back': true,
      'details': <Object>[],
    };
    final server = adminServer()
      ..on('GET', '/admin/students', (_) => (200, [left]))
      ..on('GET', '/admin/students/31', (_) => (200, left))
      ..on('GET', '/students/31', (_) => (200, detailJson(admin: true)))
      ..on('GET', '/new-students', (_) => (200, page()));
    await pumpApp(tester, saved: sessionFor(Role.admin), server: server);
    await tap(tester, byKey('tile_students'));
    await tap(tester, byKey('person_31'));
    await tap(tester, byKey('student_edit'));
    await tester.scrollUntilVisible(byKey('waits_for_section'), 200);
    expect(byKey('bring_back'), findsNothing);
    await tap(tester, byKey('waits_for_section'));
    expect(byKey('new_students'), findsOneWidget);
  });

  testWidgets('the seats of a section are shown, and sent', (tester) async {
    final n = {...sectionN, 'seats': 40};
    final server = adminServer()
      ..on('GET', '/admin/programs', (_) => (200, [program]))
      ..on('GET', '/admin/programs/1/sections', (_) => (200, [n]))
      ..on('PUT', '/admin/sections/7', (_) => (200, n));
    await pumpApp(tester, saved: sessionFor(Role.admin), server: server);
    await tap(tester, byKey('tile_course'));
    await tap(tester, find.textContaining('Bachelor of IT'));
    expect(find.text('40 seats'), findsOneWidget);
    await tap(tester, byKey('section_7'));
    await tester.enterText(byKey('dlg_seats'), '35');
    await tap(tester, byKey('dlg_save'));
    expect(bodyOf(server.calls('PUT', '/admin/sections/7').single), {'name': 'N', 'batch_year': null, 'seats': 35});
  });

  testWidgets('Reports, the tab Admission: the numbers, the places and the filters', (tester) async {
    final server = serverFor(founder)
      ..on('GET', '/reports', (_) => (200, report()))
      ..on('GET', '/reports/admission', (_) => (200, admission()));
    await pumpApp(tester, saved: founder, server: server);
    await tap(tester, byKey('tile_reports'));
    expect(server.calls('GET', '/reports/admission'), isEmpty);
    await tap(tester, find.text('Admission'));
    Finder within(String card, String text) => find.descendant(of: byKey(card), matching: find.text(text));
    expect(within('step_Asked', '40'), findsOneWidget);
    expect(within('step_Asked', 'For Jan-Feb 2027'), findsOneWidget);
    expect(within('step_Applied', '75% of who asked'), findsOneWidget);
    expect(within('step_Enrolled', '25% of who was accepted'), findsOneWidget);
    final list = find.byType(Scrollable).first;
    Future<void> to(String key) => tester.scrollUntilVisible(byKey(key), 200, scrollable: list);
    await to('asked_enrolled');
    expect(
      find.bySemanticsLabel('Nov-Dec 2026: 20 asked, 9 enrolled. Jan-Feb 2027: 40 asked, 5 enrolled'),
      findsOneWidget,
    );
    await to('who_asked');
    expect(within('who_asked', '55%'), findsOneWidget);
    await to('waiting_now');
    expect(within('waiting_now', '7'), findsOneWidget);
    await to('asked_by_program');
    await tester.scrollUntilVisible(
      find.text('1 more person asked without choosing a session.'),
      200,
      scrollable: list,
    );
    expect(within('asked_by_program', '20% enrolled'), findsOneWidget); // BBA
    expect(within('asked_by_program', 'All'), findsOneWidget);
    await tester.scrollUntilVisible(byKey('province_Bagmati'), 200, scrollable: list);
    expect(find.text('30 of 40 people'), findsOneWidget);
    await to('why_not');
    await tester.scrollUntilVisible(find.text('Another reason'), 200, scrollable: list);
    expect(find.text('Too expensive'), findsOneWidget);
    expect(find.text('4 of the 40 said no'), findsOneWidget);

    await tap(tester, byKey('choose_session'));
    await tap(tester, byKey('choice_5'));
    expect(server.calls('GET', '/reports/admission').last.queryParameters, {'session_id': 5});
    await tap(tester, byKey('choose_program'));
    await tap(tester, byKey('choice_1'));
    expect(server.calls('GET', '/reports/admission').last.queryParameters, {'session_id': 5, 'program_id': 1});
    await tap(tester, find.text('Students')); // the program stays, the session is its own
    expect(server.calls('GET', '/reports').last.queryParameters, {'program_id': 1});
  });

  testWidgets('Admission without anybody, and everything on a small phone with large letters', (tester) async {
    tester.view.physicalSize = const Size(320, 640);
    tester.view.devicePixelRatio = 1;
    tester.platformDispatcher.textScaleFactorTestValue = 1.3;
    addTearDown(tester.view.reset);
    addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
    var now = admission(empty: true);
    final both = saved(Role.staff, levels: ['founder', 'admin'], rights: ['see_reports']);
    final server = serverFor(both)
      ..on('GET', '/reports', (_) => (200, report()))
      ..on('GET', '/reports/admission', (_) => (200, now))
      ..on('GET', '/new-students', (_) => (200, page(placed: [placed(50, 'Dipa Kumari Shah Thakuri')])));
    await pumpApp(tester, saved: both, server: server);
    await tap(tester, byKey('tile_reports'));
    await tap(tester, find.text('Admission'));
    expect(find.text('Nobody has asked yet'), findsOneWidget);
    now = admission();
    final list = find.byType(Scrollable).first;
    await tester.drag(list, const Offset(0, 500)); // pull down: ask again
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.text('Another reason'), 200, scrollable: list);
    expect(tester.takeException(), isNull);
    await tester.pageBack();
    await tester.pumpAndSettle();
    await tap(tester, byKey('tile_new_students'));
    await tap(tester, byKey('new_a1'));
    await tap(tester, byKey('choose_section'));
    await tap(tester, byKey('section_choice_7'));
    expect(tester.takeException(), isNull); // nothing runs over its edge
  });
}
