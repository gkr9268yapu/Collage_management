import 'package:dio/dio.dart';

import '../core/api_client.dart';
import 'admin_models.dart' show ymd;
import 'timetable_models.dart';

/// The timetable, the class hours and Class control. The server checks on every call who may see or change what.
class TimetableRepository {
  TimetableRepository(this._api);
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

  static T Function(dynamic) _one<T>(T Function(Map<String, dynamic>) read) =>
      (b) => read(b as Map<String, dynamic>);
  static List<T> Function(dynamic) _all<T>(T Function(Map<String, dynamic>) read) =>
      (b) => [for (final x in b as List) read(x as Map<String, dynamic>)];
  static Map<String, dynamic> _day(DateTime? day) => {if (day != null) 'day': ymd(day)};

  // ---------- the week ----------
  Future<WeekPage> mine(DateTime? day) => _call('GET', '/me/timetable', _one(WeekPage.fromJson), query: _day(day));
  Future<TimetableChoices> choices() => _call('GET', '/timetable/choices', _one(TimetableChoices.fromJson));

  /// [by]: section_id, teacher_id or room; or employee, for the page of a teacher.
  Future<WeekPage> week(String by, String id, DateTime? day) => by == 'employee'
      ? _call('GET', '/employees/$id/timetable', _one(WeekPage.fromJson), query: _day(day))
      : _call('GET', '/timetable/week', _one(WeekPage.fromJson), query: {by: id, ..._day(day)});

  // ---------- when a class meets ----------
  Future<ClassTimes> times(int offeringId) =>
      _call('GET', '/admin/offerings/$offeringId/times', _one(ClassTimes.fromJson));
  Future<void> saveTimes(int offeringId, Map<String, dynamic> body) =>
      _call('PUT', '/admin/offerings/$offeringId/times', (_) {}, body: body);
  Future<List<ClassHour>> hours() => _call('GET', '/admin/class-hours', _all(ClassHour.fromJson));
  Future<void> saveHours(List<ClassHour> hours) => _call(
    'PUT',
    '/admin/class-hours',
    (_) {},
    body: {
      'hours': [
        for (final h in hours) {'id': h.id, 'shift': h.shift, 'start': h.start, 'end': h.end},
      ],
    },
  );

  // ---------- Class control ----------
  Future<ControlDay> control(DateTime? day) =>
      _call('GET', '/class-control', _one(ControlDay.fromJson), query: _day(day));
  Future<ControlRecord> record({int? before}) =>
      _call('GET', '/class-control/record', _one(ControlRecord.fromJson), query: {'before': ?before});

  static List<Map<String, Object>> _keys(List<Meeting> classes) => [for (final m in classes) m.asked];
  Future<List<FreeDay>> freeDays(List<Meeting> classes, String? start) => _call(
    'POST',
    '/class-control/free-days',
    _all(FreeDay.fromJson),
    body: {'classes': _keys(classes), 'start': start},
  );
  Future<List<FreeTeacher>> freeTeachers(List<Meeting> classes) =>
      _call('POST', '/class-control/free-teachers', _all(FreeTeacher.fromJson), body: {'classes': _keys(classes)});

  /// [decision]: kind, to_day, start, end, room, teacher_id, reason.
  Future<DecisionCheck> check(List<Meeting> classes, Map<String, Object?> decision) => _call(
    'POST',
    '/class-control/preview',
    _one(DecisionCheck.fromJson),
    body: {'classes': _keys(classes), ...decision},
  );

  /// How many people got a notification.
  Future<int> decide(List<Meeting> classes, Map<String, Object?> decision, {required bool anyway}) => _call(
    'POST',
    '/class-control',
    (b) => (b as Map)['told'] as int,
    body: {'classes': _keys(classes), ...decision, 'anyway': anyway},
  );

  Future<DecisionCheck> checkBack(int id, List<int> changes, String? reason) => _call(
    'POST',
    '/class-control/$id/preview-back',
    _one(DecisionCheck.fromJson),
    body: {'changes': changes, 'reason': reason},
  );
  Future<int> takeBack(int id, List<int> changes, String? reason, {required bool anyway}) => _call(
    'POST',
    '/class-control/$id/take-back',
    (b) => (b as Map)['told'] as int,
    body: {'changes': changes, 'reason': reason, 'anyway': anyway},
  );
}
