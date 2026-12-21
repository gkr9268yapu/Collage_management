import 'grade_models.dart' show StudentBrief;

/// The academic history of one student: every session with courses, credits, letters and GPA.
/// The server works out every number; the app only shows them.
class AcademicHistory {
  const AcademicHistory({
    required this.student,
    required this.program,
    this.totalCredits,
    this.started,
    required this.active,
    this.gpa,
    this.letter,
    required this.credits,
    required this.creditsMissing,
    required this.sessions,
  });
  final StudentBrief student;
  final String program; // "BIT – Bachelor of IT"
  final double? totalCredits; // needed to finish the program
  final DateTime? started; // first day of the first session
  final bool active;
  final double? gpa; // null = no published grade yet
  final String? letter;
  final double credits; // earned
  final bool creditsMissing; // a graded course has no credits set, so it is not in the GPA
  final List<HistorySession> sessions; // oldest first

  factory AcademicHistory.fromJson(Map<String, dynamic> j) {
    final p = j['program'] as Map<String, dynamic>;
    return AcademicHistory(
      student: StudentBrief.fromJson(j['student'] as Map<String, dynamic>),
      program: '${p['code']} – ${p['name']}',
      totalCredits: (p['total_credits'] as num?)?.toDouble(),
      started: p['started'] == null ? null : DateTime.parse(p['started'] as String),
      active: p['active'] as bool,
      gpa: (j['gpa'] as num?)?.toDouble(),
      letter: j['letter'] as String?,
      credits: (j['credits'] as num).toDouble(),
      creditsMissing: j['credits_missing'] as bool,
      sessions: [for (final s in j['sessions'] as List) HistorySession.fromJson(s as Map<String, dynamic>)],
    );
  }
}

class HistorySession {
  const HistorySession({required this.name, required this.courses, required this.credits, this.gpa, this.letter});
  final String name;
  final List<HistoryCourse> courses;
  final double credits; // earned
  final double? gpa;
  final String? letter;

  factory HistorySession.fromJson(Map<String, dynamic> j) => HistorySession(
    name: j['name'] as String,
    courses: [for (final c in j['courses'] as List) HistoryCourse.fromJson(c as Map<String, dynamic>)],
    credits: (j['credits'] as num).toDouble(),
    gpa: (j['gpa'] as num?)?.toDouble(),
    letter: j['letter'] as String?,
  );
}

class HistoryCourse {
  const HistoryCourse({
    required this.code,
    required this.name,
    this.credits,
    this.letter,
    this.points,
    required this.status,
  });
  final String code;
  final String name;
  final double? credits;
  final String? letter;
  final double? points;
  final String status; // enrolled / waiting (for the grade) / completed

  factory HistoryCourse.fromJson(Map<String, dynamic> j) => HistoryCourse(
    code: j['code'] as String,
    name: j['name'] as String,
    credits: (j['credits'] as num?)?.toDouble(),
    letter: j['letter'] as String?,
    points: (j['points'] as num?)?.toDouble(),
    status: j['status'] as String,
  );
}

/// "3.80 GPA (B)", or "–" without a grade.
String gpaText(double? gpa, String? letter) =>
    gpa == null ? '–' : '${gpa.toStringAsFixed(2)} GPA${letter == null ? '' : ' ($letter)'}';
