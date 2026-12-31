/// Stage 10d: edit my email, phone and photo; photos show instead of initials; the admin removes one.
library;

import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/data/assignment_repository.dart';
import 'package:mit_college/data/models.dart';
import 'package:mit_college/features/assignments/assignment_providers.dart';

import 'admin_test.dart' show adminServer;
import 'assignments_test.dart' show FakeAttachments;
import 'support.dart';

/// A real 1 x 1 PNG (Flutter needs a picture it can decode).
final onePixel = Uint8List.fromList(
  base64Decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mP8z8BQDwAEhQGAhKmMIQAAAABJRU5ErkJggg=='),
);

Future<void> tap(WidgetTester tester, String key) async {
  await tester.tap(find.byKey(Key(key)));
  await tester.pumpAndSettle();
}

/// A teacher; the office changes the email and phone of a student.
Map<String, dynamic> me({String? email = 'sita@example.com', String? phone, int? photo}) => {
  ...userJson(Role.teacher),
  'email': email,
  'phone': phone,
  'photo_id': photo,
};

FakeServer server() => FakeServer()
  ..on('GET', '/me', (_) => (200, me()))
  ..on('GET', '/me/home', (_) => (200, <String, dynamic>{}))
  ..on('GET', '/me/notifications/unread', (_) => (200, {'unread': 0}))
  ..on('GET', '/users/2/photo', (_) => (200, onePixel));

/// The menu of a teacher is longer than the phone, so it is scrolled first.
Future<void> editProfile(WidgetTester tester) async {
  await tap(tester, 'menu_button');
  final menu = find.descendant(of: find.byKey(const Key('home_menu')), matching: find.byType(Scrollable)).first;
  await tester.scrollUntilVisible(find.byKey(const Key('menu_edit_profile')), 100, scrollable: menu);
  await tester.ensureVisible(find.byKey(const Key('menu_edit_profile')));
  await tester.pumpAndSettle();
  await tap(tester, 'menu_edit_profile');
}

Future<TestApp> openEdit(WidgetTester tester, FakeServer s, {FakeAttachments? files}) async {
  final app = await pumpApp(
    tester,
    saved: sessionFor(Role.teacher),
    server: s,
    overrides: [if (files != null) attachmentAccessProvider.overrideWithValue(files)],
  );
  await editProfile(tester);
  expect(find.text('Edit profile'), findsOneWidget);
  return app;
}

Map<String, dynamic> teacher(int id, {int? photo}) => {
  'id': id,
  'login_id': 'T0$id',
  'employee_no': 'T0$id',
  'full_name': 'Anita Sharma',
  'email': null,
  'phone': null,
  'program': {'id': 1, 'code': 'BIT', 'name': 'Bachelor of IT'},
  'designation': 'Lecturer',
  'is_active': true,
  'must_change_password': false,
  'photo_id': photo,
};

Map<String, dynamic> studentDetail({int? photo}) => {
  'student': {
    'id': 31,
    'login_id': '115472',
    'student_no': '115472',
    'full_name': 'Asha Rai',
    'email': null,
    'phone': null,
    'program': {'id': 1, 'code': 'BIT', 'name': 'Bachelor of IT'},
    'section': {'id': 7, 'name': 'N', 'batch_year': null},
    'batch_year': 2026,
    'is_active': true,
    'private': null,
    'photo_id': photo,
  },
  'sessions': <dynamic>[],
  'academic_session_id': null,
  'classes': <dynamic>[],
};

void main() {
  testWidgets('a student changes only the photo; the office changes the email and phone', (tester) async {
    await pumpApp(
      tester,
      saved: sessionFor(Role.student),
      server: server()..on('GET', '/me', (_) => (200, userJson(Role.student))),
    );
    await editProfile(tester);
    expect(find.text('asha@example.com'), findsOneWidget);
    expect(find.text('Your name, ID, email and phone are changed by the college office.'), findsOneWidget);
    expect(find.byKey(const Key('change_photo')), findsOneWidget);
    for (final key in ['edit_email', 'edit_phone', 'save_profile']) {
      expect(find.byKey(Key(key)), findsNothing);
    }
  });

  testWidgets('change email and phone: only what changed is sent, and the phone remembers it', (tester) async {
    final s = server()
      ..on('PUT', '/me/contact', (r) => (200, me(email: 'sita.sharma@example.com', phone: '9800000001')));
    final app = await openEdit(tester, s);
    await tester.enterText(find.byKey(const Key('edit_email')), 'sita.sharma@example.com');
    await tester.enterText(find.byKey(const Key('edit_phone')), '9800000001');
    await tap(tester, 'save_profile');
    expect(bodyOf(s.calls('PUT', '/me/contact').single), {'email': 'sita.sharma@example.com', 'phone': '9800000001'});
    expect(app.store.session!.user.email, 'sita.sharma@example.com');
    expect(find.text('Edit profile'), findsNothing); // back on the home screen
  });

  testWidgets('clearing a field sends null; nothing changed sends nothing', (tester) async {
    final s = server()..on('PUT', '/me/contact', (r) => (200, me(email: null)));
    await openEdit(tester, s);
    await tap(tester, 'save_profile');
    expect(s.calls('PUT', '/me/contact'), isEmpty);

    await editProfile(tester);
    await tester.enterText(find.byKey(const Key('edit_email')), '');
    await tap(tester, 'save_profile');
    expect(bodyOf(s.calls('PUT', '/me/contact').single), {'email': null});
  });

  testWidgets('a wrong email is caught on the phone; a taken one by the server', (tester) async {
    final s = server()
      ..on('PUT', '/me/contact', (_) => (409, {'detail': 'This email is already used by another account'}));
    await openEdit(tester, s);
    await tester.enterText(find.byKey(const Key('edit_email')), 'not an email');
    await tap(tester, 'save_profile');
    expect(find.text('This is not an email address'), findsOneWidget);
    expect(s.calls('PUT', '/me/contact'), isEmpty);

    await tester.enterText(find.byKey(const Key('edit_email')), 'asha@example.com');
    await tap(tester, 'save_profile');
    expect(find.text('This email is already used by another account'), findsOneWidget);
  });

  testWidgets('add a photo: it is uploaded and shows instead of the initials', (tester) async {
    final files = FakeAttachments()..nextPhoto = PickedFile('me.jpg', onePixel);
    final s = server()..on('PUT', '/me/photo', (_) => (200, me(photo: 5)));
    final app = await openEdit(tester, s, files: files);
    expect(find.text('SS'), findsWidgets); // initials before
    await tap(tester, 'change_photo');
    expect(s.calls('PUT', '/me/photo'), hasLength(1));
    expect(app.store.session!.user.photoId, 5);
    expect(find.byKey(const Key('photo_2')), findsWidgets);
    expect(s.calls('GET', '/users/2/photo').first.queryParameters['v'], 5);
    expect(find.byKey(const Key('remove_photo')), findsOneWidget);
  });

  testWidgets('remove my photo asks first', (tester) async {
    final s = server()..on('DELETE', '/me/photo', (_) => (200, me()));
    await pumpApp(
      tester,
      saved: Session(accessToken: 'a', refreshToken: 'r', expiresAt: farFuture, user: AppUser.fromJson(me(photo: 5))),
      server: s..on('GET', '/me', (_) => (200, me(photo: 5))),
    );
    await editProfile(tester);
    await tap(tester, 'remove_photo');
    await tap(tester, 'confirm_remove_photo');
    expect(s.calls('DELETE', '/me/photo'), hasLength(1));
    expect(find.byKey(const Key('remove_photo')), findsNothing);
  });

  testWidgets('a photo that may not be loaded shows the initials', (tester) async {
    final s = server()
      ..on('GET', '/me', (_) => (200, me(photo: 5)))
      ..on('GET', '/users/2/photo', (_) => (403, {'detail': 'no'}));
    await pumpApp(
      tester,
      saved: Session(accessToken: 'a', refreshToken: 'r', expiresAt: farFuture, user: AppUser.fromJson(me(photo: 5))),
      server: s,
    );
    expect(find.byKey(const Key('photo_2')), findsNothing);
    expect(find.text('SS'), findsOneWidget);
  });

  testWidgets('admin removes a teacher photo', (tester) async {
    final s = adminServer()
      ..on('GET', '/admin/teachers', (_) => (200, [teacher(41, photo: 9)]))
      ..on('GET', '/admin/teachers/41', (_) => (200, teacher(41, photo: 9)))
      ..on('GET', '/users/41/photo', (_) => (200, onePixel))
      ..on('DELETE', '/admin/users/41/photo', (_) => (204, null));
    await pumpApp(tester, saved: sessionFor(Role.admin), server: s);
    await tester.ensureVisible(find.byKey(const Key('tile_teachers')));
    await tester.pumpAndSettle();
    await tap(tester, 'tile_teachers');
    expect(find.byKey(const Key('photo_41')), findsOneWidget); // in the list
    await tap(tester, 'person_41');
    expect(find.byKey(const Key('photo_41')), findsOneWidget);
    await tap(tester, 'admin_remove_photo');
    await tap(tester, 'confirm_admin_remove_photo');
    expect(s.calls('DELETE', '/admin/users/41/photo'), hasLength(1));
  });

  testWidgets('admin removes a student photo from the student page', (tester) async {
    final s = adminServer()
      ..on('GET', '/students/31', (_) => (200, studentDetail(photo: 9)))
      ..on('GET', '/users/31/photo', (_) => (200, onePixel))
      ..on('DELETE', '/admin/users/31/photo', (_) => (204, null));
    await pumpApp(tester, saved: sessionFor(Role.admin), server: s);
    await tester.ensureVisible(find.byKey(const Key('tile_students')));
    await tester.pumpAndSettle();
    await tap(tester, 'tile_students');
    await tap(tester, 'person_31');
    await tap(tester, 'student_tab_details');
    await tap(tester, 'admin_remove_photo');
    await tap(tester, 'confirm_admin_remove_photo');
    expect(s.calls('DELETE', '/admin/users/31/photo'), hasLength(1));
    expect(s.calls('GET', '/students/31').length, greaterThan(1)); // the page reloaded
  });
}
