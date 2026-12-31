/// The login page with the campus photo (the same design as the website's).
library;

import 'package:flutter/services.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/core/config.dart';
import 'package:mit_college/core/theme.dart';
import 'package:mit_college/data/models.dart';
import 'package:mit_college/features/auth/login_screen.dart';
import 'package:mit_college/features/profile/profile_screen.dart' show openLinkProvider;

import 'support.dart';

Finder key(String k) => find.byKey(Key(k));

double contrastWithWhite(Color c) => 1.05 / (c.computeLuminance() + 0.05);

Future<void> showHeader(WidgetTester tester, LoginHeader header) => tester.pumpWidget(
  MaterialApp(
    home: Scaffold(body: SingleChildScrollView(child: header)),
  ),
);

void main() {
  testWidgets('shows the welcome, the two boxes with their names, and the help', (tester) async {
    await pumpApp(tester);
    for (final text in ['Welcome Back!', 'Log In', 'Student or Staff ID', 'Password', 'Log in', 'Privacy Policy']) {
      expect(find.text(text, findRichText: true), findsOneWidget, reason: text);
    }
    expect(find.textContaining('Forgot your password?'), findsOneWidget);
    expect(find.text(collegeFullName.toUpperCase()), findsOneWidget);
  });

  testWidgets('empty boxes say what is missing and nothing is sent', (tester) async {
    final app = await pumpApp(tester);
    await tester.tap(key('login_button'));
    await tester.pumpAndSettle();
    expect(find.text('Enter your ID'), findsOneWidget);
    expect(find.text('Enter your password'), findsOneWidget);
    expect(app.server.calls('POST', '/auth/login'), isEmpty);

    await tester.enterText(key('login_id'), '1'); // the message goes while typing
    await tester.pumpAndSettle();
    expect(find.text('Enter your ID'), findsNothing);
    expect(find.text('Enter your password'), findsOneWidget);
  });

  testWidgets('Show and Hide the password', (tester) async {
    await pumpApp(tester);
    bool hidden() => tester
        .widget<EditableText>(find.descendant(of: key('password'), matching: find.byType(EditableText)))
        .obscureText;
    expect(hidden(), isTrue);
    await tester.tap(find.text('Show'));
    await tester.pumpAndSettle();
    expect(hidden(), isFalse);
    await tester.tap(find.text('Hide'));
    await tester.pumpAndSettle();
    expect(hidden(), isTrue);
  });

  testWidgets('a wrong password shows the message of the server, the right one logs in', (tester) async {
    final server = FakeServer()
      ..on('POST', '/auth/login', (r) {
        final ok = bodyOf(r)['password'] == 'right-pass';
        return ok ? (200, loginJson(Role.student)) : (401, {'detail': 'Wrong ID or password'});
      })
      ..on('GET', '/me', (_) => (200, userJson(Role.student)));
    final app = await pumpApp(tester, server: server);
    await tester.enterText(key('login_id'), ' 115472 ');
    await tester.enterText(key('password'), 'wrong');
    await tester.tap(key('login_button'));
    await tester.pumpAndSettle();
    expect(key('login_error'), findsOneWidget);
    expect(find.text('Wrong ID or password'), findsOneWidget);

    await tester.enterText(key('password'), 'right-pass');
    await tester.testTextInput.receiveAction(TextInputAction.done); // the keyboard's own button
    await tester.pumpAndSettle();
    expect(bodyOf(server.calls('POST', '/auth/login').last)['login_id'], '115472');
    expect(app.store.session, isNotNull);
    expect(find.byType(LoginScreen), findsNothing);
  });

  testWidgets('Privacy Policy opens the page of the college', (tester) async {
    final opened = <Uri>[];
    await pumpApp(
      tester,
      overrides: [
        openLinkProvider.overrideWithValue((uri) async {
          opened.add(uri);
          return true;
        }),
      ],
    );
    await tester.ensureVisible(key('login_privacy'));
    await tester.tap(key('login_privacy'));
    await tester.pumpAndSettle();
    expect(opened, [privacyPolicyUrl]);
  });

  for (final dark in [false, true]) {
    testWidgets('fits a small phone, big letters, a tablet and a phone on its side (${dark ? 'dark' : 'light'})', (
      tester,
    ) async {
      await pumpApp(tester, prefs: {'theme_mode': dark ? 'dark' : 'light'});
      tester.view.devicePixelRatio = 1;
      addTearDown(tester.platformDispatcher.clearTextScaleFactorTestValue);
      for (final (size, letters) in [
        (const Size(320, 568), 1.0),
        (const Size(360, 640), 2.0),
        (const Size(800, 1280), 1.0),
        (const Size(740, 360), 1.3),
      ]) {
        tester.view.physicalSize = size;
        tester.platformDispatcher.textScaleFactorTestValue = letters;
        await tester.pumpAndSettle();
        expect(tester.takeException(), isNull, reason: '$size x$letters');
        await tester.ensureVisible(key('login_privacy')); // the last thing can be reached
        await tester.pumpAndSettle();
        expect(tester.getRect(key('login_privacy')).bottom, lessThanOrEqualTo(size.height), reason: '$size');
      }
    });
  }

  testWidgets('the clock and battery are white on the photo', (tester) async {
    await pumpApp(tester);
    final inner = find.descendant(
      of: find.byType(LoginScreen),
      matching: find.byType(AnnotatedRegion<SystemUiOverlayStyle>),
    );
    expect(tester.widget<AnnotatedRegion<SystemUiOverlayStyle>>(inner.first).value, SystemUiOverlayStyle.light);
  });

  testWidgets('a college without photo, logo and motto gets its colour and its short name', (tester) async {
    await showHeader(tester, const LoginHeader(photo: null, logo: null, fullName: 'Everest College', motto: ''));
    expect(find.byType(Image), findsNothing);
    expect(find.text(collegeShortName), findsOneWidget);
    expect(find.text('EVEREST COLLEGE'), findsOneWidget);
    expect(tester.takeException(), isNull);
  });

  testWidgets('a photo or logo that cannot be read does not break the login', (tester) async {
    await showHeader(
      tester,
      const LoginHeader(photo: AssetImage('no/photo.jpg'), logo: AssetImage('no/logo.png'), motto: 'Learn'),
    );
    await tester.pumpAndSettle();
    expect(tester.takeException(), isNull);
    expect(find.text(collegeShortName), findsOneWidget); // the name instead of the logo
    expect(find.text('Learn'), findsOneWidget);
  });

  test('white letters can be read on the button, whatever colour the college has', () {
    for (final hex in ['#1F3A6E', '#7A1F2B', '#FFD400', '#00C853', '#FFFFFF', '#000000', '#FF7A1A', '#9E9E9E']) {
      expect(contrastWithWhite(vividColor(colorFromHex(hex))), greaterThanOrEqualTo(4.5), reason: hex);
    }
  });
}
