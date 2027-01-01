import 'package:dio/dio.dart';

import '../core/api_client.dart';
import 'admin_models.dart';
import 'office_models.dart';
import 'report_models.dart';
import 'resource_models.dart' show MaterialReport, ResourceNumbers;

/// Calls of the office pages: People and access, and Change history. The server checks on every call that
/// this person has the level for it (403 otherwise).
class OfficeRepository {
  OfficeRepository(this._api);

  static const pageSize = 50;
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

  // ---------- People and access ----------
  Future<AccessPage> access() => _call('GET', '/access', (b) => AccessPage.fromJson(b as Map<String, dynamic>));

  Future<NewAccount> addPerson(String fullName, String jobTitle) => _call(
    'POST',
    '/access/people',
    (b) => NewAccount.fromJson({...b as Map<String, dynamic>, ...b['person'] as Map<String, dynamic>}),
    body: {'full_name': fullName, 'job_title': jobTitle},
  );

  Future<void> changePerson(int id, String fullName, String jobTitle) =>
      _call('PUT', '/access/people/$id', (_) {}, body: {'full_name': fullName, 'job_title': jobTitle});

  /// [headOf]: the program and the ticks, only with the level head.
  Future<void> setAccess(
    int id, {
    required Set<String> levels,
    required Set<String> rights,
    ({int programId, Set<String> may})? headOf,
  }) => _call(
    'PUT',
    '/access/people/$id/levels',
    (_) {},
    body: {
      'levels': levels.toList(),
      'rights': rights.toList(),
      'head': headOf == null ? null : {'program_id': headOf.programId, 'may': headOf.may.toList()},
    },
  );

  Future<({String password, DateTime? validUntil})> newPassword(int id) => _call(
    'POST',
    '/access/people/$id/reset-password',
    (b) => (password: (b as Map<String, dynamic>)['temporary_password'] as String, validUntil: validUntilFromJson(b)),
  );

  /// Lost email and lost backup codes: the next login asks for an email address again.
  Future<void> clearEmailStep(int id) => _call('POST', '/access/people/$id/clear-email-step', (_) {});

  Future<void> setLogin(int id, {required bool on}) =>
      _call('PATCH', '/access/people/$id/active', (_) {}, body: {'is_active': on});

  Future<void> chooseAnswers({required bool onlyManagement}) =>
      _call('PUT', '/access/answers', (_) {}, body: {'answered_by': onlyManagement ? 'management' : 'both'});

  // ---------- Change history ----------
  /// [area]: 'office' or 'classes'. [offeringId]: only the work in this class.
  Future<List<Change>> changes({
    String search = '',
    String? kind,
    DateTime? first,
    DateTime? last,
    String? area,
    int? offeringId,
    int offset = 0,
  }) => _call(
    'GET',
    '/changes',
    (b) => [for (final c in b as List) Change.fromJson(c as Map<String, dynamic>)],
    query: {
      if (search.isNotEmpty) 'search': search,
      'kind': ?kind,
      if (first != null) 'first': _day(first),
      if (last != null) 'last': _day(last),
      'area': ?area,
      'offering_id': ?offeringId,
      'limit': pageSize,
      'offset': offset,
    },
  );

  // ---------- Reports ----------
  /// Without a session: the running one, or the last one.
  Future<Report> report({int? sessionId, int? programId}) => _call(
    'GET',
    '/reports',
    (b) => Report.fromJson(b as Map<String, dynamic>),
    query: {'session_id': ?sessionId, 'program_id': ?programId},
  );

  /// The tab Admission. Without a session: the next one that people apply for.
  Future<AdmissionReport> admissionReport({int? sessionId, int? programId}) => _call(
    'GET',
    '/reports/admission',
    (b) => AdmissionReport.fromJson(b as Map<String, dynamic>),
    query: {'session_id': ?sessionId, 'program_id': ?programId},
  );

  /// The tab Study material, for the admin and the founder. Without a session: the running one, or the last one.
  Future<MaterialReport> materialReport({int? sessionId}) => _call(
    'GET',
    '/reports/material',
    (b) => MaterialReport.fromJson(b as Map<String, dynamic>),
    query: {'session_id': ?sessionId},
  );

  /// The documents and links of one class, with their numbers.
  Future<List<ResourceNumbers>> classMaterial(int offeringId) => _call(
    'GET',
    '/reports/material/$offeringId',
    (b) => [for (final r in b as List) ResourceNumbers.fromJson(r as Map<String, dynamic>)],
  );

  Future<ChangeDetail> change(int id) =>
      _call('GET', '/changes/$id', (b) => ChangeDetail.fromJson(b as Map<String, dynamic>));

  Future<void> revert(int id, String reason) => _call('POST', '/changes/$id/revert', (_) {}, body: {'reason': reason});

  static String _day(DateTime d) =>
      '${d.year}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';
}
