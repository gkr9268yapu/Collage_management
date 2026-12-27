import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../students/student_detail_screen.dart' show openStudent;
import '../../data/assignment_models.dart';
import '../../data/models.dart';
import '../admin/admin_common.dart';
import '../office/office_common.dart' show NoteBox;
import '../rich_text/rich_answer.dart';
import 'assignment_providers.dart';
import 'assignment_widgets.dart';
import 'class_assignments_screen.dart' show roleOf;

/// One assignment or DQ. Teachers/admin: actions + every student's status. Students: my work.
class AssignmentDetailScreen extends ConsumerWidget {
  const AssignmentDetailScreen({super.key, required this.id});
  final int id;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final role = roleOf(ref);
    final value = ref.watch(assignmentProvider(id));
    return Scaffold(
      appBar: AppBar(
        title: Text(value.value?.kind.label ?? 'Assignment'),
        actions: [if (role != Role.student && value.value != null) _StaffMenu(value.value!)],
      ),
      body: AsyncView(
        value: value,
        onRetry: () => ref.invalidate(assignmentProvider(id)),
        data: (a) => RefreshIndicator(
          onRefresh: () async {
            refreshAssignment(ref, a);
            await ref.read(assignmentProvider(id).future);
          },
          child: ListView(
            padding: const EdgeInsets.all(16),
            children: [_Header(a), role == Role.student ? _StudentPart(a) : _StaffPart(a)],
          ),
        ),
      ),
    );
  }
}

class _Header extends StatelessWidget {
  const _Header(this.a);
  final Assignment a;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Section(
      title: a.title,
      trailing: a.published ? null : StatusChip('Draft', Colors.grey.shade700, key: const Key('as_draft')),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('Week ${a.weekNo} · Full marks ${marksText(a.maxMarks)}', style: text.bodyMedium),
          for (final line in dateLines(a)) Text(line, style: text.bodyMedium),
          if (a.dueAt != null)
            Padding(
              padding: const EdgeInsets.only(top: 4),
              child: Text(lateRuleText(a), key: const Key('as_late_rule'), style: text.bodySmall),
            ),
          const Divider(height: 24),
          AssignmentBody(a),
        ],
      ),
    );
  }
}

// ---------- teachers / admin ----------
class _StaffMenu extends ConsumerWidget {
  const _StaffMenu(this.a);
  final Assignment a;

  Future<void> _choose(BuildContext context, WidgetRef ref, String choice) async {
    final repo = ref.read(assignmentRepositoryProvider);
    switch (choice) {
      case 'edit':
        await context.push('/assignments/${a.id}/edit');
      case 'publish':
        final done = await attempt(context, () => repo.publish(a.id, true));
        if (done != null && context.mounted) showMessage(context, 'Published: students can see it');
      case 'draft':
        final done = await attempt(context, () => repo.publish(a.id, false));
        if (done != null && context.mounted) showMessage(context, 'Back to draft: students no longer see it');
      case 'delete':
        if (!await confirm(
          context,
          title: 'Delete "${a.title}"?',
          message: 'You can get it back in the change history of the class.',
          yes: 'Delete',
          danger: true,
        )) {
          return;
        }
        if (!context.mounted) return;
        final done = await attempt(context, () => repo.delete(a.id).then((_) => true));
        if (done == true && context.mounted) {
          ref.invalidate(classAssignmentsProvider(a.offeringId));
          showMessage(context, 'Deleted');
          context.pop();
          return;
        }
    }
    refreshAssignment(ref, a);
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final answered = (a.counts?.submitted ?? 0) > 0;
    return PopupMenuButton<String>(
      key: const Key('as_menu'),
      onSelected: (c) => _choose(context, ref, c),
      itemBuilder: (_) => [
        const PopupMenuItem(key: Key('as_menu_edit'), value: 'edit', child: Text('Edit (dates, text, marks)')),
        if (!a.published) const PopupMenuItem(key: Key('as_menu_publish'), value: 'publish', child: Text('Publish')),
        if (a.published && !answered)
          const PopupMenuItem(key: Key('as_menu_draft'), value: 'draft', child: Text('Back to draft')),
        if (!answered) const PopupMenuItem(key: Key('as_menu_delete'), value: 'delete', child: Text('Delete')),
      ],
    );
  }
}

class _StaffPart extends ConsumerWidget {
  const _StaffPart(this.a);
  final Assignment a;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final c = a.counts!;
    final rows = ref.watch(rosterProvider(a.id));
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Padding(
          padding: const EdgeInsets.only(bottom: 12),
          child: Text(
            '${c.submitted} of ${c.students} handed in · ${c.late} late · ${c.graded} marked',
            key: const Key('as_counts'),
            style: Theme.of(context).textTheme.titleSmall,
          ),
        ),
        if (a.isDq)
          Padding(
            padding: const EdgeInsets.only(bottom: 12),
            child: OutlinedButton.icon(
              key: const Key('open_discussion'),
              icon: const Icon(Icons.forum_outlined),
              label: const Text('Open the discussion'),
              onPressed: () => context.push('/assignments/${a.id}/discussion'),
            ),
          ),
        AsyncView(
          value: rows,
          onRetry: () => ref.invalidate(rosterProvider(a.id)),
          data: (list) => Column(
            children: [
              if (list.isEmpty) const EmptyNote('No students in this class yet.'),
              for (final r in list)
                listCard(
                  context,
                  ListTile(
                    key: Key('row_${r.student.id}'),
                    leading: IconButton(
                      key: Key('row_profile_${r.student.id}'),
                      tooltip: 'Student details',
                      icon: const Icon(Icons.person_outline),
                      onPressed: () => openStudent(context, r.student.id),
                    ),
                    title: Text(r.student.fullName),
                    subtitle: Text(
                      [
                        r.student.loginId,
                        if (!r.enrolled) r.status == 'studying' ? 'left the class' : studyText(r.status).toLowerCase(),
                        if (r.result.outsideApp) 'marked outside the app',
                        if (r.result.submittedAt != null && !r.result.outsideApp) niceDateTime(r.result.submittedAt!),
                        if (r.result.lateDays > 0) '${r.result.lateDays} day${r.result.lateDays == 1 ? '' : 's'} late',
                        if (r.result.isMarked) resultText(r.result, a.maxMarks),
                        if (r.result.correction != null) 'set by ${r.result.correction!.by}',
                      ].join(' · '),
                    ),
                    trailing: StatusChip.of(r.result),
                    onTap: r.submissionId != null && !r.result.outsideApp
                        ? () => context.push('/submissions/${r.submissionId}')
                        : r.result.correction?.locked ?? false
                        ? () => showMessage(context, r.result.correction!.text)
                        : (r.enrolled && a.published ? () => _outsideMark(context, ref, a, r) : null),
                  ),
                ),
            ],
          ),
        ),
      ],
    );
  }
}

// ---------- students ----------
class _StudentPart extends ConsumerWidget {
  const _StudentPart(this.a);
  final Assignment a;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final mine = ref.watch(mySubmissionProvider(a.id));
    return AsyncView(
      value: mine,
      onRetry: () => ref.invalidate(mySubmissionProvider(a.id)),
      data: (sub) {
        final r = sub?.result ?? a.mine ?? const Result(status: WorkStatus.missing);
        final canHandIn = sub?.canChange ?? a.open;
        final late = a.lateDaysNow;
        return Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (r.returned) ...[
              NoteBox(key: const Key('given_back'), [
                'Your teacher gave this work back. Hand in again.${r.returnNote == null ? '' : '\n\n${r.returnNote}'}',
              ], warning: true),
              const SizedBox(height: 12),
            ],
            Section(
              title: 'My work',
              trailing: StatusChip.of(r, key: const Key('my_status')),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  if (sub == null) const Text('You have not handed in yet.'),
                  if (sub != null) ...[
                    Text(
                      'Handed in ${niceDateTime(r.submittedAt!)}'
                      '${r.lateDays > 0 ? ' · ${r.lateDays} day${r.lateDays == 1 ? '' : 's'} late' : ''}',
                    ),
                    if ((sub.answerText ?? '').isNotEmpty) ...[
                      const SizedBox(height: 8),
                      AnswerText(key: const Key('my_answer'), text: sub.answerText!, pieces: sub.answerFormat),
                    ],
                    FileList(sub.files),
                  ],
                  if (r.isMarked) ...[
                    const Divider(height: 24),
                    Text(
                      'Marks: ${resultText(r, a.maxMarks)}',
                      key: const Key('my_marks'),
                      style: Theme.of(context).textTheme.titleMedium,
                    ),
                    if (r.penaltyWaived && (r.waiveReason ?? '').isNotEmpty) Text('Penalty removed: ${r.waiveReason}'),
                    if ((r.feedback ?? '').isNotEmpty) ...[
                      const SizedBox(height: 8),
                      Text('Feedback', style: Theme.of(context).textTheme.titleSmall),
                      SelectableText(r.feedback!, key: const Key('my_feedback')),
                    ],
                  ],
                ],
              ),
            ),
            if (canHandIn) ...[
              if ((sub == null || r.returned) && late > 0)
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Text(
                    'Late: handing in now is $late day${late == 1 ? '' : 's'} late '
                    '(−${marksText(late * a.penaltyPerDay)}% of your marks).',
                    key: const Key('late_warning'),
                    style: TextStyle(color: Colors.orange.shade800),
                  ),
                ),
              FilledButton.icon(
                key: const Key('hand_in'),
                icon: Icon(sub == null ? Icons.upload : Icons.edit),
                label: Text(
                  r.returned
                      ? 'Hand in again'
                      : sub != null
                      ? 'Change my answer'
                      : a.isDq
                      ? 'Post my answer'
                      : 'Hand in',
                ),
                onPressed: () => context.push('/assignments/${a.id}/hand-in'),
              ),
            ] else if (sub == null)
              Text(a.open ? '' : 'Submitting is closed.', key: const Key('closed_note')),
            if (a.isDq && sub != null)
              Padding(
                padding: const EdgeInsets.only(top: 8),
                child: OutlinedButton.icon(
                  key: const Key('open_discussion'),
                  icon: const Icon(Icons.forum_outlined),
                  label: const Text("Classmates' answers and replies"),
                  onPressed: () => context.push('/assignments/${a.id}/discussion'),
                ),
              ),
            if (sub != null && sub.versions.isNotEmpty) ...[const SizedBox(height: 16), _Versions(a, sub)],
          ],
        );
      },
    );
  }
}

/// What I handed in before. Only I see it; one of them can take the place of my present answer.
class _Versions extends ConsumerWidget {
  const _Versions(this.a, this.sub);
  final Assignment a;
  final Submission sub;

  Future<void> _putBack(BuildContext context, WidgetRef ref, Version v) async {
    final late = a.lateDaysNow;
    final yes = await confirm(
      context,
      title: 'Put this version back?',
      message:
          'It is handed in now, and your present answer moves to the earlier versions.'
          '${late > 0 ? ' This is $late day${late == 1 ? '' : 's'} late: ${marksText((late * a.penaltyPerDay).clamp(0, 100).toDouble())}% of the marks you get will be cut.' : ''}',
      yes: 'Put back',
    );
    if (!yes || !context.mounted) return;
    final done = await attempt(context, () => ref.read(assignmentRepositoryProvider).putVersionBack(a.id, v.id));
    if (done == null || !context.mounted) return;
    refreshAssignment(ref, a);
    showMessage(context, 'This is your answer again');
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) => Section(
    title: 'Earlier versions',
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text('Only you see these.'),
        for (final v in sub.versions)
          ExpansionTile(
            key: Key('version_${v.id}'),
            tilePadding: EdgeInsets.zero,
            childrenPadding: const EdgeInsets.only(bottom: 12),
            expandedAlignment: Alignment.topLeft,
            expandedCrossAxisAlignment: CrossAxisAlignment.start,
            shape: const Border(),
            title: Text('Handed in ${niceDateTime(v.submittedAt)}'),
            children: [
              if ((v.answerText ?? '').isEmpty)
                const Text('No written answer, only files.')
              else
                AnswerText(text: v.answerText!, pieces: v.answerFormat),
              FileList(v.files),
              if (sub.canChange)
                Padding(
                  padding: const EdgeInsets.only(top: 8),
                  child: OutlinedButton.icon(
                    key: Key('put_back_${v.id}'),
                    icon: const Icon(Icons.undo),
                    label: const Text('Put this version back'),
                    onPressed: () => _putBack(context, ref, v),
                  ),
                ),
            ],
          ),
      ],
    ),
  );
}

/// A mark for work the student sent outside the app (e.g. WhatsApp). No late cut.
Future<void> _outsideMark(BuildContext context, WidgetRef ref, Assignment a, RosterRow r) async {
  final answer = await showDialog<_OutsideAnswer>(context: context, builder: (_) => _OutsideMarkDialog(a, r));
  if (answer == null || !context.mounted) return;
  final repo = ref.read(assignmentRepositoryProvider);
  final done = await attempt(context, () async {
    if (answer.remove) {
      await repo.clearOutsideMark(a.id, r.student.id);
    } else {
      await repo.gradeStudent(a.id, r.student.id, marks: answer.marks!, feedback: answer.feedback);
    }
    return true;
  });
  if (done != true || !context.mounted) return;
  refreshAssignment(ref, a);
  showMessage(context, answer.remove ? 'Mark removed' : 'Mark saved for ${r.student.fullName}');
}

class _OutsideAnswer {
  const _OutsideAnswer({this.marks, this.feedback, this.remove = false});
  final double? marks;
  final String? feedback;
  final bool remove;
}

class _OutsideMarkDialog extends StatefulWidget {
  const _OutsideMarkDialog(this.a, this.r);
  final Assignment a;
  final RosterRow r;
  @override
  State<_OutsideMarkDialog> createState() => _OutsideMarkDialogState();
}

class _OutsideMarkDialogState extends State<_OutsideMarkDialog> {
  late final _marks = TextEditingController(
    text: widget.r.result.marks == null ? '' : marksText(widget.r.result.marks!),
  );
  late final _feedback = TextEditingController(text: widget.r.result.feedback ?? '');
  String? _error;

  @override
  void dispose() {
    _marks.dispose();
    _feedback.dispose();
    super.dispose();
  }

  void _save() {
    final n = double.tryParse(_marks.text.trim());
    if (n == null || n < 0 || n > widget.a.maxMarks) {
      setState(() => _error = 'From 0 to ${marksText(widget.a.maxMarks)}');
      return;
    }
    Navigator.pop(context, _OutsideAnswer(marks: n, feedback: _feedback.text.trim()));
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    key: const Key('outside_dialog'),
    title: Text(widget.r.student.fullName),
    content: Column(
      mainAxisSize: MainAxisSize.min,
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text(
          'Nothing was handed in through the app. If the student sent the work another way '
          '(e.g. WhatsApp), type the mark here. No late cut is applied.',
        ),
        const SizedBox(height: 12),
        TextField(
          key: const Key('outside_marks'),
          controller: _marks,
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          decoration: InputDecoration(labelText: 'Marks (out of ${marksText(widget.a.maxMarks)})', errorText: _error),
        ),
        TextField(
          key: const Key('outside_feedback'),
          controller: _feedback,
          decoration: const InputDecoration(labelText: 'Feedback (optional)'),
        ),
      ],
    ),
    actions: [
      if (widget.r.result.outsideApp)
        TextButton(
          key: const Key('outside_remove'),
          onPressed: () => Navigator.pop(context, const _OutsideAnswer(remove: true)),
          child: const Text('Remove mark'),
        ),
      TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
      FilledButton(key: const Key('outside_save'), onPressed: _save, child: const Text('Save')),
    ],
  );
}
