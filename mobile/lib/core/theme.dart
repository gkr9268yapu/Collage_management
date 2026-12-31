import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:shared_preferences/shared_preferences.dart';

import 'config.dart';
import 'page_color.dart';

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

/// The college colour, stronger, for the login page: its button, icons and the top without a photo.
/// Dark enough for white text on it, whatever colour the college has.
Color vividColor(Color collegeColor) {
  final hsl = HSLColor.fromColor(collegeColor);
  var color = hsl
      .withSaturation((hsl.saturation * 1.45).clamp(0, 1).toDouble())
      .withLightness((hsl.lightness + 0.06).clamp(0, 0.4).toDouble());
  while (1.05 / (color.toColor().computeLuminance() + 0.05) < 4.5) {
    color = color.withLightness((color.lightness - 0.02).clamp(0, 1).toDouble());
  }
  return color.toColor();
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

/// Light or dark mode, remembered between app starts.
class ThemeModeController extends Notifier<ThemeMode> {
  static const _key = 'theme_mode';

  @override
  ThemeMode build() {
    final dark = ref.read(sharedPreferencesProvider).getString(_key) == 'dark';
    showPageColor(dark: dark);
    return dark ? ThemeMode.dark : ThemeMode.light;
  }

  void toggle() {
    state = state == ThemeMode.dark ? ThemeMode.light : ThemeMode.dark;
    showPageColor(dark: state == ThemeMode.dark);
    ref.read(sharedPreferencesProvider).setString(_key, state == ThemeMode.dark ? 'dark' : 'light');
  }
}

final themeModeProvider = NotifierProvider<ThemeModeController, ThemeMode>(ThemeModeController.new);
