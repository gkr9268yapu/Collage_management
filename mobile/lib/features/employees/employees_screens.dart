/// Employees: everybody who works at the college, teachers and others (Stage 16). HR adds and changes, the founder and
/// management look. Also my own details as an employee.
library;

import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/admin_models.dart';
import '../../data/attendance_models.dart' show niceDate;
import '../../data/employee_models.dart';
import '../../data/employee_repository.dart';
import '../../data/grade_models.dart' show num2;
import '../../data/models.dart' show Brief, Role;
import '../admin/admin_common.dart';
import '../admin/detail_boxes.dart';
import '../admin/people_screens.dart' show FormColumn;
import '../auth/auth_controller.dart';
import '../office/office_common.dart' show NoteBox;
import '../office/soft.dart';
import '../profile/person_avatar.dart';
import '../students/detail_cards.dart';
import '../timetable/timetable_common.dart' show SoftPage, substituteColor;
import '../timetable/timetable_screen.dart' show WeekView;
import 'leave_common.dart';
import 'salary_screens.dart' show EmployeeSalaryTab;
import 'times_common.dart' show ClockTile;
import 'times_screens.dart' show EmployeeTimesTab;

const _shows = {'working': 'Working', 'missing': 'Details missing', 'left': 'Left', 'all': 'All'};

Tag employeeTag(BuildContext context, Employee e) {
  final scheme = Theme.of(context).colorScheme;
  if (e.left) return Tag('Left', color: scheme.outline);
  if (e.state == 'leaving') return Tag('Last day ${niceDate(e.lastDay!)}', color: const Color(0xFFC77700));
  if (!e.isActive) return Tag('Login is off', color: scheme.error);
  return e.waitsForLogin
      ? Tag('Not logged in yet', color: scheme.outline)
      : Tag('Working', color: substituteColor(context));
}

// =====================================================================
// The list
// =====================================================================
class EmployeesScreen extends ConsumerStatefulWidget {
  const EmployeesScreen({super.key});

  @override
  ConsumerState<EmployeesScreen> createState() => _EmployeesScreenState();
}

class _EmployeesScreenState extends ConsumerState<EmployeesScreen> {
  final _list = GlobalKey<_EmployeeListState>();

  Future<void> _add() async {
    final made = await context.push<NewAccount>('/office/employees/new');
    if (made == null || !mounted) return;
    await showTemporaryPassword(
      context,
      loginId: made.loginId,
      name: made.fullName,
      password: made.temporaryPassword,
      validUntil: made.validUntil,
    );
    await _list.currentState?._load();
  }

  Future<void> _import() async {
    final repo = ref.read(employeeRepositoryProvider);
    final data = await chooseImportData(context, ref);
    if (data == null || !mounted) return;
    final check = await attempt(context, () => repo.checkImport(data));
    if (check == null || !mounted) return;
    final go = await confirmImport(
      context,
      title: 'Add ${many(check.people.length, 'employee')}?',
      columns: check.columns,
      lines: check.people,
    );
    if (!go || !mounted) return;
    final made = await attempt(context, () => repo.import(data));
    if (made == null || !mounted) return;
    await showImportedAccounts(context, ref, Role.staff, made);
    ref.invalidate(employeeChoicesProvider); // new departments
    await _list.currentState?._load();
  }

  Future<void> _departments() async {
    await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => const DepartmentsScreen()));
    ref.invalidate(employeeChoicesProvider);
    if (mounted) await _list.currentState?._load();
  }

  @override
  Widget build(BuildContext context) {
    final auth = ref.watch(authControllerProvider);
    final hr = auth is LoggedIn && auth.user.isHr;
    return SoftPage(
      title: 'Employees',
      actions: [
        if (hr) ...[
          IconButton(
            key: const Key('add_employee'),
            tooltip: 'Add an employee',
            icon: const Icon(Icons.person_add_alt_1),
            onPressed: _add,
          ),
          PopupMenuButton<String>(
            key: const Key('employees_menu'),
            onSelected: (v) => switch (v) {
              'import' => _import(),
              'departments' => _departments(),
              _ => showCsvHelp(
                context,
                title: 'Importing employees',
                columns: 'full_name,kind,position,department,program_code,work_time,first_day',
                notes:
                    'Required: full_name and kind (teacher or other). The system makes the login IDs. Do you have your '
                    'own IDs? Add the column employee_no.\n'
                    'work_time is full time or part time, first_day is a date like 2026-01-15.\n'
                    'Every detail (phone, email, address, national_id, pan ...) can be a column too.\n'
                    'You see who will be added before anything is saved. If any row is wrong, nobody is added and '
                    'every problem is listed.',
              ),
            },
            itemBuilder: (_) => const [
              PopupMenuItem(key: Key('menu_import'), value: 'import', child: Text('Import (file or paste)')),
              PopupMenuItem(value: 'help', child: Text('Import columns')),
              PopupMenuItem(key: Key('menu_departments'), value: 'departments', child: Text('Departments')),
            ],
          ),
        ],
      ],
      body: _EmployeeList(
        key: _list,
        onOpen: (e) async {
          await context.push('/office/employees/${e.who.id}');
          if (mounted) await _list.currentState?._load();
        },
      ),
    );
  }
}

/// HR writes a leave: for whom?
class WhoScreen extends ConsumerWidget {
  const WhoScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final auth = ref.watch(authControllerProvider);
    final me = auth is LoggedIn ? auth.user.id : 0;
    return SoftPage(
      title: 'Who is on leave?',
      body: _EmployeeList(
        filters: false,
        onOpen: (e) => e.who.id == me
            ? showMessage(context, 'For your own leave, use the page My leave')
            : Navigator.pop(context, e),
      ),
    );
  }
}

class _EmployeeList extends ConsumerStatefulWidget {
  const _EmployeeList({super.key, required this.onOpen, this.filters = true});
  final ValueChanged<Employee> onOpen;
  final bool filters;

  @override
  ConsumerState<_EmployeeList> createState() => _EmployeeListState();
}

class _EmployeeListState extends ConsumerState<_EmployeeList> {
  final _search = TextEditingController();
  Timer? _debounce;
  bool _teachers = true;
  int? _department;
  bool? _partTime;
  String _show = 'working';
  EmployeesPage? _page; // the numbers
  List<Employee> _items = const [];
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
          .employees(
            teachers: widget.filters ? _teachers : null,
            search: _search.text.trim(),
            departmentId: _department,
            partTime: _partTime,
            show: _show,
            offset: more ? _items.length : 0,
          );
      if (!mounted || request != _request) return;
      setState(() {
        _page = page;
        _items = [if (more) ..._items, ...page.employees];
        _more = page.employees.length == EmployeeRepository.pageSize;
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

  void _set(VoidCallback change) {
    setState(() {
      change();
      _items = const [];
    });
    _load();
  }

  @override
  Widget build(BuildContext context) => Column(
    children: [
      if (widget.filters)
        Padding(
          padding: const EdgeInsets.fromLTRB(softGap, 0, softGap, 8),
          child: SegmentedButton<bool>(
            key: const Key('employees_kind'),
            showSelectedIcon: false,
            expandedInsets: EdgeInsets.zero,
            segments: [
              ButtonSegment(value: true, label: Text('Teachers${_page == null ? '' : ' (${_page!.teachers})'}')),
              ButtonSegment(value: false, label: Text('Others${_page == null ? '' : ' (${_page!.others})'}')),
            ],
            selected: {_teachers},
            onSelectionChanged: (v) => _set(() => _teachers = v.single),
          ),
        ),
      Padding(
        padding: const EdgeInsets.symmetric(horizontal: softGap),
        child: TextField(
          key: const Key('employees_search'),
          controller: _search,
          onChanged: (_) {
            _debounce?.cancel();
            _debounce = Timer(const Duration(milliseconds: 400), () => _set(() {}));
          },
          decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Name or ID'),
        ),
      ),
      if (widget.filters) _filters() else const SizedBox(height: 12),
      Expanded(child: _rows()),
    ],
  );

  Widget _filters() {
    final departments = ref.watch(employeeChoicesProvider).value?.departments ?? const <Department>[];
    return SingleChildScrollView(
      scrollDirection: Axis.horizontal,
      padding: const EdgeInsets.symmetric(horizontal: softGap, vertical: 8),
      child: Row(
        spacing: 8,
        children: [
          for (final MapEntry(key: show, value: label) in _shows.entries)
            ChoiceChip(
              key: Key('show_$show'),
              label: Text(show == 'missing' && (_page?.missing ?? 0) > 0 ? '$label (${_page!.missing})' : label),
              selected: _show == show,
              onSelected: (_) => _set(() => _show = show),
            ),
          for (final part in [false, true])
            FilterChip(
              key: Key(part ? 'part_time' : 'full_time'),
              label: Text(workTime(part)!),
              selected: _partTime == part,
              onSelected: (on) => _set(() => _partTime = on ? part : null),
            ),
          for (final d in departments)
            FilterChip(
              key: Key('department_${d.id}'),
              label: Text(d.name),
              selected: _department == d.id,
              onSelected: (on) => _set(() => _department = on ? d.id : null),
            ),
        ],
      ),
    );
  }

  Widget _rows() {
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
        key: const Key('employees_list'),
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(softGap, 0, softGap, softGap),
        children: [
          if (_items.isEmpty)
            const EmptyNote('Nobody here.')
          else
            SoftCard(
              children: [
                for (final (i, e) in _items.indexed) ...[
                  if (i > 0) Divider(height: 1, color: s.line),
                  InkWell(
                    key: Key('employee_${e.who.id}'),
                    borderRadius: BorderRadius.circular(12),
                    onTap: () => widget.onOpen(e),
                    child: Padding(
                      padding: const EdgeInsets.symmetric(vertical: 12),
                      child: Row(
                        children: [
                          PersonAvatar(userId: e.who.id, name: e.who.fullName, photoId: e.who.photoId, radius: 20),
                          const SizedBox(width: 12),
                          Expanded(
                            child: Column(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Text(e.who.fullName, style: s.text.copyWith(fontWeight: FontWeight.w700)),
                                Text([e.who.loginId, e.about].join(', '), style: s.small),
                                if (_show == 'missing') Text('Missing: ${e.missing.join(', ')}', style: s.small),
                                if (e.state != 'working' || !e.isActive || e.waitsForLogin)
                                  Padding(
                                    padding: const EdgeInsets.only(top: 4),
                                    child: Transform.translate(
                                      offset: const Offset(-4, 0),
                                      child: employeeTag(context, e),
                                    ),
                                  ),
                              ],
                            ),
                          ),
                          Icon(Icons.chevron_right, color: s.mute),
                        ],
                      ),
                    ),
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

// =====================================================================
// One employee
// =====================================================================
class EmployeeScreen extends ConsumerStatefulWidget {
  const EmployeeScreen({super.key, required this.id, this.tab});
  final int id;
  final String? tab; // which one is open first

  @override
  ConsumerState<EmployeeScreen> createState() => _EmployeeScreenState();
}

const _tabNames = {
  'overview': 'Overview',
  'timetable': 'Timetable',
  'times': 'Times',
  'leave': 'Leave',
  'salary': 'Salary',
};

class _EmployeeScreenState extends ConsumerState<EmployeeScreen> {
  late String _tab = widget.tab ?? 'overview';

  EmployeeRepository get _repo => ref.read(employeeRepositoryProvider);
  void _again() => ref.invalidate(employeeProvider(widget.id));

  Future<void> _do(EmployeeFull e, String what) async {
    final name = e.who.fullName;
    switch (what) {
      case 'edit':
        await context.push('/office/employees/${e.who.id}/edit');
      case 'password':
        if (!await confirm(
          context,
          title: 'Make a new first password?',
          message: 'The first password that $name has now stops working.',
          yes: 'Make a new one',
        )) {
          return;
        }
        if (!mounted) return;
        final p = await attempt(context, () => _repo.newPassword(e.who.id));
        if (p == null || !mounted) return;
        await showTemporaryPassword(
          context,
          loginId: e.who.loginId,
          name: name,
          password: p.password,
          validUntil: p.validUntil,
        );
      case 'left':
        await Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => LeftScreen(e)));
      case 'back':
        if (!await confirm(
          context,
          title: 'Bring $name back?',
          message: e.left
              ? 'The login opens again, with the same ID and password. Classes are not given back: the admin chooses '
                    'the teachers.'
              : 'The last day is taken away again.',
          yes: 'Bring back',
        )) {
          return;
        }
        if (!mounted) return;
        await attempt(context, () => _repo.bringBack(e.who.id));
    }
    _again();
  }

  @override
  Widget build(BuildContext context) {
    final value = ref.watch(employeeProvider(widget.id));
    final e = value.value;
    return SoftPage(
      title: 'Employee',
      actions: [
        if (e != null && e.mayChange) ...[
          IconButton(
            key: const Key('edit_employee'),
            tooltip: 'Edit',
            icon: const Icon(Icons.edit_outlined),
            onPressed: () => _do(e, 'edit'),
          ),
          PopupMenuButton<String>(
            key: const Key('employee_menu'),
            onSelected: (v) => _do(e, v),
            itemBuilder: (_) => [
              if (e.mayGivePassword)
                const PopupMenuItem(key: Key('menu_password'), value: 'password', child: Text('New first password')),
              if (e.state == 'working')
                PopupMenuItem(
                  key: const Key('menu_left'),
                  value: 'left',
                  enabled: e.whyNotLeave == null,
                  child: Text(e.whyNotLeave == null ? 'Left the college' : 'Left the college\n${e.whyNotLeave}'),
                )
              else
                PopupMenuItem(
                  key: const Key('menu_back'),
                  value: 'back',
                  child: Text(e.left ? 'Bring back' : 'Does not leave'),
                ),
            ],
          ),
        ],
      ],
      body: AsyncView<EmployeeFull>(value: value, onRetry: _again, data: _page),
    );
  }

  Widget _page(EmployeeFull e) {
    final s = Soft.of(context);
    final tab = e.tabs.contains(_tab) ? _tab : 'overview';
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(softGap, 0, softGap, 12),
          child: Row(
            children: [
              PersonAvatar(userId: e.who.id, name: e.who.fullName, photoId: e.who.photoId, radius: 30),
              const SizedBox(width: 14),
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(e.who.fullName, style: s.heading.copyWith(fontSize: 20)),
                    Text([e.about, e.who.loginId].where((x) => x.isNotEmpty).join(', '), style: s.small),
                    const SizedBox(height: 4),
                    Transform.translate(offset: const Offset(-4, 0), child: employeeTag(context, e)),
                  ],
                ),
              ),
            ],
          ),
        ),
        if (e.tabs.length > 1)
          Padding(
            padding: const EdgeInsets.fromLTRB(softGap, 0, softGap, 8),
            child: SegmentedButton<String>(
              key: const Key('employee_tabs'),
              showSelectedIcon: false,
              expandedInsets: EdgeInsets.zero,
              segments: [
                for (final t in e.tabs)
                  ButtonSegment(
                    value: t,
                    label: FittedBox(fit: BoxFit.scaleDown, child: Text(_tabNames[t] ?? t)),
                  ),
              ],
              selected: {tab},
              onSelectionChanged: (v) => setState(() => _tab = v.single),
            ),
          ),
        Expanded(
          child: switch (tab) {
            'timetable' => WeekView(by: 'employee', id: '${e.who.id}'),
            'times' => EmployeeTimesTab(e),
            'leave' => _LeaveTab(e),
            'salary' => EmployeeSalaryTab(e.who.id),
            _ => _overview(e),
          },
        ),
      ],
    );
  }

  Widget _overview(EmployeeFull e) => ListView(
    key: const Key('employee_overview'),
    padding: const EdgeInsets.fromLTRB(softGap, 4, softGap, softGap),
    children: [
      if (e.state != 'working') ...[
        NoteBox([
          '${e.left ? 'Left the college. The last day was ${niceDate(e.lastDay!)}, and the login is closed.' : 'Leaves the college. The last day is ${niceDate(e.lastDay!)}, and then the login closes.'}'
              '${e.leftReason == null ? '' : ' Reason: ${e.leftReason}'}',
        ], warning: true),
        const SizedBox(height: softGap),
      ] else if (e.mayChange && e.missing.isNotEmpty) ...[
        NoteBox(['Still missing: ${e.missing.join(', ')}.']),
        const SizedBox(height: softGap),
      ],
      FactsCard('Work', [
        ('Position', e.position, 'work_position'),
        ('Department', e.department, 'work_department'),
        if (e.isTeacher) ('Program', e.program, 'work_program'),
        ('Time', workTime(e.partTime), 'work_time'),
        ('Working days', weekdaysText(e.weekdays ?? e.usualWeekdays), 'work_days'),
        if (e.partTime != true)
          ('Work hours', '${e.workStart ?? e.usualStart} to ${e.workEnd ?? e.usualEnd}', 'work_hours'),
        ('First day', e.firstDay == null ? null : niceDate(e.firstDay!), 'work_first'),
        if (e.tabs.contains('leave') && e.partTime != true)
          ('Paid leave', '${num2(e.paidDays ?? e.collegePaidDays)} days a year', 'work_paid'),
      ]),
      if (e.isTeacher)
        FactsCard('Classes', [
          if (e.classes.isEmpty) ('This session', null, 'work_classes'),
          for (final o in e.classes)
            ('${o.program.code}-${o.section.name}', '${o.subject.name}, ${o.session.name}', 'work_class_${o.id}'),
        ]),
      ...detailCards(e.details),
    ],
  );
}

class _LeaveTab extends ConsumerWidget {
  const _LeaveTab(this.e);
  final EmployeeFull e;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = Soft.of(context);
    final auth = ref.watch(authControllerProvider);
    final me = auth is LoggedIn ? auth.user : null;
    final provider = leaveOfProvider(e.who.id);
    return AsyncView<LeaveList>(
      value: ref.watch(provider),
      onRetry: () => ref.invalidate(provider),
      data: (d) => ListView(
        key: const Key('employee_leave'),
        padding: const EdgeInsets.fromLTRB(softGap, 4, softGap, softGap),
        children: [
          if (d.balance != null)
            BalanceCard(d.balance!)
          else if (d.partTime)
            const NoteBox([
              'Part time, paid per class. A class that is not taught is not paid, so there are no paid leave days.',
            ]),
          if ((me?.isHr ?? false) && me!.id != e.who.id && !e.left) ...[
            const SizedBox(height: softGap),
            OutlinedButton.icon(
              key: const Key('write_leave'),
              icon: const Icon(Icons.edit_calendar),
              label: const Text('Write a leave'),
              onPressed: () => Navigator.of(context).push(
                MaterialPageRoute<void>(
                  builder: (_) => LeaveFormScreen(employee: e.who, partTime: d.partTime),
                ),
              ),
            ),
          ],
          const SizedBox(height: softGap),
          SoftCard(
            title: 'Leaves',
            sub: d.leaves.isEmpty ? 'No leave yet.' : null,
            children: [
              for (final (i, l) in d.leaves.indexed) ...[
                if (i > 0) Divider(height: 1, color: s.line),
                ListTile(
                  key: Key('leave_${l.id}'),
                  contentPadding: EdgeInsets.zero,
                  title: Text(l.dates),
                  subtitle: Text('${l.daysText}. ${l.kindText}'),
                  trailing: LeaveTag(l),
                  // HR and the founder have the page Leave
                  onTap: me != null && me.seesLeave ? () => context.push('/office/leave/${l.id}') : null,
                ),
              ],
            ],
          ),
        ],
      ),
    );
  }
}

/// The last day and the reason; before it, the classes that need another teacher.
class LeftScreen extends ConsumerStatefulWidget {
  const LeftScreen(this.e, {super.key});
  final EmployeeFull e;

  @override
  ConsumerState<LeftScreen> createState() => _LeftScreenState();
}

class _LeftScreenState extends ConsumerState<LeftScreen> {
  final _reason = TextEditingController();
  DateTime _day = DateUtils.dateOnly(DateTime.now());
  ({bool closesNow, List<Offering> classes})? _info;
  bool _saving = false;

  EmployeeRepository get _repo => ref.read(employeeRepositoryProvider);

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _ask());
  }

  @override
  void dispose() {
    _reason.dispose();
    super.dispose();
  }

  Future<void> _ask() async {
    final day = _day;
    final info = await attempt(context, () => _repo.leaving(widget.e.who.id, day));
    if (mounted && day == _day) setState(() => _info = info);
  }

  Future<void> _pick() async {
    final v = await showDatePicker(
      context: context,
      initialDate: _day,
      firstDate: DateTime(_day.year - 5),
      lastDate: DateTime(_day.year + 2),
    );
    if (v == null || !mounted) return;
    setState(() {
      _day = v;
      _info = null;
    });
    await _ask();
  }

  Future<void> _save() async {
    if (_reason.text.trim().length < 3) return showMessage(context, 'Write the reason');
    setState(() => _saving = true);
    final done = await attempt(context, () async {
      await _repo.markLeft(widget.e.who.id, _day, _reason.text.trim());
      return true;
    });
    if (!mounted) return;
    setState(() => _saving = false);
    if (done != true) return;
    showMessage(context, 'Saved');
    Navigator.pop(context);
  }

  @override
  Widget build(BuildContext context) {
    final info = _info;
    return Scaffold(
      appBar: AppBar(title: const Text('Left the college')),
      body: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          Text(
            '${widget.e.who.fullName} leaves. All records stay, and you can bring the person back with the same ID.',
          ),
          ListTile(
            key: const Key('left_day'),
            contentPadding: EdgeInsets.zero,
            leading: const Icon(Icons.event),
            title: const Text('Last day'),
            subtitle: Text(niceDate(_day), style: Theme.of(context).textTheme.bodyLarge),
            trailing: const Icon(Icons.edit_calendar),
            onTap: _saving ? null : _pick,
          ),
          if (info != null)
            Text(
              info.closesNow ? 'This day is over, so the login closes at once.' : 'The login closes after this day.',
            ),
          const SizedBox(height: 16),
          TextField(
            key: const Key('left_reason'),
            controller: _reason,
            minLines: 2,
            maxLines: 5,
            maxLength: 500,
            textCapitalization: TextCapitalization.sentences,
            decoration: const InputDecoration(labelText: 'Reason', counterText: ''),
          ),
          if (info != null && info.classes.isNotEmpty) ...[
            const SizedBox(height: 16),
            NoteBox([
              '${many(info.classes.length, 'class needs', 'classes need')} another teacher. The admin gets a '
                  'notification.',
              for (final o in info.classes) '${o.subject.name}, ${o.program.code}-${o.section.name}, ${o.session.name}',
            ], warning: true),
          ],
          const SizedBox(height: 20),
          FilledButton(
            key: const Key('left_save'),
            onPressed: _saving || info == null ? null : _save,
            child: const Text('Mark as left'),
          ),
        ],
      ),
    );
  }
}

// =====================================================================
// The form
// =====================================================================
/// Add an employee, or change the details of one. Gives back the new account.
class EmployeeFormScreen extends ConsumerWidget {
  const EmployeeFormScreen({super.key, this.id});
  final int? id; // null = a new one

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final choices = ref.watch(employeeChoicesProvider);
    final value = id == null ? null : ref.watch(employeeProvider(id!));
    return Scaffold(
      appBar: AppBar(title: Text(id == null ? 'Add an employee' : 'Edit')),
      body: AsyncView<EmployeeChoices>(
        value: choices,
        onRetry: () => ref.invalidate(employeeChoicesProvider),
        data: (c) => value == null
            ? _Form(c)
            : AsyncView<EmployeeFull>(
                value: value,
                onRetry: () => ref.invalidate(employeeProvider(id!)),
                data: (e) => _Form(c, e: e),
              ),
      ),
    );
  }
}

class _Form extends ConsumerStatefulWidget {
  const _Form(this.c, {this.e});
  final EmployeeChoices c;
  final EmployeeFull? e;

  @override
  ConsumerState<_Form> createState() => _FormState();
}

class _FormState extends ConsumerState<_Form> {
  final _form = GlobalKey<FormState>(), _boxes = GlobalKey<DetailBoxesState>();
  late final e = widget.e;
  late final _name = TextEditingController(text: e?.who.fullName);
  late final _position = TextEditingController(text: e?.position);
  late final _paid = TextEditingController(text: e?.paidDays == null ? '' : num2(e!.paidDays!));
  late bool? _teacher = e?.isTeacher;
  late int? _department = e?.departmentId, _program = e?.programId;
  late bool? _partTime = e?.partTime;
  late DateTime? _firstDay = e?.firstDay;
  late final _weekdays = {...?e?.weekdays};
  late String? _start = e?.workStart, _end = e?.workEnd;
  bool _saving = false;

  @override
  void dispose() {
    _name.dispose();
    _position.dispose();
    _paid.dispose();
    super.dispose();
  }

  /// Nobody decides about the own work.
  bool get _own {
    final auth = ref.read(authControllerProvider);
    return auth is LoggedIn && auth.user.id == e?.who.id;
  }

  Map<String, Object?> get _now => {
    'full_name': _name.text.trim(),
    'position': orNull(_position.text),
    'department_id': _department,
    if (_teacher ?? false) 'program_id': _program,
    'part_time': _partTime,
    'first_day': _firstDay == null ? null : ymd(_firstDay!),
    'paid_days': _partTime == true ? null : double.tryParse(_paid.text.trim()),
    'weekdays': _weekdays.isEmpty ? null : (_weekdays.toList()..sort()),
    // the server takes only both together
    'work_start': _partTime == true ? null : _start,
    'work_end': _partTime == true ? null : _end,
  };

  Map<String, Object?> _old(EmployeeFull e) => {
    'full_name': e.who.fullName,
    'position': e.position,
    'department_id': e.departmentId,
    'program_id': e.programId,
    'part_time': e.partTime,
    'first_day': e.firstDay == null ? null : ymd(e.firstDay!),
    'paid_days': e.paidDays,
    'weekdays': e.weekdays,
    'work_start': e.workStart,
    'work_end': e.workEnd,
  };

  Future<void> _save() async {
    if (!_form.currentState!.validate()) return _boxes.currentState?.openWrong();
    setState(() => _saving = true);
    final repo = ref.read(employeeRepositoryProvider);
    final details = _boxes.currentState?.changes ?? const <String, String?>{};
    final result = await attempt<Object>(context, () async {
      if (e case final e?) {
        final old = _old(e), now = _now;
        bool changed(String key) => '${now[key]}' != '${old[key]}';
        final hours = changed('work_start') || changed('work_end');
        await repo.change(e.who.id, {
          for (final MapEntry(:key, :value) in now.entries)
            if (key.startsWith('work_') ? hours : changed(key)) key: value,
          'details': details,
        });
        return true;
      }
      return repo.add({'kind': _teacher! ? 'teacher' : 'other', ..._now, 'details': details});
    });
    if (!mounted) return;
    setState(() => _saving = false);
    if (result == null) return;
    ref.invalidate(employeeProvider);
    if (e != null) showMessage(context, 'Saved');
    context.pop(result is NewAccount ? result : null);
  }

  Widget _gap(Widget child) => Padding(padding: const EdgeInsets.only(bottom: 14), child: child);

  Widget _choice<T>(
    String key,
    String label,
    T? value,
    List<(T?, String)> items,
    ValueChanged<T?>? onChanged, {
    String? help,
  }) => _gap(
    DropdownButtonFormField<T?>(
      key: Key(key),
      isExpanded: true,
      initialValue: value,
      decoration: InputDecoration(labelText: label, helperText: help, helperMaxLines: 2),
      items: [
        for (final (v, text) in items)
          DropdownMenuItem<T?>(
            value: v,
            child: Text(text, overflow: TextOverflow.ellipsis),
          ),
      ],
      onChanged: onChanged,
    ),
  );

  Future<void> _pickDay() async {
    final now = DateTime.now();
    final v = await showDatePicker(
      context: context,
      initialDate: _firstDay ?? now,
      firstDate: DateTime(1950),
      lastDate: DateTime(now.year + 2),
    );
    if (v != null) setState(() => _firstDay = v);
  }

  @override
  Widget build(BuildContext context) {
    final c = widget.c, theme = Theme.of(context);
    final departments = [
      ...c.departments,
      if (e?.departmentId != null && !c.departments.any((d) => d.id == e!.departmentId))
        Department(e!.departmentId, '${e!.department} (not in the list)'),
    ];
    const days = {7: 'Sun', 1: 'Mon', 2: 'Tue', 3: 'Wed', 4: 'Thu', 5: 'Fri', 6: 'Sat'};
    return Form(
      key: _form,
      child: FormColumn(
        children: [
          if (e == null)
            _gap(
              FormField<bool>(
                validator: (_) => _teacher == null ? 'Choose the kind' : null,
                builder: (state) => Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    SegmentedButton<bool>(
                      key: const Key('f_kind'),
                      emptySelectionAllowed: true,
                      showSelectedIcon: false,
                      segments: const [
                        ButtonSegment(value: true, label: Text('Teacher')),
                        ButtonSegment(value: false, label: Text('Other employee')),
                      ],
                      selected: {?_teacher},
                      onSelectionChanged: (v) => setState(() => _teacher = v.firstOrNull),
                    ),
                    const SizedBox(height: 6),
                    Text(
                      state.errorText ?? 'Teachers have classes. The system makes the login ID.',
                      style: theme.textTheme.bodySmall?.copyWith(
                        color: state.hasError ? theme.colorScheme.error : null,
                      ),
                    ),
                  ],
                ),
              ),
            ),
          _gap(
            TextFormField(
              key: const Key('f_name'),
              controller: _name,
              textCapitalization: TextCapitalization.words,
              inputFormatters: [LengthLimitingTextInputFormatter(150)],
              decoration: const InputDecoration(labelText: 'Full name'),
              validator: (v) => (v ?? '').trim().isEmpty ? 'Please fill this in' : null,
            ),
          ),
          _gap(
            TextFormField(
              key: const Key('f_position'),
              controller: _position,
              textCapitalization: TextCapitalization.words,
              inputFormatters: [LengthLimitingTextInputFormatter(100)],
              decoration: const InputDecoration(
                labelText: 'Position',
                helperText: 'For example: Lecturer, Accountant, Guard',
              ),
            ),
          ),
          _choice<int>('f_department', 'Department', _department, [
            (null, 'Not known'),
            for (final d in departments) (d.id, d.name),
          ], (v) => _department = v),
          if (_teacher ?? false)
            _choice<int>('f_program', 'Program', _program, [
              (null, 'No single program'),
              for (final Brief p in c.programs) (p.id, p.label),
            ], (v) => _program = v),
          _choice<bool>(
            'f_part_time',
            'Full or part time',
            _partTime,
            const [(null, 'Not written yet (counts as full time)'), (false, 'Full time'), (true, 'Part time')],
            _own ? null : (v) => setState(() => _partTime = v),
            help: _own ? 'Another person in HR writes this' : null,
          ),
          if (!_own) ...[
            ListTile(
              key: const Key('f_first_day'),
              contentPadding: EdgeInsets.zero,
              title: const Text('First day at the college'),
              subtitle: Text(_firstDay == null ? 'Not known' : niceDate(_firstDay!)),
              trailing: _firstDay == null
                  ? const Icon(Icons.edit_calendar)
                  : IconButton(
                      tooltip: 'Not known',
                      icon: const Icon(Icons.close),
                      onPressed: () => setState(() => _firstDay = null),
                    ),
              onTap: _pickDay,
            ),
            const SizedBox(height: 8),
            if (_partTime != true)
              _gap(
                TextFormField(
                  key: const Key('f_paid'),
                  controller: _paid,
                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                  decoration: InputDecoration(
                    labelText: 'Paid leave days a year',
                    helperText: 'Empty: ${num2(c.collegePaidDays)}, as for everybody',
                  ),
                  validator: (v) {
                    final text = (v ?? '').trim(), n = double.tryParse(text);
                    return text.isEmpty || n != null && n >= 0 && n <= 366 && n * 2 == (n * 2).roundToDouble()
                        ? null
                        : 'A number like 12 or 6.5';
                  },
                ),
              ),
            if (_partTime != true) ...[
              ClockTile(
                key: const Key('f_work_start'),
                'Work begins',
                _start,
                empty: '${c.usualStart}, as for everybody',
                clears: true,
                onChanged: (v) => setState(() {
                  _start = v;
                  _end = v == null ? null : _end ?? c.usualEnd; // both or none
                }),
              ),
              ClockTile(
                key: const Key('f_work_end'),
                'Work ends',
                _end,
                empty: '${c.usualEnd}, as for everybody',
                clears: true,
                onChanged: (v) => setState(() {
                  _end = v;
                  _start = v == null ? null : _start ?? c.usualStart;
                }),
              ),
              const SizedBox(height: 8),
            ],
            const Text('Working days'),
            const SizedBox(height: 6),
            Wrap(
              spacing: 8,
              children: [
                for (final MapEntry(key: d, value: name) in days.entries)
                  FilterChip(
                    key: Key('weekday_$d'),
                    label: Text(name),
                    selected: _weekdays.contains(d),
                    onSelected: (on) => setState(() => on ? _weekdays.add(d) : _weekdays.remove(d)),
                  ),
              ],
            ),
            _gap(
              Text(
                'None chosen: the class days of the college (${weekdaysText(c.usualWeekdays)}). Leave is counted only '
                'on working days.',
                style: theme.textTheme.bodySmall,
              ),
            ),
          ],
          DetailBoxes(e?.details ?? c.details, key: _boxes),
          const SizedBox(height: 20),
          FilledButton(
            key: const Key('save_employee'),
            onPressed: _saving ? null : _save,
            child: Text(e == null ? 'Add' : 'Save'),
          ),
        ],
      ),
    );
  }
}

/// The short list of departments. HR changes it.
class DepartmentsScreen extends ConsumerStatefulWidget {
  const DepartmentsScreen({super.key});

  @override
  ConsumerState<DepartmentsScreen> createState() => _DepartmentsScreenState();
}

class _DepartmentsScreenState extends ConsumerState<DepartmentsScreen> {
  List<(Department, TextEditingController)>? _rows;
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) async {
      final list = await attempt(context, () => ref.read(employeeRepositoryProvider).departments());
      if (!mounted) return;
      if (list == null) return Navigator.pop(context);
      setState(() => _rows = [for (final d in list) (d, TextEditingController(text: d.name))]);
    });
  }

  @override
  void dispose() {
    for (final (_, text) in _rows ?? const <(Department, TextEditingController)>[]) {
      text.dispose();
    }
    super.dispose();
  }

  Future<void> _save() async {
    final list = [for (final (d, text) in _rows!) Department(d.id, text.text.trim())];
    if (list.any((d) => d.name.isEmpty)) return showMessage(context, 'Write every name, or remove the empty line');
    setState(() => _saving = true);
    final done = await attempt(context, () async {
      await ref.read(employeeRepositoryProvider).saveDepartments(list);
      return true;
    });
    if (!mounted) return;
    setState(() => _saving = false);
    if (done != true) return;
    showMessage(context, 'Departments saved');
    Navigator.pop(context);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Departments')),
    body: _rows == null
        ? const Center(child: CircularProgressIndicator())
        : ListView(
            padding: const EdgeInsets.all(16),
            children: [
              const Text('For example IT, Accounts or Security. Who is in a department that you remove keeps it.'),
              for (final (i, (d, text)) in _rows!.indexed)
                Padding(
                  key: ObjectKey(text),
                  padding: const EdgeInsets.only(top: 12),
                  child: TextField(
                    key: Key('department_name_$i'),
                    controller: text,
                    maxLength: 80,
                    decoration: InputDecoration(
                      counterText: '',
                      helperText: d.people == 0 ? null : many(d.people, 'person', 'people'),
                      suffixIcon: IconButton(
                        key: Key('department_remove_$i'),
                        tooltip: 'Remove',
                        icon: const Icon(Icons.delete_outline),
                        onPressed: () => setState(() => _rows!.removeAt(i)),
                      ),
                    ),
                  ),
                ),
              const SizedBox(height: 12),
              OutlinedButton.icon(
                key: const Key('department_add'),
                icon: const Icon(Icons.add),
                label: const Text('Add a department'),
                onPressed: () => setState(() => _rows!.add((const Department(null, ''), TextEditingController()))),
              ),
              const SizedBox(height: 12),
              FilledButton(
                key: const Key('departments_save'),
                onPressed: _saving ? null : _save,
                child: const Text('Save the departments'),
              ),
            ],
          ),
  );
}

// =====================================================================
// My own details
// =====================================================================
/// What the college knows about me as an employee. Phone, address and emergency contact are mine to change.
class MyWorkScreen extends ConsumerWidget {
  const MyWorkScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final value = ref.watch(myWorkProvider);
    return Scaffold(
      appBar: AppBar(
        title: const Text('My details'),
        actions: [
          if (value.value case final d? when d.mine.isNotEmpty)
            IconButton(
              key: const Key('edit_my_work'),
              tooltip: 'Edit phone, address and emergency contact',
              icon: const Icon(Icons.edit_outlined),
              onPressed: () => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => _EditMyWork(d))),
            ),
        ],
      ),
      body: AsyncView<MyWork>(
        value: value,
        onRetry: () => ref.invalidate(myWorkProvider),
        data: (d) => ListView(
          key: const Key('my_work'),
          padding: const EdgeInsets.all(16),
          children: [
            Text(
              'Only you, HR and the founder see your national ID and PAN. You can change your phone, address and '
              'emergency contact. HR corrects the rest.',
              style: TextStyle(color: Theme.of(context).colorScheme.onSurfaceVariant),
            ),
            const SizedBox(height: 16),
            FactsCard('Work', [
              ('Position', d.position, 'work_position'),
              ('Department', d.department, 'work_department'),
              if (d.program != null) ('Program', d.program, 'work_program'),
              ('Time', workTime(d.partTime), 'work_time'),
              ('Working days', weekdaysText(d.weekdays), 'work_days'),
              if (d.partTime != true) ('Work hours', d.hours, 'work_hours'),
              ('First day', d.firstDay == null ? null : niceDate(d.firstDay!), 'work_first'),
              if (d.lastDay != null) ('Last day', niceDate(d.lastDay!), 'work_last'),
            ]),
            ...detailCards(d.details),
          ],
        ),
      ),
    );
  }
}

class _EditMyWork extends ConsumerStatefulWidget {
  const _EditMyWork(this.d);
  final MyWork d;

  @override
  ConsumerState<_EditMyWork> createState() => _EditMyWorkState();
}

class _EditMyWorkState extends ConsumerState<_EditMyWork> {
  final _form = GlobalKey<FormState>(), _boxes = GlobalKey<DetailBoxesState>();
  bool _saving = false;

  Future<void> _save() async {
    if (!_form.currentState!.validate()) return _boxes.currentState!.openWrong();
    setState(() => _saving = true);
    final done = await attempt(context, () async {
      await ref.read(employeeRepositoryProvider).changeMine(_boxes.currentState!.changes);
      return true;
    });
    if (!mounted) return;
    setState(() => _saving = false);
    if (done != true) return;
    ref.invalidate(myWorkProvider);
    unawaited(ref.read(authControllerProvider.notifier).syncProfile()); // the phone stands on the profile too
    showMessage(context, 'Saved');
    Navigator.pop(context);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Edit my details')),
    body: Form(
      key: _form,
      child: FormColumn(
        children: [
          DetailBoxes(widget.d.mine, key: _boxes),
          const SizedBox(height: 20),
          FilledButton(key: const Key('save_my_work'), onPressed: _saving ? null : _save, child: const Text('Save')),
        ],
      ),
    ),
  );
}
