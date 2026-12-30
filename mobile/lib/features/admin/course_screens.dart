/// Course tile (admin): programs (subjects, sections), academic sessions, classes,
/// and the timetable CSV that sets up whole sessions at once.
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/admin_models.dart';
import '../../data/models.dart';
import '../timetable/timetable_providers.dart';
import 'admin_common.dart';

const timetableCsvColumns = 'session,subject_code,section_name,employee_no';

class CourseAdminScreen extends ConsumerStatefulWidget {
  const CourseAdminScreen({super.key});

  @override
  ConsumerState<CourseAdminScreen> createState() => _CourseAdminScreenState();
}

class _CourseAdminScreenState extends ConsumerState<CourseAdminScreen> with SingleTickerProviderStateMixin {
  late final _tabs = TabController(length: 3, vsync: this)..addListener(() => setState(() {}));

  @override
  void dispose() {
    _tabs.dispose();
    super.dispose();
  }

  Future<void> _importTimetable() async {
    final data = await chooseImportData(context, ref);
    if (data == null || !mounted) return;
    final repo = ref.read(adminRepositoryProvider);
    final check = await attempt(context, () => repo.importTimetable(data, preview: true));
    if (check == null || !mounted) return;
    final go = await confirmImport(
      context,
      title: 'Import this timetable?',
      columns: check.columns,
      lines: _counts(check),
    );
    if (!go || !mounted) return;
    final r = await attempt(context, () => repo.importTimetable(data));
    if (r == null || !mounted) return;
    invalidateClasses(ref);
    forgetTimetable(ref);
    await showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        key: const Key('timetable_done'),
        title: const Text('Timetable imported'),
        content: Text(_counts(r).join('\n')),
        actions: [FilledButton(onPressed: () => Navigator.pop(context), child: const Text('OK'))],
      ),
    );
  }

  List<String> _counts(TimetableResult r) => [
    '${r.rows} rows read',
    '${r.classesCreated} new classes',
    '${r.teachersAssigned} teacher assignments',
    '${r.studentsEnrolled} student enrollments',
    if (r.timesSet > 0) '${r.timesSet} classes with a new time or room',
    for (final w in r.warnings) 'Please check: $w',
  ];

  void _timetableHelp() => showCsvHelp(
    context,
    title: 'Importing a timetable',
    columns: timetableCsvColumns,
    notes:
        'One row = in this session, this section studies this subject with this teacher.\n'
        'Example: Jan-Feb 2027,IT101,N,T001\n\n'
        'For every row the class is created (if new), the teacher is assigned and every student of '
        'the section is enrolled.\n'
        '• Sessions must exist first (Sessions tab); one file can cover a whole year.\n'
        '• employee_no can be empty (assign a teacher later).\n'
        '• Optional columns program_code and batch_year, only when names repeat across programs.\n'
        '• Optional: hour ("Day 1" = the first class of the Day shift in Class hours), or start_time and end_time; room; '
        'on_days ("Fri") when the time is only for these days.\n'
        '• CSV, Excel (.xlsx, .xls), .ods or rows pasted from Excel; names like "Term" or "Course Code" work too.\n'
        '• You see the counts before anything is saved.\n'
        '• If any row is wrong nothing changes. Uploading the same file again adds nothing twice.',
  );

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: const Text('Course'),
        actions: [
          PopupMenuButton<String>(
            key: const Key('course_menu'),
            onSelected: (v) => v == 'import' ? _importTimetable() : _timetableHelp(),
            itemBuilder: (_) => const [
              PopupMenuItem(value: 'import', key: Key('menu_timetable'), child: Text('Import timetable')),
              PopupMenuItem(value: 'help', child: Text('Timetable columns')),
            ],
          ),
        ],
        bottom: TabBar(
          controller: _tabs,
          tabs: const [
            Tab(key: Key('tab_programs'), text: 'Programs'),
            Tab(key: Key('tab_sessions'), text: 'Sessions'),
            Tab(key: Key('tab_classes'), text: 'Classes'),
          ],
        ),
      ),
      floatingActionButton: FloatingActionButton.extended(
        key: const Key('course_add'),
        icon: const Icon(Icons.add),
        label: Text(const ['Add program', 'Add session', 'Add class'][_tabs.index]),
        onPressed: () => switch (_tabs.index) {
          0 => editProgram(context, ref),
          1 => editSession(context, ref),
          _ => _classesKey.currentState?.addClass(),
        },
      ),
      body: TabBarView(
        controller: _tabs,
        children: [
          const _ProgramsTab(),
          const _SessionsTab(),
          _ClassesTab(key: _classesKey),
        ],
      ),
    );
  }

  final _classesKey = GlobalKey<_ClassesTabState>();
}

// =====================================================================
// Programs
// =====================================================================
class _ProgramsTab extends ConsumerWidget {
  const _ProgramsTab();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    return AsyncView<List<Program>>(
      value: ref.watch(programsProvider),
      onRetry: () => ref.invalidate(programsProvider),
      data: (programs) => programs.isEmpty
          ? const EmptyNote('No programs yet. Add one, e.g. BIT – Bachelor of IT.')
          : ListView(
              padding: const EdgeInsets.only(bottom: 96),
              children: [
                for (final p in programs)
                  ListTile(
                    key: Key('program_${p.id}'),
                    leading: const Icon(Icons.school_outlined),
                    title: Text(p.code),
                    subtitle: Text(p.name),
                    trailing: p.isActive ? const Icon(Icons.chevron_right) : const Tag('Inactive'),
                    onTap: () => context.push('/admin/programs/${p.id}'),
                  ),
              ],
            ),
    );
  }
}

Future<void> editProgram(BuildContext context, WidgetRef ref, [Program? p]) async {
  final values = await showFieldsDialog(
    context,
    title: p == null ? 'Add program' : 'Edit program',
    fields: [
      DialogField('code', 'Code (e.g. BIT)', initial: p?.code, required: true),
      DialogField('name', 'Name (e.g. Bachelor of IT)', initial: p?.name, required: true),
      DialogField(
        'total_credits',
        'Credits to finish, e.g. 120 (optional)',
        initial: p?.totalCredits?.replaceFirst(RegExp(r'\.0$'), ''),
        number: true,
      ),
    ],
  );
  if (values == null || !context.mounted) return;
  final saved = await attempt(
    context,
    () => ref
        .read(adminRepositoryProvider)
        .saveProgram(id: p?.id, code: values['code']!, name: values['name']!, totalCredits: values['total_credits']),
  );
  if (saved != null) ref.invalidate(programsProvider);
}

class ProgramScreen extends ConsumerWidget {
  const ProgramScreen({super.key, required this.id});
  final int id;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final program = ref.watch(programsProvider).value?.where((p) => p.id == id).firstOrNull;
    final repo = ref.read(adminRepositoryProvider);

    Future<void> editSubject([Subject? s]) async {
      final v = await showFieldsDialog(
        context,
        title: s == null ? 'Add subject' : 'Edit subject',
        fields: [
          DialogField('code', 'Code (e.g. IT101)', initial: s?.code, required: true),
          DialogField('name', 'Name', initial: s?.name, required: true),
          DialogField('credits', 'Credits (optional)', initial: s?.credits, number: true),
        ],
        onDelete: s == null ? null : () => repo.deleteSubject(s.id),
      );
      if (v == null || !context.mounted) return;
      if (v.isNotEmpty) {
        await attempt(
          context,
          () => repo.saveSubject(id: s?.id, programId: id, code: v['code']!, name: v['name']!, credits: v['credits']),
        );
      }
      ref.invalidate(subjectsProvider(id));
    }

    Future<void> editSection([Section? s]) async {
      final v = await showFieldsDialog(
        context,
        title: s == null ? 'Add section' : 'Edit section',
        fields: [
          DialogField('name', 'Name (e.g. N)', initial: s?.name, required: true),
          DialogField('batch', 'Batch year (optional)', initial: s?.batchYear?.toString(), number: true),
          DialogField(
            'seats',
            'Seats (optional)',
            initial: s?.seats?.toString(),
            number: true,
            help: 'New students warns when the section is full',
          ),
        ],
        onDelete: s == null ? null : () => repo.deleteSection(s.id),
      );
      if (v == null || !context.mounted) return;
      if (v.isNotEmpty) {
        await attempt(
          context,
          () => repo.saveSection(
            id: s?.id,
            programId: id,
            name: v['name']!,
            batchYear: int.tryParse(v['batch'] ?? ''),
            seats: int.tryParse(v['seats'] ?? ''),
          ),
        );
      }
      ref.invalidate(sectionsProvider(id));
    }

    Widget header(String text, VoidCallback onAdd, Key key) => Padding(
      padding: const EdgeInsets.fromLTRB(16, 16, 8, 0),
      child: Row(
        children: [
          Expanded(child: Text(text, style: Theme.of(context).textTheme.titleMedium)),
          TextButton.icon(key: key, onPressed: onAdd, icon: const Icon(Icons.add), label: const Text('Add')),
        ],
      ),
    );

    return Scaffold(
      appBar: AppBar(
        title: Text(program?.code ?? 'Program'),
        actions: [
          if (program != null)
            PopupMenuButton<String>(
              onSelected: (v) async {
                if (v == 'edit') return editProgram(context, ref, program);
                if (!await confirm(
                  context,
                  title: 'Delete ${program.code}?',
                  message: 'Only possible while it has no subjects, sections or people.',
                  yes: 'Delete',
                  danger: true,
                )) {
                  return;
                }
                if (!context.mounted) return;
                if (await attempt(context, () async => repo.deleteProgram(id).then((_) => true)) == true &&
                    context.mounted) {
                  ref.invalidate(programsProvider);
                  context.pop();
                }
              },
              itemBuilder: (_) => const [
                PopupMenuItem(value: 'edit', child: Text('Edit')),
                PopupMenuItem(value: 'delete', child: Text('Delete')),
              ],
            ),
        ],
      ),
      body: ListView(
        padding: const EdgeInsets.only(bottom: 32),
        children: [
          if (program != null) Padding(padding: const EdgeInsets.fromLTRB(16, 12, 16, 0), child: Text(program.name)),
          header('Subjects', editSubject, const Key('add_subject')),
          ...switch (ref.watch(subjectsProvider(id))) {
            AsyncData(value: final list) when list.isEmpty => [const EmptyNote('No subjects yet.')],
            AsyncData(value: final list) => [
              for (final s in list)
                ListTile(
                  key: Key('subject_${s.id}'),
                  title: Text(s.label),
                  subtitle: s.credits == null ? null : Text('${s.credits} credits'),
                  trailing: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      IconButton(
                        key: Key('parts_${s.id}'),
                        tooltip: 'Mark parts',
                        icon: const Icon(Icons.pie_chart_outline),
                        onPressed: () =>
                            context.push('/admin/subjects/${s.id}/parts?name=${Uri.encodeComponent(s.code)}'),
                      ),
                      if (s.isActive) const Icon(Icons.edit_outlined) else const Tag('Inactive'),
                    ],
                  ),
                  onTap: () => editSubject(s),
                ),
            ],
            AsyncError(:final error) => [EmptyNote(errorText(error))],
            _ => [
              const Padding(
                padding: EdgeInsets.all(16),
                child: Center(child: CircularProgressIndicator()),
              ),
            ],
          },
          const Divider(height: 32),
          header('Sections', editSection, const Key('add_section')),
          ...switch (ref.watch(sectionsProvider(id))) {
            AsyncData(value: final list) when list.isEmpty => [const EmptyNote('No sections yet.')],
            AsyncData(value: final list) => [
              for (final s in list)
                ListTile(
                  key: Key('section_${s.id}'),
                  title: Text('Section ${s.label}'),
                  subtitle: s.seats == null ? null : Text('${s.seats} ${s.seats == 1 ? 'seat' : 'seats'}'),
                  trailing: s.isActive ? const Icon(Icons.edit_outlined) : const Tag('Inactive'),
                  onTap: () => editSection(s),
                ),
            ],
            AsyncError(:final error) => [EmptyNote(errorText(error))],
            _ => [
              const Padding(
                padding: EdgeInsets.all(16),
                child: Center(child: CircularProgressIndicator()),
              ),
            ],
          },
        ],
      ),
    );
  }
}

// =====================================================================
// Sessions
// =====================================================================
String _date(DateTime d) => '${d.day}/${d.month}/${d.year}';

Color statusColor(BuildContext context, SessionStatus s) => switch (s) {
  SessionStatus.planned => Colors.orange,
  SessionStatus.current => Colors.green,
  SessionStatus.completed => Theme.of(context).colorScheme.outline,
};

class _SessionsTab extends ConsumerWidget {
  const _SessionsTab();

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final repo = ref.read(adminRepositoryProvider);

    Future<void> actions(AcademicSession s) async {
      final next = s.status.next;
      final choice = await showModalBottomSheet<String>(
        context: context,
        builder: (context) => SafeArea(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              ListTile(title: Text(s.name, style: Theme.of(context).textTheme.titleMedium)),
              // any direction: the next step first, then going back (to fix a mistake)
              for (final to in [?next, ...SessionStatus.values.where((x) => x != s.status && x != next)])
                ListTile(
                  key: Key(to == next ? 'session_next_status' : 'session_status_${to.name}'),
                  leading: Icon(to == next ? Icons.arrow_forward : Icons.undo),
                  title: Text(_statusAction(s.status, to)),
                  onTap: () => Navigator.pop(context, 'status:${to.name}'),
                ),
              ListTile(
                leading: const Icon(Icons.edit),
                title: const Text('Edit'),
                onTap: () => Navigator.pop(context, 'edit'),
              ),
              ListTile(
                leading: const Icon(Icons.delete_outline),
                title: const Text('Delete'),
                onTap: () => Navigator.pop(context, 'delete'),
              ),
            ],
          ),
        ),
      );
      if (!context.mounted || choice == null) return;
      switch (choice) {
        case 'edit':
          await editSession(context, ref, s);
        case final c when c.startsWith('status:'):
          final to = SessionStatus.parse(c.substring(7));
          final ok = await confirm(
            context,
            title: '${_statusAction(s.status, to)}: ${s.name}?',
            message: _statusEffect(s.status, to),
            yes: 'Yes',
          );
          if (!ok || !context.mounted) return;
          await attempt(context, () => repo.setSessionStatus(s.id, to));
          ref.invalidate(sessionsProvider);
          invalidateClasses(ref);
        case 'delete':
          if (!await confirm(
            context,
            title: 'Delete ${s.name}?',
            message: 'Only possible while it has no classes.',
            yes: 'Delete',
            danger: true,
          )) {
            return;
          }
          if (!context.mounted) return;
          await attempt(context, () => repo.deleteSession(s.id));
          ref.invalidate(sessionsProvider);
      }
    }

    return AsyncView<List<AcademicSession>>(
      value: ref.watch(sessionsProvider),
      onRetry: () => ref.invalidate(sessionsProvider),
      data: (sessions) => sessions.isEmpty
          ? const EmptyNote('No sessions yet. A session is a teaching period of about 2 months, e.g. "Jan-Feb 2027".')
          : ListView(
              padding: const EdgeInsets.only(bottom: 96),
              children: [
                for (final s in sessions)
                  ListTile(
                    key: Key('session_${s.id}'),
                    title: Text(s.name),
                    subtitle: Text(
                      '${_date(s.startDate)} – ${_date(s.endDate)} · ${s.weeks} weeks\n'
                      '${s.weekdaysText} · ${s.classDays} class days'
                      '${s.holidays.isEmpty ? '' : ' · ${s.holidays.length} holiday${s.holidays.length == 1 ? '' : 's'}'}',
                    ),
                    isThreeLine: true,
                    trailing: Tag(s.status.label, color: statusColor(context, s.status)),
                    onTap: () => actions(s),
                  ),
              ],
            ),
    );
  }
}

Future<void> editSession(BuildContext context, WidgetRef ref, [AcademicSession? s]) async {
  final saved = await showDialog<bool>(
    context: context,
    builder: (_) => _SessionDialog(session: s),
  );
  if (saved == true) ref.invalidate(sessionsProvider);
}

class _SessionDialog extends ConsumerStatefulWidget {
  const _SessionDialog({this.session});
  final AcademicSession? session;

  @override
  ConsumerState<_SessionDialog> createState() => _SessionDialogState();
}

class _SessionDialogState extends ConsumerState<_SessionDialog> {
  late final _name = TextEditingController(text: widget.session?.name);
  late final _weeks = TextEditingController(text: '${widget.session?.weeks ?? 8}');
  late DateTime? _start = widget.session?.startDate;
  late DateTime? _end = widget.session?.endDate;
  late final Set<int> _weekdays = {
    ...widget.session?.classWeekdays ?? const [1, 2, 3, 4, 5],
  };
  late final List<Holiday> _holidays = [...?widget.session?.holidays];
  String? _error;

  int? get _classDays => _start == null || _end == null || _end!.isBefore(_start!)
      ? null
      : classDayCount(_start!, _end!, _weekdays, _holidays.map((h) => h.date));

  Future<void> _addHoliday() async {
    if (_start == null || _end == null) {
      setState(() => _error = 'Choose the start and end dates first');
      return;
    }
    final day = await showDatePicker(context: context, initialDate: _start!, firstDate: _start!, lastDate: _end!);
    if (day == null || !mounted) return;
    final values = await showFieldsDialog(
      context,
      title: 'Holiday on ${_date(day)}',
      fields: const [DialogField('name', 'Name, e.g. Maghe Sankranti', required: true)],
    );
    final name = values?['name'];
    if (name == null || !mounted) return;
    setState(() {
      _holidays
        ..removeWhere((h) => ymd(h.date) == ymd(day))
        ..add(Holiday(day, name))
        ..sort((a, b) => a.date.compareTo(b.date));
    });
  }

  @override
  void dispose() {
    _name.dispose();
    _weeks.dispose();
    super.dispose();
  }

  Future<void> _pick(bool start) async {
    final now = DateTime.now();
    final d = await showDatePicker(
      context: context,
      initialDate: (start ? _start : _end ?? _start?.add(const Duration(days: 55))) ?? now,
      firstDate: DateTime(now.year - 5),
      lastDate: DateTime(now.year + 5),
    );
    if (d != null) setState(() => start ? _start = d : _end = d);
  }

  Future<void> _save() async {
    final weeks = int.tryParse(_weeks.text.trim());
    setState(
      () => _error = _name.text.trim().isEmpty
          ? 'Enter a name, e.g. Jan-Feb 2027'
          : _start == null || _end == null
          ? 'Choose the start and end dates'
          : _end!.isBefore(_start!)
          ? 'The end must be after the start'
          : weeks == null || weeks < 1 || weeks > 52
          ? 'Weeks must be 1–52'
          : _weekdays.isEmpty
          ? 'Pick at least one class day of the week'
          : _holidays.any((h) => h.date.isBefore(_start!) || h.date.isAfter(_end!))
          ? 'A holiday is outside the session dates'
          : null,
    );
    if (_error != null) return;
    final saved = await attempt(
      context,
      () => ref
          .read(adminRepositoryProvider)
          .saveSession(
            id: widget.session?.id,
            name: _name.text.trim(),
            start: _start!,
            end: _end!,
            weeks: weeks!,
            weekdays: _weekdays.toList()..sort(),
            holidays: _holidays,
          ),
    );
    if (saved != null && mounted) Navigator.pop(context, true);
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Text(widget.session == null ? 'Add session' : 'Edit session'),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            TextField(
              key: const Key('session_name'),
              controller: _name,
              decoration: const InputDecoration(labelText: 'Name', hintText: 'Jan-Feb 2027'),
            ),
            const SizedBox(height: 12),
            Row(
              children: [
                Expanded(
                  child: OutlinedButton(
                    key: const Key('session_start'),
                    onPressed: () => _pick(true),
                    child: Text(_start == null ? 'Start date' : _date(_start!)),
                  ),
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: OutlinedButton(
                    key: const Key('session_end'),
                    onPressed: () => _pick(false),
                    child: Text(_end == null ? 'End date' : _date(_end!)),
                  ),
                ),
              ],
            ),
            const SizedBox(height: 12),
            TextField(
              key: const Key('session_weeks'),
              controller: _weeks,
              keyboardType: TextInputType.number,
              decoration: const InputDecoration(labelText: 'Weeks'),
            ),
            const SizedBox(height: 12),
            const Align(alignment: Alignment.centerLeft, child: Text('Class days of the week')),
            Wrap(
              spacing: 4,
              children: [
                for (final e in weekdayShort.entries)
                  FilterChip(
                    key: Key('weekday_${e.key}'),
                    label: Text(e.value),
                    selected: _weekdays.contains(e.key),
                    onSelected: (on) => setState(() => on ? _weekdays.add(e.key) : _weekdays.remove(e.key)),
                  ),
              ],
            ),
            const SizedBox(height: 8),
            Row(
              children: [
                const Expanded(child: Text('Holidays')),
                TextButton.icon(
                  key: const Key('holiday_add'),
                  onPressed: _addHoliday,
                  icon: const Icon(Icons.add),
                  label: const Text('Add'),
                ),
              ],
            ),
            for (final h in _holidays)
              ListTile(
                key: Key('holiday_${ymd(h.date)}'),
                dense: true,
                contentPadding: EdgeInsets.zero,
                title: Text(h.name),
                subtitle: Text(_date(h.date)),
                trailing: IconButton(
                  tooltip: 'Remove',
                  icon: const Icon(Icons.close),
                  onPressed: () => setState(() => _holidays.remove(h)),
                ),
              ),
            if (_classDays != null)
              Padding(
                padding: const EdgeInsets.only(top: 8),
                child: Text(
                  '$_classDays class days',
                  key: const Key('session_class_days'),
                  style: Theme.of(context).textTheme.titleMedium,
                ),
              ),
            if (widget.session == null)
              const Padding(
                padding: EdgeInsets.only(top: 12),
                child: Text('New sessions start as "Planned": only admins see them until you make them current.'),
              ),
            if (_error != null)
              Padding(
                padding: const EdgeInsets.only(top: 12),
                child: Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
              ),
          ],
        ),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
        FilledButton(key: const Key('session_save'), onPressed: _save, child: const Text('Save')),
      ],
    );
  }
}

// =====================================================================
// Classes
// =====================================================================
class _ClassesTab extends ConsumerStatefulWidget {
  const _ClassesTab({super.key});

  @override
  ConsumerState<_ClassesTab> createState() => _ClassesTabState();
}

class _ClassesTabState extends ConsumerState<_ClassesTab> {
  int? _sessionId; // null until sessions load: then the current one
  int? _programId;

  int? _defaultSession(List<AcademicSession> sessions) =>
      (sessions.where((s) => s.status == SessionStatus.current).firstOrNull ?? sessions.firstOrNull)?.id;

  Future<void> addClass() async {
    final sessions = ref.read(sessionsProvider).value ?? const [];
    final sessionId = _sessionId ?? _defaultSession(sessions);
    if (sessionId == null) {
      showMessage(context, 'Add a session first (Sessions tab).');
      return;
    }
    final created = await showDialog<Offering>(
      context: context,
      builder: (_) => _AddClassDialog(sessionId: sessionId, programId: _programId),
    );
    if (created == null || !mounted) return;
    invalidateClasses(ref);
    context.push('/admin/classes/${created.id}');
  }

  @override
  Widget build(BuildContext context) {
    final sessions = ref.watch(sessionsProvider);
    return AsyncView<List<AcademicSession>>(
      value: sessions,
      onRetry: () => ref.invalidate(sessionsProvider),
      data: (list) {
        if (list.isEmpty) return const EmptyNote('Add a session first (Sessions tab), then its classes.');
        final sessionId = list.any((s) => s.id == _sessionId) ? _sessionId! : _defaultSession(list)!;
        final offerings = ref.watch(offeringsProvider((sessionId: sessionId, programId: _programId)));
        return Column(
          children: [
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
              child: Row(
                children: [
                  Expanded(
                    child: DropdownButtonFormField<int>(
                      key: const Key('classes_session'),
                      initialValue: sessionId,
                      isExpanded: true,
                      decoration: const InputDecoration(labelText: 'Session'),
                      items: [
                        for (final s in list)
                          DropdownMenuItem(
                            value: s.id,
                            child: Text('${s.name} (${s.status.label})', overflow: TextOverflow.ellipsis),
                          ),
                      ],
                      onChanged: (v) => setState(() => _sessionId = v),
                    ),
                  ),
                  const SizedBox(width: 12),
                  Expanded(
                    child: ProgramDropdown(
                      noneLabel: 'All programs',
                      value: _programId,
                      onChanged: (v) => setState(() => _programId = v),
                    ),
                  ),
                ],
              ),
            ),
            Expanded(
              child: AsyncView<List<Offering>>(
                value: offerings,
                onRetry: () => ref.invalidate(offeringsProvider),
                data: (items) => items.isEmpty
                    ? const EmptyNote(
                        'No classes in this session yet. Tap "Add class", or import a timetable CSV '
                        '(menu, top right).',
                      )
                    : ListView(
                        padding: const EdgeInsets.only(bottom: 96),
                        children: [
                          for (final o in items)
                            ListTile(
                              key: Key('class_${o.id}'),
                              leading: const Icon(Icons.class_outlined),
                              title: Text(o.title),
                              subtitle: Text(
                                '${o.subject.name}\n'
                                '${o.teachers.isEmpty ? 'No teacher yet' : o.teachers.map((t) => t.fullName).join(', ')}',
                              ),
                              isThreeLine: true,
                              onTap: () => context.push('/admin/classes/${o.id}'),
                            ),
                        ],
                      ),
              ),
            ),
          ],
        );
      },
    );
  }
}

class _AddClassDialog extends ConsumerStatefulWidget {
  const _AddClassDialog({required this.sessionId, this.programId});
  final int sessionId;
  final int? programId;

  @override
  ConsumerState<_AddClassDialog> createState() => _AddClassDialogState();
}

class _AddClassDialogState extends ConsumerState<_AddClassDialog> {
  late int? _programId = widget.programId;
  int? _subjectId;
  int? _sectionId;
  String? _error;

  Future<void> _save() async {
    if (_subjectId == null || _sectionId == null) {
      setState(() => _error = 'Choose a subject and a section');
      return;
    }
    final o = await attempt(
      context,
      () => ref
          .read(adminRepositoryProvider)
          .createOffering(subjectId: _subjectId!, sectionId: _sectionId!, sessionId: widget.sessionId),
    );
    if (o != null && mounted) Navigator.pop(context, o);
  }

  @override
  Widget build(BuildContext context) {
    final session = ref.watch(sessionsProvider).value?.where((s) => s.id == widget.sessionId).firstOrNull;
    final subjects = _programId == null
        ? const <Subject>[]
        : ref.watch(subjectsProvider(_programId!)).value ?? const [];
    return AlertDialog(
      title: const Text('Add class'),
      content: SingleChildScrollView(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Text('Session: ${session?.name ?? ''}'),
            const SizedBox(height: 12),
            ProgramDropdown(
              value: _programId,
              onChanged: (v) => setState(() {
                _programId = v;
                _subjectId = null;
                _sectionId = null;
              }),
            ),
            const SizedBox(height: 12),
            DropdownButtonFormField<int>(
              key: ValueKey('add_class_subject_$_programId'),
              initialValue: _subjectId,
              isExpanded: true,
              decoration: const InputDecoration(labelText: 'Subject'),
              items: [
                for (final s in subjects.where((s) => s.isActive)) DropdownMenuItem(value: s.id, child: Text(s.label)),
              ],
              onChanged: (v) => setState(() => _subjectId = v),
            ),
            const SizedBox(height: 12),
            SectionDropdown(
              programId: _programId,
              value: _sectionId,
              noneLabel: '—',
              onChanged: (v) => setState(() => _sectionId = v),
            ),
            if (_error != null)
              Padding(
                padding: const EdgeInsets.only(top: 12),
                child: Text(_error!, style: TextStyle(color: Theme.of(context).colorScheme.error)),
              ),
          ],
        ),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
        FilledButton(key: const Key('add_class_save'), onPressed: _save, child: const Text('Create')),
      ],
    );
  }
}

// =====================================================================
// One class: teachers and students
// =====================================================================
class OfferingScreen extends ConsumerWidget {
  const OfferingScreen({super.key, required this.id});
  final int id;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final repo = ref.read(adminRepositoryProvider);
    final value = ref.watch(offeringProvider(id));
    void refresh() => invalidateClasses(ref);

    Future<void> assignTeacher(Offering o) async {
      final picked = await pickPeople(context, role: Role.teacher, title: 'Assign teacher', multiple: false);
      if (picked == null || picked.isEmpty || !context.mounted) return;
      await attempt(context, () => repo.assignTeacher(o.id, picked.first.id));
      refresh();
    }

    Future<void> removeTeacher(Offering o, PersonBrief t) async {
      if (!await confirm(
        context,
        title: 'Remove ${t.fullName}?',
        message: 'They will no longer see ${o.title}.',
        yes: 'Remove',
      )) {
        return;
      }
      if (!context.mounted) return;
      await attempt(context, () => repo.removeTeacher(o.id, t.id));
      refresh();
    }

    Future<void> enrollSection(Offering o) async {
      final n = await attempt(context, () => repo.enrollWholeSection(o.id));
      if (n == null || !context.mounted) return;
      showMessage(
        context,
        n == 0 ? 'Everyone in section ${o.section.name} is already enrolled' : '$n students enrolled',
      );
      refresh();
    }

    Future<void> addStudents(Offering o) async {
      final picked = await pickPeople(
        context,
        role: Role.student,
        title: 'Add students',
        multiple: true,
        programId: o.program.id,
      );
      if (picked == null || picked.isEmpty || !context.mounted) return;
      final n = await attempt(context, () => repo.enrollStudents(o.id, [for (final p in picked) p.id]));
      if (n != null && context.mounted) showMessage(context, '$n students enrolled');
      refresh();
    }

    Future<void> removeStudent(Offering o, EnrolledStudent s) async {
      if (!await confirm(
        context,
        title: 'Remove ${s.fullName}?',
        message: 'They are taken out of ${o.title}.',
        yes: 'Remove',
      )) {
        return;
      }
      if (!context.mounted) return;
      await attempt(context, () => repo.removeEnrollment(o.id, s.studentId));
      refresh();
    }

    Future<void> editAttendanceMax(Offering o) async {
      final values = await showFieldsDialog(
        context,
        title: 'Attendance marks for ${o.title}',
        fields: [
          DialogField(
            'max',
            '100% attendance = marks (empty = college setting)',
            initial: o.attendanceMaxMarks == null ? null : marksLabel(o.attendanceMaxMarks!),
            number: true,
          ),
        ],
      );
      if (values == null || !context.mounted) return;
      final max = values['max'] == null ? null : double.parse(values['max']!);
      if (max != null && (max <= 0 || max > 1000)) {
        showMessage(context, 'Marks must be from 1 to 1000');
        return;
      }
      final saved = await attempt(context, () => repo.setAttendanceMax(o, max));
      if (saved != null && context.mounted) {
        showMessage(context, 'Saved');
        refresh();
      }
    }

    Future<void> deleteClass(Offering o) async {
      if (!await confirm(
        context,
        title: 'Delete ${o.title}?',
        message: 'Only possible while it has no attendance or other records.',
        yes: 'Delete',
        danger: true,
      )) {
        return;
      }
      if (!context.mounted) return;
      final ok = await attempt(context, () => repo.deleteOffering(o.id).then((_) => true));
      if (ok == true && context.mounted) {
        refresh();
        context.pop();
      }
    }

    return Scaffold(
      appBar: AppBar(
        title: Text(value.value?.title ?? 'Class'),
        actions: [
          if (value case AsyncData(value: final o))
            IconButton(
              key: const Key('delete_class'),
              tooltip: 'Delete class',
              icon: const Icon(Icons.delete_outline),
              onPressed: () => deleteClass(o),
            ),
        ],
      ),
      body: AsyncView<Offering>(
        value: value,
        onRetry: refresh,
        data: (o) {
          final theme = Theme.of(context);
          final students = ref.watch(enrollmentsProvider(o.id));
          return RefreshIndicator(
            onRefresh: () async => refresh(),
            child: ListView(
              padding: const EdgeInsets.only(bottom: 32),
              children: [
                ListTile(
                  title: Text(o.subject.name, style: theme.textTheme.titleLarge),
                  subtitle: Text('${o.program.code} · Section ${o.section.name} · ${o.session.name}'),
                  trailing: Tag(o.sessionStatus.label, color: statusColor(context, o.sessionStatus)),
                ),
                ListTile(
                  key: const Key('attendance_max'),
                  leading: const Icon(Icons.how_to_reg),
                  title: Text(
                    o.attendanceMaxMarks == null
                        ? '100% attendance = college setting (68 marks)'
                        : '100% attendance = ${marksLabel(o.attendanceMaxMarks!)} marks',
                  ),
                  subtitle: const Text('Can be changed any time; the marks are worked out when the session ends.'),
                  trailing: const Icon(Icons.edit_outlined),
                  onTap: () => editAttendanceMax(o),
                ),
                ListTile(
                  key: const Key('class_times'),
                  leading: const Icon(Icons.schedule),
                  title: const Text('Time and room'),
                  subtitle: Text(ref.watch(classTimesProvider(o.id)).value?.text ?? ''),
                  trailing: const Icon(Icons.edit_outlined),
                  onTap: () => context.push('/admin/classes/${o.id}/times'),
                ),
                ListTile(
                  key: const Key('class_resources'),
                  leading: const Icon(Icons.folder_outlined),
                  title: const Text('Resources'),
                  subtitle: const Text('Documents and links for the students of this class'),
                  trailing: const Icon(Icons.chevron_right),
                  onTap: () => context.push('/resources/class/${o.id}'),
                ),
                const Divider(),
                ListTile(
                  title: Text('Teachers', style: theme.textTheme.titleMedium),
                  trailing: TextButton.icon(
                    key: const Key('assign_teacher'),
                    onPressed: () => assignTeacher(o),
                    icon: const Icon(Icons.person_add_alt),
                    label: const Text('Assign'),
                  ),
                ),
                if (o.teachers.isEmpty) const EmptyNote('No teacher yet.'),
                for (final t in o.teachers)
                  ListTile(
                    key: Key('teacher_${t.id}'),
                    leading: const Icon(Icons.co_present_outlined),
                    title: Text(t.fullName),
                    subtitle: Text(t.loginId),
                    trailing: IconButton(
                      tooltip: 'Remove',
                      icon: const Icon(Icons.close),
                      onPressed: () => removeTeacher(o, t),
                    ),
                  ),
                const Divider(),
                ListTile(
                  title: Text(
                    students.hasValue ? 'Students (${students.requireValue.length})' : 'Students',
                    style: theme.textTheme.titleMedium,
                  ),
                ),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 16),
                  child: Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      FilledButton.icon(
                        key: const Key('enroll_section'),
                        onPressed: () => enrollSection(o),
                        icon: const Icon(Icons.groups),
                        label: Text('Enroll whole section ${o.section.name}'),
                      ),
                      OutlinedButton.icon(
                        key: const Key('add_students'),
                        onPressed: () => addStudents(o),
                        icon: const Icon(Icons.person_add_alt_1),
                        label: const Text('Add students'),
                      ),
                    ],
                  ),
                ),
                ...switch (students) {
                  AsyncData(value: final list) when list.isEmpty => [const EmptyNote('Nobody enrolled yet.')],
                  AsyncData(value: final list) => [
                    for (final s in list)
                      ListTile(
                        key: Key('enrolled_${s.studentId}'),
                        dense: true,
                        title: Text(s.fullName),
                        subtitle: Text(s.studentNo),
                        trailing: IconButton(
                          tooltip: 'Remove',
                          icon: const Icon(Icons.close),
                          onPressed: () => removeStudent(o, s),
                        ),
                      ),
                  ],
                  AsyncError(:final error) => [EmptyNote(errorText(error))],
                  _ => [
                    const Padding(
                      padding: EdgeInsets.all(16),
                      child: Center(child: CircularProgressIndicator()),
                    ),
                  ],
                },
              ],
            ),
          );
        },
      ),
    );
  }
}

// =====================================================================
// Small reusable dialogs
// =====================================================================
class DialogField {
  const DialogField(this.key, this.label, {this.initial, this.required = false, this.number = false, this.help});
  final String key;
  final String label;
  final String? initial;
  final bool required;
  final bool number;
  final String? help;
}

/// A dialog with text fields. Returns the values, `{}` after a delete, or null when cancelled.
Future<Map<String, String?>?> showFieldsDialog(
  BuildContext context, {
  required String title,
  required List<DialogField> fields,
  Future<void> Function()? onDelete,
}) {
  final controllers = {for (final f in fields) f.key: TextEditingController(text: f.initial)};
  final form = GlobalKey<FormState>();
  return showDialog<Map<String, String?>>(
    context: context,
    builder: (context) => AlertDialog(
      title: Text(title),
      content: Form(
        key: form,
        child: SingleChildScrollView(
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              for (final f in fields)
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: TextFormField(
                    key: Key('dlg_${f.key}'),
                    controller: controllers[f.key],
                    keyboardType: f.number ? TextInputType.number : null,
                    decoration: InputDecoration(labelText: f.label, helperText: f.help, helperMaxLines: 2),
                    validator: (v) {
                      final value = (v ?? '').trim();
                      if (f.required && value.isEmpty) return 'Required';
                      if (f.number && value.isNotEmpty && num.tryParse(value) == null) return 'Must be a number';
                      return null;
                    },
                  ),
                ),
            ],
          ),
        ),
      ),
      actions: [
        if (onDelete != null)
          TextButton(
            onPressed: () async {
              if (!await confirm(
                context,
                title: 'Delete?',
                message: 'Only possible while nothing uses it.',
                yes: 'Delete',
                danger: true,
              )) {
                return;
              }
              if (!context.mounted) return;
              final ok = await attempt(context, () => onDelete().then((_) => true));
              if (ok == true && context.mounted) Navigator.pop(context, <String, String?>{});
            },
            child: Text('Delete', style: TextStyle(color: Theme.of(context).colorScheme.error)),
          ),
        TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
        FilledButton(
          key: const Key('dlg_save'),
          onPressed: () {
            if (!form.currentState!.validate()) return;
            Navigator.pop(context, {
              for (final e in controllers.entries) e.key: e.value.text.trim().isEmpty ? null : e.value.text.trim(),
            });
          },
          child: const Text('Save'),
        ),
      ],
    ),
  );
}

/// Search and choose teachers or students. Returns the chosen people, or null when cancelled.
Future<List<Person>?> pickPeople(
  BuildContext context, {
  required Role role,
  required String title,
  required bool multiple,
  int? programId,
}) => showDialog<List<Person>>(
  context: context,
  builder: (_) => _PeoplePicker(role: role, title: title, multiple: multiple, programId: programId),
);

class _PeoplePicker extends ConsumerStatefulWidget {
  const _PeoplePicker({required this.role, required this.title, required this.multiple, this.programId});
  final Role role;
  final String title;
  final bool multiple;
  final int? programId;

  @override
  ConsumerState<_PeoplePicker> createState() => _PeoplePickerState();
}

class _PeoplePickerState extends ConsumerState<_PeoplePicker> {
  final _search = TextEditingController();
  final _chosen = <int, Person>{};
  List<Person>? _results;
  Object? _error;
  int _request = 0;

  @override
  void initState() {
    super.initState();
    _find();
  }

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  Future<void> _find() async {
    final request = ++_request;
    try {
      final r = await ref
          .read(adminRepositoryProvider)
          .people(widget.role, search: _search.text.trim(), programId: widget.programId);
      if (mounted && request == _request) setState(() => _results = r);
    } catch (e) {
      if (mounted && request == _request) setState(() => _error = e);
    }
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Text(widget.title),
      content: SizedBox(
        width: double.maxFinite,
        height: 420,
        child: Column(
          children: [
            TextField(
              key: const Key('picker_search'),
              controller: _search,
              onChanged: (_) => _find(),
              decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Search name or ID'),
            ),
            const SizedBox(height: 8),
            Expanded(
              child: _error != null
                  ? EmptyNote(errorText(_error!))
                  : _results == null
                  ? const Center(child: CircularProgressIndicator())
                  : _results!.isEmpty
                  ? const EmptyNote('Nobody found.')
                  : ListView(
                      children: [
                        for (final p in _results!)
                          widget.multiple
                              ? CheckboxListTile(
                                  key: Key('pick_${p.id}'),
                                  value: _chosen.containsKey(p.id),
                                  title: Text(p.fullName),
                                  subtitle: Text([p.loginId, if (p.placement.isNotEmpty) p.placement].join(' · ')),
                                  onChanged: (v) =>
                                      setState(() => v == true ? _chosen[p.id] = p : _chosen.remove(p.id)),
                                )
                              : ListTile(
                                  key: Key('pick_${p.id}'),
                                  title: Text(p.fullName),
                                  subtitle: Text([p.loginId, if (p.placement.isNotEmpty) p.placement].join(' · ')),
                                  onTap: () => Navigator.pop(context, [p]),
                                ),
                      ],
                    ),
            ),
          ],
        ),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
        if (widget.multiple)
          FilledButton(
            key: const Key('picker_done'),
            onPressed: _chosen.isEmpty ? null : () => Navigator.pop(context, _chosen.values.toList()),
            child: Text('Add ${_chosen.length}'),
          ),
      ],
    );
  }
}

/// 68.0 -> "68", 47.5 -> "47.5"
String marksLabel(double v) => v == v.roundToDouble() ? v.toInt().toString() : v.toString();

/// The menu text for moving a session from [from] to [to].
String _statusAction(SessionStatus from, SessionStatus to) => switch (to) {
  SessionStatus.current => from == SessionStatus.completed ? 'Reopen (make current again)' : 'Make current',
  SessionStatus.completed => 'Mark completed',
  SessionStatus.planned => 'Back to planned',
};

/// What changing the status does, in plain words (shown before confirming).
String _statusEffect(SessionStatus from, SessionStatus to) => switch (to) {
  SessionStatus.current when from == SessionStatus.completed =>
    'Teachers can mark attendance, create assignments and type marks again. Attendance marks and '
        'totals are hidden until it is completed again, and published grades are unpublished: '
        'teachers check and publish them again.',
  SessionStatus.current => 'Teachers and students will see its classes from now on.',
  SessionStatus.completed =>
    'It becomes a previous session. Attendance marks and totals are worked out; teachers can no '
        'longer change marks (only the admin) and can publish the grades to students.',
  SessionStatus.planned =>
    'Only admins will see it. Teachers and students no longer see its classes until it is made current again.'
        '${from == SessionStatus.completed ? ' Published grades are unpublished.' : ''}',
};
