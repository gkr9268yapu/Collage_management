import 'package:material_ui/material_ui.dart';

import '../../data/admin_models.dart' show ymd;
import '../../data/attendance_models.dart';
import '../admin/admin_common.dart' show EmptyNote;

/// Rows = weeks of the session, columns = Mo..Fr (and a Saturday that got a class). Each box: the date and P / LP / A,
/// two of them when the subject had two classes that day.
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
              for (final n in d.columns)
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
              if (d.days.any((x) => x.onLeave)) _Legend(Mark.a.color, 'A* = absent, approved leave'),
              _Legend(Theme.of(context).colorScheme.tertiary, 'H = holiday'),
              if (weeks.any((w) => w.days.any((x) => x.gone != null)))
                _Legend(Theme.of(context).colorScheme.tertiary, '→ = moved or cancelled'),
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
          for (final w in weeks)
            for (final day in w.days)
              if (day.gone != null)
                Padding(
                  padding: const EdgeInsets.only(top: 6),
                  child: Text('Class of ${shortDay(day.date)}: ${day.gone!.text}', style: small),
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
    final marks = day.marks, mark = marks.firstOrNull?.mark;
    final grey = Theme.of(context).disabledColor;
    // a day whose own class is somewhere else, or a holiday; a class that came here shows its mark
    final gone = day.gone != null && marks.isEmpty && day.comes.isEmpty;
    final holiday = day.holiday != null && day.inSession && !gone && marks.isEmpty && day.comes.isEmpty;
    final color = holiday || gone ? Theme.of(context).colorScheme.tertiary : mark?.color ?? grey;
    final empty = !day.inSession;
    final code = holiday
        ? 'H'
        : gone
        ? '→'
        : marks.isNotEmpty
        ? marks.map((m) => m.code).join(' ')
        : (day.future && !day.beforeJoining ? '' : '–');
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 3),
      child: AspectRatio(
        aspectRatio: 1,
        child: Container(
          key: Key('my_day_${ymd(day.date)}'),
          decoration: BoxDecoration(
            color: mark == null ? null : color.withValues(alpha: 0.15),
            border: Border.all(
              color: empty || (day.future && mark == null && !holiday && !gone) ? grey.withValues(alpha: 0.25) : color,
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
                    FittedBox(
                      fit: BoxFit.scaleDown,
                      child: marks.length > 1
                          ? Text.rich(
                              TextSpan(
                                children: [
                                  for (final (i, m) in marks.indexed)
                                    TextSpan(
                                      text: '${i > 0 ? ' ' : ''}${m.code}',
                                      style: TextStyle(color: m.mark.color),
                                    ),
                                ],
                                style: const TextStyle(fontWeight: FontWeight.w800, fontSize: 14),
                              ),
                            )
                          : Text(
                              code,
                              style: TextStyle(fontWeight: FontWeight.w800, fontSize: 15, color: color),
                            ),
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
