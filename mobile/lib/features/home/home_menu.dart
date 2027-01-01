import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/config.dart';
import '../../core/theme.dart';
import '../../data/models.dart';
import '../profile/profile_screen.dart';
import 'home_screen.dart';
import 'tiles.dart';

/// The ☰ menu of the home screen: who is logged in, every feature of the home screen, and the
/// settings (dark mode, notification settings, edit profile).
class HomeMenu extends ConsumerWidget {
  const HomeMenu({super.key, required this.user});

  final AppUser user;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final theme = Theme.of(context);
    final dark = theme.brightness == Brightness.dark;
    final blue = cardBlue(collegeColor);

    // close the menu first, then open the page (so Back returns to the home screen, not the menu)
    void go(String route) {
      final router = GoRouter.of(context);
      Navigator.of(context).pop();
      router.push(route);
    }

    Widget heading(String text) => Padding(
      padding: const EdgeInsets.fromLTRB(20, 16, 20, 4),
      child: Text(
        text,
        style: theme.textTheme.labelLarge?.copyWith(color: theme.colorScheme.outline, fontWeight: FontWeight.w700),
      ),
    );

    return Drawer(
      key: const Key('home_menu'),
      child: ListView(
        padding: EdgeInsets.zero,
        children: [
          Container(
            color: blue,
            padding: EdgeInsets.fromLTRB(20, MediaQuery.paddingOf(context).top + 20, 20, 18),
            child: Row(
              children: [
                UserAvatar(user: user, radius: 28),
                const SizedBox(width: 14),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(
                        user.fullName,
                        style: const TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w700),
                      ),
                      const SizedBox(height: 2),
                      Text('${user.roleName} · ${user.loginId}', style: const TextStyle(color: Colors.white70)),
                      Text(collegeName, style: const TextStyle(color: Colors.white70, fontSize: 12)),
                    ],
                  ),
                ),
              ],
            ),
          ),
          heading('Features'),
          // the home screen of the students keeps its design: their requests are here and in the profile;
          // so are the times, the leave and the salary of the teachers
          for (final tile in [
            ...tilesOf(user),
            if (user.role == Role.student) requestsTile,
            if (user.role == Role.teacher && user.asksLeave) ...[myTimesTile, myLeaveTile, mySalaryTile],
          ])
            ListTile(
              key: Key('menu_${tile.key}'),
              leading: FeatureIcon(icon: tile.icon, size: 36),
              title: Text(tile.label),
              onTap: () => go('/feature/${tile.key}'),
            ),
          const Divider(),
          heading('Settings'),
          SwitchListTile(
            key: const Key('menu_dark_mode'),
            secondary: Icon(dark ? Icons.dark_mode : Icons.dark_mode_outlined),
            title: const Text('Dark mode'),
            value: dark,
            onChanged: (_) => ref.read(themeModeProvider.notifier).toggle(),
          ),
          if (user.role != Role.staff) // the pop-ups are about classes
            ListTile(
              key: const Key('menu_notification_settings'),
              leading: const Icon(Icons.notifications_outlined),
              title: const Text('Notification settings'),
              onTap: () => go('/settings/notifications'),
            ),
          ListTile(
            key: const Key('menu_edit_profile'),
            leading: const Icon(Icons.edit_outlined),
            title: const Text('Edit profile'),
            onTap: () => go('/profile/edit'),
          ),
          ListTile(
            key: const Key('menu_profile'),
            leading: const Icon(Icons.person_outline),
            title: const Text('My profile'),
            onTap: () => go('/profile'),
          ),
          ListTile(
            key: const Key('menu_change_password'),
            leading: const Icon(Icons.password),
            title: const Text('Change password'),
            onTap: () => go('/profile/password'),
          ),
          ListTile(
            key: const Key('menu_privacy'),
            leading: const Icon(Icons.privacy_tip_outlined),
            title: const Text('Privacy policy'),
            trailing: const Icon(Icons.open_in_new, size: 18),
            onTap: () => openPrivacyPolicy(context, ref),
          ),
          ListTile(
            key: const Key('menu_logout'),
            leading: Icon(Icons.logout, color: theme.colorScheme.error),
            title: Text('Log out', style: TextStyle(color: theme.colorScheme.error)),
            onTap: () => confirmLogout(context, ref), // logging out leaves this screen anyway
          ),
          const SizedBox(height: 16),
        ],
      ),
    );
  }
}
