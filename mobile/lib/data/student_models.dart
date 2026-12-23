import 'admin_models.dart';
import 'assignment_models.dart';
import 'attendance_models.dart';
import 'grade_models.dart';
import 'models.dart';

/// Student details (Stage 6): what a teacher or the admin may see of one student.
class StudentPrivate {
  const StudentPrivate({this.dateOfBirth, this.guardianName, this.guardianPhone, this.address});
  final DateTime? dateOfBirth;
  final String? guardianName;
  final String? guardianPhone;
  final String? address;
  factory StudentPrivate.fromJson(Map<String, dynamic> j) => StudentPrivate(
    dateOfBirth: j['date_of_birth'] == null ? null : DateTime.parse(j['date_of_birth'] as String),
    guardianName: j['guardian_name'] as String?,
    guardianPhone: j['guardian_phone'] as String?,
    address: j['address'] as String?,
  );
}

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
    this.private,
    this.photoId,
  });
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
  final int? photoId;

  /// Admin only (date of birth, guardian, address). Teachers never get it.
  final StudentPrivate? private;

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
    private: j['private'] == null ? null : StudentPrivate.fromJson(j['private'] as Map<String, dynamic>),
    photoId: j['photo_id'] as int?,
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
    dueAt: DateTime.parse(j['due_at'] as String),
    submissionId: j['submission_id'] as int?,
    result: Result.fromJson(j['result'] as Map<String, dynamic>),
  );
}

class StudentClass {
  const StudentClass({
    required this.offering,
    required this.enrolled,
    required this.score,
    required this.days,
    required this.work,
    required this.parts,
    this.grade,
    this.soFar,
  });
  final Offering offering;
  final bool enrolled; // false = left the class (records stay)
  final Score score; // marks only once the session is completed
  final List<(DateTime, Mark)> days;
  final List<StudentWork> work;
  final List<PartMark> parts;
  final Grade? grade; // null until the session is completed
  final SoFar? soFar;

  factory StudentClass.fromJson(Map<String, dynamic> j) {
    final a = j['attendance'] as Map<String, dynamic>;
    return StudentClass(
      offering: Offering.fromJson(j['offering'] as Map<String, dynamic>),
      enrolled: j['enrolled'] as bool,
      score: Score.fromJson(a['score'] as Map<String, dynamic>),
      days: [
        for (final d in a['days'] as List)
          (DateTime.parse((d as Map)['date'] as String), Mark.parse(d['status'] as String)),
      ],
      work: [for (final w in j['work'] as List) StudentWork.fromJson(w as Map<String, dynamic>)],
      parts: [for (final p in j['parts'] as List) PartMark.fromJson(p as Map<String, dynamic>)],
      soFar: SoFar.fromJson(j['so_far']),
      grade: j['grade'] == null ? null : Grade.fromJson(j['grade'] as Map<String, dynamic>),
    );
  }
}

class StudentDetail {
  const StudentDetail({required this.student, required this.sessions, this.sessionId, required this.classes});
  final StudentProfile student;
  final List<Brief> sessions; // sessions with classes the caller may see
  final int? sessionId; // the session shown
  final List<StudentClass> classes;
  factory StudentDetail.fromJson(Map<String, dynamic> j) => StudentDetail(
    student: StudentProfile.fromJson(j['student'] as Map<String, dynamic>),
    sessions: [for (final s in j['sessions'] as List) Brief.fromJson(s as Map<String, dynamic>)],
    sessionId: j['academic_session_id'] as int?,
    classes: [for (final c in j['classes'] as List) StudentClass.fromJson(c as Map<String, dynamic>)],
  );
}
