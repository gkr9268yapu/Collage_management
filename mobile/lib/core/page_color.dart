/// The colour of the web page around the app (web version only; on Android this does nothing).
library;

export 'page_color_other.dart' if (dart.library.js_interop) 'page_color_web.dart';
