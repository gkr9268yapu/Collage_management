/// Class control: the admin moves or cancels classes of a day, or lets another teacher take them. The founder looks.
/// The second tab has what still waits for a new day, and the record of every decision with its way back.
library;

import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/admin_models.dart' show ymd;
import '../../data/assignment_models.dart' show niceDateTime;
import '../../data/attendance_models.dart';
import '../../data/employee_models.dart' show AwayTeacher;
import '../../data/timetable_models.dart';
import '../admin/admin_common.dart';
import '../attendance/attendance_providers.dart' show historyProvider, summaryProvider;
import '../auth/auth_controller.dart';
import '../home/home_providers.dart';
import '../office/office_common.dart' show NoteBox, sentence;
import '../office/soft.dart';
import 'timetable_common.dart';
import 'timetable_providers.dart';

/// By the time; the classes without one at the end.
String _order(Meeting m, DateTime day) => '${m.startOn(day).isEmpty ? '99' : m.startOn(day)} ${m.section}';

String _classes(int n) => n == 1 ? '1 class' : '$n classes';

void _after(WidgetRef ref) {
  forgetTimetable(ref);
  ref.invalidate(homeCardProvider);
  ref.invalidate(historyProvider);
  ref.invalidate(summaryProvider);
}

class ClassControlScreen extends ConsumerStatefulWidget {
  const ClassControlScreen({super.key, this.day, this.pick});
  final DateTime? day;
  final String? pick; // "7:2026-12-31", a class that is chosen already

  @override
  ConsumerState<ClassControlScreen> createState() => _ClassControlScreenState();
}

class _ClassControlScreenState extends ConsumerState<ClassControlScreen> {
  late DateTime? _day = widget.day;
  late final Set<String> _picked = {?widget.pick};
  bool _record = false;
  final List<int> _older = []; // the last decision of each page of the record that is open

  void _go(DateTime day, [Iterable<String> pick = const []]) => setState(() {
    _day = day;
    _record = false;
    _picked
      ..clear()
      ..addAll(pick);
  });

  void _toggle(Iterable<Meeting> some) => setState(() {
    final keys = [for (final m in some) m.key];
    keys.every(_picked.contains) ? _picked.removeAll(keys) : _picked.addAll(keys);
  });

  @override
  Widget build(BuildContext context) {
    final auth = ref.watch(authControllerProvider);
    final admin = auth is LoggedIn && auth.user.isAdmin;
    final waiting = ref.watch(controlRecordProvider(null)).value?.waiting.length ?? 0;
    final day = ref.watch(controlDayProvider(_day)).value;
    final chosen = [
      for (final m in day?.classes ?? const <Meeting>[])
        if (_picked.contains(m.key)) m,
    ];
    return SoftPage(
      title: 'Class control',
      bottom: _record || chosen.isEmpty
          ? null
          : SafeArea(
              child: Padding(
                padding: const EdgeInsets.fromLTRB(softGap, 8, softGap, 8),
                child: Row(
                  children: [
                    TextButton(
                      key: const Key('control_clear'),
                      onPressed: () => setState(_picked.clear),
                      child: const Text('Clear'),
                    ),
                    const SizedBox(width: 8),
                    Expanded(
                      child: FilledButton(
                        key: const Key('control_next'),
                        onPressed: () => _decide(chosen),
                        child: Text('${_classes(chosen.length)} chosen, next'),
                      ),
                    ),
                  ],
                ),
              ),
            ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(softGap, 0, softGap, 6),
            child: SizedBox(
              width: double.infinity,
              child: SegmentedButton<bool>(
                key: const Key('control_tabs'),
                showSelectedIcon: false,
                segments: [
                  const ButtonSegment(value: false, label: Text('Classes')),
                  ButtonSegment(value: true, label: Text(waiting > 0 ? 'Record ($waiting waiting)' : 'Record')),
                ],
                selected: {_record},
                onSelectionChanged: (v) => setState(() => _record = v.single),
              ),
            ),
          ),
          Expanded(
            child: _record
                ? SoftView(provider: controlRecordProvider(null), data: (r) => _recordTab(r, admin))
                : SoftView(provider: controlDayProvider(_day), data: (d) => _dayTab(d, admin)),
          ),
        ],
      ),
    );
  }

  Future<void> _decide(List<Meeting> chosen) async {
    final told = await Navigator.of(context)
        .push<int>(MaterialPageRoute(builder: (_) => DecideScreen(classes: chosen)));
    if (told == null || !mounted) return;
    setState(_picked.clear);
    _after(ref);
    showMessage(context, told == 0 ? 'Saved' : 'Saved. $told ${told == 1 ? 'person' : 'people'} got a notification');
  }

  Widget _dayTab(ControlDay d, bool admin) {
    final s = Soft.of(context);
    final list = [...d.classes]..sort((a, b) => _order(a, d.day).compareTo(_order(b, d.day)));
    final times = <String, List<Meeting>>{};
    for (final m in list) {
      (times[m.timeOn(d.day)] ??= []).add(m);
    }
    return ListView(
      key: const Key('control_day'),
      padding: const EdgeInsets.fromLTRB(softGap, 0, softGap, softGap),
      children: [
        Arrows(
          what: 'day',
          text: shortDay(d.day),
          onStep: (n) => _go(addDays(d.day, n)),
          onTap: () async {
            final v = await showDatePicker(
              context: context,
              initialDate: d.day,
              firstDate: addDays(d.today, -400),
              lastDate: addDays(d.today, 400),
            );
            if (v != null) _go(v);
          },
          back: ymd(d.day) == ymd(d.today) ? null : 'Today',
          onBack: () => _go(d.today),
        ),
        if (d.holiday != null)
          NoteBox(['${d.holiday}: a holiday of the session.${admin ? ' You can give its classes a new day.' : ''}']),
        if (list.isEmpty) const EmptyNote('No classes on this day.'),
        _onLeave(admin),
        if (admin && list.isNotEmpty) _groups(list),
        for (final e in times.entries)
          Padding(
            padding: const EdgeInsets.only(top: softGap),
            child: SoftCard(
              title: e.key.isEmpty ? 'No time yet' : e.key,
              children: [
                for (final (i, m) in e.value.indexed) ...[
                  if (i > 0) Divider(height: 1, color: s.line),
                  MeetingRow(
                    m,
                    key: Key('control_${m.key}'),
                    date: d.day,
                    onTap: admin ? () => _toggle([m]) : null,
                    lead: !admin
                        ? null
                        : Padding(
                            padding: const EdgeInsets.only(right: 10),
                            child: Icon(
                              _picked.contains(m.key) ? Icons.check_box : Icons.check_box_outline_blank,
                              color: _picked.contains(m.key) ? s.blue : s.mute,
                              semanticLabel: _picked.contains(m.key) ? 'Chosen' : 'Not chosen',
                            ),
                          ),
                  ),
                ],
              ],
            ),
          ),
      ],
    );
  }

  /// Teachers on leave whose classes nobody takes yet, and leave that nobody has approved one day before the class.
  Widget _onLeave(bool admin) {
    final list = ref.watch(awayTeachersProvider).value ?? const <AwayTeacher>[];
    if (list.isEmpty) return const SizedBox.shrink();
    final s = Soft.of(context);
    final rows = [
      for (final a in list)
        for (final day in {for (final m in a.classes) ymd(m.day!)})
          (
            a,
            [
              for (final m in a.classes)
                if (ymd(m.day!) == day) m,
            ],
          ),
    ];
    return Padding(
      padding: const EdgeInsets.only(bottom: softGap),
      child: SoftCard(
        key: const Key('away_teachers'),
        title: 'Teachers on leave',
        sub: 'These classes have nobody who takes them yet',
        children: [
          for (final (i, (a, some)) in rows.indexed) ...[
            if (i > 0) Divider(height: 1, color: s.line),
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 12),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(a.teacher.fullName, style: s.text.copyWith(fontWeight: FontWeight.w700)),
                  Text(
                    '${niceDate(some.first.day!)}${a.part == 'day' ? '' : ', ${a.part} half of the day'}',
                    style: s.text,
                  ),
                  for (final m in some)
                    Text([?m.start.isEmpty ? null : m.start, m.subject.name, m.section].join(' · '), style: s.small),
                  const SizedBox(height: 6),
                  Wrap(
                    spacing: 8,
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      if (!a.confirmed)
                        Transform.translate(
                          offset: const Offset(-4, 0),
                          child: Tag('Leave not confirmed', color: stateColor(context, 'moved')),
                        ),
                      if (admin)
                        TextButton(
                          key: Key('away_${a.leaveId}_${ymd(some.first.day!)}'),
                          onPressed: () => _go(some.first.day!, [for (final m in some) m.key]),
                          child: Text(some.length == 1 ? 'Choose this class' : 'Choose these ${some.length}'),
                        ),
                    ],
                  ),
                ],
              ),
            ),
          ],
        ],
      ),
    );
  }

  /// Many classes with one touch.
  Widget _groups(List<Meeting> list) {
    Map<String, List<Meeting>> by(String Function(Meeting) name) {
      final out = <String, List<Meeting>>{};
      for (final m in list) {
        (out[name(m)] ??= []).add(m);
      }
      return out;
    }

    Widget chip(String key, String label, List<Meeting> some) => FilterChip(
      key: Key('group_$key'),
      label: Text(label),
      selected: some.every((m) => _picked.contains(m.key)),
      onSelected: (_) => _toggle(some),
    );
    final s = Soft.of(context);
    return SoftCard(
      title: 'Choose classes',
      sub: 'One class below, or many at once',
      children: [
        const SizedBox(height: 10),
        Align(alignment: Alignment.centerLeft, child: chip('all', 'All classes', list)),
        for (final (title, groups) in [
          ('Sections', by((m) => m.section)),
          ('Class times', by((m) => m.timeOn(m.forDay).isEmpty ? 'No time' : m.usualTime)),
          ('Subjects', by((m) => m.subject.name)),
        ])
          if (groups.length > 1) ...[
            Padding(
              padding: const EdgeInsets.only(top: 10, bottom: 2),
              child: Text(title, style: s.small),
            ),
            Wrap(spacing: 8, children: [for (final g in groups.keys.toList()..sort()) chip(g, g, groups[g]!)]),
          ],
      ],
    );
  }

  // ---------- the record ----------
  Widget _recordTab(ControlRecord r, bool admin) {
    final pages = [r, for (final id in _older) ref.watch(controlRecordProvider(id)).value];
    final all = [for (final p in pages) ...?p?.decisions];
    return ListView(
      key: const Key('control_record'),
      padding: const EdgeInsets.fromLTRB(softGap, 0, softGap, softGap),
      children: [
        if (r.waiting.isNotEmpty) ...[
          SoftCard(
            title: 'Waiting for a new day',
            children: [
              for (final w in r.waiting)
                ListTile(
                  key: Key('waiting_${ymd(w.day)}'),
                  contentPadding: EdgeInsets.zero,
                  title: Text('${niceDate(w.day)}, ${_classes(w.classes.length)}'),
                  subtitle: Text(w.why),
                  trailing: admin ? const Icon(Icons.chevron_right) : null,
                  onTap: admin ? () => _go(w.day, [for (final m in w.classes) m.key]) : null,
                ),
            ],
          ),
          const SizedBox(height: softGap),
        ],
        SoftCard(
          title: 'Record of changes',
          children: [
            if (all.isEmpty)
              const Padding(
                padding: EdgeInsets.only(top: 8),
                child: Text('No class was moved, cancelled or given to another teacher yet.'),
              ),
            for (final d in all) _decision(d, admin),
            if (pages.last?.more ?? false)
              TextButton(
                key: const Key('record_older'),
                onPressed: () => setState(() => _older.add(all.last.id)),
                child: const Text('Show older'),
              ),
          ],
        ),
      ],
    );
  }

  Widget _decision(Decision d, bool admin) {
    final s = Soft.of(context);
    final open = d.open.length;
    return ExpansionTile(
      key: Key('decision_${d.id}'),
      tilePadding: EdgeInsets.zero,
      childrenPadding: const EdgeInsets.only(bottom: 10),
      expandedCrossAxisAlignment: CrossAxisAlignment.start,
      shape: const Border(),
      title: Text(d.title, style: s.text.copyWith(fontWeight: FontWeight.w700)),
      subtitle: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(
            [
              if (d.reason != null) d.reason!,
              '${d.madeBy}, ${niceDateTime(d.madeAt)}',
              if (d.warned) 'Saved after a warning',
            ].join('. '),
            style: s.small,
          ),
          const SizedBox(height: 4),
          Wrap(
            spacing: 4,
            runSpacing: 4,
            children: [
              Tag(
                d.label,
                color: open == 0
                    ? s.mute
                    : d.kind == 'substitute'
                    ? substituteColor(context)
                    : stateColor(context, d.kind == 'cancel' ? 'cancelled' : 'moved'),
              ),
              if (open < d.classes.length)
                Tag(open == 0 ? 'Not valid any more' : '${d.classes.length - open} not valid any more', color: s.mute),
            ],
          ),
        ],
      ),
      children: [
        for (final c in d.classes)
          Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('${c.subject}, ${c.section}', style: s.text),
                Text(c.about, style: s.small),
              ],
            ),
          ),
        if (admin && d.canTakeBack)
          OutlinedButton(key: Key('take_back_${d.id}'), onPressed: () => _takeBack(d), child: const Text('Take back')),
      ],
    );
  }

  Future<void> _takeBack(Decision d) async {
    final told = await Navigator.of(context).push<int>(MaterialPageRoute(builder: (_) => TakeBackScreen(decision: d)));
    if (told == null || !mounted) return;
    setState(_older.clear);
    _after(ref);
    showMessage(
      context,
      told == 0 ? 'Taken back' : 'Taken back. $told ${told == 1 ? 'person' : 'people'} got a notification',
    );
  }
}

/// Asks the server what a decision would do, a moment after the last change on the page. Both pages use it.
mixin _Checked<W extends ConsumerStatefulWidget> on ConsumerState<W> {
  final reason = TextEditingController();
  DecisionCheck? check;
  String? problem;
  bool busy = false;
  Timer? _timer;
  int _asked = 0;

  /// Null = something is still missing.
  Future<DecisionCheck> Function()? get question;
  Future<int> save({required bool anyway});

  @override
  void dispose() {
    _timer?.cancel();
    reason.dispose();
    super.dispose();
  }

  void changed([VoidCallback? f]) {
    setState(() {
      f?.call();
      check = null;
      problem = null;
    });
    _timer?.cancel();
    final mine = ++_asked;
    final ask = question;
    if (ask == null) return;
    _timer = Timer(const Duration(milliseconds: 350), () async {
      try {
        final r = await ask();
        if (mounted && mine == _asked) setState(() => check = r);
      } catch (e) {
        if (mounted && mine == _asked) setState(() => problem = errorText(e));
      }
    });
  }

  String? get reasonText => reason.text.trim().isEmpty ? null : reason.text.trim();
  bool get reasonOk => reason.text.trim().length >= 3 || (check != null && !check!.needsReason && reasonText == null);

  Future<void> run() async {
    setState(() => busy = true);
    try {
      final told = await save(anyway: check!.warnings.isNotEmpty);
      if (mounted) Navigator.pop(context, told);
    } catch (e) {
      if (!mounted) return;
      changed(() => busy = false); // look again: something may be different now
      await showError(context, e);
    }
  }

  List<Widget> foot(String yes) => [
    TextField(
      key: const Key('decide_reason'),
      controller: reason,
      maxLength: 300,
      minLines: 1,
      maxLines: 4,
      textCapitalization: TextCapitalization.sentences,
      onChanged: (_) => changed(),
      decoration: InputDecoration(
        labelText: check != null && !check!.needsReason ? 'Reason (not needed)' : 'Reason',
        helperText: check?.needsReason ?? true ? 'Needed. It stands in the message' : 'It stands in the message',
        counterText: '',
      ),
    ),
    const SizedBox(height: 16),
    if (problem != null) ...[
      NoteBox([sentence(problem!)], warning: true),
      const SizedBox(height: 16),
    ],
    if (check case final c?) ...[
      if (c.warnings.isNotEmpty) ...[WarningBox(c.warnings), const SizedBox(height: 16)],
      if (c.notes.isNotEmpty) ...[NoteBox(c.notes), const SizedBox(height: 16)],
      if (c.message == null)
        const Text('The session has not started, so nobody is told.')
      else
        ExpansionTile(
          key: const Key('decide_message'),
          tilePadding: EdgeInsets.zero,
          shape: const Border(),
          title: Text(c.messages == 1 ? 'Message to the class' : 'Messages to ${c.messages} classes'),
          childrenPadding: const EdgeInsets.only(bottom: 12),
          expandedCrossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(c.message!),
            if (c.messages > 1) const Text('\nEach class gets its own message like this one.'),
          ],
        ),
      const SizedBox(height: 16),
    ],
    FilledButton(
      key: const Key('decide_save'),
      onPressed: busy || check == null || !reasonOk ? null : run,
      child: Text(check != null && check!.warnings.isNotEmpty ? '$yes anyway' : yes),
    ),
  ];
}

/// What happens with the chosen classes.
class DecideScreen extends ConsumerStatefulWidget {
  const DecideScreen({super.key, required this.classes});
  final List<Meeting> classes;

  @override
  ConsumerState<DecideScreen> createState() => _DecideScreenState();
}

class _DecideScreenState extends ConsumerState<DecideScreen> with _Checked {
  // a teacher on leave: somebody else takes it
  late String _kind = widget.classes.every((m) => m.leave != null && m.substitute == null) ? 'substitute' : 'move';
  List<FreeDay>? _days;
  List<FreeTeacher>? _teachers;
  String _to = ''; // empty = the day is chosen later
  bool _touched = false; // the admin chose the day, not the page
  bool _other = false;
  String _start = '', _end = '', _room = '';
  int? _teacher;

  late final _repo = ref.read(timetableRepositoryProvider);
  bool get _one => widget.classes.length == 1;
  bool get _noTime => widget.classes.any((m) => m.time.isEmpty && m.usualTime.isEmpty);

  @override
  void initState() {
    super.initState();
    _loadDays();
    if (_kind == 'substitute') _loadTeachers();
  }

  Future<void> _loadDays() async {
    final start = _other && _start.isNotEmpty ? _start : null;
    try {
      final days = await _repo.freeDays(widget.classes, start);
      if (!mounted) return;
      changed(() {
        _days = days;
        final free = days.where((d) => d.free).firstOrNull;
        if (!_touched) _to = free == null ? '' : ymd(free.date);
      });
    } catch (e) {
      if (mounted) setState(() => problem = errorText(e));
    }
  }

  Future<void> _loadTeachers() async {
    try {
      final list = await _repo.freeTeachers(widget.classes);
      if (mounted) setState(() => _teachers = list);
    } catch (e) {
      if (mounted) setState(() => problem = errorText(e));
    }
  }

  Map<String, Object?> get _decision => {
    'kind': _kind,
    if (_kind == 'move') ...{
      'to_day': _to.isEmpty ? null : _to,
      if (_to.isNotEmpty && _other) ...{
        'start': _start.isEmpty ? null : _start,
        'end': (_one || _noTime) && _start.isNotEmpty && _end.isNotEmpty ? _end : null,
        'room': _room.trim().isEmpty ? null : _room.trim(),
      },
    },
    if (_kind == 'substitute') 'teacher_id': _teacher,
    'reason': reasonText,
  };

  @override
  Future<DecisionCheck> Function()? get question {
    if (_kind == 'substitute' && _teacher == null || _kind == 'move' && _days == null) return null;
    final now = _decision;
    return () => _repo.check(widget.classes, now);
  }

  @override
  Future<int> save({required bool anyway}) => _repo.decide(widget.classes, _decision, anyway: anyway);

  @override
  Widget build(BuildContext context) {
    final first = widget.classes.first;
    return Scaffold(
      appBar: AppBar(title: Text(_one ? '${first.subject.name}, ${first.section}' : _classes(widget.classes.length))),
      body: ListView(
        key: const Key('decide_list'),
        padding: const EdgeInsets.all(16),
        children: [
          Text('${niceDate(first.forDay)}: what happens?', style: Theme.of(context).textTheme.titleMedium),
          RadioGroup<String>(
            groupValue: _kind,
            onChanged: (v) {
              changed(() => _kind = v!);
              if (v == 'substitute' && _teachers == null) _loadTeachers();
            },
            child: Column(
              children: [
                for (final (k, title, about) in [
                  (
                    'move',
                    'No class, move it',
                    'To any day and time of the session. The number of classes stays the same',
                  ),
                  (
                    'substitute',
                    'Another teacher takes it',
                    'Only on this day. They see the names and take the attendance',
                  ),
                  ('cancel', 'No class, no new day', 'The subject then has one class less'),
                  if (widget.classes.any((m) => m.changed)) ('usual', 'Back to normal', 'As in the timetable again'),
                ])
                  RadioListTile(
                    key: Key('kind_$k'),
                    value: k,
                    contentPadding: EdgeInsets.zero,
                    title: Text(title),
                    subtitle: Text(about),
                  ),
              ],
            ),
          ),
          const SizedBox(height: 8),
          if (_kind == 'move') ..._move(),
          if (_kind == 'substitute') ...[
            DropdownButtonFormField<int>(
              key: const Key('decide_teacher'),
              initialValue: _teacher,
              isExpanded: true,
              decoration: InputDecoration(labelText: _teachers == null ? 'Loading the teachers…' : 'Teacher'),
              items: [
                for (final t in _teachers ?? const <FreeTeacher>[])
                  DropdownMenuItem(
                    value: t.teacher.id,
                    child: Text('${t.teacher.fullName}, ${t.text}', overflow: TextOverflow.ellipsis),
                  ),
              ],
              onChanged: (v) => changed(() => _teacher = v),
            ),
            const SizedBox(height: 16),
          ],
          ...foot('Save'),
        ],
      ),
    );
  }

  List<Widget> _move() => [
    DropdownButtonFormField<String>(
      key: ValueKey('decide_day_${_days == null}_${_touched ? '' : _to}'),
      initialValue: _days?.any((d) => ymd(d.date) == _to) ?? false ? _to : '',
      isExpanded: true,
      decoration: InputDecoration(labelText: _days == null ? 'Looking for free days…' : 'New day'),
      items: [
        const DropdownMenuItem(value: '', child: Text('Choose the day later')),
        for (final d in _days ?? const <FreeDay>[])
          DropdownMenuItem(
            value: ymd(d.date),
            child: Text(
              '${shortDay(d.date)}, ${d.holiday != null
                  ? 'holiday (${d.holiday})'
                  : d.clashes == 0
                  ? 'free'
                  : d.clashes == 1
                  ? '1 clash'
                  : '${d.clashes} clashes'}',
              overflow: TextOverflow.ellipsis,
            ),
          ),
      ],
      onChanged: (v) => changed(() {
        _to = v ?? '';
        _touched = true;
      }),
    ),
    if (_to.isNotEmpty) ...[
      SwitchListTile(
        key: const Key('decide_other'),
        contentPadding: EdgeInsets.zero,
        title: const Text('Another time or room'),
        value: _other,
        onChanged: (v) {
          changed(() => _other = v);
          if (_start.isNotEmpty) _loadDays();
        },
      ),
      if (_other) ...[
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(
              child: TimeBox(
                key: const Key('decide_start'),
                label: _one ? 'Start' : 'First start',
                hint: _one ? 'Empty: the same' : 'The others keep their distance',
                value: _start,
                onPick: (v) {
                  changed(() => _start = v);
                  _loadDays();
                },
                onClear: () {
                  changed(() => _start = '');
                  _loadDays();
                },
              ),
            ),
            if (_one || _noTime) ...[
              const SizedBox(width: 12),
              Expanded(
                child: TimeBox(
                  key: const Key('decide_end'),
                  label: 'End',
                  hint: _noTime ? 'Needed here' : 'Empty: as long as usual',
                  value: _end,
                  onPick: (v) => changed(() => _end = v),
                  onClear: () => changed(() => _end = ''),
                ),
              ),
            ],
          ],
        ),
        const SizedBox(height: 12),
        RoomBox(
          key: const Key('decide_room'),
          value: _room,
          rooms: ref.watch(timetableChoicesProvider).value?.rooms ?? const [],
          hint: 'Empty: the same room',
          onChanged: (v) => changed(() => _room = v),
        ),
      ],
    ],
    const SizedBox(height: 16),
  ];
}

/// The way back: the whole decision, or single classes of it.
class TakeBackScreen extends ConsumerStatefulWidget {
  const TakeBackScreen({super.key, required this.decision});
  final Decision decision;

  @override
  ConsumerState<TakeBackScreen> createState() => _TakeBackScreenState();
}

class _TakeBackScreenState extends ConsumerState<TakeBackScreen> with _Checked {
  late final _ids = {for (final c in widget.decision.open) c.changeId};
  late final _repo = ref.read(timetableRepositoryProvider);

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => mounted ? changed() : null);
  }

  @override
  Future<DecisionCheck> Function()? get question {
    if (_ids.isEmpty) return null;
    final ids = _ids.toList(), why = reasonText;
    return () => _repo.checkBack(widget.decision.id, ids, why);
  }

  @override
  Future<int> save({required bool anyway}) =>
      _repo.takeBack(widget.decision.id, _ids.toList(), reasonText, anyway: anyway);

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Take back')),
    body: ListView(
      key: const Key('back_list'),
      padding: const EdgeInsets.all(16),
      children: [
        const Text('These classes are as in the timetable again, and their students and teachers are told.'),
        for (final c in widget.decision.open)
          CheckboxListTile(
            key: Key('back_${c.changeId}'),
            contentPadding: EdgeInsets.zero,
            controlAffinity: ListTileControlAffinity.leading,
            title: Text('${c.subject}, ${c.section}'),
            subtitle: Text(c.about),
            value: _ids.contains(c.changeId),
            onChanged: (v) => changed(() => v! ? _ids.add(c.changeId) : _ids.remove(c.changeId)),
          ),
        const SizedBox(height: 8),
        ...foot('Take back'),
      ],
    ),
  );
}
