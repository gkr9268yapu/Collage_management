import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../students/student_detail_screen.dart' show openStudent;
import '../../data/admin_models.dart' show ymd;
import '../../data/attendance_models.dart';
import '../../data/models.dart' show studyText;
import '../admin/admin_common.dart';
import '../home/home_providers.dart';
import '../timetable/timetable_providers.dart' show forgetTimetable;
import 'attendance_providers.dart';

/// One class on one day: a box per student, tap to cycle P -> LP -> A.
/// Opens on today unless [date] is given. A day that was never saved starts with everyone P.
/// Needs internet (there is no offline mode).
class AttendanceSheetScreen extends ConsumerStatefulWidget {
  const AttendanceSheetScreen({super.key, required this.offeringId, this.date, this.forDay, this.cover = false});

  final int offeringId;
  final DateTime? date;
  final DateTime? forDay; // the class of that day, moved to [date]

  /// For a substitute teacher: only this class, only today. The names and the attendance, nothing else.
  final bool cover;

  @override
  ConsumerState<AttendanceSheetScreen> createState() => _AttendanceSheetScreenState();
}

class _AttendanceSheetScreenState extends ConsumerState<AttendanceSheetScreen> {
  AttendanceDay? _day;
  Object? _error;
  final Map<int, Mark> _marks = {}; // what the boxes show now
  bool _touched = false; // changed since loading?
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    _load(widget.date, widget.forDay);
  }

  Future<void> _load(DateTime? date, [DateTime? forDay]) async {
    setState(() {
      _error = null;
      _day = null;
    });
    try {
      final day = await ref.read(attendanceRepositoryProvider).day(widget.offeringId, date: date, forDay: forDay);
      if (mounted) setState(() => _show(day));
    } catch (e) {
      if (mounted) setState(() => _error = e);
    }
  }

  /// Not marked yet: present, or absent when the leave of this student was approved. The teacher can change it.
  static Mark _start(DayStudent s) => s.onLeave ? Mark.a : Mark.p;

  void _show(AttendanceDay day) {
    _day = day;
    _touched = false;
    _marks
      ..clear()
      ..addAll({
        for (final s in day.students)
          if (s.mark != null || s.enrolled) s.studentId: s.mark ?? _start(s),
      });
  }

  List<DayStudent> get _students => _day?.students ?? const [];
  bool get _canEdit => _day?.canEdit ?? false;

  /// Unsaved work: something changed, or some students are not on the server yet.
  bool get _needsSave => _canEdit && (_touched || _students.any((s) => s.enrolled && s.mark == null));

  void _set(DayStudent s, Mark m) {
    if (!_canEdit || !s.enrolled) return;
    setState(() {
      _marks[s.studentId] = m;
      _touched = true;
    });
  }

  void _tap(DayStudent s) {
    if (!s.enrolled) {
      return showMessage(
        context,
        s.status == 'studying'
            ? '${s.fullName} is no longer in this class.'
            : '${s.fullName}: ${studyText(s.status).toLowerCase()}.',
      );
    }
    if (!_canEdit) return showMessage(context, _day?.reason ?? 'This day cannot be changed.');
    if (s.locked) return showMessage(context, s.correction!.text);
    _set(s, _marks[s.studentId]!.next);
  }

  /// Long-press: choose P / LP / A (when this day can be changed), or open the student's details.
  Future<void> _choose(DayStudent s, {required bool canMark}) async {
    final picked = await showModalBottomSheet<Object>(
      context: context,
      builder: (context) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            ListTile(
              title: Text(s.fullName),
              subtitle: Text([s.studentNo, if (s.onLeave) 'Approved leave', ?s.correction?.text].join('\n')),
            ),
            if (!widget.cover)
              ListTile(
                key: const Key('choose_details'),
                leading: const Icon(Icons.person_outline),
                title: const Text('Student details'),
                onTap: () => Navigator.pop(context, 'details'),
              ),
            if (canMark)
              for (final m in Mark.values)
                ListTile(
                  key: Key('choose_${m.code}'),
                  leading: CircleAvatar(backgroundColor: m.color, foregroundColor: Colors.white, child: Text(m.code)),
                  title: Text(m.label),
                  selected: _marks[s.studentId] == m,
                  onTap: () => Navigator.pop(context, m),
                ),
          ],
        ),
      ),
    );
    if (!mounted) return;
    if (picked == 'details') return openStudent(context, s.studentId);
    if (picked is Mark) _set(s, picked);
  }

  Future<void> _save() async {
    final day = _day!;
    setState(() => _saving = true);
    final marks = {
      for (final s in _students)
        if (s.enrolled) s.studentId: _marks[s.studentId]!,
    };
    AttendanceDay? saved;
    try {
      saved = await ref.read(attendanceRepositoryProvider).saveDay(day, marks);
    } catch (e) {
      if (mounted) await showError(context, e);
    }
    if (!mounted) return;
    setState(() {
      _saving = false;
      if (saved != null) _show(saved);
    });
    if (saved != null) {
      ref.invalidate(historyProvider(widget.offeringId));
      ref.invalidate(summaryProvider(widget.offeringId));
      ref.invalidate(homeCardProvider); // the home screen's "Today's classes"
      forgetTimetable(ref);
      showMessage(context, 'Attendance saved');
    }
  }

  /// Asks before throwing away changes. true = OK to continue.
  Future<bool> _okToLeave() async =>
      !_touched ||
      await confirm(
        context,
        title: 'Discard changes?',
        message: 'The marks you changed are not saved.',
        yes: 'Discard',
        danger: true,
      );

  Future<void> _pickDate() async {
    final day = _day;
    if (day == null) return;
    if (day.lastPickable.isBefore(day.sessionStart)) {
      return showMessage(context, 'This session has not started yet.');
    }
    final initial = day.date.isBefore(day.sessionStart)
        ? day.sessionStart
        : day.date.isAfter(day.lastPickable)
        ? day.lastPickable
        : day.date;
    final picked = await showDatePicker(
      context: context,
      firstDate: day.sessionStart,
      lastDate: day.lastPickable,
      initialDate: initial,
    );
    if (picked != null && await _okToLeave()) _load(picked);
  }

  Future<void> _export() async {
    final file = await attempt(context, () => ref.read(attendanceRepositoryProvider).exportCsv(widget.offeringId));
    if (file == null || !mounted) return;
    final ok = await ref.read(fileAccessProvider).saveText(file.$2, file.$1);
    if (ok && mounted) showMessage(context, 'Saved ${file.$2}');
  }

  Future<void> _menu(String choice) async {
    final base = '/attendance/class/${widget.offeringId}';
    switch (choice) {
      case 'all_present':
        setState(() {
          for (final s in _students) {
            if (s.enrolled && !s.locked) {
              _marks[s.studentId] = _start(s);
            }
          }
          _touched = true;
        });
      case 'pick_date':
        await _pickDate();
      case 'history':
        if (!await _okToLeave() || !mounted) return;
        final opened = await context.push<String>('$base/history?pick=1');
        if (opened == null || !mounted) return; // a class chosen in the history: "2027-01-20 2027-01-19"
        final [date, forDay] = opened.split(' ');
        _load(DateTime.parse(date), DateTime.parse(forDay));
      case 'changes':
        if (!await _okToLeave() || !mounted) return;
        await context.push('$base/changes');
        if (mounted) _load(_day?.date, _day?.forDay); // something may have been reverted
      case 'summary':
        context.push('$base/summary');
      case 'export':
        await _export();
    }
  }

  @override
  Widget build(BuildContext context) {
    final info = widget.cover ? null : ref.watch(classInfoProvider(widget.offeringId)).value;
    final day = _day;
    final under = widget.cover ? day?.section : info?.title;
    return PopScope(
      canPop: !_touched,
      onPopInvokedWithResult: (didPop, _) async {
        if (!didPop && await _okToLeave() && context.mounted) {
          setState(() => _touched = false);
          Navigator.of(context).pop();
        }
      },
      child: Scaffold(
        appBar: AppBar(
          title: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text((widget.cover ? day?.subject : info?.subject.name) ?? 'Attendance', overflow: TextOverflow.ellipsis),
              if (under != null) Text(under, style: Theme.of(context).textTheme.bodySmall),
            ],
          ),
          actions: [
            PopupMenuButton<String>(
              key: const Key('sheet_menu'),
              onSelected: _menu,
              itemBuilder: (_) => [
                if (_canEdit)
                  PopupMenuItem(
                    key: const Key('menu_all_present'),
                    value: 'all_present',
                    child: Text(_students.any((s) => s.onLeave) ? 'Mark the others present' : 'Mark all present'),
                  ),
                if (!widget.cover) ...const [
                  PopupMenuItem(key: Key('menu_pick_date'), value: 'pick_date', child: Text('Pick a date')),
                  PopupMenuItem(key: Key('menu_history'), value: 'history', child: Text('See all')),
                  PopupMenuItem(key: Key('menu_summary'), value: 'summary', child: Text('Summary & marks')),
                  PopupMenuItem(key: Key('menu_changes'), value: 'changes', child: Text('Change history')),
                  PopupMenuItem(key: Key('menu_export'), value: 'export', child: Text('Export CSV')),
                ],
              ],
            ),
          ],
        ),
        body: switch ((day, _error)) {
          (_, final Object error) => Center(
            child: Column(
              mainAxisSize: MainAxisSize.min,
              children: [
                Padding(
                  padding: const EdgeInsets.all(24),
                  child: Text(errorText(error), textAlign: TextAlign.center),
                ),
                OutlinedButton(onPressed: () => _load(widget.date, widget.forDay), child: const Text('Try again')),
              ],
            ),
          ),
          (null, _) => const Center(child: CircularProgressIndicator()),
          (final AttendanceDay day, _) => _body(context, day),
        },
        bottomNavigationBar: day == null || !day.canEdit
            ? null
            : SafeArea(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(16, 8, 16, 12),
                  child: FilledButton.icon(
                    key: const Key('save_attendance'),
                    icon: _saving
                        ? const SizedBox.square(dimension: 18, child: CircularProgressIndicator(strokeWidth: 2))
                        : const Icon(Icons.save),
                    label: Text(_needsSave ? 'Save attendance' : 'Saved'),
                    onPressed: _needsSave && !_saving ? _save : null,
                  ),
                ),
              ),
      ),
    );
  }

  Widget _body(BuildContext context, AttendanceDay day) {
    final scheme = Theme.of(context).colorScheme;
    final counts = Counts.of([
      for (final s in _students)
        if (s.enrolled || s.mark != null) _marks[s.studentId],
    ]);
    final about = [
      if (day.time.isNotEmpty) day.time,
      ?roomText(day.room),
      if (day.moved) 'The class of ${shortDay(day.forDay)}',
      if (widget.cover)
        'You take this class today'
      else if (day.substitute != null)
        '${day.substitute} takes this class',
    ];
    final note = !day.canEdit
        ? (Icons.lock_outline, day.reason ?? 'Read only', 'sheet_locked')
        : !day.saved
        ? (
            Icons.info_outline,
            'Not saved yet. Everyone starts as Present${day.students.any((s) => s.onLeave) ? ', approved leave as Absent' : ''}: tap a box to change it.',
            'sheet_unsaved',
          )
        : (
            Icons.check_circle_outline,
            'Saved${day.takenBy == null ? '' : ' · first taken by ${day.takenBy}'}',
            'sheet_saved',
          );
    return Column(
      children: [
        Material(
          color: scheme.surfaceContainerHighest,
          child: ListTile(
            key: const Key('sheet_date'),
            leading: const Icon(Icons.event),
            title: Text(
              '${day.isToday ? 'Today · ' : ''}${niceDate(day.date)}',
              style: const TextStyle(fontWeight: FontWeight.w600),
            ),
            subtitle: about.isEmpty ? null : Text(about.join(' · '), key: const Key('sheet_about')),
            trailing: widget.cover ? null : const Icon(Icons.edit_calendar),
            onTap: widget.cover ? null : _pickDate,
          ),
        ),
        if (day.classes.length > 1 && !widget.cover)
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
            child: Wrap(
              spacing: 8,
              children: [
                for (final c in day.classes)
                  ChoiceChip(
                    key: Key('class_of_${ymd(c.forDay)}'),
                    label: Text(
                      '${c.time.isEmpty ? 'Class of ${shortDay(c.forDay)}' : c.time}${c.saved ? ' (taken)' : ''}',
                    ),
                    selected: ymd(c.forDay) == ymd(day.forDay),
                    onSelected: (_) async {
                      if (ymd(c.forDay) != ymd(day.forDay) && await _okToLeave()) _load(day.date, c.forDay);
                    },
                  ),
              ],
            ),
          ),
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
          child: Row(
            children: [
              Icon(note.$1, size: 18, color: day.canEdit ? scheme.primary : scheme.error),
              const SizedBox(width: 8),
              Expanded(
                child: Text(note.$2, key: Key(note.$3), style: Theme.of(context).textTheme.bodySmall),
              ),
            ],
          ),
        ),
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
          child: Wrap(
            spacing: 8,
            runSpacing: 4,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              for (final (m, n) in [(Mark.p, counts.p), (Mark.lp, counts.lp), (Mark.a, counts.a)])
                Chip(
                  key: Key('count_${m.code}'),
                  avatar: CircleAvatar(backgroundColor: m.color, radius: 8),
                  label: Text('${m.code} $n'),
                ),
              Text('${_students.where((s) => s.enrolled).length} students'),
            ],
          ),
        ),
        Expanded(
          child: _students.isEmpty
              ? const EmptyNote('No students are enrolled in this class yet.')
              : GridView.builder(
                  key: const Key('sheet_grid'),
                  padding: const EdgeInsets.fromLTRB(12, 0, 12, 16),
                  gridDelegate: const SliverGridDelegateWithMaxCrossAxisExtent(
                    maxCrossAxisExtent: 100,
                    mainAxisSpacing: 10,
                    crossAxisSpacing: 10,
                    childAspectRatio: 0.72,
                  ),
                  itemCount: _students.length,
                  itemBuilder: (context, i) {
                    final s = _students[i];
                    return _StudentBox(
                      student: s,
                      mark: _marks[s.studentId],
                      onTap: () => _tap(s),
                      onLongPress: () => _choose(s, canMark: day.canEdit && s.enrolled && !s.locked),
                    );
                  },
                ),
        ),
      ],
    );
  }
}

/// The square box with the student's initial and their mark.
class _StudentBox extends StatelessWidget {
  const _StudentBox({required this.student, required this.mark, required this.onTap, this.onLongPress});

  final DayStudent student;
  final Mark? mark;
  final VoidCallback onTap;
  final VoidCallback? onLongPress;

  @override
  Widget build(BuildContext context) {
    final color = mark?.color ?? Theme.of(context).disabledColor;
    return Opacity(
      opacity: student.enrolled ? 1 : 0.45,
      child: InkWell(
        key: Key('mark_${student.studentId}'),
        borderRadius: BorderRadius.circular(12),
        onTap: onTap,
        onLongPress: onLongPress,
        child: Column(
          children: [
            Expanded(
              child: Container(
                decoration: BoxDecoration(
                  color: color.withValues(alpha: 0.14),
                  border: Border.all(color: color, width: 2),
                  borderRadius: BorderRadius.circular(12),
                ),
                child: Stack(
                  children: [
                    Center(
                      child: Text(
                        student.initial,
                        style: TextStyle(fontSize: 30, fontWeight: FontWeight.w700, color: color),
                      ),
                    ),
                    if (student.locked)
                      Positioned(
                        left: 4,
                        top: 4,
                        child: Icon(
                          Icons.lock_outline,
                          key: Key('mark_locked_${student.studentId}'),
                          size: 16,
                          color: color,
                          semanticLabel: 'Set by ${student.correction!.by}',
                        ),
                      ),
                    if (student.onLeave)
                      Positioned(
                        right: 4,
                        top: 3,
                        child: Text(
                          'Leave',
                          key: Key('mark_leave_${student.studentId}'),
                          semanticsLabel: 'Approved leave',
                          style: TextStyle(fontSize: 11, fontWeight: FontWeight.w700, color: color),
                        ),
                      ),
                    Positioned(
                      right: 4,
                      bottom: 4,
                      child: Container(
                        padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 1),
                        decoration: BoxDecoration(color: color, borderRadius: BorderRadius.circular(6)),
                        child: Text(
                          mark?.code ?? '–',
                          key: Key('mark_code_${student.studentId}'),
                          style: const TextStyle(color: Colors.white, fontSize: 12, fontWeight: FontWeight.w700),
                        ),
                      ),
                    ),
                  ],
                ),
              ),
            ),
            const SizedBox(height: 4),
            Text(student.fullName, maxLines: 1, overflow: TextOverflow.ellipsis, style: const TextStyle(fontSize: 12)),
            Text(student.studentNo, maxLines: 1, style: Theme.of(context).textTheme.bodySmall),
          ],
        ),
      ),
    );
  }
}

/// Opens the sheet from a URL like /attendance/class/5?date=2027-01-20
/// and ...?date=2027-01-20&for=2027-01-19 for a class that was moved.
AttendanceSheetScreen sheetFromRoute(int id, Map<String, String> query, {bool cover = false}) => AttendanceSheetScreen(
  offeringId: id,
  date: DateTime.tryParse(query['date'] ?? ''),
  forDay: DateTime.tryParse(query['for'] ?? ''),
  cover: cover,
);
