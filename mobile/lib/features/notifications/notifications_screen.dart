import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/push.dart';
import '../../data/notification_models.dart';
import '../admin/admin_common.dart' show showError;
import '../auth/auth_controller.dart';
import '../home/home_screen.dart' show HomeNavBar, NavTab;
import 'notification_providers.dart';

/// The bell: my notifications of the last 30 days, newest first. Unread ones are bold with a dot.
/// Tap one: it is marked read and its screen opens (the same as tapping the phone notification).
class NotificationsScreen extends ConsumerStatefulWidget {
  const NotificationsScreen({super.key, this.clock = DateTime.now});

  final DateTime Function() clock;

  @override
  ConsumerState<NotificationsScreen> createState() => _NotificationsScreenState();
}

class _NotificationsScreenState extends ConsumerState<NotificationsScreen> {
  List<AppNotification> _items = [];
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
      final page = await ref.read(notificationRepositoryProvider).page();
      if (!mounted) return;
      setState(() {
        _items = page.items;
        _more = page.more;
      });
    } catch (e) {
      if (mounted) setState(() => _error = e);
    } finally {
      if (mounted) setState(() => _loading = false);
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
    if (!n.read) {
      setState(() => _items = [for (final x in _items) x.id == n.id ? x.copyWith(read: true) : x]);
      ref
          .read(notificationRepositoryProvider)
          .markRead(n.id)
          .then(
            (_) => ref.invalidate(unreadCountProvider),
            onError: (_) {}, // it stays unread on the server; the next visit shows that
          );
    }
    final route = auth is LoggedIn ? routeForPush(n.data, auth.user.role) : null;
    if (route != null && mounted) await context.push(route);
  }

  Future<void> _readAll() async {
    try {
      await ref.read(notificationRepositoryProvider).markAllRead();
    } catch (e) {
      if (mounted) await showError(context, e);
      return;
    }
    ref.invalidate(unreadCountProvider);
    if (mounted) setState(() => _items = [for (final x in _items) x.copyWith(read: true)]);
  }

  @override
  Widget build(BuildContext context) {
    final anyUnread = _items.any((n) => !n.read);
    return Scaffold(
      appBar: AppBar(
        title: const Text('Notifications'),
        actions: [
          if (anyUnread)
            TextButton(key: const Key('mark_all_read'), onPressed: _readAll, child: const Text('Mark all as read')),
        ],
      ),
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
              'New work, reminders, grades and class messages appear here.',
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
        return ListTile(
          key: Key('notification_${n.id}'),
          tileColor: n.read ? null : theme.colorScheme.primaryContainer.withValues(alpha: 0.35),
          leading: CircleAvatar(
            backgroundColor: theme.colorScheme.primaryContainer,
            child: Icon(_icon(n.kind), color: theme.colorScheme.onPrimaryContainer),
          ),
          title: Text(n.title, style: TextStyle(fontWeight: n.read ? FontWeight.normal : FontWeight.w700)),
          subtitle: Text('${n.body}\n${agoText(n.createdAt, now)}', maxLines: 3, overflow: TextOverflow.ellipsis),
          isThreeLine: true,
          trailing: n.read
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
    'grades' => Icons.workspace_premium_rounded,
    'submitted' => Icons.assignment_turned_in_rounded,
    _ => Icons.description_rounded,
  };
}
