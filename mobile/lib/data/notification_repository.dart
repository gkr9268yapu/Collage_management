import 'package:dio/dio.dart';

import '../core/api_client.dart';
import 'notification_models.dart';

/// The bell (GET /me/notifications ...): the server only ever gives me my own notifications.
class NotificationRepository {
  NotificationRepository(this._api);

  final ApiClient _api;
  Dio get _dio => _api.dio;

  Future<T> _call<T>(Future<T> Function() request) async {
    try {
      return await request();
    } on DioException catch (e) {
      throw ApiException.from(e);
    }
  }

  Future<NotificationsPage> page({int? beforeId}) => _call(() async {
    final r = await _dio.get<Map<String, dynamic>>('/me/notifications', queryParameters: {'before_id': ?beforeId});
    return NotificationsPage.fromJson(r.data!);
  });

  Future<int> unread() =>
      _call(() async => (await _dio.get<Map<String, dynamic>>('/me/notifications/unread')).data!['unread'] as int);

  Future<void> markAllRead() => _call(() => _dio.post<void>('/me/notifications/read-all'));

  /// I opened a page myself, not from the bell: my notifications that lead to it are read. No [ids] = all of that page.
  Future<void> opened(String page, [List<int>? ids]) =>
      _call(() => _dio.post<void>('/me/notifications/opened', data: {'page': page, 'ids': ids}));

  Future<NotificationSwitches> switches() => _call(
    () async =>
        NotificationSwitches.fromJson((await _dio.get<Map<String, dynamic>>('/me/notification-settings')).data!),
  );

  Future<NotificationSwitches> setSwitch(String kind, bool on) => _call(
    () async => NotificationSwitches.fromJson(
      (await _dio.put<Map<String, dynamic>>('/me/notification-settings', data: {kind: on})).data!,
    ),
  );
}
