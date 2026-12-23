import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/admin_models.dart';
import '../../data/assignment_models.dart';
import '../../data/grade_models.dart' show num2;
import '../../data/models.dart';
import '../admin/admin_common.dart';
import '../assignments/assignment_providers.dart';
import '../assignments/assignment_widgets.dart' show StatusChip;
import '../assignments/class_assignments_screen.dart' show WeekCard, assignmentClassesProvider, roleOf;
import '../attendance/attendance_providers.dart';
import '../attendance/classes_screen.dart' show SessionPicker;
import 'resources_screens.dart' show classResourcesProvider;

/// The Course tile for teachers and students: my subjects in this session (or earlier ones).
class CourseHomeScreen extends ConsumerStatefulWidget {
  const CourseHomeScreen({super.key});
  @override
  ConsumerState<CourseHomeScreen> createState() => _CourseHomeScreenState();
}

class _CourseHomeScreenState extends ConsumerState<CourseHomeScreen> {
  int? _sessionId;

  @override
  Widget build(BuildContext context) {
    final student = roleOf(ref) == Role.student;
    final classes = ref.watch(assignmentClassesProvider(_sessionId));
    return Scaffold(
      appBar: AppBar(title: const Text('Course')),
      body: ListView(
        key: const Key('course_list'),
        padding: const EdgeInsets.all(16),
        children: [
          SessionPicker(value: _sessionId, onChanged: (v) => setState(() => _sessionId = v)),
          const SizedBox(height: 12),
          AsyncView(
            value: classes,
            onRetry: () => ref.invalidate(assignmentClassesProvider(_sessionId)),
            data: (list) => Column(
              children: [
                if (list.isEmpty) const EmptyNote('No subjects in this session.'),
                for (final o in list)
                  listCard(
                    context,
                    ListTile(
                      key: Key('course_${o.id}'),
                      leading: CircleAvatar(child: Text(o.section.name)),
                      title: Text(o.subject.name),
                      subtitle: Text(
                        [
                          o.title,
                          if (o.teachers.isNotEmpty && student) o.teachers.map((t) => t.fullName).join(', '),
                        ].join('\n'),
                      ),
                      isThreeLine: student && o.teachers.isNotEmpty,
                      trailing: const Icon(Icons.chevron_right),
                      onTap: () => student ? context.push('/course/my/${o.id}') : _teacherShortcuts(context, o),
                    ),
                  ),
              ],
            ),
          ),
        ],
      ),
    );
  }

  void _teacherShortcuts(BuildContext context, Offering o) => showModalBottomSheet<void>(
    context: context,
    builder: (sheet) => SafeArea(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          ListTile(
            title: Text(o.subject.name, style: Theme.of(context).textTheme.titleMedium),
            subtitle: Text(o.title),
          ),
          for (final (key, icon, label, path) in [
            ('go_attendance', Icons.how_to_reg, 'Attendance', '/attendance/class/${o.id}'),
            ('go_assignments', Icons.menu_book, 'Assignments and DQ', '/assignments/class/${o.id}'),
            ('go_resources', Icons.folder_outlined, 'Resources', '/resources/class/${o.id}'),
            ('go_grade', Icons.workspace_premium, 'Grade', '/grades/class/${o.id}'),
          ])
            ListTile(
              key: Key(key),
              leading: Icon(icon),
              title: Text(label),
              onTap: () {
                Navigator.pop(sheet);
                context.push(
                  o.sessionStatus == SessionStatus.completed && key == 'go_attendance' ? '$path/history' : path,
                );
              },
            ),
        ],
      ),
    ),
  );
}

/// Student: one subject: attendance %, then every week with each assignment's and DQ's mark.
class MyCourseScreen extends ConsumerWidget {
  const MyCourseScreen({super.key, required this.offeringId});
  final int offeringId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final info = ref.watch(classInfoProvider(offeringId)).value;
    final attendance = ref.watch(myClassProvider(offeringId)).value;
    final items = ref.watch(classAssignmentsProvider(offeringId));
    final resources = ref.watch(classResourcesProvider(offeringId)).value;
    return Scaffold(
      appBar: AppBar(title: Text(info?.subject.name ?? 'Course')),
      body: RefreshIndicator(
        onRefresh: () {
          ref.invalidate(classResourcesProvider(offeringId));
          return ref.refresh(classAssignmentsProvider(offeringId).future);
        },
        child: ListView(
          key: const Key('my_course'),
          padding: const EdgeInsets.all(16),
          children: [
            if (info != null) ...[
              Text(info.subject.name, style: Theme.of(context).textTheme.titleLarge),
              Text(info.title),
              if (info.teachers.isNotEmpty) Text('Teacher: ${info.teachers.map((t) => t.fullName).join(', ')}'),
              const SizedBox(height: 12),
            ],
            listCard(
              context,
              ListTile(
                key: const Key('course_attendance'),
                leading: const Icon(Icons.how_to_reg),
                title: const Text('Attendance'),
                subtitle: Text(
                  attendance == null
                      ? '…'
                      : '${num2(attendance.score.percent)}% · ${attendance.score.days} days · '
                            'P ${attendance.score.present} · LP ${attendance.score.late} · A ${attendance.score.absent}',
                ),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => context.push('/attendance/my/$offeringId'),
              ),
            ),
            listCard(
              context,
              ListTile(
                key: const Key('course_resources'),
                leading: const Icon(Icons.folder_outlined),
                title: const Text('Resources'),
                subtitle: Text(resources?.summary ?? 'Documents and links'),
                trailing: const Icon(Icons.chevron_right),
                onTap: () => context.push('/resources/class/$offeringId'),
              ),
            ),
            Row(
              children: [
                Expanded(child: Text('Assignments and DQ', style: Theme.of(context).textTheme.titleMedium)),
                TextButton.icon(
                  key: const Key('course_grade'),
                  icon: const Icon(Icons.workspace_premium),
                  label: const Text('My grade'),
                  onPressed: () => context.push('/grades/my/$offeringId'),
                ),
              ],
            ),
            AsyncView(
              value: items,
              onRetry: () => ref.invalidate(classAssignmentsProvider(offeringId)),
              data: (list) {
                final last = list.fold<int>(info?.weeks ?? 8, (m, a) => a.weekNo > m ? a.weekNo : m);
                return Column(
                  children: [
                    for (var w = 1; w <= last; w++)
                      WeekCard(week: w, items: list.where((a) => a.weekNo == w).toList(), tile: _WorkTile.new),
                  ],
                );
              },
            ),
          ],
        ),
      ),
    );
  }
}

class _WorkTile extends StatelessWidget {
  const _WorkTile(this.a);
  final Assignment a;

  @override
  Widget build(BuildContext context) {
    final r = a.mine ?? const Result(status: WorkStatus.missing);
    final marks = r.finalMarks == null ? '–' : marksText(r.finalMarks!);
    return ListTile(
      key: Key('course_item_${a.id}'),
      contentPadding: const EdgeInsets.only(right: 8),
      leading: Icon(a.isDq ? Icons.forum_outlined : Icons.assignment_outlined),
      title: Text('${a.kind.label}: ${a.title}', maxLines: 2, overflow: TextOverflow.ellipsis),
      subtitle: Text(
        [
          'Marks $marks / ${marksText(a.maxMarks)}',
          if (r.penaltyPercent > 0) '−${marksText(r.penaltyPercent)}% late',
          if (r.outsideApp) 'marked outside the app',
        ].join(' · '),
      ),
      trailing: StatusChip.of(r.status),
      onTap: () => context.push('/assignments/${a.id}'),
    );
  }
}
