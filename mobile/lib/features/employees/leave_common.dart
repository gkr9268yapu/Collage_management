/// Leave of employees (Stage 16): what the pages of the employee, of HR and of who approves share.
library;

import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/admin_models.dart' show ymd;
import '../../data/assignment_models.dart' show niceDateTime;
import '../../data/attendance_models.dart';
import '../../data/employee_models.dart';
import '../../data/employee_repository.dart';
import '../../data/grade_models.dart' show num2;
import '../admin/admin_common.dart';
import '../auth/auth_controller.dart' show apiClientProvider;
import '../home/home_providers.dart' show homeCardProvider;
import '../office/office_common.dart' show NoteBox, sentence;
import '../office/soft.dart';
import '../timetable/timetable_common.dart' show substituteColor;
import '../timetable/timetable_providers.dart' show forgetTimetable;

final employeeRepositoryProvider = Provider<EmployeeRepository>(
  (ref) => EmployeeRepository(ref.read(apiClientProvider)),
);
final myLeaveProvider = FutureProvider.autoDispose<LeaveList>((ref) => ref.read(employeeRepositoryProvider).myLeave());
final myWorkProvider = FutureProvider.autoDispose<MyWork>((ref) => ref.read(employeeRepositoryProvider).myWork());
final leaveBoardProvider = FutureProvider.autoDispose<LeaveBoard>(
  (ref) => ref.read(employeeRepositoryProvider).board(),
);
final leaveOfProvider = FutureProvider.autoDispose.family<LeaveList, int>(
  (ref, id) => ref.read(employeeRepositoryProvider).leaveOf(id),
);
final leaveProvider = FutureProvider.autoDispose.family<Leave, ({int id, bool approvals})>(
  (ref, k) => ref.read(employeeRepositoryProvider).leave(k.id, approvals: k.approvals),
);

/// The leaves that wait for the founder or management: the card on Home.
final leaveWaitingProvider = FutureProvider.autoDispose<List<Leave>>(
  (ref) => ref.read(employeeRepositoryProvider).leaves(approvals: true, answered: false),
);
final employeeProvider = FutureProvider.autoDispose.family<EmployeeFull, int>(
  (ref, id) => ref.read(employeeRepositoryProvider).employee(id),
);
final employeeChoicesProvider = FutureProvider.autoDispose<EmployeeChoices>(
  (ref) => ref.read(employeeRepositoryProvider).choices(),
);

/// After any change of a leave: ask the server again.
void forgetLeave(WidgetRef ref) {
  ref.invalidate(myLeaveProvider);
  ref.invalidate(leaveBoardProvider);
  ref.invalidate(leaveOfProvider);
  ref.invalidate(leaveProvider);
  ref.invalidate(leaveWaitingProvider);
  ref.invalidate(homeCardProvider);
  forgetTimetable(ref);
}

String? orNull(String text) => text.trim().isEmpty ? null : text.trim();
String many(int n, String one, [String? more]) => '$n ${n == 1 ? one : more ?? '${one}s'}';

class LeaveTag extends StatelessWidget {
  const LeaveTag(this.l, {super.key});
  final Leave l;

  @override
  Widget build(BuildContext context) => Tag(
    l.statusText,
    color: switch (l.status) {
      'approved' => substituteColor(context),
      'refused' => Theme.of(context).colorScheme.error,
      'taken_back' => Theme.of(context).colorScheme.outline,
      _ => Theme.of(context).brightness == Brightness.dark ? const Color(0xFFFFB74D) : const Color(0xFF8A5200),
    },
  );
}

/// The days of a leave year: what there is, what is used, and what is left.
class BalanceCard extends StatelessWidget {
  const BalanceCard(this.b, {super.key});
  final LeaveBalance b;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    Widget number(String name, double value, [String? more]) => Expanded(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(num2(value), style: s.heading.copyWith(fontSize: 24)),
          Text(name, style: s.small),
          if (more != null) Text(more, style: s.small),
        ],
      ),
    );
    return SoftCard(
      key: const Key('leave_balance'),
      title: 'Paid leave days',
      sub: '${niceDate(b.first)} to ${niceDate(b.last)}',
      children: [
        const SizedBox(height: 14),
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          spacing: 12,
          children: [
            number('This year', b.paid),
            number('Used', b.paidUsed, b.paidWaiting > 0 ? '+ ${num2(b.paidWaiting)} waiting' : null),
            number('Left', b.paidLeft),
          ],
        ),
        const SizedBox(height: 12),
        SoftBar(b.paid == 0 ? 0 : b.paidUsed / b.paid, color: s.blue),
        const SizedBox(height: 12),
        Text(
          [
            b.sick > 0
                ? 'Sick days left: ${num2(b.sickLeft)} of ${num2(b.sick)}.'
                : 'Sick days are a part of the paid days.',
            if (b.unpaid > 0) 'With deduction this year: ${num2(b.unpaid)}.',
          ].join(' '),
          style: s.small,
        ),
      ],
    );
  }
}

/// A name and its value, one under the other.
class FactRow extends StatelessWidget {
  const FactRow(this.label, this.value, {super.key, this.strong = false});
  final String label;
  final String value;
  final bool strong;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    return Padding(
      padding: const EdgeInsets.only(top: 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(label, style: s.small),
          Text(value, style: strong ? s.text.copyWith(fontWeight: FontWeight.w700) : s.text),
        ],
      ),
    );
  }
}

/// Everything about one leave, for HR and for who approves.
List<Widget> leaveFacts(Leave l) => [
  FactRow('Days', '${l.dates}\n${l.daysText}'),
  FactRow('Reason', l.reason),
  if (!l.partTime && l.askedKind != null) FactRow('Asked for', leaveKinds[l.askedKind]!),
  for (final b in l.balances)
    FactRow(
      l.balances.length > 1 ? 'Paid days, year from ${dayMonth(b.first)}' : 'Paid days this year',
      '${num2(b.paidUsed)} used of ${num2(b.paid)}, ${num2(b.paidLeft)} left'
      '${b.paidWaiting > 0 ? ', ${num2(b.paidWaiting)} more wait for approval' : ''}',
    ),
  if (l.status != 'waiting' && !l.partTime && l.split.text.isNotEmpty)
    FactRow(l.status == 'sent' ? 'HR proposes' : 'Decided', l.split.text, strong: true),
  if (l.extraReason != null) FactRow('More paid days than allowed, because', l.extraReason!),
  if (l.askedBy != null) FactRow('Written by', '${l.askedBy}, for the employee'),
  if (l.checkedBy != null)
    FactRow('Checked by', '${l.checkedBy}, ${niceDateTime(l.checkedAt!)}${l.note == null ? '' : '\n${l.note}'}'),
  if (l.answeredAt != null)
    FactRow(
      'Answer',
      '${l.statusText} by ${l.answeredBy}, ${niceDateTime(l.answeredAt!)}${l.answer == null ? '' : '\n${l.answer}'}',
    ),
];

/// Choose the kind. Below each one: what it means for these days.
class KindRadios extends StatelessWidget {
  const KindRadios({super.key, required this.plans, required this.value, required this.onChanged, this.asked});
  final List<LeavePlan> plans;
  final String? value;
  final ValueChanged<String> onChanged;
  final String? asked;

  @override
  Widget build(BuildContext context) => RadioGroup<String>(
    groupValue: value,
    onChanged: (v) => onChanged(v!),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const Text('Kind of leave', style: TextStyle(fontWeight: FontWeight.w700)),
        for (final p in plans)
          RadioListTile(
            key: Key('kind_${p.kind}'),
            value: p.kind,
            contentPadding: EdgeInsets.zero,
            title: Text(leaveKinds[p.kind]!),
            subtitle: switch ([
              if (p.kind == asked) 'Asked for this',
              if (p.kind != 'unpaid' && !p.enough) p.none ? 'No paid days are left' : p.days.text,
            ]) {
              [] => null,
              final list => Text(list.join('. ')),
            },
          ),
      ],
    ),
  );
}

/// The days of a form: whole days, or half of one.
class DayPicker extends StatelessWidget {
  const DayPicker({
    super.key,
    required this.first,
    required this.last,
    required this.part,
    required this.onChanged,
    this.enabled = true,
  });
  final DateTime first, last;
  final String part;
  final bool enabled;
  final void Function(DateTime first, DateTime last, String part) onChanged;

  Future<void> _pick(BuildContext context, {required bool start}) async {
    final v = await showDatePicker(
      context: context,
      initialDate: start ? first : last,
      firstDate: start ? DateTime(first.year - 1) : first,
      lastDate: DateTime(first.year + 2),
    );
    if (v == null) return;
    start ? onChanged(v, last.isBefore(v) ? v : last, part) : onChanged(first, v, part);
  }

  @override
  Widget build(BuildContext context) {
    Widget day(String key, String label, DateTime value, {required bool start}) => ListTile(
      key: Key(key),
      contentPadding: EdgeInsets.zero,
      leading: const Icon(Icons.event),
      title: Text(label),
      subtitle: Text(niceDate(value), style: Theme.of(context).textTheme.bodyLarge),
      trailing: const Icon(Icons.edit_calendar),
      onTap: enabled ? () => _pick(context, start: start) : null,
    );
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        SegmentedButton<String>(
          key: const Key('leave_part'),
          showSelectedIcon: false,
          expandedInsets: EdgeInsets.zero,
          segments: const [
            ButtonSegment(value: 'day', label: Text('Whole days')),
            ButtonSegment(value: 'first', label: Text('First half')),
            ButtonSegment(value: 'second', label: Text('Second half')),
          ],
          selected: {part},
          onSelectionChanged: enabled ? (v) => onChanged(first, last, v.single) : null,
        ),
        day('leave_first', part == 'day' ? 'First day' : 'Day', first, start: true),
        if (part == 'day') day('leave_last', 'Last day', last, start: false),
      ],
    );
  }
}

Map<String, Object?> daysBody(DateTime first, DateTime last, String part) => {
  'first_day': ymd(first),
  'last_day': ymd(part == 'day' ? last : first),
  'part': part,
};

/// Ask for leave. With [employee] HR writes it for somebody, and it goes straight to the approval.
class LeaveFormScreen extends ConsumerStatefulWidget {
  const LeaveFormScreen({super.key, this.employee, required this.partTime});
  final Who? employee;
  final bool partTime;

  @override
  ConsumerState<LeaveFormScreen> createState() => _LeaveFormScreenState();
}

class _LeaveFormScreenState extends ConsumerState<LeaveFormScreen> {
  final _reason = TextEditingController(), _extra = TextEditingController(), _note = TextEditingController();
  late DateTime _first = _today, _last = _today;
  String _part = 'day';
  String? _kind;
  LeaveCount? _count;
  String? _problem;
  bool _sending = false;
  int _asked = 0;
  Timer? _timer;

  static DateTime get _today => DateUtils.dateOnly(DateTime.now());
  bool get _forOther => widget.employee != null;
  LeavePlan? get _plan => _count?.plans.where((p) => p.kind == _kind).firstOrNull;
  bool get _short => _plan != null && !_plan!.enough;

  @override
  void initState() {
    super.initState();
    _ask();
  }

  @override
  void dispose() {
    _timer?.cancel();
    _reason.dispose();
    _extra.dispose();
    _note.dispose();
    super.dispose();
  }

  void _setDays(DateTime first, DateTime last, String part) {
    setState(() {
      _first = first;
      _last = last;
      _part = part;
      _count = null;
      _problem = null;
    });
    _timer?.cancel();
    _timer = Timer(const Duration(milliseconds: 250), _ask);
  }

  Future<void> _ask() async {
    final mine = ++_asked;
    try {
      final c = await ref.read(employeeRepositoryProvider).count(widget.employee?.id, daysBody(_first, _last, _part));
      if (mounted && mine == _asked) setState(() => _count = c);
    } catch (e) {
      if (mounted && mine == _asked) setState(() => _problem = errorText(e));
    }
  }

  Future<void> _send() async {
    if (!widget.partTime && _kind == null) return showMessage(context, 'Choose the kind of leave');
    if (_reason.text.trim().length < 3) return showMessage(context, 'Write the reason');
    setState(() => _sending = true);
    final done = await attempt(context, () async {
      await ref.read(employeeRepositoryProvider).send({
        ...daysBody(_first, _last, _part),
        'kind': widget.partTime ? null : _kind,
        'reason': _reason.text.trim(),
        if (widget.employee case final e?) ...{
          'employee_id': e.id,
          'extra_reason': _short ? orNull(_extra.text) : null,
          'note': orNull(_note.text),
        },
      });
      return true;
    });
    if (!mounted) return;
    setState(() => _sending = false);
    if (done != true) return;
    forgetLeave(ref);
    showMessage(context, _forOther ? 'Sent for approval' : 'Sent. You get a notification when it is answered');
    Navigator.pop(context, true);
  }

  Widget _box(String key, TextEditingController text, String label, {String? help, int lines = 1, int max = 500}) =>
      Padding(
        padding: const EdgeInsets.only(top: 16),
        child: TextField(
          key: Key(key),
          controller: text,
          minLines: lines,
          maxLines: lines + 3,
          maxLength: max,
          textCapitalization: TextCapitalization.sentences,
          decoration: InputDecoration(labelText: label, helperText: help, helperMaxLines: 3, counterText: ''),
        ),
      );

  @override
  Widget build(BuildContext context) {
    final c = _count;
    return Scaffold(
      appBar: AppBar(title: Text(_forOther ? 'Write a leave' : 'Ask for leave')),
      body: ListView(
        key: const Key('leave_form'),
        padding: const EdgeInsets.all(16),
        children: [
          Text(
            _forOther
                ? 'For ${widget.employee!.fullName}. It goes straight to the founder and management.'
                : 'First HR checks it, then the founder or management answers.',
          ),
          const SizedBox(height: 16),
          DayPicker(first: _first, last: _last, part: _part, onChanged: _setDays, enabled: !_sending),
          const SizedBox(height: 8),
          if (_problem != null)
            NoteBox([sentence(_problem!)], warning: true)
          else if (c?.problem != null)
            NoteBox([sentence(c!.problem!)], warning: true)
          else
            NoteBox(key: const Key('leave_count'), [
              c == null
                  ? 'Counting the days…'
                  : '${leaveDates(_first, _part == 'day' ? _last : _first, _part, short: true)}: ${leaveDays(c.days)}. '
                        'Free days and holidays are not counted.'
                        '${c.classes > 0 ? ' ${many(c.classes, 'class needs', 'classes need')} another teacher.' : ''}'
                        '${c.late ? ' The first day is over, so it is marked “Sent late”.' : ''}',
            ]),
          if (c != null && c.plans.isNotEmpty) ...[
            const SizedBox(height: 20),
            KindRadios(plans: c.plans, value: _kind, onChanged: (v) => setState(() => _kind = v)),
          ],
          if (_short && !_forOther)
            NoteBox([
              'Your paid days are not enough. ${_plan!.days.text}, if HR does not decide otherwise.',
            ], warning: true),
          if (_short && _forOther)
            _box(
              'leave_extra',
              _extra,
              'Reason to allow more paid days',
              help: 'Empty: ${_plan!.days.text}. The person who approves sees this reason',
            ),
          _box(
            'leave_reason',
            _reason,
            'Reason',
            lines: 3,
            max: 1000,
            help: _forOther ? null : 'HR and the person who approves read it. The admin and your students don’t.',
          ),
          if (_forOther) _box('leave_note', _note, 'Note for the person who approves (optional)'),
          const SizedBox(height: 20),
          FilledButton(
            key: const Key('leave_send'),
            onPressed: _sending || c == null || c.problem != null ? null : _send,
            child: _sending
                ? const SizedBox.square(dimension: 18, child: CircularProgressIndicator(strokeWidth: 2))
                : Text(_forOther ? 'Send for approval' : 'Send'),
          ),
        ],
      ),
    );
  }
}

/// My leave: the days that are left, everything I asked for, and the button to ask. Everybody who works here.
class MyLeaveScreen extends ConsumerWidget {
  const MyLeaveScreen({super.key});

  Future<void> _takeBack(BuildContext context, WidgetRef ref, Leave l) async {
    final yes = await confirm(
      context,
      title: 'Take this leave back?',
      message:
          '${l.dates}. You work on these days then${l.isTeacher ? ', and you teach your classes yourself' : ''}. '
          'You can ask again later.',
      yes: 'Take back',
    );
    if (!yes || !context.mounted) return;
    final done = await attempt(context, () async {
      await ref.read(employeeRepositoryProvider).takeBack(l.id);
      return true;
    });
    forgetLeave(ref); // also when it failed: it may be answered by now
    if (done == true && context.mounted) showMessage(context, 'Taken back');
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = Soft.of(context);
    final value = ref.watch(myLeaveProvider);
    final d = value.value;
    return Scaffold(
      backgroundColor: s.page,
      appBar: AppBar(backgroundColor: s.page, title: const Text('My leave')),
      floatingActionButton: d == null || d.whyNotAsk != null
          ? null
          : FloatingActionButton.extended(
              key: const Key('ask_leave'),
              icon: const Icon(Icons.add),
              label: const Text('Ask for leave'),
              onPressed: () =>
                  Navigator.of(context)
                      .push(MaterialPageRoute<void>(builder: (_) => LeaveFormScreen(partTime: d.partTime))),
            ),
      body: AsyncView<LeaveList>(
        value: value,
        onRetry: () => ref.invalidate(myLeaveProvider),
        data: (d) => RefreshIndicator(
          onRefresh: () => ref.refresh(myLeaveProvider.future),
          child: ListView(
            key: const Key('my_leave'),
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(softGap, 4, softGap, 96),
            children: [
              if (d.balance != null)
                BalanceCard(d.balance!)
              else if (d.partTime)
                const NoteBox([
                  'You work part time and are paid per class. A class that you do not teach is not paid, so there are '
                      'no paid leave days.',
                ]),
              if (d.leaves.isEmpty) const EmptyNote('You have not asked for leave yet.'),
              for (final l in d.leaves) ...[const SizedBox(height: softGap), _card(context, ref, s, l)],
            ],
          ),
        ),
      ),
    );
  }

  Widget _card(BuildContext context, WidgetRef ref, Soft s, Leave l) => SoftCard(
    key: Key('leave_${l.id}'),
    children: [
      Text(l.dates, style: s.heading),
      const SizedBox(height: 6),
      Wrap(
        spacing: 4,
        runSpacing: 4,
        children: [
          LeaveTag(l),
          if (l.sentLate) Tag('Sent late', color: s.mute),
        ],
      ),
      const SizedBox(height: 8),
      Text('${l.daysText}. ${l.kindText}', style: s.text),
      Text('${l.askedBy == null ? 'Sent' : 'Written by ${l.askedBy}'}: ${niceDateTime(l.askedAt)}', style: s.small),
      const SizedBox(height: 8),
      Text(l.reason, style: s.text),
      if (l.kind != null && l.askedKind != null && l.kind != l.askedKind) ...[
        const SizedBox(height: 8),
        Text(
          'You asked for: ${leaveKinds[l.askedKind]!.toLowerCase()}. HR changed it to: '
          '${leaveKinds[l.kind]!.toLowerCase()}.',
          style: s.small,
        ),
      ],
      if (l.answeredAt != null) ...[
        const SizedBox(height: 12),
        NoteBox([
          'Answer of ${l.answeredBy}: ${l.answer ?? (l.status == 'approved' ? 'it is approved.' : 'no text was written.')}',
        ], warning: l.status == 'refused'),
      ],
      if (l.mayTakeBack)
        Align(
          alignment: Alignment.centerRight,
          child: TextButton(
            key: Key('take_back_${l.id}'),
            onPressed: () => _takeBack(context, ref, l),
            child: const Text('Take back'),
          ),
        ),
    ],
  );
}
