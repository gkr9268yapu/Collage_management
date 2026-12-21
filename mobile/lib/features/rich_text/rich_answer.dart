import 'package:flutter/gestures.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../profile/profile_screen.dart' show openLinkProvider;
import 'rich_model.dart';

/// How a piece of text looks (also used by the editor, so writing and reading look the same).
TextStyle textStyleOf(Map<String, dynamic> style, TextStyle base, {required Color linkColor}) => base.copyWith(
  fontWeight: style['bold'] == true ? FontWeight.w700 : null,
  fontStyle: style['italic'] == true ? FontStyle.italic : null,
  fontFamily: style['font'] as String?,
  fontSize: style['size'] is num ? pixels(style['size'] as num) : null,
  color: style['link'] != null ? linkColor : null,
  decoration: TextDecoration.combine([
    if (style['underline'] == true || style['link'] != null) TextDecoration.underline,
    if (style['strike'] == true) TextDecoration.lineThrough,
  ]),
);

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

  Widget _paragraph(Paragraph p, TextStyle base, ThemeData theme) {
    final header = headerSizes[p.style['header']];
    final style = base.copyWith(
      height: 1.35 * (p.lineHeight ?? 1),
      fontSize: header == null ? null : pixels(header),
      fontWeight: header == null ? null : FontWeight.w700,
    );
    final span = TextSpan(
      style: style,
      children: [
        for (final r in p.runs)
          TextSpan(
            text: r.text,
            style: textStyleOf(r.style, style, linkColor: theme.colorScheme.primary),
            recognizer: r.style['link'] is String ? _tap(r.style['link'] as String) : null,
          ),
        if (p.runs.isEmpty) const TextSpan(text: '\u200b'), // an empty line keeps its height
      ],
    );
    final align = switch (p.style['align']) {
      'center' => TextAlign.center,
      'right' => TextAlign.right,
      'justify' => TextAlign.justify,
      _ => TextAlign.start,
    };

    Widget child = p.hanging ? _Hanging(span) : Text.rich(span, textAlign: align);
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
        bottom: header == null ? 2 : 4,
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

/// A hanging paragraph (references): the first line starts at the edge, the others half an inch in.
/// Flutter can't draw that in one go, so the first line is measured and drawn on its own.
class _Hanging extends StatefulWidget {
  const _Hanging(this.span);
  final TextSpan span;

  @override
  State<_Hanging> createState() => _HangingState();
}

class _HangingState extends State<_Hanging> {
  final _parts = _JoinSelection('');

  @override
  void dispose() {
    _parts.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => LayoutBuilder(
    builder: (context, box) {
      final painter = TextPainter(
        text: widget.span,
        textDirection: TextDirection.ltr,
        textScaler: MediaQuery.textScalerOf(context),
      )..layout(maxWidth: box.maxWidth);
      final split = painter.getLineBoundary(const TextPosition(offset: 0)).end;
      painter.dispose();
      final (first, rest) = splitSpan(widget.span, split);
      if (rest.toPlainText().isEmpty) return Text.rich(widget.span);
      return SelectionContainer(
        delegate: _parts,
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text.rich(first, softWrap: false, overflow: TextOverflow.visible),
            Padding(
              padding: const EdgeInsets.only(left: indentStep),
              child: Text.rich(rest),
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
