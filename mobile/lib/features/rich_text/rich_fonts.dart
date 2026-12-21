import 'package:flutter/foundation.dart';
import 'package:flutter/services.dart';

/// The fonts of Word's most used families. Microsoft's own files may not be put in an app; these free
/// ones have the same letter widths, so lines break at the same places (licences beside the files).
const _files = {
  'Times New Roman': 'Tinos',
  'Arial': 'Arimo',
  'Calibri': 'Carlito',
  'Cambria': 'Caladea',
  'Georgia': 'Gelasio',
  'Courier New': 'Cousine',
};
const _styles = ['Regular', 'Bold', 'Italic', 'BoldItalic'];
final _loading = <String, Future<void>>{};

/// Loads the fonts a text needs, once. They are big, so not at the start of the app; texts on screen
/// change to the font by themselves when it is ready. [onlyRegular]: for the font menu, which shows all.
Future<void> loadFonts(Iterable<String?> names, {bool onlyRegular = false}) => Future.wait([
  for (final name in names.toSet())
    if (_files[name] case final file?) ...[
      _loading[file] ??= _load(name!, file, ['Regular']),
      if (!onlyRegular) _loading['$file+'] ??= _load(name!, '$file+', _styles.sublist(1)),
    ],
]);

Future<void> _load(String name, String key, List<String> styles) async {
  try {
    final loader = FontLoader(name);
    for (final style in styles) {
      loader.addFont(rootBundle.load('assets/answer_fonts/${_files[name]}-$style.ttf'));
    }
    await loader.load();
  } catch (e) {
    _loading.remove(key)?.ignore(); // try again next time; the normal font is used until then
    debugPrint('Font $name could not be loaded: $e');
  }
}
