import 'package:flutter/foundation.dart' show kIsWeb, kReleaseMode;
import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'app.dart';
import 'core/config.dart';
import 'core/push.dart';
import 'core/session_store.dart';
import 'core/theme.dart';
import 'features/auth/auth_controller.dart';

Future<void> main() async {
  WidgetsFlutterBinding.ensureInitialized();
  // the web test version (testBuild) may use http on your own Wi-Fi; every other release needs https
  final problem = serverAddressProblem(baseUrl: apiBaseUrl, release: kReleaseMode && !testBuild);
  if (problem != null) return runApp(UnsafeBuildApp(problem));
  final prefs = await SharedPreferences.getInstance();
  runApp(
    ProviderScope(
      overrides: [
        sharedPreferencesProvider.overrideWithValue(prefs),
        if (kIsWeb) sessionStoreProvider.overrideWithValue(BrowserSessionStore(prefs)),
        // web: no push notifications (Android and iPhone only)
        pushPlatformProvider.overrideWithValue(kIsWeb ? const NoPushPlatform() : FirebasePushPlatform()),
      ],
      child: const MitApp(),
    ),
  );
}

/// Shown instead of the app when a release build points at a plain-http server.
class UnsafeBuildApp extends StatelessWidget {
  const UnsafeBuildApp(this.problem, {super.key});
  final String problem;

  @override
  Widget build(BuildContext context) => MaterialApp(
    debugShowCheckedModeBanner: false,
    home: Scaffold(
      body: SafeArea(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Center(
            child: Text(problem, key: const Key('unsafe_build'), textAlign: TextAlign.center),
          ),
        ),
      ),
    ),
  );
}
