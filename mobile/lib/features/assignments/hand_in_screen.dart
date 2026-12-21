import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/assignment_models.dart';
import '../../data/assignment_repository.dart';
import '../admin/admin_common.dart';
import '../rich_text/rich_controller.dart';
import '../rich_text/rich_editor.dart';
import 'assignment_providers.dart';
import 'assignment_widgets.dart';

const _maxFiles = 5;
const _maxBytes = 10 * 1024 * 1024;

/// Students: write an answer and/or attach files (up to 5, 10 MB each), then hand in.
class HandInScreen extends ConsumerStatefulWidget {
  const HandInScreen({super.key, required this.assignmentId});
  final int assignmentId;

  @override
  ConsumerState<HandInScreen> createState() => _HandInScreenState();
}

class _HandInScreenState extends ConsumerState<HandInScreen> {
  RichController _text = RichController();
  List<FileInfo> _kept = []; // files already on the server
  final List<PickedFile> _new = [];
  bool _ready = false;
  bool _sending = false;

  @override
  void initState() {
    super.initState();
    _start();
  }

  Future<void> _start() async {
    final sub = await ref.read(mySubmissionProvider(widget.assignmentId).future).catchError((_) => null);
    if (!mounted) return;
    setState(() {
      _text.dispose();
      _text = RichController(text: sub?.answerText ?? '', pieces: sub?.answerFormat);
      _kept = [...?sub?.files];
      _ready = true;
    });
  }

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  Future<void> _attach() async {
    final picked = await ref.read(attachmentAccessProvider).pickFiles();
    if (!mounted || picked.isEmpty) return;
    final tooBig = picked.where((f) => f.bytes.length > _maxBytes).map((f) => f.name).toList();
    final ok = picked.where((f) => f.bytes.length <= _maxBytes).toList();
    final room = _maxFiles - _kept.length - _new.length;
    setState(() => _new.addAll(ok.take(room)));
    if (tooBig.isNotEmpty) {
      showMessage(context, '${tooBig.join(', ')}: bigger than 10 MB');
    } else if (ok.length > room) {
      showMessage(context, 'At most $_maxFiles files');
    }
  }

  Future<List<Map<String, dynamic>>?> _openWord() async {
    final picked = await ref.read(attachmentAccessProvider).pickFiles();
    if (!mounted || picked.isEmpty) return null;
    final file = picked.first;
    if (!file.name.toLowerCase().endsWith('.docx')) {
      showMessage(context, 'Choose a Word file (.docx)');
      return null;
    }
    if (file.bytes.length > _maxBytes) {
      showMessage(context, '${file.name}: bigger than 10 MB');
      return null;
    }
    return attempt(context, () => ref.read(assignmentRepositoryProvider).wordText(widget.assignmentId, file));
  }

  Future<void> _send(Assignment a) async {
    final text = _text.text;
    if (a.isDq && text.isEmpty) {
      showMessage(context, 'A DQ needs a written answer');
      return;
    }
    if (text.isEmpty && _kept.isEmpty && _new.isEmpty) {
      showMessage(context, 'Write an answer or attach a file');
      return;
    }
    final late = a.lateDaysNow;
    if (late > 0 &&
        !await confirm(
          context,
          title: 'Hand in late?',
          message:
              'This is $late day${late == 1 ? '' : 's'} late: '
              '${marksText(late * a.penaltyPerDay)}% of the marks you get will be cut. '
              'After handing in late you cannot change it.',
          yes: 'Hand in',
        )) {
      return;
    }
    if (!mounted) return;
    setState(() => _sending = true);
    final sub = await attempt(
      context,
      () => ref
          .read(assignmentRepositoryProvider)
          .handIn(a.id, text: text, format: _text.pieces, keepFileIds: [for (final f in _kept) f.id], files: _new),
    );
    if (!mounted) return;
    setState(() => _sending = false);
    if (sub == null) return;
    refreshAssignment(ref, a);
    showMessage(context, a.isDq ? 'Answer posted' : 'Handed in');
    context.pop();
  }

  @override
  Widget build(BuildContext context) {
    final value = ref.watch(assignmentProvider(widget.assignmentId));
    return Scaffold(
      appBar: AppBar(title: const Text('My answer')),
      body: AsyncView(
        value: value,
        onRetry: () => ref.invalidate(assignmentProvider(widget.assignmentId)),
        data: (a) => !_ready
            ? const Center(child: CircularProgressIndicator())
            : ListView(
                padding: const EdgeInsets.all(16),
                children: [
                  Text(a.title, style: Theme.of(context).textTheme.titleLarge),
                  for (final line in dateLines(a)) Text(line),
                  const SizedBox(height: 12),
                  AssignmentBody(a),
                  const SizedBox(height: 12),
                  RichEditor(
                    key: const Key('answer_text'),
                    controller: _text,
                    onOpenWord: _openWord,
                    label: a.isDq ? 'Your answer (classmates will see it)' : 'Your answer',
                  ),
                  const SizedBox(height: 12),
                  Row(
                    children: [
                      Expanded(child: Text('Files (${_kept.length + _new.length}/$_maxFiles, 10 MB each)')),
                      TextButton.icon(
                        key: const Key('attach'),
                        icon: const Icon(Icons.attach_file),
                        label: const Text('Attach'),
                        onPressed: _kept.length + _new.length >= _maxFiles ? null : _attach,
                      ),
                    ],
                  ),
                  for (final f in _kept)
                    ListTile(
                      key: Key('kept_${f.id}'),
                      contentPadding: EdgeInsets.zero,
                      leading: const Icon(Icons.cloud_done_outlined),
                      title: Text(f.name, overflow: TextOverflow.ellipsis),
                      subtitle: Text(f.sizeText),
                      trailing: IconButton(
                        tooltip: 'Remove',
                        icon: const Icon(Icons.close),
                        onPressed: () => setState(() => _kept.remove(f)),
                      ),
                    ),
                  for (final f in _new)
                    ListTile(
                      key: Key('new_${f.name}'),
                      contentPadding: EdgeInsets.zero,
                      leading: const Icon(Icons.insert_drive_file_outlined),
                      title: Text(f.name, overflow: TextOverflow.ellipsis),
                      subtitle: Text(FileInfo(0, f.name, '', f.bytes.length).sizeText),
                      trailing: IconButton(
                        tooltip: 'Remove',
                        icon: const Icon(Icons.close),
                        onPressed: () => setState(() => _new.remove(f)),
                      ),
                    ),
                  const SizedBox(height: 24),
                  FilledButton(
                    key: const Key('send_answer'),
                    onPressed: _sending ? null : () => _send(a),
                    child: _sending
                        ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2))
                        : Text(a.isDq ? 'Post answer' : 'Hand in'),
                  ),
                  if (a.dueAt != null)
                    Padding(
                      padding: const EdgeInsets.only(top: 8),
                      child: Text(
                        'You can change your answer until the due date, as long as it is not marked.',
                        style: Theme.of(context).textTheme.bodySmall,
                      ),
                    ),
                ],
              ),
      ),
    );
  }
}
