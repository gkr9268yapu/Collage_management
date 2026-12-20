import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/grade_models.dart';
import '../admin/admin_common.dart';
import 'grade_providers.dart';

/// Everything behind one student's total in one subject, in this order:
/// every DQ (W1 DQ1, W1 DQ2 ...), assignments week 1-8, class activity (typed parts),
/// attendance mark, then the total with the letter.
class StudentGradesView extends StatelessWidget {
  const StudentGradesView(this.g, {super.key, this.header = true, this.staff = false});
  final StudentGrades g;
  final bool header;
  final bool staff;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    PartMark? part(String type) => g.parts.where((p) => p.type == type).firstOrNull;
    return ListView(
      key: const Key('grades_view'),
      padding: const EdgeInsets.all(16),
      children: [
        if (header) ...[
          Text(g.offering.subject.name, style: text.titleLarge),
          Text('${g.offering.title} · ${g.student.fullName} (${g.student.studentNo})'),
          const SizedBox(height: 12),
        ],
        if (g.grade != null) _TotalCard(g.grade!) else _Waiting(g, staff: staff),
        _Block(
          title: 'Discussion questions (DQ)',
          part: part('discussion'),
          keyName: 'block_dq',
          children: [if (g.dqs.isEmpty) const _Empty('No DQ yet.'), for (final d in g.dqs) _ItemRow(d)],
        ),
        _Block(
          title: 'Assignments',
          part: part('assignment'),
          keyName: 'block_assignments',
          children: [
            if (g.assignments.isEmpty) const _Empty('No assignment yet.'),
            for (final a in g.assignments) _ItemRow(a),
          ],
        ),
        for (final p in g.typedParts)
          _Block(
            title: p.name,
            part: p,
            keyName: 'block_part_${p.componentId}',
            children: [
              _Line(label: p.name, value: '${p.earned == null ? '–' : num2(p.earned!)} / ${num2(p.maxMarks)}'),
            ],
          ),
        _Block(
          title: 'Attendance',
          part: g.attendancePart,
          keyName: 'block_attendance',
          children: [
            _Line(
              label: '${num2(g.attendance.percent)}% of ${g.attendance.days} days',
              value:
                  '${g.attendance.marks == null ? '–' : num2(g.attendance.marks!)} / ${num2(g.attendancePart.maxMarks)}',
            ),
          ],
        ),
        const SizedBox(height: 8),
        Text(
          'DQ and assignments count once they are marked, or as 0 once the closing date has passed. '
          'Blank parts count 0.',
          style: text.bodySmall,
        ),
      ],
    );
  }
}

/// No total yet: during the session (everyone), or until the teacher publishes (students).
class _Waiting extends StatelessWidget {
  const _Waiting(this.g, {required this.staff});
  final StudentGrades g;
  final bool staff;

  @override
  Widget build(BuildContext context) {
    final message = !g.sessionEnded
        ? (staff
              ? 'The attendance mark and the total are added when the admin completes the session.'
              : 'Your DQ and assignment marks are shown as your teacher gives them. Attendance, class '
                    'activity and the total are shown after the session ends and your teacher publishes them.')
        : 'The session has ended. Your teacher will publish the attendance mark, class activity and the total soon.';
    return listCard(
      context,
      ListTile(
        key: const Key('grade_waiting'),
        leading: const Icon(Icons.hourglass_top),
        title: Text(g.sessionEnded ? 'Total not published yet' : 'Total after the session ends'),
        subtitle: Text(message),
      ),
    );
  }
}

class _TotalCard extends StatelessWidget {
  const _TotalCard(this.grade);
  final Grade grade;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return listCard(
      context,
      Padding(
        padding: const EdgeInsets.all(16),
        child: Row(
          children: [
            CircleAvatar(
              radius: 28,
              backgroundColor: scheme.primaryContainer,
              child: Text(
                grade.letter ?? '–',
                key: const Key('grade_letter'),
                style: TextStyle(fontSize: 24, fontWeight: FontWeight.w700, color: scheme.onPrimaryContainer),
              ),
            ),
            const SizedBox(width: 16),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    'Total ${num2(grade.total)} / ${num2(grade.maxTotal)}',
                    key: const Key('grade_total'),
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                  Text(
                    '${num2(grade.percent)}%'
                    '${grade.points == null ? '' : ' · grade point ${grade.points!.toStringAsFixed(2)}'}',
                  ),
                  if (grade.description != null) Text(grade.description!, style: Theme.of(context).textTheme.bodySmall),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _Block extends StatelessWidget {
  const _Block({required this.title, required this.part, required this.keyName, required this.children});
  final String title;
  final PartMark? part;
  final String keyName;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    final p = part;
    return listCard(
      context,
      Padding(
        key: Key(keyName),
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(child: Text(title, style: Theme.of(context).textTheme.titleMedium)),
                if (p != null)
                  Text(
                    '${p.earned == null ? '–' : num2(p.earned!)} / ${num2(p.maxMarks)}',
                    key: Key('${keyName}_total'),
                    style: const TextStyle(fontWeight: FontWeight.w700),
                  ),
              ],
            ),
            if (p == null)
              Text('Not part of the total in this subject', style: Theme.of(context).textTheme.bodySmall)
            else if (p.note != null && p.type != 'attendance')
              Text(p.note!, style: Theme.of(context).textTheme.bodySmall),
            const SizedBox(height: 4),
            ...children,
          ],
        ),
      ),
    );
  }
}

class _ItemRow extends StatelessWidget {
  const _ItemRow(this.m);
  final ItemMark m;

  @override
  Widget build(BuildContext context) {
    final muted = Theme.of(context).colorScheme.outline;
    final notes = [
      m.title,
      if (m.outsideApp) 'marked outside the app',
      if (m.marks == null && m.counted) 'counts 0',
      if (!m.counted) 'not counted yet',
    ];
    return Padding(
      key: Key('item_${m.assignmentId}'),
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        children: [
          SizedBox(
            width: 72,
            child: Text(m.label, style: const TextStyle(fontWeight: FontWeight.w600)),
          ),
          Expanded(
            child: Text(
              notes.join(' · '),
              overflow: TextOverflow.ellipsis,
              maxLines: 2,
              style: TextStyle(color: m.counted ? null : muted),
            ),
          ),
          Text(m.marks == null ? '–' : num2(m.marks!), key: Key('item_marks_${m.assignmentId}')),
          Text(' / ${num2(m.maxMarks)}', style: TextStyle(color: muted)),
        ],
      ),
    );
  }
}

class _Line extends StatelessWidget {
  const _Line({required this.label, required this.value});
  final String label;
  final String value;
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 4),
    child: Row(
      children: [
        Expanded(child: Text(label)),
        Text(value),
      ],
    ),
  );
}

class _Empty extends StatelessWidget {
  const _Empty(this.text);
  final String text;
  @override
  Widget build(BuildContext context) => Text(text, style: TextStyle(color: Theme.of(context).colorScheme.outline));
}

/// Student: my grades in one class.
class MyClassGradesScreen extends ConsumerWidget {
  const MyClassGradesScreen({super.key, required this.offeringId});
  final int offeringId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final value = ref.watch(myClassGradesProvider(offeringId));
    return Scaffold(
      appBar: AppBar(title: Text(value.value?.offering.subject.name ?? 'Grade')),
      body: RefreshIndicator(
        onRefresh: () => ref.refresh(myClassGradesProvider(offeringId).future),
        child: AsyncView(
          value: value,
          onRetry: () => ref.invalidate(myClassGradesProvider(offeringId)),
          data: (g) => StudentGradesView(g),
        ),
      ),
    );
  }
}

/// Teacher / admin: one student's grades in one class.
class StaffStudentGradesScreen extends ConsumerWidget {
  const StaffStudentGradesScreen({super.key, required this.offeringId, required this.studentId});
  final int offeringId;
  final int studentId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final key = (offeringId: offeringId, studentId: studentId);
    final value = ref.watch(studentGradesProvider(key));
    return Scaffold(
      appBar: AppBar(title: Text(value.value?.student.fullName ?? 'Student')),
      body: AsyncView(
        value: value,
        onRetry: () => ref.invalidate(studentGradesProvider(key)),
        data: (g) => StudentGradesView(g, staff: true),
      ),
    );
  }
}
