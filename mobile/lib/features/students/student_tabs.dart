import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/admin_models.dart' show ymd;
import '../../data/assignment_models.dart';
import '../../data/attendance_models.dart';
import '../../data/grade_models.dart' show num2;
import '../../data/history_models.dart';
import '../../data/student_models.dart';
import '../admin/admin_common.dart';
import '../assignments/assignment_widgets.dart' show StatusChip;
import '../attendance/week_table.dart';
import '../grades/history_screen.dart' show HistoryPdfButton;

// The tabs of the page of one student (student_detail_screen.dart).

TextStyle? _quiet(BuildContext context) =>
    Theme.of(context).textTheme.bodySmall?.copyWith(color: Theme.of(context).colorScheme.onSurfaceVariant);

/// A card of one subject that opens and closes.
class _SubjectCard extends StatelessWidget {
  const _SubjectCard({
    super.key,
    required this.c,
    required this.open,
    required this.onTap,
    required this.short,
    required this.more,
    this.right,
  });
  final StudentClass c;
  final bool open;
  final VoidCallback onTap;
  final Widget short;
  final Widget more;
  final String? right;

  @override
  Widget build(BuildContext context) {
    final title = Theme.of(context).textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700);
    final teachers = c.offering.teachers.map((t) => t.fullName).join(', ');
    return listCard(
      context,
      Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          InkWell(
            onTap: onTap,
            child: Padding(
              padding: const EdgeInsets.fromLTRB(16, 14, 12, 14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Expanded(child: Text(c.offering.subject.name, style: title)),
                      if (!c.enrolled) const Tag('Left class'),
                      if (right != null)
                        Padding(
                          padding: const EdgeInsets.only(left: 8),
                          child: Text(right!, style: title),
                        ),
                      const SizedBox(width: 4),
                      Icon(open ? Icons.expand_less : Icons.expand_more, semanticLabel: open ? 'Close' : 'Open'),
                    ],
                  ),
                  if (teachers.isNotEmpty) Text(teachers, style: _quiet(context)),
                  const SizedBox(height: 10),
                  short,
                ],
              ),
            ),
          ),
          if (open) ...[
            const Divider(height: 1),
            Padding(padding: const EdgeInsets.fromLTRB(16, 12, 16, 14), child: more),
          ],
        ],
      ),
    );
  }
}

// =====================================================================
// Subjects
// =====================================================================
class SubjectsTab extends StatefulWidget {
  const SubjectsTab(this.classes, {super.key, required this.studentId});
  final List<StudentClass> classes;
  final int studentId;

  @override
  State<SubjectsTab> createState() => _SubjectsTabState();
}

class _SubjectsTabState extends State<SubjectsTab> {
  int? _open;

  @override
  Widget build(BuildContext context) => Column(
    children: [
      for (final c in widget.classes)
        _SubjectCard(
          key: Key('student_class_${c.offering.id}'),
          c: c,
          open: _open == c.offering.id,
          onTap: () => setState(() => _open = _open == c.offering.id ? null : c.offering.id),
          short: _short(context, c),
          more: _more(context, c),
        ),
    ],
  );

  Widget _short(BuildContext context, StudentClass c) {
    final p = Presence([c]);
    const strong = TextStyle(fontWeight: FontWeight.w700);
    final grade = c.grade;
    Widget figure(String label, String value, [String? key]) => Expanded(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: _quiet(context)),
          FittedBox(
            fit: BoxFit.scaleDown,
            child: Text(value, key: key == null ? null : Key(key), style: strong),
          ),
        ],
      ),
    );
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            Expanded(
              child: Text(
                p.percent == null ? 'No attendance taken yet' : 'Attendance: ${number(p.have)} of ${p.of} days',
                key: Key('student_att_text_${c.offering.id}'),
              ),
            ),
            if (p.percent != null) Text('${p.percent}%', style: strong),
          ],
        ),
        const SizedBox(height: 6),
        LinearProgressIndicator(
          value: (p.percent ?? 0) / 100,
          minHeight: 6,
          borderRadius: BorderRadius.circular(3),
          color: _goodness(p.percent),
        ),
        const SizedBox(height: 12),
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            figure('Assignments', c.partText('assignment')),
            const SizedBox(width: 8),
            figure('DQs', c.partText('discussion')),
            const SizedBox(width: 8),
            figure(
              grade == null ? 'Total so far' : 'Total',
              grade == null
                  ? c.soFar?.text ?? '–'
                  : '${num2(grade.total)} / ${num2(grade.maxTotal)} · ${grade.letter ?? '–'}',
              'student_total_${c.offering.id}',
            ),
          ],
        ),
      ],
    );
  }

  Widget _more(BuildContext context, StudentClass c) {
    const head = TextStyle(fontWeight: FontWeight.w700);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text('Assignments and DQs', style: head),
        if (c.work.isEmpty) const Text('Nothing given yet.'),
        for (final w in c.work)
          ListTile(
            key: Key('student_work_${w.assignmentId}'),
            dense: true,
            contentPadding: EdgeInsets.zero,
            leading: Icon(w.kind == Kind.discussion ? Icons.forum_outlined : Icons.assignment_outlined, size: 20),
            title: Text('Week ${w.weekNo} · ${w.title}', maxLines: 1, overflow: TextOverflow.ellipsis),
            subtitle: Text(
              [
                'Marks ${w.result.finalMarks == null ? '–' : marksText(w.result.finalMarks!)} / ${marksText(w.maxMarks)}',
                if (w.result.lateDays > 0) '${w.result.lateDays} day${w.result.lateDays == 1 ? '' : 's'} late',
                if (w.result.penaltyPercent > 0) '−${marksText(w.result.penaltyPercent)}%',
                if (w.result.outsideApp) 'outside the app',
              ].join(' · '),
            ),
            trailing: StatusChip.of(w.result),
            onTap: w.submissionId != null && !w.result.outsideApp
                ? () => context.push('/submissions/${w.submissionId}')
                : () => context.push('/assignments/${w.assignmentId}'),
          ),
        const Divider(height: 24),
        const Text('How the total is made', style: head),
        const SizedBox(height: 4),
        for (final p in c.parts)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 3),
            child: Row(
              children: [
                Expanded(child: Text(p.name)),
                Text('${p.earned == null ? '–' : num2(p.earned!)} / ${num2(p.maxMarks)}'),
              ],
            ),
          ),
        TextButton(
          key: Key('student_grade_${c.offering.id}'),
          style: TextButton.styleFrom(padding: EdgeInsets.zero),
          onPressed: () => context.push('/grades/class/${c.offering.id}/student/${widget.studentId}'),
          child: const Text('All marks, week by week'),
        ),
      ],
    );
  }
}

Color _goodness(int? percent) => switch (percent) {
  null || >= 85 => Mark.p.color,
  >= 75 => Mark.lp.color,
  _ => Mark.a.color,
};

// =====================================================================
// Attendance
// =====================================================================
class AttendanceTab extends StatefulWidget {
  const AttendanceTab(this.classes, {super.key});
  final List<StudentClass> classes;

  @override
  State<AttendanceTab> createState() => _AttendanceTabState();
}

class _AttendanceTabState extends State<AttendanceTab> {
  late int? _open = widget.classes.firstOrNull?.offering.id;

  @override
  Widget build(BuildContext context) => Column(
    children: [
      for (final c in widget.classes)
        _SubjectCard(
          key: Key('student_attendance_${c.offering.id}'),
          c: c,
          open: _open == c.offering.id,
          right: switch (Presence([c]).percent) {
            null => null,
            final p => '$p%',
          },
          onTap: () => setState(() => _open = _open == c.offering.id ? null : c.offering.id),
          short: _short(context, c),
          more: _more(context, c),
        ),
    ],
  );

  Widget _short(BuildContext context, StudentClass c) {
    final days = c.calendar.days;
    if (days.isEmpty) return const Text('No attendance taken yet');
    final last = days.length > 10 ? days.sublist(days.length - 10) : days;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            for (final (_, m) in last)
              Expanded(
                child: Container(
                  margin: const EdgeInsets.only(right: 4),
                  padding: const EdgeInsets.symmetric(vertical: 4),
                  alignment: Alignment.center,
                  decoration: BoxDecoration(
                    color: m.color.withValues(alpha: 0.15),
                    borderRadius: BorderRadius.circular(5),
                  ),
                  child: FittedBox(
                    child: Text(
                      m.code,
                      style: TextStyle(fontSize: 12, fontWeight: FontWeight.w800, color: m.color),
                    ),
                  ),
                ),
              ),
            for (var i = last.length; i < 10; i++) const Spacer(),
          ],
        ),
        const SizedBox(height: 8),
        Text(
          '${c.score.present} present · ${c.score.late} late · ${c.score.absent} absent',
          key: Key('student_counts_${c.offering.id}'),
        ),
      ],
    );
  }

  Widget _more(BuildContext context, StudentClass c) {
    final s = c.score;
    String dates(Mark m) => [
      for (final (d, mark) in c.calendar.days)
        if (mark == m) '${shortDay(d)}${c.calendar.leaveDays.contains(ymd(d)) ? ' (approved leave)' : ''}',
    ].join(', ');
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Center(
          child: ConstrainedBox(
            constraints: const BoxConstraints(maxWidth: 420),
            child: WeekTable(c.calendar, emptyDay: '– = not taken'),
          ),
        ),
        for (final (label, m) in [('Absent', Mark.a), ('Late', Mark.lp)])
          if (dates(m).isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(bottom: 6),
              child: Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  SizedBox(
                    width: 64,
                    child: Text(
                      label,
                      style: TextStyle(color: m.color, fontWeight: FontWeight.w700),
                    ),
                  ),
                  Expanded(child: Text(dates(m), key: Key('student_${m.name}_dates_${c.offering.id}'))),
                ],
              ),
            ),
        Text(
          'Of the whole session: ${number(s.percent)}% (${number(s.points)} of ${s.classDays} class days)'
          '${s.marks == null ? '' : ', ${number(s.marks!)} marks'}.'
          '${s.lateAsAbsent > 0 ? ' ${s.lateAsAbsent} absent counted from late days in a row.' : ''}'
          '${c.calendar.joinedOn.isAfter(c.calendar.sessionStart) ? ' Joined on ${shortDay(c.calendar.joinedOn)}; the days before do not count.' : ''}',
          key: Key('student_session_text_${c.offering.id}'),
          style: _quiet(context),
        ),
        TextButton(
          style: TextButton.styleFrom(padding: EdgeInsets.zero),
          onPressed: () => context.push('/attendance/class/${c.offering.id}/summary'),
          child: const Text('Attendance of the whole class'),
        ),
      ],
    );
  }
}

// =====================================================================
// Academic history (admin)
// =====================================================================
class HistoryTab extends ConsumerWidget {
  const HistoryTab(this.h, {super.key, required this.studentId});
  final AcademicHistory h;
  final int studentId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final newestFirst = h.sessions.reversed.toList();
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        if (h.creditsMissing)
          Padding(
            padding: const EdgeInsets.only(bottom: 12),
            child: Text(
              'Courses without credits are not in the GPA. Add the credits in Course, Programs.',
              key: const Key('history_credits_missing'),
              style: _quiet(context),
            ),
          ),
        if (newestFirst.isEmpty) const EmptyNote('No sessions yet.'),
        for (final s in newestFirst) _TimelineSession(s, last: s == newestFirst.last),
        const SizedBox(height: 4),
        HistoryPdfButton(h, studentId: studentId),
      ],
    );
  }
}

/// One session on the line of the history: a dot on the left, its card on the right.
class _TimelineSession extends StatelessWidget {
  const _TimelineSession(this.s, {required this.last});
  final HistorySession s;
  final bool last;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final color = theme.colorScheme.primary;
    final line = theme.colorScheme.outlineVariant;
    final from = s.start, to = s.end;
    final running = s.running && s.left == null;
    return Stack(
      key: Key('history_session_${s.name}'),
      children: [
        Positioned(left: 7, top: 0, bottom: 0, width: 2, child: ColoredBox(color: line)),
        Positioned(
          left: 0,
          top: 18,
          child: Container(
            width: 16,
            height: 16,
            decoration: BoxDecoration(
              shape: BoxShape.circle,
              color: running ? theme.colorScheme.surface : color,
              border: Border.all(color: color, width: 3),
            ),
          ),
        ),
        Padding(
          padding: EdgeInsets.only(left: 28, bottom: last ? 0 : 4),
          child: listCard(
            context,
            Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                Container(
                  color: theme.colorScheme.surfaceContainerHighest.withValues(alpha: 0.5),
                  padding: const EdgeInsets.fromLTRB(14, 12, 14, 12),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(s.name, style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
                            if (from != null && to != null)
                              Text('${dayMonth(from)} to ${dayMonth(to)}', style: _quiet(context)),
                          ],
                        ),
                      ),
                      const SizedBox(width: 8),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.end,
                          children: [
                            Text(
                              s.left != null
                                  ? s.left!
                                  : running
                                  ? 'Running now'
                                  : s.gpa == null
                                  ? 'No GPA yet'
                                  : 'GPA ${s.gpa!.toStringAsFixed(2)}',
                              textAlign: TextAlign.end,
                              style: theme.textTheme.titleMedium?.copyWith(
                                fontWeight: FontWeight.w700,
                                color: running ? color : null,
                              ),
                            ),
                            Text(
                              s.left != null
                                  ? 'no grades'
                                  : running
                                  ? 'grades come at the end'
                                  : [
                                      '${num2(s.credits)} credits',
                                      if (s.gpa != null && s.gpaInAll != null)
                                        'GPA in all ${s.gpaInAll!.toStringAsFixed(2)}',
                                    ].join(', '),
                              textAlign: TextAlign.end,
                              style: _quiet(context),
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
                for (final c in s.courses) ...[const Divider(height: 1), _course(context, c)],
              ],
            ),
          ),
        ),
      ],
    );
  }

  Widget _course(BuildContext context, HistoryCourse c) {
    final theme = Theme.of(context);
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 14, vertical: 10),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(c.name, style: theme.textTheme.bodyLarge),
                Text(
                  [
                    c.code,
                    c.credits == null ? 'credits not set' : '${num2(c.credits!)} credits',
                    if (c.status == 'waiting') 'waiting for the grade',
                    if (c.left != null && s.left == null) c.left!.toLowerCase(),
                  ].join(' · '),
                  style: _quiet(context),
                ),
              ],
            ),
          ),
          const SizedBox(width: 12),
          Container(
            constraints: const BoxConstraints(minWidth: 36),
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 4),
            alignment: Alignment.center,
            decoration: c.letter == null
                ? null
                : BoxDecoration(color: theme.colorScheme.primaryContainer, borderRadius: BorderRadius.circular(6)),
            child: Text(
              c.letter ?? '–',
              style: TextStyle(
                fontWeight: FontWeight.w700,
                color: c.letter == null ? theme.colorScheme.onSurfaceVariant : theme.colorScheme.onPrimaryContainer,
              ),
            ),
          ),
        ],
      ),
    );
  }
}
