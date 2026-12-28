/// Safe login (Stage 11d): the code on a new phone, backup codes, "Where I am logged in", another email address.
library;

import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/core/device_lock.dart';
import 'package:mit_college/data/models.dart';
import 'package:mit_college/features/auth/auth_controller.dart';

import 'auth_controller_test.dart' show setup;
import 'support.dart';

final codes = [for (var i = 0; i < 10; i++) 'ABCD-234$i'];

Map<String, dynamic> stepJson({
  bool first = false,
  bool needsEmail = false,
  bool mayChange = false,
  String? email = 'o•••@example.com',
  String? problem,
  bool backup = true,
  int wait = 0,
  bool login = true,
}) => {
  'ticket': 'ticket-1',
  'first': first,
  'needs_email': needsEmail,
  'may_change_email': mayChange,
  'email': email,
  'problem': problem,
  'backup': backup,
  'wait_seconds': wait,
  'minutes': 10,
  if (login) 'device_key': 'new-key',
};

Map<String, dynamic> adminJson() => {
  ...userJson(Role.admin),
  'levels': ['admin'],
  'email': 'office@example.com',
  'email_step': true,
};
Map<String, dynamic> doneJson([List<String>? backup]) => {
  ...loginJson(Role.admin),
  'user': adminJson(),
  'device_key': 'new-key',
  'backup_codes': backup,
};
final savedAdmin = Session(
  accessToken: 'access-0',
  refreshToken: 'refresh-0',
  expiresAt: farFuture,
  user: AppUser.fromJson(adminJson()),
);

Map<String, dynamic> device(int id, String name, {bool current = false, bool on = true, String kind = 'app'}) => {
  'id': id,
  'name': name,
  'kind': kind,
  'ip': '192.0.2.7',
  'first_at': '2026-12-01T05:00:00',
  'last_at': '2026-12-26T05:00:00',
  'current': current,
  'logged_in': on,
  'known_until': null,
};
Map<String, dynamic> loginsJson(List<Map<String, dynamic>> devices, {bool step = false}) => {
  'email_step': step,
  'email': step ? 'office@example.com' : null,
  'known_days': 90,
  'backup_left': step ? 7 : 0,
  'devices': devices,
};

Future<void> tap(WidgetTester tester, String key) async {
  await tester.ensureVisible(find.byKey(Key(key)));
  await tester.pumpAndSettle(); // the list has to move first
  await tester.tap(find.byKey(Key(key)));
  await tester.pumpAndSettle();
}

Future<void> type(WidgetTester tester, String key, String text) => tester.enterText(find.byKey(Key(key)), text);

Future<void> password(WidgetTester tester) async {
  await type(tester, 'login_id', 'admin');
  await type(tester, 'password', 'secret-pass');
  await tap(tester, 'login_button');
}

FakeServer adminServer() => FakeServer()..on('GET', '/me', (_) => (200, adminJson()));

void main() {
  test('the phone keeps its key, also after a logout, and sends it with the next login', () async {
    final (c, store, server) = setup();
    server
      ..on('POST', '/auth/login', (_) => (200, loginJson(Role.student)))
      ..on('GET', '/me', (_) => (200, userJson(Role.student)))
      ..on('POST', '/auth/logout', (_) => (204, null));
    final auth = c.read(authControllerProvider.notifier);
    await settle();
    expect(await auth.login('115472', 'pass'), isNull);
    expect(bodyOf(server.calls('POST', '/auth/login').single).containsKey('device_key'), isFalse);
    await auth.logout();
    expect(store.session, isNull);
    expect(store.deviceKey, 'phone-key-1');
    await auth.login('115472', 'pass');
    expect(bodyOf(server.calls('POST', '/auth/login').last)['device_key'], 'phone-key-1');
  });

  testWidgets('a new phone: a wrong code, then the right one', (tester) async {
    var right = false;
    final server = adminServer()
      ..on('POST', '/auth/login', (_) => (200, stepJson()))
      ..on(
        'POST',
        '/auth/step/code',
        (_) => right ? (200, doneJson()) : (400, {'detail': 'Wrong code. You can try 4 more times'}),
      );
    final app = await pumpApp(tester, server: server);
    await password(tester);
    expect(find.text('Check your email'), findsOneWidget);
    expect(find.textContaining('o•••@example.com'), findsOneWidget);
    expect(app.store.session, isNull); // not logged in yet
    await type(tester, 'step_code', '123456');
    await tap(tester, 'step_save');
    expect(find.text('Wrong code. You can try 4 more times.'), findsOneWidget);
    right = true;
    await tap(tester, 'step_save');
    expect(find.byKey(const Key('tile_students')), findsOneWidget);
    expect(find.byKey(const Key('lock_screen')), findsNothing); // the password was typed just now
    expect(bodyOf(server.calls('POST', '/auth/step/code').last), {
      'ticket': 'ticket-1',
      'code': '123456',
      'device_key': 'new-key',
    });
  });

  testWidgets('the first login: an address, the code, then the backup codes', (tester) async {
    final server = adminServer()
      ..on(
        'POST',
        '/auth/login',
        (_) => (200, stepJson(first: true, needsEmail: true, mayChange: true, email: null, backup: false)),
      )
      ..on(
        'POST',
        '/auth/step/email',
        (_) => (
          200,
          stepJson(first: true, mayChange: true, email: 'me@example.com', backup: false, wait: 2, login: false),
        ),
      )
      ..on('POST', '/auth/step/code', (_) => (200, doneJson(codes)));
    final app = await pumpApp(tester, server: server);
    await password(tester);
    expect(find.text('Confirm your email'), findsOneWidget);
    await tap(tester, 'step_save');
    expect(find.text('Please fill this in.'), findsOneWidget);
    await type(tester, 'step_email', 'me@example.com');
    await tap(tester, 'step_save');
    expect(find.textContaining('We confirm once'), findsOneWidget);
    expect(find.byKey(const Key('step_backup_switch')), findsNothing);
    expect(find.byKey(const Key('step_other_email')), findsOneWidget);
    await type(tester, 'step_code', '123456');
    await tap(tester, 'step_save');
    expect(find.text('Your backup codes'), findsOneWidget);
    expect(find.text(codes.last), findsOneWidget);
    expect(app.store.session, isNotNull);
    await tap(tester, 'codes_saved');
    expect(find.byKey(const Key('tile_students')), findsOneWidget);
    expect(find.text(codes.last), findsNothing);
  });

  testWidgets('a new code only after the wait', (tester) async {
    final server = adminServer()
      ..on('POST', '/auth/login', (_) => (200, stepJson(wait: 60)))
      ..on('POST', '/auth/step/resend', (_) => (200, stepJson(wait: 60, login: false)));
    await pumpApp(tester, server: server);
    await password(tester);
    final button = find.byKey(const Key('step_resend'));
    expect(tester.widget<TextButton>(button).onPressed, isNull);
    expect(find.textContaining('Send a new code in'), findsOneWidget);
    await tap(tester, 'step_again');
    server.on('POST', '/auth/login', (_) => (200, stepJson()));
    await password(tester);
    await tap(tester, 'step_resend');
    expect(find.text('We sent a new code'), findsOneWidget);
    expect(bodyOf(server.calls('POST', '/auth/step/resend').single), {'ticket': 'ticket-1'});
    await tap(tester, 'step_again');
  });

  testWidgets('a backup code when the email can’t be sent; too many wrong codes start again', (tester) async {
    final server = adminServer()
      ..on('POST', '/auth/login', (_) => (200, stepJson(problem: 'The email could not be sent')))
      ..on('POST', '/auth/step/code', (_) => (410, {'detail': 'Too many wrong codes. Please log in again'}));
    await pumpApp(tester, server: server);
    await password(tester);
    expect(find.text('The email could not be sent.'), findsOneWidget);
    await tap(tester, 'step_backup_switch');
    await type(tester, 'step_backup', 'ABCD-2345');
    await tap(tester, 'step_save');
    expect(find.byKey(const Key('login_button')), findsOneWidget);
    expect(find.text('Too many wrong codes. Please log in again'), findsOneWidget);
  });

  testWidgets('Back goes from the backup code to the code, and then to the login', (tester) async {
    final server = adminServer()..on('POST', '/auth/login', (_) => (200, stepJson()));
    await pumpApp(tester, server: server);
    await password(tester);
    await tap(tester, 'step_backup_switch');
    await tester.binding.handlePopRoute();
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('step_code')), findsOneWidget);
    await tester.binding.handlePopRoute();
    await tester.pumpAndSettle();
    expect(find.byKey(const Key('login_button')), findsOneWidget);
  });

  testWidgets('the password on the lock can ask for a code too; starting again ends the saved login', (tester) async {
    final server = adminServer()
      ..on('POST', '/auth/login', (_) => (200, stepJson()))
      ..on('POST', '/auth/logout', (_) => (204, null));
    final app = await pumpApp(tester, server: server, saved: savedAdmin, lock: FakeLock(LockAnswer.none));
    expect(find.byKey(const Key('lock_screen')), findsOneWidget);
    await type(tester, 'lock_password', 'secret-pass');
    await tap(tester, 'unlock');
    expect(find.byKey(const Key('code_screen')), findsOneWidget);
    expect(find.byKey(const Key('tile_students')), findsNothing);
    await tap(tester, 'step_again');
    expect(find.byKey(const Key('login_button')), findsOneWidget);
    expect(app.store.session, isNull);
    expect(server.calls('POST', '/auth/logout'), hasLength(1));
  });

  testWidgets('a student sees the devices, and logs one out', (tester) async {
    var list = [device(1, 'App on Android', current: true), device(2, 'Chrome on Windows', kind: 'web')];
    final server = FakeServer()
      ..on('GET', '/me', (_) => (200, userJson(Role.student)))
      ..on('GET', '/me/logins', (_) => (200, loginsJson(list)))
      ..on('DELETE', '/me/logins/2', (_) {
        list = list.sublist(0, 1);
        return (200, loginsJson(list));
      });
    await pumpApp(tester, server: server, saved: sessionFor(Role.student));
    await tester.tap(find.text('AR'));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.byKey(const Key('my_logins')), 200);
    await tap(tester, 'my_logins');
    expect(find.textContaining('This phone'), findsOneWidget);
    expect(find.text('Safe login'), findsNothing);
    expect(find.byKey(const Key('log_out_1')), findsNothing);
    await tap(tester, 'log_out_2');
    await tap(tester, 'confirm_yes');
    expect(find.textContaining('Chrome on Windows  '), findsNothing);
    expect(find.byKey(const Key('device_2')), findsNothing);
    expect(server.calls('DELETE', '/me/logins/2'), hasLength(1));
  });

  Future<FakeServer> openLogins(WidgetTester tester) async {
    final server = adminServer()
      ..on('GET', '/me/logins', (_) => (200, loginsJson([device(1, 'App on Android', current: true)], step: true)));
    await pumpApp(tester, server: server, saved: savedAdmin);
    await tester.tap(find.text('GA'));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.byKey(const Key('my_logins')), 200);
    await tap(tester, 'my_logins');
    return server;
  }

  testWidgets('new backup codes with the password', (tester) async {
    final server = await openLogins(tester);
    server.on('POST', '/me/backup-codes', (_) => (200, {'codes': codes}));
    expect(find.textContaining('7 left'), findsOneWidget);
    await tap(tester, 'new_backup_codes');
    await type(tester, 'box_password', 'secret-pass');
    await tap(tester, 'form_save');
    expect(find.text(codes.first), findsOneWidget);
    expect(bodyOf(server.calls('POST', '/me/backup-codes').single), {'password': 'secret-pass'});
    await tap(tester, 'codes_saved');
    expect(find.text(codes.first), findsNothing);
  });

  testWidgets('another email address needs a code from both', (tester) async {
    final server = await openLogins(tester);
    server
      ..on('POST', '/me/email', (_) => (200, stepJson(email: 'new@example.com', login: false)))
      ..on('POST', '/me/email/confirm', (_) => (200, {...adminJson(), 'email': 'new@example.com'}));
    await tap(tester, 'change_email');
    await type(tester, 'box_email', 'new@example.com');
    await type(tester, 'box_password', 'secret-pass');
    await tap(tester, 'form_save');
    expect(find.text('Code sent to new@example.com'), findsOneWidget);
    await type(tester, 'box_code_new', '111111');
    await type(tester, 'box_code_old', '222222');
    await tap(tester, 'form_save');
    expect(bodyOf(server.calls('POST', '/me/email/confirm').single), {
      'ticket': 'ticket-1',
      'new_code': '111111',
      'old_code': '222222',
    });
    expect(find.text('Your email address is changed'), findsOneWidget);
  });

  testWidgets('the profile form leaves the email alone', (tester) async {
    final server = adminServer()..on('PUT', '/me/contact', (_) => (200, adminJson()));
    await pumpApp(tester, server: server, saved: savedAdmin);
    await tester.tap(find.text('GA'));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.byKey(const Key('edit_profile')), 200);
    await tap(tester, 'edit_profile');
    expect(find.byKey(const Key('edit_email')), findsNothing);
    expect(find.byKey(const Key('edit_email_codes')), findsOneWidget);
    await type(tester, 'edit_phone', '9800000000');
    await tap(tester, 'save_profile');
    expect(bodyOf(server.calls('PUT', '/me/contact').single), {'phone': '9800000000'});
  });

  testWidgets('the admin clears the email step of a teacher who is an admin too', (tester) async {
    Map<String, dynamic> teacher(bool step) => {
      'id': 9,
      'login_id': 'T009',
      'employee_no': 'T009',
      'full_name': 'Hari Thapa',
      'email': null,
      'phone': null,
      'program': null,
      'designation': null,
      'is_active': true,
      'must_change_password': false,
      'photo_id': null,
      'email_step': step,
    };
    final server = adminServer()
      ..on('GET', '/admin/programs', (_) => (200, <Object>[]))
      ..on('GET', '/admin/teachers', (_) => (200, [teacher(true)]))
      ..on('GET', '/admin/teachers/9', (_) => (200, teacher(true)))
      ..on('POST', '/admin/users/9/clear-email-step', (_) => (204, null));
    await pumpApp(tester, server: server, saved: savedAdmin);
    await tap(tester, 'tile_teachers');
    await tester.tap(find.text('Hari Thapa'));
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(find.byKey(const Key('clear_email_step')), 200);
    await tap(tester, 'clear_email_step');
    await tap(tester, 'confirm_yes');
    expect(server.calls('POST', '/admin/users/9/clear-email-step'), hasLength(1));
    expect(find.text('At the next login Hari Thapa types an email address again'), findsOneWidget);
  });
}
