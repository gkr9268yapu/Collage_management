/// Search and My teachers (Stage 10c).
library;

import 'models.dart';

class SearchHit {
  const SearchHit({
    required this.kind,
    required this.id,
    required this.title,
    required this.subtitle,
    this.offeringId,
    this.programId,
  });

  /// class / subject / assignment / dq / student / teacher
  final String kind;
  final int id;
  final String title;
  final String subtitle;
  final int? offeringId;
  final int? programId;

  factory SearchHit.fromJson(Map<String, dynamic> j) => SearchHit(
    kind: j['kind'] as String,
    id: j['id'] as int,
    title: j['title'] as String,
    subtitle: j['subtitle'] as String? ?? '',
    offeringId: j['offering_id'] as int?,
    programId: j['program_id'] as int?,
  );

  /// The screen this hit opens, for this role (the server already checked it is allowed).
  String? routeFor(Role role) => switch (kind) {
    'class' => switch (role) {
      Role.student => '/course/my/$id',
      Role.teacher => '/assignments/class/$id',
      Role.admin => '/admin/classes/$id',
      Role.staff => null,
    },
    'subject' when programId != null => '/admin/programs/$programId',
    'assignment' || 'dq' => '/assignments/$id',
    'student' => role == Role.admin ? '/admin/students/$id' : '/students/$id',
    'teacher' when role == Role.admin => '/admin/teachers/$id',
    _ => null,
  };
}

/// The group headings, in the order they are shown.
const searchGroups = {
  'student': 'Students',
  'teacher': 'Teachers',
  'subject': 'Subjects',
  'class': 'Classes',
  'assignment': 'Assignments',
  'dq': 'DQs',
};

class MyTeacher {
  const MyTeacher({
    required this.teacherId,
    required this.fullName,
    required this.offeringId,
    required this.subjectCode,
    required this.subjectName,
    this.designation,
    this.email,
    this.sectionName,
    this.photoId,
  });

  final int teacherId;
  final String fullName;
  final String? designation;
  final String? email;
  final int offeringId;
  final String subjectCode;
  final String subjectName;
  final String? sectionName;
  final int? photoId;

  factory MyTeacher.fromJson(Map<String, dynamic> j) => MyTeacher(
    teacherId: j['teacher_id'] as int,
    fullName: j['full_name'] as String,
    designation: j['designation'] as String?,
    email: j['email'] as String?,
    offeringId: j['offering_id'] as int,
    subjectCode: j['subject_code'] as String,
    subjectName: j['subject_name'] as String,
    sectionName: j['section_name'] as String?,
    photoId: j['photo_id'] as int?,
  );
}
