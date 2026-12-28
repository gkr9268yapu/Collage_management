import 'grade_models.dart' show StudentBrief;

DateTime? _day(Object? v) => v == null ? null : DateTime.parse(v as String);

/// The academic history of one student: every session with courses, credits, letters and GPA.
/// The server works out every number; the app only shows them.
class AcademicHistory {
  const AcademicHistory({
    required this.student,
    required this.program,
    this.totalCredits,
    this.started,
    required this.active,
    this.status = 'studying',
    this.statusOn,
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
  final String status; // studying / dropped_out / passed_out
  final DateTime? statusOn;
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
      status: p['status'] as String? ?? 'studying',
      statusOn: _day(p['status_on']),
      gpa: (j['gpa'] as num?)?.toDouble(),
      letter: j['letter'] as String?,
      credits: (j['credits'] as num).toDouble(),
      creditsMissing: j['credits_missing'] as bool,
      sessions: [for (final s in j['sessions'] as List) HistorySession.fromJson(s as Map<String, dynamic>)],
    );
  }
}

class HistorySession {
  const HistorySession({
    required this.name,
    required this.courses,
    required this.credits,
    this.gpa,
    this.letter,
    this.gpaInAll,
    this.start,
    this.end,
    this.running = false,
  });
  final String name;
  final DateTime? start;
  final DateTime? end;
  final bool running; // not completed yet
  final List<HistoryCourse> courses;
  final double credits; // earned
  final double? gpa;
  final String? letter;
  final double? gpaInAll; // this session and all the ones before it

  /// "Dropped out" or "Not finished", when the student left every course of the session.
  String? get left => courses.isNotEmpty && courses.every((c) => c.left != null) ? courses.first.left : null;

  factory HistorySession.fromJson(Map<String, dynamic> j) => HistorySession(
    name: j['name'] as String,
    start: _day(j['start_date']),
    end: _day(j['end_date']),
    running: j['running'] as bool? ?? false,
    gpaInAll: (j['gpa_in_all'] as num?)?.toDouble(),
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
  final String status; // enrolled / waiting (for the grade) / completed / dropped_out / not_finished / study_break

  /// The student left before the end, so there is no grade. null = the usual.
  String? get left => switch (status) {
    'dropped_out' => 'Dropped out',
    'not_finished' => 'Not finished',
    'study_break' => 'Study break',
    _ => null,
  };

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
