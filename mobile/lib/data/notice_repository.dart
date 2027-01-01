import 'package:dio/dio.dart';

import '../core/api_client.dart';
import 'admin_models.dart' show ymd;
import 'assignment_repository.dart' show PickedFile;
import 'notice_models.dart';

/// Every call about notices. The server decides who may write, to whom, and who gets one.
class NoticeRepository {
  NoticeRepository(this._api);

  final ApiClient _api;

  Future<T> _call<T>(
    String method,
    String path,
    T Function(dynamic body) read, {
    Object? body,
    Map<String, dynamic>? query,
  }) async {
    try {
      final r = await _api.dio.request<dynamic>(
        path,
        data: body,
        queryParameters: query,
        options: Options(method: method),
      );
      return read(r.data);
    } on DioException catch (e) {
      throw ApiException.from(e);
    }
  }

  static Map<String, dynamic> _map(dynamic body) => body as Map<String, dynamic>;
  static String? _day(DateTime? d) => d == null ? null : ymd(d);

  Future<NoticesChat> chat() => _call('GET', '/notices/chat', (b) => NoticesChat.fromJson(_map(b)));

  Future<NoticesPage> page({int? before}) =>
      _call('GET', '/notices', (b) => NoticesPage.fromJson(_map(b)), query: {'before': ?before});

  Future<void> opened(List<int> ids) => _call('POST', '/notices/opened', (_) {}, body: {'ids': ids});

  Future<NoticeChoices> choices() => _call('GET', '/notices/choices', (b) => NoticeChoices.fromJson(_map(b)));

  Future<NoticeCount> count(String audience, List<int> ids, {bool withStaff = false}) => _call(
    'POST',
    '/notices/count',
    (b) => NoticeCount.fromJson(_map(b)),
    body: {'audience': audience, 'ids': ids, 'with_staff': withStaff},
  );

  Future<void> send({
    required String audience,
    required List<int> ids,
    required bool withStaff,
    required String body,
    DateTime? eventDate,
    PickedFile? file,
  }) => _call(
    'POST',
    '/notices',
    (_) {},
    body: FormData.fromMap({
      'audience': audience,
      'ids': ids.join(','),
      'with_staff': '$withStaff',
      'body': body,
      'event_date': ?_day(eventDate),
      if (file != null) 'file': MultipartFile.fromBytes(file.bytes, filename: file.name),
    }),
  );

  Future<void> change(int id, String body, DateTime? eventDate) =>
      _call('PUT', '/notices/$id', (_) {}, body: {'body': body, 'event_date': _day(eventDate)});

  Future<void> remove(int id) => _call('DELETE', '/notices/$id', (_) {});

  Future<NoticeReaders> people(int id) => _call('GET', '/notices/$id/people', (b) => NoticeReaders.fromJson(_map(b)));
}
