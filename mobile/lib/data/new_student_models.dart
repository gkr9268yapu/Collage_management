/// The page New students as the server sends it (see backend/app/schemas/new_students.py). Stage 14.
library;

import 'models.dart' show parseUtc;

class WaitingProgram {
  const WaitingProgram(this.id, this.code, this.waiting);
  final int id;
  final String code;
  final int waiting;
}

class SectionChoice {
  const SectionChoice(this.id, this.programId, this.name, this.students, this.seats, this.classes);
  final int id;
  final int programId;
  final String name;
  final int students; // who studies in it now
  final int? seats; // null = no limit
  final List<String> classes; // that a new student joins

  bool get full => seats != null && students >= seats!;
}

/// Accepted by admission ([applicantId]), or back after dropping out ([studentId]).
class NewStudent {
  const NewStudent({
    required this.applicantId,
    required this.studentId,
    required this.studentNo,
    required this.fullName,
    required this.programId,
    required this.session,
    required this.wish,
    required this.reason,
    required this.oldSection,
    required this.since,
  });
  final int? applicantId;
  final int? studentId;
  final String? studentNo;
  final String fullName;
  final int programId;
  final String? session; // when the person wants to start
  final String? wish;
  final String? reason; // why the student came back
  final String? oldSection;
  final DateTime since;

  bool get comesBack => applicantId == null;
  String get key => comesBack ? 's$studentId' : 'a$applicantId';
}

/// Has a section, but no login yet: can still go back to the list, unless [stays] says why not.
class PlacedStudent {
  const PlacedStudent(this.id, this.fullName, this.place, this.placedAt, this.cameBack, this.stays);
  final int id;
  final String fullName;
  final String place; // "BIT-N"
  final DateTime placedAt;
  final bool cameBack;
  final String? stays;
}

class NewStudentsPage {
  const NewStudentsPage(this.programs, this.sections, this.students, this.placed);
  final List<WaitingProgram> programs;
  final List<SectionChoice> sections;
  final List<NewStudent> students;
  final List<PlacedStudent> placed;

  factory NewStudentsPage.fromJson(Map<String, dynamic> j) {
    List<T> list<T>(String key, T Function(Map<String, dynamic> x) read) => [
      for (final x in j[key] as List) read(x as Map<String, dynamic>),
    ];
    return NewStudentsPage(
      list('programs', (x) => WaitingProgram(x['id'] as int, x['code'] as String, x['waiting'] as int)),
      list(
        'sections',
        (x) => SectionChoice(
          x['id'] as int,
          x['program_id'] as int,
          x['name'] as String,
          x['students'] as int,
          x['seats'] as int?,
          (x['classes'] as List).cast<String>(),
        ),
      ),
      list(
        'students',
        (x) => NewStudent(
          applicantId: x['applicant_id'] as int?,
          studentId: x['student_id'] as int?,
          studentNo: x['student_no'] as String?,
          fullName: x['full_name'] as String,
          programId: x['program_id'] as int,
          session: x['session'] as String?,
          wish: x['wish'] as String?,
          reason: x['reason'] as String?,
          oldSection: x['old_section'] as String?,
          since: parseUtc(x['since'] as String),
        ),
      ),
      list(
        'placed',
        (x) => PlacedStudent(
          x['student_id'] as int,
          x['full_name'] as String,
          '${x['program']}-${x['section']}',
          parseUtc(x['placed_at'] as String),
          x['came_back'] as bool,
          x['stays'] as String?,
        ),
      ),
    );
  }
}
