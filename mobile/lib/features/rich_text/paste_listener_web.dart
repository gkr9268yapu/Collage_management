import 'dart:js_interop';

import 'package:web/web.dart' as web;

/// Browser: Ctrl+V gives the page a "paste" event with the formatted text inside. (Asking the clipboard
/// directly only works on https pages, so not on the test server.) Returns the function that stops listening.
void Function() listenForPaste(bool Function(String html) onHtml) {
  void onPaste(web.Event event) {
    final html = (event as web.ClipboardEvent).clipboardData?.getData('text/html') ?? '';
    if (html.isEmpty || !onHtml(html)) return; // plain text: the normal paste
    event.preventDefault();
    event.stopImmediatePropagation();
  }

  final listener = onPaste.toJS;
  web.document.addEventListener('paste', listener, web.AddEventListenerOptions(capture: true));
  return () => web.document.removeEventListener('paste', listener, web.EventListenerOptions(capture: true));
}
