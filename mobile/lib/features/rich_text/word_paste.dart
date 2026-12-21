import 'package:html/dom.dart';
import 'package:html/parser.dart' as html;

import 'rich_model.dart';

/// Turns what Word, Google Docs or a web page puts on the clipboard (HTML) into our pieces.
/// Kept: bold, italic, underline, strike, size, kind of font, links, headings, lists, alignment,
/// indents (also hanging and first-line) and line spacing. Dropped: colours, pictures, page layout;
/// a table becomes lines of text.
Pieces piecesFromHtml(String source) => _Reader(source).read();

const _blocks = {
  'p', 'div', 'h1', 'h2', 'h3', 'h4', 'h5', 'h6', 'li', 'ul', 'ol', 'blockquote', 'pre', 'table', 'tbody', //
  'thead', 'tfoot', 'tr', 'section', 'article', 'header', 'footer', 'main', 'body', 'html', 'center', 'dl', 'dt', 'dd',
};
const _skipped = {'script', 'style', 'head', 'title', 'meta', 'link', 'img', 'svg', 'object', 'xml'};

typedef _Css = Map<String, String>;

class _Reader {
  _Reader(String source) : _document = html.parse(source), _fromGoogle = source.contains('docs-internal-guid') {
    for (final sheet in _document.querySelectorAll('style')) {
      _readSheet(sheet.text);
    }
  }

  final Document _document;
  final bool _fromGoogle; // Google Docs writes "double" as 2.4: 1.2 is its single spacing
  final _rules = <String, _Css>{}; // "p.MsoNormal" -> its settings
  final Pieces _out = [];
  final _line = <Run>[]; // the paragraph being read
  bool _tabbed = false; // it began with the Tab key: an indent made by hand

  Pieces read() {
    final body = _document.body;
    if (body == null) return const [];
    _children(body, const {}, const {});
    _endLine(const {});
    // one line without settings: paste it into the current paragraph, no new one
    if (_out.isNotEmpty && _out.last['insert'] == '\n' && !_out.last.containsKey('attributes')) _out.removeLast();
    return _out;
  }

  // ---------- style sheets ----------
  void _readSheet(String css) {
    final text = css
        .replaceAll(RegExp(r'<!--|-->'), '')
        .replaceAll(RegExp(r'/\*.*?\*/', dotAll: true), '')
        .replaceAll(RegExp(r'@[^{}]*\{[^{}]*\}'), '');
    for (final m in RegExp(r'([^{}]+)\{([^{}]*)\}').allMatches(text)) {
      for (final name in m[1]!.split(',')) {
        (_rules[name.trim().toLowerCase()] ??= {}).addAll(_declarations(m[2]!));
      }
    }
  }

  static _Css _declarations(String text) => {
    for (final part in text.split(';'))
      if (part.indexOf(':') case final i when i > 0)
        part.substring(0, i).trim().toLowerCase(): part.substring(i + 1).trim(),
  };

  _Css _css(Element e) {
    final tag = e.localName ?? '';
    final classes = (e.attributes['class'] ?? '').toLowerCase().split(RegExp(r'\s+')).where((c) => c.isNotEmpty);
    return {
      ...?_rules[tag],
      for (final c in classes) ...{...?_rules['.$c'], ...?_rules['$tag.$c']},
      'text-align': ?e.attributes['align'],
      ..._declarations(e.attributes['style'] ?? ''),
    };
  }

  // ---------- reading ----------
  void _children(Node parent, Map<String, dynamic> style, Map<String, dynamic> line) {
    for (final node in parent.nodes) {
      if (node is Text) {
        _text(node.data, style);
      } else if (node is Element) {
        _element(node, style, line);
      }
    }
  }

  void _element(Element e, Map<String, dynamic> style, Map<String, dynamic> line) {
    final tag = e.localName ?? '';
    if (_skipped.contains(tag)) return;
    if (tag == 'br') {
      // Word ends its clipboard with a <br> marker; elsewhere it is a new line
      if (!(e.attributes['class'] ?? '').contains('Apple-interchange')) _endLine(line, evenEmpty: true);
      return;
    }
    final css = _css(e);
    if ((css['mso-list'] ?? '').toLowerCase() == 'ignore') return; // Word's typed "1." or "·": we draw our own
    if (css.containsKey('mso-tab-count')) {
      _line.isEmpty ? _tabbed = true : _line.add(Run('\u2003', style));
      return;
    }
    if (css['display'] == 'none' || (css['mso-hide'] ?? '') == 'all') return;
    final inner = _textStyle(tag, css, style);
    if (e.attributes['href'] case final href? when RegExp(r'^(https?:|mailto:)', caseSensitive: false).hasMatch(href)) {
      inner['link'] = href;
      inner.remove('color');
      inner.remove('underline'); // links are underlined anyway
    }
    if (tag == 'td' || tag == 'th') {
      if (_line.isNotEmpty) _line.add(const Run('   ', {}));
      _inlineOnly(e, inner);
      return;
    }
    if (!_blocks.contains(tag)) {
      _children(e, inner, line);
      return;
    }

    _endLine(line); // text before this block
    final own = _lineStyle(e, tag, css, line);
    final before = _out.length;
    _children(e, inner, own);
    final isLeaf = _out.length == before && !e.children.any((c) => _blocks.contains(c.localName));
    // an empty <p> is an empty line; an empty <div> around other blocks is nothing
    _endLine(own, evenEmpty: isLeaf && (tag == 'p' || tag == 'li'));
  }

  void _inlineOnly(Element e, Map<String, dynamic> style) {
    for (final node in e.nodes) {
      if (node is Text) _text(node.data, style);
      if (node is Element && !_skipped.contains(node.localName)) {
        if (_line.isNotEmpty && _blocks.contains(node.localName)) _line.add(const Run(' ', {}));
        _inlineOnly(node, _textStyle(node.localName ?? '', _css(node), style));
      }
    }
  }

  void _text(String data, Map<String, dynamic> style) {
    var text = data.replaceAll(RegExp(r'[ \t\r\n\f]+'), ' ').replaceAll('\u00a0', ' ');
    if (text.startsWith(' ') && !data.startsWith('\u00a0') && (_line.isEmpty || _line.last.text.endsWith(' '))) {
      text = text.substring(1);
    }
    if (text.isNotEmpty) _line.add(Run(text, style));
  }

  void _endLine(Map<String, dynamic> style, {bool evenEmpty = false}) {
    final empty = _line.every((r) => r.text.trim().isEmpty);
    if (empty && !evenEmpty && _line.isEmpty) return;
    final own = {...style};
    if (_tabbed && own['list'] == null && own['hanging'] == null) own['first-line'] = true;
    _tabbed = false;
    if (!empty) {
      for (final r in _line) {
        _add(r.text, r.style);
      }
    }
    if (empty) own.remove('list');
    _add('\n', own);
    _line.clear();
  }

  void _add(String text, Map<String, dynamic> style) {
    if (text != '\n' && _out.isNotEmpty && _same(_out.last['attributes'] as Map? ?? const {}, style)) {
      final last = _out.last['insert'] as String;
      if (last != '\n') {
        _out.last['insert'] = '$last$text';
        return;
      }
    }
    _out.add({
      'insert': text,
      if (style.isNotEmpty) 'attributes': {...style},
    });
  }

  static bool _same(Map a, Map b) => a.length == b.length && a.entries.every((e) => b[e.key] == e.value);

  // ---------- settings ----------
  static Map<String, dynamic> _textStyle(String tag, _Css css, Map<String, dynamic> parent) {
    final s = {...parent};
    void set(String key, bool? on) {
      if (on == true) s[key] = true;
      if (on == false) s.remove(key);
    }

    set('bold', const {'b', 'strong', 'th'}.contains(tag) ? true : null);
    set('italic', const {'i', 'em', 'cite'}.contains(tag) ? true : null);
    set('underline', const {'u', 'ins'}.contains(tag) ? true : null);
    set('strike', const {'s', 'strike', 'del'}.contains(tag) ? true : null);
    final heading = RegExp(r'^h[1-6]$').hasMatch(tag);
    if (heading && css['font-size'] != null) set('bold', true); // Word: the heading's own look follows
    if (css['font-weight'] case final w? when !heading || css['font-size'] != null) {
      final n = int.tryParse(w);
      set('bold', w.startsWith('bold') || (n != null && n >= 600));
    }
    if (css['font-style'] case final v?) set('italic', v == 'italic' || v == 'oblique');
    final line = css['text-decoration'] ?? css['text-decoration-line'];
    if (line != null) {
      if (line.contains('underline')) set('underline', true);
      if (line.contains('line-through')) set('strike', true);
    }
    if (_points(css['font-size'], (s['size'] as num?)?.toDouble() ?? normalSize) case final size?) {
      final half = (size.clamp(6, 96) * 2).round() / 2;
      final num whole = half == half.roundToDouble() ? half.toInt() : half;
      if (whole == normalSize) {
        s.remove('size');
      } else {
        s['size'] = whole;
      }
    }
    if (css['font-family'] ?? _shorthandFont(css['font']) case final f?) {
      final name = fontNamed(f);
      name == null ? s.remove('font') : s['font'] = name;
    }
    if (tag == 'sub' || tag == 'sup') s['script'] = tag == 'sub' ? 'sub' : 'super';
    if (css['color'] case final c?) {
      final color = _color(c);
      color == null ? s.remove('color') : s['color'] = color;
    }
    if (css['mso-highlight'] ?? css['background-color'] ?? css['background'] case final c?) {
      final color = _color(c);
      color == null ? s.remove('background') : s['background'] = color;
    }
    return s;
  }

  Map<String, dynamic> _lineStyle(Element e, String tag, _Css css, Map<String, dynamic> parent) {
    final s = {...parent}..remove('first-line');
    switch (css['text-align']?.toLowerCase()) {
      case 'center' || 'right' || 'justify':
        s['align'] = css['text-align']!.toLowerCase();
      case 'left' || 'start':
        s.remove('align');
    }
    if (tag == 'center') s['align'] = 'center';
    if (RegExp(r'^h([1-6])$').firstMatch(tag) case final m?) {
      if (css['font-size'] == null) s['header'] = int.parse(m[1]!).clamp(1, 3);
    }

    final size = _points(css['font-size'], normalSize) ?? normalSize;
    if (css['line-height'] case final v?) {
      var ratio =
          double.tryParse(v) ??
          (v.endsWith('%')
              ? (double.tryParse(v.substring(0, v.length - 1)) ?? 100) / 100
              : (_points(v, size) ?? size) / size);
      if (_fromGoogle) ratio /= 1.2;
      s.remove('line-height');
      if (ratio >= 1.05) s['line-height'] = (ratio.clamp(1, 4) * 100).round() / 100;
    }

    // lists: Word writes paragraphs with "mso-list: l0 level2 lfo1"; everybody else uses <ul>/<ol>
    final word = RegExp(r'level(\d)').firstMatch(css['mso-list'] ?? '');
    if (word != null) {
      final level = int.parse(word[1]!) - 1;
      s['list'] = RegExp(r'^\s*\(?([0-9]+|[a-zA-Z]|[ivxIVX]+)[.)]').hasMatch(_wordMarker(e)) ? 'ordered' : 'bullet';
      level > 0 ? s['indent'] = level.clamp(1, 8) : s.remove('indent');
      return s;
    }
    if (tag == 'ul' || tag == 'ol') {
      final inside = s['list'] != null;
      s['list'] = tag == 'ol' ? 'ordered' : 'bullet';
      if (inside) s['indent'] = (((s['indent'] as int?) ?? 0) + 1).clamp(1, 8);
      return s;
    }
    if (s['list'] != null) return s;

    final margins = css['margin']?.split(RegExp(r'\s+'));
    final marginLeft =
        css['margin-left'] ??
        (margins == null
            ? null
            : margins[margins.length == 4
                  ? 3
                  : margins.length > 1
                  ? 1
                  : 0]);
    final left = _points(marginLeft, size) ?? 0;
    final first = _points(css['text-indent'], size) ?? 0;
    final hanging = first <= -9;
    if (hanging) {
      s['hanging'] = true;
    } else if (first >= 9) {
      s['first-line'] = true;
    }
    final steps = ((left + (hanging ? first : 0)) / 36).round().clamp(0, 8); // 36 points = half an inch
    if (steps > 0) s['indent'] = steps;
    return s;
  }

  String _wordMarker(Element e) {
    for (final span in e.querySelectorAll('span')) {
      if (_declarations(span.attributes['style'] ?? '')['mso-list']?.toLowerCase() == 'ignore') return span.text;
    }
    return '';
  }

  /// font:7.0pt "Times New Roman" -> the name.
  static String? _shorthandFont(String? font) =>
      font == null ? null : RegExp(r'(?:pt|px|em|%)\S*\s+(.+)$').firstMatch(font)?[1];

  static const _named = {
    'red': 'FF0000', 'yellow': 'FFFF00', 'lime': '00FF00', 'aqua': '00FFFF', 'cyan': '00FFFF', 'fuchsia': 'FF00FF', //
    'magenta': 'FF00FF', 'blue': '0000FF', 'navy': '000080', 'teal': '008080', 'green': '008000', 'purple': '800080',
    'maroon': '800000', 'olive': '808000', 'orange': 'FFA500',
  };

  /// "#C00000", "red", "rgb(192, 0, 0)" -> "#C00000". Black, white and grey are left out: they must follow
  /// the app's light or dark mode.
  static String? _color(String css) {
    final text = css.trim().toLowerCase().split(RegExp(r'\s+(?!\d)')).first;
    var hex = _named[text];
    if (RegExp(r'^#([0-9a-f]{6})').firstMatch(text) case final m?) hex = m[1];
    if (RegExp(r'^#([0-9a-f])([0-9a-f])([0-9a-f])$').firstMatch(text) case final m?) {
      hex = [for (var i = 1; i < 4; i++) m[i]! * 2].join();
    }
    if (RegExp(r'^rgba?\(\s*(\d+)[,\s]+(\d+)[,\s]+(\d+)').firstMatch(css.trim().toLowerCase()) case final m?) {
      hex = [for (var i = 1; i < 4; i++) int.parse(m[i]!).clamp(0, 255).toRadixString(16).padLeft(2, '0')].join();
    }
    if (hex == null) return null;
    final rgb = [for (var i = 0; i < 6; i += 2) int.parse(hex.substring(i, i + 2), radix: 16)]..sort();
    return rgb.last - rgb.first > 40 ? '#${hex.toUpperCase()}' : null;
  }

  /// "0.5in", "12.0pt", "16px", "1.27cm" -> points.
  static double? _points(String? text, double fontSize) {
    final m = RegExp(r'^(-?[\d.]+)\s*(pt|px|in|cm|mm|em|rem|%)?$').firstMatch((text ?? '').trim().toLowerCase());
    final n = double.tryParse(m?[1]?.replaceFirst(RegExp(r'^(-?)\.'), m[1]!.startsWith('-') ? '-0.' : '0.') ?? '');
    if (m == null || n == null) return null;
    return switch (m[2]) {
      'pt' => n,
      'px' => n * 0.75,
      'in' => n * 72,
      'cm' => n * 28.35,
      'mm' => n * 2.835,
      'em' => n * fontSize,
      'rem' => n * normalSize,
      '%' => n * fontSize / 100,
      _ => n == 0 ? 0 : null,
    };
  }
}

/// The nearest font the app has (the server does the same for .docx files); null = the app's own font.
String? fontNamed(String css) {
  final names = css.toLowerCase().split(',').map((n) => n.replaceAll(RegExp('["\']'), '').trim()).toList();
  const known = {
    'Georgia': 'georgia',
    'Cambria': 'cambria',
    'Courier New': 'courier|consolas|mono|console',
    'Calibri': 'calibri|aptos|candara|segoe|corbel|trebuchet|carlito',
    'Arial': 'arial|helvetica|verdana|tahoma|lucida sans|liberation sans',
    'Times New Roman': 'times|garamond|palatino|antiqua|century|baskerville|computer modern|liberation serif',
  };
  for (final name in names) {
    for (final f in known.entries) {
      if (RegExp(f.value).hasMatch(name)) return f.key;
    }
    if (name == 'serif') return 'Times New Roman';
  }
  return null;
}
