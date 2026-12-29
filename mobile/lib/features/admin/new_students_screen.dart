/// New students: accepted by admission, or back after dropping out. The admin ticks them and chooses the section; then
/// Enrollment makes the login on the website (Stage 14). The server checks everything again.
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/api_client.dart';
import '../../data/assignment_models.dart' show niceDateTime;
import '../../data/new_student_models.dart';
import '../office/soft.dart';
import 'admin_common.dart';

String _many(int n, String one) => '$n $one${n == 1 ? '' : 's'}';

class NewStudentsScreen extends ConsumerStatefulWidget {
  const NewStudentsScreen({super.key});

  @override
  ConsumerState<NewStudentsScreen> createState() => _NewStudentsScreenState();
}

class _NewStudentsScreenState extends ConsumerState<NewStudentsScreen> {
  int? _program; // null = the first one where somebody waits
  final _ticked = <String>{};
  bool _busy = false;

  Future<void> _reload() => ref.refresh(newStudentsProvider.future).then((_) {}, onError: (_) {});

  /// Runs one step, says what happened and loads the list again (also after a problem: somebody else was faster).
  Future<void> _do(Future<String?> Function() step) async {
    setState(() => _busy = true);
    final said = await attempt(context, step);
    if (!mounted) return;
    setState(() => _busy = false);
    if (said != null) showMessage(context, said);
    ref.invalidate(newStudentsProvider);
    invalidateClasses(ref);
  }

  Future<void> _choose(List<NewStudent> picked, List<SectionChoice> sections, String program) async {
    final section = await showModalBottomSheet<SectionChoice>(
      context: context,
      isScrollControlled: true,
      showDragHandle: true,
      constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * 0.8),
      builder: (_) => _SectionSheet(sections: sections, count: picked.length, program: program),
    );
    if (section == null || !mounted) return;
    final repo = ref.read(adminRepositoryProvider);
    await _do(() async {
      ({String section, int count, bool inClass}) done;
      try {
        done = await repo.chooseSection(picked, section.id);
      } on ApiException catch (e) {
        final full = e.statusCode == 409 && RegExp(r' has \d+ seats? and ').hasMatch(e.message);
        if (!full || !mounted) rethrow;
        final sure = await confirm(
          context,
          title: 'The section is full',
          message: '${e.message}. Put them in anyway?',
          yes: 'Put them in',
        );
        if (!sure) return null;
        done = await repo.chooseSection(picked, section.id, fullOk: true);
      }
      _ticked.clear();
      return '${_many(done.count, 'student')} joined section ${done.section}. '
          '${done.inClass ? '' : 'They are in no class yet. '}Enrollment got a notification';
    });
  }

  Future<void> _notBack(NewStudent s) async {
    if (!await confirm(
      context,
      title: '${s.fullName} does not come back?',
      message: 'The student leaves this list and stays dropped out. You can bring the student back again later.',
      yes: 'Does not come back',
    )) {
      return;
    }
    if (!mounted) return;
    await _do(() async {
      await ref.read(adminRepositoryProvider).notBack(s.studentId!);
      return '${s.fullName} stays dropped out';
    });
  }

  Future<void> _putBack(PlacedStudent p) async {
    if (!await confirm(
      context,
      title: 'Put ${p.fullName} back in the list?',
      message:
          'Use this when section ${p.place} was wrong. The student leaves its classes, and you choose the section again.',
      yes: 'Put back',
    )) {
      return;
    }
    if (!mounted) return;
    await _do(() async {
      await ref.read(adminRepositoryProvider).putBack(p.id);
      return '${p.fullName} waits for a section again';
    });
  }

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    final value = ref.watch(newStudentsProvider);
    final d = value.value;
    final program = d == null
        ? null
        : d.programs.where((p) => p.id == _program).firstOrNull ??
              d.programs.where((p) => p.waiting > 0).firstOrNull ??
              d.programs.firstOrNull;
    final waiting = [...?d?.students.where((x) => x.programId == program?.id)];
    final sections = [...?d?.sections.where((x) => x.programId == program?.id)];
    final picked = [...waiting.where((x) => _ticked.contains(x.key))]; // who was placed meanwhile falls out
    return Scaffold(
      backgroundColor: s.page,
      appBar: AppBar(
        backgroundColor: s.page,
        surfaceTintColor: Colors.transparent,
        scrolledUnderElevation: 0,
        title: Text(
          'New students',
          style: TextStyle(color: s.ink, fontWeight: FontWeight.w700),
        ),
      ),
      floatingActionButton: picked.isEmpty || sections.isEmpty
          ? null
          : FloatingActionButton.extended(
              key: const Key('choose_section'),
              onPressed: _busy ? null : () => _choose(picked, sections, program!.code),
              icon: const Icon(Icons.group_add_rounded),
              label: Text('Choose the section for ${picked.length}'),
            ),
      body: d == null
          ? AsyncView<NewStudentsPage>(value: value, data: (_) => const SizedBox(), onRetry: _reload)
          : RefreshIndicator(
              onRefresh: _reload,
              child: ListView(
                key: const Key('new_students'),
                physics: const AlwaysScrollableScrollPhysics(),
                padding: const EdgeInsets.fromLTRB(softGap, 4, softGap, 96),
                children: [
                  if (program == null)
                    const EmptyNote('No programs yet.')
                  else ...[
                    _programs(d.programs, program),
                    const SizedBox(height: 14),
                    _waiting(s, waiting, sections, program),
                    if (d.placed.isNotEmpty) ...[const SizedBox(height: softGap), _placed(s, d.placed)],
                  ],
                ],
              ),
            ),
    );
  }

  Widget _programs(List<WaitingProgram> all, WaitingProgram now) => Wrap(
    spacing: 8,
    children: [
      for (final p in all)
        ChoiceChip(
          key: Key('program_${p.id}'),
          label: Text('${p.code} (${p.waiting})'),
          selected: p.id == now.id,
          onSelected: (_) => setState(() {
            _program = p.id;
            _ticked.clear();
          }),
        ),
    ],
  );

  Widget _waiting(Soft s, List<NewStudent> list, List<SectionChoice> sections, WaitingProgram program) => SoftCard(
    title: 'Wait for a section',
    count: list.length,
    sub: list.isEmpty
        ? 'Nobody of ${program.code} waits for a section.'
        : sections.isEmpty
        ? '${program.code} has no section yet. Add one under Course.'
        : 'Tick the students, then choose the section.',
    children: [
      const SizedBox(height: 6),
      for (final (i, x) in list.indexed) ...[if (i > 0) Divider(height: 1, color: s.line), _student(s, x)],
    ],
  );

  Widget _student(Soft s, NewStudent x) {
    final on = _ticked.contains(x.key);
    void turn() => setState(() => on ? _ticked.remove(x.key) : _ticked.add(x.key));
    final lines = [
      if (x.comesBack) ...[
        'ID ${x.studentNo}${x.oldSection == null ? '' : ', was in ${x.oldSection}'}',
        ?x.reason,
      ] else ...[
        x.session == null ? 'Did not say when to start' : 'Wants to start in ${x.session}',
        if (x.wish != null) 'Wish: ${x.wish}',
        'Accepted ${niceDateTime(x.since)}',
      ],
    ];
    return InkWell(
      key: Key('new_${x.key}'),
      onTap: turn,
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 10),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Checkbox(value: on, onChanged: (_) => turn(), visualDensity: VisualDensity.compact),
            const SizedBox(width: 6),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Wrap(
                    crossAxisAlignment: WrapCrossAlignment.center,
                    children: [
                      Text(x.fullName, style: s.text.copyWith(fontWeight: FontWeight.w700)),
                      if (x.comesBack) const Tag('Comes back', color: Color(0xFFC77700)),
                    ],
                  ),
                  for (final line in lines) Text(line, style: s.small),
                  if (x.comesBack)
                    TextButton(
                      key: Key('not_back_${x.studentId}'),
                      style: TextButton.styleFrom(padding: EdgeInsets.zero, visualDensity: VisualDensity.compact),
                      onPressed: _busy ? null : () => _notBack(x),
                      child: const Text('Does not come back'),
                    ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _placed(Soft s, List<PlacedStudent> list) => SoftCard(
    key: const Key('placed'),
    title: 'Wait for the login',
    count: list.length,
    sub: 'They are in the classes of the section, from the session they chose on. Enrollment makes the ID and the login.',
    children: [
      const SizedBox(height: 6),
      for (final (i, p) in list.indexed) ...[
        if (i > 0) Divider(height: 1, color: s.line),
        Padding(
          padding: const EdgeInsets.symmetric(vertical: 10),
          child: Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(p.fullName, style: s.text.copyWith(fontWeight: FontWeight.w700)),
                    Text('${p.place}, ${niceDateTime(p.placedAt)}${p.cameBack ? ', came back' : ''}', style: s.small),
                    if (p.stays != null) Text(p.stays!, style: s.small),
                  ],
                ),
              ),
              if (p.stays == null)
                TextButton(
                  key: Key('put_back_${p.id}'),
                  onPressed: _busy ? null : () => _putBack(p),
                  child: const Text('Put back'),
                ),
            ],
          ),
        ),
      ],
    ],
  );
}

/// The sections with their seats and classes, from below. The answer is the chosen one.
class _SectionSheet extends StatefulWidget {
  const _SectionSheet({required this.sections, required this.count, required this.program});
  final List<SectionChoice> sections;
  final int count;
  final String program;

  @override
  State<_SectionSheet> createState() => _SectionSheetState();
}

class _SectionSheetState extends State<_SectionSheet> {
  SectionChoice? _chosen;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    final chosen = _chosen;
    return SafeArea(
      child: Padding(
        padding: const EdgeInsets.fromLTRB(20, 0, 20, 16),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text('Section of ${widget.program}', style: s.heading),
            const SizedBox(height: 12),
            Flexible(child: ListView(shrinkWrap: true, children: [for (final x in widget.sections) _choice(s, x)])),
            if (chosen != null && chosen.classes.isEmpty)
              Padding(
                padding: const EdgeInsets.only(top: 4, bottom: 8),
                child: Text(
                  'Section ${chosen.name} has no classes now. When you add classes for the whole section, these '
                  'students are in them.',
                  style: s.small,
                ),
              ),
            const SizedBox(height: 8),
            FilledButton(
              key: const Key('put_in_section'),
              style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(50)),
              onPressed: chosen == null ? null : () => Navigator.pop(context, chosen),
              child: Text(
                chosen == null ? 'Choose a section' : 'Put ${_many(widget.count, 'student')} in section ${chosen.name}',
              ),
            ),
          ],
        ),
      ),
    );
  }

  Widget _choice(Soft s, SectionChoice x) {
    final on = x.id == _chosen?.id;
    return Semantics(
      button: true,
      selected: on,
      child: Padding(
        padding: const EdgeInsets.only(bottom: 10),
        child: Material(
          color: on ? s.blue.withValues(alpha: 0.12) : s.track.withValues(alpha: 0.55),
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(16),
            side: BorderSide(color: on ? s.blue : Colors.transparent, width: 1.5),
          ),
          clipBehavior: Clip.antiAlias,
          child: InkWell(
            key: Key('section_choice_${x.id}'),
            onTap: () => setState(() => _chosen = x),
            child: Padding(
              padding: const EdgeInsets.all(14),
              child: Row(
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text('Section ${x.name}', style: s.text.copyWith(fontWeight: FontWeight.w700)),
                        Text(x.classes.isEmpty ? 'No classes yet' : x.classes.join('\n'), style: s.small),
                      ],
                    ),
                  ),
                  const SizedBox(width: 10),
                  Column(
                    crossAxisAlignment: CrossAxisAlignment.end,
                    children: [
                      Text(
                        x.seats == null ? _many(x.students, 'student') : '${x.students} of ${x.seats}',
                        style: s.text,
                      ),
                      if (x.full) Tag('Full', color: Theme.of(context).colorScheme.error),
                    ],
                  ),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }
}
