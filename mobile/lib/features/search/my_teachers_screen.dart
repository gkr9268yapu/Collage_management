import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/search_models.dart';
import '../admin/admin_common.dart' show AsyncView;
import '../profile/profile_screen.dart' show openLinkProvider;
import '../profile/person_avatar.dart';
import 'search_screen.dart' show searchRepositoryProvider;

final myTeachersProvider = FutureProvider.autoDispose<List<MyTeacher>>(
  (ref) => ref.read(searchRepositoryProvider).myTeachers(),
);

/// Student → Teachers tile: the teachers of my subjects this session (name, subject, designation, email;
/// never a phone number). Tap a teacher: that subject's announcement chat. The ✉ button opens the mail app.
class MyTeachersScreen extends ConsumerWidget {
  const MyTeachersScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final value = ref.watch(myTeachersProvider);
    return Scaffold(
      appBar: AppBar(title: const Text('My teachers')),
      body: AsyncView<List<MyTeacher>>(
        value: value,
        onRetry: () => ref.invalidate(myTeachersProvider),
        data: (teachers) {
          if (teachers.isEmpty) {
            return const Center(
              key: Key('no_teachers'),
              child: Padding(
                padding: EdgeInsets.all(32),
                child: Text('No teachers yet: you are not in any class this session.', textAlign: TextAlign.center),
              ),
            );
          }
          return RefreshIndicator(
            onRefresh: () => ref.refresh(myTeachersProvider.future),
            child: ListView.separated(
              key: const Key('teacher_list'),
              itemCount: teachers.length,
              separatorBuilder: (_, _) => const Divider(height: 1),
              itemBuilder: (context, i) {
                final t = teachers[i];
                final section = t.sectionName == null ? '' : ' · ${t.sectionName}';
                return ListTile(
                  key: Key('teacher_${t.teacherId}_${t.offeringId}'),
                  leading: PersonAvatar(userId: t.teacherId, name: t.fullName, photoId: t.photoId),
                  title: Text(t.fullName, style: const TextStyle(fontWeight: FontWeight.w600)),
                  subtitle: Text(
                    [
                      '${t.subjectCode}$section · ${t.subjectName}',
                      if (t.designation != null && t.designation!.isNotEmpty) t.designation!,
                      if (t.email != null && t.email!.isNotEmpty) t.email!,
                    ].join('\n'),
                  ),
                  isThreeLine: true,
                  trailing: t.email == null || t.email!.isEmpty
                      ? const Icon(Icons.chat_bubble_outline)
                      : IconButton(
                          key: Key('email_${t.teacherId}_${t.offeringId}'),
                          tooltip: 'Email ${t.fullName}',
                          icon: const Icon(Icons.email_outlined),
                          onPressed: () async {
                            final ok = await ref.read(openLinkProvider)(Uri(scheme: 'mailto', path: t.email));
                            if (!ok && context.mounted) {
                              ScaffoldMessenger.of(context)
                                  .showSnackBar(SnackBar(content: Text('No mail app found. The email is ${t.email}')));
                            }
                          },
                        ),
                  onTap: () => context.push('/announcements/chat/${t.offeringId}'),
                );
              },
            ),
          );
        },
      ),
    );
  }
}
