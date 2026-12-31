/// Everybody who works at the college, and their leave (Stage 16), as the server sends them
/// (see backend/app/schemas/employees.py and leave.py).
library;

import 'admin_models.dart' show Offering;
import 'attendance_models.dart' show dayMonth, hm, niceDate, shortDay, timeText;
import 'grade_models.dart' show num2;
import 'models.dart' show Brief, parseUtc;
import 'student_details.dart';
import 'timetable_models.dart' show Meeting;

DateTime? _date(Object? v) => v == null ? null : DateTime.parse(v as String);
DateTime? _time(Object? v) => v == null ? null : parseUtc(v as String);
double _num(Object? v) => (v as num? ?? 0).toDouble();
List<T> _list<T>(Object? v, T Function(Map<String, dynamic>) read) => [
  for (final x in v as List? ?? const []) read(x as Map<String, dynamic>),
];

// ---------- employees ----------
/// Somebody as in a list: with the photo.
class Who {
  const Who(this.id, this.loginId, this.fullName, this.photoId);
  final int id;
  final String loginId;
  final String fullName;
  final int? photoId;
  factory Who.fromJson(Map<String, dynamic> j) =>
      Who(j['id'] as int, j['login_id'] as String, j['full_name'] as String, j['photo_id'] as int?);
}

String? workTime(bool? partTime) => switch (partTime) {
  null => null,
  true => 'Part time',
  false => 'Full time',
};

/// "Sun to Fri", "Mon, Wed": the days in the order of the week here, Sunday first.
String weekdaysText(List<int> days) {
  const names = ['Sun', 'Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat'];
  final at = [for (final d in days) d % 7]..sort();
  final inRow = at.length > 2 && at.last - at.first == at.length - 1;
  return inRow ? '${names[at.first]} to ${names[at.last]}' : at.map((i) => names[i]).join(', ');
}

class Employee {
  Employee(Map<String, dynamic> j)
    : who = Who.fromJson(j),
      isTeacher = j['kind'] == 'teacher',
      position = j['position'] as String?,
      department = j['department'] as String?,
      program = j['program'] as String?,
      partTime = j['part_time'] as bool?,
      state = j['state'] as String,
      lastDay = _date(j['last_day']),
      isActive = j['is_active'] as bool,
      waitsForLogin = j['waits_for_login'] as bool,
      missing = (j['missing'] as List).cast<String>();

  final Who who;
  final bool isTeacher;
  final String? position;
  final String? department;
  final String? program; // the code, of a teacher
  final bool? partTime; // null = not written yet
  final String state; // working / leaving / left
  final DateTime? lastDay;
  final bool isActive;
  final bool waitsForLogin;
  final List<String> missing; // details that nobody has written yet

  bool get left => state == 'left';

  /// "Lecturer, BIT, part time"
  String get about => [
    position ?? (isTeacher ? 'Teacher' : null),
    program ?? department,
    workTime(partTime)?.toLowerCase(),
  ].nonNulls.join(', ');
}

typedef EmployeesPage = ({List<Employee> employees, int teachers, int others, int missing});
EmployeesPage employeesPage(Map<String, dynamic> j) => (
  employees: _list(j['employees'], Employee.new),
  teachers: j['teachers'] as int,
  others: j['others'] as int,
  missing: j['missing'] as int,
);

/// The page of one employee.
class EmployeeFull extends Employee {
  EmployeeFull(super.j)
    : details = detailGroups(j['details']),
      departmentId = j['department_id'] as int?,
      programId = j['program_id'] as int?,
      weekdays = (j['weekdays'] as List?)?.cast<int>(),
      usualWeekdays = (j['usual_weekdays'] as List).cast<int>(),
      workStart = j['work_start'] == null ? null : hm(j['work_start']),
      workEnd = j['work_end'] == null ? null : hm(j['work_end']),
      usualStart = hm(j['usual_start']),
      usualEnd = hm(j['usual_end']),
      firstDay = _date(j['first_day']),
      paidDays = (j['paid_days'] as num?)?.toDouble(),
      collegePaidDays = _num(j['college_paid_days']),
      leftReason = j['left_reason'] as String?,
      classes = _list(j['classes'], Offering.fromJson),
      tabs = (j['tabs'] as List).cast<String>(),
      mayChange = j['may_change'] as bool,
      whyNotLeave = j['why_not_leave'] as String?,
      mayGivePassword = j['may_give_password'] as bool;

  final List<DetailGroup> details;
  final int? departmentId;
  final int? programId;
  final List<int>? weekdays; // null = the class days of the college
  final List<int> usualWeekdays;
  final String? workStart, workEnd; // "07:00"; null = the hours of the college
  final String usualStart, usualEnd;
  final DateTime? firstDay;
  final double? paidDays; // null = as for everybody
  final double collegePaidDays;
  final String? leftReason;
  final List<Offering> classes;
  final List<String> tabs; // overview, timetable, times, leave: what I may open
  final bool mayChange;
  final String? whyNotLeave;
  final bool mayGivePassword;
}

class Department {
  const Department(this.id, this.name, [this.people = 0]);
  final int? id; // null = a new one
  final String name;
  final int people;
  factory Department.fromJson(Map<String, dynamic> j) =>
      Department(j['id'] as int, j['name'] as String, j['people'] as int? ?? 0);
}

/// What the form of an employee offers.
class EmployeeChoices {
  EmployeeChoices(Map<String, dynamic> j)
    : departments = _list(j['departments'], Department.fromJson),
      programs = _list(j['programs'], Brief.fromJson),
      usualWeekdays = (j['usual_weekdays'] as List).cast<int>(),
      usualStart = hm(j['usual_start']),
      usualEnd = hm(j['usual_end']),
      details = detailGroups(j['details']),
      collegePaidDays = _num(j['college_paid_days']);
  final List<Department> departments;
  final List<Brief> programs;
  final List<int> usualWeekdays;
  final String usualStart, usualEnd; // the work hours of the college
  final List<DetailGroup> details; // empty boxes
  final double collegePaidDays;
}

/// What the college knows about me.
class MyWork {
  MyWork(Map<String, dynamic> j)
    : details = detailGroups(j['details']),
      mayChange = (j['may_change'] as List).cast<String>(),
      position = j['position'] as String?,
      department = j['department'] as String?,
      program = j['program'] as String?,
      partTime = j['part_time'] as bool?,
      weekdays = (j['weekdays'] as List).cast<int>(),
      hours = timeText(j['work_start'], j['work_end']),
      firstDay = _date(j['first_day']),
      lastDay = _date(j['last_day']);
  final List<DetailGroup> details;
  final List<String> mayChange; // the keys of the details that I change myself
  final String? position;
  final String? department;
  final String? program;
  final bool? partTime;
  final List<int> weekdays;
  final String hours; // "10:00 to 17:00"
  final DateTime? firstDay;
  final DateTime? lastDay;

  /// Only the boxes that I may change.
  List<DetailGroup> get mine => [
    for (final g in details)
      if (g.fields.any((f) => mayChange.contains(f.key)))
        DetailGroup(
          key: g.key,
          title: g.title,
          fields: [
            for (final f in g.fields)
              if (mayChange.contains(f.key)) f,
          ],
        ),
  ];
}

// ---------- leave ----------
const leaveKinds = {'paid': 'Paid leave', 'sick': 'Paid sick leave', 'unpaid': 'Leave with deduction'};
const _statuses = {
  'waiting': 'With HR',
  'sent': 'Waiting for approval',
  'approved': 'Approved',
  'refused': 'Refused',
  'taken_back': 'Taken back',
};

String leaveDays(double n) => n == 0 ? 'Not a working day' : '${num2(n)} leave ${n == 1 || n == 0.5 ? 'day' : 'days'}';

/// "7 Jan to Mon 11 Jan 2027", "Thu 7 Jan 2027, first half". [short]: without the year.
String leaveDates(DateTime first, DateTime last, String part, {bool short = false}) {
  final end = short ? shortDay(last) : niceDate(last);
  final half = switch (part) {
    'first' => ', first half',
    'second' => ', second half',
    _ => '',
  };
  return first == last ? '$end$half' : '${dayMonth(first)} to $end';
}

/// How many days of each kind.
class LeaveSum {
  const LeaveSum(this.paid, this.sick, this.unpaid);
  final double paid, sick, unpaid;
  factory LeaveSum.fromJson(Map<String, dynamic> j) => LeaveSum(_num(j['paid']), _num(j['sick']), _num(j['unpaid']));

  List<String> get _parts => [
    if (paid > 0) '${num2(paid)} paid',
    if (sick > 0) '${num2(sick)} paid as sick days',
    if (unpaid > 0) '${num2(unpaid)} with deduction',
  ];
  bool get mixed => _parts.length > 1;

  /// "2.5 paid, 1.5 with deduction"
  String get text => _parts.join(', ');
}

/// One leave year.
class LeaveBalance {
  LeaveBalance(Map<String, dynamic> j)
    : first = _date(j['first'])!,
      last = _date(j['last'])!,
      paid = _num(j['paid']),
      paidUsed = _num(j['paid_used']),
      paidWaiting = _num(j['paid_waiting']),
      paidLeft = _num(j['paid_left']),
      sick = _num(j['sick']),
      sickLeft = _num(j['sick_left']),
      unpaid = _num(j['unpaid']);
  final DateTime first, last;
  final double paid, paidUsed, paidWaiting, paidLeft;
  final double sick, sickLeft; // sick 0 = sick days are part of the paid days
  final double unpaid;
}

/// What happens when this kind is chosen.
class LeavePlan {
  LeavePlan(Map<String, dynamic> j)
    : kind = j['kind'] as String,
      days = LeaveSum.fromJson(j['days'] as Map<String, dynamic>),
      enough = j['enough'] as bool;
  final String kind;
  final LeaveSum days;
  final bool enough;

  /// No paid day is left at all.
  bool get none => days.paid + days.sick == 0;
}

/// The server counts the days before they are sent.
class LeaveCount {
  LeaveCount(Map<String, dynamic> j)
    : days = _num(j['days']),
      plans = _list(j['plans'], LeavePlan.new),
      classes = j['classes'] as int,
      late = j['late'] as bool,
      problem = j['problem'] as String?;
  final double days;
  final List<LeavePlan> plans; // empty for part time
  final int classes;
  final bool late;
  final String? problem;
}

/// A class of the teacher on these days.
class LeaveClass {
  LeaveClass(Map<String, dynamic> j)
    : name = '${j['subject']}, ${j['section']}',
      day = _date(j['day'])!,
      time = timeText(j['start'], j['end']),
      substitute = j['substitute'] as String?;
  final String name;
  final DateTime day;
  final String time;
  final String? substitute;
}

class Leave {
  Leave(Map<String, dynamic> j)
    : id = j['id'] as int,
      employee = Who.fromJson(j['employee'] as Map<String, dynamic>),
      isTeacher = j['employee_kind'] == 'teacher',
      position = j['position'] as String?,
      partTime = j['part_time'] as bool,
      status = j['status'] as String,
      askedKind = j['asked_kind'] as String?,
      kind = j['kind'] as String?,
      firstDay = _date(j['first_day'])!,
      lastDay = _date(j['last_day'])!,
      part = j['part'] as String,
      days = _num(j['days']),
      split = LeaveSum.fromJson(j['split'] as Map<String, dynamic>),
      reason = j['reason'] as String,
      sentLate = j['sent_late'] as bool,
      askedAt = _time(j['asked_at'])!,
      askedBy = j['asked_by'] as String?,
      extraReason = j['extra_reason'] as String?,
      note = j['note'] as String?,
      checkedBy = j['checked_by'] as String?,
      checkedAt = _time(j['checked_at']),
      answer = j['answer'] as String?,
      answeredBy = j['answered_by'] as String?,
      answeredAt = _time(j['answered_at']),
      mayTakeBack = j['may_take_back'] as bool? ?? false,
      mayCheck = j['may_check'] as bool? ?? false,
      mayUndoCheck = j['may_undo_check'] as bool? ?? false,
      mayAnswer = j['may_answer'] as bool? ?? false,
      whyNotAnswer = j['why_not_answer'] as String?,
      mayUndoAnswer = j['may_undo_answer'] as bool? ?? false,
      balances = _list(j['balances'], LeaveBalance.new),
      plans = _list(j['plans'], LeavePlan.new),
      classes = _list(j['classes'], LeaveClass.new);

  final int id;
  final Who employee;
  final bool isTeacher;
  final String? position;
  final bool partTime;
  final String status; // waiting / sent / approved / refused / taken_back
  final String? askedKind, kind; // paid / sick / unpaid; null for part time
  final DateTime firstDay, lastDay;
  final String part; // day / first / second
  final double days;
  final LeaveSum split;
  final String reason;
  final bool sentLate;
  final DateTime askedAt;
  final String? askedBy; // HR, when not the employee asked
  final String? extraReason, note, checkedBy;
  final DateTime? checkedAt;
  final String? answer, answeredBy;
  final DateTime? answeredAt;
  final bool mayTakeBack, mayCheck, mayUndoCheck, mayAnswer, mayUndoAnswer;
  final String? whyNotAnswer;

  /// Only of one opened leave.
  final List<LeaveBalance> balances;
  final List<LeavePlan> plans;
  final List<LeaveClass> classes;

  String get statusText => _statuses[status] ?? status;
  String get dates => leaveDates(firstDay, lastDay, part);
  String get shortDates => leaveDates(firstDay, lastDay, part, short: true);
  String get daysText => leaveDays(days);
  String get about => [position, partTime ? 'part time' : 'full time'].nonNulls.join(', ');

  /// The kind as in the list. Part time has none.
  String get kindText => partTime
      ? 'Paid per class'
      : split.mixed
      ? split.text
      : leaveKinds[kind ?? askedKind] ?? '–';
}

typedef LeaveBoard = ({List<Leave> check, List<Leave> now, List<Leave> coming, List<Leave> sent});
LeaveBoard leaveBoard(Map<String, dynamic> j) => (
  check: _list(j['check'], Leave.new),
  now: _list(j['now'], Leave.new),
  coming: _list(j['coming'], Leave.new),
  sent: _list(j['sent'], Leave.new),
);

/// My own leave, or the leave of one employee.
class LeaveList {
  LeaveList(Map<String, dynamic> j)
    : partTime = j['part_time'] as bool,
      balance = j['balance'] == null ? null : LeaveBalance(j['balance'] as Map<String, dynamic>),
      leaves = _list(j['leaves'], Leave.new),
      whyNotAsk = j['why_not_ask'] as String?;
  final bool partTime;
  final LeaveBalance? balance; // null for part time
  final List<Leave> leaves;
  final String? whyNotAsk;
}

/// A teacher on leave, and the classes that nobody takes yet. Without the reason.
class AwayTeacher {
  AwayTeacher(Map<String, dynamic> j)
    : leaveId = j['leave_id'] as int,
      teacher = Who.fromJson(j['teacher'] as Map<String, dynamic>),
      part = j['part'] as String,
      confirmed = j['confirmed'] as bool,
      classes = _list(j['classes'], Meeting.fromJson);
  final int leaveId;
  final Who teacher;
  final String part;
  final bool confirmed; // false: nobody has approved it yet
  final List<Meeting> classes;
}
