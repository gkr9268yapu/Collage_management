import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/push.dart';
import '../../data/notification_models.dart';
import '../../data/notification_repository.dart';
import '../admin/admin_common.dart' show showError;
import '../auth/auth_controller.dart';
import '../home/home_screen.dart' show HomeNavBar, NavTab;
import 'notification_providers.dart';

/// The bell: my notifications of the last 30 days, newest first. Opening it marks all as
/// read, so the red number goes away; the new ones stay bold with a dot during this visit.
/// Tap one: its screen opens (the same as tapping the phone notification).
class NotificationsScreen extends ConsumerStatefulWidget {
  const NotificationsScreen({super.key, this.clock = DateTime.now});

  final DateTime Function() clock;

  @override
  ConsumerState<NotificationsScreen> createState() => _NotificationsScreenState();
}

class _NotificationsScreenState extends ConsumerState<NotificationsScreen> {
  List<AppNotification> _items = [];
  final _new = <int>{}; // unread when this page showed them, and not tapped yet
  bool _more = false;
  bool _loading = true;
  bool _loadingMore = false;
  Object? _error;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final repo = ref.read(notificationRepositoryProvider);
      final page = await repo.page();
      if (page.unread > 0) _markRead(repo);
      if (!mounted) return;
      setState(() {
        _items = page.items;
        _new.addAll([
          for (final n in page.items)
            if (!n.read) n.id,
        ]);
        _more = page.more;
      });
    } catch (e) {
      if (mounted) setState(() => _error = e);
    } finally {
      if (mounted) setState(() => _loading = false);
    }
  }

  Future<void> _markRead(NotificationRepository repo) async {
    try {
      await repo.markAllRead();
      if (mounted) ref.invalidate(unreadCountProvider);
    } catch (_) {
      // they stay unread on the server; the next visit tries again
    }
  }

  Future<void> _loadMore() async {
    if (_loadingMore || _items.isEmpty) return;
    setState(() => _loadingMore = true);
    try {
      final page = await ref.read(notificationRepositoryProvider).page(beforeId: _items.last.id);
      if (!mounted) return;
      setState(() {
        _items = [..._items, ...page.items];
        _new.addAll([
          for (final n in page.items)
            if (!n.read) n.id,
        ]);
        _more = page.more;
      });
    } catch (e) {
      if (mounted) await showError(context, e);
    } finally {
      if (mounted) setState(() => _loadingMore = false);
    }
  }

  Future<void> _open(AppNotification n) async {
    final auth = ref.read(authControllerProvider);
    setState(() => _new.remove(n.id));
    final route = auth is LoggedIn ? routeForPush(n.data, auth.user.role) : null;
    if (route != null && mounted) await context.push(route);
  }

  @override
  Widget build(BuildContext context) {
    // one arrived while this page is open: show it (which also reads it)
    ref.listen(unreadCountProvider, (before, now) {
      final here = ModalRoute.of(context)?.isCurrent ?? false;
      if (here && !_loading && (now.value ?? 0) > (before?.value ?? 0)) _load();
    });
    return Scaffold(
      appBar: AppBar(title: const Text('Notifications')),
      body: RefreshIndicator(onRefresh: _load, child: _body(context)),
      bottomNavigationBar: const HomeNavBar(current: NavTab.bell),
    );
  }

  Widget _body(BuildContext context) {
    final theme = Theme.of(context);
    if (_loading && _items.isEmpty) return const Center(child: CircularProgressIndicator());
    if (_error != null && _items.isEmpty) {
      return ListView(
        children: [
          const SizedBox(height: 120),
          const Center(child: Text("Couldn't load your notifications")),
          Center(
            child: TextButton(onPressed: _load, child: const Text('Try again')),
          ),
        ],
      );
    }
    if (_items.isEmpty) {
      return ListView(
        children: [
          const SizedBox(height: 120),
          Icon(Icons.notifications_none_rounded, size: 80, color: theme.colorScheme.outline),
          const SizedBox(height: 12),
          Text(
            'No notifications yet',
            key: const Key('no_notifications'),
            textAlign: TextAlign.center,
            style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w600),
          ),
          const SizedBox(height: 6),
          Padding(
            padding: const EdgeInsets.symmetric(horizontal: 40),
            child: Text(
              'New work, reminders, grades, notices and class messages appear here.',
              key: const Key('no_notifications_hint'),
              textAlign: TextAlign.center, // it takes two lines on a phone: centre both
              style: theme.textTheme.bodyMedium?.copyWith(color: theme.colorScheme.outline, height: 1.4),
            ),
          ),
        ],
      );
    }
    final now = widget.clock();
    return ListView.separated(
      key: const Key('notification_list'),
      itemCount: _items.length + (_more ? 1 : 0),
      separatorBuilder: (_, _) => const Divider(height: 1),
      itemBuilder: (context, i) {
        if (i == _items.length) {
          return Padding(
            padding: const EdgeInsets.all(12),
            child: Center(
              child: _loadingMore
                  ? const CircularProgressIndicator()
                  : TextButton(key: const Key('load_more'), onPressed: _loadMore, child: const Text('Show older')),
            ),
          );
        }
        final n = _items[i];
        final isNew = _new.contains(n.id);
        return ListTile(
          key: Key('notification_${n.id}'),
          tileColor: isNew ? theme.colorScheme.primaryContainer.withValues(alpha: 0.35) : null,
          leading: CircleAvatar(
            backgroundColor: theme.colorScheme.primaryContainer,
            child: Icon(_icon(n.kind), color: theme.colorScheme.onPrimaryContainer),
          ),
          title: Text(n.title, style: TextStyle(fontWeight: isNew ? FontWeight.w700 : FontWeight.normal)),
          subtitle: Text('${n.body}\n${agoText(n.createdAt, now)}', maxLines: 3, overflow: TextOverflow.ellipsis),
          isThreeLine: true,
          trailing: !isNew
              ? null
              : Container(
                  key: Key('unread_dot_${n.id}'),
                  width: 10,
                  height: 10,
                  decoration: BoxDecoration(color: theme.colorScheme.error, shape: BoxShape.circle),
                ),
          onTap: () => _open(n),
        );
      },
    );
  }

  IconData _icon(String kind) => switch (kind) {
    'messages' => Icons.chat_rounded,
    'notices' => Icons.campaign_rounded,
    'grades' => Icons.workspace_premium_rounded,
    'requests' => Icons.mail_rounded,
    'classes' => Icons.event_repeat_rounded,
    'submitted' => Icons.assignment_turned_in_rounded,
    _ => Icons.description_rounded,
  };
}
