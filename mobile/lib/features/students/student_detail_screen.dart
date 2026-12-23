import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/assignment_models.dart';
import '../../data/attendance_models.dart';
import '../../data/grade_models.dart' show num2;
import '../../data/student_models.dart';
import '../../data/student_repository.dart';
import '../admin/admin_common.dart';
import '../../data/models.dart';
import '../assignments/assignment_widgets.dart' show StatusChip;
import '../assignments/class_assignments_screen.dart' show roleOf;
import '../auth/auth_controller.dart';
import '../grades/history_screen.dart' show HistoryTile;
import '../profile/person_avatar.dart';

final studentRepositoryProvider = Provider((ref) => StudentRepository(ref.watch(apiClientProvider)));

final studentDetailProvider = FutureProvider.autoDispose.family<StudentDetail, ({int studentId, int? sessionId})>(
  (ref, k) => ref.watch(studentRepositoryProvider).detail(k.studentId, sessionId: k.sessionId),
);

/// Opens a student's details page (teachers and admin).
void openStudent(BuildContext context, int studentId) => context.push('/students/$studentId');

/// Teachers and admin: one student's profile and, per class, attendance, assignments/DQ and marks.
/// A teacher sees only their own classes; the server sends nothing else.
class StudentDetailScreen extends ConsumerStatefulWidget {
  const StudentDetailScreen({super.key, required this.studentId});
  final int studentId;

  @override
  ConsumerState<StudentDetailScreen> createState() => _StudentDetailScreenState();
}

class _StudentDetailScreenState extends ConsumerState<StudentDetailScreen> {
  int? _sessionId; // null = current

  @override
  Widget build(BuildContext context) {
    final key = (studentId: widget.studentId, sessionId: _sessionId);
    final value = ref.watch(studentDetailProvider(key));
    return Scaffold(
      appBar: AppBar(
        title: Text(value.value?.student.fullName ?? 'Student'),
        actions: [
          if (roleOf(ref) == Role.admin)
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
        onRefresh: () => ref.refresh(studentDetailProvider(key).future),
        child: AsyncView(
          value: value,
          onRetry: () => ref.invalidate(studentDetailProvider(key)),
          data: (d) => ListView(
            key: const Key('student_detail'),
            padding: const EdgeInsets.all(16),
            children: [
              _ProfileCard(
                d.student,
                // admin only: take away an unsuitable photo
                removePhoto: roleOf(ref) == Role.admin && d.student.photoId != null
                    ? RemovePhotoButton(
                        userId: d.student.id,
                        name: d.student.fullName,
                        onRemoved: () => ref.invalidate(studentDetailProvider),
                      )
                    : null,
              ),
              const SizedBox(height: 12),
              if (roleOf(ref) == Role.admin)
                HistoryTile(onTap: () => context.push('/admin/students/${widget.studentId}/history')),
              if (d.sessions.isNotEmpty)
                DropdownButtonFormField<int?>(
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
              const SizedBox(height: 12),
              if (d.classes.isEmpty) const EmptyNote('No classes of this student in this session.'),
              for (final c in d.classes) _ClassCard(c, studentId: d.student.id),
            ],
          ),
        ),
      ),
    );
  }
}

class _ProfileCard extends StatelessWidget {
  const _ProfileCard(this.p, {this.removePhoto});
  final StudentProfile p;
  final Widget? removePhoto;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    Widget line(IconData icon, String label, String? value, String key) => value == null || value.isEmpty
        ? const SizedBox.shrink()
        : ListTile(
            key: Key(key),
            dense: true,
            contentPadding: EdgeInsets.zero,
            leading: Icon(icon, size: 20),
            title: Text(value),
            subtitle: Text(label),
          );
    final x = p.private;
    return listCard(
      context,
      Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                PersonAvatar(userId: p.id, name: p.fullName, photoId: p.photoId, radius: 28),
                const SizedBox(width: 16),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(p.fullName, style: text.titleLarge),
                      Text('${p.studentNo} · ${p.placement}', key: const Key('student_no')),
                      if (!p.isActive) const Tag('Deactivated'),
                    ],
                  ),
                ),
              ],
            ),
            ?removePhoto,
            const SizedBox(height: 8),
            line(Icons.email_outlined, 'Email', p.email, 'student_email'),
            line(Icons.phone_outlined, 'Phone', p.phone, 'student_phone'),
            if (p.batchYear != null) line(Icons.school_outlined, 'Batch', '${p.batchYear}', 'student_batch'),
            if (x != null) ...[
              const Divider(),
              Text('Private (admin only)', style: text.labelLarge),
              line(
                Icons.cake_outlined,
                'Date of birth',
                x.dateOfBirth == null ? null : niceDate(x.dateOfBirth!),
                'student_dob',
              ),
              line(Icons.family_restroom, 'Guardian', x.guardianName, 'student_guardian'),
              line(Icons.phone_in_talk_outlined, 'Guardian phone', x.guardianPhone, 'student_guardian_phone'),
              line(Icons.home_outlined, 'Address', x.address, 'student_address'),
            ],
          ],
        ),
      ),
    );
  }
}

class _ClassCard extends StatelessWidget {
  const _ClassCard(this.c, {required this.studentId});
  final StudentClass c;
  final int studentId;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    final s = c.score;
    final o = c.offering;
    return listCard(
      context,
      Padding(
        key: Key('student_class_${o.id}'),
        padding: const EdgeInsets.fromLTRB(16, 12, 16, 12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(child: Text(o.subject.name, style: text.titleMedium)),
                if (!c.enrolled) const Tag('Left class'),
              ],
            ),
            Text(o.title, style: text.bodySmall),
            const Divider(height: 20),
            // ---- attendance ----
            InkWell(
              key: Key('student_attendance_${o.id}'),
              onTap: () => context.push('/attendance/class/${o.id}/summary'),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      const Expanded(
                        child: Text('Attendance', style: TextStyle(fontWeight: FontWeight.w600)),
                      ),
                      Text('${number(s.percent)}%', style: text.titleMedium),
                    ],
                  ),
                  const SizedBox(height: 4),
                  LinearProgressIndicator(
                    value: (s.percent / 100).clamp(0, 1).toDouble(),
                    minHeight: 6,
                    borderRadius: BorderRadius.circular(3),
                  ),
                  const SizedBox(height: 4),
                  Text(
                    '${number(s.points)} of ${s.classDays} class days · P ${s.present} · LP ${s.late} · A ${s.absent}'
                    '${s.marks == null ? '' : ' · ${number(s.marks!)} marks'}',
                    key: Key('student_att_text_${o.id}'),
                  ),
                  if (c.days.isNotEmpty)
                    Padding(
                      padding: const EdgeInsets.only(top: 6),
                      child: Wrap(
                        spacing: 4,
                        runSpacing: 4,
                        children: [
                          for (final (date, mark) in c.days)
                            Tooltip(
                              message: niceDate(date),
                              child: Container(
                                padding: const EdgeInsets.symmetric(horizontal: 6, vertical: 2),
                                decoration: BoxDecoration(
                                  color: mark.color.withValues(alpha: 0.15),
                                  borderRadius: BorderRadius.circular(6),
                                ),
                                child: Text(
                                  '${date.day}/${date.month} ${mark.code}',
                                  style: TextStyle(fontSize: 11, color: mark.color, fontWeight: FontWeight.w700),
                                ),
                              ),
                            ),
                        ],
                      ),
                    ),
                ],
              ),
            ),
            const Divider(height: 20),
            // ---- assignments and DQ ----
            const Text('Assignments and DQ', style: TextStyle(fontWeight: FontWeight.w600)),
            if (c.work.isEmpty) const Text('Nothing given yet.'),
            for (final w in c.work)
              ListTile(
                key: Key('student_work_${w.assignmentId}'),
                dense: true,
                contentPadding: EdgeInsets.zero,
                leading: Icon(w.kind == Kind.discussion ? Icons.forum_outlined : Icons.assignment_outlined, size: 20),
                title: Text('Week ${w.weekNo} · ${w.title}', maxLines: 1, overflow: TextOverflow.ellipsis),
                subtitle: Text(
                  [
                    'Marks ${w.result.finalMarks == null ? '–' : marksText(w.result.finalMarks!)} / ${marksText(w.maxMarks)}',
                    if (w.result.lateDays > 0) '${w.result.lateDays} day${w.result.lateDays == 1 ? '' : 's'} late',
                    if (w.result.penaltyPercent > 0) '−${marksText(w.result.penaltyPercent)}%',
                    if (w.result.outsideApp) 'outside the app',
                  ].join(' · '),
                ),
                trailing: StatusChip.of(w.result.status),
                onTap: w.submissionId != null && !w.result.outsideApp
                    ? () => context.push('/submissions/${w.submissionId}')
                    : () => context.push('/assignments/${w.assignmentId}'),
              ),
            const Divider(height: 20),
            // ---- marks ----
            InkWell(
              key: Key('student_grade_${o.id}'),
              onTap: () => context.push('/grades/class/${o.id}/student/$studentId'),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      const Expanded(
                        child: Text('Marks', style: TextStyle(fontWeight: FontWeight.w600)),
                      ),
                      Flexible(
                        flex: 3,
                        child: Text(
                          c.grade == null
                              ? 'So far ${c.soFar?.text ?? '–'}'
                              : '${num2(c.grade!.total)} / ${num2(c.grade!.maxTotal)} · ${c.grade!.letter ?? '–'}',
                          key: Key('student_total_${o.id}'),
                          textAlign: TextAlign.end,
                        ),
                      ),
                    ],
                  ),
                  for (final p in c.parts)
                    Text(
                      '${p.name}: ${p.earned == null ? '–' : num2(p.earned!)} / ${num2(p.maxMarks)}',
                      style: text.bodySmall,
                    ),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}
