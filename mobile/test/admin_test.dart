import 'package:dio/dio.dart';
import 'package:excel/excel.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/core/router.dart';
import 'package:mit_college/data/admin_models.dart';
import 'package:mit_college/data/assignment_models.dart' show niceDateTime;
import 'package:mit_college/data/models.dart';
import 'package:mit_college/features/admin/admin_common.dart';
import 'package:mit_college/features/auth/auth_controller.dart';

import 'students_test.dart' show detailJson;
import 'support.dart';

// ---------- fakes and sample data ----------
class FakeFiles implements FileAccess {
  PickedCsv? toPick;
  String? savedName;
  String? savedText;
  List<int>? savedBytes;
  String? savedMime;

  @override
  Future<PickedCsv?> pickCsv() async => toPick;

  @override
  Future<bool> saveText(String fileName, String text) async {
    savedName = fileName;
    savedText = text;
    return true;
  }

  @override
  Future<bool> saveBytes(String fileName, List<int> bytes, String mimeType) async {
    savedName = fileName;
    savedBytes = bytes;
    savedMime = mimeType;
    return true;
  }
}

// the server's "valid until" for temporary passwords (UTC, without a Z, like the real server)
const validUntilJson = '2026-12-25T09:30:00';
final validUntilText = niceDateTime(parseUtc(validUntilJson));

/// The rows of the saved Excel file's only sheet, as text.
(String, List<List<String>>) excelRows(List<int> bytes) {
  final book = Excel.decodeBytes(bytes);
  final name = book.tables.keys.single;
  return (
    name,
    [
      for (final row in book.tables[name]!.rows) [for (final c in row) c?.value.toString() ?? ''],
    ],
  );
}

final program = {'id': 1, 'code': 'BIT', 'name': 'Bachelor of IT', 'is_active': true};
final sectionN = {'id': 7, 'program_id': 1, 'name': 'N', 'batch_year': null, 'is_active': true};

Map<String, dynamic> student(int id, String no, String name, {bool active = true, bool fresh = true}) => {
  'id': id,
  'login_id': no,
  'student_no': no,
  'full_name': name,
  'email': null,
  'phone': null,
  'program': {'id': 1, 'code': 'BIT', 'name': 'Bachelor of IT'},
  'section': {'id': 7, 'name': 'N', 'batch_year': null},
  'batch_year': 2026,
  'date_of_birth': null,
  'guardian_name': null,
  'guardian_phone': null,
  'address': null,
  'is_active': active,
  'must_change_password': fresh,
};

Map<String, dynamic> session(int id, String name, String status) => {
  'id': id,
  'name': name,
  'start_date': '2027-01-04',
  'end_date': '2027-02-26',
  'weeks': 8,
  'status': status,
};

Map<String, dynamic> offering(int id) => {
  'id': id,
  'program': {'id': 1, 'code': 'BIT', 'name': 'Bachelor of IT'},
  'subject': {'id': 3, 'code': 'IT101', 'name': 'Information Technology'},
  'section': {'id': 7, 'name': 'N', 'batch_year': null},
  'academic_session': {'id': 11, 'name': 'Jan-Feb 2027', 'status': 'current'},
  'teachers': [
    {'id': 2, 'login_id': 'T001', 'full_name': 'Sita Sharma'},
  ],
};

/// A server with one program (BIT, section N) and two students.
FakeServer adminServer() => FakeServer()
  ..on('GET', '/me', (_) => (200, userJson(Role.admin)))
  ..on('GET', '/admin/programs', (_) => (200, [program]))
  ..on('GET', '/admin/programs/1/sections', (_) => (200, [sectionN]))
  ..on('GET', '/admin/programs/1/subjects', (_) => (200, []))
  ..on(
    'GET',
    '/admin/students',
    (_) => (200, [student(31, '115472', 'Asha Rai'), student(32, '115473', 'Bikash Lama')]),
  )
  ..on(
    'GET',
    '/admin/academic-sessions',
    (_) => (200, [session(11, 'Jan-Feb 2027', 'current'), session(12, 'Mar-Apr 2027', 'planned')]),
  )
  ..on('GET', '/admin/student-details', (_) => (200, detailsJson(empty: true)))
  ..on('GET', '/admin/offerings', (_) => (200, [offering(21)]));

Future<void> tap(WidgetTester tester, Finder f) async {
  if (f.evaluate().isEmpty) {
    // not built yet: it is further down a long list
    await tester.scrollUntilVisible(f, 200, scrollable: find.byType(Scrollable).last);
  }
  await tester.ensureVisible(f);
  await tester.tap(f);
  await tester.pumpAndSettle();
}

Future<void> openStudents(WidgetTester tester, FakeServer server, {FakeFiles? files}) async {
  await pumpApp(
    tester,
    server: server,
    saved: sessionFor(Role.admin),
    overrides: [if (files != null) fileAccessProvider.overrideWithValue(files)],
  );
  await tap(tester, find.byKey(const Key('tile_students')));
}

void main() {
  group('only admins', () {
    test('teachers and students are sent away from admin screens', () {
      expect(redirectFor(LoggedIn(sessionFor(Role.teacher)), '/admin/students'), '/');
      expect(redirectFor(LoggedIn(sessionFor(Role.student)), '/admin/classes/3'), '/');
      expect(redirectFor(LoggedIn(sessionFor(Role.admin)), '/admin/students'), isNull);
    });

    testWidgets("a teacher's Course tile is not the admin screen", (tester) async {
      await pumpApp(tester, saved: sessionFor(Role.teacher));
      await tap(tester, find.byKey(const Key('tile_course')));
      expect(find.byKey(const Key('course_menu')), findsNothing);
      expect(find.byKey(const Key('course_list')), findsOneWidget); // the teacher's own Course screen
    });
  });

  group('students list', () {
    testWidgets('shows students with labels', (tester) async {
      await openStudents(tester, adminServer());
      expect(find.text('Asha Rai'), findsOneWidget);
      expect(find.text('115472 · BIT · N'), findsOneWidget);
      expect(find.text('Not logged in yet'), findsNWidgets(2));
    });

    testWidgets('search and filters are sent to the server', (tester) async {
      final server = adminServer();
      await openStudents(tester, server);
      await tester.enterText(find.byKey(const Key('people_search')), 'asha');
      await tester.pump(const Duration(milliseconds: 500));
      await tester.pumpAndSettle();
      expect(server.calls('GET', '/admin/students').last.queryParameters['search'], 'asha');

      expect(server.calls('GET', '/admin/students').last.queryParameters['show'], 'studying');
      await tap(tester, find.byKey(const Key('show_dropped_out')));
      expect(server.calls('GET', '/admin/students').last.queryParameters['show'], 'dropped_out');

      await tap(tester, find.text('All programs'));
      await tap(tester, find.text('BIT – Bachelor of IT').last);
      final q = server.calls('GET', '/admin/students').last.queryParameters;
      expect(q['program_id'], 1);
      expect(q['search'], 'asha');
    });

    testWidgets('teachers have their own list', (tester) async {
      final server = adminServer()
        ..on(
          'GET',
          '/admin/teachers',
          (_) => (
            200,
            [
              {
                'id': 2,
                'login_id': 'T001',
                'employee_no': 'T001',
                'full_name': 'Sita Sharma',
                'email': null,
                'phone': null,
                'program': null,
                'designation': 'Lecturer',
                'is_active': true,
                'must_change_password': false,
              },
            ],
          ),
        );
      await pumpApp(tester, server: server, saved: sessionFor(Role.admin));
      await tap(tester, find.byKey(const Key('tile_teachers')));
      expect(find.text('Teachers'), findsOneWidget);
      expect(find.text('Sita Sharma'), findsOneWidget);
    });
  });

  group('add a student', () {
    testWidgets('form checks the required fields', (tester) async {
      await openStudents(tester, adminServer());
      await tap(tester, find.byKey(const Key('add_person')));
      await tap(tester, find.byKey(const Key('save_person')));
      expect(find.text('Required'), findsNWidgets(2)); // number and name
      expect(find.text('Choose a program'), findsOneWidget);
    });

    testWidgets('creates the account and shows the temporary password once', (tester) async {
      final server = adminServer()
        ..on(
          'POST',
          '/admin/students',
          (r) => (
            201,
            {
              'student': student(40, '115500', 'Nima Sherpa'),
              'temporary_password': 'Xy7-abc_123',
              'temporary_password_expires_at': validUntilJson,
            },
          ),
        );
      await openStudents(tester, server);
      await tap(tester, find.byKey(const Key('add_person')));
      await tester.enterText(find.byKey(const Key('f_number')), '115500');
      await tester.enterText(find.byKey(const Key('f_name')), 'Nima Sherpa');
      await tap(tester, find.text('Program *'));
      await tap(tester, find.text('BIT – Bachelor of IT').last);
      await tap(tester, find.text('No section'));
      await tap(tester, find.text('N').last);
      await tap(tester, find.byKey(const Key('save_person')));

      final body = bodyOf(server.calls('POST', '/admin/students').single);
      expect(body['student_no'], '115500');
      expect(body['full_name'], 'Nima Sherpa');
      expect(body['program_id'], 1);
      expect(body['section_id'], 7);
      expect(body['details'], isEmpty); // nothing filled in

      expect(find.byKey(const Key('temp_password_dialog')), findsOneWidget);
      expect(find.text('Xy7-abc_123'), findsOneWidget);
      expect(find.text('Valid until $validUntilText'), findsOneWidget);
      await tap(tester, find.text('Done'));
      expect(find.byKey(const Key('people_list')), findsOneWidget);
    });

    testWidgets('a server refusal is shown', (tester) async {
      final server = adminServer()
        ..on('POST', '/admin/students', (_) => (409, {'detail': 'student_no or login ID already exists'}));
      await openStudents(tester, server);
      await tap(tester, find.byKey(const Key('add_person')));
      await tester.enterText(find.byKey(const Key('f_number')), '115472');
      await tester.enterText(find.byKey(const Key('f_name')), 'Copy Cat');
      await tap(tester, find.text('Program *'));
      await tap(tester, find.text('BIT – Bachelor of IT').last);
      await tap(tester, find.byKey(const Key('save_person')));
      expect(find.text('student_no or login ID already exists'), findsOneWidget);
    });
  });

  group('import (file or paste)', () {
    // the server's answer: a check (preview=true, nothing saved) or the real import
    (int, Object?) studentsImport(RequestOptions r) {
      expect(r.data, isA<FormData>());
      final preview = r.queryParameters['preview'] == true;
      return (
        201,
        {
          'preview': preview,
          'columns': {'student_no': 'Roll No', 'full_name': 'full_name'},
          'created': [
            {
              'id': preview ? null : 50,
              'login_id': '115600',
              'full_name': 'Ram Thapa',
              'temporary_password': preview ? null : 'pw-one',
              'temporary_password_expires_at': preview ? null : validUntilJson,
            },
            {
              'id': preview ? null : 51,
              'login_id': '115601',
              'full_name': 'Gita, K.',
              'temporary_password': preview ? null : 'pw-two',
              'temporary_password_expires_at': preview ? null : validUntilJson,
            },
          ],
        },
      );
    }

    Future<void> startImport(WidgetTester tester, {String how = 'import_file'}) async {
      await tap(tester, find.byKey(const Key('people_menu')));
      await tap(tester, find.byKey(const Key('menu_import')));
      await tap(tester, find.byKey(Key(how)));
    }

    testWidgets('shows who will be added, imports, then saves the temporary passwords', (tester) async {
      final files = FakeFiles()..toPick = const PickedCsv('students.xlsx', [1, 2, 3]);
      final server = adminServer()..on('POST', '/admin/students/import', studentsImport);
      await openStudents(tester, server, files: files);
      await startImport(tester);
      expect(find.byKey(const Key('import_preview')), findsOneWidget);
      expect(find.text('Add 2 students?'), findsOneWidget);
      expect(find.text('• Roll No  →  student_no'), findsOneWidget);
      expect(find.text('• full_name'), findsOneWidget);
      expect(find.text('115601 · Gita, K.'), findsOneWidget);
      expect(server.calls('POST', '/admin/students/import'), hasLength(1)); // only the check so far

      await tap(tester, find.byKey(const Key('import_confirm')));
      expect(server.calls('POST', '/admin/students/import').last.queryParameters['preview'], isNull);
      expect(find.text('2 students added'), findsOneWidget);
      expect(find.textContaining('valid until $validUntilText'), findsOneWidget);

      await tap(tester, find.byKey(const Key('save_passwords')));
      expect(files.savedName, 'new_students_passwords.xlsx');
      expect(files.savedMime, xlsxMimeType);
      final (sheet, rows) = excelRows(files.savedBytes!);
      expect(sheet, 'Students');
      expect(rows, [
        ['Name', 'Login ID', 'Temporary password', 'Valid until'],
        ['Ram Thapa', '115600', 'pw-one', validUntilText],
        ['Gita, K.', '115601', 'pw-two', validUntilText],
      ]);
      await tap(tester, find.text('Done'));
      expect(find.byKey(const Key('import_done_dialog')), findsNothing);
    });

    testWidgets('closing without saving asks first', (tester) async {
      final files = FakeFiles()..toPick = const PickedCsv('s.csv', [1]);
      final server = adminServer()..on('POST', '/admin/students/import', studentsImport);
      await openStudents(tester, server, files: files);
      await startImport(tester);
      await tap(tester, find.byKey(const Key('import_confirm')));
      await tap(tester, find.text('Done'));
      expect(find.text('Close without saving?'), findsOneWidget);
    });

    testWidgets('rows can be pasted; cancelling the preview saves nothing', (tester) async {
      final server = adminServer()..on('POST', '/admin/students/import', studentsImport);
      await openStudents(tester, server);
      await startImport(tester, how: 'import_paste');
      await tester.enterText(find.byKey(const Key('paste_box')), 'Roll No\tfull_name\n115600\tRam Thapa');
      await tap(tester, find.byKey(const Key('paste_next')));
      final sent = (server.calls('POST', '/admin/students/import').single.data as FormData).files.single.value;
      expect(sent.filename, 'pasted.tsv');
      expect(find.byKey(const Key('import_preview')), findsOneWidget);
      await tap(tester, find.text('Cancel'));
      expect(server.calls('POST', '/admin/students/import'), hasLength(1)); // only the check
      expect(find.byKey(const Key('import_done_dialog')), findsNothing);
    });

    testWidgets('every wrong line is listed', (tester) async {
      final files = FakeFiles()..toPick = const PickedCsv('s.csv', [1]);
      final server = adminServer()
        ..on(
          'POST',
          '/admin/students/import',
          (_) => (
            422,
            {
              'detail': {
                'message': 'Nothing was imported',
                'errors': [
                  {'line': 3, 'error': 'unknown program_code \'BXT\''},
                  {'line': 9, 'error': 'student_no 115472 already exists'},
                ],
              },
            },
          ),
        );
      await openStudents(tester, server, files: files);
      await startImport(tester);
      expect(find.byKey(const Key('error_dialog')), findsOneWidget); // found by the check: nothing to confirm
      expect(find.byKey(const Key('import_preview')), findsNothing);
      expect(find.text('Nothing was imported'), findsOneWidget);
      expect(find.text("• line 3: unknown program_code 'BXT'"), findsOneWidget);
      expect(find.text('• line 9: student_no 115472 already exists'), findsOneWidget);
    });

    test('teachers get their own Excel sheet; IDs stay text (leading zeros kept)', () {
      final bytes = passwordsExcel(const [
        NewAccount(id: 1, loginId: '0012', fullName: 'Say "Hi", Ram', temporaryPassword: 'p'),
      ], sheetName: 'Teachers');
      final (sheet, rows) = excelRows(bytes);
      expect(sheet, 'Teachers');
      expect(rows.last, ['Say "Hi", Ram', '0012', 'p', '']);
    });
  });

  group('student page', () {
    FakeServer withAsha() => adminServer()
      ..on('GET', '/admin/students/31', (_) => (200, {...student(31, '115472', 'Asha Rai'), 'details': detailsJson()}))
      ..on('GET', '/students/31', (_) => (200, detailJson(admin: true)));

    /// Students list -> details page -> Edit.
    Future<void> openAsha(WidgetTester tester) async {
      await tap(tester, find.byKey(const Key('person_31')));
      expect(find.byKey(const Key('student_detail')), findsOneWidget);
      await tap(tester, find.byKey(const Key('student_edit')));
    }

    testWidgets('dropped out: shows the classes, needs a reason, then tells the server', (tester) async {
      final server = withAsha()
        ..on(
          'POST',
          '/admin/students/status',
          (_) => (
            200,
            [
              {
                'id': 31,
                'login_id': '115472',
                'full_name': 'Asha Rai',
                'classes': ['Java, BIT-N (Jan-Feb 2027)'],
              },
            ],
          ),
        );
      await openStudents(tester, server);
      await openAsha(tester);
      await tester.scrollUntilVisible(find.byKey(const Key('mark_dropped_out')), 200);
      await tap(tester, find.byKey(const Key('mark_dropped_out')));
      expect(find.text('• Java, BIT-N (Jan-Feb 2027)'), findsOneWidget);
      expect(server.calls('POST', '/admin/students/status').single.queryParameters['preview'], true);
      await tap(tester, find.byKey(const Key('save_status')));
      expect(find.text('Write a reason'), findsOneWidget);
      expect(server.calls('POST', '/admin/students/status'), hasLength(1));
      await tester.enterText(find.byKey(const Key('status_reason')), 'Moved to Pokhara');
      await tap(tester, find.byKey(const Key('save_status')));
      final sent = server.calls('POST', '/admin/students/status').last;
      expect(sent.queryParameters['preview'], false);
      expect(bodyOf(sent), {
        'student_ids': [31],
        'status': 'dropped_out',
        'on_date': ymd(DateTime.now()),
        'reason': 'Moved to Pokhara',
      });
      expect(find.byKey(const Key('save_status')), findsNothing); // back on the page of the student
    });

    testWidgets('passed out needs no reason', (tester) async {
      final server = withAsha()
        ..on(
          'POST',
          '/admin/students/status',
          (_) => (
            200,
            [
              {'id': 31, 'login_id': '115472', 'full_name': 'Asha Rai', 'classes': <String>[]},
            ],
          ),
        );
      await openStudents(tester, server);
      await openAsha(tester);
      await tester.scrollUntilVisible(find.byKey(const Key('mark_passed_out')), 200);
      await tester.ensureVisible(find.byKey(const Key('mark_passed_out')));
      await tester.pumpAndSettle();
      await tap(tester, find.byKey(const Key('mark_passed_out')));
      expect(find.byKey(const Key('status_classes')), findsNothing);
      await tap(tester, find.byKey(const Key('save_status')));
      expect(bodyOf(server.calls('POST', '/admin/students/status').last)['reason'], isNull);
    });

    testWidgets('a dropped out student: the changes are shown, and Bring back needs only a reason', (tester) async {
      final left = {...student(31, '115472', 'Asha Rai'), 'details': detailsJson(), 'study_status': 'dropped_out'};
      final page = detailJson(admin: true);
      page['student'] = {
        ...page['student'] as Map<String, dynamic>,
        'study_status': 'dropped_out',
        'status_on': '2027-01-15',
        'private': {
          ...(page['student'] as Map)['private'] as Map<String, dynamic>,
          'statuses': [
            {
              'status': 'dropped_out',
              'on_date': '2027-01-15',
              'reason': 'Moved to Pokhara',
              'session': 'Jan-Feb 2027',
              'made_by': 'Gobinda Admin',
              'made_at': '2027-01-16T05:00:00',
            },
          ],
          'breaks': {
            'breaks': [
              {
                'first_day': '2026-03-01',
                'back_on': '2026-04-01',
                'ended_on': '2026-04-02',
                'came_back': true,
                'days': 32,
              },
            ],
            'days': 32,
          },
        },
      };
      final server = withAsha()
        ..on('GET', '/admin/students', (_) => (200, [left]))
        ..on('GET', '/admin/students/31', (_) => (200, left))
        ..on('GET', '/students/31', (_) => (200, page))
        ..on('POST', '/admin/students/31/bring-back', (_) => (200, left));
      await openStudents(tester, server);
      expect(find.text('Dropped out'), findsNWidgets(2)); // the choice above the list, and beside the name
      await tap(tester, find.byKey(const Key('person_31')));
      expect(find.byKey(const Key('student_status')), findsOneWidget);
      await tap(tester, find.byKey(const Key('student_tab_details')));
      await tester.scrollUntilVisible(find.text('Moved to Pokhara'), 200, scrollable: find.byType(Scrollable).first);
      expect(find.text('Jan-Feb 2027, by Gobinda Admin'), findsOneWidget);
      await tester.scrollUntilVisible(
        find.text('1 study break, 32 days in all'),
        200,
        scrollable: find.byType(Scrollable).first,
      );

      await tap(tester, find.byKey(const Key('student_edit')));
      await tester.scrollUntilVisible(find.byKey(const Key('bring_back')), 200);
      for (final key in ['mark_dropped_out', 'reset_password', 'toggle_active', 'delete_person']) {
        expect(find.byKey(Key(key)), findsNothing);
      }
      await tap(tester, find.byKey(const Key('bring_back')));
      await tap(tester, find.byKey(const Key('save_status')));
      expect(server.calls('POST', '/admin/students/31/bring-back'), isEmpty);
      await tester.enterText(find.byKey(const Key('status_reason')), 'Came back');
      await tap(tester, find.byKey(const Key('save_status')));
      // no section: the student goes to the page New students, like a new one
      expect(bodyOf(server.calls('POST', '/admin/students/31/bring-back').single), {'reason': 'Came back'});
    });

    testWidgets('turning the login off asks first, then tells the server', (tester) async {
      final server = withAsha()..on('PATCH', '/admin/users/31/active', (_) => (200, {'is_active': false}));
      await openStudents(tester, server);
      await openAsha(tester);
      expect(find.text('Emergency contact 1'), findsNothing);
      await tap(tester, find.byKey(const Key('all_details')));
      expect(find.text('Emergency contact 1'), findsOneWidget);
      expect(find.text('Ram Rai'), findsOneWidget);
      await tester.ensureVisible(find.byKey(const Key('all_details')));
      await tester.pumpAndSettle();
      await tap(tester, find.byKey(const Key('all_details'))); // close it again

      await tester.scrollUntilVisible(
        find.byKey(const Key('toggle_active')),
        200,
        scrollable: find.byType(Scrollable).first,
      );
      await tester.ensureVisible(find.byKey(const Key('toggle_active')));
      await tester.pumpAndSettle();
      await tap(tester, find.byKey(const Key('toggle_active')));
      expect(find.text('Turn the login off?'), findsOneWidget);
      expect(server.calls('PATCH', '/admin/users/31/active'), isEmpty);
      await tap(tester, find.byKey(const Key('confirm_yes')));
      expect(bodyOf(server.calls('PATCH', '/admin/users/31/active').single), {'is_active': false});
    });

    testWidgets('edit: details in groups; a wrong box in a closed group opens it; only changes are sent', (
      tester,
    ) async {
      tester.view
        ..physicalSize = const Size(320, 640)
        ..devicePixelRatio = 1;
      addTearDown(tester.view.reset);
      final server = withAsha()..on('PUT', '/admin/students/31', (_) => (200, student(31, '115472', 'Asha Rai')));
      await openStudents(tester, server);
      await openAsha(tester);
      await tap(tester, find.byKey(const Key('edit_person')));
      Finder f(String key) => find.byKey(Key(key));

      expect(f('section_locked'), findsOneWidget); // it changes only with a request (rule 3.1)
      expect(find.descendant(of: f('group_identity'), matching: find.text('2 of 3 filled in')), findsOneWidget);
      expect(find.descendant(of: f('group_contact'), matching: find.text('1 of 2 filled in')), findsOneWidget);
      await tap(tester, f('group_contact'));
      await tester.enterText(f('f_second_email'), 'wrong');
      await tap(tester, find.text('Contact'));
      expect(f('f_second_email').hitTestable(), findsNothing);
      await tap(tester, f('save_person'));
      await tester.ensureVisible(f('f_second_email'));
      await tester.pumpAndSettle();
      expect(find.text('Not an email address').hitTestable(), findsOneWidget);
      expect(server.calls('PUT', '/admin/students/31'), isEmpty);

      await tester.enterText(f('f_second_email'), 'asha@example.com');
      await tap(tester, find.text('Identity'));
      await tap(tester, f('f_gender'));
      await tap(tester, find.text('Female').last);
      await tester.enterText(f('f_national_id'), '');
      await tap(tester, f('save_person'));
      final body = bodyOf(server.calls('PUT', '/admin/students/31').single);
      expect(body['details'], {'second_email': 'asha@example.com', 'gender': 'Female', 'national_id': null});
      expect(body.containsKey('phone'), isFalse); // it is one of the details
      expect(tester.takeException(), isNull);
    });

    testWidgets('reset password shows the new one', (tester) async {
      final server = withAsha()
        ..on(
          'POST',
          '/admin/users/31/reset-password',
          (_) => (200, {'temporary_password': 'New-pass-77', 'temporary_password_expires_at': validUntilJson}),
        );
      await openStudents(tester, server);
      await openAsha(tester);
      await tap(tester, find.byKey(const Key('reset_password')));
      await tap(tester, find.byKey(const Key('confirm_yes')));
      expect(find.text('New-pass-77'), findsOneWidget);
      expect(find.text('Valid until $validUntilText'), findsOneWidget);
    });

    testWidgets('delete of someone with records explains it was deactivated', (tester) async {
      final server = withAsha()..on('DELETE', '/admin/students/31', (_) => (200, {'result': 'deactivated'}));
      await openStudents(tester, server);
      await openAsha(tester);
      await tester.scrollUntilVisible(find.byKey(const Key('delete_person')), 200);
      await tap(tester, find.byKey(const Key('delete_person')));
      await tap(tester, find.byKey(const Key('confirm_yes')));
      expect(find.textContaining('deactivated instead'), findsOneWidget);
    });
  });

  group('course', () {
    Future<FakeServer> openCourse(WidgetTester tester, {FakeServer? server, FakeFiles? files}) async {
      final s = server ?? adminServer();
      await pumpApp(
        tester,
        server: s,
        saved: sessionFor(Role.admin),
        overrides: [if (files != null) fileAccessProvider.overrideWithValue(files)],
      );
      await tap(tester, find.byKey(const Key('tile_course')));
      return s;
    }

    testWidgets('programs tab lists programs and opens one', (tester) async {
      await openCourse(tester);
      expect(find.text('BIT'), findsOneWidget);
      await tap(tester, find.byKey(const Key('program_1')));
      expect(find.text('Section N'), findsOneWidget);
      expect(find.text('No subjects yet.'), findsOneWidget);
    });

    testWidgets('add a program', (tester) async {
      final server = adminServer()
        ..on('POST', '/admin/programs', (_) => (201, {'id': 2, 'code': 'BBA', 'name': 'Business', 'is_active': true}));
      await openCourse(tester, server: server);
      await tap(tester, find.byKey(const Key('course_add')));
      await tester.enterText(find.byKey(const Key('dlg_code')), 'bba');
      await tester.enterText(find.byKey(const Key('dlg_name')), 'Business');
      await tester.enterText(find.byKey(const Key('dlg_total_credits')), '120');
      await tap(tester, find.byKey(const Key('dlg_save')));
      expect(bodyOf(server.calls('POST', '/admin/programs').single), {
        'code': 'bba',
        'name': 'Business',
        'total_credits': '120',
      });
    });

    testWidgets('a planned session becomes current only after confirming', (tester) async {
      final server = adminServer()
        ..on('PATCH', '/admin/academic-sessions/12/status', (_) => (200, session(12, 'Mar-Apr 2027', 'current')));
      await openCourse(tester, server: server);
      await tap(tester, find.byKey(const Key('tab_sessions')));
      expect(find.text('Planned'), findsOneWidget);
      await tap(tester, find.byKey(const Key('session_12')));
      await tap(tester, find.byKey(const Key('session_next_status')));
      expect(find.text('Make current: Mar-Apr 2027?'), findsOneWidget);
      await tap(tester, find.byKey(const Key('confirm_yes')));
      expect(bodyOf(server.calls('PATCH', '/admin/academic-sessions/12/status').single), {'status': 'current'});
    });

    testWidgets('session form: pick class weekdays and see the class days change', (tester) async {
      final server = adminServer()
        ..on('PUT', '/admin/academic-sessions/11', (r) => (200, session(11, 'Jan-Feb 2027', 'current')));
      await openCourse(tester, server: server);
      await tap(tester, find.byKey(const Key('tab_sessions')));
      await tap(tester, find.byKey(const Key('session_11')));
      await tap(tester, find.text('Edit'));
      expect(tester.widget<Text>(find.byKey(const Key('session_class_days'))).data, '40 class days'); // 8 x Mon-Fri
      await tap(tester, find.byKey(const Key('weekday_5'))); // no class on Fridays
      expect(tester.widget<Text>(find.byKey(const Key('session_class_days'))).data, '32 class days');
      await tap(tester, find.byKey(const Key('session_save')));
      final body = bodyOf(server.calls('PUT', '/admin/academic-sessions/11').single);
      expect(body['class_weekdays'], [1, 2, 3, 4]);
      expect(body['holidays'], isEmpty);
      expect(body['end_date'], '2027-02-26');
    });

    testWidgets('class page: set "100% attendance = 50 marks" for this class', (tester) async {
      final server = adminServer()
        ..on('GET', '/offerings/21', (_) => (200, offering(21)))
        ..on('GET', '/admin/offerings/21/enrollments', (_) => (200, []))
        ..on('PUT', '/admin/offerings/21', (_) => (200, {...offering(21), 'attendance_max_marks': 50}));
      await openCourse(tester, server: server);
      await tap(tester, find.byKey(const Key('tab_classes')));
      await tap(tester, find.byKey(const Key('class_21')));
      expect(find.text('100% attendance = college setting (68 marks)'), findsOneWidget);
      await tap(tester, find.byKey(const Key('attendance_max')));
      await tester.enterText(find.byKey(const Key('dlg_max')), '50');
      await tap(tester, find.byKey(const Key('dlg_save')));
      expect(bodyOf(server.calls('PUT', '/admin/offerings/21').single), {
        'subject_id': 3,
        'section_id': 7,
        'academic_session_id': 11,
        'attendance_max_marks': 50.0,
      });
    });

    testWidgets('a completed session can be reopened after confirming', (tester) async {
      final server = adminServer()
        ..on('GET', '/admin/academic-sessions', (_) => (200, [session(11, 'Jan-Feb 2027', 'completed')]))
        ..on('PATCH', '/admin/academic-sessions/11/status', (_) => (200, session(11, 'Jan-Feb 2027', 'current')));
      await openCourse(tester, server: server);
      await tap(tester, find.byKey(const Key('tab_sessions')));
      await tap(tester, find.byKey(const Key('session_11')));
      expect(find.byKey(const Key('session_next_status')), findsNothing); // nothing after completed
      expect(find.byKey(const Key('session_status_planned')), findsOneWidget);
      await tap(tester, find.byKey(const Key('session_status_current')));
      expect(find.text('Reopen (make current again): Jan-Feb 2027?'), findsOneWidget);
      expect(find.textContaining('published grades are unpublished'), findsOneWidget);
      await tap(tester, find.byKey(const Key('confirm_yes')));
      expect(bodyOf(server.calls('PATCH', '/admin/academic-sessions/11/status').single), {'status': 'current'});
    });

    testWidgets('classes tab shows the current session by default', (tester) async {
      final server = await openCourse(tester);
      await tap(tester, find.byKey(const Key('tab_classes')));
      expect(server.calls('GET', '/admin/offerings').last.queryParameters['academic_session_id'], 11);
      expect(find.text('IT101 · BIT-N'), findsOneWidget);
    });

    testWidgets('timetable: shows the counts first, then what it set up', (tester) async {
      final files = FakeFiles()..toPick = const PickedCsv('timetable.ods', [1]);
      final server = adminServer()
        ..on(
          'POST',
          '/admin/timetable/import',
          (r) => (
            200,
            {
              'rows': 12,
              'classes_created': 10,
              'teachers_assigned': 12,
              'students_enrolled': 400,
              'preview': r.queryParameters['preview'] == true,
              'columns': {'session': 'Term'},
            },
          ),
        );
      await openCourse(tester, server: server, files: files);
      await tap(tester, find.byKey(const Key('course_menu')));
      await tap(tester, find.byKey(const Key('menu_timetable')));
      await tap(tester, find.byKey(const Key('import_file')));
      expect(find.byKey(const Key('import_preview')), findsOneWidget);
      expect(find.text('• Term  →  session'), findsOneWidget);
      expect(find.text('10 new classes'), findsOneWidget);
      expect(server.calls('POST', '/admin/timetable/import').single.queryParameters['preview'], true);
      await tap(tester, find.byKey(const Key('import_confirm')));
      expect(find.byKey(const Key('timetable_done')), findsOneWidget);
      expect(find.textContaining('10 new classes'), findsOneWidget);
      expect(find.textContaining('400 student enrollments'), findsOneWidget);
    });

    testWidgets('class page: enroll the whole section', (tester) async {
      final server = adminServer()
        ..on('GET', '/offerings/21', (_) => (200, offering(21)))
        ..on(
          'GET',
          '/admin/offerings/21/enrollments',
          (_) => (
            200,
            [
              {'student_id': 31, 'student_no': '115472', 'full_name': 'Asha Rai', 'status': 'active'},
            ],
          ),
        )
        ..on(
          'POST',
          '/admin/offerings/21/enrollments/whole-section',
          (_) => (200, {'enrolled': 24, 'already_enrolled': 1}),
        );
      await openCourse(tester, server: server);
      await tap(tester, find.byKey(const Key('tab_classes')));
      await tap(tester, find.byKey(const Key('class_21')));
      expect(find.text('Sita Sharma'), findsOneWidget);
      expect(find.text('Students (1)'), findsOneWidget);
      await tap(tester, find.byKey(const Key('enroll_section')));
      expect(server.calls('POST', '/admin/offerings/21/enrollments/whole-section'), hasLength(1));
      expect(find.text('24 students enrolled'), findsOneWidget);
    });

    testWidgets('class page: assign a teacher from the picker', (tester) async {
      final server = adminServer()
        ..on('GET', '/offerings/21', (_) => (200, offering(21)))
        ..on('GET', '/admin/offerings/21/enrollments', (_) => (200, []))
        ..on(
          'GET',
          '/admin/teachers',
          (_) => (
            200,
            [
              {
                'id': 5,
                'login_id': 'T005',
                'employee_no': 'T005',
                'full_name': 'Hari Joshi',
                'email': null,
                'phone': null,
                'program': null,
                'designation': null,
                'is_active': true,
                'must_change_password': false,
              },
            ],
          ),
        )
        ..on('POST', '/admin/offerings/21/teachers', (_) => (201, offering(21)));
      await openCourse(tester, server: server);
      await tap(tester, find.byKey(const Key('tab_classes')));
      await tap(tester, find.byKey(const Key('class_21')));
      await tap(tester, find.byKey(const Key('assign_teacher')));
      await tap(tester, find.byKey(const Key('pick_5')));
      expect(bodyOf(server.calls('POST', '/admin/offerings/21/teachers').single), {'teacher_id': 5});
    });
  });
}
