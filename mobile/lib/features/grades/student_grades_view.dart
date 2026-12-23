import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/grade_models.dart';
import '../admin/admin_common.dart';
import 'grade_providers.dart';

String _of(PartMark p) => '${p.earned == null ? '–' : num2(p.earned!)} / ${num2(p.maxMarks)}';

/// Everything behind one student's total in one subject, in this order:
/// the total (so far, or the final one with the letter), every week with its DQs and assignment,
/// the typed parts (class activity ...), and the attendance mark.
class StudentGradesView extends StatelessWidget {
  const StudentGradesView(this.g, {super.key, this.header = true, this.staff = false});
  final StudentGrades g;
  final bool header;
  final bool staff;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return ListView(
      key: const Key('grades_view'),
      padding: const EdgeInsets.all(16),
      children: [
        if (header) ...[
          Text(g.offering.subject.name, style: text.titleLarge),
          Text('${g.offering.title} · ${g.student.fullName} (${g.student.studentNo})'),
          const SizedBox(height: 12),
        ],
        _TotalCard(g, staff: staff),
        for (var w = 1; w <= g.weeks; w++) _WeekBlock(g, w),
        for (final p in g.typedParts)
          _Block(
            title: p.name,
            total: _of(p),
            keyName: 'block_part_${p.componentId}',
            children: [_Line(label: p.name, value: _of(p))],
          ),
        _Block(
          title: 'Attendance',
          total: _of(g.attendancePart),
          keyName: 'block_attendance',
          children: [
            _Line(label: '${num2(g.attendance.percent)}% of ${g.attendance.days} days', value: _of(g.attendancePart)),
          ],
        ),
        const SizedBox(height: 8),
        Text(
          'DQ and assignments count once they are marked. Work that was not handed in counts 0 '
          'after the closing date.',
          style: text.bodySmall,
        ),
      ],
    );
  }
}

/// The total: the running one, or the final one with the letter once the grades are out.
class _TotalCard extends StatelessWidget {
  const _TotalCard(this.g, {required this.staff});
  final StudentGrades g;
  final bool staff;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    final small = Theme.of(context).textTheme.bodySmall;
    final grade = g.grade;
    final work = [
      for (final p in g.parts)
        if (p.type == 'discussion' || p.type == 'assignment')
          '${p.name} ${p.earned == null ? '–' : num2(p.earned!)} / ${num2(p.maxMarks)}',
    ];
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
                grade?.letter ?? '–',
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
                    grade == null
                        ? 'Total so far ${g.soFar?.text ?? '–'}'
                        : 'Total ${num2(grade.total)} / ${num2(grade.maxTotal)}',
                    key: const Key('grade_total'),
                    style: Theme.of(context).textTheme.titleMedium,
                  ),
                  if (grade != null)
                    Text(
                      '${num2(grade.percent)}%'
                      '${grade.points == null ? '' : ' · grade point ${grade.points!.toStringAsFixed(2)}'}',
                    ),
                  if (work.isNotEmpty) Text(work.join(' · '), key: const Key('work_totals')),
                  if (grade?.description != null) Text(grade!.description!, style: small),
                  if (grade == null)
                    Text(
                      !g.sessionEnded
                          ? 'The final grade comes after the session ends.'
                          : staff
                          ? 'The session has ended.'
                          : 'Your teacher will publish the final grade soon.',
                      key: const Key('grade_waiting'),
                      style: small,
                    ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// One week: its DQs and assignment, with the marks obtained of the full marks.
class _WeekBlock extends StatelessWidget {
  const _WeekBlock(this.g, this.week);
  final StudentGrades g;
  final int week;

  @override
  Widget build(BuildContext context) {
    final dqs = g.dqs.where((i) => i.weekNo == week).toList();
    final works = g.assignments.where((i) => i.weekNo == week).toList();
    final all = [...dqs, ...works];
    final given = all.where((i) => i.marks != null || i.missed);
    return _Block(
      title: 'Week $week',
      keyName: 'block_week_$week',
      total: all.isEmpty
          ? null
          : '${given.isEmpty ? '–' : num2(given.fold(0.0, (n, i) => n + (i.marks ?? 0)))}'
                ' / ${num2(all.fold(0.0, (n, i) => n + i.maxMarks))}',
      children: [
        if (all.isEmpty) const _Empty('Not added yet'),
        for (var i = 0; i < dqs.length; i++) _ItemRow(dqs[i], dqs.length == 1 ? 'DQ' : 'DQ ${i + 1}'),
        for (final a in works) _ItemRow(a, 'Assignment'),
      ],
    );
  }
}

class _Block extends StatelessWidget {
  const _Block({required this.title, required this.total, required this.keyName, required this.children});
  final String title;
  final String? total; // "27 / 30"
  final String keyName;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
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
                if (total != null)
                  Text(
                    total!,
                    key: Key('${keyName}_total'),
                    style: const TextStyle(fontWeight: FontWeight.w700),
                  ),
              ],
            ),
            const SizedBox(height: 4),
            ...children,
          ],
        ),
      ),
    );
  }
}

class _ItemRow extends StatelessWidget {
  const _ItemRow(this.m, this.label);
  final ItemMark m;
  final String label;

  @override
  Widget build(BuildContext context) {
    final muted = Theme.of(context).colorScheme.outline;
    final notes = [
      m.title,
      if (m.outsideApp) 'marked outside the app',
      if (m.missed) 'not handed in',
      if (m.marks == null && m.status != 'missing') 'waits for its mark',
    ];
    return Padding(
      key: Key('item_${m.assignmentId}'),
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: Row(
        children: [
          SizedBox(
            width: 92,
            child: Text(label, style: const TextStyle(fontWeight: FontWeight.w600)),
          ),
          Expanded(
            child: Text(
              notes.join(' · '),
              overflow: TextOverflow.ellipsis,
              maxLines: 2,
              style: TextStyle(color: m.counted ? null : muted),
            ),
          ),
          Text(m.marks != null ? num2(m.marks!) : (m.missed ? '0' : '–'), key: Key('item_marks_${m.assignmentId}')),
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
