import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../students/student_detail_screen.dart' show openStudent;
import '../../data/admin_models.dart';
import '../../data/attendance_models.dart';
import '../../data/models.dart' show leftText;
import '../admin/admin_common.dart';
import '../profile/person_avatar.dart';
import 'attendance_providers.dart';

String _countsText(Counts c) => 'P ${c.p} · LP ${c.lp} · A ${c.a}';

/// "See all": every saved day of a class, newest first.
/// [pick] = opened from a sheet: tapping a day returns it to that sheet.
class AttendanceHistoryScreen extends ConsumerWidget {
  const AttendanceHistoryScreen({super.key, required this.offeringId, this.pick = false});

  final int offeringId;
  final bool pick;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final info = ref.watch(classInfoProvider(offeringId)).value;
    final days = ref.watch(historyProvider(offeringId));
    final base = '/attendance/class/$offeringId';
    return Scaffold(
      appBar: AppBar(
        title: Text(info == null ? 'All attendance' : 'All attendance · ${info.title}'),
        actions: [
          IconButton(
            key: const Key('history_summary'),
            tooltip: 'Summary & marks',
            icon: const Icon(Icons.leaderboard_outlined),
            onPressed: () => context.push('$base/summary'),
          ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: () => ref.refresh(historyProvider(offeringId).future),
        child: AsyncView(
          value: days,
          onRetry: () => ref.invalidate(historyProvider(offeringId)),
          data: (list) => list.isEmpty
              ? ListView(children: const [EmptyNote('No attendance saved yet.')])
              : ListView.separated(
                  key: const Key('history_list'),
                  itemCount: list.length,
                  separatorBuilder: (_, _) => const Divider(height: 1),
                  itemBuilder: (context, i) {
                    final d = list[i], moved = ymd(d.forDay) != ymd(d.date);
                    return ListTile(
                      key: Key('day_${ymd(d.date)}${moved ? '_${ymd(d.forDay)}' : ''}'),
                      leading: const Icon(Icons.event_note),
                      title: Text(niceDate(d.date)),
                      subtitle: Text(
                        [
                          '${_countsText(d.counts)} · by ${d.takenBy}',
                          if (moved) 'The class of ${shortDay(d.forDay)}',
                          if (!d.counted) 'Does not count: the class was cancelled or moved',
                        ].join('\n'),
                      ),
                      trailing: const Icon(Icons.chevron_right),
                      onTap: () => pick
                          ? context.pop('${ymd(d.date)} ${ymd(d.forDay)}')
                          : context.push('$base?date=${ymd(d.date)}&for=${ymd(d.forDay)}'),
                    );
                  },
                ),
        ),
      ),
    );
  }
}

/// Per student: days, P / LP / A, percent and attendance marks.
class AttendanceSummaryScreen extends ConsumerWidget {
  const AttendanceSummaryScreen({super.key, required this.offeringId});
  final int offeringId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final info = ref.watch(classInfoProvider(offeringId)).value;
    final summary = ref.watch(summaryProvider(offeringId));
    return Scaffold(
      appBar: AppBar(title: Text(info == null ? 'Summary' : 'Summary · ${info.title}')),
      body: RefreshIndicator(
        onRefresh: () => ref.refresh(summaryProvider(offeringId).future),
        child: AsyncView(
          value: summary,
          onRetry: () => ref.invalidate(summaryProvider(offeringId)),
          data: (s) => ListView(
            key: const Key('summary_list'),
            children: [
              Card(
                margin: const EdgeInsets.all(16),
                child: ListTile(
                  key: const Key('summary_rule'),
                  leading: const Icon(Icons.rule),
                  title: Text('${s.totalDays} class day${s.totalDays == 1 ? '' : 's'} saved'),
                  subtitle: Text('${s.rule.explain}\nOnly days a student is on the sheet count.'),
                  isThreeLine: true,
                ),
              ),
              if (s.students.isEmpty) const EmptyNote('No students in this class yet.'),
              for (final row in s.students) _SummaryTile(row, s.rule),
            ],
          ),
        ),
      ),
    );
  }
}

class _SummaryTile extends StatelessWidget {
  const _SummaryTile(this.row, this.rule);
  final SummaryRow row;
  final MarksRule rule;

  @override
  Widget build(BuildContext context) {
    final sc = row.score;
    final late = sc.lateAsAbsent > 0 ? ' (${sc.lateAsAbsent} A from lates)' : '';
    return ListTile(
      key: Key('sum_${row.studentId}'),
      onTap: () => openStudent(context, row.studentId),
      leading: PersonAvatar(userId: row.studentId, name: row.fullName, photoId: row.photoId),
      title: Row(
        children: [
          Flexible(child: Text(row.fullName, overflow: TextOverflow.ellipsis)),
          if (!row.enrolled) Tag(leftText(row.status)),
        ],
      ),
      subtitle: Text(
        '${row.studentNo} · ${number(sc.points)} of ${sc.classDays} class days\n'
        'P ${sc.present} · LP ${sc.late} · A ${sc.absent}$late',
      ),
      isThreeLine: true,
      trailing: Column(
        mainAxisAlignment: MainAxisAlignment.center,
        crossAxisAlignment: CrossAxisAlignment.end,
        children: [
          Text('${number(sc.percent)}%', style: const TextStyle(fontWeight: FontWeight.w700, fontSize: 16)),
          if (sc.marks != null) Text('${number(sc.marks!)} / ${number(rule.maxMarks)}'),
        ],
      ),
    );
  }
}
