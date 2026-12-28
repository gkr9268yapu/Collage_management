/// Requests of students as the server sends them (see backend/app/schemas/requests.py).
library;

import 'assignment_models.dart' show FileInfo;
import 'attendance_models.dart' show dayMonth, niceDate;
import 'models.dart';

const _kinds = {'leave': 'Leave', 'section_change': 'Section change', 'study_break': 'Study break'};
const _statuses = {
  'waiting': 'Waiting',
  'with_office': 'Waiting',
  'approved': 'Approved',
  'refused': 'Refused',
  'taken_back': 'Taken back',
};

/// Who asks. Only the admin gets this.
class RequestStudent {
  const RequestStudent(this.id, this.loginId, this.fullName, this.program, this.section, this.status);
  final int id;
  final String loginId;
  final String fullName;
  final String program;
  final String? section;
  final String status; // studying / dropped_out / passed_out

  factory RequestStudent.fromJson(Map<String, dynamic> j) => RequestStudent(
    j['id'] as int,
    j['login_id'] as String,
    j['full_name'] as String,
    j['program'] as String,
    j['section'] as String?,
    j['study_status'] as String? ?? 'studying',
  );

  /// "115472, BIT-N"
  String get about => '$loginId, $program${section == null ? '' : '-$section'}';
}

class StudentRequest {
  const StudentRequest({
    required this.id,
    required this.kind,
    required this.status,
    required this.reason,
    required this.firstDay,
    required this.lastDay,
    required this.wholeDays,
    required this.classes,
    required this.sentAt,
    required this.sentLate,
    this.file,
    this.answer,
    this.answeredAt,
    this.student,
    this.answeredBy,
    this.changeId,
  });

  final int id;
  final String kind; // leave / section_change / study_break
  final String status; // waiting / with_office / approved / refused / taken_back
  final String reason;
  final DateTime firstDay;
  final DateTime lastDay;
  final bool wholeDays;
  final List<String> classes; // only when not whole days
  final DateTime sentAt;
  final bool sentLate;
  final FileInfo? file;
  final String? answer;
  final DateTime? answeredAt;
  final RequestStudent? student;
  final String? answeredBy;
  final int? changeId; // the line of the change history with the answer: there it is reverted

  factory StudentRequest.fromJson(Map<String, dynamic> j) => StudentRequest(
    id: j['id'] as int,
    kind: j['kind'] as String,
    status: j['status'] as String,
    reason: j['reason'] as String,
    firstDay: DateTime.parse(j['first_day'] as String),
    lastDay: DateTime.parse(j['last_day'] as String),
    wholeDays: j['whole_days'] as bool,
    classes: [for (final c in j['classes'] as List) (c as Map)['subject'] as String],
    sentAt: parseUtc(j['sent_at'] as String),
    sentLate: j['sent_late'] as bool,
    file: j['file'] == null ? null : FileInfo.fromJson(j['file'] as Map<String, dynamic>),
    answer: j['answer'] as String?,
    answeredAt: j['answered_at'] == null ? null : parseUtc(j['answered_at'] as String),
    student: j['student'] == null ? null : RequestStudent.fromJson(j['student'] as Map<String, dynamic>),
    answeredBy: j['answered_by'] as String?,
    changeId: j['change_id'] as int?,
  );

  bool get waiting => status == 'waiting';
  String get kindText => _kinds[kind] ?? kind;
  String get statusText => _statuses[status] ?? status;

  /// "Mon 4 Jan 2027" or "4 Jan to Wed 6 Jan 2027"
  String get daysText => firstDay == lastDay ? niceDate(firstDay) : '${dayMonth(firstDay)} to ${niceDate(lastDay)}';
  String get classesText => !wholeDays
      ? 'Only ${classes.join(', ')}'
      : firstDay == lastDay
      ? 'The whole day'
      : 'All classes of these days';
}

class MyRequests {
  const MyRequests(this.requests, this.today, this.earliest);
  final List<StudentRequest> requests; // newest first
  final DateTime today;
  final DateTime earliest; // the first day a leave can be asked for

  factory MyRequests.fromJson(Map<String, dynamic> j) => MyRequests(
    [for (final r in j['requests'] as List) StudentRequest.fromJson(r as Map<String, dynamic>)],
    DateTime.parse(j['today'] as String),
    DateTime.parse(j['earliest'] as String),
  );
}

/// One of my classes on a day, to choose from.
typedef DayClass = ({int offeringId, String subject, String section, bool taken});
