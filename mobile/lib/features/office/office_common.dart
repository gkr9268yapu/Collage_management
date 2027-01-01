/// Shared by the office pages (People and access, Change history).
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/api_client.dart';
import '../../data/office_models.dart';
import '../../data/office_repository.dart';
import '../admin/admin_common.dart';
import '../announcements/notices_screens.dart' show noticesChatProvider;
import '../assignments/assignment_providers.dart';
import '../attendance/attendance_providers.dart' show historyProvider, summaryProvider, visibleSessionsProvider;
import '../auth/auth_controller.dart';
import '../course/resources_screens.dart' show classResourcesProvider;
import '../grades/grade_providers.dart' show gradebookProvider, studentGradesProvider, subjectPartsProvider;
import '../home/home_providers.dart';
import '../timetable/timetable_providers.dart' show forgetTimetable;

final officeRepositoryProvider = Provider<OfficeRepository>((ref) => OfficeRepository(ref.read(apiClientProvider)));
final accessProvider = FutureProvider.autoDispose<AccessPage>((ref) => ref.read(officeRepositoryProvider).access());
final changeProvider = FutureProvider.autoDispose.family<ChangeDetail, int>(
  (ref, id) => ref.read(officeRepositoryProvider).change(id),
);

/// A revert can touch anything: forget all the lists the app remembers, and ask again who I am.
void forgetLists(WidgetRef ref) {
  ref.invalidate(programsProvider);
  ref.invalidate(subjectsProvider);
  ref.invalidate(sectionsProvider);
  ref.invalidate(sessionsProvider);
  ref.invalidate(visibleSessionsProvider);
  ref.invalidate(personProvider);
  ref.invalidate(assignmentRulesProvider);
  ref.invalidate(accessProvider);
  ref.invalidate(homeCardProvider);
  ref.invalidate(historyProvider);
  ref.invalidate(summaryProvider);
  ref.invalidate(gradebookProvider);
  ref.invalidate(studentGradesProvider);
  ref.invalidate(subjectPartsProvider);
  ref.invalidate(classAssignmentsProvider);
  ref.invalidate(assignmentProvider);
  ref.invalidate(rosterProvider);
  ref.invalidate(submissionProvider);
  ref.invalidate(discussionProvider);
  ref.invalidate(classResourcesProvider);
  ref.invalidate(noticesChatProvider);
  invalidateClasses(ref);
  forgetTimetable(ref);
  ref.read(authControllerProvider.notifier).syncProfile();
}

/// A box with a coloured background: something to read before going on.
class NoteBox extends StatelessWidget {
  const NoteBox(this.lines, {super.key, this.warning = false});
  final List<String> lines;
  final bool warning;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final ink = warning ? scheme.onErrorContainer : scheme.onSecondaryContainer;
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(
        color: warning ? scheme.errorContainer : scheme.secondaryContainer,
        borderRadius: BorderRadius.circular(12),
      ),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [for (final x in lines) Text(lines.length > 1 ? '• $x' : x, style: TextStyle(color: ink))],
      ),
    );
  }
}

/// The server's reasons come without a full stop.
String sentence(String text) => text.endsWith('.') ? text : '$text.';

/// One text box of [askForm]. [min] 0 = it may stay empty. The key 'password' hides what is typed, 'email' and 'code...' get their keyboard.
typedef FormBox = ({String key, String label, String? value, String? hint, int min, int max, int lines});

/// A window with some text boxes. It stays open with the server's message when saving fails, so nothing typed
/// is lost. true = saved.
Future<bool> askForm(
  BuildContext context, {
  required String title,
  required String yes,
  required List<FormBox> boxes,
  required Future<void> Function(Map<String, String> typed) onSave,
  String? intro,
  Widget? before,
}) async =>
    await showDialog<bool>(
      context: context,
      barrierDismissible: false,
      builder: (_) => _FormDialog(title: title, yes: yes, boxes: boxes, onSave: onSave, intro: intro, before: before),
    ) ??
    false;

class _FormDialog extends StatefulWidget {
  const _FormDialog({
    required this.title,
    required this.yes,
    required this.boxes,
    required this.onSave,
    this.intro,
    this.before,
  });

  final String title;
  final String yes;
  final List<FormBox> boxes;
  final Future<void> Function(Map<String, String> typed) onSave;
  final String? intro;
  final Widget? before;

  @override
  State<_FormDialog> createState() => _FormDialogState();
}

class _FormDialogState extends State<_FormDialog> {
  final _form = GlobalKey<FormState>();
  late final _texts = {for (final b in widget.boxes) b.key: TextEditingController(text: b.value)};
  bool _busy = false;
  String? _problem;

  @override
  void dispose() {
    for (final t in _texts.values) {
      t.dispose();
    }
    super.dispose();
  }

  Future<void> _save() async {
    if (_busy || !_form.currentState!.validate()) return;
    setState(() {
      _busy = true;
      _problem = null;
    });
    try {
      await widget.onSave({for (final MapEntry(:key, :value) in _texts.entries) key: value.text.trim()});
      if (mounted) Navigator.pop(context, true);
    } catch (e) {
      if (mounted) {
        setState(() {
          _busy = false;
          _problem = e is ApiException ? e.message : errorText(e);
        });
      }
    }
  }

  static bool _plain(FormBox b) =>
      b.key == 'password' || b.key == 'email' || b.key == 'account_number' || b.key.startsWith('code');

  @override
  Widget build(BuildContext context) => AlertDialog(
    key: const Key('form_dialog'),
    title: Text(widget.title),
    scrollable: true,
    content: Form(
      key: _form,
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (widget.intro != null) ...[Text(widget.intro!), const SizedBox(height: 12)],
          if (widget.before != null) ...[widget.before!, const SizedBox(height: 12)],
          for (final b in widget.boxes)
            Padding(
              padding: const EdgeInsets.only(top: 8, bottom: 4),
              child: TextFormField(
                key: Key('box_${b.key}'),
                controller: _texts[b.key],
                autofocus: b == widget.boxes.first,
                minLines: b.lines,
                maxLines: b.lines == 1 ? 1 : b.lines + 3,
                maxLength: b.max,
                obscureText: b.key == 'password',
                autocorrect: !_plain(b),
                enableSuggestions: !_plain(b),
                keyboardType: b.key == 'email'
                    ? TextInputType.emailAddress
                    : (b.lines > 1 ? TextInputType.multiline : TextInputType.text),
                textCapitalization: _plain(b)
                    ? TextCapitalization.none
                    : (b.lines == 1 ? TextCapitalization.words : TextCapitalization.sentences),
                decoration: InputDecoration(labelText: b.label, helperText: b.hint, helperMaxLines: 3, counterText: ''),
                validator: (v) => switch ((v ?? '').trim().length) {
                  0 when b.min > 0 => 'Please fill this in',
                  final n when n < b.min => 'At least ${b.min} letters',
                  _ => null,
                },
              ),
            ),
          if (_problem != null)
            Padding(
              key: const Key('form_problem'),
              padding: const EdgeInsets.only(top: 8),
              child: NoteBox([sentence(_problem!)], warning: true),
            ),
        ],
      ),
    ),
    actions: [
      TextButton(onPressed: _busy ? null : () => Navigator.pop(context, false), child: const Text('Cancel')),
      FilledButton(
        key: const Key('form_save'),
        onPressed: _busy ? null : _save,
        child: _busy
            ? const SizedBox.square(dimension: 18, child: CircularProgressIndicator(strokeWidth: 2))
            : Text(widget.yes),
      ),
    ],
  );
}
