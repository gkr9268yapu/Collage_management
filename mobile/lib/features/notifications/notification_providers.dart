import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../data/notification_models.dart';
import '../../data/notification_repository.dart';
import '../auth/auth_controller.dart';

final notificationRepositoryProvider = Provider<NotificationRepository>(
  (ref) => NotificationRepository(ref.read(apiClientProvider)),
);

/// The red number on the bell. Loaded again when the home screen comes back, a notification
/// arrives while the app is open, or something is read.
final unreadCountProvider = FutureProvider.autoDispose<int>((ref) => ref.read(notificationRepositoryProvider).unread());

final notificationSwitchesProvider = FutureProvider.autoDispose<NotificationSwitches>(
  (ref) => ref.read(notificationRepositoryProvider).switches(),
);
