import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../students/student_detail_screen.dart' show openStudent;
import '../../data/grade_models.dart';
import '../../data/models.dart';
import '../admin/admin_common.dart';
import '../assignments/class_assignments_screen.dart' show assignmentClassesProvider, roleOf;
import '../attendance/classes_screen.dart' show SessionPicker;
import '../notifications/notification_providers.dart' show pageOpenedProvider;
import 'grade_providers.dart';
import 'history_screen.dart' show HistoryTile;

/// The Grade tile. Students: my subjects with total and letter. Teachers / admin: pick a class.
class GradeHomeScreen extends ConsumerStatefulWidget {
  const GradeHomeScreen({super.key});

  @override
  ConsumerState<GradeHomeScreen> createState() => _GradeHomeScreenState();
}

class _GradeHomeScreenState extends ConsumerState<GradeHomeScreen> {
  int? _sessionId; // null = current
  String _search = '';

  @override
  Widget build(BuildContext context) {
    final role = roleOf(ref);
    return Scaffold(
      appBar: AppBar(
        title: const Text('Grade'),
        actions: [
          if (role == Role.admin)
            IconButton(
              key: const Key('open_scale'),
              tooltip: 'Letter grades',
              icon: const Icon(Icons.tune),
              onPressed: () => context.push('/admin/grade-scale'),
            ),
        ],
      ),
      body: ListView(
        key: const Key('grade_home'),
        padding: const EdgeInsets.all(16),
        children: [
          if (role == Role.student) HistoryTile(onTap: () => context.push('/history')),
          SessionPicker(value: _sessionId, onChanged: (v) => setState(() => _sessionId = v)),
          if (role == Role.admin) ...[
            const SizedBox(height: 12),
            TextField(
              key: const Key('grade_class_search'),
              decoration: const InputDecoration(labelText: 'Search class', prefixIcon: Icon(Icons.search)),
              onChanged: (v) => setState(() => _search = v.trim().toLowerCase()),
            ),
          ],
          const SizedBox(height: 12),
          if (role == Role.student) _MyGrades(_sessionId) else _StaffClasses(_sessionId, _search),
        ],
      ),
    );
  }
}

class _MyGrades extends ConsumerWidget {
  const _MyGrades(this.sessionId);
  final int? sessionId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    // the final grades of all these subjects stand here, so their notifications are read
    ref.listen(myGradesProvider(sessionId), (_, now) {
      if (now case AsyncData(:final value) when value.isNotEmpty) {
        unawaited(ref.read(pageOpenedProvider)('grades', [for (final g in value) g.offering.id]));
      }
    });
    return AsyncView(
      value: ref.watch(myGradesProvider(sessionId)),
      onRetry: () => ref.invalidate(myGradesProvider(sessionId)),
      data: (list) => Column(
        children: [
          if (list.isEmpty) const EmptyNote('No subjects in this session.'),
          for (final g in list)
            listCard(
              context,
              ListTile(
                key: Key('my_grade_${g.offering.id}'),
                leading: CircleAvatar(child: Text(g.grade?.letter ?? '–')),
                title: Text(g.offering.subject.name),
                subtitle: Text('${g.offering.title}\n${g.grade?.text ?? 'Total so far ${g.soFar?.text ?? '–'}'}'),
                isThreeLine: true,
                trailing: const Icon(Icons.chevron_right),
                onTap: () => context.push('/grades/my/${g.offering.id}'),
              ),
            ),
        ],
      ),
    );
  }
}

class _StaffClasses extends ConsumerWidget {
  const _StaffClasses(this.sessionId, this.search);
  final int? sessionId;
  final String search;

  @override
  Widget build(BuildContext context, WidgetRef ref) => AsyncView(
    value: ref.watch(assignmentClassesProvider(sessionId)),
    onRetry: () => ref.invalidate(assignmentClassesProvider(sessionId)),
    data: (list) {
      final shown = list
          .where((o) => search.isEmpty || '${o.title} ${o.subject.name}'.toLowerCase().contains(search))
          .toList();
      return Column(
        children: [
          if (shown.isEmpty) const EmptyNote('No classes in this session.'),
          for (final o in shown)
            listCard(
              context,
              ListTile(
                key: Key('grade_class_${o.id}'),
                leading: CircleAvatar(child: Text(o.section.name)),
                title: Text(o.subject.name),
                subtitle: Text(o.title),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => context.push('/grades/class/${o.id}'),
              ),
            ),
        ],
      );
    },
  );
}

/// Teachers / admin: one row per student with every part, the total and the letter.
class GradebookScreen extends ConsumerWidget {
  const GradebookScreen({super.key, required this.offeringId});
  final int offeringId;

  Future<void> _export(BuildContext context, WidgetRef ref) async {
    final file = await attempt(context, () => ref.read(gradeRepositoryProvider).exportCsv(offeringId));
    if (file == null) return;
    final saved = await ref.read(fileAccessProvider).saveText(file.$2, file.$1);
    if (saved && context.mounted) showMessage(context, 'Saved ${file.$2}');
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final value = ref.watch(gradebookProvider(offeringId));
    final book = value.value;
    final typed = book?.parts.where((p) => p.typed).toList() ?? const <Part>[];
    return Scaffold(
      appBar: AppBar(
        title: Text(book?.offering.title ?? 'Grade'),
        actions: [
          if (book != null)
            PopupMenuButton<String>(
              key: const Key('gradebook_menu'),
              onSelected: (v) => switch (v) {
                'export' => _export(context, ref),
                'changes' => context.push('/attendance/class/$offeringId/changes'),
                _ => context.push('/grades/class/$offeringId/enter/$v'),
              },
              itemBuilder: (_) => [
                if (book.canEdit)
                  for (final p in typed)
                    PopupMenuItem(key: Key('enter_${p.id}'), value: '${p.id}', child: Text('Enter marks: ${p.name}')),
                const PopupMenuItem(key: Key('grade_changes'), value: 'changes', child: Text('Change history')),
                const PopupMenuItem(key: Key('export_grades'), value: 'export', child: Text('Export CSV')),
              ],
            ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: () => ref.refresh(gradebookProvider(offeringId).future),
        child: AsyncView(
          value: value,
          onRetry: () => ref.invalidate(gradebookProvider(offeringId)),
          data: (b) => ListView(
            key: const Key('gradebook'),
            padding: const EdgeInsets.all(16),
            children: [
              Text(b.offering.subject.name, style: Theme.of(context).textTheme.titleLarge),
              Text(
                'Parts: ${b.parts.map((p) => '${p.name} ${num2(p.maxMarks)}').join(' + ')}',
                key: const Key('gradebook_parts'),
              ),
              if (b.parts.length == 1)
                const Padding(
                  padding: EdgeInsets.only(top: 4),
                  child: Text('DQs and assignments are added here when they are published.'),
                ),
              if (b.canEdit)
                Padding(
                  padding: const EdgeInsets.only(top: 12),
                  child: Wrap(
                    spacing: 8,
                    runSpacing: 8,
                    children: [
                      OutlinedButton.icon(
                        key: const Key('class_parts'),
                        icon: const Icon(Icons.add),
                        label: const Text('Extra parts'),
                        onPressed: () => context.push('/grades/class/$offeringId/parts'),
                      ),
                      for (final p in typed)
                        OutlinedButton.icon(
                          key: Key('enter_button_${p.id}'),
                          icon: const Icon(Icons.edit_note),
                          label: Text('Enter ${p.name}'),
                          onPressed: () => context.push('/grades/class/$offeringId/enter/${p.id}'),
                        ),
                    ],
                  ),
                ),
              const SizedBox(height: 12),
              _PublishCard(b, offeringId),
              const SizedBox(height: 12),
              if (b.students.isEmpty) const EmptyNote('No students in this class yet.'),
              for (final r in b.students) _Row(b, r, offeringId),
            ],
          ),
        ),
      ),
    );
  }
}

/// Session not ended: explain. Ended: publish to students (or unpublish to fix a mistake).
class _PublishCard extends ConsumerStatefulWidget {
  const _PublishCard(this.book, this.offeringId);
  final Gradebook book;
  final int offeringId;
  @override
  ConsumerState<_PublishCard> createState() => _PublishCardState();
}

class _PublishCardState extends ConsumerState<_PublishCard> {
  bool _busy = false;

  Future<void> _set(bool publish) async {
    if (!publish) {
      final ok = await showDialog<bool>(
        context: context,
        builder: (d) => AlertDialog(
          title: const Text('Unpublish grades?'),
          content: const Text('Students will no longer see their final total and grade.'),
          actions: [
            TextButton(onPressed: () => Navigator.pop(d, false), child: const Text('Cancel')),
            FilledButton(
              key: const Key('unpublish_confirm'),
              onPressed: () => Navigator.pop(d, true),
              child: const Text('Unpublish'),
            ),
          ],
        ),
      );
      if (ok != true || !mounted) return;
    }
    setState(() => _busy = true);
    final book = await attempt(context, () => ref.read(gradeRepositoryProvider).publish(widget.offeringId, publish));
    if (!mounted) return;
    setState(() => _busy = false);
    if (book == null) return;
    ref.invalidate(gradebookProvider(widget.offeringId));
    showMessage(context, publish ? 'Grades published to students' : 'Grades hidden from students');
  }

  @override
  Widget build(BuildContext context) {
    final b = widget.book;
    if (!b.sessionEnded) {
      return listCard(
        context,
        const ListTile(
          key: Key('publish_waiting'),
          leading: Icon(Icons.hourglass_top),
          title: Text('Totals so far'),
          subtitle: Text(
            'They grow with every mark and class day. When the admin completes the session, '
            'you can check the final grades and publish them.',
          ),
        ),
      );
    }
    return listCard(
      context,
      ListTile(
        key: const Key('publish_card'),
        leading: Icon(b.published ? Icons.visibility : Icons.visibility_off),
        title: Text(b.published ? 'Published to students' : 'Not published to students yet'),
        subtitle: Text(
          b.published
              ? 'Students can see their final total and grade.'
              : 'Check the totals, then publish them to students.',
        ),
        trailing: !b.canPublish
            ? null
            : b.published
            ? TextButton(
                key: const Key('unpublish_grades'),
                onPressed: _busy ? null : () => _set(false),
                child: const Text('Unpublish'),
              )
            : FilledButton(
                key: const Key('publish_grades'),
                onPressed: _busy ? null : () => _set(true),
                child: const Text('Publish'),
              ),
      ),
    );
  }
}

class _Row extends StatelessWidget {
  const _Row(this.book, this.row, this.offeringId);
  final Gradebook book;
  final GradebookRow row;
  final int offeringId;

  @override
  Widget build(BuildContext context) {
    final parts = [
      for (var i = 0; i < book.parts.length; i++)
        '${book.parts[i].name} ${row.parts[i] == null ? '–' : num2(row.parts[i]!)}',
    ];
    final by = {for (final c in row.corrections) ?c?.by};
    return listCard(
      context,
      ListTile(
        key: Key('gb_${row.student.id}'),
        leading: CircleAvatar(child: Text(row.grade?.letter ?? '–')),
        title: Text('${row.student.fullName} (${row.student.studentNo})'),
        subtitle: Text(
          '${parts.join(' · ')}\nTotal ${row.grade?.text ?? 'so far ${row.soFar?.text ?? '–'}'}${by.isEmpty ? '' : '\nSet by ${by.join(', ')}'}',
        ),
        isThreeLine: true,
        trailing: IconButton(
          key: Key('gb_profile_${row.student.id}'),
          tooltip: 'Student details',
          icon: const Icon(Icons.person_outline),
          onPressed: () => openStudent(context, row.student.id),
        ),
        onTap: () => context.push('/grades/class/$offeringId/student/${row.student.id}'),
      ),
    );
  }
}

/// Type one part's marks (e.g. Class activity) for the whole class, then save once.
class EnterMarksScreen extends ConsumerStatefulWidget {
  const EnterMarksScreen({super.key, required this.offeringId, required this.componentId});
  final int offeringId;
  final int componentId;

  @override
  ConsumerState<EnterMarksScreen> createState() => _EnterMarksScreenState();
}

class _EnterMarksScreenState extends ConsumerState<EnterMarksScreen> {
  final Map<int, TextEditingController> _fields = {};
  final Map<int, String> _start = {};
  bool _saving = false;

  @override
  void dispose() {
    for (final c in _fields.values) {
      c.dispose();
    }
    super.dispose();
  }

  TextEditingController _field(int studentId, double? value) => _fields.putIfAbsent(studentId, () {
    final text = value == null ? '' : num2(value);
    _start[studentId] = text;
    return TextEditingController(text: text);
  });

  Future<void> _save(Part part) async {
    final changed = <int, double?>{};
    final problems = <String>[];
    for (final e in _fields.entries) {
      final text = e.value.text.trim();
      if (text == _start[e.key]) continue;
      final n = text.isEmpty ? null : double.tryParse(text);
      if (text.isNotEmpty && (n == null || n < 0 || n > part.maxMarks)) {
        problems.add(text);
      } else {
        changed[e.key] = n;
      }
    }
    if (problems.isNotEmpty) {
      showMessage(context, 'Marks must be from 0 to ${num2(part.maxMarks)}');
      return;
    }
    if (changed.isEmpty) {
      showMessage(context, 'Nothing changed');
      return;
    }
    setState(() => _saving = true);
    final book = await attempt(
      context,
      () => ref.read(gradeRepositoryProvider).saveMarks(widget.offeringId, widget.componentId, changed),
    );
    if (!mounted) return;
    setState(() => _saving = false);
    if (book == null) return;
    ref.invalidate(gradebookProvider(widget.offeringId));
    ref.invalidate(studentGradesProvider);
    showMessage(context, 'Saved ${changed.length} mark${changed.length == 1 ? '' : 's'}');
    context.pop();
  }

  @override
  Widget build(BuildContext context) {
    final value = ref.watch(gradebookProvider(widget.offeringId));
    return Scaffold(
      appBar: AppBar(title: const Text('Enter marks')),
      body: AsyncView(
        value: value,
        onRetry: () => ref.invalidate(gradebookProvider(widget.offeringId)),
        data: (b) {
          final index = b.parts.indexWhere((p) => p.id == widget.componentId);
          if (index < 0) return const EmptyNote('This part is not in the subject.');
          final part = b.parts[index];
          return ListView(
            padding: const EdgeInsets.all(16),
            children: [
              Text('${part.name} (out of ${num2(part.maxMarks)})', style: Theme.of(context).textTheme.titleLarge),
              const Text('Leave a box empty for no mark. Only changed boxes are saved.'),
              const SizedBox(height: 12),
              for (final r in b.students)
                Padding(
                  padding: const EdgeInsets.only(bottom: 8),
                  child: Row(
                    children: [
                      Expanded(
                        child: Text(
                          [
                            r.student.fullName,
                            r.student.studentNo,
                            if (r.correction(index) != null) 'Set by ${r.correction(index)!.by}',
                          ].join('\n'),
                        ),
                      ),
                      if (r.correction(index)?.locked ?? false)
                        IconButton(
                          key: Key('mark_locked_${r.student.id}'),
                          tooltip: 'Why can’t I change it?',
                          icon: const Icon(Icons.lock_outline),
                          onPressed: () => showMessage(context, r.correction(index)!.text),
                        ),
                      SizedBox(
                        width: 96,
                        child: TextField(
                          enabled: !(r.correction(index)?.locked ?? false),
                          key: Key('enter_mark_${r.student.id}'),
                          controller: _field(r.student.id, r.parts[index]),
                          keyboardType: const TextInputType.numberWithOptions(decimal: true),
                          inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'[0-9.]'))],
                          textAlign: TextAlign.center,
                          decoration: InputDecoration(suffixText: '/${num2(part.maxMarks)}'),
                        ),
                      ),
                    ],
                  ),
                ),
              const SizedBox(height: 16),
              FilledButton(
                key: const Key('save_marks'),
                onPressed: _saving || !b.canEdit ? null : () => _save(part),
                child: const Text('Save marks'),
              ),
              if (!b.canEdit)
                const Padding(
                  padding: EdgeInsets.only(top: 8),
                  child: Text('This session is finished: only the admin can change marks.'),
                ),
            ],
          );
        },
      ),
    );
  }
}
