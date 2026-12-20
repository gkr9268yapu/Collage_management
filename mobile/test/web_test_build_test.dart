import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/core/config.dart';
import 'package:mit_college/core/session_store.dart';
import 'package:mit_college/core/theme.dart';
import 'package:mit_college/data/models.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'support.dart';

void main() {
  test('the web test version keeps the login in the browser storage', () async {
    SharedPreferences.setMockInitialValues({});
    final store = BrowserSessionStore(await SharedPreferences.getInstance());
    expect(await store.read(), isNull);
    await store.write(sessionFor(Role.teacher, access: 'access-9'));
    final back = await store.read();
    expect(back!.accessToken, 'access-9');
    expect(back.user.role, Role.teacher);
    await store.clear();
    expect(await store.read(), isNull);
  });

  test('a damaged saved login is ignored', () async {
    SharedPreferences.setMockInitialValues({'session_v1': 'not json'});
    expect(await BrowserSessionStore(await SharedPreferences.getInstance()).read(), isNull);
  });

  test('in a browser the app has no own page slide / swipe-back (Safari has its own)', () {
    final web = pageTransitionsFor(web: true);
    for (final p in TargetPlatform.values) {
      expect(web.builders[p].runtimeType.toString(), '_BrowserPageTransitions', reason: '$p');
    }
    // the phone apps keep the normal ones (iPhone: slide + swipe back)
    expect(pageTransitionsFor(web: false).builders, const PageTransitionsTheme().builders);
  });

  test('normal builds are not test builds (they keep the https rule)', () {
    expect(testBuild, isFalse);
    expect(apiBaseUrl, 'http://10.0.2.2:8000');
  });
}
