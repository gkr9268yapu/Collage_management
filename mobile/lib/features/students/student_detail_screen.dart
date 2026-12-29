import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/attendance_models.dart' show niceDate;
import '../../data/grade_models.dart' show num2;
import '../../data/history_models.dart';
import '../../data/models.dart';
import '../../data/student_models.dart';
import '../../data/student_repository.dart';
import '../admin/admin_common.dart';
import '../assignments/class_assignments_screen.dart' show roleOf;
import '../auth/auth_controller.dart';
import '../grades/grade_providers.dart';
import '../profile/person_avatar.dart';
import '../requests/request_widgets.dart';
import 'detail_cards.dart';
import 'student_tabs.dart';

final studentRepositoryProvider = Provider((ref) => StudentRepository(ref.watch(apiClientProvider)));

final studentDetailProvider = FutureProvider.autoDispose.family<StudentDetail, ({int studentId, int? sessionId})>(
  (ref, k) => ref.watch(studentRepositoryProvider).detail(k.studentId, sessionId: k.sessionId),
);

/// Opens a student's details page (teachers and admin).
void openStudent(BuildContext context, int studentId) => context.push('/students/$studentId');

/// Teachers and admin: one student with the most important numbers on top and four tabs below.
/// A teacher sees only their own classes, without GPA, history and private details; the server sends nothing else.
class StudentDetailScreen extends ConsumerStatefulWidget {
  const StudentDetailScreen({super.key, required this.studentId});
  final int studentId;

  @override
  ConsumerState<StudentDetailScreen> createState() => _StudentDetailScreenState();
}

class _StudentDetailScreenState extends ConsumerState<StudentDetailScreen> with SingleTickerProviderStateMixin {
  late final bool _admin = roleOf(ref) == Role.admin;
  late final _names = ['Subjects', 'Attendance', if (_admin) 'History', 'Details'];
  late final _tabs = TabController(length: _names.length, vsync: this)..addListener(() => setState(() {}));
  int? _sessionId; // null = current

  @override
  void dispose() {
    _tabs.dispose();
    super.dispose();
  }

  Future<void> _refresh(({int studentId, int? sessionId}) key) async {
    if (_admin) ref.invalidate(historyProvider(widget.studentId));
    ref.invalidate(studentDetailProvider(key));
    await ref.read(studentDetailProvider(key).future);
  }

  @override
  Widget build(BuildContext context) {
    final key = (studentId: widget.studentId, sessionId: _sessionId);
    final value = ref.watch(studentDetailProvider(key));
    final history = _admin ? ref.watch(historyProvider(widget.studentId)) : null;
    final tab = _names[_tabs.index];
    return Scaffold(
      appBar: AppBar(
        title: const Text('Student'),
        actions: [
          if (_admin)
            IconButton(
              key: const Key('student_edit'),
              tooltip: 'Edit student',
              icon: const Icon(Icons.edit_outlined),
              onPressed: () async {
                await context.push('/admin/students/${widget.studentId}');
                ref.invalidate(studentDetailProvider);
              },
            ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: () => _refresh(key),
        child: AsyncView(
          value: value,
          onRetry: () => ref.invalidate(studentDetailProvider(key)),
          data: (d) => Align(
            alignment: Alignment.topCenter,
            child: ConstrainedBox(
              constraints: const BoxConstraints(maxWidth: 760),
              child: ListView(
                key: const Key('student_detail'),
                physics: const AlwaysScrollableScrollPhysics(),
                padding: const EdgeInsets.all(16),
                children: [
                  _Head(d.student),
                  const SizedBox(height: 16),
                  _Numbers(d, history: history?.value, admin: _admin),
                  const SizedBox(height: 8),
                  TabBar(
                    controller: _tabs,
                    labelPadding: const EdgeInsets.symmetric(horizontal: 4),
                    tabs: [
                      for (final n in _names)
                        Tab(
                          key: Key('student_tab_${n.toLowerCase()}'),
                          child: FittedBox(fit: BoxFit.scaleDown, child: Text(n)),
                        ),
                    ],
                  ),
                  const SizedBox(height: 16),
                  if (tab == 'Subjects' || tab == 'Attendance') ...[
                    if (d.sessions.isNotEmpty) _sessionChoice(d),
                    if (d.classes.isEmpty) const EmptyNote('No classes of this student in this session.'),
                  ],
                  if (tab == 'Subjects') SubjectsTab(d.classes, key: ValueKey(d.sessionId), studentId: d.student.id),
                  if (tab == 'Attendance') AttendanceTab(d.classes, key: ValueKey(d.sessionId)),
                  if (tab == 'History')
                    switch (history!) {
                      AsyncValue(:final value?) => HistoryTab(value, studentId: d.student.id),
                      AsyncValue(:final error?) => EmptyNote('$error'),
                      _ => const Padding(
                        padding: EdgeInsets.all(32),
                        child: Center(child: CircularProgressIndicator()),
                      ),
                    },
                  if (tab == 'Details') ..._details(d.student, history?.value?.started),
                ],
              ),
            ),
          ),
        ),
      ),
    );
  }

  Widget _sessionChoice(StudentDetail d) => Padding(
    padding: const EdgeInsets.only(bottom: 16),
    child: DropdownButtonFormField<int?>(
      key: const Key('student_session'),
      isExpanded: true,
      initialValue: d.sessions.any((s) => s.id == d.sessionId) ? d.sessionId : null,
      decoration: const InputDecoration(labelText: 'Session'),
      items: [
        if (!d.sessions.any((s) => s.id == d.sessionId))
          const DropdownMenuItem<int?>(value: null, child: Text('Current session')),
        for (final s in d.sessions) DropdownMenuItem<int?>(value: s.id, child: Text(s.name)),
      ],
      onChanged: (v) => setState(() => _sessionId = v),
    ),
  );

  List<Widget> _details(StudentProfile p, DateTime? started) {
    return [
      if (p.private == null)
        FactsCard('Personal', [('Phone', p.phone, 'student_phone'), ('Email', p.email, 'student_email')]),
      FactsCard('Studies', [
        ('Program', p.program.name, 'student_program'),
        ('Section', p.section?.name, 'student_section'),
        ('Batch', p.batchYear?.toString(), 'student_batch'),
        if (started != null) ('Started', niceDate(started), 'student_started'),
        ('Status', studyText(p.status), 'student_study_status'),
      ]),
      if (p.changes.isNotEmpty) _StatusChanges(p.changes),
      if (p.breaks case final b? when b.list.isNotEmpty)
        listCard(context, Padding(padding: const EdgeInsets.all(16), child: BreaksBox(b))),
      ...detailCards(p.private ?? const []),
      if (_admin && p.photoId != null) // take away an unsuitable photo
        Align(
          alignment: Alignment.centerLeft,
          child: RemovePhotoButton(
            userId: p.id,
            name: p.fullName,
            onRemoved: () => ref.invalidate(studentDetailProvider),
          ),
        ),
    ];
  }
}

/// Dropped out, passed out, came back: the newest first. Only for the admin.
class _StatusChanges extends StatelessWidget {
  const _StatusChanges(this.list);
  final List<StatusChange> list;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final quiet = theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant);
    return listCard(
      context,
      Padding(
        key: const Key('status_changes'),
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text('Changes of the status', style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
            for (final (i, c) in list.indexed) ...[
              if (i > 0) const Divider(height: 1),
              const SizedBox(height: 10),
              Text(
                '${c.status == 'studying' ? 'Came back' : studyText(c.status)}, ${niceDate(c.on)}',
                style: const TextStyle(fontWeight: FontWeight.w600),
              ),
              if (c.reason != null) Text(c.reason!),
              Text([?c.session, 'by ${c.by}'].join(', '), style: quiet),
              const SizedBox(height: 10),
            ],
          ],
        ),
      ),
    );
  }
}

class _Head extends StatelessWidget {
  const _Head(this.p);
  final StudentProfile p;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Row(
      children: [
        PersonAvatar(userId: p.id, name: p.fullName, photoId: p.photoId, radius: 32),
        const SizedBox(width: 16),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Text(p.fullName, style: theme.textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w700)),
              const SizedBox(height: 2),
              Text(
                '${p.studentNo} · ${p.placement}',
                key: const Key('student_no'),
                style: TextStyle(color: theme.colorScheme.onSurfaceVariant),
              ),
              if (p.status != 'studying')
                Tag(
                  [studyText(p.status), if (p.statusOn != null) niceDate(p.statusOn!)].join(', '),
                  key: const Key('student_status'),
                  color: switch (p.status) {
                    'dropped_out' => theme.colorScheme.error,
                    'on_break' => const Color(0xFFC77700),
                    _ => Colors.green.shade700,
                  },
                ),
              if (p.noLogin && p.status != 'dropped_out')
                const Tag('No login yet', color: Color(0xFFC77700))
              else if (!p.isActive && p.status != 'dropped_out')
                Tag('Login is off', color: theme.colorScheme.error),
            ],
          ),
        ),
      ],
    );
  }
}

/// Admin: GPA, credits, attendance. Teacher: attendance and the work that was not handed in.
class _Numbers extends StatelessWidget {
  const _Numbers(this.d, {this.history, required this.admin});
  final StudentDetail d;
  final AcademicHistory? history;
  final bool admin;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final h = history;
    final percent = Presence(d.classes).percent;
    final total = h?.totalCredits;
    final figures = [
      if (admin) ...[
        ('GPA', h?.gpa?.toStringAsFixed(2), 'student_gpa'),
        (
          'Credits',
          h == null ? null : '${num2(h.credits)}${total == null ? '' : ' of ${num2(total)}'}',
          'student_credits',
        ),
      ],
      (
        d.classes.any((c) => c.ended) ? 'Attendance' : 'Attendance now',
        percent == null ? null : '$percent%',
        'student_present',
      ),
      ('Not handed in', d.classes.isEmpty ? null : '${d.notHandedIn}', 'student_missing'),
    ];
    return DecoratedBox(
      decoration: BoxDecoration(
        border: Border.all(color: theme.colorScheme.outlineVariant),
        borderRadius: BorderRadius.circular(16),
      ),
      child: Column(
        children: [
          for (var row = 0; row < figures.length; row += 2) ...[
            if (row > 0) const Divider(height: 1),
            _pair(theme, figures.sublist(row, row + 2)),
          ],
        ],
      ),
    );
  }

  /// Two numbers side by side.
  Widget _pair(ThemeData theme, List<(String, String?, String)> two) {
    return IntrinsicHeight(
      child: Row(
        children: [
          for (final (i, (name, value, key)) in two.indexed) ...[
            if (i > 0) const VerticalDivider(width: 1),
            Expanded(
              child: Padding(
                padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 12),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(
                      name,
                      maxLines: 1,
                      overflow: TextOverflow.ellipsis,
                      style: theme.textTheme.bodySmall?.copyWith(color: theme.colorScheme.onSurfaceVariant),
                    ),
                    const SizedBox(height: 2),
                    FittedBox(
                      fit: BoxFit.scaleDown,
                      alignment: Alignment.centerLeft,
                      child: Text(
                        value ?? '–',
                        key: Key(key),
                        style: theme.textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w700),
                      ),
                    ),
                  ],
                ),
              ),
            ),
          ],
        ],
      ),
    );
  }
}
