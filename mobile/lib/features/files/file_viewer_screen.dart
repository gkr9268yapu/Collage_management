import 'dart:convert';
import 'dart:typed_data';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:pdfx/pdfx.dart';

import '../../data/assignment_models.dart' show FileInfo;
import '../admin/admin_common.dart';
import '../assignments/assignment_providers.dart' show assignmentRepositoryProvider, attachmentAccessProvider;

/// What the viewer can show inside the app. Word, Excel, PowerPoint and ZIP files cannot be drawn by the
/// app: for those it offers "Save to phone" (then open them with Word, Google Docs...).
enum FileKind { pdf, image, text, other }

FileKind kindOf(String mimeType) => switch (mimeType) {
  'application/pdf' => FileKind.pdf,
  'image/jpeg' || 'image/png' || 'image/heic' => FileKind.image,
  'text/plain' => FileKind.text,
  _ => FileKind.other,
};

/// Opens [f] in the viewer. The details go in the address, so a web page reload still works.
Future<void> openFile(BuildContext context, FileInfo f) => context.push<void>(
  Uri(
    path: '/file/${f.id}',
    queryParameters: {'name': f.name, 'type': f.mimeType, 'size': '${f.sizeBytes}'},
  ).toString(),
);

/// The file's bytes. The server decides who may download it (admin, the class's teacher, the student
/// who sent it, the class for teachers' files), so a "not allowed" answer shows as an error here.
final fileBytesProvider = FutureProvider.autoDispose.family<Uint8List, int>(
  (ref, id) async => Uint8List.fromList(await ref.read(assignmentRepositoryProvider).download(id)),
  retry: (_, _) => null,
);

/// Draws a PDF. Tests replace it (the real one needs the PDF engine of a phone or browser).
final pdfViewProvider = Provider<Widget Function(Uint8List bytes, String name)>(
  (ref) =>
      (bytes, name) => _PdfPages(bytes),
);

/// All the pages, one under the other; pinch to zoom (pages are drawn again sharp at the new size).
/// Android uses the phone's own PDF reader, the web app PDF.js.
class _PdfPages extends StatefulWidget {
  const _PdfPages(this.bytes);
  final Uint8List bytes;

  @override
  State<_PdfPages> createState() => _PdfPagesState();
}

class _PdfPagesState extends State<_PdfPages> {
  late final _controller = PdfControllerPinch(document: PdfDocument.openData(widget.bytes));
  int _page = 1;
  int _pages = 0;

  @override
  void dispose() {
    _controller.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Stack(
    children: [
      ColoredBox(
        color: const Color(0xFF616161),
        child: PdfViewPinch(
          controller: _controller,
          maxScale: 6,
          onDocumentLoaded: (doc) => setState(() => _pages = doc.pagesCount),
          onPageChanged: (page) => setState(() => _page = page),
          builders: PdfViewPinchBuilders<DefaultBuilderOptions>(
            options: const DefaultBuilderOptions(),
            errorBuilder: (_, _) => const Center(
              child: Text("This PDF can't be opened.", style: TextStyle(color: Colors.white)),
            ),
          ),
        ),
      ),
      if (_pages > 1)
        Positioned(
          right: 12,
          bottom: 12,
          child: DecoratedBox(
            decoration: BoxDecoration(color: Colors.black54, borderRadius: BorderRadius.circular(12)),
            child: Padding(
              padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 4),
              child: Text('$_page / $_pages', style: const TextStyle(color: Colors.white)),
            ),
          ),
        ),
    ],
  );
}

class FileViewerScreen extends ConsumerWidget {
  const FileViewerScreen({super.key, required this.file});
  final FileInfo file;

  Future<void> _save(BuildContext context, WidgetRef ref) async {
    final bytes = await attempt(context, () => ref.read(fileBytesProvider(file.id).future));
    if (bytes == null) return;
    final saved = await ref.read(attachmentAccessProvider).save(file.name, bytes, file.mimeType);
    if (saved && context.mounted) showMessage(context, 'Saved ${file.name}');
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final kind = kindOf(file.mimeType);
    return Scaffold(
      appBar: AppBar(
        title: Text(file.name, maxLines: 1, overflow: TextOverflow.ellipsis),
        actions: [
          IconButton(
            key: const Key('viewer_save'),
            tooltip: 'Save to phone',
            icon: const Icon(Icons.download_rounded),
            onPressed: () => _save(context, ref),
          ),
        ],
      ),
      body: kind == FileKind.other
          ? _CannotShow(file, onSave: () => _save(context, ref))
          : AsyncView(
              value: ref.watch(fileBytesProvider(file.id)),
              onRetry: () => ref.invalidate(fileBytesProvider(file.id)),
              data: (bytes) => switch (kind) {
                FileKind.pdf => KeyedSubtree(
                  key: const Key('viewer_pdf'),
                  child: ref.read(pdfViewProvider)(bytes, file.name),
                ),
                FileKind.image => InteractiveViewer(
                  key: const Key('viewer_image'),
                  maxScale: 6,
                  child: Center(
                    child: Image.memory(
                      bytes,
                      errorBuilder: (_, _, _) => _CannotShow(file, onSave: () => _save(context, ref)),
                    ),
                  ),
                ),
                FileKind.text => SingleChildScrollView(
                  padding: const EdgeInsets.all(16),
                  child: SelectableText(utf8.decode(bytes, allowMalformed: true), key: const Key('viewer_text')),
                ),
                FileKind.other => const SizedBox(),
              },
            ),
    );
  }
}

class _CannotShow extends StatelessWidget {
  const _CannotShow(this.file, {required this.onSave});
  final FileInfo file;
  final VoidCallback onSave;

  @override
  Widget build(BuildContext context) => Center(
    key: const Key('viewer_cannot_show'),
    child: Padding(
      padding: const EdgeInsets.all(24),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(Icons.insert_drive_file_outlined, size: 64, color: Theme.of(context).colorScheme.outline),
          const SizedBox(height: 12),
          Text(file.name, textAlign: TextAlign.center, style: Theme.of(context).textTheme.titleMedium),
          Text(file.sizeText),
          const SizedBox(height: 12),
          const Text(
            "This kind of file can't be shown inside the app.\nSave it, then open it with another app (Word, Excel, Google Docs...).",
            textAlign: TextAlign.center,
          ),
          const SizedBox(height: 16),
          FilledButton.icon(
            key: const Key('viewer_save_button'),
            icon: const Icon(Icons.download_rounded),
            label: const Text('Save to phone'),
            onPressed: onSave,
          ),
        ],
      ),
    ),
  );
}
