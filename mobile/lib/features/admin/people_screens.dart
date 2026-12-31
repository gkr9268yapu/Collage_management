/// Students and Teachers tiles (admin): list with search and filters, add/edit form,
/// detail page with account actions, and CSV import.
library;

import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/admin_models.dart';
import '../../data/admin_repository.dart';
import '../../data/models.dart';
import '../../data/student_details.dart';
import '../students/detail_cards.dart';
import 'admin_common.dart';
import 'detail_boxes.dart';
import '../requests/send_on_screen.dart';
import 'status_screens.dart';
import '../profile/person_avatar.dart';

String peoplePath(Role role) => role == Role.student ? '/admin/students' : '/admin/teachers';
String _plural(Role role) => role == Role.student ? 'Students' : 'Teachers';
String _numberLabel(Role role) => role == Role.student ? 'Student number' : 'Employee number';

const studentCsvColumns = 'student_no,full_name,email,phone,program_code,section_name,batch_year';
const teacherCsvColumns = 'employee_no,full_name,email,phone,program_code,designation';

/// The students the list can show; the first one at the start. "Studying" includes a login that is off.
const _shows = {...studyWords, 'login_off': 'Login off', 'all': 'All'};

/// Beside a name: dropped out, passed out, or a login that is off. null = the usual.
Tag? _accountTag(BuildContext context, Person p) {
  final error = Theme.of(context).colorScheme.error;
  if (!p.studies) {
    return Tag(
      studyText(p.status),
      color: switch (p.status) {
        'dropped_out' => error,
        'on_break' => const Color(0xFFC77700),
        _ => Colors.green.shade700,
      },
    );
  }
  if (p.noLogin) return const Tag('No login yet', color: Color(0xFFC77700));
  if (p.isActive) return null;
  return Tag(p.role == Role.student ? 'Login off' : 'Deactivated', color: error);
}

// =====================================================================
// List
// =====================================================================
class PeopleListScreen extends ConsumerStatefulWidget {
  const PeopleListScreen({super.key, required this.role});
  final Role role;

  @override
  ConsumerState<PeopleListScreen> createState() => _PeopleListScreenState();
}

class _PeopleListScreenState extends ConsumerState<PeopleListScreen> {
  final _search = TextEditingController();
  Timer? _debounce;
  int? _programId;
  int? _sectionId;
  bool _includeInactive = false; // teachers
  String _show = 'studying'; // students

  final List<Person> _items = [];
  bool _loading = false;
  bool _hasMore = true;
  Object? _error;
  int _request = 0; // ignores answers to old searches

  Role get role => widget.role;
  AdminRepository get _repo => ref.read(adminRepositoryProvider);

  @override
  void initState() {
    super.initState();
    _reload();
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _search.dispose();
    super.dispose();
  }

  Future<void> _reload() async {
    _items.clear();
    _hasMore = true;
    await _loadMore();
  }

  Future<void> _loadMore() async {
    final request = ++_request;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final page = await _repo.people(
        role,
        search: _search.text.trim(),
        programId: _programId,
        sectionId: _sectionId,
        includeInactive: _includeInactive,
        show: _show,
        offset: _items.length,
      );
      if (!mounted || request != _request) return;
      setState(() {
        _items.addAll(page);
        _hasMore = page.length == AdminRepository.pageSize;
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

  void _onSearch(String _) {
    _debounce?.cancel();
    _debounce = Timer(const Duration(milliseconds: 400), _reload);
  }

  Future<void> _add() async {
    final created = await context.push<NewAccount>('${peoplePath(role)}/new');
    if (created == null || !mounted) return;
    await showTemporaryPassword(
      context,
      loginId: created.loginId,
      name: created.fullName,
      password: created.temporaryPassword,
      validUntil: created.validUntil,
    );
    await _reload();
  }

  Future<void> _import() async {
    final data = await chooseImportData(context, ref);
    if (data == null || !mounted) return;
    // first the server only checks the file; the admin sees who would be added, then confirms
    final check = await attempt(context, () => _repo.checkPeople(role, data));
    if (check == null || !mounted) return;
    final what = _plural(role).toLowerCase();
    final go = await confirmImport(
      context,
      title: 'Add ${check.people.length} $what?',
      columns: check.columns,
      lines: check.people,
    );
    if (!go || !mounted) return;
    final created = await attempt(context, () => _repo.importPeople(role, data));
    if (created == null || !mounted) return;
    await showImportedAccounts(context, ref, role, created);
    await _reload();
  }

  void _csvHelp() => role == Role.student
      ? showCsvHelp(
          context,
          title: 'Importing students',
          columns: studentCsvColumns,
          notes:
              'Required: student_no (it becomes the login ID), full_name, program_code (e.g. BIT).\n'
              'section_name (e.g. N) puts the student in that section of the program.\n'
              'CSV, Excel (.xlsx, .xls), .ods, or rows pasted from Excel / Google Sheets. Up to 1000 rows.\n'
              'Every other detail (address, emergency contacts, national ID ...) can be a column too, with its name '
              'as in the form. An empty file with all columns is on the website: Students > Import Excel.\n'
              'Column names like "Roll No" or "Student Name" are recognised; unknown columns are ignored.\n'
              'You see who will be added before anything is saved. '
              'If any row is wrong, nobody is added and every problem is listed.',
        )
      : showCsvHelp(
          context,
          title: 'Importing teachers',
          columns: teacherCsvColumns,
          notes:
              'Required: employee_no (it becomes the login ID), full_name, program_code.\n'
              'CSV, Excel (.xlsx, .xls), .ods, or rows pasted from Excel / Google Sheets. Up to 1000 rows.\n'
              'Column names like "Staff ID" or "Name" are recognised; other columns are ignored.\n'
              'You see who will be added before anything is saved. '
              'If any row is wrong, nobody is added and every problem is listed.',
        );

  @override
  Widget build(BuildContext context) {
    return Scaffold(
      appBar: AppBar(
        title: Text(_plural(role)),
        actions: [
          PopupMenuButton<String>(
            key: const Key('people_menu'),
            onSelected: (v) => v == 'import' ? _import() : _csvHelp(),
            itemBuilder: (_) => const [
              PopupMenuItem(value: 'import', key: Key('menu_import'), child: Text('Import (file or paste)')),
              PopupMenuItem(value: 'help', child: Text('Import columns')),
            ],
          ),
        ],
      ),
      floatingActionButton: FloatingActionButton.extended(
        key: const Key('add_person'),
        onPressed: _add,
        icon: const Icon(Icons.person_add_alt_1),
        label: Text(role == Role.student ? 'Add student' : 'Add teacher'),
      ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 0),
            child: TextField(
              key: const Key('people_search'),
              controller: _search,
              onChanged: _onSearch,
              decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Search name or ID'),
            ),
          ),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
            child: Row(
              children: [
                Expanded(
                  child: ProgramDropdown(
                    noneLabel: 'All programs',
                    value: _programId,
                    onChanged: (v) {
                      setState(() {
                        _programId = v;
                        _sectionId = null;
                      });
                      _reload();
                    },
                  ),
                ),
                if (role == Role.student) ...[
                  const SizedBox(width: 12),
                  Expanded(
                    child: SectionDropdown(
                      programId: _programId,
                      value: _sectionId,
                      noneLabel: 'All sections',
                      onChanged: (v) {
                        setState(() => _sectionId = v);
                        _reload();
                      },
                    ),
                  ),
                ],
              ],
            ),
          ),
          if (role == Role.student)
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              padding: const EdgeInsets.symmetric(horizontal: 16),
              child: Row(
                spacing: 8,
                children: [
                  for (final MapEntry(key: show, value: label) in _shows.entries)
                    ChoiceChip(
                      key: Key('show_$show'),
                      label: Text(label),
                      selected: _show == show,
                      onSelected: (_) {
                        setState(() => _show = show);
                        _reload();
                      },
                    ),
                ],
              ),
            )
          else
            Align(
              alignment: Alignment.centerLeft,
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 16),
                child: FilterChip(
                  key: const Key('show_inactive'),
                  label: const Text('Show deactivated'),
                  selected: _includeInactive,
                  onSelected: (v) {
                    setState(() => _includeInactive = v);
                    _reload();
                  },
                ),
              ),
            ),
          Expanded(child: _list()),
        ],
      ),
    );
  }

  Widget _list() {
    if (_items.isEmpty && _loading) return const Center(child: CircularProgressIndicator());
    if (_items.isEmpty && _error != null) {
      return AsyncView<void>(
        value: AsyncError(_error!, StackTrace.empty),
        data: (_) => const SizedBox(),
        onRetry: _reload,
      );
    }
    if (_items.isEmpty) {
      return EmptyNote(
        role == Role.student && _show != 'studying'
            ? 'Nobody here.'
            : _search.text.isEmpty && _programId == null
            ? 'No ${_plural(role).toLowerCase()} yet. Tap "Add" or import a CSV file.'
            : 'Nobody matches.',
      );
    }
    return RefreshIndicator(
      onRefresh: _reload,
      child: ListView.builder(
        key: const Key('people_list'),
        padding: const EdgeInsets.only(bottom: 96),
        itemCount: _items.length + (_hasMore ? 1 : 0),
        itemBuilder: (context, i) {
          if (i == _items.length) {
            return Padding(
              padding: const EdgeInsets.all(16),
              child: Center(
                child: _loading
                    ? const CircularProgressIndicator()
                    : OutlinedButton(key: const Key('load_more'), onPressed: _loadMore, child: const Text('Load more')),
              ),
            );
          }
          final p = _items[i];
          return ListTile(
            key: Key('person_${p.id}'),
            leading: PersonAvatar(userId: p.id, name: p.fullName, photoId: p.photoId),
            title: Text(p.fullName),
            subtitle: Text([p.loginId, if (p.placement.isNotEmpty) p.placement].join(' · ')),
            trailing: Row(
              mainAxisSize: MainAxisSize.min,
              children: [
                ?_accountTag(context, p),
                if (p.isActive && p.studies && !p.noLogin && p.mustChangePassword) const Tag('Not logged in yet'),
              ],
            ),
            onTap: () async {
              // students: the details page (with an Edit button); teachers: the edit page
              await context.push(role == Role.student ? '/students/${p.id}' : '${peoplePath(role)}/${p.id}');
              if (mounted) _reload();
            },
          );
        },
      ),
    );
  }
}

// =====================================================================
// Detail
// =====================================================================
class PersonDetailScreen extends ConsumerWidget {
  const PersonDetailScreen({super.key, required this.role, required this.id});
  final Role role;
  final int id;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final key = (role: role, id: id);
    final value = ref.watch(personProvider(key));
    final repo = ref.read(adminRepositoryProvider);
    void refresh() => ref.invalidate(personProvider(key));

    Future<void> resetPassword(Person p) async {
      if (!await confirm(
        context,
        title: 'Reset password?',
        message: '${p.fullName} gets a new temporary password and is logged out on all phones.',
        yes: 'Reset',
      )) {
        return;
      }
      if (!context.mounted) return;
      final temp = await attempt(context, () => repo.resetPassword(p.id));
      if (temp == null || !context.mounted) return;
      await showTemporaryPassword(
        context,
        loginId: p.loginId,
        name: p.fullName,
        password: temp.password,
        validUntil: temp.validUntil,
      );
      refresh();
    }

    Future<void> clearEmailStep(Person p) async {
      if (!await confirmClearEmailStep(context, p.fullName) || !context.mounted) return;
      final done = await attempt(context, () async {
        await repo.clearEmailStep(p.id);
        return true;
      });
      if (done == null || !context.mounted) return;
      showMessage(context, 'At the next login ${p.fullName} types an email address again');
      refresh();
    }

    Future<void> toggleActive(Person p) async {
      final activate = !p.isActive;
      final what = role == Role.student ? 'login' : 'account';
      if (!await confirm(
        context,
        title: role == Role.student
            ? 'Turn the login ${activate ? 'on' : 'off'}?'
            : '${activate ? 'Activate' : 'Deactivate'} $what?',
        message: activate
            ? '${p.fullName} will be able to log in again.'
            : role == Role.student
            ? 'For a short stop: ${p.fullName} is logged out at once and cannot log in, but still studies and stays '
                  'on the attendance sheet.'
            : '${p.fullName} is logged out at once and cannot log in. Their records are kept.',
        yes: role == Role.student ? 'Turn ${activate ? 'on' : 'off'}' : (activate ? 'Activate' : 'Deactivate'),
        danger: !activate,
      )) {
        return;
      }
      if (!context.mounted) return;
      await attempt(context, () => repo.setActive(p.id, activate));
      refresh();
    }

    Future<void> delete(Person p) async {
      if (!await confirm(
        context,
        title: 'Delete ${p.fullName}?',
        message: role == Role.student
            ? 'Only a student without any record can be deleted. If this student left the college, mark them as '
                  'dropped out instead.'
            : 'If they already have records (classes, attendance…), the account is deactivated instead, '
                  'so nothing is lost.',
        yes: 'Delete',
        danger: true,
      )) {
        return;
      }
      if (!context.mounted) return;
      final result = await attempt(context, () => repo.deletePerson(role, p.id));
      if (result == null || !context.mounted) return;
      if (result == 'deleted') {
        showMessage(context, '${p.fullName} deleted');
        context.pop();
      } else {
        showMessage(context, '${p.fullName} has records, so the account was deactivated instead');
        refresh();
      }
    }

    Future<void> open(Widget page) async {
      if (await openStatusPage(context, page)) refresh();
    }

    return Scaffold(
      appBar: AppBar(
        title: Text(role == Role.student ? 'Student' : 'Teacher'),
        actions: [
          if (role == Role.teacher)
            IconButton(
              key: const Key('open_employee'),
              tooltip: 'Work and details',
              icon: const Icon(Icons.badge_outlined),
              onPressed: () => context.push('/office/employees/$id'),
            ),
          if (value case AsyncData(value: final p))
            IconButton(
              key: const Key('edit_person'),
              tooltip: 'Edit',
              icon: const Icon(Icons.edit),
              onPressed: () async {
                final changed = await context.push<bool>('${peoplePath(role)}/${p.id}/edit');
                if (changed == true) refresh();
              },
            ),
        ],
      ),
      body: AsyncView<Person>(
        value: value,
        onRetry: refresh,
        data: (p) {
          final theme = Theme.of(context);
          final rows = <(String, String?)>[
            ('Login ID', p.loginId),
            ('Program', p.program?.label),
            if (role == Role.student) ...[
              ('Section', p.section?.name),
              ('Batch year', p.batchYear?.toString()),
            ] else
              ('Designation', p.designation),
            ('Email', p.email),
            ('Phone', p.phone),
          ];
          return ListView(
            padding: const EdgeInsets.symmetric(vertical: 16),
            children: [
              Center(
                child: PersonAvatar(userId: p.id, name: p.fullName, photoId: p.photoId, radius: 36),
              ),
              if (p.photoId != null)
                Center(
                  child: RemovePhotoButton(userId: p.id, name: p.fullName, onRemoved: refresh),
                ),
              const SizedBox(height: 12),
              Text(p.fullName, textAlign: TextAlign.center, style: theme.textTheme.headlineSmall),
              const SizedBox(height: 8),
              Row(
                mainAxisAlignment: MainAxisAlignment.center,
                children: [
                  _accountTag(context, p) ?? Tag(role == Role.student ? 'Studying' : 'Active', color: Colors.green),
                  if (p.mustChangePassword && p.studies && !p.noLogin) const Tag('Temporary password'),
                ],
              ),
              const SizedBox(height: 8),
              for (final (label, v) in rows)
                ListTile(
                  dense: true,
                  title: Text(label),
                  subtitle: Text(v ?? '–', style: theme.textTheme.bodyLarge),
                ),
              if (p.details.isNotEmpty)
                ExpansionTile(
                  key: const Key('all_details'),
                  leading: const Icon(Icons.badge_outlined),
                  title: const Text('All details'),
                  childrenPadding: const EdgeInsets.all(16),
                  children: detailCards(p.details),
                ),
              const Divider(height: 32),
              if (role == Role.student)
                ListTile(
                  key: const Key('person_history'),
                  leading: const Icon(Icons.history_edu_outlined),
                  title: const Text('Academic history'),
                  onTap: () => context.push('/admin/students/${p.id}/history'),
                ),
              if (role == Role.student && p.studies) ...[
                if (p.section != null)
                  ListTile(
                    key: const Key('ask_section_change'),
                    leading: const Icon(Icons.swap_horiz),
                    title: const Text('Ask for a section change'),
                    subtitle: const Text('The founder or management must agree'),
                    onTap: () => open(SendOnScreen(studentId: p.id, name: p.fullName, kind: 'section_change')),
                  ),
                ListTile(
                  key: const Key('ask_study_break'),
                  leading: const Icon(Icons.pause_circle_outline),
                  title: const Text('Ask for a study break'),
                  subtitle: const Text('The founder or management must agree'),
                  onTap: () => open(SendOnScreen(studentId: p.id, name: p.fullName, kind: 'study_break')),
                ),
              ],
              if (role == Role.student && (p.studies || p.status == 'on_break'))
                ListTile(
                  key: const Key('mark_dropped_out'),
                  leading: const Icon(Icons.logout),
                  title: const Text('Mark as dropped out'),
                  onTap: () => open(LeaveScreen(student: p, dropped: true)),
                ),
              if (role == Role.student && p.studies)
                ListTile(
                  key: const Key('mark_passed_out'),
                  leading: const Icon(Icons.school_outlined),
                  title: const Text('Mark as passed out'),
                  onTap: () => open(LeaveScreen(student: p, dropped: false)),
                ),
              if (p.comingBack)
                ListTile(
                  key: const Key('waits_for_section'),
                  leading: const Icon(Icons.hourglass_top),
                  title: const Text('Waits for a section'),
                  subtitle: const Text('Choose it on the page New students'),
                  onTap: () => context.push('/office/new-students'),
                )
              else if (!p.studies)
                ListTile(
                  key: const Key('bring_back'),
                  leading: const Icon(Icons.undo),
                  title: const Text('Bring back'),
                  subtitle: const Text('The student studies here again'),
                  onTap: () => open(BringBackScreen(student: p)),
                ),
              if (p.status != 'dropped_out' && !p.noLogin)
                ListTile(
                  key: const Key('reset_password'),
                  leading: const Icon(Icons.lock_reset),
                  title: const Text('Reset password'),
                  onTap: () => resetPassword(p),
                ),
              if (p.emailStep)
                ListTile(
                  key: const Key('clear_email_step'),
                  leading: const Icon(Icons.mail_lock_outlined),
                  title: const Text('Clear the email step'),
                  subtitle: const Text('When the email and the backup codes are lost'),
                  onTap: () => clearEmailStep(p),
                ),
              if (p.status != 'dropped_out' && !p.noLogin)
                ListTile(
                  key: const Key('toggle_active'),
                  leading: Icon(p.isActive ? Icons.block : Icons.check_circle_outline),
                  title: Text(
                    role == Role.student
                        ? 'Turn login ${p.isActive ? 'off' : 'on'}'
                        : '${p.isActive ? 'Deactivate' : 'Activate'} account',
                  ),
                  onTap: () => toggleActive(p),
                ),
              if (p.studies && !p.noLogin)
                ListTile(
                  key: const Key('delete_person'),
                  leading: Icon(Icons.delete_outline, color: theme.colorScheme.error),
                  title: Text('Delete', style: TextStyle(color: theme.colorScheme.error)),
                  onTap: () => delete(p),
                ),
            ],
          );
        },
      ),
    );
  }
}

// =====================================================================
// Add / edit form
// =====================================================================
class PersonFormScreen extends ConsumerStatefulWidget {
  const PersonFormScreen({super.key, required this.role, this.id});
  final Role role;
  final int? id; // null = add a new person

  @override
  ConsumerState<PersonFormScreen> createState() => _PersonFormScreenState();
}

class _PersonFormScreenState extends ConsumerState<PersonFormScreen> {
  final _form = GlobalKey<FormState>();
  final _c = <String, TextEditingController>{
    for (final k in ['number', 'name', 'email', 'phone', 'batch', 'designation']) k: TextEditingController(),
  };
  int? _programId;
  int? _sectionId;
  Brief? _section; // as saved
  int? _program;
  List<DetailGroup> _details = const []; // of a student
  final _boxes = GlobalKey<DetailBoxesState>();
  bool _noLogin = false; // Enrollment makes the ID and the login first
  bool _loaded = false;
  bool _busy = false;

  Role get role => widget.role;
  bool get isNew => widget.id == null;

  @override
  void initState() {
    super.initState();
    if (isNew && role != Role.student) {
      _loaded = true;
    } else if (isNew) {
      _loadEmpty();
    } else {
      _load();
    }
  }

  Future<void> _loadEmpty() async {
    final groups = await attempt(context, () => ref.read(adminRepositoryProvider).emptyStudentDetails());
    if (!mounted) return;
    if (groups == null) return context.pop();
    setState(() {
      _details = groups;
      _loaded = true;
    });
  }

  Future<void> _load() async {
    final p = await attempt(context, () => ref.read(adminRepositoryProvider).person(role, widget.id!));
    if (!mounted) return;
    if (p == null) return context.pop();
    setState(() {
      _c['number']!.text = p.number;
      _c['name']!.text = p.fullName;
      _c['email']!.text = p.email ?? '';
      _c['phone']!.text = p.phone ?? '';
      _c['batch']!.text = p.batchYear?.toString() ?? '';
      _c['designation']!.text = p.designation ?? '';
      _programId = p.program?.id;
      _sectionId = p.section?.id;
      _section = p.section;
      _program = p.program?.id;
      _details = p.details;
      _noLogin = p.noLogin;
      _loaded = true;
    });
  }

  @override
  void dispose() {
    for (final c in _c.values) {
      c.dispose();
    }
    super.dispose();
  }

  String? _text(String k) {
    final v = _c[k]!.text.trim();
    return v.isEmpty ? null : v;
  }

  Map<String, Object?> _fields() => {
    if (!_noLogin) role == Role.student ? 'student_no' : 'employee_no': _text('number'),
    'full_name': _text('name'),
    'program_id': _programId,
    if (role == Role.student) ...{
      'section_id': _sectionId,
      'batch_year': int.tryParse(_c['batch']!.text.trim()),
      'details': _boxes.currentState?.changes ?? const <String, String?>{},
    } else ...{
      'email': _text('email'),
      'phone': _text('phone'),
      'designation': _text('designation'),
    },
  };

  Future<void> _save() async {
    if (_busy) return;
    if (!_form.currentState!.validate()) {
      _boxes.currentState?.openWrong();
      return;
    }
    setState(() => _busy = true);
    final repo = ref.read(adminRepositoryProvider);
    if (isNew) {
      final created = await attempt(context, () => repo.createPerson(role, _fields()));
      if (!mounted) return;
      setState(() => _busy = false);
      if (created != null) context.pop(created);
    } else {
      final updated = await attempt(context, () => repo.updatePerson(role, widget.id!, _fields()));
      if (!mounted) return;
      setState(() => _busy = false);
      if (updated != null) context.pop(true);
    }
  }

  Widget _field(
    String k,
    String label, {
    String? Function(String)? check,
    TextInputType? keyboard,
    bool required = false,
    String? hint,
    String? help,
    bool enabled = true,
  }) {
    return Padding(
      padding: const EdgeInsets.only(bottom: 12),
      child: TextFormField(
        key: Key('f_$k'),
        controller: _c[k],
        enabled: enabled,
        keyboardType: keyboard,
        decoration: InputDecoration(labelText: required ? '$label *' : label, hintText: hint, helperText: help),
        validator: (v) {
          final value = (v ?? '').trim();
          if (required && value.isEmpty) return 'Required';
          if (value.isNotEmpty && check != null) return check(value);
          return null;
        },
      ),
    );
  }

  static final _code = RegExp(r'^[A-Za-z0-9][A-Za-z0-9._/\-]*$');

  @override
  Widget build(BuildContext context) {
    final noun = role == Role.student ? 'student' : 'teacher';
    return Scaffold(
      appBar: AppBar(title: Text(isNew ? 'Add $noun' : 'Edit $noun')),
      body: !_loaded
          ? const Center(child: CircularProgressIndicator())
          : Form(
              key: _form,
              child: FormColumn(
                children: [
                  _field(
                    'number',
                    _numberLabel(role),
                    required: true,
                    enabled: !_noLogin,
                    hint: 'Becomes the login ID',
                    help: _noLogin ? 'Enrollment makes the ID and the login' : null,
                    check: (v) => _noLogin || _code.hasMatch(v) ? null : 'Letters, digits and . _ / - only',
                  ),
                  _field(
                    'name',
                    'Full name',
                    required: true,
                    help: role == Role.student && !isNew ? 'Follows the first, middle and last name' : null,
                  ),
                  Padding(
                    padding: const EdgeInsets.only(bottom: 12),
                    child: FormField<int?>(
                      key: const Key('f_program'),
                      validator: (_) => role == Role.student && _programId == null ? 'Choose a program' : null,
                      builder: (state) => Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          ProgramDropdown(
                            label: role == Role.student ? 'Program *' : 'Program',
                            value: _programId,
                            noneLabel: role == Role.teacher ? 'No program' : null, // a teacher may have none
                            onChanged: (v) => setState(() {
                              _programId = v;
                              _sectionId = v == _program ? _section?.id : null; // sections belong to a program
                              state.didChange(v);
                            }),
                          ),
                          if (state.hasError)
                            Padding(
                              padding: const EdgeInsets.only(top: 6, left: 12),
                              child: Text(
                                state.errorText!,
                                style: TextStyle(color: Theme.of(context).colorScheme.error, fontSize: 12),
                              ),
                            ),
                        ],
                      ),
                    ),
                  ),
                  if (role == Role.student) ...[
                    Padding(
                      padding: const EdgeInsets.only(bottom: 12),
                      // a section that is set changes only with a request (3.1)
                      child: _section != null && _programId == _program
                          ? InputDecorator(
                              key: const Key('section_locked'),
                              decoration: const InputDecoration(
                                labelText: 'Section',
                                helperText:
                                    'Changes only with a request: “Ask for a section change” on the page before',
                                helperMaxLines: 2,
                              ),
                              child: Text(_section!.name),
                            )
                          : SectionDropdown(
                              programId: _programId,
                              value: _sectionId,
                              onChanged: (v) => setState(() => _sectionId = v),
                            ),
                    ),
                    _field(
                      'batch',
                      'Batch year',
                      keyboard: TextInputType.number,
                      check: (v) =>
                          (int.tryParse(v) ?? 0) >= 1900 && (int.tryParse(v) ?? 0) <= 2200 ? null : 'e.g. 2026',
                    ),
                    DetailBoxes(key: _boxes, _details),
                  ] else ...[
                    _field('designation', 'Designation', hint: 'e.g. Lecturer'),
                    _field(
                      'email',
                      'Email',
                      keyboard: TextInputType.emailAddress,
                      check: (v) => v.contains('@') ? null : 'Not an email address',
                    ),
                    _field('phone', 'Phone', keyboard: TextInputType.phone),
                  ],
                  const SizedBox(height: 8),
                  FilledButton(
                    key: const Key('save_person'),
                    onPressed: _busy ? null : _save,
                    style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(52)),
                    child: _busy
                        ? const SizedBox.square(dimension: 22, child: CircularProgressIndicator(strokeWidth: 2.5))
                        : Text(isNew ? 'Create account' : 'Save'),
                  ),
                  if (isNew)
                    const Padding(
                      padding: EdgeInsets.only(top: 12),
                      child: Text(
                        'A temporary password is created and shown once after saving.',
                        textAlign: TextAlign.center,
                      ),
                    ),
                ],
              ),
            ),
    );
  }
}

/// All boxes of a long form exist at once: a list that forgets the ones off the screen would not check them.
class FormColumn extends StatelessWidget {
  const FormColumn({super.key, required this.children});
  final List<Widget> children;

  @override
  Widget build(BuildContext context) => SingleChildScrollView(
    padding: const EdgeInsets.all(20),
    child: Column(crossAxisAlignment: CrossAxisAlignment.stretch, children: children),
  );
}
