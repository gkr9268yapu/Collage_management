import 'package:material_ui/material_ui.dart';

import '../../data/admin_models.dart' show ymd;
import '../../data/attendance_models.dart';
import '../admin/admin_common.dart' show EmptyNote;

/// Rows = weeks of the session, columns = Mo..Fr. Each box: the date and P / LP / A.
class WeekTable extends StatelessWidget {
  const WeekTable(this.d, {super.key, this.emptyDay = '– = not counted'});
  final DayByDay d;
  final String emptyDay; // what a day without a letter means

  static const _dayNames = {1: 'Mo', 2: 'Tu', 3: 'We', 4: 'Th', 5: 'Fr', 6: 'Sa', 7: 'Su'};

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
                        Text(dayMonth(w.days.first.date), style: small),
                      ],
                    ),
                  ),
                  for (final day in w.days) Expanded(child: _DayBox(day, onLeave: d.leaveDays.contains(ymd(day.date)))),
                ],
              ),
            ),
          const SizedBox(height: 8),
          Wrap(
            spacing: 12,
            runSpacing: 4,
            children: [
              for (final m in Mark.values) _Legend(m.color, '${m.code} = ${m.label}'),
              if (d.leaveDays.isNotEmpty) _Legend(Mark.a.color, 'A* = absent, approved leave'),
              _Legend(Theme.of(context).colorScheme.tertiary, 'H = holiday'),
              _Legend(Theme.of(context).disabledColor, emptyDay),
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
  const _DayBox(this.day, {this.onLeave = false});
  final SchoolDay day;
  final bool onLeave;

  @override
  Widget build(BuildContext context) {
    final mark = day.mark;
    final grey = Theme.of(context).disabledColor;
    final holiday = day.holiday != null && day.inSession;
    final color = holiday ? Theme.of(context).colorScheme.tertiary : mark?.color ?? grey;
    final empty = !day.inSession;
    final code = holiday
        ? 'H'
        : (mark == null ? null : '${mark.code}${onLeave ? '*' : ''}') ?? (day.future && !day.beforeJoining ? '' : '–');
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
