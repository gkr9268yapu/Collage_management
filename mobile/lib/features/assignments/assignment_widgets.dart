/// Small pieces shared by the assignment screens.
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/assignment_models.dart';
import '../admin/admin_common.dart';
import '../files/file_viewer_screen.dart';
import 'assignment_providers.dart';

/// Coloured label: Draft / Not submitted / Submitted / Late / Marked / Given back.
class StatusChip extends StatelessWidget {
  const StatusChip(this.text, this.color, {super.key});
  final String text;
  final Color color;

  factory StatusChip.of(Result r, {Key? key}) => r.returned
      ? StatusChip('Given back', Colors.orange.shade800, key: key)
      : StatusChip(r.status.label, switch (r.status) {
          WorkStatus.missing => Colors.grey.shade700,
          WorkStatus.submitted => Colors.blue.shade700,
          WorkStatus.late => Colors.orange.shade800,
          WorkStatus.graded => Colors.green.shade700,
        }, key: key);

  @override
  Widget build(BuildContext context) => Container(
    padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 3),
    decoration: BoxDecoration(color: color.withValues(alpha: 0.12), borderRadius: BorderRadius.circular(8)),
    child: Text(
      text,
      style: TextStyle(color: color, fontWeight: FontWeight.w600, fontSize: 12),
    ),
  );
}

/// "Due Fri 22 Jan 2027, 10:00 · closes Mon 25 Jan 2027, 10:00"
List<String> dateLines(Assignment a) => [
  a.dueAt == null ? 'No due date' : 'Due ${niceDateTime(a.dueAt!)}',
  if (a.endAt != null) 'Closes ${niceDateTime(a.endAt!)}',
];

/// The late rule in words, for students and teachers.
String lateRuleText(Assignment a) {
  final p = marksText(a.penaltyPerDay);
  return 'After the due date each late day cuts $p% of the marks given. '
      'After the closing date nobody can submit.';
}

/// Marks of one result: "76 / 100 (95 − 20% late)".
String resultText(Result r, double max) {
  if (!r.isMarked) return r.status.label;
  final finalMarks = marksText(r.finalMarks!);
  final base = '$finalMarks / ${marksText(max)}';
  if (r.penaltyPercent > 0) return '$base  (${marksText(r.marks!)} − ${marksText(r.penaltyPercent)}% late)';
  if (r.penaltyWaived && r.lateDays > 0) return '$base  (late penalty removed)';
  return base;
}

/// The assignment's text: description and numbered questions.
class AssignmentBody extends StatelessWidget {
  const AssignmentBody(this.a, {super.key});
  final Assignment a;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        if ((a.description ?? '').isNotEmpty) ...[
          SelectableText(a.description!, key: const Key('as_description')),
          const SizedBox(height: 12),
        ],
        for (var i = 0; i < a.questions.length; i++)
          Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                SizedBox(width: 28, child: Text('${i + 1}.', style: text.titleSmall)),
                Expanded(child: SelectableText(a.questions[i], key: Key('as_question_$i'))),
              ],
            ),
          ),
      ],
    );
  }
}

/// A list of files: tap one to open it inside the app; the button saves it to the phone.
class FileList extends ConsumerWidget {
  const FileList(this.files, {super.key});
  final List<FileInfo> files;

  Future<void> _download(BuildContext context, WidgetRef ref, FileInfo f) async {
    final bytes = await attempt(context, () => ref.read(assignmentRepositoryProvider).download(f.id));
    if (bytes == null) return;
    final saved = await ref.read(attachmentAccessProvider).save(f.name, bytes, f.mimeType);
    if (saved && context.mounted) showMessage(context, 'Saved ${f.name}');
  }

  static IconData _iconFor(FileInfo f) => switch (kindOf(f.mimeType)) {
    FileKind.pdf => Icons.picture_as_pdf_outlined,
    FileKind.image => Icons.image_outlined,
    FileKind.text => Icons.description_outlined,
    FileKind.other => Icons.attach_file,
  };

  @override
  Widget build(BuildContext context, WidgetRef ref) => Column(
    children: [
      for (final f in files)
        ListTile(
          key: Key('file_${f.id}'),
          dense: true,
          contentPadding: EdgeInsets.zero,
          leading: Icon(_iconFor(f)),
          title: Text(f.name, overflow: TextOverflow.ellipsis),
          subtitle: Text(kindOf(f.mimeType) == FileKind.other ? f.sizeText : '${f.sizeText} · tap to open'),
          onTap: () => openFile(context, f),
          trailing: IconButton(
            key: Key('download_${f.id}'),
            tooltip: 'Save to phone',
            icon: const Icon(Icons.download),
            onPressed: () => _download(context, ref, f),
          ),
        ),
    ],
  );
}

/// A titled box used on the detail screens.
class Section extends StatelessWidget {
  const Section({super.key, required this.title, required this.child, this.trailing});
  final String title;
  final Widget child;
  final Widget? trailing;

  @override
  Widget build(BuildContext context) => listCard(
    context,
    Padding(
      padding: const EdgeInsets.all(16),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Row(
            children: [
              Expanded(child: Text(title, style: Theme.of(context).textTheme.titleMedium)),
              ?trailing,
            ],
          ),
          const SizedBox(height: 8),
          child,
        ],
      ),
    ),
  );
}
