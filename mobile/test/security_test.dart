import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/core/config.dart';
import 'package:mit_college/features/auth/auth_controller.dart';
import 'package:mit_college/main.dart';

import 'auth_controller_test.dart' show setup;
import 'support.dart';

void main() {
  test('release builds must use https; development may use http', () {
    expect(serverAddressProblem(baseUrl: 'http://10.0.2.2:8000', release: false), isNull);
    expect(serverAddressProblem(baseUrl: 'https://api.college.edu', release: true), isNull);
    expect(serverAddressProblem(baseUrl: 'http://api.college.edu', release: true), contains('https://'));
  });

  testWidgets('an unsafe release build shows why instead of the app', (tester) async {
    await tester.pumpWidget(const UnsafeBuildApp('unsafe'));
    expect(find.byKey(const Key('unsafe_build')), findsOneWidget);
  });

  test('a locked login shows the server message', () async {
    final (c, store, server) = setup();
    const locked = 'Too many wrong passwords. This login is locked; try again in 15 minutes.';
    server.on('POST', '/auth/login', (_) => (429, {'detail': locked}));
    c.read(authControllerProvider);
    await settle();
    expect(await c.read(authControllerProvider.notifier).login('S001', 'guess'), locked);
    expect(c.read(authControllerProvider), isA<LoggedOut>());
    expect(store.session, isNull);
  });

  test('the college colour comes from the build; a wrong value falls back to the default', () {
    expect(colorFromHex('#AA3300'), const Color(0xFFAA3300));
    expect(colorFromHex('1f3a6e'), const Color(0xFF1F3A6E));
    expect(colorFromHex('red'), const Color(0xFF1F3A6E));
    expect(collegeShortName, 'MIT'); // the defaults are MIT's
  });
}
