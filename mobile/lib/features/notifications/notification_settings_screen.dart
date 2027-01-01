import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/models.dart';
import '../../data/notification_models.dart';
import '../admin/admin_common.dart' show AsyncView, showError;
import '../auth/auth_controller.dart';
import 'notification_providers.dart';

/// ☰ → Notification settings: which phone pop-ups I get. Saved on the server, so it is the same on
/// all my phones. The bell list still shows everything.
class NotificationSettingsScreen extends ConsumerStatefulWidget {
  const NotificationSettingsScreen({super.key});

  @override
  ConsumerState<NotificationSettingsScreen> createState() => _NotificationSettingsScreenState();
}

class _NotificationSettingsScreenState extends ConsumerState<NotificationSettingsScreen> {
  NotificationSwitches? _saved; // the latest answer from the server
  String? _saving;

  Future<void> _set(String kind, bool on) async {
    setState(() => _saving = kind);
    try {
      final now = await ref.read(notificationRepositoryProvider).setSwitch(kind, on);
      if (mounted) setState(() => _saved = now);
    } catch (e) {
      if (mounted) await showError(context, e);
    } finally {
      if (mounted) setState(() => _saving = null);
    }
  }

  @override
  Widget build(BuildContext context) {
    final auth = ref.watch(authControllerProvider);
    final role = auth is LoggedIn ? auth.user.role : Role.student;
    final value = ref.watch(notificationSwitchesProvider);
    return Scaffold(
      appBar: AppBar(title: const Text('Notification settings')),
      body: AsyncView<NotificationSwitches>(
        value: value,
        onRetry: () => ref.invalidate(notificationSwitchesProvider),
        data: (loaded) {
          final s = _saved ?? loaded;
          Widget sw(String kind, String title, String subtitle, bool on) => SwitchListTile(
            key: Key('switch_$kind'),
            title: Text(title),
            subtitle: Text(subtitle),
            value: on,
            onChanged: _saving == null ? (v) => _set(kind, v) : null,
          );
          return ListView(
            children: [
              const Padding(
                padding: EdgeInsets.fromLTRB(16, 16, 16, 8),
                child: Text('Phone pop-ups. Everything still appears in the bell list (🔔), even when turned off.'),
              ),
              if (role != Role.admin)
                sw(
                  'messages',
                  'Class messages',
                  role == Role.student
                      ? 'Messages, files, photos and polls in your classes, and notices of your teachers. '
                            'Notices of the college always pop up'
                      : 'Messages, files, photos and polls in your classes. Notices of the college always pop up',
                  s.messages,
                ),
              if (role == Role.student) ...[
                sw(
                  'work',
                  'New work and reminders',
                  'New assignments, DQs and resources, questions and answers, and reminders',
                  s.work,
                ),
                sw('grades', 'Grades', 'When your work is marked and when your grades are published', s.grades),
              ],
              if (role == Role.teacher)
                const ListTile(
                  key: Key('info_submitted'),
                  leading: Icon(Icons.info_outline),
                  title: Text('Work handed in'),
                  subtitle: Text('Only in the bell list, never as a pop-up, so you are not flooded.'),
                ),
              if (role == Role.admin)
                const ListTile(
                  key: Key('info_admin'),
                  leading: Icon(Icons.info_outline),
                  title: Text('Class messages'),
                  subtitle: Text('Admins see every class\'s messages in the bell list only, never as pop-ups.'),
                ),
            ],
          );
        },
      ),
    );
  }
}
