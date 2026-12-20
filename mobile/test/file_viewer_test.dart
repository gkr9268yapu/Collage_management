import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/app.dart';
import 'package:mit_college/core/router.dart';
import 'package:mit_college/data/models.dart';
import 'package:mit_college/features/assignments/assignment_providers.dart';
import 'package:mit_college/features/files/file_viewer_screen.dart';

import 'admin_test.dart' show tap;
import 'assignments_test.dart' show FakeAttachments, teacherServer;
import 'support.dart';

/// Stands in for the real PDF engine, which only exists on a phone or in a browser.
Widget fakePdf(Uint8List bytes, String name) => Text('PDF $name, ${bytes.length} bytes', key: const Key('fake_pdf'));

// a 1x1 PNG picture
final png = base64Decode(
  'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==',
);

Future<(FakeServer, FakeAttachments)> start(WidgetTester tester, Role role, {FakeServer? server}) async {
  final s = server ?? teacherServer();
  final files = FakeAttachments();
  await pumpApp(
    tester,
    server: s,
    saved: sessionFor(role),
    overrides: [attachmentAccessProvider.overrideWithValue(files), pdfViewProvider.overrideWithValue(fakePdf)],
  );
  return (s, files);
}

Future<void> go(WidgetTester tester, String name, String type, {int id = 9}) async {
  final router = ProviderScope.containerOf(tester.element(find.byType(MitApp))).read(routerProvider);
  router.push(Uri(path: '/file/$id', queryParameters: {'name': name, 'type': type, 'size': '2048'}).toString());
  await tester.pumpAndSettle();
}

void main() {
  testWidgets("a teacher taps a student's PDF and reads it inside the app, and can still save it", (tester) async {
    final (server, files) = await start(tester, Role.teacher);
    server.on('GET', '/files/9', (_) => (200, 'pdf bytes'));
    await tap(tester, find.byKey(const Key('tile_assignments')));
    await tap(tester, find.byKey(const Key('as_class_21')));
    await tap(tester, find.byKey(const Key('as_5')));
    await tap(tester, find.byKey(const Key('row_31')));
    expect(find.text('2 KB · tap to open'), findsOneWidget);

    await tap(tester, find.byKey(const Key('file_9')));
    expect(find.byKey(const Key('viewer_pdf')), findsOneWidget);
    expect(find.text('PDF essay.pdf, 9 bytes'), findsOneWidget);
    expect(find.text('essay.pdf'), findsOneWidget); // the title

    await tap(tester, find.byKey(const Key('viewer_save')));
    expect(files.saved, ['essay.pdf']);
    expect(server.calls('GET', '/files/9'), hasLength(1)); // saving uses the copy already downloaded
  });

  testWidgets('a photo opens with zoom, a text file as text', (tester) async {
    final (server, _) = await start(tester, Role.student);
    server
      ..on('GET', '/files/9', (_) => (200, png))
      ..on('GET', '/files/10', (_) => (200, 'Line one\nLine two'));
    await go(tester, 'photo.png', 'image/png');
    expect(find.byKey(const Key('viewer_image')), findsOneWidget);
    expect(find.byType(Image), findsOneWidget);
    await tester.pageBack();
    await tester.pumpAndSettle();

    await go(tester, 'notes.txt', 'text/plain', id: 10);
    expect(find.text('Line one\nLine two'), findsOneWidget);
  });

  testWidgets("a Word file says it can't be shown and offers Save; nothing is downloaded until then", (tester) async {
    final (server, files) = await start(tester, Role.admin);
    server.on('GET', '/files/9', (_) => (200, 'docx bytes'));
    await go(tester, 'report.docx', 'application/vnd.openxmlformats-officedocument.wordprocessingml.document');
    expect(find.byKey(const Key('viewer_cannot_show')), findsOneWidget);
    expect(server.calls('GET', '/files/9'), isEmpty);
    await tap(tester, find.byKey(const Key('viewer_save_button')));
    expect(files.saved, ['report.docx']);
  });

  testWidgets("a file the server doesn't allow shows the server's message", (tester) async {
    final (server, _) = await start(tester, Role.student);
    server.on('GET', '/files/9', (_) => (403, {'detail': 'You cannot open this file'}));
    await go(tester, 'essay.pdf', 'application/pdf');
    expect(find.text('You cannot open this file'), findsOneWidget);
    expect(find.byKey(const Key('viewer_pdf')), findsNothing);
  });

  test('which files open inside the app', () {
    expect(kindOf('application/pdf'), FileKind.pdf);
    expect(kindOf('image/jpeg'), FileKind.image);
    expect(kindOf('image/heic'), FileKind.image);
    expect(kindOf('text/plain'), FileKind.text);
    expect(kindOf('application/zip'), FileKind.other);
    expect(kindOf('application/vnd.ms-excel'), FileKind.other);
  });
}
