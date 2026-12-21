import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'config.dart';

/// Colors taken from the home-screen designs in docs/ui.
class MitColors {
  static const lightPage = Color(0xFFB5B5B5); // grey page behind the tiles
  static const darkPage = Color(0xFF121212);
  static const darkTile = Color(0xFF2A2A2A);
  static const homePage = Color(0xFFE4E9F2); // light blue-grey behind the new home screen (Stage 10a)
  static const actionOrange = Color(0xFFFF7A1A); // SUBMIT / TAKE ATTENDANCE buttons on the blue card
  static const done = Color(0xFF2E9E5B);
}

/// The blue of the "Upcoming activities" card: the college colour, made bright enough for white text
/// (MIT's navy #1F3A6E becomes the blue of the design).
Color cardBlue(Color collegeColor) {
  final hsl = HSLColor.fromColor(collegeColor);
  return hsl.withSaturation(hsl.saturation < 0.7 ? 0.7 : hsl.saturation).withLightness(0.48).toColor();
}

/// In a browser (the web test version) screens change without the app's own slide and swipe-back:
/// the browser already has them (Safari's edge swipe = Back), and both together went back twice.
class _BrowserPageTransitions extends PageTransitionsBuilder {
  const _BrowserPageTransitions();

  @override
  Widget buildTransitions<T>(
    PageRoute<T> route,
    BuildContext context,
    Animation<double> animation,
    Animation<double> secondaryAnimation,
    Widget child,
  ) => child;
}

/// The phone apps keep their normal animations; only the web version changes.
PageTransitionsTheme pageTransitionsFor({required bool web}) => web
    ? PageTransitionsTheme(builders: {for (final p in TargetPlatform.values) p: const _BrowserPageTransitions()})
    : const PageTransitionsTheme();

ThemeData buildTheme(Brightness brightness) {
  final dark = brightness == Brightness.dark;
  final scheme = ColorScheme.fromSeed(seedColor: collegeColor, brightness: brightness);
  return ThemeData(
    useMaterial3: true,
    colorScheme: scheme,
    pageTransitionsTheme: pageTransitionsFor(web: kIsWeb),
    scaffoldBackgroundColor: dark ? MitColors.darkPage : Colors.white,
    cardTheme: CardThemeData(
      color: dark ? MitColors.darkTile : Colors.white,
      elevation: 0,
      margin: EdgeInsets.zero,
      shape: RoundedRectangleBorder(borderRadius: BorderRadius.circular(16)),
    ),
    inputDecorationTheme: const InputDecorationTheme(border: OutlineInputBorder()),
  );
}

/// Gives access to the phone's small key-value storage. Set in main.dart.
final sharedPreferencesProvider = Provider<SharedPreferences>(
  (ref) => throw UnimplementedError('sharedPreferencesProvider must be overridden in main()'),
);

/// Light, dark or the same as the phone; remembered between app starts. Light until the person chooses.
class ThemeModeController extends Notifier<ThemeMode> {
  static const _key = 'theme_mode';

  @override
  ThemeMode build() {
    final saved = ref.read(sharedPreferencesProvider).getString(_key);
    return ThemeMode.values.firstWhere((m) => m.name == saved, orElse: () => ThemeMode.light);
  }

  void set(ThemeMode mode) {
    state = mode;
    ref.read(sharedPreferencesProvider).setString(_key, mode.name);
  }
}

final themeModeProvider = NotifierProvider<ThemeModeController, ThemeMode>(ThemeModeController.new);

/// Sun or moon: one tap changes between light and dark (Home's top bar and the bell's page).
class ThemeButton extends ConsumerWidget {
  const ThemeButton({super.key, this.color, this.size});

  final Color? color;
  final double? size;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final dark = Theme.of(context).brightness == Brightness.dark; // what is on screen, also for "same as the phone"
    return IconButton(
      key: const Key('theme_toggle'),
      tooltip: dark ? 'Switch to light mode' : 'Switch to dark mode',
      iconSize: size,
      icon: Icon(dark ? Icons.light_mode_outlined : Icons.dark_mode_outlined, color: color),
      onPressed: () => ref.read(themeModeProvider.notifier).set(dark ? ThemeMode.light : ThemeMode.dark),
    );
  }
}
