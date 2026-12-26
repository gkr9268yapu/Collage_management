import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/assignment_models.dart';
import '../admin/admin_common.dart';
import '../../data/admin_models.dart' show SessionStatus;
import '../attendance/attendance_providers.dart' show classInfoProvider;
import '../office/office_common.dart' show NoteBox;
import '../rich_text/rich_answer.dart';
import 'assignment_providers.dart';
import 'assignment_widgets.dart';
import 'discussion_screen.dart' show ReplyTile;

/// Teachers / admin: read one student's work, give marks and feedback.
/// The late penalty is cut automatically; it can be removed with a reason.
class GradeScreen extends ConsumerStatefulWidget {
  const GradeScreen({super.key, required this.submissionId});
  final int submissionId;

  @override
  ConsumerState<GradeScreen> createState() => _GradeScreenState();
}

class _GradeScreenState extends ConsumerState<GradeScreen> {
  final _marks = TextEditingController();
  final _feedback = TextEditingController();
  final _reason = TextEditingController();
  bool _waive = false;
  bool _filled = false;
  bool _saving = false;

  @override
  void dispose() {
    _marks.dispose();
    _feedback.dispose();
    _reason.dispose();
    super.dispose();
  }

  void _fill(Submission s) {
    if (_filled) return;
    _filled = true;
    final r = s.result;
    if (r.marks != null) _marks.text = marksText(r.marks!);
    _feedback.text = r.feedback ?? '';
    _waive = r.penaltyWaived;
    _reason.text = r.waiveReason ?? '';
  }

  Future<void> _save(Submission s, Assignment a) async {
    final marks = double.tryParse(_marks.text.trim());
    if (marks == null || marks < 0 || marks > a.maxMarks) {
      showMessage(context, 'Marks must be from 0 to ${marksText(a.maxMarks)}');
      return;
    }
    if (_waive && _reason.text.trim().isEmpty) {
      showMessage(context, 'Write the reason for removing the late penalty');
      return;
    }
    setState(() => _saving = true);
    final saved = await attempt(
      context,
      () => ref
          .read(assignmentRepositoryProvider)
          .grade(s.id, marks: marks, feedback: _feedback.text.trim(), waive: _waive, waiveReason: _reason.text.trim()),
    );
    if (!mounted) return;
    setState(() => _saving = false);
    if (saved == null) return;
    refreshAssignment(ref, a);
    showMessage(context, 'Marks saved: ${resultText(saved.result, a.maxMarks)}');
    Navigator.of(context).pop();
  }

  /// The student may hand in again; a mark is taken away.
  Future<void> _giveBack(Submission s, Assignment a) async {
    final note = await showDialog<String>(context: context, builder: (_) => _GiveBackDialog(s));
    if (note == null || !mounted) return;
    setState(() => _saving = true);
    final done = await attempt(
      context,
      () => ref.read(assignmentRepositoryProvider).giveBack(s.id, note.trim().isEmpty ? null : note.trim()),
    );
    if (!mounted) return;
    setState(() => _saving = false);
    if (done == null) return;
    refreshAssignment(ref, a);
    showMessage(context, 'Given back to ${s.student.fullName}');
    Navigator.of(context).pop();
  }

  @override
  Widget build(BuildContext context) {
    final value = ref.watch(submissionProvider(widget.submissionId));
    return Scaffold(
      appBar: AppBar(title: const Text('Mark')),
      body: AsyncView(
        value: value,
        onRetry: () => ref.invalidate(submissionProvider(widget.submissionId)),
        data: (s) {
          final assignment = ref.watch(assignmentProvider(s.assignmentId));
          return AsyncView(
            value: assignment,
            onRetry: () => ref.invalidate(assignmentProvider(s.assignmentId)),
            data: (a) {
              _fill(s);
              return _body(context, s, a);
            },
          );
        },
      ),
    );
  }

  Widget _body(BuildContext context, Submission s, Assignment a) {
    final r = s.result;
    final locked = r.correction?.locked ?? false; // somebody above the teacher corrected it
    final given = double.tryParse(_marks.text.trim());
    final finalMarks = given == null ? null : finalAfterPenalty(given, r.lateDays, a.penaltyPerDay, waived: _waive);
    final text = Theme.of(context).textTheme;
    final running = ref.watch(classInfoProvider(a.offeringId)).value?.sessionStatus == SessionStatus.current;
    return ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Text(s.student.fullName, style: text.titleLarge),
        Text('${s.student.loginId} · ${a.kind.label}: ${a.title}'),
        const SizedBox(height: 4),
        Text(
          'Handed in ${niceDateTime(r.submittedAt!)}'
          '${r.lateDays > 0 ? ' · ${r.lateDays} day${r.lateDays == 1 ? '' : 's'} late' : ' · on time'}',
          key: const Key('grade_when'),
          style: TextStyle(color: r.lateDays > 0 ? Colors.orange.shade800 : null),
        ),
        const SizedBox(height: 12),
        Section(
          title: 'Answer',
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if ((s.answerText ?? '').isEmpty)
                const Text('(no text)')
              else
                AnswerText(text: s.answerText!, pieces: s.answerFormat),
              FileList(s.files),
            ],
          ),
        ),
        if (a.isDq) ...[
          Section(
            title: 'Replies to classmates (${s.repliesWritten.length})',
            child: Column(
              children: [
                if (s.repliesWritten.isEmpty) const Text('No replies yet.'),
                for (final reply in s.repliesWritten) ReplyTile(reply),
              ],
            ),
          ),
          Section(
            title: 'Replies to this answer (${s.replies.length})',
            child: Column(children: [for (final reply in s.replies) ReplyTile(reply)]),
          ),
        ],
        const SizedBox(height: 8),
        if (r.returned) ...[
          NoteBox(key: const Key('given_back'), [
            'You gave this work back. It stays here until ${s.student.fullName} hands in again.'
                '${r.returnNote == null ? '' : '\n\n${r.returnNote}'}',
          ]),
          const SizedBox(height: 12),
        ],
        if (r.correction != null) ...[
          NoteBox([r.correction!.text]),
          const SizedBox(height: 12),
        ],
        TextField(
          key: const Key('grade_marks'),
          enabled: !locked,
          controller: _marks,
          keyboardType: const TextInputType.numberWithOptions(decimal: true),
          inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'[0-9.]'))],
          decoration: InputDecoration(labelText: 'Marks (out of ${marksText(a.maxMarks)})'),
          onChanged: (_) => setState(() {}),
        ),
        if (r.lateDays > 0) ...[
          const SizedBox(height: 8),
          SwitchListTile(
            key: const Key('grade_waive'),
            contentPadding: EdgeInsets.zero,
            title: const Text('Remove the late penalty'),
            subtitle: Text(
              '${r.lateDays} day${r.lateDays == 1 ? '' : 's'} late = '
              '−${marksText((r.lateDays * a.penaltyPerDay).clamp(0, 100).toDouble())}%. Only for a genuine reason.',
            ),
            value: _waive,
            onChanged: locked ? null : (v) => setState(() => _waive = v),
          ),
          if (_waive)
            TextField(
              key: const Key('grade_reason'),
              enabled: !locked,
              controller: _reason,
              maxLength: 255,
              decoration: const InputDecoration(labelText: 'Reason (e.g. medical note)'),
            ),
        ],
        if (finalMarks != null)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 8),
            child: Text(
              'Final: ${marksText(finalMarks)} / ${marksText(a.maxMarks)}',
              key: const Key('grade_final'),
              style: text.titleMedium,
            ),
          ),
        TextField(
          key: const Key('grade_feedback'),
          enabled: !locked,
          controller: _feedback,
          minLines: 3,
          maxLines: 8,
          decoration: const InputDecoration(labelText: 'Feedback (the student sees it)', alignLabelWithHint: true),
        ),
        const SizedBox(height: 16),
        FilledButton(
          key: const Key('grade_save'),
          onPressed: _saving || locked ? null : () => _save(s, a),
          child: const Text('Save marks'),
        ),
        if (running && !locked && !r.returned && !r.outsideApp) ...[
          const SizedBox(height: 8),
          OutlinedButton.icon(
            key: const Key('give_back'),
            icon: const Icon(Icons.reply),
            label: const Text('Give back to the student'),
            onPressed: _saving ? null : () => _giveBack(s, a),
          ),
        ],
      ],
    );
  }
}

/// Asks before giving work back, with an optional message for the student. Answers with the message.
class _GiveBackDialog extends StatefulWidget {
  const _GiveBackDialog(this.s);
  final Submission s;
  @override
  State<_GiveBackDialog> createState() => _GiveBackDialogState();
}

class _GiveBackDialogState extends State<_GiveBackDialog> {
  final _note = TextEditingController();

  @override
  void dispose() {
    _note.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Give the work back?'),
    content: SingleChildScrollView(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            '${widget.s.student.fullName} can then hand in again, also after the closing time.'
            '${widget.s.result.isMarked ? ' The mark and the feedback are taken away.' : ''}'
            ' You can revert this in the change history of the class.',
          ),
          const SizedBox(height: 12),
          TextField(
            key: const Key('give_back_note'),
            controller: _note,
            minLines: 2,
            maxLines: 5,
            maxLength: 500,
            decoration: const InputDecoration(
              labelText: 'Message (optional)',
              hintText: 'For example: this is the wrong file',
              alignLabelWithHint: true,
            ),
          ),
        ],
      ),
    ),
    actions: [
      TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
      FilledButton(
        key: const Key('give_back_yes'),
        onPressed: () => Navigator.pop(context, _note.text),
        child: const Text('Give back'),
      ),
    ],
  );
}
