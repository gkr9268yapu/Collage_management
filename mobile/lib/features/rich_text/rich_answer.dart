import 'package:flutter/gestures.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_quill/flutter_quill.dart' show scriptSpan;
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../profile/profile_screen.dart' show openLinkProvider;
import 'rich_fonts.dart';
import 'rich_model.dart';

/// How a piece of text looks (also used by the editor, so writing and reading look the same).
TextStyle textStyleOf(Map<String, dynamic> style, TextStyle base, {required Color linkColor, required bool dark}) =>
    base.copyWith(
      fontWeight: style['bold'] == true ? FontWeight.w700 : null,
      fontStyle: style['italic'] == true ? FontStyle.italic : null,
      fontFamily: style['font'] as String?,
      fontSize: style['size'] is num ? pixels(style['size'] as num) : null,
      color: style['link'] != null ? linkColor : wordColors(style, dark: dark).$1,
      backgroundColor: wordColors(style, dark: dark).$2,
      decoration: TextDecoration.combine([
        if (style['underline'] == true || style['link'] != null) TextDecoration.underline,
        if (style['strike'] == true) TextDecoration.lineThrough,
      ]),
    );

/// (text, background) of a coloured text. Word's colours are made for white paper: dark ones get lighter
/// in dark mode, and highlighted text stays readable.
(Color?, Color?) wordColors(Map<String, dynamic> style, {required bool dark}) {
  Color? read(Object? hex) => hex is String && RegExp(r'^#[0-9A-Fa-f]{6}$').hasMatch(hex)
      ? Color(0xFF000000 | int.parse(hex.substring(1), radix: 16))
      : null;
  var text = read(style['color']);
  final back = read(style['background']);
  if (back != null) {
    text ??= back.computeLuminance() > 0.35 ? Colors.black : Colors.white;
  } else if (text != null && dark) {
    final hsl = HSLColor.fromColor(text);
    if (hsl.lightness < 0.75) text = hsl.withLightness(0.75).toColor();
  }
  return (text, back);
}

const headerSizes = {1: 20.0, 2: 16.0, 3: 14.0}; // points

/// A student's answer: formatted when it has formatting, plain text otherwise (all older answers).
class AnswerText extends StatelessWidget {
  const AnswerText({super.key, required this.text, this.pieces});
  final String text;
  final Pieces? pieces;

  @override
  Widget build(BuildContext context) => pieces == null ? SelectableText(text) : RichAnswer(pieces!);
}

class RichAnswer extends ConsumerStatefulWidget {
  const RichAnswer(this.pieces, {super.key});
  final Pieces pieces;

  @override
  ConsumerState<RichAnswer> createState() => _RichAnswerState();
}

class _RichAnswerState extends ConsumerState<RichAnswer> {
  final _recognizers = <GestureRecognizer>[];
  final _lines = _JoinSelection('\n');

  @override
  void initState() {
    super.initState();
    _loadFonts();
  }

  @override
  void didUpdateWidget(RichAnswer old) {
    super.didUpdateWidget(old);
    _loadFonts();
  }

  void _loadFonts() => loadFonts([for (final p in widget.pieces) (p['attributes'] as Map?)?['font'] as String?]);

  void _forget() {
    for (final r in _recognizers) {
      r.dispose();
    }
    _recognizers.clear();
  }

  @override
  void dispose() {
    _forget();
    _lines.dispose();
    super.dispose();
  }

  Future<void> _open(String link) async {
    final uri = Uri.tryParse(link);
    if (uri != null) await ref.read(openLinkProvider)(uri);
  }

  @override
  Widget build(BuildContext context) {
    _forget();
    final theme = Theme.of(context);
    final base = theme.textTheme.bodyLarge!.copyWith(fontSize: pixels(normalSize), letterSpacing: 0);
    return SelectionArea(
      child: SelectionContainer(
        delegate: _lines,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [for (final p in paragraphsOf(widget.pieces)) _paragraph(p, base, theme)],
        ),
      ),
    );
  }

  List<TextSpan> _run(Run r, TextStyle line, ThemeData theme) {
    final look = textStyleOf(
      r.style,
      line,
      linkColor: theme.colorScheme.primary,
      dark: theme.brightness == Brightness.dark,
    );
    if (r.style['script'] case final String script) {
      return scriptSpan(r.text, look, raised: script == 'super').children!.cast<TextSpan>();
    }
    return [
      TextSpan(
        text: r.text,
        style: look,
        recognizer: r.style['link'] is String ? _tap(r.style['link'] as String) : null,
      ),
    ];
  }

  Widget _paragraph(Paragraph p, TextStyle base, ThemeData theme) {
    final header = headerSizes[p.style['header']];
    final style = base.copyWith(
      height: singleLine * (p.lineHeight ?? 1),
      fontSize: header == null ? null : pixels(header),
      fontWeight: header == null ? null : FontWeight.w700,
    );
    final span = TextSpan(
      style: style,
      children: [
        for (final r in p.runs) ..._run(r, style, theme),
        if (p.runs.isEmpty) const TextSpan(text: '\u200b'), // an empty line keeps its height
      ],
    );
    final align = switch (p.style['align']) {
      'center' => TextAlign.center,
      'right' => TextAlign.right,
      'justify' => TextAlign.justify,
      _ => TextAlign.start,
    };

    Widget child = p.hanging || p.firstLine
        ? _Indented(span, align, hanging: p.hanging)
        : Text.rich(span, textAlign: align);
    if (p.bullet || p.number != null) {
      child = Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          SizedBox(
            width: indentStep,
            child: Padding(
              padding: const EdgeInsets.only(right: 8),
              child: Text(
                p.bullet ? const ['•', '◦', '▪'][p.indent % 3] : listNumber(p.number!, p.indent),
                textAlign: TextAlign.right,
                softWrap: false,
                overflow: TextOverflow.visible,
                style: style,
              ),
            ),
          ),
          Expanded(child: child),
        ],
      );
    }
    return Padding(
      padding: EdgeInsets.only(
        left: p.indent * indentStep,
        top: header == null ? 0 : 6,
        bottom: p.lineHeight != null ? 0 : 4,
      ),
      child: child,
    );
  }

  GestureRecognizer _tap(String link) {
    final r = TapGestureRecognizer()..onTap = () => _open(link);
    _recognizers.add(r);
    return r;
  }
}

/// A paragraph with a first-line indent, or a hanging one (references: all lines but the first move in).
/// Flutter can't draw that in one go, so the first line is measured and drawn on its own.
class _Indented extends StatefulWidget {
  const _Indented(this.span, this.align, {required this.hanging});
  final TextSpan span;
  final TextAlign align;
  final bool hanging;

  @override
  State<_Indented> createState() => _IndentedState();
}

class _IndentedState extends State<_Indented> {
  final _parts = _JoinSelection('');

  @override
  void initState() {
    super.initState();
    PaintingBinding.instance.systemFonts.addListener(_measureAgain); // the font arrived: lines break elsewhere
  }

  void _measureAgain() => setState(() {});

  @override
  void dispose() {
    PaintingBinding.instance.systemFonts.removeListener(_measureAgain);
    _parts.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => LayoutBuilder(
    // a new key makes it measure again after _measureAgain
    key: UniqueKey(),
    builder: (context, box) {
      final first = widget.hanging ? 0.0 : indentStep, rest = widget.hanging ? indentStep : 0.0;
      final painter = TextPainter(
        text: widget.span,
        textDirection: TextDirection.ltr,
        textScaler: MediaQuery.textScalerOf(context),
      )..layout(maxWidth: (box.maxWidth - first).clamp(1, double.infinity));
      final split = painter.getLineBoundary(const TextPosition(offset: 0)).end;
      painter.dispose();
      final (top, bottom) = splitSpan(widget.span, split);
      final firstLine = Padding(
        padding: EdgeInsets.only(left: first),
        child: Text.rich(top, softWrap: false, overflow: TextOverflow.visible, textAlign: widget.align),
      );
      if (bottom.toPlainText().isEmpty) return firstLine;
      return SelectionContainer(
        delegate: _parts,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            firstLine,
            Padding(
              padding: EdgeInsets.only(left: rest),
              child: Text.rich(bottom, textAlign: widget.align),
            ),
          ],
        ),
      );
    },
  );
}

/// Cuts a paragraph in two after [at] letters, keeping each part's style.
(TextSpan, TextSpan) splitSpan(TextSpan span, int at) {
  final first = <InlineSpan>[], rest = <InlineSpan>[];
  var seen = 0;
  for (final child in span.children!.cast<TextSpan>()) {
    final text = child.text!;
    final cut = (at - seen).clamp(0, text.length);
    TextSpan part(String t) => TextSpan(text: t, style: child.style, recognizer: child.recognizer);
    if (cut > 0) first.add(part(text.substring(0, cut)));
    if (cut < text.length) rest.add(part(text.substring(cut)));
    seen += text.length;
  }
  return (TextSpan(style: span.style, children: first), TextSpan(style: span.style, children: rest));
}

/// Copying several paragraphs keeps the line breaks between them (Flutter would glue them together).
class _JoinSelection extends StaticSelectionContainerDelegate {
  _JoinSelection(this.between);
  final String between;

  @override
  SelectedContent? getSelectedContent() {
    final parts = [
      for (final s in selectables)
        if (s.getSelectedContent() case final c?) c.plainText,
    ];
    return parts.isEmpty ? null : SelectedContent(plainText: parts.join(between));
  }
}
