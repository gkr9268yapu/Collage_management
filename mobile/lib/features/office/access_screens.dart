/// People and access (Stage 11a): everybody who works at the college, and what each of them may see and
/// change. The server checks every rule again; the words and the order are the same as on the website.
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/models.dart' show levelNames;
import '../../data/office_models.dart';
import '../admin/admin_common.dart';
import '../auth/auth_controller.dart';
import '../profile/person_avatar.dart';
import 'office_common.dart';

const _about = {
  'founder': 'Everything about people and access. To change classes and marks, add the level Admin too',
  'management': 'One step below the founder. The founder ticks what this person may see and decide',
  'admin': 'Programs, classes, teachers, students, attendance and marks',
  'head': 'A teacher with access to one program. The founder ticks what this person may do there',
  'numbers': 'Counts and charts. No names',
  'records': 'Reads every student record. Changes nothing',
  'inquiry': 'People who ask about the college',
  'admission': 'Applications and documents',
  'enrollment': 'Student ID and login. Does not choose the section',
  'reception': 'Calls students who are absent without leave. No marks',
  'hr': 'Employees, leave, times and salary',
};

/// These levels can be given already, but their own pages come with the next stages.
const _later = {'numbers', 'records', 'inquiry', 'admission', 'enrollment', 'reception', 'hr'};
const _see = {
  'see_reports': 'Reports and charts',
  'see_students': 'Student records',
  'see_employees': 'Employees',
  'see_salaries': 'Salaries',
  'see_ratings': 'Teacher ratings, also who wrote them',
};
const _decide = {
  'decide_leave': 'Leave, after HR checked it',
  'decide_section': 'Section change and study break',
  'decide_salaries': 'Salaries',
  'decide_access': 'Access and new logins',
};
const _headTicks = {
  'see': 'See all classes and students',
  'correct': 'Correct marks and attendance',
  'teachers': 'Choose the teachers of classes',
  'move': 'Move classes and choose substitutes',
};

// =====================================================================
// Everybody
// =====================================================================
class AccessScreen extends ConsumerStatefulWidget {
  const AccessScreen({super.key});

  @override
  ConsumerState<AccessScreen> createState() => _AccessScreenState();
}

class _AccessScreenState extends ConsumerState<AccessScreen> {
  final _search = TextEditingController();
  String _show = '';

  @override
  void dispose() {
    _search.dispose();
    super.dispose();
  }

  Future<void> _add() async {
    ({int id, String loginId, String name, String password, DateTime? until})? made;
    final done = await askForm(
      context,
      title: 'Add a person',
      yes: 'Make the login',
      intro:
          'For everybody except teachers and students: the admin adds those. '
          'The system makes the login ID and a first password.',
      boxes: [
        (key: 'name', label: 'Full name', value: null, hint: null, min: 1, max: 150, lines: 1),
        (
          key: 'job',
          label: 'Position',
          value: null,
          hint: 'For example: Front office. A position alone gives no access',
          min: 1,
          max: 100,
          lines: 1,
        ),
      ],
      onSave: (typed) async {
        final a = await ref.read(officeRepositoryProvider).addPerson(typed['name']!, typed['job']!);
        made = (id: a.id, loginId: a.loginId, name: a.fullName, password: a.temporaryPassword, until: a.validUntil);
      },
    );
    final m = made;
    if (!done || m == null || !mounted) return;
    ref.invalidate(accessProvider);
    await showTemporaryPassword(context, loginId: m.loginId, name: m.name, password: m.password, validUntil: m.until);
    if (mounted) await context.push('/office/access/${m.id}'); // the next step: what may this person do?
  }

  static bool _plain(PersonAccess p) => p.isTeacher && p.levels.isEmpty;

  bool _fits(PersonAccess p) {
    final find = _search.text.trim().toLowerCase();
    if (!'${p.fullName} ${p.loginId} ${p.jobTitle ?? ''}'.toLowerCase().contains(find)) return false;
    return switch (_show) {
      '' => find.isNotEmpty || !_plain(p), // a college has many teachers: found by name or with the filter
      'off' => !p.isActive,
      'teachers' => _plain(p),
      'none' => p.levels.isEmpty && !p.isTeacher,
      _ => p.levels.contains(_show),
    };
  }

  @override
  Widget build(BuildContext context) {
    final value = ref.watch(accessProvider);
    return Scaffold(
      appBar: AppBar(title: const Text('People and access')),
      floatingActionButton: FloatingActionButton.extended(
        key: const Key('add_person'),
        onPressed: _add,
        icon: const Icon(Icons.person_add_alt_1),
        label: const Text('Add person'),
      ),
      body: AsyncView<AccessPage>(
        value: value,
        onRetry: () => ref.invalidate(accessProvider),
        data: (a) {
          final shown = a.people.where(_fits).toList();
          final plain = a.people.where(_plain).length;
          return RefreshIndicator(
            onRefresh: () => ref.refresh(accessProvider.future),
            child: ListView(
              key: const Key('access_list'),
              padding: const EdgeInsets.only(bottom: 96),
              children: [
                Padding(
                  padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
                  child: TextField(
                    key: const Key('access_search'),
                    controller: _search,
                    onChanged: (_) => setState(() {}),
                    decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Name, ID or position'),
                  ),
                ),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 16),
                  child: DropdownButtonFormField<String>(
                    key: const Key('access_show'),
                    initialValue: _show,
                    isExpanded: true,
                    decoration: const InputDecoration(labelText: 'Show'),
                    items: [
                      for (final (key, name) in [
                        ('', 'Office and heads'),
                        ('none', 'No access yet'),
                        ('teachers', 'Teachers only'),
                        ('off', 'Inactive (login is off)'),
                        for (final e in levelNames.entries) (e.key, e.value),
                      ])
                        DropdownMenuItem(value: key, child: Text(name)),
                    ],
                    onChanged: (v) => setState(() => _show = v ?? ''),
                  ),
                ),
                const SizedBox(height: 8),
                for (final p in shown) _PersonRow(p),
                if (shown.isEmpty) const EmptyNote('Nobody found.'),
                if (_show.isEmpty && _search.text.trim().isEmpty && plain > 0)
                  Padding(
                    padding: const EdgeInsets.fromLTRB(16, 8, 16, 0),
                    child: Text(
                      '$plain ${plain == 1 ? 'teacher' : 'teachers'} without another level: '
                      'search the name, or choose "Teachers only".',
                      style: TextStyle(color: Theme.of(context).colorScheme.outline),
                    ),
                  ),
                const Divider(height: 32),
                _Answers(a),
              ],
            ),
          );
        },
      ),
    );
  }
}

class _PersonRow extends StatelessWidget {
  const _PersonRow(this.p);
  final PersonAccess p;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return ListTile(
      key: Key('person_${p.id}'),
      leading: PersonAvatar(userId: p.id, name: p.fullName, photoId: null),
      title: Text(p.fullName),
      subtitle: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text(p.about),
          const SizedBox(height: 4),
          Transform.translate(
            offset: const Offset(-4, 0), // a Tag has a gap on its left
            child: !p.isActive
                ? Tag('Login is off', color: scheme.outline)
                : p.levels.isNotEmpty
                ? Tag(p.levels.map((x) => levelNames[x] ?? x).join(', '))
                : p.isTeacher
                ? Tag('Teacher', color: scheme.outline)
                : Tag('No access yet', color: scheme.error),
          ),
        ],
      ),
      trailing: const Icon(Icons.chevron_right),
      onTap: () => context.push('/office/access/${p.id}'),
    );
  }
}

/// Who answers the requests (section change, study break ...): the founder and management, or only management.
class _Answers extends ConsumerStatefulWidget {
  const _Answers(this.a);
  final AccessPage a;

  @override
  ConsumerState<_Answers> createState() => _AnswersState();
}

class _AnswersState extends ConsumerState<_Answers> {
  bool _busy = false;

  Future<void> _choose(bool? onlyManagement) async {
    if (onlyManagement == null || _busy) return;
    setState(() => _busy = true);
    final ok = await attempt(context, () async {
      await ref.read(officeRepositoryProvider).chooseAnswers(onlyManagement: onlyManagement);
      return true;
    });
    if (!mounted) return;
    setState(() => _busy = false);
    ref.invalidate(accessProvider);
    if (ok == true) showMessage(context, 'Saved');
  }

  @override
  Widget build(BuildContext context) {
    final a = widget.a;
    final mine = a.canChooseAnswers;
    String who(String right) => a.people
        .where((p) => p.isActive && p.levels.contains('management') && p.rights.contains(right))
        .map((p) => p.fullName)
        .join(', ');
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        const _Heading('Who answers the requests?'),
        RadioGroup<bool>(
          groupValue: a.onlyManagementAnswers,
          onChanged: _choose,
          child: Column(
            children: [
              for (final (value, text) in [
                (false, mine ? 'You and management' : 'The founder and management'),
                (true, mine ? 'Only management. You just look at records and charts' : 'Only management'),
              ])
                RadioListTile<bool>(
                  key: Key('answers_${value ? 'management' : 'both'}'),
                  value: value,
                  enabled: mine && !_busy,
                  title: Text(text),
                ),
            ],
          ),
        ),
        for (final MapEntry(:key, :value) in _decide.entries)
          ListTile(
            dense: true,
            title: Text(value),
            subtitle: Text(who(key).isEmpty ? 'Nobody in management' : who(key)),
          ),
        const Padding(
          padding: EdgeInsets.fromLTRB(16, 4, 16, 8),
          child: Text(
            'Section changes and study breaks are on the page Approvals. The others come with a later stage.',
          ),
        ),
      ],
    );
  }
}

class _Heading extends StatelessWidget {
  const _Heading(this.text);
  final String text;
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.fromLTRB(16, 16, 16, 4),
    child: Text(text, style: Theme.of(context).textTheme.titleMedium),
  );
}

// =====================================================================
// One person
// =====================================================================
class PersonAccessScreen extends ConsumerWidget {
  const PersonAccessScreen({super.key, required this.id});
  final int id;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final value = ref.watch(accessProvider);
    final page = value.value;
    final p = page?.people.where((x) => x.id == id).firstOrNull;
    if (page != null && p != null && !value.hasError) {
      return _OnePerson(page, p, key: ValueKey(p.stamp)); // somebody saved something else: start from that
    }
    return Scaffold(
      appBar: AppBar(title: const Text('Access')),
      body: AsyncView<AccessPage>(
        value: value,
        onRetry: () => ref.invalidate(accessProvider),
        data: (_) => const EmptyNote('This person was not found.'),
      ),
    );
  }
}

class _OnePerson extends ConsumerStatefulWidget {
  const _OnePerson(this.a, this.p, {super.key});
  final AccessPage a;
  final PersonAccess p;

  @override
  ConsumerState<_OnePerson> createState() => _OnePersonState();
}

class _OnePersonState extends ConsumerState<_OnePerson> {
  late final Set<String> _levels = {...widget.p.levels};
  late final Set<String> _rights = {...widget.p.rights};
  late int? _program = widget.p.head?.program.id;
  late final Set<String> _ticks = {
    ...widget.p.head?.may ?? const {'see'},
  };
  bool _dirty = false;
  bool _busy = false;

  PersonAccess get p => widget.p;
  bool get _locked => p.whyNotChange != null;
  bool get _needsProgram => _levels.contains('head') && _program == null;

  void _change(VoidCallback set) => setState(() {
    set();
    _dirty = true;
  });

  static void _put(Set<String> set, String key, bool on) => on ? set.add(key) : set.remove(key);

  void _setLevel(String key, bool on) => _change(() {
    _put(_levels, key, on);
    // nobody agrees to their own work: the tick goes when the other level comes
    if (on && key == 'hr') _rights.remove('decide_salaries');
    if (on && key == 'admin') _rights.remove('decide_section');
  });

  void _setRight(String key, bool on) => _change(() {
    _put(_rights, key, on);
    if (on && key == 'decide_salaries') _rights.add('see_salaries');
    if (!on && key == 'see_salaries') _rights.remove('decide_salaries');
  });

  void _setTick(String key, bool on) => _change(() {
    if (on) {
      _ticks.addAll({'see', key}); // nobody corrects what they can't see
    } else if (key == 'see') {
      _ticks.clear();
    } else {
      _ticks.remove(key);
    }
  });

  /// Runs one action on the server. true = it worked.
  Future<bool> _do(Future<void> Function() action) async {
    setState(() => _busy = true);
    final ok = await attempt(context, () async {
      await action();
      return true;
    });
    if (mounted) setState(() => _busy = false);
    return ok == true;
  }

  Future<void> _save(int? me) async {
    if (p.id == me && p.levels.contains('founder') && !_levels.contains('founder')) {
      final sure = await confirm(
        context,
        title: 'Give up your own level Founder?',
        message: 'You can’t give it back to yourself. Another founder has to do that.',
        yes: 'Give it up',
        danger: true,
      );
      if (!sure || !mounted) return;
    }
    final repo = ref.read(officeRepositoryProvider);
    final auth = ref.read(authControllerProvider.notifier);
    final program = _program;
    final ok = await _do(
      () => repo.setAccess(
        p.id,
        levels: _levels,
        rights: _levels.contains('management') ? _rights : const {},
        headOf: _levels.contains('head') && program != null ? (programId: program, may: _ticks) : null,
      ),
    );
    if (!ok || !mounted) return;
    setState(() => _dirty = false);
    showMessage(context, 'Access of ${p.fullName} saved');
    ref.invalidate(accessProvider);
    if (p.id == me) await auth.syncProfile(); // my own tiles
  }

  Future<void> _rename(int? me) async {
    final auth = ref.read(authControllerProvider.notifier);
    final done = await askForm(
      context,
      title: 'Name and position',
      yes: 'Save',
      boxes: [
        (key: 'name', label: 'Full name', value: p.fullName, hint: null, min: 1, max: 150, lines: 1),
        (key: 'job', label: 'Position', value: p.jobTitle, hint: null, min: 1, max: 100, lines: 1),
      ],
      onSave: (typed) => ref.read(officeRepositoryProvider).changePerson(p.id, typed['name']!, typed['job']!),
    );
    if (!done || !mounted) return;
    showMessage(context, 'Saved');
    ref.invalidate(accessProvider);
    if (p.id == me) await auth.syncProfile();
  }

  Future<void> _newPassword() async {
    final sure = await confirm(
      context,
      title: 'Make a new password for ${p.fullName}?',
      message: 'The old password stops working, and they are logged out everywhere.',
      yes: 'New password',
    );
    if (!sure || !mounted) return;
    ({String password, DateTime? validUntil})? made;
    final ok = await _do(() async => made = await ref.read(officeRepositoryProvider).newPassword(p.id));
    final m = made;
    if (!ok || m == null || !mounted) return;
    await showTemporaryPassword(
      context,
      loginId: p.loginId,
      name: p.fullName,
      password: m.password,
      validUntil: m.validUntil,
    );
    if (mounted) ref.invalidate(accessProvider);
  }

  Future<void> _clearEmailStep() async {
    if (!await confirmClearEmailStep(context, p.fullName) || !mounted) return;
    final ok = await _do(() => ref.read(officeRepositoryProvider).clearEmailStep(p.id));
    if (!mounted) return;
    ref.invalidate(accessProvider);
    if (ok) showMessage(context, 'At the next login ${p.fullName} types an email address again');
  }

  Future<void> _switchLogin() async {
    final on = !p.isActive;
    if (!on) {
      final sure = await confirm(
        context,
        title: 'Turn off the login of ${p.fullName}?',
        message: 'They can’t log in any more. Nothing is deleted, and you can turn it on again.',
        yes: 'Turn off',
        danger: true,
      );
      if (!sure || !mounted) return;
    }
    final ok = await _do(() => ref.read(officeRepositoryProvider).setLogin(p.id, on: on));
    if (!mounted) return;
    ref.invalidate(accessProvider);
    if (ok) showMessage(context, on ? 'The login is on again' : 'The login is off');
  }

  Widget _check(String key, String title, bool on, ValueChanged<bool>? set, {String? about, String? why}) {
    final scheme = Theme.of(context).colorScheme;
    return CheckboxListTile(
      key: Key('check_$key'),
      controlAffinity: ListTileControlAffinity.leading,
      value: on,
      onChanged: set == null || _busy ? null : (v) => set(v ?? false),
      title: Text(title),
      subtitle: about == null && why == null
          ? null
          : Text.rich(
              TextSpan(
                children: [
                  if (about != null) TextSpan(text: about),
                  if (why != null)
                    TextSpan(
                      text: '${about == null ? '' : '\n'}$why',
                      style: TextStyle(color: scheme.error),
                    ),
                ],
              ),
            ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final auth = ref.watch(authControllerProvider);
    final me = auth is LoggedIn ? auth.user : null;
    final founder = me?.isFounder ?? false;
    final theme = Theme.of(context);

    Widget right(MapEntry<String, String> r) {
      final why = switch (r.key) {
        'decide_salaries' when _levels.contains('hr') => 'Not with HR, because HR makes the list',
        'decide_section' when _levels.contains('admin') => 'Not with Admin, because the admin checks them first',
        _ => null,
      };
      final free = !_locked && founder && why == null;
      return _check(r.key, r.value, _rights.contains(r.key), free ? (v) => _setRight(r.key, v) : null, why: why);
    }

    final waits = [
      for (final x in _levels)
        if (_later.contains(x)) levelNames[x]!,
    ];
    final inApp =
        p.isTeacher ||
        _levels.contains('admin') ||
        _levels.contains('founder') ||
        (_levels.contains('management') && (_rights.contains('decide_access') || _rights.contains('decide_section')));

    return PopScope(
      canPop: !_dirty,
      onPopInvokedWithResult: (popped, _) async {
        if (popped) return;
        final leave = await confirm(
          context,
          title: 'Leave without saving?',
          message: 'The access you changed here is not saved yet.',
          yes: 'Leave',
        );
        if (!leave || !context.mounted) return;
        setState(() => _dirty = false);
        WidgetsBinding.instance.addPostFrameCallback((_) {
          if (context.mounted) context.pop();
        });
      },
      child: Scaffold(
        appBar: AppBar(
          title: const Text('Access'),
          actions: [
            if (!p.isTeacher && (!_locked || p.id == me?.id))
              IconButton(
                key: const Key('edit_name'),
                tooltip: 'Edit name and position',
                icon: const Icon(Icons.edit),
                onPressed: _busy ? null : () => _rename(me?.id),
              ),
          ],
        ),
        bottomNavigationBar: _locked
            ? null
            : SafeArea(
                child: Padding(
                  padding: const EdgeInsets.fromLTRB(16, 8, 16, 12),
                  child: Column(
                    mainAxisSize: MainAxisSize.min,
                    crossAxisAlignment: CrossAxisAlignment.stretch,
                    children: [
                      Text(
                        _needsProgram
                            ? 'Choose the program first'
                            : !widget.p.emailStep &&
                                  _levels.any(const {'founder', 'management', 'admin', 'hr'}.contains)
                            ? 'After saving this person logs in again, with a code by email'
                            : _dirty
                            ? 'Not saved yet'
                            : 'Works at once',
                        textAlign: TextAlign.center,
                        style: TextStyle(color: theme.colorScheme.outline),
                      ),
                      const SizedBox(height: 6),
                      FilledButton(
                        key: const Key('save_access'),
                        onPressed: _dirty && !_busy && !_needsProgram ? () => _save(me?.id) : null,
                        child: const Text('Save access'),
                      ),
                    ],
                  ),
                ),
              ),
        body: ListView(
          key: const PageStorageKey('access_person'),
          padding: const EdgeInsets.only(bottom: 24),
          children: [
            ListTile(
              contentPadding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
              leading: PersonAvatar(userId: p.id, name: p.fullName, photoId: null, radius: 26),
              title: Text(p.fullName, style: theme.textTheme.titleLarge),
              subtitle: Text(p.about),
              trailing: p.isActive ? null : Tag('Login is off', color: theme.colorScheme.outline),
            ),
            if (_locked)
              Padding(padding: const EdgeInsets.symmetric(horizontal: 16), child: NoteBox([sentence(p.whyNotChange!)])),
            const _Heading('Access levels'),
            for (final l in widget.a.levels)
              () {
                final why = l.whyNot ?? (l.key == 'head' && !p.isTeacher ? 'Only for a teacher' : null);
                return _check(
                  l.key,
                  l.name,
                  _levels.contains(l.key),
                  _locked || why != null ? null : (v) => _setLevel(l.key, v),
                  about: _about[l.key],
                  why: _locked ? null : why,
                );
              }(),
            if (_levels.contains('management')) ...[
              const _Heading('May see'),
              for (final r in _see.entries) right(r),
              const _Heading('May decide'),
              for (final r in _decide.entries) right(r),
            ],
            if (_levels.contains('head')) ...[
              const _Heading('Head of which program?'),
              RadioGroup<int>(
                groupValue: _program,
                onChanged: (v) => _change(() => _program = v),
                child: Column(
                  children: [
                    for (final x in widget.a.programs)
                      RadioListTile<int>(
                        key: Key('program_${x.id}'),
                        value: x.id,
                        enabled: !_locked && founder && !_busy,
                        title: Text(x.code ?? x.name),
                        subtitle: x.code == null ? null : Text(x.name),
                      ),
                  ],
                ),
              ),
              const _Heading('May do there'),
              for (final t in _headTicks.entries)
                _check(
                  'head_${t.key}',
                  t.value,
                  _ticks.contains(t.key),
                  !_locked && founder ? (v) => _setTick(t.key, v) : null,
                  about: t.key == 'move' ? 'Saved now, works when the timetable is built' : null,
                ),
            ],
            const _Heading('Where this person works'),
            Padding(
              padding: const EdgeInsets.symmetric(horizontal: 16),
              child: Text(
                [
                  inApp ? 'In this app and on the website.' : 'Only on the website.',
                  if (waits.isNotEmpty) 'The pages for ${waits.join(', ')} come with the next stages.',
                ].join(' '),
                key: const Key('works_where'),
              ),
            ),
            const Divider(height: 32),
            const _Heading('Login'),
            if (p.whyNotLogin != null)
              Padding(
                padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
                child: Text(sentence(p.whyNotLogin!)),
              )
            else ...[
              ListTile(
                key: const Key('new_password'),
                enabled: !_busy,
                leading: const Icon(Icons.lock_reset),
                title: const Text('New password'),
                onTap: _newPassword,
              ),
              if (p.emailStep && p.id != me?.id)
                ListTile(
                  key: const Key('clear_email_step'),
                  enabled: !_busy,
                  leading: const Icon(Icons.mail_lock_outlined),
                  title: const Text('Clear the email step'),
                  subtitle: const Text('When the email and the backup codes are lost'),
                  onTap: _clearEmailStep,
                ),
              ListTile(
                key: const Key('switch_login'),
                enabled: !_busy,
                leading: Icon(p.isActive ? Icons.block : Icons.check_circle_outline),
                title: Text(p.isActive ? 'Turn login off' : 'Turn login on'),
                onTap: _switchLogin,
              ),
            ],
          ],
        ),
      ),
    );
  }
}
