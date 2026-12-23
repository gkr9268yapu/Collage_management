import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/core/router.dart';
import 'package:mit_college/data/assignment_repository.dart' show PickedFile;
import 'package:mit_college/data/models.dart';
import 'package:mit_college/features/assignments/assignment_providers.dart' show attachmentAccessProvider;
import 'package:mit_college/features/auth/auth_controller.dart';
import 'package:mit_college/features/profile/profile_screen.dart' show openLinkProvider;

import 'admin_test.dart' show offering, session, tap;
import 'assignments_test.dart' show FakeAttachments, byKey;
import 'support.dart';

const doc = {
  'id': 1,
  'offering_id': 21,
  'title': 'Week 1 slides',
  'description': 'Read pages 1 to 10',
  'file': {
    'id': 50,
    'name': 'week1.pptx',
    'mime_type': 'application/vnd.openxmlformats-officedocument.presentationml.presentation',
    'size_bytes': 2097152,
  },
  'url': null,
  'created_at': '2027-01-20T05:00:00',
};
final link = {
  ...doc,
  'id': 2,
  'title': 'C compiler',
  'description': null,
  'file': null,
  'url': 'https://www.programiz.com/c',
};

FakeServer serverFor(Role role, {bool empty = false}) => FakeServer()
  ..on('GET', '/me', (_) => (200, userJson(role)))
  ..on('GET', '/academic-sessions', (_) => (200, [session(11, 'Jan-Feb 2027', 'current')]))
  ..on('GET', '/offerings/mine', (_) => (200, [offering(21)]))
  ..on('GET', '/offerings/21', (_) => (200, offering(21)))
  ..on('GET', '/offerings/21/assignments', (_) => (200, <Object>[]))
  ..on(
    'GET',
    '/offerings/21/resources',
    (_) => (
      200,
      {
        'documents': [if (!empty) doc],
        'links': [if (!empty) link],
        'can_edit': role != Role.student,
        'other_classes': [
          if (role != Role.student) {'id': 22, 'section': 'M'},
        ],
        'max_file_mb': 1,
      },
    ),
  );

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  final opened = <Uri>[];
  setUp(opened.clear);

  Future<FakeServer> open(WidgetTester tester, Role role, {FakeServer? server, FakeAttachments? files}) async {
    final s = server ?? serverFor(role);
    await pumpApp(
      tester,
      server: s,
      saved: sessionFor(role),
      overrides: [
        attachmentAccessProvider.overrideWithValue(files ?? FakeAttachments()),
        openLinkProvider.overrideWithValue((uri) async {
          opened.add(uri);
          return true;
        }),
      ],
    );
    await tap(tester, byKey('tile_course'));
    await tap(tester, byKey('course_21'));
    await tap(tester, byKey(role == Role.student ? 'course_resources' : 'go_resources'));
    return s;
  }

  test('students cannot open the add and change pages', () {
    final student = LoggedIn(sessionFor(Role.student)), teacher = LoggedIn(sessionFor(Role.teacher));
    expect(redirectFor(student, '/resources/class/21'), isNull);
    for (final page in ['/resources/class/21/new', '/resources/class/21/edit/1']) {
      expect(redirectFor(student, page), '/');
      expect(redirectFor(teacher, page), isNull);
    }
  });

  testWidgets('a student sees and opens documents and links, and can change nothing', (tester) async {
    await open(tester, Role.student);
    expect(find.text('Week 1 slides'), findsOneWidget);
    expect(find.textContaining('PPTX · 2.0 MB · '), findsOneWidget);
    expect(find.textContaining('Read pages 1 to 10'), findsOneWidget);
    expect(find.textContaining('programiz.com · '), findsOneWidget);
    expect(byKey('add_document'), findsNothing);
    expect(byKey('add_link'), findsNothing);
    expect(byKey('resource_menu_1'), findsNothing);

    await tap(tester, byKey('resource_2'));
    expect(opened, [Uri.parse('https://www.programiz.com/c')]);
    await tap(tester, byKey('resource_1'));
    expect(byKey('viewer_cannot_show'), findsOneWidget); // PowerPoint: save it, then open it in its own app
  });

  testWidgets("the subject's page says how much there is", (tester) async {
    await pumpApp(tester, server: serverFor(Role.student), saved: sessionFor(Role.student));
    await tap(tester, byKey('tile_course'));
    await tap(tester, byKey('course_21'));
    expect(find.descendant(of: byKey('course_resources'), matching: find.text('1 document · 1 link')), findsOneWidget);
  });

  testWidgets('nothing added yet', (tester) async {
    await open(tester, Role.student, server: serverFor(Role.student, empty: true));
    expect(find.text('No documents yet.'), findsOneWidget);
    expect(find.text('No links and tools yet.'), findsOneWidget);
  });

  testWidgets('a teacher adds a document to two sections', (tester) async {
    final files = FakeAttachments();
    final server = await open(tester, Role.teacher, files: files);
    server.on('POST', '/offerings/21/resources', (_) => (201, doc));
    await tap(tester, byKey('add_document'));
    await tap(tester, byKey('resource_save'));
    expect(find.text('Choose a file'), findsWidgets);
    expect(server.calls('POST', '/offerings/21/resources'), isEmpty);

    files.next = [PickedFile('big.pdf', List.filled(1024 * 1024 + 1, 0))];
    await tap(tester, byKey('resource_pick'));
    expect(find.text('big.pdf is bigger than 1 MB'), findsOneWidget);
    files.next = [
      const PickedFile('Chapter 1.pdf', [1, 2]),
    ];
    await tap(tester, byKey('resource_pick'));
    expect(tester.widget<TextField>(byKey('resource_title')).controller!.text, 'Chapter 1');
    await tap(tester, byKey('also_22'));
    await tap(tester, byKey('resource_save'));
    final form = server.calls('POST', '/offerings/21/resources').single.data as FormData;
    expect(Map.fromEntries(form.fields), {'title': 'Chapter 1', 'description': '', 'also_in': '22'});
    expect(form.files.single.value.filename, 'Chapter 1.pdf');
    expect(find.text('Document added'), findsOneWidget);
    expect(byKey('resources'), findsOneWidget); // back on the list
  });

  testWidgets('a file is still sent when the login token ran out while the form was open', (tester) async {
    final files = FakeAttachments()
      ..next = [
        const PickedFile('notes.pdf', [1, 2]),
      ];
    final server = await open(tester, Role.teacher, files: files);
    server
      ..on('POST', '/auth/refresh', (_) => (200, tokensJson(access: 'access-1')))
      ..on(
        'POST',
        '/offerings/21/resources',
        (r) => r.headers['Authorization'] == 'Bearer access-1' ? (201, doc) : (401, {'detail': 'expired'}),
      );
    await tap(tester, byKey('add_document'));
    await tap(tester, byKey('resource_pick'));
    await tap(tester, byKey('resource_save'));
    expect(find.text('Document added'), findsOneWidget);
    final again = server.calls('POST', '/offerings/21/resources').last.data as FormData;
    expect(again.files.single.value.filename, 'notes.pdf');
  });

  testWidgets('a wrong address shows the reason and keeps what was typed', (tester) async {
    final server = await open(tester, Role.teacher);
    server.on('POST', '/offerings/21/resources', (_) => (422, {'detail': 'Write a full web address'}));
    await tap(tester, byKey('add_link'));
    await tester.enterText(byKey('resource_title'), 'Video');
    await tester.enterText(byKey('resource_url'), 'hello');
    await tap(tester, byKey('resource_save'));
    expect(find.text('Write a full web address'), findsOneWidget);
    expect(find.text('hello'), findsOneWidget);
  });

  testWidgets('a teacher changes and removes', (tester) async {
    final server = await open(tester, Role.teacher);
    server
      ..on('PUT', '/resources/2', (_) => (200, link))
      ..on('DELETE', '/resources/1', (_) => (204, null));
    await tap(tester, byKey('resource_menu_2'));
    await tap(tester, find.text('Change'));
    expect(find.text('https://www.programiz.com/c'), findsOneWidget);
    await tester.enterText(byKey('resource_title'), 'Online compiler');
    await tap(tester, byKey('resource_save'));
    expect(bodyOf(server.calls('PUT', '/resources/2').single), {
      'title': 'Online compiler',
      'description': '',
      'url': 'https://www.programiz.com/c',
    });

    await tap(tester, byKey('resource_menu_1'));
    await tap(tester, find.text('Remove'));
    expect(server.calls('DELETE', '/resources/1'), isEmpty); // asks first
    await tap(tester, byKey('confirm_yes'));
    expect(server.calls('DELETE', '/resources/1'), hasLength(1));
  });
}
