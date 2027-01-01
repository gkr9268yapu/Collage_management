/// The page Leave of HR (the founder looks), and the leave of employees on the page Approvals (Stage 16).
library;

import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/attendance_models.dart' show shortDay;
import '../../data/employee_models.dart';
import '../../data/employee_repository.dart';
import '../../data/grade_models.dart' show num2;
import '../admin/admin_common.dart';
import '../auth/auth_controller.dart';
import '../office/office_common.dart' show NoteBox, askForm;
import '../office/soft.dart';
import '../profile/person_avatar.dart';
import '../timetable/timetable_common.dart' show SoftPage;
import 'employees_screens.dart' show WhoScreen;
import 'leave_common.dart';

/// One leave in a list.
class LeaveRow extends StatelessWidget {
  const LeaveRow(this.l, {super.key, required this.onTap, this.sub, this.end});
  final Leave l;
  final VoidCallback onTap;
  final String? sub;
  final Widget? end;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context), who = l.employee;
    return InkWell(
      key: Key('leave_${l.id}'),
      borderRadius: BorderRadius.circular(12),
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 12),
        child: Row(
          children: [
            PersonAvatar(userId: who.id, name: who.fullName, photoId: who.photoId, radius: 20),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(who.fullName, style: s.text.copyWith(fontWeight: FontWeight.w700)),
                  Text('${l.shortDates}. ${l.daysText}', style: s.text.copyWith(fontSize: 14)),
                  Text(sub ?? l.kindText, style: s.small),
                ],
              ),
            ),
            const SizedBox(width: 8),
            end ?? Icon(Icons.chevron_right, color: s.mute),
          ],
        ),
      ),
    );
  }
}

/// White card with leaves.
Widget _leavesCard(BuildContext context, String title, List<Leave> list, String none, ValueChanged<Leave> open) {
  final s = Soft.of(context);
  return Padding(
    padding: const EdgeInsets.only(bottom: softGap),
    child: SoftCard(
      title: title,
      count: list.length,
      sub: list.isEmpty ? none : null,
      children: [
        for (final (i, l) in list.indexed) ...[
          if (i > 0) Divider(height: 1, color: s.line),
          LeaveRow(l, onTap: () => open(l)),
        ],
      ],
    ),
  );
}

// =====================================================================
// HR
// =====================================================================
class HrLeaveScreen extends ConsumerStatefulWidget {
  const HrLeaveScreen({super.key});

  @override
  ConsumerState<HrLeaveScreen> createState() => _HrLeaveScreenState();
}

class _HrLeaveScreenState extends ConsumerState<HrLeaveScreen> {
  bool _answered = false;

  Future<void> _write() async {
    final who = await Navigator.of(context).push<Employee>(MaterialPageRoute(builder: (_) => const WhoScreen()));
    if (who == null || !mounted) return;
    await Navigator.of(context).push<bool>(
      MaterialPageRoute(
        builder: (_) => LeaveFormScreen(employee: who.who, partTime: who.partTime ?? false),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final auth = ref.watch(authControllerProvider);
    final hr = auth is LoggedIn && auth.user.isHr;
    void open(Leave l) => context.push('/office/leave/${l.id}');
    return SoftPage(
      title: 'Leave',
      actions: [
        if (hr)
          IconButton(
            key: const Key('write_leave'),
            tooltip: 'Write a leave for somebody',
            icon: const Icon(Icons.edit_calendar),
            onPressed: _write,
          ),
      ],
      body: Column(
        children: [
          _Switch(answered: _answered, first: 'Now', onChanged: (v) => setState(() => _answered = v)),
          Expanded(
            child: _answered
                ? const _LeaveList(key: ValueKey('hr_answered'), approvals: false, answered: true)
                : AsyncView<LeaveBoard>(
                    value: ref.watch(leaveBoardProvider),
                    onRetry: () => ref.invalidate(leaveBoardProvider),
                    data: (b) => RefreshIndicator(
                      onRefresh: () => ref.refresh(leaveBoardProvider.future),
                      child: ListView(
                        key: const Key('leave_board'),
                        physics: const AlwaysScrollableScrollPhysics(),
                        padding: const EdgeInsets.fromLTRB(softGap, 8, softGap, 0),
                        children: [
                          _leavesCard(context, 'Check these', b.check, 'Nothing to check.', open),
                          _leavesCard(context, 'On leave now', b.now, 'Nobody is on leave today.', open),
                          if (b.coming.isNotEmpty) _leavesCard(context, 'Approved, comes later', b.coming, '', open),
                          _leavesCard(
                            context,
                            'Waiting for approval',
                            b.sent,
                            'Nothing waits for the founder or management.',
                            open,
                          ),
                        ],
                      ),
                    ),
                  ),
          ),
        ],
      ),
    );
  }
}

class _Switch extends StatelessWidget {
  const _Switch({required this.answered, required this.first, required this.onChanged});
  final bool answered;
  final String first;
  final ValueChanged<bool> onChanged;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.fromLTRB(softGap, 0, softGap, 6),
    child: SegmentedButton<bool>(
      key: const Key('leave_answered'),
      showSelectedIcon: false,
      expandedInsets: EdgeInsets.zero,
      segments: [
        ButtonSegment(value: false, label: Text(first)),
        const ButtonSegment(value: true, label: Text('Answered')),
      ],
      selected: {answered},
      onSelectionChanged: (v) => onChanged(v.single),
    ),
  );
}

// =====================================================================
// The founder and management
// =====================================================================
/// On the page Approvals: requests of students, leave of employees, or salaries. Everybody sees only the kinds they
/// may answer; with one kind there is nothing to switch.
class ApprovalsSwitch extends ConsumerWidget {
  const ApprovalsSwitch(this.shown, {super.key});
  final String shown; // students / leave / salary

  static const _pages = {
    'students': '/office/approvals',
    'leave': '/office/leave-approvals',
    'salary': '/office/salary-approvals',
  };

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final auth = ref.watch(authControllerProvider);
    if (auth is! LoggedIn) return const SizedBox.shrink();
    final user = auth.user;
    final kinds = {
      if (user.answersRequests) 'students': 'Students',
      if (user.answersLeave) 'leave': 'Leave',
      if (user.answersSalaries) 'salary': 'Salaries',
    };
    if (kinds.length < 2) return const SizedBox.shrink();
    return Padding(
      padding: const EdgeInsets.fromLTRB(softGap, 12, softGap, 4),
      child: SegmentedButton<String>(
        key: const Key('approvals_kind'),
        showSelectedIcon: false,
        expandedInsets: EdgeInsets.zero,
        segments: [for (final k in kinds.entries) ButtonSegment(value: k.key, label: Text(k.value))],
        selected: {shown},
        onSelectionChanged: (v) => context.pushReplacement(_pages[v.single]!),
      ),
    );
  }
}

class LeaveApprovalsScreen extends StatefulWidget {
  const LeaveApprovalsScreen({super.key});

  @override
  State<LeaveApprovalsScreen> createState() => _LeaveApprovalsScreenState();
}

class _LeaveApprovalsScreenState extends State<LeaveApprovalsScreen> {
  bool _answered = false;

  @override
  Widget build(BuildContext context) => SoftPage(
    title: 'Approvals',
    body: Column(
      children: [
        const ApprovalsSwitch('leave'),
        const SizedBox(height: 8),
        _Switch(answered: _answered, first: 'Waiting', onChanged: (v) => setState(() => _answered = v)),
        Expanded(
          child: _LeaveList(key: ValueKey(_answered), approvals: true, answered: _answered),
        ),
      ],
    ),
  );
}

/// Leaves with a search, page by page.
class _LeaveList extends ConsumerStatefulWidget {
  const _LeaveList({super.key, required this.approvals, required this.answered});
  final bool approvals, answered;

  @override
  ConsumerState<_LeaveList> createState() => _LeaveListState();
}

class _LeaveListState extends ConsumerState<_LeaveList> {
  final _search = TextEditingController();
  Timer? _debounce;
  List<Leave> _items = const [];
  bool _loading = true, _more = false;
  Object? _error;
  int _request = 0; // ignores answers to old searches

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _search.dispose();
    super.dispose();
  }

  Future<void> _load({bool more = false}) async {
    final request = ++_request;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final page = await ref
          .read(employeeRepositoryProvider)
          .leaves(
            approvals: widget.approvals,
            answered: widget.answered,
            search: _search.text.trim(),
            offset: more ? _items.length : 0,
          );
      if (!mounted || request != _request) return;
      final known = {
        if (more)
          for (final l in _items) l.id,
      };
      setState(() {
        _items = [if (more) ..._items, ...page.where((l) => !known.contains(l.id))];
        _more = page.length == EmployeeRepository.pageSize;
        _loading = false;
      });
    } catch (e) {
      if (!mounted || request != _request) return;
      setState(() {
        _error = e;
        _loading = false;
      });
    }
  }

  @override
  Widget build(BuildContext context) => Column(
    children: [
      Padding(
        padding: const EdgeInsets.fromLTRB(softGap, 6, softGap, 10),
        child: TextField(
          key: const Key('leave_search'),
          controller: _search,
          onChanged: (_) {
            _debounce?.cancel();
            _debounce = Timer(const Duration(milliseconds: 400), _load);
          },
          decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Name or ID'),
        ),
      ),
      Expanded(child: _list()),
    ],
  );

  Widget _list() {
    if (_error != null) {
      return AsyncView<void>(
        value: AsyncError(_error!, StackTrace.empty),
        data: (_) => const SizedBox(),
        onRetry: _load,
      );
    }
    if (_items.isEmpty && _loading) return const Center(child: CircularProgressIndicator());
    final s = Soft.of(context);
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        key: const Key('leave_list'),
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(softGap, 0, softGap, softGap),
        children: [
          if (_items.isEmpty)
            EmptyNote(
              _search.text.trim().isNotEmpty
                  ? 'No leave matches.'
                  : widget.answered
                  ? 'Nothing answered yet.'
                  : 'No leave is waiting for an answer.',
            )
          else
            SoftCard(
              children: [
                for (final (i, l) in _items.indexed) ...[
                  if (i > 0) Divider(height: 1, color: s.line),
                  LeaveRow(
                    l,
                    sub: widget.answered
                        ? l.kindText
                        : '${l.kindText}\n${l.checkedBy == null ? 'It came directly' : 'Checked by ${l.checkedBy}'}',
                    end: widget.answered ? LeaveTag(l) : null,
                    onTap: () async {
                      await context.push('/office/${widget.approvals ? 'leave-approvals' : 'leave'}/${l.id}');
                      if (mounted) await _load(); // it may be answered now
                    },
                  ),
                ],
              ],
            ),
          if (_more)
            Center(
              child: TextButton(
                key: const Key('load_more'),
                onPressed: _loading ? null : () => _load(more: true),
                child: const Text('Show more'),
              ),
            ),
        ],
      ),
    );
  }
}

/// Home of who approves: what waits for the answer.
class LeaveWaitingCard extends ConsumerWidget {
  const LeaveWaitingCard({super.key});

  static const _shown = 3;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = Soft.of(context);
    final value = ref.watch(leaveWaitingProvider);
    final list = value.value ?? const <Leave>[];
    return SoftCard(
      key: const Key('leave_waiting'),
      title: 'Leave of employees',
      count: list.length,
      sub: value.hasError && !value.hasValue
          ? "Couldn't load the leaves. Pull down to try again."
          : !value.hasValue
          ? 'Loading…'
          : list.isEmpty
          ? 'No leave waits for an answer now.'
          : null,
      children: [
        for (final (i, l) in list.take(_shown).indexed) ...[
          if (i > 0) Divider(height: 1, color: s.line),
          LeaveRow(l, onTap: () => context.push('/office/leave-approvals/${l.id}')),
        ],
        if (list.length > _shown)
          Align(
            alignment: Alignment.centerLeft,
            child: TextButton(
              key: const Key('leave_all'),
              onPressed: () => context.push('/office/leave-approvals'),
              child: Text('See all ${list.length}'),
            ),
          ),
      ],
    );
  }
}

// =====================================================================
// One leave
// =====================================================================
class LeaveScreen extends ConsumerWidget {
  const LeaveScreen({super.key, required this.id, this.approvals = false});
  final int id;
  final bool approvals; // opened by who approves

  Future<void> _run(BuildContext context, WidgetRef ref, Future<void> Function() action, String done) async {
    final ok = await attempt(context, () async {
      await action();
      return true;
    });
    forgetLeave(ref); // also when it failed: somebody else may have answered
    if (ok == true && context.mounted) showMessage(context, done);
  }

  Future<void> _decide(BuildContext context, WidgetRef ref, Leave l, {required bool approve}) async {
    final open = l.classes.where((c) => c.substitute == null).length;
    final saved = await askForm(
      context,
      title: approve ? 'Approve this leave?' : 'Refuse this leave?',
      yes: approve ? 'Approve' : 'Refuse',
      intro: [
        '${l.employee.fullName}, ${l.dates}.',
        if (approve && l.split.text.isNotEmpty) '${l.split.text}.',
        if (approve && open > 0) 'The admin chooses a substitute for ${many(open, 'class', 'classes')}.',
      ].join(' '),
      boxes: [
        (
          key: 'answer',
          label: approve ? 'Message to the employee (optional)' : 'Why?',
          value: null,
          hint: approve ? null : 'The employee and HR read this',
          min: approve ? 0 : 1,
          max: 500,
          lines: 3,
        ),
      ],
      onSave: (typed) =>
          ref.read(employeeRepositoryProvider).decide(l.id, approve: approve, answer: orNull(typed['answer'] ?? '')),
    );
    forgetLeave(ref); // also after Cancel: somebody else may have answered
    if (saved && context.mounted) {
      showMessage(context, '${approve ? 'Approved' : 'Refused'}. ${l.employee.fullName} gets a notification');
    }
  }

  Future<void> _answerBack(BuildContext context, WidgetRef ref, Leave l) async {
    final stay = l.status == 'approved' && l.classes.any((c) => c.substitute != null);
    final yes = await confirm(
      context,
      title: 'Take your answer back?',
      message:
          'The leave of ${l.employee.fullName} waits for an answer again, and the paid days are counted again.'
          '${stay ? ' Substitutes who were chosen for it stay until you answer.' : ''}',
      yes: 'Take back',
    );
    if (!yes || !context.mounted) return;
    await _run(
      context,
      ref,
      () => ref.read(employeeRepositoryProvider).undo(l.id, approvals: true),
      'The answer is taken back. The leave waits again',
    );
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final key = (id: id, approvals: approvals);
    final auth = ref.watch(authControllerProvider);
    final opens = auth is LoggedIn && auth.user.seesEmployees;
    return SoftPage(
      title: approvals ? 'Approval' : 'Leave',
      body: AsyncView<Leave>(
        value: ref.watch(leaveProvider(key)),
        onRetry: () => ref.invalidate(leaveProvider(key)),
        data: (l) {
          final s = Soft.of(context), who = l.employee;
          return ListView(
            key: const Key('leave_page'),
            padding: const EdgeInsets.fromLTRB(softGap, 4, softGap, softGap),
            children: [
              SoftCard(
                children: [
                  InkWell(
                    key: const Key('leave_employee'),
                    borderRadius: BorderRadius.circular(12),
                    onTap: opens ? () => context.push('/office/employees/${who.id}') : null,
                    child: Row(
                      children: [
                        PersonAvatar(userId: who.id, name: who.fullName, photoId: who.photoId, radius: 24),
                        const SizedBox(width: 12),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            children: [
                              Text(who.fullName, style: s.heading),
                              Text(l.about, style: s.small),
                            ],
                          ),
                        ),
                        if (opens) Icon(Icons.chevron_right, color: s.mute),
                      ],
                    ),
                  ),
                  const SizedBox(height: 10),
                  Align(alignment: Alignment.centerLeft, child: LeaveTag(l)),
                  ...leaveFacts(l),
                  if (l.sentLate) ...[
                    const SizedBox(height: 14),
                    const NoteBox(['Sent late: the first day was already over.']),
                  ],
                  if (l.partTime) ...[
                    const SizedBox(height: 14),
                    const NoteBox([
                      'Part time, paid per class. A class that is not taught is not paid, so there is no deduction.',
                    ]),
                  ],
                ],
              ),
              for (final w in _tools(context, ref, l)) ...[const SizedBox(height: softGap), w],
              if (l.classes.isNotEmpty) ...[
                const SizedBox(height: softGap),
                SoftCard(
                  key: const Key('leave_classes'),
                  title: 'Classes on these days',
                  count: l.classes.length,
                  children: [
                    for (final c in l.classes)
                      FactRow(
                        '${shortDay(c.day)}${c.time.isEmpty ? '' : ', ${c.time}'}',
                        '${c.name}\n${c.substitute == null ? 'Needs a substitute' : '${c.substitute} takes it'}',
                      ),
                  ],
                ),
              ],
            ],
          );
        },
      ),
    );
  }

  List<Widget> _tools(BuildContext context, WidgetRef ref, Leave l) => [
    if (l.status == 'taken_back') const NoteBox(['This leave was taken back.']),
    if (!approvals) ...[
      if (l.mayCheck)
        _CheckIt(l, key: ValueKey('check_${l.id}'))
      else if (l.status == 'waiting')
        const NoteBox(['HR checks this first.']),
      if (l.mayUndoCheck)
        SoftCard(
          children: [
            Text(
              l.askedBy == null
                  ? 'You can take it back while nobody has answered, and check it again.'
                  : 'You can take it back while nobody has answered. It then goes away.',
            ),
            const SizedBox(height: 12),
            OutlinedButton(
              key: const Key('leave_undo'),
              onPressed: () => _run(
                context,
                ref,
                () => ref.read(employeeRepositoryProvider).undo(l.id, approvals: false),
                'Taken back. It is not waiting for approval any more',
              ),
              child: const Text('Undo: not for approval yet'),
            ),
          ],
        ),
    ] else ...[
      if (l.whyNotAnswer != null)
        NoteBox(['${l.whyNotAnswer}.'], warning: true)
      else if (l.mayAnswer)
        Row(
          spacing: 12,
          children: [
            Expanded(
              child: OutlinedButton(
                key: const Key('leave_refuse'),
                onPressed: () => _decide(context, ref, l, approve: false),
                child: const Text('Refuse'),
              ),
            ),
            Expanded(
              child: FilledButton(
                key: const Key('leave_approve'),
                onPressed: () => _decide(context, ref, l, approve: true),
                child: const Text('Approve'),
              ),
            ),
          ],
        ),
      if (l.mayUndoAnswer)
        SoftCard(
          children: [
            if (l.status == 'approved') ...[
              OutlinedButton(
                key: const Key('leave_days'),
                onPressed: () =>
                    Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => CorrectDaysScreen(l))),
                child: const Text('Correct the days'),
              ),
              const SizedBox(height: 8),
            ],
            OutlinedButton(
              key: const Key('leave_answer_back'),
              onPressed: () => _answerBack(context, ref, l),
              child: const Text('Take the answer back'),
            ),
          ],
        ),
    ],
  ];
}

/// HR chooses the kind and sends it on. HR does not refuse.
class _CheckIt extends ConsumerStatefulWidget {
  const _CheckIt(this.l, {super.key});
  final Leave l;

  @override
  ConsumerState<_CheckIt> createState() => _CheckItState();
}

class _CheckItState extends ConsumerState<_CheckIt> {
  final _extra = TextEditingController(), _note = TextEditingController();
  late String? _kind = _start;
  bool _sending = false;
  Leave get l => widget.l;

  LeavePlan? _of(String? kind) => l.plans.where((p) => p.kind == kind).firstOrNull;

  /// No paid days left: with deduction is chosen.
  String? get _start => l.partTime ? null : (_of(l.askedKind)?.none ?? false ? 'unpaid' : l.askedKind);

  @override
  void dispose() {
    _extra.dispose();
    _note.dispose();
    super.dispose();
  }

  Future<void> _send(bool short, bool none) async {
    if (none && _extra.text.trim().length < 3) return showMessage(context, 'Write why more paid days are allowed');
    setState(() => _sending = true);
    final done = await attempt(context, () async {
      await ref
          .read(employeeRepositoryProvider)
          .sendOn(l.id, kind: _kind, extraReason: short ? orNull(_extra.text) : null, note: orNull(_note.text));
      return true;
    });
    if (!mounted) return;
    setState(() => _sending = false);
    if (done == true) showMessage(context, 'Sent for approval');
    forgetLeave(ref);
  }

  @override
  Widget build(BuildContext context) {
    final plan = _of(_kind);
    final short = plan != null && !plan.enough && _kind != 'unpaid', none = short && plan.none;
    final b = l.balances.firstOrNull;
    final allowed = b == null ? '' : num2(_kind == 'sick' ? b.sick : b.paid);
    Widget box(String key, TextEditingController text, String label, [String? help]) => Padding(
      padding: const EdgeInsets.only(top: 16),
      child: TextField(
        key: Key(key),
        controller: text,
        minLines: 1,
        maxLines: 4,
        maxLength: 500,
        textCapitalization: TextCapitalization.sentences,
        decoration: InputDecoration(labelText: label, helperText: help, helperMaxLines: 3, counterText: ''),
      ),
    );
    return SoftCard(
      title: 'Check it',
      children: [
        const SizedBox(height: 10),
        if (l.plans.isNotEmpty)
          KindRadios(plans: l.plans, value: _kind, asked: l.askedKind, onChanged: (v) => setState(() => _kind = v)),
        if (short) ...[
          NoteBox([
            '${none ? 'All $allowed paid days are used.' : 'Not enough paid days are left: ${plan.days.text}.'} '
                'More paid days need a reason.',
          ], warning: true),
          box(
            'leave_extra',
            _extra,
            'Why more than $allowed paid days',
            '${none ? '' : 'Empty: ${plan.days.text}. '}The person who approves sees this reason',
          ),
        ],
        box('leave_note', _note, 'Note for the person who approves (optional)'),
        const SizedBox(height: 16),
        FilledButton(
          key: const Key('leave_send_on'),
          onPressed: _sending || !l.partTime && _kind == null ? null : () => _send(short, none),
          child: const Text('Send for approval'),
        ),
      ],
    );
  }
}

/// Somebody came back earlier, or was ill for longer. The server counts the days and gives the classes back.
class CorrectDaysScreen extends ConsumerStatefulWidget {
  const CorrectDaysScreen(this.l, {super.key});
  final Leave l;

  @override
  ConsumerState<CorrectDaysScreen> createState() => _CorrectDaysScreenState();
}

class _CorrectDaysScreenState extends ConsumerState<CorrectDaysScreen> {
  late DateTime _first = widget.l.firstDay, _last = widget.l.lastDay;
  late String _part = widget.l.part;
  bool _saving = false;

  Future<void> _save() async {
    setState(() => _saving = true);
    final done = await attempt(context, () async {
      await ref.read(employeeRepositoryProvider).correctDays(widget.l.id, daysBody(_first, _last, _part));
      return true;
    });
    if (!mounted) return;
    setState(() => _saving = false);
    if (done != true) return;
    forgetLeave(ref);
    showMessage(context, 'The days are corrected. ${widget.l.employee.fullName} gets a notification');
    Navigator.pop(context);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Correct the days')),
    body: ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Text('For example when ${widget.l.employee.fullName} came back earlier. The paid days are counted again.'),
        const SizedBox(height: 16),
        DayPicker(
          first: _first,
          last: _last,
          part: _part,
          enabled: !_saving,
          onChanged: (first, last, part) => setState(() {
            _first = first;
            _last = last;
            _part = part;
          }),
        ),
        const SizedBox(height: 16),
        FilledButton(
          key: const Key('save_days'),
          onPressed: _saving ? null : _save,
          child: const Text('Save the days'),
        ),
      ],
    ),
  );
}
