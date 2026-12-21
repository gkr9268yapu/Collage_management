/// A formatted answer is a list of pieces, as the server keeps it (backend/app/services/rich_text.py):
/// {"insert": "text", "attributes": {"bold": true}}. A paragraph's settings (list, alignment, spacing...)
/// sit on the line break that ends it.
typedef Pieces = List<Map<String, dynamic>>;

/// Text sizes are in points, like Word. 12 is the normal size and is not saved.
const normalSize = 12.0;
const textSizes = [9.0, 10.0, 11.0, 12.0, 14.0, 16.0, 18.0, 20.0, 24.0, 28.0, 36.0];

/// On screen a point is 4/3 of a pixel, as in Word at 100%.
double pixels(num points) => points * 4 / 3;

/// Half an inch: one step of "indent", and how far a hanging paragraph's other lines move in.
const indentStep = 32.0;

/// Name shown to the user -> name saved ('' = the app's normal font).
const fonts = {'Normal': '', 'Serif (Times)': 'Serif', 'Typewriter': 'Mono'};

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
