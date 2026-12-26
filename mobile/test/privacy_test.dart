import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/core/config.dart';
import 'package:mit_college/data/models.dart';
import 'package:mit_college/features/profile/profile_screen.dart';

import 'support.dart';

Future<void> tap(WidgetTester tester, String key) async {
  await tester.ensureVisible(find.byKey(Key(key)));
  await tester.pumpAndSettle();
  await tester.tap(find.byKey(Key(key)));
  await tester.pumpAndSettle();
}

void main() {
  testWidgets('the profile opens the college privacy policy in the browser', (tester) async {
    final opened = <Uri>[];
    await pumpApp(
      tester,
      saved: sessionFor(Role.student),
      overrides: [
        openLinkProvider.overrideWithValue((uri) async {
          opened.add(uri);
          return true;
        }),
      ],
    );
    await tap(tester, 'avatar');
    await tester.scrollUntilVisible(find.byKey(const Key('privacy_policy')), 200);
    await tap(tester, 'privacy_policy');
    expect(opened, [Uri.parse('http://10.0.2.2:8000/privacy')]);
  });

  testWidgets('no browser: the page address is shown instead', (tester) async {
    await pumpApp(
      tester,
      saved: sessionFor(Role.teacher),
      overrides: [openLinkProvider.overrideWithValue((uri) async => false)],
    );
    await tap(tester, 'avatar');
    await tester.scrollUntilVisible(find.byKey(const Key('privacy_policy')), 200);
    await tap(tester, 'privacy_policy');
    expect(find.text('Could not open the page. Its address: $privacyPolicyUrl'), findsOneWidget);
  });
}
