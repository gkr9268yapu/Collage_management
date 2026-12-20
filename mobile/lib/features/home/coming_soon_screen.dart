import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../auth/auth_controller.dart';
import 'tiles.dart';

/// What a tile opens until its feature is built.
class ComingSoonScreen extends ConsumerWidget {
  const ComingSoonScreen({super.key, required this.tileKey});

  final String tileKey;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final auth = ref.watch(authControllerProvider);
    final tile = auth is LoggedIn ? findTile(auth.user.role, tileKey) : null;
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(title: Text(tile?.label ?? 'Not found')),
      body: Center(
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: tile == null
              ? const Text('This page is not available for your account.')
              : Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Icon(tile.icon, size: 96, color: theme.colorScheme.primary),
                    const SizedBox(height: 20),
                    Text('Coming in Stage ${tile.stage}', style: theme.textTheme.headlineSmall),
                    const SizedBox(height: 12),
                    Text(tile.about, textAlign: TextAlign.center, style: theme.textTheme.bodyLarge),
                  ],
                ),
        ),
      ),
    );
  }
}

/// The bottom bar's Search and Notifications until parts 10c and 10b build them.
class NextPartScreen extends StatelessWidget {
  const NextPartScreen({super.key, required this.title, required this.icon, required this.about});

  final String title;
  final IconData icon;
  final String about;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(title: Text(title)),
      body: Center(
        child: Padding(
          padding: const EdgeInsets.all(32),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              Icon(icon, size: 96, color: theme.colorScheme.primary),
              const SizedBox(height: 20),
              Text('Coming in the next update', style: theme.textTheme.headlineSmall, textAlign: TextAlign.center),
              const SizedBox(height: 12),
              Text(about, textAlign: TextAlign.center, style: theme.textTheme.bodyLarge),
            ],
          ),
        ),
      ),
    );
  }
}
