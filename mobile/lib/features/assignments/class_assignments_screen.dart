import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/admin_models.dart';
import '../../data/assignment_models.dart';
import '../../data/models.dart';
import '../admin/admin_common.dart';
import '../attendance/attendance_providers.dart';
import '../attendance/classes_screen.dart' show SessionPicker;
import '../auth/auth_controller.dart';
import 'assignment_providers.dart';
import 'assignment_widgets.dart';

Role roleOf(WidgetRef ref) {
  final auth = ref.watch(authControllerProvider);
  return auth is LoggedIn ? auth.user.role : Role.student;
}

/// Classes of the user (teacher: assigned, student: enrolled, admin: all) in one session.
final assignmentClassesProvider = FutureProvider.autoDispose.family<List<Offering>, int?>(
  (ref, sessionId) => ref.read(attendanceRepositoryProvider).classes(sessionId: sessionId),
);

/// The Assignments tile: pick a class.
class AssignmentsHomeScreen extends ConsumerStatefulWidget {
  const AssignmentsHomeScreen({super.key});

  @override
  ConsumerState<AssignmentsHomeScreen> createState() => _AssignmentsHomeScreenState();
}

class _AssignmentsHomeScreenState extends ConsumerState<AssignmentsHomeScreen> {
  int? _sessionId; // null = current
  String _search = '';

  @override
  Widget build(BuildContext context) {
    final role = roleOf(ref);
    final classes = ref.watch(assignmentClassesProvider(_sessionId));
    return Scaffold(
      appBar: AppBar(title: const Text('Assignments')),
      body: RefreshIndicator(
        onRefresh: () => ref.refresh(assignmentClassesProvider(_sessionId).future),
        child: ListView(
          key: const Key('as_class_list'),
          padding: const EdgeInsets.all(16),
          children: [
            SessionPicker(value: _sessionId, onChanged: (v) => setState(() => _sessionId = v)),
            if (role == Role.admin) ...[
              const SizedBox(height: 12),
              TextField(
                key: const Key('as_class_search'),
                decoration: const InputDecoration(labelText: 'Search class', prefixIcon: Icon(Icons.search)),
                onChanged: (v) => setState(() => _search = v.trim().toLowerCase()),
              ),
            ],
            const SizedBox(height: 12),
            AsyncView(
              value: classes,
              onRetry: () => ref.invalidate(assignmentClassesProvider(_sessionId)),
              data: (list) {
                final shown = list
                    .where((o) => _search.isEmpty || '${o.title} ${o.subject.name}'.toLowerCase().contains(_search))
                    .toList();
                if (shown.isEmpty) {
                  return EmptyNote(list.isEmpty ? 'No classes in this session.' : 'No class matches "$_search".');
                }
                return Column(
                  children: [
                    for (final o in shown)
                      listCard(
                        context,
                        ListTile(
                          key: Key('as_class_${o.id}'),
                          leading: CircleAvatar(child: Text(o.section.name)),
                          title: Text(o.subject.name),
                          subtitle: Text(o.title),
                          trailing: const Icon(Icons.chevron_right),
                          onTap: () => context.push('/assignments/class/${o.id}'),
                        ),
                      ),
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

/// One class: weeks 1..8, each with its assignment and DQ.
class ClassAssignmentsScreen extends ConsumerWidget {
  const ClassAssignmentsScreen({super.key, required this.offeringId});
  final int offeringId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final role = roleOf(ref);
    final staff = role != Role.student;
    final info = ref.watch(classInfoProvider(offeringId));
    final items = ref.watch(classAssignmentsProvider(offeringId));
    final rules = ref.watch(assignmentRulesProvider).value ?? const AssignmentRules();
    final offering = info.value;
    final canAdd = staff && offering != null && (role == Role.admin || offering.sessionStatus == SessionStatus.current);
    return Scaffold(
      appBar: AppBar(
        title: Text(offering?.title ?? 'Assignments'),
        actions: [
          if (staff)
            IconButton(
              key: const Key('work_changes'),
              tooltip: 'Change history',
              icon: const Icon(Icons.history_rounded),
              onPressed: () => context.push('/attendance/class/$offeringId/changes'),
            ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: () => ref.refresh(classAssignmentsProvider(offeringId).future),
        child: AsyncView(
          value: items,
          onRetry: () => ref.invalidate(classAssignmentsProvider(offeringId)),
          data: (list) {
            final weeks = offering?.weeks ?? 8;
            final last = list.fold<int>(weeks, (m, a) => a.weekNo > m ? a.weekNo : m);
            return ListView(
              key: const Key('week_list'),
              padding: const EdgeInsets.all(16),
              children: [
                if (offering != null) Text(offering.subject.name, style: Theme.of(context).textTheme.titleLarge),
                if (!staff) const SizedBox(height: 12), // staff have the week plan line here instead
                if (staff)
                  Padding(
                    padding: const EdgeInsets.only(top: 4, bottom: 8),
                    child: Text('Each week: ${rules.weekPlan}.', key: const Key('week_plan')),
                  ),
                for (var w = 1; w <= last; w++)
                  WeekCard(
                    week: w,
                    items: list.where((a) => a.weekNo == w).toList(),
                    staff: staff,
                    rules: rules,
                    onAdd: canAdd ? () => context.push('/assignments/class/$offeringId/new?week=$w') : null,
                  ),
              ],
            );
          },
        ),
      ),
    );
  }
}

/// One week with its assignment and DQs; a week without work says so.
class WeekCard extends StatelessWidget {
  const WeekCard({
    super.key,
    required this.week,
    required this.items,
    this.staff = false,
    this.rules = const AssignmentRules(),
    this.onAdd,
    this.tile,
  });
  final int week;
  final List<Assignment> items;
  final bool staff;
  final AssignmentRules rules;
  final VoidCallback? onAdd;
  final Widget Function(Assignment a)? tile; // how one item looks; null = as in the Assignments list

  @override
  Widget build(BuildContext context) {
    final assignments = items.where((a) => !a.isDq).length;
    final dqs = items.where((a) => a.isDq).length;
    final short = assignments < rules.assignmentsPerWeek || dqs < rules.dqMin;
    return listCard(
      context,
      Padding(
        key: Key('week_$week'),
        padding: const EdgeInsets.fromLTRB(16, 8, 8, 8),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(child: Text('Week $week', style: Theme.of(context).textTheme.titleMedium)),
                if (staff)
                  Text(
                    '$assignments assignment · $dqs DQ',
                    key: Key('week_count_$week'),
                    style: TextStyle(color: short ? Colors.orange.shade800 : Colors.green.shade700),
                  ),
                if (onAdd != null)
                  IconButton(
                    key: Key('add_week_$week'),
                    tooltip: 'Add to week $week',
                    icon: const Icon(Icons.add),
                    onPressed: onAdd,
                  ),
              ],
            ),
            if (items.isEmpty)
              Padding(
                padding: const EdgeInsets.only(bottom: 8),
                child: Text(
                  staff ? 'Nothing yet' : 'Not added yet',
                  style: TextStyle(color: Theme.of(context).colorScheme.outline),
                ),
              ),
            for (final a in items) tile?.call(a) ?? _ItemTile(a, staff: staff),
          ],
        ),
      ),
    );
  }
}

class _ItemTile extends StatelessWidget {
  const _ItemTile(this.a, {required this.staff});
  final Assignment a;
  final bool staff;

  @override
  Widget build(BuildContext context) {
    final c = a.counts;
    final mine = a.mine;
    final Widget chip = staff
        ? (a.published
              ? StatusChip('${c?.submitted ?? 0}/${c?.students ?? 0} in', Colors.blue.shade700)
              : StatusChip('Draft', Colors.grey.shade700))
        : StatusChip.of(mine ?? const Result(status: WorkStatus.missing));
    final lines = [
      ...dateLines(a).take(1),
      if (staff && c != null && c.toMark > 0) '${c.toMark} to mark',
      if (!staff && mine != null && mine.isMarked) 'Marks: ${resultText(mine, a.maxMarks)}',
    ];
    return ListTile(
      key: Key('as_${a.id}'),
      contentPadding: const EdgeInsets.only(right: 8),
      leading: Icon(a.isDq ? Icons.forum_outlined : Icons.assignment_outlined),
      title: Text('${a.kind.label}: ${a.title}', maxLines: 2, overflow: TextOverflow.ellipsis),
      subtitle: Text(lines.join('\n')),
      trailing: chip,
      onTap: () => context.push('/assignments/${a.id}'),
    );
  }
}
