import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/config.dart';
import '../../core/theme.dart' show cardBlue;
import '../../data/models.dart';
import 'home_screen.dart';
import 'tiles.dart';

/// The ☰ menu of the home screen: who is logged in, every feature of the home screen, and Settings,
/// always in the bottom-left corner (the same place as on the website).
class HomeMenu extends StatelessWidget {
  const HomeMenu({super.key, required this.user});

  final AppUser user;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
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
      child: Column(
        children: [
          Expanded(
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
                            Text('${user.role.label} · ${user.loginId}', style: const TextStyle(color: Colors.white70)),
                            Text(collegeName, style: const TextStyle(color: Colors.white70, fontSize: 12)),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
                heading('Features'),
                for (final tile in tilesFor(user.role))
                  ListTile(
                    key: Key('menu_${tile.key}'),
                    leading: FeatureIcon(icon: tile.icon, size: 36),
                    title: Text(tile.label),
                    onTap: () => go('/feature/${tile.key}'),
                  ),
                const SizedBox(height: 16),
              ],
            ),
          ),
          const Divider(height: 1),
          SafeArea(
            top: false,
            child: ListTile(
              key: const Key('menu_settings'),
              contentPadding: const EdgeInsets.symmetric(horizontal: 24, vertical: 4),
              leading: const Icon(Icons.settings_outlined),
              title: const Text('Settings'),
              onTap: () => go('/settings'),
            ),
          ),
        ],
      ),
    );
  }
}
