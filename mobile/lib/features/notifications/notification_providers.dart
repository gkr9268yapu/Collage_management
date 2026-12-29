import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/api_client.dart' show ApiException;
import '../../data/notification_models.dart';
import '../../data/notification_repository.dart';
import '../auth/auth_controller.dart';

final notificationRepositoryProvider = Provider<NotificationRepository>(
  (ref) => NotificationRepository(ref.read(apiClientProvider)),
);

/// The red number on the bell. Loaded again when the home screen comes back, a notification
/// arrives while the app is open, or something is read.
final unreadCountProvider = FutureProvider.autoDispose<int>((ref) => ref.read(notificationRepositoryProvider).unread());

/// Tells the server that a page was opened, then loads the bell's number again. Without internet nothing happens:
/// the page itself says so.
final pageOpenedProvider = Provider<Future<void> Function(String page, [List<int>? ids])>(
  (ref) => (page, [ids]) async {
    try {
      await ref.read(notificationRepositoryProvider).opened(page, ids);
      if (ref.mounted) ref.invalidate(unreadCountProvider);
    } on ApiException catch (_) {}
  },
);

final notificationSwitchesProvider = FutureProvider.autoDispose<NotificationSwitches>(
  (ref) => ref.read(notificationRepositoryProvider).switches(),
);
