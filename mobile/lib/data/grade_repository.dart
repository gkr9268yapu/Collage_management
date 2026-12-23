import 'package:dio/dio.dart';

import '../core/api_client.dart';
import 'grade_models.dart';
import 'history_models.dart';

/// Every grades call to the server. The server decides who may see or change what.
class GradeRepository {
  GradeRepository(this._api);

  final ApiClient _api;
  Dio get _dio => _api.dio;

  Future<T> _call<T>(Future<T> Function() request) async {
    try {
      return await request();
    } on DioException catch (e) {
      throw ApiException.from(e);
    }
  }

  Future<Map<String, dynamic>> _get(String path, [Map<String, dynamic>? query]) async =>
      (await _dio.get<Map<String, dynamic>>(path, queryParameters: query)).data!;

  Future<List<Map<String, dynamic>>> _list(String path, [Map<String, dynamic>? query]) async =>
      (await _dio.get<List<dynamic>>(path, queryParameters: query)).data!.cast<Map<String, dynamic>>();

  // ---------- parts and letters ----------
  Future<GradeParts> classParts(int offeringId) =>
      _call(() async => GradeParts.fromJson(await _get('/offerings/$offeringId/grade-parts')));

  /// The extra parts of one class. A part that is left out is removed ([removeMarks]: with its marks).
  Future<GradeParts> saveClassParts(int offeringId, List<Part> parts, {bool removeMarks = false}) => _call(() async {
    final r = await _dio.put<Map<String, dynamic>>(
      '/offerings/$offeringId/grade-parts',
      data: {
        'remove_marks': removeMarks,
        'parts': [
          for (final p in parts) {'id': p.id, 'name': p.name, 'max_marks': p.maxMarks},
        ],
      },
    );
    return GradeParts.fromJson(r.data!);
  });

  Future<GradeParts> subjectParts(int subjectId) =>
      _call(() async => GradeParts.fromJson(await _get('/admin/subjects/$subjectId/grade-components')));

  /// [parts] without attendance.
  Future<GradeParts> saveParts(int subjectId, List<Part> parts) => _call(() async {
    final r = await _dio.put<Map<String, dynamic>>(
      '/admin/subjects/$subjectId/grade-components',
      data: {
        'components': [for (final p in parts) p.toJson()],
      },
    );
    return GradeParts.fromJson(r.data!);
  });

  Future<List<ScaleRow>> scale() => _call(() async => (await _list('/grade-scale')).map(ScaleRow.fromJson).toList());

  Future<List<ScaleRow>> saveScale(List<ScaleRow> rows) => _call(() async {
    final r = await _dio.put<List<dynamic>>(
      '/admin/grade-scale',
      data: {
        'rows': [for (final s in rows) s.toJson()],
      },
    );
    return r.data!.cast<Map<String, dynamic>>().map(ScaleRow.fromJson).toList();
  });

  // ---------- teachers / admin ----------
  Future<Gradebook> gradebook(int offeringId) =>
      _call(() async => Gradebook.fromJson(await _get('/offerings/$offeringId/grades')));

  /// marks: student id -> marks (null = clear).
  Future<Gradebook> saveMarks(int offeringId, int componentId, Map<int, double?> marks) => _call(() async {
    final r = await _dio.put<Map<String, dynamic>>(
      '/offerings/$offeringId/grades',
      data: {
        'component_id': componentId,
        'marks': [
          for (final e in marks.entries) {'student_id': e.key, 'marks': e.value},
        ],
      },
    );
    return Gradebook.fromJson(r.data!);
  });

  /// After the session ends: show (or hide again) the final total and letter to students.
  Future<Gradebook> publish(int offeringId, bool publish) => _call(() async {
    final r = await _dio.post<Map<String, dynamic>>(
      '/offerings/$offeringId/grades/publish',
      data: {'publish': publish},
    );
    return Gradebook.fromJson(r.data!);
  });

  Future<StudentGrades> studentGrades(int offeringId, int studentId) =>
      _call(() async => StudentGrades.fromJson(await _get('/offerings/$offeringId/grades/students/$studentId')));

  Future<(String, String)> exportCsv(int offeringId) => _call(() async {
    final r = await _dio.get<String>(
      '/offerings/$offeringId/grades/export',
      options: Options(responseType: ResponseType.plain),
    );
    final disposition = r.headers.value('content-disposition') ?? '';
    final name = RegExp(r'filename="([^"]+)"').firstMatch(disposition)?.group(1) ?? 'grades.csv';
    return (r.data!.replaceFirst('﻿', ''), name);
  });

  // ---------- academic history ----------
  /// [studentId] null = my own (students); otherwise that student (admin only).
  static String _historyPath(int? studentId) =>
      studentId == null ? '/me/history' : '/admin/students/$studentId/history';

  Future<AcademicHistory> history(int? studentId) =>
      _call(() async => AcademicHistory.fromJson(await _get(_historyPath(studentId))));

  Future<List<int>> historyPdf(int? studentId) => _call(() async {
    final r = await _dio.get<List<int>>(
      '${_historyPath(studentId)}/pdf',
      options: Options(responseType: ResponseType.bytes),
    );
    return r.data!;
  });

  // ---------- students ----------
  Future<List<MyGradeSummary>> mine({int? sessionId}) => _call(
    () async => (await _list('/me/grades', {
      'academic_session': sessionId?.toString() ?? 'current',
    })).map(MyGradeSummary.fromJson).toList(),
  );

  Future<StudentGrades> myClass(int offeringId) =>
      _call(() async => StudentGrades.fromJson(await _get('/me/grades/$offeringId')));
}
