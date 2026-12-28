import 'package:dio/dio.dart';

import '../core/api_client.dart';
import 'admin_models.dart' show ymd;
import 'assignment_repository.dart' show PickedFile;
import 'request_models.dart';

/// Requests of students (Stage 12b). The server checks who may ask, see and answer.
class RequestRepository {
  RequestRepository(this._api);

  static const pageSize = 50;
  final ApiClient _api;

  Future<T> _call<T>(Future<T> Function(Dio dio) request) async {
    try {
      return await request(_api.dio);
    } on DioException catch (e) {
      throw ApiException.from(e);
    }
  }

  // ---------- the student ----------
  Future<MyRequests> mine() =>
      _call((dio) async => MyRequests.fromJson((await dio.get<Map<String, dynamic>>('/me/requests')).data!));

  Future<List<DayClass>> classesOn(DateTime day) => _call((dio) async {
    final r = await dio.get<List<dynamic>>('/me/requests/classes', queryParameters: {'day': ymd(day)});
    return [
      for (final c in r.data!.cast<Map<String, dynamic>>())
        (
          offeringId: c['offering_id'] as int,
          subject: c['subject_name'] as String,
          section: c['section_name'] as String,
          taken: c['taken'] as bool,
        ),
    ];
  });

  /// [classes]: only these classes of one day. Empty = the whole day or days.
  Future<void> askLeave({
    required DateTime first,
    required DateTime last,
    required String reason,
    Iterable<int> classes = const [],
    PickedFile? file,
  }) => _call(
    (dio) => dio.post<void>(
      '/me/requests/leave',
      data: FormData.fromMap({
        'first_day': ymd(first),
        'last_day': ymd(last),
        'reason': reason,
        'classes': classes.join(','),
        if (file != null) 'file': MultipartFile.fromBytes(file.bytes, filename: file.name),
      }),
      options: Options(receiveTimeout: bigFileTimeout),
    ),
  );

  Future<void> takeBack(int id) => _call((dio) => dio.post<void>('/me/requests/$id/take-back'));

  // ---------- the admin ----------
  Future<List<StudentRequest>> forAdmin({bool answered = false, String search = '', int offset = 0}) =>
      _call((dio) async {
        final r = await dio.get<List<dynamic>>(
          '/admin/requests',
          queryParameters: {
            'answered': answered,
            if (search.isNotEmpty) 'search': search,
            'limit': pageSize,
            'offset': offset,
          },
        );
        return [for (final x in r.data!) StudentRequest.fromJson(x as Map<String, dynamic>)];
      });

  Future<StudentRequest> one(int id) =>
      _call((dio) async => StudentRequest.fromJson((await dio.get<Map<String, dynamic>>('/admin/requests/$id')).data!));

  Future<void> decide(int id, {required bool approve, String answer = ''}) => _call(
    (dio) => dio.post<void>(
      '/admin/requests/$id/decision',
      data: {'approve': approve, 'answer': answer.isEmpty ? null : answer},
    ),
  );
}
