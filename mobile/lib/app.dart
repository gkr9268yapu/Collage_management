import 'package:flutter/services.dart' show SystemUiOverlayStyle;
import 'package:material_ui/material_ui.dart';
import 'package:flutter_quill/flutter_quill.dart' show FlutterQuillLocalizations;
import 'package:flutter_riverpod/flutter_riverpod.dart';

import 'core/config.dart';
import 'core/router.dart';
import 'core/theme.dart';
import 'features/auth/lock_gate.dart';
import 'features/notifications/push_controller.dart';

class MitApp extends ConsumerWidget {
  const MitApp({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    ref.watch(pushControllerProvider); // push notifications follow the login
    return MaterialApp.router(
      scaffoldMessengerKey: scaffoldMessengerKey,
      title: collegeName,
      debugShowCheckedModeBanner: false,
      theme: buildTheme(Brightness.light),
      darkTheme: buildTheme(Brightness.dark),
      localizationsDelegates: FlutterQuillLocalizations.localizationsDelegates, // the answer editor needs them
      themeMode: ref.watch(themeModeProvider),
      // the clock and battery: dark on a light page, white on a dark one (the photo of the login page asks for white)
      builder: (context, child) => AnnotatedRegion<SystemUiOverlayStyle>(
        value: Theme.of(context).brightness == Brightness.dark ? SystemUiOverlayStyle.light : SystemUiOverlayStyle.dark,
        child: LockGate(child: child!),
      ),
      routerConfig: ref.watch(routerProvider),
    );
  }
}
