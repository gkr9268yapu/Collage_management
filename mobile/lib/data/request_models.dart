/// Requests of students as the server sends them (see backend/app/schemas/requests.py).
library;

import 'assignment_models.dart' show FileInfo;
import 'attendance_models.dart' show dayMonth, niceDate;
import 'models.dart';

const _kinds = {
  'leave': 'Leave',
  'section_change': 'Section change',
  'study_break': 'Study break',
  'come_back': 'Coming back',
};

/// What a student can ask for, as a button.
const askNames = {
  'leave': 'Ask for leave',
  'section_change': 'Ask for a section change',
  'study_break': 'Ask for a study break',
  'come_back': 'Ask to come back',
};
const _statuses = {
  'waiting': 'Waiting',
  'with_office': 'With the office',
  'approved': 'Approved',
  'refused': 'Refused',
  'taken_back': 'Taken back',
};

/// Who asks. Only the admin gets this.
class RequestStudent {
  const RequestStudent(this.id, this.loginId, this.fullName, this.program, this.section, this.status, {this.photoId});
  final int id;
  final String loginId;
  final String fullName;
  final String program;
  final String? section;
  final int? photoId;
  final String status; // studying / dropped_out / passed_out / on_break

  factory RequestStudent.fromJson(Map<String, dynamic> j) => RequestStudent(
    j['id'] as int,
    j['login_id'] as String,
    j['full_name'] as String,
    j['program'] as String,
    j['section'] as String?,
    j['study_status'] as String? ?? 'studying',
    photoId: j['photo_id'] as int?,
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
    this.fromSection,
    this.toSection,
    this.toSectionId,
    this.takesEffect,
    this.marksRule,
    this.byOffice = false,
    this.advice,
    this.started = false,
    this.askedBy,
    this.checkedBy,
    this.checkedAt,
    this.breaks,
    this.whyNot,
  });

  final int id;
  final String kind; // leave / section_change / study_break / come_back
  final String status; // waiting / with_office / approved / refused / taken_back
  final String reason;
  final DateTime firstDay; // come_back: the day the student wants to come back
  final DateTime lastDay; // study_break: the day the student wants to come back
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
  final String? fromSection;
  final String? toSection; // null: the student leaves it to the college
  final int? toSectionId;
  final String? takesEffect; // next_session / now
  final String? marksRule; // by_week / attendance_only
  final bool byOffice; // the admin asked for the student
  final String? advice; // what the admin wrote when sending it on
  final bool started; // the section was changed, or the study break has begun
  final String? askedBy;
  final String? checkedBy;
  final DateTime? checkedAt;
  final StudyBreaks? breaks; // the record of the student, beside a study break
  final String? whyNot; // why I can't answer it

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
    fromSection: j['from_section'] as String?,
    toSection: j['to_section'] as String?,
    toSectionId: j['to_section_id'] as int?,
    takesEffect: j['takes_effect'] as String?,
    marksRule: j['marks_rule'] as String?,
    byOffice: j['by_office'] as bool? ?? false,
    advice: j['advice'] as String?,
    started: j['started'] as bool? ?? false,
    askedBy: j['asked_by'] as String?,
    checkedBy: j['checked_by'] as String?,
    checkedAt: j['checked_at'] == null ? null : parseUtc(j['checked_at'] as String),
    breaks: j['breaks'] == null ? null : StudyBreaks.fromJson(j['breaks'] as Map<String, dynamic>),
    whyNot: j['why_not'] as String?,
  );

  /// Still with the admin: the founder and management only see that it came, not the reason or a file.
  factory StudentRequest.coming(Map<String, dynamic> j) => StudentRequest.fromJson({
    ...j,
    'status': 'waiting',
    'reason': '',
    'whole_days': true,
    'classes': const <Object>[],
    'sent_late': false,
  });

  bool get waiting => status == 'waiting';
  bool get withOffice => status == 'with_office';

  /// The admin checks it, then the founder or management answers.
  bool get twoSteps => kind == 'section_change' || kind == 'study_break';

  /// "Mon 4 Jan 2027", "4 Jan to Wed 6 Jan 2027", or "BIT-N to BIT-M"
  String get about => switch (kind) {
    'section_change' => toSection == null ? 'From $fromSection' : '$fromSection to $toSection',
    _ => daysText,
  };
  String get whenText => takesEffect == 'now' ? 'Now, in the middle of the session' : 'From the next session on';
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

/// The card on Home of the founder and of management with this right. The lists are short, the numbers are complete.
class ApprovalsBoard {
  const ApprovalsBoard(
    this.waiting,
    this.waitingTotal,
    this.forOthers,
    this.withAdmin,
    this.withAdminTotal,
    this.answered,
  );
  final List<StudentRequest> waiting; // what I can answer
  final int waitingTotal;
  final int forOthers; // checked too, but somebody else must answer
  final List<StudentRequest> withAdmin;
  final int withAdminTotal;
  final List<StudentRequest> answered; // the last answer first

  factory ApprovalsBoard.fromJson(Map<String, dynamic> j) => ApprovalsBoard(
    [for (final r in j['waiting'] as List) StudentRequest.fromJson(r as Map<String, dynamic>)],
    j['waiting_total'] as int,
    j['for_others'] as int,
    [for (final r in j['with_admin'] as List) StudentRequest.coming(r as Map<String, dynamic>)],
    j['with_admin_total'] as int,
    [for (final r in j['answered'] as List) StudentRequest.fromJson(r as Map<String, dynamic>)],
  );
}

class MyRequests {
  const MyRequests(this.requests, this.today, this.earliest, this.mayAsk, this.sections, this.maxBreakDays);
  final List<StudentRequest> requests; // newest first
  final DateTime today;
  final DateTime earliest; // the first day a leave can be asked for
  final List<String> mayAsk; // the kinds I can ask for now
  final List<Brief> sections; // to choose from for a section change
  final int? maxBreakDays; // null = no limit

  factory MyRequests.fromJson(Map<String, dynamic> j) => MyRequests(
    [for (final r in j['requests'] as List) StudentRequest.fromJson(r as Map<String, dynamic>)],
    DateTime.parse(j['today'] as String),
    DateTime.parse(j['earliest'] as String),
    (j['may_ask'] as List).cast<String>(),
    [for (final s in j['sections'] as List) Brief.fromJson(s as Map<String, dynamic>)],
    j['max_break_days'] as int?,
  );
}

typedef StudyBreak = ({DateTime first, DateTime? backOn, DateTime? ended, bool cameBack, int days});

/// Every study break of a student, and all their days together.
class StudyBreaks {
  const StudyBreaks(this.list, this.days);
  final List<StudyBreak> list; // newest first
  final int days;

  static DateTime? _day(Object? v) => v == null ? null : DateTime.parse(v as String);

  factory StudyBreaks.fromJson(Map<String, dynamic> j) => StudyBreaks([
    for (final b in (j['breaks'] as List).cast<Map<String, dynamic>>())
      (
        first: DateTime.parse(b['first_day'] as String),
        backOn: _day(b['back_on']),
        ended: _day(b['ended_on']),
        cameBack: b['came_back'] as bool,
        days: b['days'] as int,
      ),
  ], j['days'] as int);
}

typedef MovedMark = ({String what, double old, double oldMax, double now, double nowMax});

/// What a section change does with one class of the student.
class SectionMove {
  const SectionMove({
    required this.subject,
    required this.session,
    required this.planned,
    required this.fromSection,
    required this.moves,
    required this.days,
    required this.marks,
    required this.left,
    required this.toType,
  });
  final String subject;
  final String session;
  final bool planned; // it has not started
  final String fromSection;
  final bool moves; // false: the new section does not have this subject
  final int days; // of attendance
  final List<MovedMark> marks;
  final List<String> left; // work that can't go along, and why
  final List<String> toType; // work the new teacher types

  factory SectionMove.fromJson(Map<String, dynamic> j) => SectionMove(
    subject: j['subject'] as String,
    session: j['session'] as String,
    planned: j['planned'] as bool,
    fromSection: j['from_section'] as String,
    moves: j['moves'] as bool,
    days: j['attendance_days'] as int,
    marks: [
      for (final m in (j['marks'] as List).cast<Map<String, dynamic>>())
        (
          what: m['what'] as String,
          old: (m['old'] as num).toDouble(),
          oldMax: (m['old_max'] as num).toDouble(),
          now: (m['new'] as num).toDouble(),
          nowMax: (m['new_max'] as num).toDouble(),
        ),
    ],
    left: (j['left'] as List).cast<String>(),
    toType: (j['to_type'] as List).cast<String>(),
  );
}

class SectionMoves {
  const SectionMoves(this.toSection, this.classes, this.also);
  final String toSection;
  final List<SectionMove> classes;
  final List<String> also; // classes the new section has and the student does not

  factory SectionMoves.fromJson(Map<String, dynamic> j) => SectionMoves(j['to_section'] as String, [
    for (final c in j['classes'] as List) SectionMove.fromJson(c as Map<String, dynamic>),
  ], (j['also'] as List).cast<String>());
}

/// One of my classes on a day, to choose from.
typedef DayClass = ({int offeringId, String subject, String section, bool taken});
