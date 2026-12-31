/// Arrival times (Stage 17): what the pages of the employee and of HR share, the windows to write a time, and My times.
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/admin_models.dart' show ymd;
import '../../data/attendance_models.dart' show niceDate, shortDay;
import '../../data/employee_models.dart' show Who;
import '../../data/grade_models.dart' show num2;
import '../../data/time_models.dart';
import '../admin/admin_common.dart';
import '../office/office_common.dart' show NoteBox;
import '../office/soft.dart';
import '../timetable/timetable_common.dart' show SoftPage, substituteColor;
import 'leave_common.dart' show FactRow, employeeRepositoryProvider, many;

final myTimesProvider = FutureProvider.autoDispose.family<MonthTimes, DateTime?>(
  (ref, month) => ref.read(employeeRepositoryProvider).myTimes(month),
);
final timesOfProvider = FutureProvider.autoDispose.family<MonthTimes, ({int id, DateTime? month})>(
  (ref, k) => ref.read(employeeRepositoryProvider).timesOf(k.id, k.month),
);
final todayProvider = FutureProvider.autoDispose<TodayPage>((ref) => ref.read(employeeRepositoryProvider).today());
final missingProvider = FutureProvider.autoDispose.family<MissingPage, DateTime?>(
  (ref, month) => ref.read(employeeRepositoryProvider).missing(month),
);

/// After any change of a time: ask the server again.
void forgetTimes(WidgetRef ref) {
  ref.invalidate(myTimesProvider);
  ref.invalidate(timesOfProvider);
  ref.invalidate(todayProvider);
  ref.invalidate(missingProvider);
}

/// Does it, says [done], and asks the server again, also when it failed: somebody else may have answered.
Future<bool> runTime(BuildContext context, WidgetRef ref, Future<void> Function() action, String done) async {
  final ok = await attempt(context, () async {
    await action();
    return true;
  });
  forgetTimes(ref);
  if (ok == true && context.mounted) showMessage(context, done);
  return ok == true;
}

Color warnColor(BuildContext context) =>
    Theme.of(context).brightness == Brightness.dark ? const Color(0xFFFFB74D) : const Color(0xFF8A5200);

/// Tags in a row, without the space that a [Tag] has on its left.
class Tags extends StatelessWidget {
  const Tags(this.tags, {super.key});
  final List<Widget> tags;

  @override
  Widget build(BuildContext context) => Transform.translate(
    offset: const Offset(-4, 0),
    child: Wrap(spacing: 2, runSpacing: 4, children: tags),
  );
}

/// What this day is, in one or two tags.
class DayTags extends StatelessWidget {
  const DayTags(this.d, {super.key});
  final StaffDay d;

  @override
  Widget build(BuildContext context) {
    final bad = Theme.of(context).colorScheme.error, grey = Soft.of(context).mute;
    final good = substituteColor(context), warn = warnColor(context);
    final (text, color) = switch (d.state) {
      'here' when d.late != null => (lateText(d.late!), warn),
      'here' => (d.starts == null ? 'Here' : 'On time', good),
      'open' => ('Not scanned yet', grey),
      'missing' => ('No scan', bad),
      'absent' => ('Was not here', bad),
      'leave' => ('On leave', null),
      'holiday' => (d.holiday ?? 'Holiday', grey),
      _ => ('Free day', grey),
    };
    return Tags([
      Tag(text, color: color),
      if (d.leave != null && d.state != 'leave') Tag(d.leave!),
      if (d.otherPhone) Tag('Other phone', color: warn),
      if (d.request?.waiting ?? false) Tag('Correction asked', color: warn),
    ]);
  }
}

/// "< January 2027 >"
class MonthArrows extends StatelessWidget {
  const MonthArrows({super.key, required this.month, required this.onMonth});
  final DateTime month;
  final ValueChanged<DateTime?> onMonth; // null = this month

  static const _names = [
    'January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', //
    'December',
  ];

  @override
  Widget build(BuildContext context) {
    final now = DateTime.now(), last = !month.isBefore(DateTime(now.year, now.month));
    void go(int by) => onMonth(DateTime(month.year, month.month + by));
    return Row(
      children: [
        IconButton(
          key: const Key('month_back'),
          tooltip: 'The month before',
          icon: const Icon(Icons.chevron_left),
          onPressed: () => go(-1),
        ),
        Expanded(
          child: Text(
            '${_names[month.month - 1]} ${month.year}',
            textAlign: TextAlign.center,
            style: Soft.of(context).heading,
          ),
        ),
        IconButton(
          key: const Key('month_next'),
          tooltip: 'The month after',
          icon: const Icon(Icons.chevron_right),
          onPressed: last ? null : () => go(1),
        ),
      ],
    );
  }
}

/// The numbers and the days of one month. [tools]: what can be done with a day.
List<Widget> monthOfTimes(
  BuildContext context,
  MonthTimes m, {
  required ValueChanged<DateTime?> onMonth,
  required List<Widget> Function(StaffDay d) tools,
}) {
  final s = Soft.of(context);
  final days = m.days.where((d) => d.shown).toList();
  Widget number(String name, String value) => SizedBox(
    width: 92,
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(value, style: s.heading.copyWith(fontSize: 22)),
        Text(name, style: s.small),
      ],
    ),
  );
  return [
    MonthArrows(month: m.month, onMonth: onMonth),
    const SizedBox(height: 8),
    SoftCard(
      key: const Key('times_total'),
      children: [
        Wrap(
          spacing: 8,
          runSpacing: 14,
          children: [
            number('Days here', '${m.here}'),
            number(m.late == 0 ? 'Late' : 'Late, ${m.lateMinutes} min', '${m.late}'),
            number('No scan', '${m.missing}'),
            number('Was not here', '${m.absent}'),
            number('On leave', num2(m.leave)),
          ],
        ),
        const SizedBox(height: 14),
        Text(
          [
            m.partTime
                ? 'Part time, paid per class. The scan is only a record, so there is no late mark.'
                : 'The work is from ${m.hours}. Up to ${many(m.allowed, 'minute')} later is still on time.',
            if (m.since == null)
              'Nobody has scanned at the college yet.'
            else if (m.since!.isAfter(m.month))
              'The college began to scan on ${niceDate(m.since!)}.',
          ].join(' '),
          style: s.small,
        ),
      ],
    ),
    const SizedBox(height: softGap),
    if (days.isEmpty)
      const EmptyNote('No working days in this month yet.')
    else
      SoftCard(
        children: [
          for (final (i, d) in days.indexed) ...[
            if (i > 0) Divider(height: 1, color: s.line),
            Padding(
              key: Key('day_${ymd(d.day)}'),
              padding: const EdgeInsets.symmetric(vertical: 12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Expanded(
                        child: Text(shortDay(d.day), style: s.text.copyWith(fontWeight: FontWeight.w700)),
                      ),
                      if (d.arrived != null)
                        Flexible(
                          child: Text(
                            '${clockOn(d.arrived, d.day)} to ${clockOn(d.left, d.day)}',
                            textAlign: TextAlign.end,
                            style: s.text,
                          ),
                        ),
                    ],
                  ),
                  const SizedBox(height: 4),
                  DayTags(d),
                  for (final note in d.notes) ...[const SizedBox(height: 4), Text(note, style: s.small)],
                  if (tools(d) case final list when list.isNotEmpty)
                    Align(
                      alignment: Alignment.centerRight,
                      child: Wrap(alignment: WrapAlignment.end, children: list),
                    ),
                ],
              ),
            ),
          ],
        ],
      ),
  ];
}

// =====================================================================
// Writing a time
// =====================================================================
String _hm(TimeOfDay t) => '${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}';
TimeOfDay? _timeOf(DateTime? t) => t == null ? null : TimeOfDay.fromDateTime(t);
TimeOfDay? timeFrom(String? text) =>
    text == null ? null : TimeOfDay(hour: int.parse(text.substring(0, 2)), minute: int.parse(text.substring(3, 5)));

/// One time, chosen on the clock of the phone, always from 0 to 24 hours.
class ClockTile extends StatelessWidget {
  const ClockTile(this.label, this.value, {super.key, required this.onChanged, this.empty, this.clears = false});
  final String label;
  final String? value; // "10:00"
  final String? empty; // what stands there without a time
  final bool clears;
  final ValueChanged<String?>? onChanged;

  @override
  Widget build(BuildContext context) => ListTile(
    contentPadding: EdgeInsets.zero,
    leading: const Icon(Icons.schedule),
    title: Text(label),
    subtitle: Text(value ?? empty ?? 'Choose the time', style: Theme.of(context).textTheme.bodyLarge),
    trailing: clears && value != null
        ? IconButton(
            tooltip: 'Leave it empty',
            icon: const Icon(Icons.close),
            onPressed: onChanged == null ? null : () => onChanged!(null),
          )
        : const Icon(Icons.edit_outlined),
    onTap: onChanged == null
        ? null
        : () async {
            final t = await showTimePicker(
              context: context,
              initialTime: timeFrom(value) ?? TimeOfDay.now(),
              builder: (context, child) =>
                  MediaQuery(data: MediaQuery.of(context).copyWith(alwaysUse24HourFormat: true), child: child!),
            );
            if (t != null) onChanged!(_hm(t));
          },
  );
}

/// The employee: "I forgot to scan" ([who] is null). HR: writes the times of somebody, or that they were not here.
class TimeFormScreen extends ConsumerStatefulWidget {
  const TimeFormScreen({
    super.key,
    this.who,
    this.day,
    this.arrived,
    this.left,
    this.starts,
    this.request,
    this.over = false,
  });
  final Who? who;
  final DateTime? day; // null = the employee chooses it
  final DateTime? arrived, left;
  final String? starts; // stands in the box when there is no time yet
  final TimeRequest? request;
  final bool over; // a day that is over can also be "was not here"

  @override
  ConsumerState<TimeFormScreen> createState() => _TimeFormScreenState();
}

class _TimeFormScreenState extends ConsumerState<TimeFormScreen> {
  final _reason = TextEditingController();
  TimeRequest? get _asked => (widget.request?.waiting ?? false) ? widget.request : null;
  late DateTime _day = widget.day ?? DateUtils.dateOnly(DateTime.now());
  late String? _arrived = switch (_timeOf(_asked?.arrived ?? widget.arrived)) {
    final t? => _hm(t),
    _ => widget.starts,
  };
  late String? _left = switch (_timeOf(_asked?.left ?? widget.left)) {
    final t? => _hm(t),
    _ => null,
  };
  bool _absent = false, _saving = false;

  @override
  void dispose() {
    _reason.dispose();
    super.dispose();
  }

  Future<void> _pickDay() async {
    final now = DateTime.now();
    final v = await showDatePicker(
      context: context,
      initialDate: _day,
      firstDate: DateTime(now.year - 1, now.month, now.day),
      lastDate: now,
    );
    if (v != null) setState(() => _day = v);
  }

  Future<void> _save() async {
    if (!_absent && _arrived == null) return showMessage(context, 'Choose the time of arrival');
    if (_reason.text.trim().length < 3) return showMessage(context, 'Write the reason');
    setState(() => _saving = true);
    final repo = ref.read(employeeRepositoryProvider), who = widget.who;
    final body = {
      if (_absent) 'absent': true else ...{'arrived': _arrived, 'left': _left},
      'reason': _reason.text.trim(),
    };
    final done = await runTime(
      context,
      ref,
      () => who == null ? repo.askTime({'day': ymd(_day), ...body}) : repo.correctTime(who.id, _day, body),
      who == null ? 'Sent. You get a notification when it is answered' : 'Saved. ${who.fullName} gets a notification',
    );
    if (!mounted) return;
    setState(() => _saving = false);
    if (done) Navigator.pop(context, true);
  }

  @override
  Widget build(BuildContext context) {
    final who = widget.who, asked = _asked;
    return Scaffold(
      appBar: AppBar(title: Text(who == null ? 'I forgot to scan' : 'Write the time')),
      body: ListView(
        key: const Key('time_form'),
        padding: const EdgeInsets.all(16),
        children: [
          Text(
            who == null
                ? 'The time counts as soon as it is confirmed.'
                : '${who.fullName}, ${niceDate(_day)}. The person gets a notification and sees the reason. You can take '
                      'it back later.',
          ),
          const SizedBox(height: 12),
          if (asked != null) ...[
            NoteBox(['Asked for ${asked.text}: ${asked.reason}']),
            const SizedBox(height: 8),
          ],
          if (who == null)
            ListTile(
              key: const Key('time_day'),
              contentPadding: EdgeInsets.zero,
              leading: const Icon(Icons.event),
              title: const Text('Day'),
              subtitle: Text(niceDate(_day), style: Theme.of(context).textTheme.bodyLarge),
              trailing: widget.day == null ? const Icon(Icons.edit_calendar) : null,
              onTap: widget.day == null && !_saving ? _pickDay : null,
            ),
          if (widget.over)
            SwitchListTile(
              key: const Key('time_absent'),
              contentPadding: EdgeInsets.zero,
              title: const Text('This person was not here'),
              value: _absent,
              onChanged: _saving ? null : (v) => setState(() => _absent = v),
            ),
          if (!_absent) ...[
            ClockTile(
              key: const Key('time_arrived'),
              'Arrived',
              _arrived,
              onChanged: _saving ? null : (v) => setState(() => _arrived = v),
            ),
            ClockTile(
              key: const Key('time_left'),
              'Left',
              _left,
              empty: 'You can leave it empty',
              clears: true,
              onChanged: _saving ? null : (v) => setState(() => _left = v),
            ),
          ],
          const SizedBox(height: 12),
          TextField(
            key: const Key('time_reason'),
            controller: _reason,
            minLines: 2,
            maxLines: 5,
            maxLength: 500,
            textCapitalization: TextCapitalization.sentences,
            decoration: InputDecoration(
              labelText: 'Reason',
              helperText: who == null
                  ? 'For example: the phone was empty'
                  : _absent
                  ? 'For example: called, was ill, and did not ask for leave'
                  : 'For example: the phone was empty, seen at the door',
              helperMaxLines: 2,
              counterText: '',
            ),
          ),
          const SizedBox(height: 20),
          FilledButton(
            key: const Key('time_save'),
            onPressed: _saving ? null : _save,
            child: Text(who == null ? 'Send' : 'Save'),
          ),
        ],
      ),
    );
  }
}

// =====================================================================
// My times
// =====================================================================
/// When I arrived and left, one month at a time. Everybody who works here.
class MyTimesScreen extends ConsumerStatefulWidget {
  const MyTimesScreen({super.key, this.month});
  final DateTime? month; // null = this month

  @override
  ConsumerState<MyTimesScreen> createState() => _MyTimesScreenState();
}

class _MyTimesScreenState extends ConsumerState<MyTimesScreen> {
  late DateTime? _month = widget.month;

  void _forgot([StaffDay? d]) => Navigator.of(context).push(
    MaterialPageRoute<void>(
      builder: (_) => TimeFormScreen(day: d?.day, arrived: d?.arrived, left: d?.left, starts: d?.starts),
    ),
  );

  @override
  Widget build(BuildContext context) {
    final provider = myTimesProvider(_month);
    return SoftPage(
      title: 'My times',
      body: AsyncView<MonthTimes>(
        value: ref.watch(provider),
        onRetry: () => ref.invalidate(provider),
        data: (m) => RefreshIndicator(
          onRefresh: () => ref.refresh(provider.future),
          child: ListView(
            key: const Key('my_times'),
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(softGap, 4, softGap, softGap),
            children: [
              if (m.today case final d?)
                SoftCard(
                  key: const Key('times_today'),
                  title: 'Today',
                  children: [
                    Row(
                      spacing: 12,
                      children: [
                        Expanded(child: FactRow('Arrived', clockOn(d.arrived, d.day), strong: true)),
                        Expanded(child: FactRow('Left', clockOn(d.left, d.day), strong: true)),
                      ],
                    ),
                    const SizedBox(height: 10),
                    DayTags(d),
                    const SizedBox(height: 14),
                    FilledButton.icon(
                      key: const Key('times_scan'),
                      icon: const Icon(Icons.qr_code_scanner),
                      label: const Text('Scan'),
                      onPressed: () => context.push('/scan'),
                    ),
                    const SizedBox(height: 8),
                    OutlinedButton(
                      key: const Key('times_forgot'),
                      onPressed: _forgot,
                      child: const Text('I forgot to scan'),
                    ),
                  ],
                )
              else if (m.whyNotScan != null)
                NoteBox([m.whyNotScan!]),
              const SizedBox(height: 8),
              ...monthOfTimes(
                context,
                m,
                onMonth: (v) => setState(() => _month = v),
                tools: (d) => [
                  if (d.request?.waiting ?? false)
                    TextButton(
                      key: Key('time_back_${d.request!.id}'),
                      onPressed: () => runTime(
                        context,
                        ref,
                        () => ref.read(employeeRepositoryProvider).takeTimeBack(d.request!.id),
                        'Taken back',
                      ),
                      child: const Text('Take back'),
                    )
                  else if (d.mayAsk && (d.state == 'missing' || d.late != null || d.state == 'here' && d.left == null))
                    TextButton(
                      key: Key('time_ask_${ymd(d.day)}'),
                      onPressed: () => _forgot(d),
                      child: const Text('Correct'),
                    ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}
