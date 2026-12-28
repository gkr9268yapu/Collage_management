import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/attendance_models.dart' show niceDate;
import '../../data/grade_models.dart' show num2;
import '../../data/history_models.dart';
import '../../data/models.dart' show studyText;
import '../admin/admin_common.dart';
import 'grade_providers.dart';

/// All sessions of one student, with credits and GPA. [studentId] null = my own (students).
class HistoryScreen extends ConsumerWidget {
  const HistoryScreen({super.key, this.studentId});
  final int? studentId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final provider = historyProvider(studentId);
    return Scaffold(
      appBar: AppBar(title: const Text('Academic history')),
      body: RefreshIndicator(
        onRefresh: () => ref.refresh(provider.future),
        child: AsyncView(
          value: ref.watch(provider),
          onRetry: () => ref.invalidate(provider),
          data: (h) => Align(
            alignment: Alignment.topCenter,
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 760),
              child: ListView(
                key: const Key('history'),
                physics: const AlwaysScrollableScrollPhysics(),
                padding: const EdgeInsets.all(16),
                children: [
                  _Summary(h, showName: studentId != null),
                  HistoryPdfButton(h, studentId: studentId),
                  const SizedBox(height: 16),
                  if (h.sessions.isEmpty) const EmptyNote('No sessions yet.'),
                  for (final s in h.sessions) _SessionCard(s),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// Saves the academic history as a PDF. [studentId] null = my own (students).
class HistoryPdfButton extends ConsumerStatefulWidget {
  const HistoryPdfButton(this.h, {super.key, this.studentId});
  final AcademicHistory h;
  final int? studentId;

  @override
  ConsumerState<HistoryPdfButton> createState() => _HistoryPdfButtonState();
}

class _HistoryPdfButtonState extends ConsumerState<HistoryPdfButton> {
  bool _downloading = false;

  Future<void> _download() async {
    setState(() => _downloading = true);
    final bytes = await attempt(context, () => ref.read(gradeRepositoryProvider).historyPdf(widget.studentId));
    if (!mounted) return;
    setState(() => _downloading = false);
    if (bytes == null) return;
    final number = widget.h.student.studentNo.replaceAll(RegExp(r'[^A-Za-z0-9_-]+'), '_');
    final name = 'academic_history_$number.pdf';
    final saved = await ref.read(fileAccessProvider).saveBytes(name, bytes, 'application/pdf');
    if (saved && mounted) showMessage(context, 'Saved $name');
  }

  @override
  Widget build(BuildContext context) => FilledButton.icon(
    key: const Key('history_pdf'),
    icon: _downloading
        ? const SizedBox.square(dimension: 18, child: CircularProgressIndicator(strokeWidth: 2))
        : const Icon(Icons.download),
    label: const Text('Download PDF'),
    onPressed: _downloading ? null : _download,
  );
}

class _Summary extends StatelessWidget {
  const _Summary(this.h, {required this.showName});
  final AcademicHistory h;
  final bool showName;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final quiet = theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant);
    Widget figure(String label, String value, String key) => Expanded(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: quiet),
          const SizedBox(height: 2),
          FittedBox(
            fit: BoxFit.scaleDown,
            alignment: Alignment.centerLeft,
            child: Text(
              value,
              key: Key(key),
              style: theme.textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w700),
            ),
          ),
        ],
      ),
    );
    final total = h.totalCredits;
    return listCard(
      context,
      Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (showName) ...[
              Text('${h.student.fullName} · ${h.student.studentNo}', style: theme.textTheme.titleMedium),
              const SizedBox(height: 12),
            ],
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                figure('Overall average', gpaText(h.gpa, h.letter), 'history_gpa'),
                const SizedBox(width: 16),
                figure(
                  'Credits earned',
                  total == null ? num2(h.credits) : '${num2(h.credits)} / ${num2(total)}',
                  'history_credits',
                ),
              ],
            ),
            if (total != null) ...[
              const SizedBox(height: 12),
              ClipRRect(
                borderRadius: BorderRadius.circular(4),
                child: LinearProgressIndicator(value: (h.credits / total).clamp(0, 1).toDouble(), minHeight: 8),
              ),
            ],
            const Divider(height: 28),
            Row(
              children: [
                Expanded(
                  child: Text(h.program, style: const TextStyle(fontWeight: FontWeight.w600)),
                ),
                h.status == 'studying'
                    ? Tag(h.active ? 'Enrolled' : 'Not active', color: h.active ? Colors.green.shade700 : null)
                    : Tag(studyText(h.status)),
              ],
            ),
            if (h.started != null) Text('Started ${niceDate(h.started!)}', style: quiet),
            if (h.statusOn != null) Text('${studyText(h.status)} on ${niceDate(h.statusOn!)}', style: quiet),
            if (h.creditsMissing) ...[
              const SizedBox(height: 8),
              Text(
                'Courses without credits are not in the average. The admin can add the credits.',
                key: const Key('history_credits_missing'),
                style: quiet,
              ),
            ],
          ],
        ),
      ),
    );
  }
}

class _SessionCard extends StatelessWidget {
  const _SessionCard(this.s);
  final HistorySession s;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return listCard(
      context,
      Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 14, 16, 6),
            child: Text(s.name, style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
          ),
          for (final c in s.courses) _CourseRow(c),
          Container(
            color: theme.colorScheme.surfaceContainerHighest.withValues(alpha: 0.5),
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 10),
            child: DefaultTextStyle.merge(
              style: const TextStyle(fontWeight: FontWeight.w700),
              child: Row(
                children: [
                  Expanded(child: Text('Total · ${num2(s.credits)} credits earned')),
                  const SizedBox(width: 8),
                  Text(gpaText(s.gpa, s.letter)),
                ],
              ),
            ),
          ),
        ],
      ),
    );
  }
}

class _CourseRow extends StatelessWidget {
  const _CourseRow(this.c);
  final HistoryCourse c;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final (label, color) = switch (c.status) {
      'completed' => ('Completed', theme.colorScheme.onSurfaceVariant),
      'waiting' => ('Waiting for grade', Colors.orange.shade800),
      'dropped_out' || 'not_finished' || 'study_break' => (c.left!, theme.colorScheme.onSurfaceVariant),
      _ => ('Enrolled', Colors.green.shade700),
    };
    final credits = c.credits == null ? 'credits not set' : '${num2(c.credits!)} credits';
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(c.name, style: theme.textTheme.bodyLarge),
                const SizedBox(height: 4),
                Wrap(
                  spacing: 4,
                  runSpacing: 4,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  children: [
                    Text(
                      '${c.code} · $credits',
                      style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant),
                    ),
                    Tag(label, color: color),
                  ],
                ),
              ],
            ),
          ),
          const SizedBox(width: 12),
          Column(
            crossAxisAlignment: CrossAxisAlignment.end,
            children: [
              Text(c.letter ?? '–', style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
              if (c.points != null) Text(c.points!.toStringAsFixed(2), style: theme.textTheme.bodySmall),
            ],
          ),
        ],
      ),
    );
  }
}

/// The row that opens the academic history (Grade page, and the admin's student pages).
class HistoryTile extends StatelessWidget {
  const HistoryTile({super.key, required this.onTap});
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) => listCard(
    context,
    ListTile(
      key: const Key('open_history'),
      leading: const Icon(Icons.history_edu_outlined),
      title: const Text('Academic history'),
      subtitle: const Text('All sessions, credits and GPA'),
      trailing: const Icon(Icons.chevron_right),
      onTap: onTap,
    ),
  );
}
