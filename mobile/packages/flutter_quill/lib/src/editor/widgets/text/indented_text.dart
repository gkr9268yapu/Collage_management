// Added for MIT College App (not part of the original flutter_quill): paragraphs whose first line and
// other lines start at different places, like Word's "first line" and "hanging" indents.
// Flutter can't lay out such a paragraph, so it is cut after its first line and drawn as two texts.
import 'dart:ui' as ui;

import 'package:flutter/gestures.dart' show HitTestTarget;
import 'package:flutter/rendering.dart';
import 'package:flutter/widgets.dart';

import '../box.dart';

/// Half an inch on screen (96 pixels to the inch).
const double kParagraphIndent = 48;

class IndentedText extends LeafRenderObjectWidget {
  const IndentedText({
    required this.text,
    required this.first,
    required this.rest,
    required this.textAlign,
    required this.textDirection,
    required this.textScaler,
    required this.strutStyle,
    super.key,
  });

  final InlineSpan text;

  /// How far the first line is moved in, and how far all other lines are.
  final double first, rest;
  final TextAlign textAlign;
  final TextDirection textDirection;
  final TextScaler textScaler;
  final StrutStyle strutStyle;

  @override
  RenderIndentedText createRenderObject(BuildContext context) => RenderIndentedText()..update(this);

  @override
  void updateRenderObject(BuildContext context, RenderIndentedText renderObject) => renderObject.update(this);
}

/// Cuts a text in two after [at] letters; every piece keeps its style and its tap action.
(TextSpan, TextSpan) cutSpan(InlineSpan span, int at) {
  var seen = 0;
  (TextSpan, TextSpan) cut(TextSpan s) {
    final text = s.text ?? '';
    final here = (at - seen).clamp(0, text.length);
    seen += text.length;
    final first = <InlineSpan>[], rest = <InlineSpan>[];
    for (final child in s.children ?? const <InlineSpan>[]) {
      final (a, b) = cut(child as TextSpan);
      first.add(a);
      rest.add(b);
    }
    TextSpan part(String t, List<InlineSpan> children) =>
        TextSpan(text: t, style: s.style, recognizer: s.recognizer, children: children);
    return (part(text.substring(0, here), first), part(text.substring(here), rest));
  }

  return cut(span as TextSpan);
}

class RenderIndentedText extends RenderBox with RelayoutWhenSystemFontsChangeMixin implements RenderContentProxyBox {
  final _whole = TextPainter(), _top = TextPainter(), _bottom = TextPainter();
  late IndentedText _w;
  bool _set = false;
  int _split = 0; // letters in the first line
  bool _two = false;

  void update(IndentedText w) {
    final same =
        _set &&
        w.first == _w.first &&
        w.rest == _w.rest &&
        w.textAlign == _w.textAlign &&
        w.textDirection == _w.textDirection &&
        w.textScaler == _w.textScaler &&
        w.strutStyle == _w.strutStyle &&
        w.text == _w.text;
    _w = w;
    if (same) return;
    _set = true;
    for (final p in [_whole, _top, _bottom]) {
      p
        ..textAlign = w.textAlign
        ..textDirection = w.textDirection
        ..textScaler = w.textScaler
        ..strutStyle = w.strutStyle;
    }
    _whole.text = w.text;
    markNeedsLayout();
    markNeedsSemanticsUpdate();
  }

  @override
  void systemFontsDidChange() {
    super.systemFontsDidChange();
    for (final p in [_whole, _top, _bottom]) {
      p.markNeedsLayout();
    }
  }

  double _wide(BoxConstraints c, double indent) =>
      c.hasBoundedWidth ? (c.maxWidth - indent).clamp(1, double.infinity) : double.infinity;

  Size _layout(BoxConstraints c) {
    final firstWidth = _wide(c, _w.first), restWidth = _wide(c, _w.rest);
    _whole.layout(maxWidth: firstWidth);
    final length = _w.text.toPlainText(includeSemanticsLabels: false).length;
    _split = _whole.getLineBoundary(const TextPosition(offset: 0)).end;
    _two = _split > 0 && _split < length;
    if (!_two) _split = length;
    final (first, rest) = cutSpan(_w.text, _split);
    _top
      ..text = first
      ..layout(minWidth: firstWidth.isFinite ? firstWidth : 0, maxWidth: firstWidth);
    var height = _top.height;
    if (_two) {
      _bottom
        ..text = rest
        ..layout(minWidth: restWidth.isFinite ? restWidth : 0, maxWidth: restWidth);
      height += _bottom.height;
    }
    return c.constrain(Size(c.hasBoundedWidth ? c.maxWidth : _top.width + _w.first, height));
  }

  @override
  void performLayout() => size = _layout(constraints);

  @override
  Size computeDryLayout(BoxConstraints constraints) => _layout(constraints);

  @override
  double computeMinIntrinsicHeight(double width) => _layout(BoxConstraints(maxWidth: width)).height;

  @override
  double computeMaxIntrinsicHeight(double width) => _layout(BoxConstraints(maxWidth: width)).height;

  @override
  double computeDistanceToActualBaseline(TextBaseline baseline) => _top.computeDistanceToActualBaseline(baseline);

  Offset get _topAt => Offset(_w.first, 0);
  Offset get _bottomAt => Offset(_w.rest, _top.height);

  @override
  void paint(PaintingContext context, Offset offset) {
    _top.paint(context.canvas, offset + _topAt);
    if (_two) _bottom.paint(context.canvas, offset + _bottomAt);
  }

  // ---------- where letters are ----------
  bool _inTop(TextPosition p) =>
      !_two || p.offset < _split || (p.offset == _split && p.affinity == TextAffinity.upstream);

  TextPosition _below(TextPosition p) => TextPosition(offset: p.offset - _split, affinity: p.affinity);

  @override
  double get preferredLineHeight => _whole.preferredLineHeight;

  @override
  Offset getOffsetForCaret(TextPosition position, Rect caretPrototype) => _inTop(position)
      ? _top.getOffsetForCaret(position, caretPrototype) + _topAt
      : _bottom.getOffsetForCaret(_below(position), caretPrototype) + _bottomAt;

  @override
  double? getFullHeightForCaret(TextPosition position) => _inTop(position)
      ? _top.getFullHeightForCaret(position, Rect.zero)
      : _bottom.getFullHeightForCaret(_below(position), Rect.zero);

  @override
  TextPosition getPositionForOffset(Offset offset) {
    if (!_two || offset.dy < _top.height) {
      final p = _top.getPositionForOffset(offset - _topAt);
      return _two && p.offset >= _split ? TextPosition(offset: _split, affinity: TextAffinity.upstream) : p;
    }
    final p = _bottom.getPositionForOffset(offset - _bottomAt);
    return TextPosition(offset: p.offset + _split, affinity: p.affinity);
  }

  @override
  TextRange getWordBoundary(TextPosition position) => _whole.getWordBoundary(position);

  @override
  List<TextBox> getBoxesForSelection(TextSelection selection) {
    List<TextBox> boxes(TextPainter p, int from, int to, Offset at) => [
      for (final b in p.getBoxesForSelection(
        TextSelection(baseOffset: from, extentOffset: to),
        boxHeightStyle: ui.BoxHeightStyle.max,
      ))
        TextBox.fromLTRBD(b.left + at.dx, b.top + at.dy, b.right + at.dx, b.bottom + at.dy, b.direction),
    ];
    final start = selection.start, end = selection.end;
    return [
      if (start < _split || !_two) ...boxes(_top, start, end < _split ? end : _split, _topAt),
      if (_two && end > _split) ...boxes(_bottom, start > _split ? start - _split : 0, end - _split, _bottomAt),
    ];
  }

  // ---------- taps on links ----------
  @override
  bool hitTestSelf(Offset position) => true;

  @override
  bool hitTestChildren(BoxHitTestResult result, {required Offset position}) {
    final span = _whole.text!.getSpanForPosition(getPositionForOffset(position));
    if (span is! HitTestTarget) return false;
    result.add(HitTestEntry(span! as HitTestTarget));
    return true;
  }

  @override
  void describeSemanticsConfiguration(SemanticsConfiguration config) {
    super.describeSemanticsConfiguration(config);
    config
      ..isSemanticBoundary = true
      ..label = _w.text.toPlainText()
      ..textDirection = _w.textDirection;
  }

  @override
  void dispose() {
    _whole.dispose();
    _top.dispose();
    _bottom.dispose();
    super.dispose();
  }
}
