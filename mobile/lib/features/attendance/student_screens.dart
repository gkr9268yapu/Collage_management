import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/admin_models.dart';
import '../../data/attendance_models.dart';
import '../admin/admin_common.dart';
import 'attendance_providers.dart';
import 'classes_screen.dart';

/// Student: my classes with my percentage and attendance marks.
class MyAttendanceScreen extends ConsumerStatefulWidget {
  const MyAttendanceScreen({super.key});

  @override
  ConsumerState<MyAttendanceScreen> createState() => _MyAttendanceScreenState();
}

class _MyAttendanceScreenState extends ConsumerState<MyAttendanceScreen> {
  int? _sessionId; // null = current

  @override
  Widget build(BuildContext context) {
    final mine = ref.watch(myAttendanceProvider(_sessionId));
    return Scaffold(
      appBar: AppBar(title: const Text('My attendance')),
      body: RefreshIndicator(
        onRefresh: () => ref.refresh(myAttendanceProvider(_sessionId).future),
        child: ListView(
          key: const Key('my_list'),
          padding: const EdgeInsets.all(16),
          children: [
            SessionPicker(value: _sessionId, onChanged: (v) => setState(() => _sessionId = v)),
            const SizedBox(height: 12),
            AsyncView(
              value: mine,
              onRetry: () => ref.invalidate(myAttendanceProvider(_sessionId)),
              data: (list) => list.isEmpty
                  ? const EmptyNote('You have no classes in this session yet.')
                  : Column(children: [for (final c in list) _MyClassCard(c)]),
            ),
          ],
        ),
      ),
    );
  }
}

class _MyClassCard extends StatelessWidget {
  const _MyClassCard(this.c);
  final MyClassAttendance c;

  @override
  Widget build(BuildContext context) {
    final s = c.score;
    return listCard(
      context,
      InkWell(
        key: Key('my_${c.offering.id}'),
        borderRadius: BorderRadius.circular(12),
        onTap: () => context.push('/attendance/my/${c.offering.id}'),
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(c.offering.subject.name, style: Theme.of(context).textTheme.titleMedium),
                        Text(c.offering.title, style: Theme.of(context).textTheme.bodySmall),
                      ],
                    ),
                  ),
                  Text('${number(s.percent)}%', style: Theme.of(context).textTheme.headlineSmall),
                ],
              ),
              const SizedBox(height: 8),
              LinearProgressIndicator(value: s.percent / 100, minHeight: 6, borderRadius: BorderRadius.circular(3)),
              const SizedBox(height: 8),
              Text(
                s.days == 0
                    ? 'No attendance taken yet · ${s.classDays} class days in this session'
                    : '${number(s.points)} of ${s.classDays} class days · P ${s.present} · LP ${s.late} · A ${s.absent}',
                key: Key('my_count_${c.offering.id}'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// Student: my day-by-day attendance in one class.
class MyClassScreen extends ConsumerWidget {
  const MyClassScreen({super.key, required this.offeringId});
  final int offeringId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final detail = ref.watch(myClassProvider(offeringId));
    return Scaffold(
      appBar: AppBar(title: Text(detail.value?.offering.subject.name ?? 'My attendance')),
      body: AsyncView(
        value: detail,
        onRetry: () => ref.invalidate(myClassProvider(offeringId)),
        data: (d) {
          final s = d.score;
          return ListView(
            key: const Key('my_days'),
            children: [
              Card(
                margin: const EdgeInsets.all(16),
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(d.offering.title, style: Theme.of(context).textTheme.bodySmall),
                      const SizedBox(height: 8),
                      Row(
                        children: [
                          Text(
                            '${number(s.percent)}%',
                            key: const Key('my_percent'),
                            style: Theme.of(context).textTheme.displaySmall,
                          ),
                          const SizedBox(width: 8),
                          const Text('attendance'),
                        ],
                      ),
                      const SizedBox(height: 8),
                      LinearProgressIndicator(
                        key: const Key('my_bar'),
                        value: (s.percent / 100).clamp(0, 1).toDouble(),
                        minHeight: 8,
                        borderRadius: BorderRadius.circular(4),
                      ),
                      const SizedBox(height: 8),
                      Text(
                        'Present ${number(s.points)} of ${s.classDays} class days',
                        key: const Key('my_out_of'),
                        style: Theme.of(context).textTheme.titleSmall,
                      ),
                      Text(
                        '${d.heldSoFar} class days held so far · P ${s.present} · LP ${s.late} · A ${s.absent}',
                        key: const Key('my_held'),
                      ),
                      if (s.lateAsAbsent > 0)
                        Text(
                          '${s.lateAsAbsent} absent counted from late days in a row',
                          key: const Key('my_late_note'),
                          style: TextStyle(color: Theme.of(context).colorScheme.error),
                        ),
                      const SizedBox(height: 8),
                      Text(d.rule.explainDays, style: Theme.of(context).textTheme.bodySmall),
                    ],
                  ),
                ),
              ),
              _WeekTable(d),
            ],
          );
        },
      ),
    );
  }
}

/// Rows = weeks of the session, columns = Mo..Fr. Each box: the date and P / LP / A.
class _WeekTable extends StatelessWidget {
  const _WeekTable(this.d);
  final MyClassDetail d;

  static const _dayNames = {1: 'Mo', 2: 'Tu', 3: 'We', 4: 'Th', 5: 'Fr', 6: 'Sa', 7: 'Su'};
  static const _months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

  @override
  Widget build(BuildContext context) {
    final weeks = d.weeks;
    if (weeks.isEmpty) return const EmptyNote('This session has no class days.');
    final small = Theme.of(context).textTheme.bodySmall;
    return Padding(
      key: const Key('week_table'),
      padding: const EdgeInsets.fromLTRB(12, 0, 12, 24),
      child: Column(
        children: [
          Row(
            children: [
              const SizedBox(width: 56),
              for (final n in weekColumns(d.classWeekdays))
                Expanded(
                  child: Center(
                    child: Text(_dayNames[n]!, style: const TextStyle(fontWeight: FontWeight.w700)),
                  ),
                ),
            ],
          ),
          const SizedBox(height: 6),
          for (final w in weeks) // week 1 at the top, like a calendar
            Padding(
              padding: const EdgeInsets.only(bottom: 6),
              child: Row(
                key: Key('week_${w.number}'),
                children: [
                  SizedBox(
                    width: 56,
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('Week ${w.number}', style: const TextStyle(fontWeight: FontWeight.w600, fontSize: 12)),
                        Text('${w.days.first.date.day} ${_months[w.days.first.date.month - 1]}', style: small),
                      ],
                    ),
                  ),
                  for (final day in w.days) Expanded(child: _DayBox(day)),
                ],
              ),
            ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 12,
            runSpacing: 4,
            children: [
              for (final m in Mark.values) _Legend(m.color, '${m.code} = ${m.label}'),
              _Legend(Theme.of(context).colorScheme.tertiary, 'H = holiday'),
              _Legend(Theme.of(context).disabledColor, '– = not counted'),
            ],
          ),
          for (final w in weeks)
            for (final day in w.days)
              if (day.holiday != null && day.inSession)
                Padding(
                  padding: const EdgeInsets.only(top: 6),
                  child: Text('Holiday ${niceDate(day.date)}: ${day.holiday}', style: small),
                ),
        ],
      ),
    );
  }
}

class _DayBox extends StatelessWidget {
  const _DayBox(this.day);
  final SchoolDay day;

  @override
  Widget build(BuildContext context) {
    final mark = day.mark;
    final grey = Theme.of(context).disabledColor;
    final holiday = day.holiday != null && day.inSession;
    final color = holiday ? Theme.of(context).colorScheme.tertiary : mark?.color ?? grey;
    final empty = !day.inSession;
    final code = holiday ? 'H' : mark?.code ?? (day.future && !day.beforeJoining ? '' : '–');
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 3),
      child: AspectRatio(
        aspectRatio: 1,
        child: Container(
          key: Key('my_day_${ymd(day.date)}'),
          decoration: BoxDecoration(
            color: mark == null ? null : color.withValues(alpha: 0.15),
            border: Border.all(
              color: empty || (day.future && mark == null && !holiday) ? grey.withValues(alpha: 0.25) : color,
              width: mark == null ? 1 : 2,
            ),
            borderRadius: BorderRadius.circular(8),
          ),
          child: empty
              ? null
              : Column(
                  mainAxisAlignment: MainAxisAlignment.center,
                  children: [
                    Text('${day.date.day}', style: TextStyle(fontSize: 11, color: grey)),
                    Text(
                      code,
                      style: TextStyle(fontWeight: FontWeight.w800, fontSize: 15, color: color),
                    ),
                  ],
                ),
        ),
      ),
    );
  }
}

class _Legend extends StatelessWidget {
  const _Legend(this.color, this.text);
  final Color color;
  final String text;

  @override
  Widget build(BuildContext context) => Row(
    mainAxisSize: MainAxisSize.min,
    children: [
      Container(
        width: 10,
        height: 10,
        decoration: BoxDecoration(color: color, borderRadius: BorderRadius.circular(3)),
      ),
      const SizedBox(width: 4),
      Flexible(child: Text(text, style: Theme.of(context).textTheme.bodySmall)),
    ],
  );
}
