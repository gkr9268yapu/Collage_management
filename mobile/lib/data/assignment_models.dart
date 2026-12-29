/// Assignments, DQ and submissions as the server sends them (backend/app/schemas/assignments.py).
/// Times come in UTC; screens show them in the phone's time.
library;

import 'admin_models.dart' show Correction;
import 'models.dart' show parseUtc;

DateTime? _time(Object? v) => v == null ? null : parseUtc(v as String);
double? _num(Object? v) => v == null ? null : (v as num).toDouble();

enum Kind {
  assignment('assignment', 'Assignment'),
  discussion('discussion', 'DQ');

  const Kind(this.code, this.label);
  final String code;
  final String label;
  static Kind parse(String v) => values.firstWhere((k) => k.code == v);
}

/// missing = not handed in yet.
enum WorkStatus {
  missing('Not submitted'),
  submitted('Submitted'),
  late('Late'),
  graded('Marked');

  const WorkStatus(this.label);
  final String label;
  static WorkStatus parse(String v) => values.byName(v);
}

class Result {
  const Result({
    required this.status,
    this.submittedAt,
    this.lateDays = 0,
    this.marks,
    this.penaltyPercent = 0,
    this.penaltyWaived = false,
    this.waiveReason,
    this.finalMarks,
    this.feedback,
    this.outsideApp = false,
    this.correction,
    this.returned = false,
    this.returnNote,
  });

  final WorkStatus status;
  final DateTime? submittedAt;
  final int lateDays;
  final double? marks; // what the teacher gave
  final double penaltyPercent;
  final bool penaltyWaived;
  final String? waiveReason;
  final double? finalMarks; // after the late penalty
  final String? feedback;
  final bool outsideApp; // mark typed for work sent outside the app (no late cut)
  final Correction? correction; // only for teachers and the admin
  final bool returned; // given back: the student may hand in again
  final String? returnNote; // the teacher's words for the student

  factory Result.fromJson(Map<String, dynamic> j) => Result(
    status: WorkStatus.parse(j['status'] as String),
    submittedAt: _time(j['submitted_at']),
    lateDays: j['late_days'] as int,
    marks: _num(j['marks']),
    penaltyPercent: _num(j['penalty_percent']) ?? 0,
    penaltyWaived: j['penalty_waived'] as bool,
    waiveReason: j['waive_reason'] as String?,
    finalMarks: _num(j['final_marks']),
    feedback: j['feedback'] as String?,
    outsideApp: (j['outside_app'] as bool?) ?? false,
    correction: Correction.read(j['correction']),
    returned: (j['returned'] as bool?) ?? false,
    returnNote: j['return_note'] as String?,
  );

  bool get isMarked => marks != null;
}

class Counts {
  const Counts(this.students, this.submitted, this.late, this.graded);
  final int students, submitted, late, graded;
  factory Counts.fromJson(Map<String, dynamic> j) =>
      Counts(j['students'] as int, j['submitted'] as int, j['late'] as int, j['graded'] as int);
  int get toMark => submitted - graded;
}

class Assignment {
  const Assignment({
    required this.id,
    required this.offeringId,
    required this.kind,
    required this.weekNo,
    required this.title,
    required this.description,
    required this.maxMarks,
    required this.dueAt,
    required this.endAt,
    required this.published,
    required this.questions,
    required this.serverNow,
    required this.open,
    required this.penaltyPerDay,
    this.counts,
    this.mine,
  });

  final int id;
  final int offeringId;
  final Kind kind;
  final int weekNo;
  final String title;
  final String? description;
  final double maxMarks;
  final DateTime? dueAt;
  final DateTime? endAt;
  final bool published;
  final List<String> questions;
  final DateTime serverNow;
  final bool open; // can students still hand in?
  final double penaltyPerDay;
  final Counts? counts; // teachers / admin
  final Result? mine; // students

  factory Assignment.fromJson(Map<String, dynamic> j) => Assignment(
    id: j['id'] as int,
    offeringId: j['offering_id'] as int,
    kind: Kind.parse(j['kind'] as String),
    weekNo: j['week_no'] as int,
    title: j['title'] as String,
    description: j['description'] as String?,
    maxMarks: _num(j['max_marks'])!,
    dueAt: _time(j['due_at']),
    endAt: _time(j['end_at']),
    published: j['published'] as bool,
    questions: (j['questions'] as List).cast<String>(),
    serverNow: _time(j['now'])!,
    open: j['open'] as bool,
    penaltyPerDay: _num(j['penalty_per_day']) ?? 10,
    counts: j['counts'] == null ? null : Counts.fromJson(j['counts'] as Map<String, dynamic>),
    mine: j['mine'] == null ? null : Result.fromJson(j['mine'] as Map<String, dynamic>),
  );

  bool get isDq => kind == Kind.discussion;

  /// Late days if handed in right now (each started 24 hours after the due time).
  int get lateDaysNow {
    final due = dueAt;
    if (due == null || !serverNow.isAfter(due)) return 0;
    return (serverNow.difference(due).inSeconds / 86400).ceil();
  }

  /// What the assignment form needs to send it back unchanged.
  AssignmentDraft toDraft() => AssignmentDraft(
    kind: kind,
    weekNo: weekNo,
    title: title,
    description: description,
    maxMarks: maxMarks,
    dueAt: dueAt,
    endAt: endAt,
    questions: questions,
    publish: published,
  );
}

/// Expected per week and the late rule (admin settings).
class AssignmentRules {
  const AssignmentRules({
    this.assignmentsPerWeek = 1,
    this.dqMin = 2,
    this.dqMax = 3,
    this.penaltyPercent = 10,
    this.lateDays = 3,
  });
  final int assignmentsPerWeek, dqMin, dqMax, lateDays;
  final double penaltyPercent;
  factory AssignmentRules.fromJson(Map<String, dynamic> j) => AssignmentRules(
    assignmentsPerWeek: j['assignments_per_week'] as int,
    dqMin: j['dq_per_week_min'] as int,
    dqMax: j['dq_per_week_max'] as int,
    penaltyPercent: (j['late_penalty_percent'] as num).toDouble(),
    lateDays: j['late_days'] as int,
  );

  /// "1 assignment and 2–3 DQ"
  String get weekPlan {
    final dq = dqMin == dqMax ? '$dqMin' : '$dqMin–$dqMax';
    return '$assignmentsPerWeek assignment${assignmentsPerWeek == 1 ? '' : 's'} and $dq DQ';
  }
}

/// What a teacher types in the assignment form.
class AssignmentDraft {
  const AssignmentDraft({
    required this.kind,
    required this.weekNo,
    required this.title,
    this.description,
    required this.maxMarks,
    this.dueAt,
    this.endAt,
    this.questions = const [],
    this.publish = false,
  });

  final Kind kind;
  final int weekNo;
  final String title;
  final String? description;
  final double maxMarks;
  final DateTime? dueAt;
  final DateTime? endAt; // null = due date + 3 days (set by the server)
  final List<String> questions;
  final bool publish;

  Map<String, dynamic> toJson() => {
    'kind': kind.code,
    'week_no': weekNo,
    'title': title,
    'description': (description ?? '').trim().isEmpty ? null : description!.trim(),
    'max_marks': maxMarks,
    'due_at': dueAt?.toUtc().toIso8601String(),
    'end_at': endAt?.toUtc().toIso8601String(),
    'questions': questions,
    'publish': publish,
  };
}

class FileInfo {
  const FileInfo(this.id, this.name, this.mimeType, this.sizeBytes);
  final int id;
  final String name;
  final String mimeType;
  final int sizeBytes;
  factory FileInfo.fromJson(Map<String, dynamic> j) =>
      FileInfo(j['id'] as int, j['name'] as String, j['mime_type'] as String, j['size_bytes'] as int);

  /// "PDF", "Word", "Excel"
  String get kindName => switch (name.split('.').last.toLowerCase()) {
    'pdf' => 'PDF',
    'doc' || 'docx' => 'Word',
    'xls' || 'xlsx' => 'Excel',
    'ppt' || 'pptx' => 'PowerPoint',
    'txt' => 'Text',
    'zip' => 'ZIP',
    _ => 'Photo',
  };

  /// "1.2 MB", "340 KB"
  String get sizeText => sizeBytes >= 1024 * 1024
      ? '${(sizeBytes / 1024 / 1024).toStringAsFixed(1)} MB'
      : '${(sizeBytes / 1024).ceil()} KB';
}

class Author {
  const Author(this.id, this.loginId, this.fullName, this.role, {this.photoId});
  final int id;
  final String loginId;
  final String fullName;
  final String role;
  final int? photoId;
  factory Author.fromJson(Map<String, dynamic> j) => Author(
    j['id'] as int,
    j['login_id'] as String,
    j['full_name'] as String,
    j['role'] as String,
    photoId: j['photo_id'] as int?,
  );
}

class Reply {
  const Reply(this.id, this.submissionId, this.author, this.body, this.createdAt, {this.removed = false});
  final int id;
  final int submissionId;
  final Author author;
  final String body;
  final DateTime createdAt;
  final bool removed; // I removed my own reply: only I still see it, and can put it back
  factory Reply.fromJson(Map<String, dynamic> j) => Reply(
    j['id'] as int,
    j['submission_id'] as int,
    Author.fromJson(j['author'] as Map<String, dynamic>),
    j['body'] as String,
    _time(j['created_at'])!,
    removed: (j['removed'] as bool?) ?? false,
  );
}

/// What a student had handed in before (only the student sees it).
class Version {
  const Version(this.id, this.answerText, this.answerFormat, this.files, this.submittedAt);
  final int id;
  final String? answerText;
  final List<Map<String, dynamic>>? answerFormat;
  final List<FileInfo> files;
  final DateTime submittedAt;
  factory Version.fromJson(Map<String, dynamic> j) => Version(
    j['id'] as int,
    j['answer_text'] as String?,
    (j['answer_format'] as List?)?.cast<Map<String, dynamic>>(),
    [for (final f in j['files'] as List) FileInfo.fromJson(f as Map<String, dynamic>)],
    _time(j['submitted_at'])!,
  );
}

List<Reply> _replies(Object? v) => [
  for (final r in (v as List? ?? const [])) Reply.fromJson(r as Map<String, dynamic>),
];

class Submission {
  const Submission({
    required this.id,
    required this.assignmentId,
    required this.student,
    required this.answerText,
    this.answerFormat,
    required this.files,
    required this.result,
    this.replies = const [],
    this.repliesWritten = const [],
    this.canChange = false,
    this.versions = const [],
  });

  final int id;
  final int assignmentId;
  final Author student;
  final String? answerText; // the plain words
  final List<Map<String, dynamic>>? answerFormat; // the same with bold, lists...; null = plain
  final List<FileInfo> files;
  final Result result;
  final List<Reply> replies; // DQ: replies under this answer
  final List<Reply> repliesWritten; // DQ: replies this student wrote (teachers see them when marking)
  final bool canChange; // the student who wrote it: may I hand in again now?
  final List<Version> versions; // my earlier versions, the newest first

  factory Submission.fromJson(Map<String, dynamic> j) => Submission(
    id: j['id'] as int,
    assignmentId: j['assignment_id'] as int,
    student: Author.fromJson(j['student'] as Map<String, dynamic>),
    answerText: j['answer_text'] as String?,
    answerFormat: (j['answer_format'] as List?)?.cast<Map<String, dynamic>>(),
    files: [for (final f in j['files'] as List) FileInfo.fromJson(f as Map<String, dynamic>)],
    result: Result.fromJson(j['result'] as Map<String, dynamic>),
    replies: _replies(j['replies']),
    repliesWritten: _replies(j['replies_written']),
    canChange: (j['can_change'] as bool?) ?? false,
    versions: [for (final v in (j['versions'] as List? ?? const [])) Version.fromJson(v as Map<String, dynamic>)],
  );
}

class RosterRow {
  const RosterRow(this.student, this.enrolled, this.submissionId, this.result, {this.status = 'studying'});
  final String status; // studying / dropped_out / passed_out
  final Author student;
  final bool enrolled;
  final int? submissionId;
  final Result result;
  factory RosterRow.fromJson(Map<String, dynamic> j) => RosterRow(
    Author.fromJson(j['student'] as Map<String, dynamic>),
    j['enrolled'] as bool,
    j['submission_id'] as int?,
    Result.fromJson(j['result'] as Map<String, dynamic>),
    status: j['study_status'] as String? ?? 'studying',
  );
}

/// Final marks after the late penalty (same rule as the server, for the live preview).
double finalAfterPenalty(double marks, int lateDays, double perDay, {bool waived = false}) {
  if (waived || lateDays == 0) return marks;
  final percent = (lateDays * perDay).clamp(0, 100);
  final value = marks * (1 - percent / 100);
  return double.parse((value < 0 ? 0 : value).toStringAsFixed(2));
}

/// "Fri 22 Jan, 15:45" in the phone's time.
String niceDateTime(DateTime t) {
  final l = t.toLocal();
  const days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  final hh = l.hour.toString().padLeft(2, '0'), mm = l.minute.toString().padLeft(2, '0');
  return '${days[l.weekday - 1]} ${l.day} ${months[l.month - 1]} ${l.year}, $hh:$mm';
}

/// 76.0 -> "76", 61.25 -> "61.25"
String marksText(double v) => v == v.roundToDouble() ? v.toInt().toString() : v.toString();

/// "40 min", "6 h" (same wording as the push notifications).
String timeLeft(DateTime moment, DateTime now) {
  final minutes = moment.difference(now).inMinutes.clamp(0, 1 << 30);
  if (minutes < 60) return '$minutes min';
  if (minutes < 48 * 60) return '${(minutes / 60).round()} h';
  return '${(minutes / 1440).round()} days';
}
