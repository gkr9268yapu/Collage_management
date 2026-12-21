/// A formatted answer is a list of pieces, as the server keeps it (backend/app/services/rich_text.py):
/// {"insert": "text", "attributes": {"bold": true}}. A paragraph's settings (list, alignment, spacing...)
/// sit on the line break that ends it.
typedef Pieces = List<Map<String, dynamic>>;

/// Text sizes are in points, like Word. 12 is the normal size and is not saved.
const normalSize = 12.0;
const textSizes = [8.0, 9.0, 10.0, 10.5, 11.0, 12.0, 14.0, 16.0, 18.0, 20.0, 22.0, 24.0, 26.0, 28.0, 36.0, 48.0, 72.0];

/// On screen a point is 4/3 of a pixel, as in Word at 100%.
double pixels(num points) => points * 4 / 3;

/// Half an inch: one step of "indent", the first line of a paragraph, and the other lines of a hanging one.
/// (kParagraphIndent in packages/flutter_quill must be the same.)
const indentStep = 48.0;

/// Single line spacing, as a part of the text size (Word's Times New Roman: 1.15).
const singleLine = 1.17;

/// The names Word uses; '' = the app's own font. The files are in rich_fonts.dart.
const fonts = ['Times New Roman', 'Arial', 'Calibri', 'Cambria', 'Georgia', 'Courier New', ''];

class Run {
  const Run(this.text, this.style);
  final String text;
  final Map<String, dynamic> style;
}

class Paragraph {
  const Paragraph(this.runs, this.style, {this.number});
  final List<Run> runs;
  final Map<String, dynamic> style;
  final int? number; // numbered lists: 1, 2, 3...

  int get indent => (style['indent'] as num?)?.toInt() ?? 0;
  bool get bullet => style['list'] == 'bullet';
  bool get hanging => style['hanging'] == true && style['list'] == null;
  bool get firstLine => style['first-line'] == true && style['list'] == null && !hanging;
  String get text => runs.map((r) => r.text).join();
  double? get lineHeight => (style['line-height'] as num?)?.toDouble();
}

List<Paragraph> paragraphsOf(Pieces pieces) {
  final out = <Paragraph>[];
  var runs = <Run>[];
  final counts = <int, int>{}; // indent level -> last number

  void end(Map<String, dynamic> style) {
    final level = (style['indent'] as num?)?.toInt() ?? 0;
    int? number;
    if (style['list'] == null) {
      counts.clear();
    } else {
      counts.removeWhere((l, _) => l > level);
      if (style['list'] == 'ordered') {
        number = counts.update(level, (n) => n + 1, ifAbsent: () => 1);
      } else {
        counts.remove(level);
      }
    }
    out.add(Paragraph(runs, style, number: number));
    runs = [];
  }

  for (final piece in pieces) {
    final text = piece['insert'];
    if (text is! String) continue;
    final style = (piece['attributes'] as Map?)?.cast<String, dynamic>() ?? const <String, dynamic>{};
    final lines = text.split('\n');
    for (var i = 0; i < lines.length; i++) {
      if (i > 0) end(style);
      if (lines[i].isNotEmpty) runs.add(Run(lines[i], style));
    }
  }
  if (runs.isNotEmpty) end(const {});
  return out;
}

/// 1 -> 1. / a. / i. by level, like Word.
String listNumber(int n, int level) => switch (level % 3) {
  0 => '$n.',
  1 => '${_letters(n)}.',
  _ => '${_roman(n)}.',
};

String _letters(int n) {
  var s = '';
  for (var x = n; x > 0; x = (x - 1) ~/ 26) {
    s = String.fromCharCode(97 + (x - 1) % 26) + s;
  }
  return s;
}

String _roman(int n) {
  const parts = {100: 'c', 90: 'xc', 50: 'l', 40: 'xl', 10: 'x', 9: 'ix', 5: 'v', 4: 'iv', 1: 'i'};
  var s = '';
  var x = n;
  parts.forEach((value, letters) {
    while (x >= value) {
      s += letters;
      x -= value;
    }
  });
  return s;
}

// ---------- APA 7 ----------
/// How each kind of paragraph looks in an APA 7 paper (all Times New Roman 12, double spaced).
enum Apa {
  body('Paragraph (first line indent)', {'first-line': true}),
  title('Title or heading 1 (centred, bold)', {'align': 'center'}, {'bold': true}),
  heading2('Heading 2 (left, bold)', {}, {'bold': true}),
  heading3('Heading 3 (left, bold italic)', {}, {'bold': true, 'italic': true}),
  quote('Long quote (40+ words, moved in)', {'indent': 1}),
  reference('Reference (hanging indent)', {'hanging': true});

  const Apa(this.label, this._line, [this.text = const {}]);
  final String label;
  final Map<String, dynamic> _line;
  final Map<String, dynamic> text;
  Map<String, dynamic> get line => {..._line, 'line-height': 2.0};
}

const apaFont = {'font': 'Times New Roman'};
final _referencesTitle = RegExp(
  r'^\s*(references?|reference list|bibliography|works cited)\s*:?\s*$',
  caseSensitive: false,
);

/// The whole answer in APA 7: font, size and double spacing everywhere, first-line indents for paragraphs,
/// hanging indents after the "References" title and where there was one, no empty lines. The words stay the same.
Pieces apaPieces(Pieces pieces) {
  final out = <Map<String, dynamic>>[];
  var inReferences = false, first = true;
  for (final p in paragraphsOf(pieces)) {
    if (p.text.trim().isEmpty) continue;
    final short = p.text.length < 120;
    final allBold = p.runs.every((r) => r.style['bold'] == true || r.text.trim().isEmpty);
    // a short line in big letters is a heading too (Word's own headings are not always bold)
    final big = p.runs.every((r) => (r.style['size'] as num? ?? normalSize) >= 13 || r.text.trim().isEmpty);
    final header = p.style['header'] as int?;
    final Apa kind;
    if (_referencesTitle.hasMatch(p.text)) {
      inReferences = true;
      kind = Apa.title;
    } else if (inReferences || (p.hanging && p.style['list'] == null)) {
      kind = Apa.reference;
    } else if (header == 1 || (short && p.style['align'] == 'center' && (allBold || first))) {
      kind = Apa.title;
    } else if (header == 3 || (short && allBold && p.runs.every((r) => r.style['italic'] == true))) {
      kind = Apa.heading3;
    } else if (header == 2 || (short && (allBold || (big && p.style['list'] == null)))) {
      kind = Apa.heading2;
    } else if (p.style['list'] == null && p.indent > 0 && !p.hanging) {
      kind = Apa.quote;
    } else {
      kind = Apa.body;
    }
    first = false;
    for (final r in p.runs) {
      out.add({
        'insert': r.text,
        'attributes': {
          for (final k in ['bold', 'italic', 'underline', 'strike', 'link', 'script'])
            if (r.style[k] != null) k: r.style[k],
          ...kind.text,
          ...apaFont,
        },
      });
    }
    final list = p.style['list'];
    out.add({
      'insert': '\n',
      'attributes': list != null && !inReferences
          ? {'list': list, 'indent': ?p.style['indent'], 'line-height': 2.0}
          : kind.line,
    });
  }
  return out;
}
