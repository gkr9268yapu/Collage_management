import 'package:flutter/widgets.dart';
import 'package:flutter_quill/flutter_quill.dart';
import 'package:flutter_quill/quill_delta.dart';
import 'package:quill_native_bridge/quill_native_bridge.dart';

import 'rich_model.dart';
import 'word_paste.dart';

const _paragraphSettings = {'list', 'align', 'indent', 'line-height', 'header', 'hanging'};

/// The text being written, with the actions the toolbar needs. Keeps flutter_quill away from the screens.
class RichController {
  RichController({String text = '', Pieces? pieces}) {
    // our own paragraph setting: Enter must carry it to the next paragraph, like lists
    Attribute.blockKeys.add('hanging');
    Attribute.blockKeysExceptHeader.add('hanging');
    quill = QuillController(
      document: _document(
        pieces ??
            [
              if (text.isNotEmpty) {'insert': text},
            ],
      ),
      selection: const TextSelection.collapsed(offset: 0),
      config: QuillControllerConfig(
        // marked experimental in the package: its version is pinned in pubspec.yaml
        // ignore: experimental_member_use
        clipboardConfig: QuillClipboardConfig(enableExternalRichPaste: false, onClipboardPaste: _paste),
      ),
    );
  }

  late final QuillController quill;

  static Document _document(Pieces pieces) {
    final all = [...pieces];
    if (all.isEmpty || !(all.last['insert'] as String).endsWith('\n')) all.add({'insert': '\n'});
    return Document.fromJson(all);
  }

  void dispose() => quill.dispose();

  String get text => quill.document.toPlainText().trim();

  /// What to save; null when nothing is formatted (then the plain text is enough).
  Pieces? get pieces {
    final all = [
      for (final op in quill.document.toDelta().toJson().cast<Map<String, dynamic>>())
        if (op['insert'] is String) {...op},
    ];
    // no empty lines at the end
    while (all.isNotEmpty) {
      final last = all.last['insert'] as String;
      if (last.trim().isNotEmpty) {
        if (last.endsWith('\n')) all.last['insert'] = '${last.trimRight()}\n';
        break;
      }
      if (all.length > 1 && !(all[all.length - 2]['insert'] as String).endsWith('\n')) {
        all.last['insert'] = '\n';
        break;
      }
      all.removeLast();
    }
    return all.any((p) => p.containsKey('attributes')) ? all : null;
  }

  // ---------- paste ----------
  Future<bool> _paste() async {
    try {
      final html = await QuillNativeBridge().getClipboardHtml();
      return html != null && pasteHtml(html);
    } catch (e) {
      debugPrint('No formatted text to paste: $e');
      return false; // the plain text is pasted instead
    }
  }

  bool pasteHtml(String html) {
    final pieces = piecesFromHtml(html);
    if (pieces.every((p) => (p['insert'] as String).trim().isEmpty)) return false;
    final at = quill.selection.isValid ? quill.selection : const TextSelection.collapsed(offset: 0);
    final length = pieces.fold(0, (n, p) => n + (p['insert'] as String).length);
    quill.replaceText(
      at.start,
      at.end - at.start,
      Delta.fromJson(pieces),
      TextSelection.collapsed(offset: at.start + length),
    );
    return true;
  }

  // ---------- toolbar ----------
  Map<String, dynamic> get style => {
    for (final a in quill.getSelectionStyle().attributes.values)
      if (a.value != null) a.key: a.value,
  };

  void _set(String key, Object? value) => quill.formatSelection(
    Attribute<Object?>(key, _paragraphSettings.contains(key) ? AttributeScope.block : AttributeScope.inline, value),
  );

  void format(String key, Object? value) => _set(key, value);
  void toggle(String key) => _set(key, style[key] == null ? true : null);

  void paragraph(String key, Object? value) {
    // a paragraph is a list or hanging, not both
    if (value != null && key == 'list' && style['hanging'] != null) _set('hanging', null);
    if (value != null && key == 'hanging' && style['list'] != null) _set('list', null);
    _set(key, value);
  }

  void indent(int by) {
    final now = ((style['indent'] as num?)?.toInt() ?? 0) + by;
    if (now >= 0 && now <= 8) _set('indent', now == 0 ? null : now);
  }

  void clear() {
    final used = {for (final s in quill.getAllSelectionStyles()) ...s.attributes.keys, ...style.keys};
    for (final key in used) {
      _set(key, null);
    }
  }

  void link(String address) {
    final at = quill.selection;
    if (!at.isValid || at.isCollapsed) {
      final start = at.isValid ? at.start : 0;
      final end = start + address.length;
      quill.replaceText(start, 0, address, TextSelection(baseOffset: start, extentOffset: end));
      _set('link', address);
      quill.updateSelection(TextSelection.collapsed(offset: end), ChangeSource.local);
    } else {
      _set('link', address);
    }
  }
}
