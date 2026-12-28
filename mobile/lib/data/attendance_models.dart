/// Attendance data as the server sends it (see backend/app/schemas/attendance.py).
library;

import 'package:material_ui/material_ui.dart';

import 'admin_models.dart';

/// P (present), LP (late present), A (absent).
enum Mark {
  p('P', 'Present'),
  lp('LP', 'Late present'),
  a('A', 'Absent');

  const Mark(this.code, this.label);
  final String code;
  final String label;

  static Mark parse(String code) => values.firstWhere((m) => m.code == code);
  static Mark? tryParse(Object? code) => code is String ? parse(code) : null;

  /// A tap moves P -> LP -> A -> P.
  Mark get next => values[(index + 1) % values.length];

  Color get color => switch (this) {
    Mark.p => const Color(0xFF2E7D32),
    Mark.lp => const Color(0xFFEF8F00),
    Mark.a => const Color(0xFFC62828),
  };
}

DateTime _date(Object? v) => DateTime.parse(v as String);
double _num(Object? v) => (v as num).toDouble();

class Counts {
  const Counts(this.p, this.lp, this.a);
  final int p, lp, a;
  factory Counts.fromJson(Map<String, dynamic> j) => Counts(j['P'] as int, j['LP'] as int, j['A'] as int);

  factory Counts.of(Iterable<Mark?> marks) {
    var p = 0, lp = 0, a = 0;
    for (final m in marks) {
      switch (m) {
        case Mark.p:
          p++;
        case Mark.lp:
          lp++;
        case Mark.a:
          a++;
        case null:
          break;
      }
    }
    return Counts(p, lp, a);
  }
}

class DayStudent {
  const DayStudent({
    required this.studentId,
    required this.studentNo,
    required this.fullName,
    this.mark,
    this.enrolled = true,
    this.status = 'studying',
    this.correction,
    this.onLeave = false,
  });
  final int studentId;
  final String studentNo;
  final String fullName;
  final Mark? mark; // null = not marked yet
  final bool enrolled; // false = left the class, old mark only
  final String status; // studying / dropped_out / passed_out
  final Correction? correction;
  final bool onLeave; // the admin approved a leave for this day (the reason is private)

  factory DayStudent.fromJson(Map<String, dynamic> j) => DayStudent(
    studentId: j['student_id'] as int,
    studentNo: j['student_no'] as String,
    fullName: j['full_name'] as String,
    mark: Mark.tryParse(j['status']),
    enrolled: j['enrolled'] as bool,
    status: j['study_status'] as String? ?? 'studying',
    correction: Correction.read(j['correction']),
    onLeave: j['on_leave'] as bool? ?? false,
  );

  bool get locked => correction?.locked ?? false;

  /// "Asha Rai" -> "A"
  String get initial => fullName.trim().isEmpty ? '?' : fullName.trim()[0].toUpperCase();
}

/// One class on one day.
class AttendanceDay {
  const AttendanceDay({
    required this.offeringId,
    required this.date,
    required this.today,
    required this.sessionStart,
    required this.sessionEnd,
    required this.saved,
    required this.takenBy,
    required this.canEdit,
    required this.reason,
    required this.students,
  });

  final int offeringId;
  final DateTime date;
  final DateTime today;
  final DateTime sessionStart;
  final DateTime sessionEnd;
  final bool saved;
  final String? takenBy;
  final bool canEdit;
  final String? reason;
  final List<DayStudent> students;

  factory AttendanceDay.fromJson(Map<String, dynamic> j) => AttendanceDay(
    offeringId: j['offering_id'] as int,
    date: _date(j['date']),
    today: _date(j['today']),
    sessionStart: _date(j['session_start']),
    sessionEnd: _date(j['session_end']),
    saved: j['saved'] as bool,
    takenBy: j['taken_by'] as String?,
    canEdit: j['can_edit'] as bool,
    reason: j['reason'] as String?,
    students: [for (final s in j['students'] as List) DayStudent.fromJson(s as Map<String, dynamic>)],
  );

  bool get isToday => ymd(date) == ymd(today);

  /// The same day with these marks shown (after saving on the phone).
  AttendanceDay withMarks(Map<int, Mark> marks, {bool? saved}) => AttendanceDay(
    offeringId: offeringId,
    date: date,
    today: today,
    sessionStart: sessionStart,
    sessionEnd: sessionEnd,
    saved: saved ?? this.saved,
    takenBy: takenBy,
    canEdit: canEdit,
    reason: reason,
    students: [
      for (final s in students)
        DayStudent(
          studentId: s.studentId,
          studentNo: s.studentNo,
          fullName: s.fullName,
          mark: marks[s.studentId] ?? s.mark,
          enrolled: s.enrolled,
          status: s.status,
        ),
    ],
  );

  /// Last date that can be picked: the end of the session, or today if that is earlier.
  DateTime get lastPickable => sessionEnd.isBefore(today) ? sessionEnd : today;
}

class HistoryDay {
  const HistoryDay(this.date, this.takenBy, this.counts);
  final DateTime date;
  final String takenBy;
  final Counts counts;
  factory HistoryDay.fromJson(Map<String, dynamic> j) =>
      HistoryDay(_date(j['date']), j['taken_by'] as String, Counts.fromJson(j['counts'] as Map<String, dynamic>));
}

/// How attendance becomes marks (from the admin's settings).
class MarksRule {
  const MarksRule({required this.lpWeight, required this.maxMarks, required this.lateStreak});
  final double lpWeight;
  final double maxMarks;
  final int lateStreak;
  factory MarksRule.fromJson(Map<String, dynamic> j) =>
      MarksRule(lpWeight: _num(j['lp_weight']), maxMarks: _num(j['max_marks']), lateStreak: j['late_streak'] as int);

  /// e.g. "LP counts as present · 3 LP in a row = 1 absent · 100% = 68 marks"
  String get explain => '$explainDays · 100% = ${number(maxMarks)} marks';

  /// Only how days count, without marks (what students see), e.g. "LP counts as present · 3 LP in a row = 1 absent"
  String get explainDays => [
    lpWeight == 1 ? 'LP counts as present' : 'LP counts as ${number(lpWeight)}',
    if (lateStreak > 0) '$lateStreak LP in a row = 1 absent',
  ].join(' · ');
}

/// 68.0 -> "68", 61.2 -> "61.2"
String number(num v) => v == v.roundToDouble() ? v.toInt().toString() : v.toString();

class Score {
  const Score({
    required this.days,
    required this.present,
    required this.late,
    required this.absent,
    required this.lateAsAbsent,
    this.classDays = 0,
    this.points = 0,
    required this.percent,
    required this.marks,
  });
  final int days, present, late, absent, lateAsAbsent;

  /// Out of how many class days (the whole session, from the day the student joined).
  final int classDays;
  final double points;
  final double percent;

  /// Attendance marks (of 68): null during the session, and always null in a student's Attendance tile.
  final double? marks;

  factory Score.fromJson(Map<String, dynamic> j) => Score(
    days: j['days'] as int,
    present: j['present'] as int,
    late: j['late'] as int,
    absent: j['absent'] as int,
    lateAsAbsent: j['late_as_absent'] as int,
    classDays: (j['class_days'] as int?) ?? (j['days'] as int),
    points: _num(j['points'] ?? 0),
    percent: _num(j['percent']),
    marks: j['marks'] == null ? null : _num(j['marks']),
  );
}

class SummaryRow {
  const SummaryRow(
    this.studentId,
    this.studentNo,
    this.fullName,
    this.enrolled,
    this.score, {
    this.photoId,
    this.status = 'studying',
  });
  final String status;
  final int studentId;
  final String studentNo;
  final String fullName;
  final bool enrolled;
  final Score score;
  final int? photoId;
  factory SummaryRow.fromJson(Map<String, dynamic> j) => SummaryRow(
    j['student_id'] as int,
    j['student_no'] as String,
    j['full_name'] as String,
    j['enrolled'] as bool,
    Score.fromJson(j),
    photoId: j['photo_id'] as int?,
    status: j['study_status'] as String? ?? 'studying',
  );
}

class AttendanceSummary {
  const AttendanceSummary(this.totalDays, this.rule, this.students);
  final int totalDays;
  final MarksRule rule;
  final List<SummaryRow> students;
  factory AttendanceSummary.fromJson(Map<String, dynamic> j) => AttendanceSummary(
    j['total_days'] as int,
    MarksRule.fromJson(j['rule'] as Map<String, dynamic>),
    [for (final s in j['students'] as List) SummaryRow.fromJson(s as Map<String, dynamic>)],
  );
}

/// A student's own attendance in one class.
class MyClassAttendance {
  const MyClassAttendance(this.offering, this.score);
  final Offering offering;
  final Score score;
  factory MyClassAttendance.fromJson(Map<String, dynamic> j) => MyClassAttendance(
    Offering.fromJson(j['offering'] as Map<String, dynamic>),
    Score.fromJson(j['score'] as Map<String, dynamic>),
  );
}

/// One student's days in one class, with all that is needed to draw every week of the session.
class DayByDay {
  const DayByDay(
    this.days, {
    required this.sessionStart,
    required this.sessionEnd,
    required this.today,
    this.classWeekdays = const [1, 2, 3, 4, 5],
    this.holidays = const {},
    this.leaveDays = const {},
    DateTime? joinedOn,
  }) : joinedOn = joinedOn ?? sessionStart;
  final List<(DateTime, Mark)> days;
  final DateTime sessionStart;
  final DateTime sessionEnd;
  final DateTime today;
  final List<int> classWeekdays; // ISO: 1 = Monday ... 7 = Sunday
  final Set<String> leaveDays; // absent with an approved leave: "2027-01-20"
  final Map<String, String> holidays; // "2027-01-15" -> "Maghe Sankranti"
  final DateTime joinedOn; // class days before this don't count for this student

  factory DayByDay.fromJson(Map<String, dynamic> j) => DayByDay(
    [for (final d in j['days'] as List) (_date((d as Map)['date']), Mark.parse(d['status'] as String))],
    sessionStart: _date(j['session_start']),
    sessionEnd: _date(j['session_end']),
    today: _date(j['today']),
    classWeekdays: [
      for (final d in (j['class_weekdays'] as List?) ?? const [1, 2, 3, 4, 5]) d as int,
    ],
    holidays: {for (final h in (j['holidays'] as List?) ?? const []) (h as Map)['date'] as String: h['name'] as String},
    leaveDays: {
      for (final d in j['days'] as List)
        if ((d as Map)['on_leave'] == true) d['date'] as String,
    },
    joinedOn: j['joined_on'] == null ? null : _date(j['joined_on']),
  );

  /// Every week of the session, start to end; columns = the session's class weekdays.
  List<SchoolWeek> get weeks =>
      schoolWeeks(sessionStart, sessionEnd, today, days, weekdays: classWeekdays, holidays: holidays, joined: joinedOn);

  /// Class days held so far that count for this student (from joining, up to today).
  int get heldSoFar => [
    for (final w in weeks)
      for (final d in w.days)
        if (d.counts && !d.future) d,
  ].length;
}

class MyClassDetail {
  const MyClassDetail(this.offering, this.score, this.rule, this.calendar);
  final Offering offering;
  final Score score;
  final MarksRule rule;
  final DayByDay calendar;

  factory MyClassDetail.fromJson(Map<String, dynamic> j) => MyClassDetail(
    Offering.fromJson(j['offering'] as Map<String, dynamic>),
    Score.fromJson(j['score'] as Map<String, dynamic>),
    MarksRule.fromJson(j['rule'] as Map<String, dynamic>),
    DayByDay.fromJson(j),
  );
}

/// One box of the week table.
class SchoolDay {
  const SchoolDay(
    this.date,
    this.mark, {
    required this.inSession,
    required this.future,
    this.holiday,
    this.beforeJoining = false,
  });
  final DateTime date;
  final Mark? mark; // null = no attendance taken that day
  final bool inSession; // false = before the session started / after it ended
  final bool future;
  final String? holiday; // the holiday's name
  final bool beforeJoining; // before the student joined the class: not counted

  /// A class day counted in this student's total.
  bool get counts => inSession && holiday == null && !beforeJoining;
}

class SchoolWeek {
  const SchoolWeek(this.number, this.days);
  final int number; // 1, 2, 3...
  final List<SchoolDay> days; // one per class weekday, in the order of [columns]
}

DateTime _dayOnly(DateTime d) => DateTime(d.year, d.month, d.day);

/// The class weekdays in week order. A week starts on the first class day after a day without
/// class (Mon-Fri -> Mon..Fri; Sun-Thu -> Sun..Thu). Every day has class -> Mon..Sun.
List<int> weekColumns(List<int> weekdays) {
  final set = weekdays.toSet();
  if (set.isEmpty) return const [1, 2, 3, 4, 5];
  var first = 1;
  for (var d = 1; d <= 7; d++) {
    final before = d == 1 ? 7 : d - 1;
    if (set.contains(d) && !set.contains(before)) {
      first = d;
      break;
    }
  }
  return [
    for (var i = 0; i < 7; i++)
      if (set.contains((first - 1 + i) % 7 + 1)) (first - 1 + i) % 7 + 1,
  ];
}

/// Builds every row of the student's week table, from the week the session starts in to the
/// week it ends in.
List<SchoolWeek> schoolWeeks(
  DateTime start,
  DateTime end,
  DateTime today,
  List<(DateTime, Mark)> marks, {
  List<int> weekdays = const [1, 2, 3, 4, 5],
  Map<String, String> holidays = const {},
  DateTime? joined,
}) {
  final s = _dayOnly(start), e = _dayOnly(end), t = _dayOnly(today);
  final j = joined == null ? s : _dayOnly(joined);
  if (e.isBefore(s)) return const [];
  final columns = weekColumns(weekdays);
  final byDay = {for (final (d, m) in marks) ymd(d): m};
  // the first column's day on or before the start; DateTime(y, m, d + n) is safe across clock changes
  final back = (s.weekday - columns.first + 7) % 7;
  var weekStart = DateTime(s.year, s.month, s.day - back);
  final weeks = <SchoolWeek>[];
  while (!weekStart.isAfter(e)) {
    weeks.add(
      SchoolWeek(weeks.length + 1, [
        for (final c in columns)
          () {
            final d = DateTime(weekStart.year, weekStart.month, weekStart.day + (c - columns.first + 7) % 7);
            return SchoolDay(
              d,
              byDay[ymd(d)],
              inSession: !d.isBefore(s) && !d.isAfter(e),
              future: d.isAfter(t),
              holiday: holidays[ymd(d)],
              beforeJoining: d.isBefore(j),
            );
          }(),
      ]),
    );
    weekStart = DateTime(weekStart.year, weekStart.month, weekStart.day + 7);
  }
  return weeks;
}

/// One row of the admin's settings table.
class AppSetting {
  const AppSetting(this.key, this.value, this.description);
  final String key;
  final String value;
  final String? description;
  factory AppSetting.fromJson(Map<String, dynamic> j) =>
      AppSetting(j['key'] as String, j['value'] as String, j['description'] as String?);
}

const _days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const _months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/// "20 Jan"
String dayMonth(DateTime d) => '${d.day} ${_months[d.month - 1]}';

/// "Wed 20 Jan"
String shortDay(DateTime d) => '${_days[d.weekday - 1]} ${dayMonth(d)}';

/// "Wed 20 Jan 2027"
String niceDate(DateTime d) => '${shortDay(d)} ${d.year}';
