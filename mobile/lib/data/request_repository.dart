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

  Future<void> askSection(int? sectionId, String reason) =>
      _call((dio) => dio.post<void>('/me/requests/section-change', data: {'section_id': sectionId, 'reason': reason}));

  Future<void> askBreak(DateTime first, DateTime back, String reason) => _call(
    (dio) => dio.post<void>(
      '/me/requests/study-break',
      data: {'first_day': ymd(first), 'back_on': ymd(back), 'reason': reason},
    ),
  );

  Future<void> askBack(DateTime day, String reason) =>
      _call((dio) => dio.post<void>('/me/requests/come-back', data: {'back_on': ymd(day), 'reason': reason}));

  Future<void> takeBack(int id) => _call((dio) => dio.post<void>('/me/requests/$id/take-back'));

  // ---------- the admin; and with [approvals] the founder and management ----------
  static String _path(bool approvals) => approvals ? '/approvals' : '/admin/requests';

  /// [state]: waiting, with_office or answered. The page Approvals has only waiting and answered.
  Future<List<StudentRequest>> list({
    bool approvals = false,
    String state = 'waiting',
    String search = '',
    int offset = 0,
  }) => _call((dio) async {
    final r = await dio.get<List<dynamic>>(
      _path(approvals),
      queryParameters: {
        if (approvals) 'answered': state == 'answered' else 'state': state,
        if (search.isNotEmpty) 'search': search,
        'limit': pageSize,
        'offset': offset,
      },
    );
    return [for (final x in r.data!) StudentRequest.fromJson(x as Map<String, dynamic>)];
  });

  Future<StudentRequest> one(int id, {bool approvals = false}) => _call(
    (dio) async => StudentRequest.fromJson((await dio.get<Map<String, dynamic>>('${_path(approvals)}/$id')).data!),
  );

  Future<ApprovalsBoard> board() =>
      _call((dio) async => ApprovalsBoard.fromJson((await dio.get<Map<String, dynamic>>('/approvals/board')).data!));

  /// [sectionId]: where a student goes who comes back.
  Future<void> decide(int id, {bool approvals = false, required bool approve, String answer = '', int? sectionId}) =>
      _call(
        (dio) => dio.post<void>(
          '${_path(approvals)}/$id/decision',
          data: {'approve': approve, 'answer': answer.isEmpty ? null : answer, 'section_id': ?sectionId},
        ),
      );

  /// What a change to this section would do with the classes. Nothing is saved.
  Future<SectionMoves> moves(int studentId, int sectionId) => _call(
    (dio) async => SectionMoves.fromJson(
      (await dio.get<Map<String, dynamic>>(
        '/admin/students/$studentId/section-moves',
        queryParameters: {'section_id': sectionId},
      )).data!,
    ),
  );

  Future<SectionMoves> movesOf(int requestId) => _call(
    (dio) async =>
        SectionMoves.fromJson((await dio.get<Map<String, dynamic>>('/approvals/$requestId/section-moves')).data!),
  );

  /// The admin has checked a request; without [requestId] the admin asks for the student.
  Future<void> sendOn({
    int? requestId,
    required int studentId,
    required String kind,
    String advice = '',
    int? sectionId,
    String? takesEffect,
    String? marksRule,
    String reason = '',
    DateTime? first,
    DateTime? back,
  }) => _call(
    (dio) => dio.post<void>(
      requestId == null ? '/admin/requests' : '/admin/requests/$requestId/send-on',
      data: {
        'advice': advice.isEmpty ? null : advice,
        'section_id': ?sectionId,
        'takes_effect': ?takesEffect,
        'marks_rule': ?marksRule,
        if (requestId == null) ...{
          'student_id': studentId,
          'kind': kind,
          'reason': reason,
          if (first != null) 'first_day': ymd(first),
          if (back != null) 'back_on': ymd(back),
        },
      },
    ),
  );
}
