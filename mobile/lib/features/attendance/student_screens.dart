import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/attendance_models.dart';
import '../admin/admin_common.dart';
import 'attendance_providers.dart';
import 'classes_screen.dart';
import 'week_table.dart';

/// Student: my classes with my percentage and attendance marks.
class MyAttendanceScreen extends ConsumerStatefulWidget {
  const MyAttendanceScreen({super.key});

  @override
  ConsumerState<MyAttendanceScreen> createState() => _MyAttendanceScreenState();
}

class _MyAttendanceScreenState extends ConsumerState<MyAttendanceScreen> {
  int? _sessionId; // null = current

  @override
  Widget build(BuildContext context) {
    final mine = ref.watch(myAttendanceProvider(_sessionId));
    return Scaffold(
      appBar: AppBar(title: const Text('My attendance')),
      body: RefreshIndicator(
        onRefresh: () => ref.refresh(myAttendanceProvider(_sessionId).future),
        child: ListView(
          key: const Key('my_list'),
          padding: const EdgeInsets.all(16),
          children: [
            SessionPicker(value: _sessionId, onChanged: (v) => setState(() => _sessionId = v)),
            const SizedBox(height: 12),
            AsyncView(
              value: mine,
              onRetry: () => ref.invalidate(myAttendanceProvider(_sessionId)),
              data: (list) => list.isEmpty
                  ? const EmptyNote('You have no classes in this session yet.')
                  : Column(children: [for (final c in list) _MyClassCard(c)]),
            ),
          ],
        ),
      ),
    );
  }
}

class _MyClassCard extends StatelessWidget {
  const _MyClassCard(this.c);
  final MyClassAttendance c;

  @override
  Widget build(BuildContext context) {
    final s = c.score;
    return listCard(
      context,
      InkWell(
        key: Key('my_${c.offering.id}'),
        borderRadius: BorderRadius.circular(12),
        onTap: () => context.push('/attendance/my/${c.offering.id}'),
        child: Padding(
          padding: const EdgeInsets.all(16),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Row(
                children: [
                  Expanded(
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        Text(c.offering.subject.name, style: Theme.of(context).textTheme.titleMedium),
                        Text(c.offering.title, style: Theme.of(context).textTheme.bodySmall),
                      ],
                    ),
                  ),
                  Text('${number(s.percent)}%', style: Theme.of(context).textTheme.headlineSmall),
                ],
              ),
              const SizedBox(height: 8),
              LinearProgressIndicator(value: s.percent / 100, minHeight: 6, borderRadius: BorderRadius.circular(3)),
              const SizedBox(height: 8),
              Text(
                s.days == 0
                    ? 'No attendance taken yet · ${s.classDays} class days in this session'
                    : '${number(s.points)} of ${s.classDays} class days · P ${s.present} · LP ${s.late} · A ${s.absent}',
                key: Key('my_count_${c.offering.id}'),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// Student: my day-by-day attendance in one class.
class MyClassScreen extends ConsumerWidget {
  const MyClassScreen({super.key, required this.offeringId});
  final int offeringId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final detail = ref.watch(myClassProvider(offeringId));
    return Scaffold(
      appBar: AppBar(title: Text(detail.value?.offering.subject.name ?? 'My attendance')),
      body: AsyncView(
        value: detail,
        onRetry: () => ref.invalidate(myClassProvider(offeringId)),
        data: (d) {
          final s = d.score;
          return ListView(
            key: const Key('my_days'),
            children: [
              Card(
                margin: const EdgeInsets.all(16),
                child: Padding(
                  padding: const EdgeInsets.all(16),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(d.offering.title, style: Theme.of(context).textTheme.bodySmall),
                      const SizedBox(height: 8),
                      Row(
                        children: [
                          Text(
                            '${number(s.percent)}%',
                            key: const Key('my_percent'),
                            style: Theme.of(context).textTheme.displaySmall,
                          ),
                          const SizedBox(width: 8),
                          const Text('attendance'),
                        ],
                      ),
                      const SizedBox(height: 8),
                      LinearProgressIndicator(
                        key: const Key('my_bar'),
                        value: (s.percent / 100).clamp(0, 1).toDouble(),
                        minHeight: 8,
                        borderRadius: BorderRadius.circular(4),
                      ),
                      const SizedBox(height: 8),
                      Text(
                        'Present ${number(s.points)} of ${s.classDays} class days',
                        key: const Key('my_out_of'),
                        style: Theme.of(context).textTheme.titleSmall,
                      ),
                      Text(
                        '${d.calendar.heldSoFar} class days held so far · P ${s.present} · LP ${s.late} · A ${s.absent}',
                        key: const Key('my_held'),
                      ),
                      if (s.lateAsAbsent > 0)
                        Text(
                          '${s.lateAsAbsent} absent counted from late days in a row',
                          key: const Key('my_late_note'),
                          style: TextStyle(color: Theme.of(context).colorScheme.error),
                        ),
                      const SizedBox(height: 8),
                      Text(d.rule.explainDays, style: Theme.of(context).textTheme.bodySmall),
                    ],
                  ),
                ),
              ),
              WeekTable(d.calendar),
            ],
          );
        },
      ),
    );
  }
}
