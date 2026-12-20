import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/admin_models.dart';
import '../../data/models.dart';
import '../admin/admin_common.dart';
import '../auth/auth_controller.dart';
import 'attendance_providers.dart';
import 'student_screens.dart';

/// The Attendances tile. Students see their own attendance; teachers and admin pick a class.
class AttendanceHomeScreen extends ConsumerWidget {
  const AttendanceHomeScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final auth = ref.watch(authControllerProvider);
    final role = auth is LoggedIn ? auth.user.role : Role.student;
    return role == Role.student ? const MyAttendanceScreen() : ClassesScreen(isAdmin: role == Role.admin);
  }
}

/// Dropdown of academic sessions; null = "Current session".
class SessionPicker extends ConsumerWidget {
  const SessionPicker({super.key, required this.value, required this.onChanged});

  final int? value;
  final ValueChanged<int?> onChanged;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final sessions = ref.watch(visibleSessionsProvider).value ?? const <AcademicSession>[];
    final known = sessions.any((s) => s.id == value);
    return DropdownButtonFormField<int?>(
      key: const Key('att_session'),
      initialValue: known ? value : null,
      isExpanded: true,
      decoration: const InputDecoration(labelText: 'Session', prefixIcon: Icon(Icons.date_range)),
      items: [
        const DropdownMenuItem<int?>(value: null, child: Text('Current session')),
        for (final s in sessions)
          DropdownMenuItem<int?>(
            value: s.id,
            child: Text('${s.name} (${s.status.label})', overflow: TextOverflow.ellipsis),
          ),
      ],
      onChanged: onChanged,
    );
  }
}

/// Teacher: the classes assigned to me. Admin: every class (with a search box).
class ClassesScreen extends ConsumerStatefulWidget {
  const ClassesScreen({super.key, required this.isAdmin});
  final bool isAdmin;

  @override
  ConsumerState<ClassesScreen> createState() => _ClassesScreenState();
}

class _ClassesScreenState extends ConsumerState<ClassesScreen> {
  int? _sessionId; // null = current
  String _search = '';

  void _open(Offering o) {
    // A finished session has no "today", so open its history (admin can open and fix a day there).
    final path = '/attendance/class/${o.id}';
    context.push(o.sessionStatus == SessionStatus.completed ? '$path/history' : path);
  }

  @override
  Widget build(BuildContext context) {
    final classes = ref.watch(myClassesProvider(_sessionId));
    return Scaffold(
      appBar: AppBar(
        title: const Text('Attendance'),
        actions: [
          if (widget.isAdmin)
            IconButton(
              key: const Key('att_settings'),
              tooltip: 'Attendance settings',
              icon: const Icon(Icons.tune),
              onPressed: () => context.push('/admin/attendance-settings'),
            ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: () => ref.refresh(myClassesProvider(_sessionId).future),
        child: ListView(
          key: const Key('class_list'),
          padding: const EdgeInsets.all(16),
          children: [
            SessionPicker(value: _sessionId, onChanged: (v) => setState(() => _sessionId = v)),
            if (widget.isAdmin) ...[
              const SizedBox(height: 12),
              TextField(
                key: const Key('class_search'),
                decoration: const InputDecoration(
                  labelText: 'Search class, subject or section',
                  prefixIcon: Icon(Icons.search),
                ),
                onChanged: (v) => setState(() => _search = v.trim().toLowerCase()),
              ),
            ],
            const SizedBox(height: 12),
            AsyncView(
              value: classes,
              onRetry: () => ref.invalidate(myClassesProvider(_sessionId)),
              data: (result) {
                final list = result;
                final shown = list
                    .where((o) => _search.isEmpty || '${o.title} ${o.subject.name}'.toLowerCase().contains(_search))
                    .toList();
                if (shown.isEmpty) {
                  return EmptyNote(
                    list.isEmpty
                        ? (widget.isAdmin
                              ? 'No classes in this session.'
                              : 'You have no classes in this session. The admin assigns them.')
                        : 'No class matches "$_search".',
                  );
                }
                return Column(
                  children: [for (final o in shown) _ClassTile(o, showTeachers: widget.isAdmin, onTap: () => _open(o))],
                );
              },
            ),
          ],
        ),
      ),
    );
  }
}

class _ClassTile extends StatelessWidget {
  const _ClassTile(this.o, {required this.showTeachers, required this.onTap});
  final Offering o;
  final bool showTeachers;
  final VoidCallback onTap;

  @override
  Widget build(BuildContext context) {
    final teachers = o.teachers.map((t) => t.fullName).join(', ');
    return listCard(
      context,
      ListTile(
        key: Key('class_${o.id}'),
        leading: CircleAvatar(child: Text(o.section.name)),
        title: Text(o.subject.name),
        subtitle: Text([o.title, if (showTeachers) teachers.isEmpty ? 'No teacher yet' : teachers].join('\n')),
        isThreeLine: showTeachers,
        trailing: const Icon(Icons.chevron_right),
        onTap: onTap,
      ),
    );
  }
}
