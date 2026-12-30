import 'package:dio/dio.dart';

import '../core/api_client.dart';
import 'admin_models.dart';
import 'attendance_models.dart';

/// Every attendance call to the server. The server decides who may see or change
/// what (a teacher only their classes, a student only their own marks).
class AttendanceRepository {
  AttendanceRepository(this._api);

  final ApiClient _api;
  Dio get _dio => _api.dio;

  Future<T> _call<T>(Future<T> Function() request) async {
    try {
      return await request();
    } on DioException catch (e) {
      throw ApiException.from(e);
    }
  }

  Future<List<Map<String, dynamic>>> _list(String path, [Map<String, dynamic>? query]) async {
    final r = await _dio.get<List<dynamic>>(path, queryParameters: query);
    return r.data!.cast<Map<String, dynamic>>();
  }

  Future<Map<String, dynamic>> _map(String path, [Map<String, dynamic>? query]) async {
    final r = await _dio.get<Map<String, dynamic>>(path, queryParameters: query);
    return r.data!;
  }

  /// [sessionId] null = the current session.
  static Map<String, dynamic> _session(int? sessionId) => {'academic_session': sessionId?.toString() ?? 'current'};

  // ---------- classes and sessions (teacher: assigned, admin: all) ----------
  Future<List<AcademicSession>> sessions() =>
      _call(() async => (await _list('/academic-sessions')).map(AcademicSession.fromJson).toList());

  Future<List<Offering>> classes({int? sessionId}) async =>
      (await classesRaw(sessionId: sessionId)).map(Offering.fromJson).toList();

  /// The class list exactly as the server sent it.
  Future<List<Map<String, dynamic>>> classesRaw({int? sessionId}) =>
      _call(() => _list('/offerings/mine', _session(sessionId)));

  Future<Offering> offering(int offeringId) =>
      _call(() async => Offering.fromJson(await _map('/offerings/$offeringId')));

  // ---------- one day ----------
  /// [date] null = today (the server's date).
  /// [forDay]: the class of that day, when it was moved to [date].
  Future<AttendanceDay> day(int offeringId, {DateTime? date, DateTime? forDay}) => _call(
    () async => AttendanceDay.fromJson(
      await _map('/offerings/$offeringId/attendance/day', {
        if (date != null) 'date': ymd(date),
        if (forDay != null) 'for_day': ymd(forDay),
      }),
    ),
  );

  Future<AttendanceDay> saveDay(AttendanceDay day, Map<int, Mark> marks) => _call(() async {
    final r = await _dio.put<Map<String, dynamic>>(
      '/offerings/${day.offeringId}/attendance/day',
      data: {
        'date': ymd(day.date),
        'for_day': ymd(day.forDay),
        'records': [
          for (final e in marks.entries) {'student_id': e.key, 'status': e.value.code},
        ],
      },
    );
    return AttendanceDay.fromJson(r.data!);
  });

  // ---------- history, summary, export ----------
  Future<List<HistoryDay>> history(int offeringId) =>
      _call(() async => (await _list('/offerings/$offeringId/attendance')).map(HistoryDay.fromJson).toList());

  Future<AttendanceSummary> summary(int offeringId) =>
      _call(() async => AttendanceSummary.fromJson(await _map('/offerings/$offeringId/attendance/summary')));

  /// The CSV text and the file name the server suggests.
  Future<(String, String)> exportCsv(int offeringId) => _call(() async {
    final r = await _dio.get<String>(
      '/offerings/$offeringId/attendance/export',
      options: Options(responseType: ResponseType.plain),
    );
    final disposition = r.headers.value('content-disposition') ?? '';
    final name = RegExp(r'filename="([^"]+)"').firstMatch(disposition)?.group(1) ?? 'attendance.csv';
    return (r.data!.replaceFirst('﻿', ''), name);
  });

  // ---------- a student's own attendance ----------
  Future<List<MyClassAttendance>> mine({int? sessionId}) =>
      _call(() async => (await _list('/me/attendance', _session(sessionId))).map(MyClassAttendance.fromJson).toList());

  Future<MyClassDetail> myClass(int offeringId) =>
      _call(() async => MyClassDetail.fromJson(await _map('/me/attendance/$offeringId')));

  // ---------- admin: settings ----------
  Future<List<AppSetting>> settings() =>
      _call(() async => (await _list('/admin/settings')).map(AppSetting.fromJson).toList());

  Future<List<AppSetting>> saveSettings(Map<String, Object> changes) => _call(() async {
    final r = await _dio.put<List<dynamic>>('/admin/settings', data: changes);
    return r.data!.cast<Map<String, dynamic>>().map(AppSetting.fromJson).toList();
  });
}
