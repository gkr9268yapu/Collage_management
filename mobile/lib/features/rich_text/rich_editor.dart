import 'package:flutter/foundation.dart' show mapEquals;
// ignore: deprecated_member_use, only its Theme, for the editor package
import 'package:flutter/material.dart' as flutter show ColorScheme, TextSelectionThemeData, Theme, ThemeData;
import 'package:flutter_quill/flutter_quill.dart';
import 'package:material_ui/material_ui.dart';

import 'paste_listener.dart';
import 'rich_answer.dart';
import 'rich_controller.dart';
import 'rich_fonts.dart';
import 'rich_model.dart';

const _smallest = 160.0, _tallest = 1200.0;

/// The answer box: a toolbar like Word's, text that keeps its format when pasted, a bar at the bottom
/// to pull the box taller, and full screen.
class RichEditor extends StatefulWidget {
  const RichEditor({super.key, required this.controller, required this.label, this.onOpenWord});
  final RichController controller;
  final String label;

  /// Lets the user pick a .docx and gives back its text; null = the user stopped or it failed.
  final Future<Pieces?> Function()? onOpenWord;

  @override
  State<RichEditor> createState() => _RichEditorState();
}

class _RichEditorState extends State<RichEditor> with AutomaticKeepAliveClientMixin {
  double _height = 280;
  bool _preview = false;
  bool _full = false;

  @override
  bool get wantKeepAlive => true; // the page may scroll: keep the size

  Future<void> _fullScreen() async {
    FocusScope.of(context).unfocus();
    setState(() => _full = true); // this box sleeps, or both would work on every letter
    await Navigator.of(context, rootNavigator: true).push(
      MaterialPageRoute<void>(
        fullscreenDialog: true,
        builder: (_) => _FullScreen(controller: widget.controller, label: widget.label, onOpenWord: widget.onOpenWord),
      ),
    );
    if (mounted) setState(() => _full = false);
  }

  @override
  Widget build(BuildContext context) {
    super.build(context);
    final scheme = Theme.of(context).colorScheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text(widget.label, style: Theme.of(context).textTheme.labelLarge),
        const SizedBox(height: 6),
        Container(
          clipBehavior: Clip.antiAlias,
          decoration: BoxDecoration(
            border: Border.all(color: scheme.outline),
            borderRadius: BorderRadius.circular(12),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              _TopRow(
                controller: widget.controller,
                onOpenWord: widget.onOpenWord,
                preview: _preview || _full,
                onPreview: () => setState(() => _preview = !_preview),
                end: IconButton(
                  key: const Key('rich_full_screen'),
                  tooltip: 'Full screen',
                  icon: const Icon(Icons.open_in_full, size: 20),
                  onPressed: _fullScreen,
                ),
              ),
              SizedBox(
                key: const Key('rich_box'),
                height: _height,
                child: _full
                    ? null
                    : _preview
                    ? _Preview(widget.controller)
                    : _TextArea(widget.controller),
              ),
              MouseRegion(
                cursor: SystemMouseCursors.resizeUpDown,
                child: GestureDetector(
                  key: const Key('rich_resize'),
                  behavior: HitTestBehavior.opaque,
                  onVerticalDragUpdate: (d) =>
                      setState(() => _height = (_height + d.delta.dy).clamp(_smallest, _tallest)),
                  child: Semantics(
                    label: 'Pull to make the box bigger or smaller',
                    child: Container(
                      height: 24,
                      color: scheme.surfaceContainerHigh,
                      alignment: Alignment.center,
                      child: Icon(Icons.drag_handle, size: 20, color: scheme.onSurfaceVariant),
                    ),
                  ),
                ),
              ),
            ],
          ),
        ),
      ],
    );
  }
}

class _FullScreen extends StatefulWidget {
  const _FullScreen({required this.controller, required this.label, this.onOpenWord});
  final Future<Pieces?> Function()? onOpenWord;
  final RichController controller;
  final String label;

  @override
  State<_FullScreen> createState() => _FullScreenState();
}

class _FullScreenState extends State<_FullScreen> {
  bool _preview = false;

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: Text(widget.label),
      automaticallyImplyLeading: false,
      actions: [
        TextButton(key: const Key('rich_done'), onPressed: () => Navigator.pop(context), child: const Text('Done')),
      ],
    ),
    body: SafeArea(
      child: Column(
        children: [
          _TopRow(
            controller: widget.controller,
            onOpenWord: widget.onOpenWord,
            preview: _preview,
            onPreview: () => setState(() => _preview = !_preview),
          ),
          Expanded(
            key: const Key('rich_full_box'),
            child: _preview ? _Preview(widget.controller) : _TextArea(widget.controller),
          ),
        ],
      ),
    ),
  );
}

class _TopRow extends StatelessWidget {
  const _TopRow({required this.controller, required this.preview, required this.onPreview, this.onOpenWord, this.end});
  final Future<Pieces?> Function()? onOpenWord;
  final RichController controller;
  final bool preview;
  final VoidCallback onPreview;
  final Widget? end;

  @override
  Widget build(BuildContext context) => Material(
    color: Theme.of(context).colorScheme.surfaceContainerHigh,
    child: Row(
      children: [
        Expanded(
          child: preview
              ? const Padding(padding: EdgeInsets.symmetric(horizontal: 12), child: Text('How others will see it'))
              : RichToolbar(controller, onOpenWord: onOpenWord),
        ),
        IconButton(
          key: const Key('rich_preview'),
          tooltip: preview ? 'Keep writing' : 'See how it will look',
          icon: Icon(preview ? Icons.edit_outlined : Icons.visibility_outlined, size: 20),
          onPressed: onPreview,
        ),
        ?end,
      ],
    ),
  );
}

class _Preview extends StatelessWidget {
  const _Preview(this.controller);
  final RichController controller;

  @override
  Widget build(BuildContext context) => SingleChildScrollView(
    padding: const EdgeInsets.all(12),
    child: SizedBox(
      width: double.infinity,
      child: AnswerText(text: controller.text, pieces: controller.pieces),
    ),
  );
}

/// One row that swipes sideways on a phone.
class RichToolbar extends StatefulWidget {
  const RichToolbar(this.controller, {super.key, this.onOpenWord});
  final Future<Pieces?> Function()? onOpenWord;
  final RichController controller;

  @override
  State<RichToolbar> createState() => _RichToolbarState();
}

class _RichToolbarState extends State<RichToolbar> {
  RichController get controller => widget.controller;
  Future<Pieces?> Function()? get onOpenWord => widget.onOpenWord;
  late Map<String, dynamic> _style = controller.style;

  @override
  void initState() {
    super.initState();
    controller.quill.addListener(_changed);
  }

  @override
  void didUpdateWidget(RichToolbar old) {
    super.didUpdateWidget(old);
    if (old.controller == controller) return;
    old.controller.quill.removeListener(_changed);
    controller.quill.addListener(_changed);
    _style = controller.style;
  }

  @override
  void dispose() {
    controller.quill.removeListener(_changed);
    super.dispose();
  }

  /// Runs for every letter; the many buttons are drawn again only when the format is another one.
  void _changed() {
    final now = controller.style;
    if (!mapEquals(now, _style)) setState(() => _style = now);
  }

  @override
  Widget build(BuildContext context) => Builder(
    builder: (context) {
      final c = controller;
      final style = _style;
      final size = (style['size'] as num?)?.toDouble() ?? normalSize;
      final font = style['font'] as String? ?? '';
      final spacing = (style['line-height'] as num?)?.toDouble() ?? 1.0;
      final align = style['align'] as String? ?? 'left';

      Widget button(String key, IconData icon, String tip, VoidCallback onTap, {bool on = false}) => IconButton(
        key: Key('rich_$key'),
        tooltip: tip,
        isSelected: on,
        style: on ? IconButton.styleFrom(backgroundColor: Theme.of(context).colorScheme.secondaryContainer) : null,
        visualDensity: VisualDensity.compact,
        icon: Icon(icon, size: 20),
        onPressed: onTap,
      );
      Widget choice(String key, String value, IconData icon, String tip) =>
          button(value, icon, tip, () => c.paragraph(key, style[key] == value ? null : value), on: style[key] == value);
      const gap = SizedBox(height: 24, child: VerticalDivider(width: 12));

      return SingleChildScrollView(
        key: const Key('rich_toolbar'),
        scrollDirection: Axis.horizontal,
        padding: const EdgeInsets.symmetric(horizontal: 4),
        child: Row(
          children: [
            if (onOpenWord != null)
              TextButton.icon(
                key: const Key('rich_word'),
                icon: const Icon(Icons.file_open_outlined, size: 18),
                label: const Text('Word file'),
                onPressed: () => _openWord(context),
              ),
            _ApaMenu(c),
            gap,
            _Choice<String>(
              name: 'font',
              tip: 'Font',
              shown: font.isEmpty ? 'App font' : font,
              value: font,
              choices: {for (final f in fonts) f: f.isEmpty ? 'App font' : f},
              onOpened: () => loadFonts(fonts, onlyRegular: true), // each name is shown in its own letters
              onChosen: (v) {
                loadFonts([v]);
                c.format('font', v.isEmpty ? null : v);
              },
            ),
            _Choice<double>(
              name: 'size',
              tip: 'Text size',
              shown: _short(size),
              value: size,
              choices: {for (final s in textSizes) s: _short(s)},
              onChosen: (v) => c.format('size', v == normalSize ? null : (v == v.toInt() ? v.toInt() : v)),
            ),
            gap,
            button('bold', Icons.format_bold, 'Bold', () => c.toggle('bold'), on: style['bold'] != null),
            button('italic', Icons.format_italic, 'Italic', () => c.toggle('italic'), on: style['italic'] != null),
            button(
              'underline',
              Icons.format_underlined,
              'Underline',
              () => c.toggle('underline'),
              on: style['underline'] != null,
            ),
            gap,
            choice('list', 'bullet', Icons.format_list_bulleted, 'Bullet points'),
            choice('list', 'ordered', Icons.format_list_numbered, 'Numbered list'),
            button('indent_less', Icons.format_indent_decrease, 'Less indent', () => c.indent(-1)),
            button('indent_more', Icons.format_indent_increase, 'More indent', () => c.indent(1)),
            button(
              'first_line',
              Icons.keyboard_tab,
              'First line indent (for paragraphs)',
              () => c.paragraph('first-line', style['first-line'] == null ? true : null),
              on: style['first-line'] != null,
            ),
            button(
              'hanging',
              Icons.segment,
              'Hanging indent (for references)',
              () => c.paragraph('hanging', style['hanging'] == null ? true : null),
              on: style['hanging'] != null,
            ),
            _Choice<double>(
              name: 'spacing',
              tip: 'Line spacing',
              icon: Icons.format_line_spacing,
              shown: _short(spacing),
              value: spacing,
              choices: {1.0: 'Single', 1.15: '1.15', 1.5: '1.5 lines', 2.0: 'Double', 2.5: '2.5', 3.0: 'Triple'},
              onChosen: (v) => c.paragraph('line-height', v == 1 ? null : v),
            ),
            gap,
            button(
              'left',
              Icons.format_align_left,
              'Align left',
              () => c.paragraph('align', null),
              on: align == 'left',
            ),
            choice('align', 'center', Icons.format_align_center, 'Centre'),
            choice('align', 'right', Icons.format_align_right, 'Align right'),
            gap,
            button('link', Icons.link, 'Link', () => _link(context), on: style['link'] != null),
            button('clear', Icons.format_clear, 'Remove formatting', c.clear),
            button('undo', Icons.undo, 'Undo', c.quill.undo),
            button('redo', Icons.redo, 'Redo', c.quill.redo),
          ],
        ),
      );
    },
  );

  Future<void> _openWord(BuildContext context) async {
    final pieces = await onOpenWord!();
    if (pieces == null || !context.mounted) return;
    if (controller.text.isNotEmpty) {
      final replace = await showDialog<bool>(
        context: context,
        builder: (context) => AlertDialog(
          title: const Text('There is already text in the box'),
          content: const Text('Replace it with the Word file, or add the file where the cursor is?'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Add')),
            FilledButton(onPressed: () => Navigator.pop(context, true), child: const Text('Replace')),
          ],
        ),
      );
      if (replace == null) return;
      if (replace) controller.selectAll();
    }
    controller.insert(pieces);
  }

  Future<void> _link(BuildContext context) async {
    final now = controller.style['link'] as String?;
    final address = await showDialog<String>(context: context, builder: (_) => _LinkDialog(now));
    if (address == null) return;
    if (address.isEmpty) {
      controller.format('link', null);
    } else {
      controller.link(address);
    }
  }
}

String _short(double n) => n == n.roundToDouble() ? n.toInt().toString() : n.toString();

class _LinkDialog extends StatefulWidget {
  const _LinkDialog(this.now);
  final String? now;

  @override
  State<_LinkDialog> createState() => _LinkDialogState();
}

class _LinkDialogState extends State<_LinkDialog> {
  late final _address = TextEditingController(text: widget.now);
  String? _error;

  @override
  void dispose() {
    _address.dispose();
    super.dispose();
  }

  void _ok() {
    var text = _address.text.trim();
    if (text.isNotEmpty && !text.contains(':')) text = 'https://$text';
    final uri = Uri.tryParse(text);
    final good =
        uri != null &&
        (uri.isScheme('mailto') || ((uri.isScheme('http') || uri.isScheme('https')) && uri.host.contains('.')));
    if (!good) {
      setState(() => _error = 'Type a web address, like https://example.com');
      return;
    }
    Navigator.pop(context, text);
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Link'),
    content: TextField(
      key: const Key('link_address'),
      controller: _address,
      autofocus: true,
      keyboardType: TextInputType.url,
      decoration: InputDecoration(labelText: 'Web address', errorText: _error),
      onSubmitted: (_) => _ok(),
    ),
    actions: [
      if (widget.now != null) TextButton(onPressed: () => Navigator.pop(context, ''), child: const Text('Remove link')),
      TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
      FilledButton(key: const Key('link_ok'), onPressed: _ok, child: const Text('OK')),
    ],
  );
}

class _ApaMenu extends StatelessWidget {
  const _ApaMenu(this.controller);
  final RichController controller;

  @override
  Widget build(BuildContext context) => PopupMenuButton<Apa?>(
    key: const Key('rich_apa'),
    tooltip: 'APA 7 format',
    itemBuilder: (_) => [
      PopupMenuItem(
        key: const Key('apa_all'),
        onTap: controller.apaAll,
        child: const ListTile(
          contentPadding: EdgeInsets.zero,
          leading: Icon(Icons.auto_fix_high),
          title: Text('Make the whole answer APA 7'),
        ),
      ),
      const PopupMenuDivider(),
      for (final kind in Apa.values)
        PopupMenuItem(key: Key('apa_${kind.name}'), onTap: () => controller.apa(kind), child: Text(kind.label)),
    ],
    child: const Padding(
      padding: EdgeInsets.symmetric(horizontal: 8, vertical: 12),
      child: Row(
        children: [
          Text('APA 7', style: TextStyle(fontWeight: FontWeight.w700)),
          Icon(Icons.arrow_drop_down, size: 18),
        ],
      ),
    ),
  );
}

class _Choice<T> extends StatelessWidget {
  const _Choice({
    required this.name,
    required this.tip,
    required this.shown,
    required this.value,
    required this.choices,
    required this.onChosen,
    this.icon,
    this.onOpened,
  });
  final VoidCallback? onOpened;
  final String name;
  final String tip;
  final String shown;
  final T value;
  final Map<T, String> choices;
  final ValueChanged<T> onChosen;
  final IconData? icon;

  @override
  Widget build(BuildContext context) => PopupMenuButton<T>(
    key: Key('rich_$name'),
    tooltip: tip,
    initialValue: value,
    onSelected: onChosen,
    onOpened: onOpened,
    itemBuilder: (_) => [
      for (final c in choices.entries)
        PopupMenuItem(
          value: c.key,
          child: Text(c.value, style: name == 'font' && c.key != '' ? TextStyle(fontFamily: c.key as String) : null),
        ),
    ],
    child: Padding(
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 12),
      child: Row(
        children: [if (icon != null) Icon(icon, size: 20), Text(shown), const Icon(Icons.arrow_drop_down, size: 18)],
      ),
    ),
  );
}

class _TextArea extends StatefulWidget {
  const _TextArea(this.controller);
  final RichController controller;

  @override
  State<_TextArea> createState() => _TextAreaState();
}

class _TextAreaState extends State<_TextArea> {
  final _focus = FocusNode();
  final _scroll = ScrollController();
  late final void Function() _stopListening;

  @override
  void initState() {
    super.initState();
    _stopListening = listenForPaste((html) => _focus.hasFocus && widget.controller.pasteHtml(html));
  }

  @override
  void dispose() {
    _stopListening();
    _focus.dispose();
    _scroll.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final scheme = theme.colorScheme;
    // the editor package reads Flutter's own theme, not material_ui's
    return flutter.Theme(
      data: flutter.ThemeData(
        colorScheme: flutter.ColorScheme.fromSeed(seedColor: scheme.primary, brightness: theme.brightness),
      ),
      child: QuillEditor(
        controller: widget.controller.quill,
        focusNode: _focus,
        scrollController: _scroll,
        config: QuillEditorConfig(
          padding: const EdgeInsets.all(12),
          expands: true,
          placeholder: 'Write here, or paste from Word',
          textSelectionThemeData: flutter.TextSelectionThemeData(
            cursorColor: scheme.primary,
            selectionColor: scheme.primary.withValues(alpha: 0.3),
            selectionHandleColor: scheme.primary,
          ),
          customStyles: _styles(theme),
          // ignore: experimental_member_use, the package is our own copy
          customLeadingBlockBuilder: (line, config) => _marker(line, config, theme),
          customStyleBuilder: (a) => switch (a.key) {
            'size' when a.value is num => TextStyle(fontSize: pixels(a.value as num)),
            'line-height' when a.value is num => TextStyle(height: singleLine * (a.value as num)),
            'color' || 'background' => _colored(a, theme.brightness == Brightness.dark),
            _ => const TextStyle(),
          },
        ),
      ),
    );
  }

  static TextStyle _colored(Attribute a, bool dark) {
    final (text, back) = wordColors({a.key: a.value}, dark: dark);
    return TextStyle(color: text, backgroundColor: back);
  }

  /// The bullet or number, as high as the line's text (also with double spacing).
  Widget? _marker(Node line, LeadingConfig config, ThemeData theme) {
    final kind = config.attribute.value;
    if (kind != 'bullet' && kind != 'ordered') return null;
    final spacing = (config.attrs['line-height']?.value as num?) ?? 1;
    final level = (config.attrs['indent']?.value as num?)?.toInt() ?? 0;
    // as big and in the same font as the first word
    final first = line.toDelta().first.attributes ?? const <String, dynamic>{};
    return Container(
      width: indentStep,
      alignment: AlignmentDirectional.topEnd,
      padding: const EdgeInsetsDirectional.only(end: 8),
      child: Text(
        kind == 'bullet' ? const ['•', '◦', '▪'][level % 3] : '${config.getIndexNumberByIndent}.',
        softWrap: false,
        overflow: TextOverflow.visible,
        style: theme.textTheme.bodyLarge!.copyWith(
          fontSize: pixels(first['size'] is num ? first['size'] as num : normalSize),
          fontFamily: first['font'] as String?,
          height: singleLine * spacing,
          letterSpacing: 0,
        ),
      ),
    );
  }

  DefaultStyles _styles(ThemeData theme) {
    final scheme = theme.colorScheme;
    final base = theme.textTheme.bodyLarge!.copyWith(
      fontSize: pixels(normalSize),
      height: singleLine,
      letterSpacing: 0,
      color: scheme.onSurface,
      decoration: TextDecoration.none,
    );
    const none = HorizontalSpacing(0, 0);
    DefaultTextBlockStyle block(TextStyle s, [VerticalSpacing v = const VerticalSpacing(0, 4)]) =>
        DefaultTextBlockStyle(s, none, v, VerticalSpacing.zero, null);
    DefaultTextBlockStyle header(int n) => block(
      base.copyWith(fontSize: pixels(headerSizes[n]!), fontWeight: FontWeight.w700),
      const VerticalSpacing(6, 2),
    );
    return DefaultStyles(
      paragraph: block(base),
      h1: header(1),
      h2: header(2),
      h3: header(3),
      align: block(base),
      indent: block(base),
      leading: block(base),
      placeHolder: block(base.copyWith(color: scheme.onSurfaceVariant)),
      link: TextStyle(color: scheme.primary, decoration: TextDecoration.underline),
      lists: DefaultListBlockStyle(
        base,
        none,
        VerticalSpacing.zero,
        VerticalSpacing.zero,
        null,
        null,
        indentWidthBuilder: (block, _, _, _) {
          final attrs = block.style.attributes;
          final indent = (attrs['indent']?.value as num?)?.toDouble() ?? 0;
          final inside = attrs.containsKey('list') ? 1 : 0;
          return HorizontalSpacing((indent + inside) * indentStep, 0);
        },
      ),
    );
  }
}
