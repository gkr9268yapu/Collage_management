import 'package:dio/dio.dart';

import '../core/api_client.dart';
import 'admin_models.dart';
import 'employee_models.dart';

/// Employees and their leave (Stage 16). The server checks on every call who may see and do what.
class EmployeeRepository {
  EmployeeRepository(this._api);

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

  static T Function(dynamic) _one<T>(T Function(Map<String, dynamic>) read) =>
      (b) => read(b as Map<String, dynamic>);
  static List<T> Function(dynamic) _all<T>(T Function(Map<String, dynamic>) read) =>
      (b) => [for (final x in b as List) read(x as Map<String, dynamic>)];

  // ---------- my own ----------
  Future<MyWork> myWork() => _call('GET', '/me/employee', _one(MyWork.new));
  Future<void> changeMine(Map<String, String?> details) =>
      _call('PUT', '/me/employee', (_) {}, body: {'details': details});
  Future<LeaveList> myLeave() => _call('GET', '/me/leave', _one(LeaveList.new));
  Future<void> takeBack(int id) => _call('POST', '/me/leave/$id/take-back', (_) {});

  // ---------- employees ----------
  /// [show]: working, missing, left or all.
  Future<EmployeesPage> employees({
    bool? teachers,
    String search = '',
    int? departmentId,
    bool? partTime,
    String show = 'working',
    int offset = 0,
  }) => _call(
    'GET',
    '/employees',
    _one(employeesPage),
    query: {
      if (teachers != null) 'kind': teachers ? 'teacher' : 'other',
      if (search.isNotEmpty) 'search': search,
      'department_id': ?departmentId,
      'part_time': ?partTime,
      'show': show,
      'limit': pageSize,
      'offset': offset,
    },
  );
  Future<EmployeeChoices> choices() => _call('GET', '/employees/choices', _one(EmployeeChoices.new));
  Future<EmployeeFull> employee(int id) => _call('GET', '/employees/$id', _one(EmployeeFull.new));

  Future<NewAccount> add(Map<String, Object?> body) => _call(
    'POST',
    '/employees',
    (b) => NewAccount.fromJson({...b as Map<String, dynamic>, ...b['employee'] as Map<String, dynamic>}),
    body: body,
  );

  /// Only what changes.
  Future<void> change(int id, Map<String, Object?> body) => _call('PATCH', '/employees/$id', (_) {}, body: body);
  Future<TemporaryPassword> newPassword(int id) => _call(
    'POST',
    '/employees/$id/new-password',
    (b) => (password: (b as Map<String, dynamic>)['temporary_password'] as String, validUntil: validUntilFromJson(b)),
  );

  /// Before "Left the college": the classes that need another teacher.
  Future<({bool closesNow, List<Offering> classes})> leaving(int id, DateTime lastDay) => _call(
    'GET',
    '/employees/$id/leaving',
    (b) =>
        (closesNow: (b as Map<String, dynamic>)['closes_now'] as bool, classes: _all(Offering.fromJson)(b['classes'])),
    query: {'last_day': ymd(lastDay)},
  );
  Future<void> markLeft(int id, DateTime lastDay, String reason) =>
      _call('POST', '/employees/$id/left', (_) {}, body: {'last_day': ymd(lastDay), 'reason': reason});
  Future<void> bringBack(int id) => _call('POST', '/employees/$id/back', (_) {});

  static FormData _file(PickedCsv f) => FormData.fromMap({'file': MultipartFile.fromBytes(f.bytes, filename: f.name)});
  Future<ImportCheck> checkImport(PickedCsv f) =>
      _call('POST', '/employees/import', _one(ImportCheck.fromJson), body: _file(f), query: {'preview': true});
  Future<List<NewAccount>> import(PickedCsv f) =>
      _call('POST', '/employees/import', (b) => _all(NewAccount.fromJson)((b as Map)['created']), body: _file(f));

  Future<List<Department>> departments() => _call('GET', '/departments', _all(Department.fromJson));
  Future<void> saveDepartments(List<Department> list) => _call(
    'PUT',
    '/departments',
    (_) {},
    body: {
      'departments': [
        for (final d in list) {'id': d.id, 'name': d.name},
      ],
    },
  );

  // ---------- leave ----------
  Future<LeaveList> leaveOf(int employeeId) => _call('GET', '/employees/$employeeId/leave', _one(LeaveList.new));

  /// Counts the days. [employeeId] null = my own leave. Nothing is saved.
  Future<LeaveCount> count(int? employeeId, Map<String, Object?> days) => _call(
    'POST',
    employeeId == null ? '/me/leave/preview' : '/employees/$employeeId/leave/preview',
    _one(LeaveCount.new),
    body: days,
  );

  /// With 'employee_id' HR writes it for somebody, and it goes straight to the approval.
  Future<void> send(Map<String, Object?> body) =>
      _call('POST', body.containsKey('employee_id') ? '/leave' : '/me/leave', (_) {}, body: body);

  Future<LeaveBoard> board() => _call('GET', '/leave', _one(leaveBoard));

  static String _path(bool approvals) => approvals ? '/leave-approvals' : '/leave';

  /// HR has only the answered ones as a list.
  Future<List<Leave>> leaves({required bool approvals, required bool answered, String search = '', int offset = 0}) =>
      _call(
        'GET',
        approvals ? '/leave-approvals' : '/leave/answered',
        _all(Leave.new),
        query: {
          if (approvals) 'answered': answered,
          if (search.isNotEmpty) 'search': search,
          'limit': pageSize,
          'offset': offset,
        },
      );
  Future<Leave> leave(int id, {required bool approvals}) => _call('GET', '${_path(approvals)}/$id', _one(Leave.new));

  /// HR has checked it.
  Future<void> sendOn(int id, {String? kind, String? extraReason, String? note}) =>
      _call('POST', '/leave/$id/send', (_) {}, body: {'kind': kind, 'extra_reason': extraReason, 'note': note});

  Future<void> decide(int id, {required bool approve, String? answer}) =>
      _call('POST', '/leave-approvals/$id/decision', (_) {}, body: {'approve': approve, 'answer': answer});

  /// HR: not for approval yet. The founder or management: the answer goes back.
  Future<void> undo(int id, {required bool approvals}) => _call('POST', '${_path(approvals)}/$id/undo', (_) {});
  Future<void> correctDays(int id, Map<String, Object?> days) =>
      _call('POST', '/leave-approvals/$id/days', (_) {}, body: days);

  /// Teachers on leave whose classes nobody takes yet.
  Future<List<AwayTeacher>> toFill() => _call('GET', '/class-control/leaves', _all(AwayTeacher.new));
}
