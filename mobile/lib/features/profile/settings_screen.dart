import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/theme.dart';
import '../../data/models.dart';
import '../auth/auth_controller.dart';
import 'profile_screen.dart';

/// ☰ → Settings: the look, the account, phone pop-ups, and for the admin the college's rules.
class SettingsScreen extends ConsumerWidget {
  const SettingsScreen({super.key});

  static const _looks = [
    (ThemeMode.light, Icons.light_mode_outlined, 'Light'),
    (ThemeMode.dark, Icons.dark_mode_outlined, 'Dark'),
    (ThemeMode.system, Icons.phone_android, 'Phone'),
  ];

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final auth = ref.watch(authControllerProvider);
    if (auth is! LoggedIn) return const Scaffold();
    final theme = Theme.of(context);
    final look = ref.watch(themeModeProvider);

    Widget heading(String text) => Padding(
      padding: const EdgeInsets.fromLTRB(16, 20, 16, 6),
      child: Text(
        text,
        style: theme.textTheme.titleSmall?.copyWith(color: theme.colorScheme.primary, fontWeight: FontWeight.w700),
      ),
    );
    Widget row(String key, IconData icon, String title, String text, String route) => ListTile(
      key: Key('settings_$key'),
      leading: Icon(icon),
      title: Text(title),
      subtitle: Text(text),
      trailing: const Icon(Icons.chevron_right),
      onTap: () => context.push(route),
    );

    return Scaffold(
      appBar: AppBar(title: const Text('Settings')),
      body: ListView(
        key: const Key('settings_list'),
        padding: const EdgeInsets.only(bottom: 24),
        children: [
          heading('Look'),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 16),
            child: SegmentedButton<ThemeMode>(
              key: const Key('settings_look'),
              showSelectedIcon: false,
              segments: [
                for (final (mode, icon, label) in _looks) ButtonSegment(value: mode, icon: Icon(icon), label: Text(label)),
              ],
              selected: {look},
              onSelectionChanged: (s) => ref.read(themeModeProvider.notifier).set(s.single),
            ),
          ),
          if (look == ThemeMode.system)
            const Padding(
              padding: EdgeInsets.fromLTRB(16, 8, 16, 0),
              child: Text('The same as your phone: dark when the phone is dark.'),
            ),
          heading('Account'),
          row('profile', Icons.person_outline, 'My profile', 'Your details at the college', '/profile'),
          row('edit_profile', Icons.edit_outlined, 'Edit profile', 'Photo, email and phone', '/profile/edit'),
          row('password', Icons.password, 'Change password', 'Your other phones and browsers will be logged out', '/profile/password'),
          heading('Notifications'),
          row('notifications', Icons.notifications_outlined, 'Notification settings', 'Which pop-ups you get on your phone', '/settings/notifications'),
          if (auth.user.role == Role.admin) ...[
            heading('College'),
            row('attendance', Icons.rule, 'Attendance settings', 'Late days, marks and how long teachers can edit', '/admin/attendance-settings'),
            row('grades', Icons.grade_outlined, 'Letter grades', 'From how many percent is an A', '/admin/grade-scale'),
          ],
          heading('More'),
          ListTile(
            key: const Key('settings_privacy'),
            leading: const Icon(Icons.privacy_tip_outlined),
            title: const Text('Privacy policy'),
            trailing: const Icon(Icons.open_in_new, size: 18),
            onTap: () => openPrivacyPolicy(context, ref),
          ),
          ListTile(
            key: const Key('settings_logout'),
            leading: Icon(Icons.logout, color: theme.colorScheme.error),
            title: Text('Log out', style: TextStyle(color: theme.colorScheme.error)),
            onTap: () => confirmLogout(context, ref),
          ),
        ],
      ),
    );
  }
}
