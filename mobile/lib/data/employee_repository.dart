import 'package:dio/dio.dart';

import '../core/api_client.dart';
import 'admin_models.dart';
import 'employee_models.dart';
import 'salary_models.dart';
import 'time_models.dart';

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

  // ---------- arrival times (Stage 17) ----------
  /// What the QR code at the door says. The first scan of a day is the arrival, the last one the leaving time.
  Future<ScanResult> scan(String code) => _call('POST', '/me/scan', _one(ScanResult.new), body: {'code': code});

  static Map<String, dynamic> _month(DateTime? month) => {if (month != null) 'month': ymd(month)};
  Future<MonthTimes> myTimes(DateTime? month) => _call('GET', '/me/times', _one(MonthTimes.new), query: _month(month));
  Future<void> askTime(Map<String, Object?> body) => _call('POST', '/me/times/requests', (_) {}, body: body);
  Future<void> takeTimeBack(int id) => _call('POST', '/me/times/requests/$id/take-back', (_) {});

  Future<TodayPage> today() => _call('GET', '/times/today', _one(todayPage));
  Future<MissingPage> missing(DateTime? month) =>
      _call('GET', '/times/missing', _one(MissingPage.new), query: _month(month));
  Future<MonthTimes> timesOf(int id, DateTime? month) =>
      _call('GET', '/employees/$id/times', _one(MonthTimes.new), query: _month(month));

  /// The times of a day, or 'absent': true.
  Future<void> correctTime(int id, DateTime day, Map<String, Object?> body) =>
      _call('PUT', '/employees/$id/times/${ymd(day)}', (_) {}, body: body);
  Future<void> undoTime(int id, DateTime day) => _call('POST', '/employees/$id/times/${ymd(day)}/undo', (_) {});

  /// The next scan is remembered as the usual phone.
  Future<void> forgetPhone(int id) => _call('DELETE', '/employees/$id/phone', (_) {});
  Future<void> answerTime(int id, {required bool accept, String? answer}) =>
      _call('POST', '/time-requests/$id/answer', (_) {}, body: {'accept': accept, 'answer': answer});

  /// Refused by mistake: it waits for an answer again.
  Future<void> reopenTime(int id) => _call('POST', '/time-requests/$id/reopen', (_) {});

  static Map<String, Object?> _class(MissingClass c) => {'offering_id': c.offeringId, 'for_day': ymd(c.forDay)};
  Future<void> confirmTaught(EmptyClass c, int teacherId, String reason) =>
      _call('POST', '/classes-taught', (_) {}, body: {..._class(c), 'teacher_id': teacherId, 'reason': reason});
  Future<void> undoTaught(EmptyClass c) => _call('POST', '/classes-taught/undo', (_) {}, body: _class(c));

  // ---------- salary (Stage 18) ----------
  Future<List<int>> _bytes(String path) async {
    try {
      final r = await _api.dio.get<List<int>>(path, options: Options(responseType: ResponseType.bytes));
      return r.data!;
    } on DioException catch (e) {
      throw ApiException.from(e);
    }
  }

  static List<int> _slips(Iterable<SalaryPerson> people) => [for (final p in people) p.slipId!];

  Future<MySalary> mySalaries() => _call('GET', '/me/salary', _one(mySalary));
  Future<List<int>> mySlip(int id) => _bytes('/me/salary/$id/pdf');
  Future<void> askSalary(int id, String question) =>
      _call('POST', '/me/salary/$id/questions', (_) {}, body: {'question': question});
  Future<void> dropQuestion(int id) => _call('DELETE', '/me/salary/questions/$id', (_) {});

  /// HR, and who only looks. Null = the month before this one.
  Future<SalaryMonth> salaries(DateTime? month) =>
      _call('GET', '/salaries', _one(SalaryMonth.new), query: _month(month));
  Future<List<SalaryAsked>> salaryQuestions({required bool answered}) =>
      _call('GET', '/salaries/questions', _all(SalaryAsked.new), query: {'answered': answered, 'limit': 100});
  Future<List<int>> slip(int id) => _bytes('/salaries/$id/pdf');

  /// The total is what the page shows: when the numbers changed in between, the server says so.
  Future<void> sendSalaries(DateTime month, List<SalaryPerson> people, {bool anyway = false}) => _call(
    'POST',
    '/salaries/send',
    (_) {},
    body: {
      'month': monthKey(month),
      'user_ids': [for (final p in people) p.who.id],
      'total': together(people),
      if (anyway) 'anyway': true,
    },
  );
  Future<void> takeSalariesBack(List<SalaryPerson> people) =>
      _call('POST', '/salaries/take-back', (_) {}, body: {'slip_ids': _slips(people)});
  Future<void> salariesPaid(List<SalaryPerson> people, DateTime on) =>
      _call('POST', '/salaries/paid', (_) {}, body: {'slip_ids': _slips(people), 'paid_on': ymd(on)});
  Future<void> undoPaid(SalaryPerson p, String reason) => _call(
    'POST',
    '/salaries/paid/undo',
    (_) {},
    body: {
      'slip_ids': [p.slipId],
      'reason': reason,
    },
  );
  Future<void> answerSalary(int questionId, String answer) =>
      _call('POST', '/salaries/questions/$questionId/answer', (_) {}, body: {'answer': answer});
  Future<void> chooseTeacher(SalaryChoice c, int teacherId) => _call(
    'POST',
    '/salaries/teacher',
    (_) {},
    body: {'offering_id': c.offeringId, 'for_day': ymd(c.forDay), 'teacher_id': teacherId},
  );

  Future<EmployeeSalary> salaryOf(int id) => _call('GET', '/employees/$id/salary', _one(EmployeeSalary.new));
  Future<void> saveAmount(int id, Map<String, Object?> body) =>
      _call('PUT', '/employees/$id/salary', (_) {}, body: body);
  Future<void> deleteAmount(int id, int termId) => _call('DELETE', '/employees/$id/salary/$termId', (_) {});
  Future<void> addLine(Map<String, Object?> body) => _call('POST', '/salaries/lines', (_) {}, body: body);
  Future<void> changeLine(int id, Map<String, Object?> body) =>
      _call('PATCH', '/salaries/lines/$id', (_) {}, body: body);
  Future<void> deleteLine(int id) => _call('DELETE', '/salaries/lines/$id', (_) {});
  Future<void> saveAccount(int id, Map<String, String> body) =>
      _call('PUT', '/employees/$id/bank-account', (_) {}, body: body);
  Future<void> deleteAccount(int id) => _call('DELETE', '/employees/$id/bank-account', (_) {});

  /// The founder, or management with this tick.
  Future<List<SalaryMonth>> salaryApprovals({required bool answered}) =>
      _call('GET', '/salary-approvals', _all(SalaryMonth.new), query: {'answered': answered});
  Future<void> agreeSalaries(List<SalaryPerson> people) =>
      _call('POST', '/salary-approvals/agree', (_) {}, body: {'slip_ids': _slips(people), 'total': together(people)});
  Future<void> undoAgree(List<SalaryPerson> people) =>
      _call('POST', '/salary-approvals/undo', (_) {}, body: {'slip_ids': _slips(people)});
  Future<void> askHr(int slipId, String question) =>
      _call('POST', '/salary-approvals/$slipId/ask', (_) {}, body: {'question': question});
}
