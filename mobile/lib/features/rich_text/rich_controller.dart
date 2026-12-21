import 'package:flutter/widgets.dart';
import 'package:flutter_quill/flutter_quill.dart';
import 'package:flutter_quill/quill_delta.dart';
import 'package:quill_native_bridge/quill_native_bridge.dart';

import 'rich_fonts.dart';
import 'rich_model.dart';
import 'word_paste.dart';

const _paragraphSettings = {'list', 'align', 'indent', 'line-height', 'header', 'hanging', 'first-line'};

/// The text being written, with the actions the toolbar needs. Keeps flutter_quill away from the screens.
class RichController {
  /// Nothing written yet: starts in APA 7 (Times New Roman 12, double spacing, first-line indent).
  RichController({String text = '', Pieces? pieces}) : _apa = text.isEmpty && pieces == null {
    quill = QuillController(
      document: _document(
        pieces ??
            [
              if (text.isNotEmpty) {'insert': text} else {'insert': '\n', 'attributes': Apa.body.line},
            ],
      ),
      selection: const TextSelection.collapsed(offset: 0),
      config: QuillControllerConfig(
        // ignore: experimental_member_use
        clipboardConfig: QuillClipboardConfig(enableExternalRichPaste: false, onClipboardPaste: _paste),
      ),
    );
    quill.emptyLineStyle = _styleBefore;
    if (_apa) loadFonts(apaFont.values);
    if (pieces != null) _loadFonts(pieces);
  }

  late final QuillController quill;
  final bool _apa;

  static void _loadFonts(Pieces pieces) =>
      loadFonts([for (final p in pieces) (p['attributes'] as Map?)?['font'] as String?]);

  /// Font and size for typing in an empty paragraph: those of the text above it, as in Word.
  Style _styleBefore(int index) {
    var at = index - 1;
    final text = quill.document.toPlainText();
    while (at >= 0 && text[at] == '\n') {
      at--;
    }
    if (at < 0) return _apa ? _style(apaFont) : const Style();
    final above = quill.document.collectStyle(at, 1).attributes;
    return _style({
      for (final k in ['font', 'size'])
        if (above[k]?.value != null) k: above[k]!.value,
    });
  }

  static Style _style(Map<String, dynamic> values) =>
      Style.attr({for (final v in values.entries) v.key: Attribute<Object?>(v.key, AttributeScope.inline, v.value)});

  static Document _document(Pieces pieces) {
    final all = [...pieces];
    if (all.isEmpty || !(all.last['insert'] as String).endsWith('\n')) all.add({'insert': '\n'});
    return Document.fromJson(all);
  }

  void dispose() => quill.dispose();

  String get text => quill.document.toPlainText().trim();

  /// What to save; null when nothing is formatted (then the plain text is enough).
  Pieces? get pieces {
    if (text.isEmpty) return null;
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
    insert(pieces);
    return true;
  }

  /// Puts formatted text at the cursor (instead of the chosen text).
  void insert(Pieces pieces) {
    _loadFonts(pieces);
    final at = quill.selection.isValid ? quill.selection : const TextSelection.collapsed(offset: 0);
    final length = pieces.fold(0, (n, p) => n + (p['insert'] as String).length);
    quill.replaceText(
      at.start,
      at.end - at.start,
      Delta.fromJson(pieces),
      TextSelection.collapsed(offset: at.start + length),
    );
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
    // a paragraph is one of these, never two
    const one = ['list', 'hanging', 'first-line'];
    if (value != null && one.contains(key)) {
      for (final other in one) {
        if (other != key && style[other] != null) _set(other, null);
      }
    }
    _set(key, value);
  }

  void indent(int by) {
    final now = ((style['indent'] as num?)?.toInt() ?? 0) + by;
    if (now >= 0 && now <= 8) _set('indent', now == 0 ? null : now);
  }

  /// Makes the chosen paragraphs one of APA's kinds.
  void apa(Apa kind) {
    loadFonts(apaFont.values);
    final chosen = quill.selection;
    final at = chosen.isValid ? chosen : const TextSelection.collapsed(offset: 0);
    // whole paragraphs, also when only the cursor is in one
    final text = quill.document.toPlainText();
    final start = at.start == 0 ? 0 : text.lastIndexOf('\n', at.start - 1) + 1;
    var end = text.indexOf('\n', at.end);
    if (end < 0) end = text.length - 1;
    quill.updateSelection(TextSelection(baseOffset: start, extentOffset: end), ChangeSource.local);
    for (final key in ['align', 'indent', 'header', 'list', 'hanging', 'first-line']) {
      if (kind.line[key] == null) _set(key, null);
    }
    kind.line.forEach(_set);
    for (final key in ['size', 'color', 'background']) {
      _set(key, null);
    }
    if (start == end) {
      quill.updateSelection(at, ChangeSource.local);
      quill.formatSelection(Attribute<Object?>('font', AttributeScope.inline, apaFont['font']));
      kind.text.forEach(_set);
      return;
    }
    _set('font', apaFont['font']);
    if (kind == Apa.body || kind == Apa.reference || kind == Apa.quote) {
      if (style['bold'] != null) _set('bold', null); // it was a heading; bold words inside stay
    }
    kind.text.forEach(_set);
    quill.updateSelection(at, ChangeSource.local);
  }

  /// The whole answer in APA 7 (undo brings the old look back).
  void apaAll() {
    final now =
        pieces ??
        [
          {'insert': '$text\n'},
        ];
    if (text.isEmpty) return;
    final apa = apaPieces(now);
    _loadFonts(apa);
    quill.replaceText(0, quill.document.length - 1, Delta.fromJson(apa), const TextSelection.collapsed(offset: 0));
  }

  void clear() {
    final used = {for (final s in quill.getAllSelectionStyles()) ...s.attributes.keys, ...style.keys};
    for (final key in used) {
      _set(key, null);
    }
  }

  void selectAll() =>
      quill.updateSelection(TextSelection(baseOffset: 0, extentOffset: quill.document.length - 1), ChangeSource.local);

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
