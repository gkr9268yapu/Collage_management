import 'admin_models.dart';
import 'assignment_models.dart';
import 'attendance_models.dart';
import 'grade_models.dart';
import 'models.dart';
import 'request_models.dart' show StudyBreaks;
import 'student_details.dart';

/// Dropped out, passed out or came back (Stage 12a). Only the admin gets these.
class StatusChange {
  const StatusChange({required this.status, required this.on, this.reason, this.session, required this.by});
  final String status;
  final DateTime on;
  final String? reason;
  final String? session;
  final String by;
  factory StatusChange.fromJson(Map<String, dynamic> j) => StatusChange(
    status: j['status'] as String,
    on: DateTime.parse(j['on_date'] as String),
    reason: j['reason'] as String?,
    session: j['session'] as String?,
    by: j['made_by'] as String,
  );
}

/// Student details (Stage 6): what a teacher or the admin may see of one student.
class StudentProfile {
  const StudentProfile({
    required this.id,
    required this.loginId,
    required this.studentNo,
    required this.fullName,
    this.email,
    this.phone,
    required this.program,
    this.section,
    this.batchYear,
    this.isActive = true,
    this.noLogin = false,
    this.private,
    this.photoId,
    this.status = 'studying',
    this.statusOn,
    this.changes = const [],
    this.breaks,
  });
  final String status; // studying / dropped_out / passed_out
  final DateTime? statusOn;
  final List<StatusChange> changes; // newest first
  final StudyBreaks? breaks; // admin only
  final int id;
  final String loginId;
  final String studentNo;
  final String fullName;
  final String? email;
  final String? phone;
  final Brief program;
  final Brief? section;
  final int? batchYear;
  final bool isActive;
  final bool noLogin; // waits for Enrollment (Stage 14)
  final int? photoId;

  /// Admin only: all details in groups. Teachers never get them.
  final List<DetailGroup>? private;

  factory StudentProfile.fromJson(Map<String, dynamic> j) => StudentProfile(
    id: j['id'] as int,
    loginId: j['login_id'] as String,
    studentNo: j['student_no'] as String,
    fullName: j['full_name'] as String,
    email: j['email'] as String?,
    phone: j['phone'] as String?,
    program: Brief.fromJson(j['program'] as Map<String, dynamic>),
    section: j['section'] == null ? null : Brief.fromJson(j['section'] as Map<String, dynamic>),
    batchYear: j['batch_year'] as int?,
    isActive: j['is_active'] as bool? ?? true,
    noLogin: j['no_login'] as bool? ?? false,
    private: j['private'] == null ? null : detailGroups((j['private'] as Map<String, dynamic>)['details']),
    photoId: j['photo_id'] as int?,
    status: j['study_status'] as String? ?? 'studying',
    statusOn: j['status_on'] == null ? null : DateTime.parse(j['status_on'] as String),
    changes: [
      for (final c in ((j['private'] as Map<String, dynamic>?)?['statuses'] as List? ?? const []))
        StatusChange.fromJson(c as Map<String, dynamic>),
    ],
    breaks: (j['private'] as Map<String, dynamic>?)?['breaks'] == null
        ? null
        : StudyBreaks.fromJson((j['private'] as Map<String, dynamic>)['breaks'] as Map<String, dynamic>),
  );

  /// "BIT · Section N"
  String get placement => [program.code ?? program.name, if (section != null) 'Section ${section!.name}'].join(' · ');
}

/// One published assignment or DQ and this student's result.
class StudentWork {
  const StudentWork({
    required this.assignmentId,
    required this.kind,
    required this.weekNo,
    required this.title,
    required this.maxMarks,
    required this.dueAt,
    this.submissionId,
    required this.result,
  });
  final int assignmentId;
  final Kind kind;
  final int weekNo;
  final String title;
  final double maxMarks;
  final DateTime dueAt;
  final int? submissionId;
  final Result result;
  factory StudentWork.fromJson(Map<String, dynamic> j) => StudentWork(
    assignmentId: j['assignment_id'] as int,
    kind: Kind.parse(j['kind'] as String),
    weekNo: j['week_no'] as int,
    title: j['title'] as String,
    maxMarks: (j['max_marks'] as num).toDouble(),
    dueAt: parseUtc(j['due_at'] as String),
    submissionId: j['submission_id'] as int?,
    result: Result.fromJson(j['result'] as Map<String, dynamic>),
  );
}

class StudentClass {
  const StudentClass({
    required this.offering,
    required this.enrolled,
    required this.score,
    required this.calendar,
    required this.work,
    required this.parts,
    this.grade,
    this.soFar,
  });
  final Offering offering;
  final bool enrolled; // false = left the class (records stay)
  final Score score; // marks only once the session is completed
  final DayByDay calendar; // the days taken, and the session around them
  final List<StudentWork> work;
  final List<PartMark> parts;
  final Grade? grade; // null until the session is completed
  final SoFar? soFar;

  bool get ended => offering.sessionStatus == SessionStatus.completed;

  /// "18 / 40": the parts of one kind (all assignments, or all DQs) together. "–" when the class has none.
  String partText(String type) {
    final all = parts.where((p) => p.type == type);
    if (all.isEmpty) return '–';
    final marked = all.where((p) => p.earned != null);
    final earned = marked.isEmpty ? '–' : num2(marked.fold(0, (n, p) => n + p.earned!));
    return '$earned / ${num2(all.fold(0, (n, p) => n + p.maxMarks))}';
  }

  factory StudentClass.fromJson(Map<String, dynamic> j) {
    final a = j['attendance'] as Map<String, dynamic>;
    return StudentClass(
      offering: Offering.fromJson(j['offering'] as Map<String, dynamic>),
      enrolled: j['enrolled'] as bool,
      score: Score.fromJson(a['score'] as Map<String, dynamic>),
      calendar: DayByDay.fromJson(a),
      work: [for (final w in j['work'] as List) StudentWork.fromJson(w as Map<String, dynamic>)],
      parts: [for (final p in j['parts'] as List) PartMark.fromJson(p as Map<String, dynamic>)],
      soFar: SoFar.fromJson(j['so_far']),
      grade: j['grade'] == null ? null : Grade.fromJson(j['grade'] as Map<String, dynamic>),
    );
  }
}

/// Present days: while the session runs of the days taken so far, after it of all its class days (like the marks).
class Presence {
  Presence(Iterable<StudentClass> classes)
    : have = classes.fold(0, (n, c) => n + c.score.points),
      of = classes.fold(0, (n, c) => n + (c.ended ? c.score.classDays : c.score.days));
  final double have;
  final int of;
  int? get percent => of == 0 ? null : (have / of * 100).round();
}

class StudentDetail {
  const StudentDetail({required this.student, required this.sessions, this.sessionId, required this.classes});
  final StudentProfile student;
  final List<Brief> sessions; // sessions with classes the caller may see
  final int? sessionId; // the session shown
  final List<StudentClass> classes;

  /// Work that is past its due time and was not handed in.
  int get notHandedIn => [
    for (final c in classes)
      for (final w in c.work)
        if (w.result.status == WorkStatus.missing && w.dueAt.isBefore(DateTime.now())) w,
  ].length;

  factory StudentDetail.fromJson(Map<String, dynamic> j) => StudentDetail(
    student: StudentProfile.fromJson(j['student'] as Map<String, dynamic>),
    sessions: [for (final s in j['sessions'] as List) Brief.fromJson(s as Map<String, dynamic>)],
    sessionId: j['academic_session_id'] as int?,
    classes: [for (final c in j['classes'] as List) StudentClass.fromJson(c as Map<String, dynamic>)],
  );
}
