/// Arrival times for HR; the founder and management look, and correct the times of people in HR (Stage 17).
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/attendance_models.dart' show niceDate, shortDay;
import '../../data/employee_models.dart' show EmployeeFull, Who;
import '../../data/time_models.dart';
import '../admin/admin_common.dart';
import '../../data/assignment_models.dart' show niceDateTime;
import '../auth/auth_controller.dart';
import '../office/office_common.dart' show NoteBox, askForm;
import '../office/soft.dart';
import '../profile/person_avatar.dart';
import '../timetable/timetable_common.dart' show SoftPage, substituteColor;
import 'leave_common.dart' show employeeRepositoryProvider, many;
import 'times_common.dart';

/// The page of this employee, open on Times. Null for who may not open it.
VoidCallback? _opens(BuildContext context, WidgetRef ref, Who who) {
  final auth = ref.watch(authControllerProvider);
  if (auth is! LoggedIn || !auth.user.seesEmployees) return null;
  return () => context.push('/office/employees/${who.id}?tab=times');
}

bool _isOver(DateTime day) => day.isBefore(DateUtils.dateOnly(DateTime.now()));

void _write(BuildContext context, Who who, DateTime day, {TimeRequest? request, StaffDay? d, String? starts}) =>
    Navigator.of(context).push(
      MaterialPageRoute<void>(
        builder: (_) => TimeFormScreen(
          who: who,
          day: day,
          arrived: d?.arrived,
          left: d?.left,
          starts: starts ?? d?.starts,
          request: request ?? d?.request,
          over: _isOver(day),
        ),
      ),
    );

/// Confirm, another time, or refuse.
List<Widget> _answers(BuildContext context, WidgetRef ref, Who who, TimeRequest r) {
  final repo = ref.read(employeeRepositoryProvider);
  return [
    TextButton(
      key: Key('time_refuse_${r.id}'),
      onPressed: () async {
        final done = await askForm(
          context,
          title: 'Refuse this time?',
          yes: 'Refuse',
          intro: '${who.fullName}, ${shortDay(r.day)}, ${r.text}. The person can ask again.',
          boxes: [(key: 'answer', label: 'Reason', value: null, hint: null, min: 3, max: 500, lines: 2)],
          onSave: (typed) => repo.answerTime(r.id, accept: false, answer: typed['answer']),
        );
        if (!context.mounted) return;
        forgetTimes(ref); // also after Cancel: somebody else may have answered
        if (done) showMessage(context, 'Refused. ${who.fullName} gets a notification');
      },
      child: const Text('Refuse'),
    ),
    TextButton(
      key: Key('time_other_${r.id}'),
      onPressed: () => _write(context, who, r.day, request: r),
      child: const Text('Other time'),
    ),
    FilledButton(
      key: Key('time_confirm_${r.id}'),
      onPressed: () => runTime(context, ref, () => repo.answerTime(r.id, accept: true), 'Confirmed'),
      child: const Text('Confirm'),
    ),
  ];
}

/// Photo, name, lines and what can be done.
class _Row extends StatelessWidget {
  const _Row({super.key, required this.who, required this.lines, this.onTap, this.tags, this.tools = const []});
  final Who who;
  final List<String> lines;
  final VoidCallback? onTap;
  final Widget? tags;
  final List<Widget> tools;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    return InkWell(
      borderRadius: BorderRadius.circular(12),
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                PersonAvatar(userId: who.id, name: who.fullName, photoId: who.photoId, radius: 20),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(who.fullName, style: s.text.copyWith(fontWeight: FontWeight.w700)),
                      for (final line in lines) Text(line, style: s.small),
                      if (tags != null) Padding(padding: const EdgeInsets.only(top: 4), child: tags),
                    ],
                  ),
                ),
                if (onTap != null) Icon(Icons.chevron_right, color: s.mute),
              ],
            ),
            if (tools.isNotEmpty)
              Padding(
                padding: const EdgeInsets.only(top: 6),
                child: Wrap(
                  alignment: WrapAlignment.end,
                  crossAxisAlignment: WrapCrossAlignment.center,
                  spacing: 4,
                  children: tools,
                ),
              ),
          ],
        ),
      ),
    );
  }
}

// =====================================================================
// Today
// =====================================================================
const _shows = {
  'all': ('All', {'here', 'left', 'late', 'not_yet', 'leave', 'free'}),
  'here': ('Here', {'here'}),
  'late': ('Late, not here', {'late'}),
  'not_yet': ('Comes later', {'not_yet'}),
  'leave': ('On leave', {'leave'}),
  'left': ('Has left', {'left'}),
};

class TodayScreen extends ConsumerStatefulWidget {
  const TodayScreen({super.key});

  @override
  ConsumerState<TodayScreen> createState() => _TodayScreenState();
}

class _TodayScreenState extends ConsumerState<TodayScreen> {
  String _show = 'all', _search = '';
  bool? _teachers;
  int? _department;

  @override
  Widget build(BuildContext context) => SoftPage(
    title: 'Today',
    body: AsyncView<TodayPage>(
      value: ref.watch(todayProvider),
      onRetry: () => ref.invalidate(todayProvider),
      data: _page,
    ),
  );

  Widget _page(TodayPage t) {
    final s = Soft.of(context), words = _search.trim().toLowerCase();
    final some = [
      for (final p in t.people)
        if ((_teachers == null || p.isTeacher == _teachers) &&
            (_department == null || p.departmentId == _department) &&
            '${p.who.fullName} ${p.who.loginId} ${p.position ?? ''}'.toLowerCase().contains(words))
          p,
    ];
    final list = some.where((p) => _shows[_show]!.$2.contains(p.state)).toList();
    final departments = {
      for (final p in t.people)
        if (p.departmentId != null) p.departmentId!: p.department!,
    };
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: softGap),
          child: TextField(
            key: const Key('today_search'),
            onChanged: (v) => setState(() => _search = v),
            decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Name, ID or position'),
          ),
        ),
        SingleChildScrollView(
          scrollDirection: Axis.horizontal,
          padding: const EdgeInsets.symmetric(horizontal: softGap, vertical: 8),
          child: Row(
            spacing: 8,
            children: [
              for (final MapEntry(:key, value: (label, states)) in _shows.entries)
                ChoiceChip(
                  key: Key('today_$key'),
                  label: Text('$label (${some.where((p) => states.contains(p.state)).length})'),
                  selected: _show == key,
                  onSelected: (_) => setState(() => _show = key),
                ),
              for (final (kind, label) in const [(true, 'Teachers'), (false, 'Others')])
                FilterChip(
                  key: Key(kind ? 'today_teachers' : 'today_others'),
                  label: Text(label),
                  selected: _teachers == kind,
                  onSelected: (on) => setState(() => _teachers = on ? kind : null),
                ),
              for (final MapEntry(key: id, value: name) in departments.entries)
                FilterChip(
                  label: Text(name),
                  selected: _department == id,
                  onSelected: (on) => setState(() => _department = on ? id : null),
                ),
            ],
          ),
        ),
        Expanded(
          child: RefreshIndicator(
            onRefresh: () => ref.refresh(todayProvider.future),
            child: ListView(
              key: const Key('today_list'),
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.fromLTRB(softGap, 4, softGap, softGap),
              children: [
                if (t.since == null) ...[
                  const NoteBox([
                    'Nobody has scanned yet. HR makes a screen for the door on the website, page QR screen.',
                  ]),
                  const SizedBox(height: softGap),
                ],
                if (list.isEmpty)
                  const EmptyNote('Nobody in this list.')
                else
                  SoftCard(
                    title: niceDate(t.day),
                    sub: 'As of ${clock(t.now)}. ${many(list.length, 'person', 'people')}.',
                    children: [
                      const SizedBox(height: 6),
                      for (final (i, p) in list.indexed) ...[
                        if (i > 0) Divider(height: 1, color: s.line),
                        _Row(
                          key: Key('today_person_${p.who.id}'),
                          who: p.who,
                          onTap: _opens(context, ref, p.who),
                          lines: [
                            if ([p.position, p.department].nonNulls.join(', ') case final about when about.isNotEmpty)
                              about,
                            if (p.arrived != null)
                              'Arrived ${clockOn(p.arrived, t.day)}'
                                  '${p.left == null ? '' : ', left ${clockOn(p.left, t.day)}'}'
                            else if (p.starts != null && p.state != 'leave')
                              'Should be here at ${p.starts}',
                          ],
                          tags: _tags(p),
                        ),
                      ],
                    ],
                  ),
              ],
            ),
          ),
        ),
      ],
    );
  }

  Widget _tags(TodayPerson p) {
    final grey = Soft.of(context).mute, warn = warnColor(context);
    return Tags([
      if (p.arrived != null)
        p.late != null
            ? Tag(lateText(p.late!), color: warn)
            : Tag(p.state == 'left' ? 'Was here' : 'Here', color: substituteColor(context))
      else
        switch (p.state) {
          'late' => Tag('Not here yet', color: Theme.of(context).colorScheme.error),
          'leave' => const Tag('On leave'),
          'free' => Tag('Free today', color: grey),
          _ => Tag('Comes later', color: grey),
        },
      if (p.leave != null && p.state != 'leave') Tag(p.leave!),
      if (p.otherPhone) Tag('Other phone', color: warn),
    ]);
  }
}

// =====================================================================
// Missing records
// =====================================================================
class MissingScreen extends ConsumerStatefulWidget {
  const MissingScreen({super.key, this.month});
  final DateTime? month; // null = this month

  @override
  ConsumerState<MissingScreen> createState() => _MissingScreenState();
}

class _MissingScreenState extends ConsumerState<MissingScreen> {
  late DateTime? _month = widget.month;

  /// White card with rows; long lists open with a button.
  Widget _part(String title, String hint, List<Widget> rows) => Padding(
    padding: const EdgeInsets.only(top: softGap),
    child: _Part(key: ValueKey('$title $_month'), title: title, hint: hint, rows: rows),
  );

  Widget _day(MissingDay d) => _Row(
    key: Key('missing_${d.who.id}_${shortDay(d.day)}'),
    who: d.who,
    onTap: _opens(context, ref, d.who),
    lines: [
      '${shortDay(d.day)}${d.starts == null ? '' : ', from ${d.starts}'}',
      for (final c in d.classes) c.text,
      if (!d.mayCorrect && d.whyNot != null) d.whyNot!,
    ],
    tools: [
      if (d.mayCorrect)
        TextButton(
          key: Key('write_${d.who.id}_${d.day.day}'),
          onPressed: () => _write(context, d.who, d.day, starts: d.starts),
          child: const Text('Write the time'),
        ),
    ],
  );

  Widget _class(EmptyClass c) {
    final s = Soft.of(context);
    return Padding(
      key: Key('empty_${c.offeringId}_${c.day.day}'),
      padding: const EdgeInsets.symmetric(vertical: 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text('${c.subject}, ${c.section}', style: s.text.copyWith(fontWeight: FontWeight.w700)),
          Text([shortDay(c.day), if (c.time.isNotEmpty) c.time].join(', '), style: s.small),
          Text(c.teachers.map((t) => t.fullName).join(', '), style: s.small),
          if (c.taught != null)
            Text(c.taught!, style: s.small)
          else if (!c.mayConfirm)
            Text(c.whyNot ?? 'The teacher can add it until ${shortDay(c.until)}', style: s.small),
          if (c.mayConfirm || c.mayUndo)
            Align(
              alignment: Alignment.centerRight,
              child: c.mayUndo
                  ? TextButton(
                      key: Key('taught_back_${c.offeringId}'),
                      onPressed: () =>
                          runTime(context, ref, () => ref.read(employeeRepositoryProvider).undoTaught(c), 'Taken back'),
                      child: const Text('Take back'),
                    )
                  : TextButton(
                      key: Key('taught_${c.offeringId}'),
                      onPressed: () => _taught(c),
                      child: const Text('It was taught'),
                    ),
            ),
        ],
      ),
    );
  }

  Future<void> _taught(EmptyClass c) async {
    var who = c.teachers.length == 1 ? c.teachers.first.id : null;
    final done = await askForm(
      context,
      title: 'This class was taught',
      yes: 'Confirm',
      intro: '${c.text}, on ${shortDay(c.day)}. The admin then adds the attendance of the students.',
      before: c.teachers.length == 1
          ? null
          : DropdownButtonFormField<int>(
              key: const Key('taught_by'),
              isExpanded: true,
              decoration: const InputDecoration(labelText: 'Who taught it?'),
              items: [for (final t in c.teachers) DropdownMenuItem(value: t.id, child: Text(t.fullName))],
              validator: (v) => v == null ? 'Choose the teacher' : null,
              onChanged: (v) => who = v,
            ),
      boxes: [
        (
          key: 'reason',
          label: 'Reason',
          value: null,
          hint: 'For example: the students of the section confirm it',
          min: 3,
          max: 500,
          lines: 2,
        ),
      ],
      onSave: (typed) => ref.read(employeeRepositoryProvider).confirmTaught(c, who!, typed['reason']!),
    );
    if (!mounted) return;
    forgetTimes(ref);
    if (done) showMessage(context, 'Confirmed. The admin gets a notification to add the attendance');
  }

  @override
  Widget build(BuildContext context) {
    final provider = missingProvider(_month);
    return SoftPage(
      title: 'Missing records',
      body: AsyncView<MissingPage>(
        value: ref.watch(provider),
        onRetry: () => ref.invalidate(provider),
        data: (m) => RefreshIndicator(
          onRefresh: () => ref.refresh(provider.future),
          child: ListView(
            key: const Key('missing_list'),
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(softGap, 0, softGap, softGap),
            children: [
              if (m.asked.isNotEmpty) ...[
                _Part(
                  title: 'Forgot to scan, please answer',
                  rows: [
                    for (final a in m.asked)
                      _Row(
                        key: Key('asked_${a.request.id}'),
                        who: a.who,
                        onTap: _opens(context, ref, a.who),
                        lines: [
                          '${shortDay(a.request.day)}, ${a.request.text}',
                          a.request.reason,
                          'Sent ${niceDateTime(a.request.askedAt)}'
                              '${a.scans.isEmpty ? '' : '. Scanned: ${a.scans.map(clock).join(', ')}'}',
                          if (!a.mayCorrect && a.whyNot != null) a.whyNot!,
                        ],
                        tools: a.mayCorrect ? _answers(context, ref, a.who, a.request) : const [],
                      ),
                  ],
                ),
                const SizedBox(height: 12),
              ],
              MonthArrows(month: m.month, onMonth: (v) => setState(() => _month = v)),
              if (m.since == null)
                const NoteBox([
                  'Nobody has scanned at the college yet. The lists begin with the day of the first scan.',
                ])
              else if (m.noScan.isEmpty && m.taken.isEmpty && m.classes.isEmpty)
                const EmptyNote('Nothing is missing in this month.'),
              if (m.before > 0)
                InkWell(
                  key: const Key('missing_before'),
                  borderRadius: BorderRadius.circular(12),
                  onTap: () => setState(() => _month = DateTime(m.month.year, m.month.month - 1)),
                  child: NoteBox([
                    '${many(m.before, 'record is', 'records are')} still open in the month before. Tap to see them.',
                  ], warning: true),
                ),
              if (m.taken.isNotEmpty)
                _part('Attendance taken, but no scan', 'The teacher taught, so they were probably here.', [
                  for (final d in m.taken) _day(d),
                ]),
              if (m.noScan.isNotEmpty)
                _part('No scan', 'A working day without a scan and without a leave.', [
                  for (final d in m.noScan) _day(d),
                ]),
              if (m.classes.isNotEmpty)
                _part('Class without attendance', 'Nobody took the attendance, and the class was not cancelled.', [
                  for (final c in m.classes) _class(c),
                ]),
            ],
          ),
        ),
      ),
    );
  }
}

class _Part extends StatefulWidget {
  const _Part({super.key, required this.title, this.hint, required this.rows});
  final String title;
  final String? hint;
  final List<Widget> rows;

  @override
  State<_Part> createState() => _PartState();
}

class _PartState extends State<_Part> {
  static const _first = 15;
  bool _all = false;

  @override
  Widget build(BuildContext context) => SoftCard(
    title: widget.title,
    count: widget.rows.length,
    sub: widget.hint,
    children: [
      for (final (i, row) in (_all ? widget.rows : widget.rows.take(_first)).indexed) ...[
        if (i > 0) Divider(height: 1, color: Soft.of(context).line),
        row,
      ],
      if (!_all && widget.rows.length > _first)
        TextButton(onPressed: () => setState(() => _all = true), child: Text('Show all ${widget.rows.length}')),
    ],
  );
}

// =====================================================================
// The tab Times on the page of one employee
// =====================================================================
class EmployeeTimesTab extends ConsumerStatefulWidget {
  const EmployeeTimesTab(this.e, {super.key});
  final EmployeeFull e;

  @override
  ConsumerState<EmployeeTimesTab> createState() => _EmployeeTimesTabState();
}

class _EmployeeTimesTabState extends ConsumerState<EmployeeTimesTab> {
  DateTime? _month;
  Who get _who => widget.e.who;

  Future<void> _newPhone() async {
    final yes = await confirm(
      context,
      title: 'A new phone for ${_who.fullName}?',
      message: 'The next scan is remembered as the usual phone. Do this only when the person tells you about it.',
      yes: 'Yes, a new phone',
    );
    if (!yes || !mounted) return;
    await runTime(
      context,
      ref,
      () => ref.read(employeeRepositoryProvider).forgetPhone(_who.id),
      'The next scan is remembered as the usual phone',
    );
  }

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    final provider = timesOfProvider((id: _who.id, month: _month));
    return AsyncView<MonthTimes>(
      value: ref.watch(provider),
      onRetry: () => ref.invalidate(provider),
      data: (m) => ListView(
        key: const Key('employee_times'),
        padding: const EdgeInsets.fromLTRB(softGap, 0, softGap, softGap),
        children: [
          ...monthOfTimes(
            context,
            m,
            onMonth: (v) => setState(() => _month = v),
            tools: (d) => [
              if (d.mayCorrect)
                if (d.request case final r? when r.waiting)
                  ..._answers(context, ref, _who, r)
                else ...[
                  if (d.request case final r? when r.status == 'refused')
                    TextButton(
                      key: Key('time_reopen_${r.id}'),
                      onPressed: () => runTime(
                        context,
                        ref,
                        () => ref.read(employeeRepositoryProvider).reopenTime(r.id),
                        'It waits for an answer again',
                      ),
                      child: const Text('Answer again'),
                    ),
                  if (d.typedBy != null)
                    TextButton(
                      key: Key('time_undo_${d.day.day}'),
                      onPressed: () => runTime(
                        context,
                        ref,
                        () => ref.read(employeeRepositoryProvider).undoTime(_who.id, d.day),
                        'Taken back',
                      ),
                      child: const Text('Take back'),
                    ),
                  TextButton(
                    key: Key('time_correct_${d.day.day}'),
                    onPressed: () => _write(context, _who, d.day, d: d),
                    child: const Text('Correct'),
                  ),
                ],
            ],
          ),
          const SizedBox(height: softGap),
          if (m.whyNotCorrect != null) ...[
            NoteBox([m.whyNotCorrect!]),
            const SizedBox(height: softGap),
          ],
          SoftCard(
            title: 'Usual phone',
            sub: m.phone == null
                ? 'The next scan is remembered as the usual phone.'
                : '${m.phone}, since ${niceDate(m.phoneSince!)}. A scan with another phone counts, and is marked.',
            children: [
              if (m.phone != null && m.whyNotCorrect == null)
                Align(
                  alignment: Alignment.centerRight,
                  child: TextButton(
                    key: const Key('new_phone'),
                    onPressed: _newPhone,
                    child: Text('New phone', style: TextStyle(color: s.blue)),
                  ),
                ),
            ],
          ),
        ],
      ),
    );
  }
}
