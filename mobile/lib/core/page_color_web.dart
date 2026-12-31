import 'dart:js_interop';

@JS('mitPageColor')
external JSFunction? get _function;

/// Browser: an iPhone paints the strip behind the clock in the colour of the page (see web/index.html).
void showPageColor({required bool dark}) => _function?.callAsFunction(null, dark.toJS);
