import 'package:dio/dio.dart';

import '../core/api_client.dart';
import 'student_models.dart';

/// Student details (Stage 6). The server decides which student and which classes the caller may see.
class StudentRepository {
  StudentRepository(this._api);

  final ApiClient _api;

  /// [sessionId] null = the current session.
  Future<StudentDetail> detail(int studentId, {int? sessionId}) async {
    try {
      final r = await _api.dio.get<Map<String, dynamic>>(
        '/students/$studentId',
        queryParameters: {'academic_session': sessionId?.toString() ?? 'current'},
      );
      return StudentDetail.fromJson(r.data!);
    } on DioException catch (e) {
      throw ApiException.from(e);
    }
  }
}
