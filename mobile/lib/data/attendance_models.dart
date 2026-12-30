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
    DateTime? forDay,
    this.subject = '',
    this.section = '',
    this.time = '',
    this.room,
    this.substitute,
    this.classes = const [],
  }) : forDay = forDay ?? date;

  final int offeringId;

  /// Its class day in the timetable: another date when the class was moved to [date].
  final DateTime forDay;
  final String subject;
  final String section; // "BIT-N"
  final String time; // "10:30 to 11:30", empty = not in the timetable yet
  final String? room;
  final String? substitute; // takes it instead of the teacher
  final List<ClassOnDay> classes; // all classes of this date: two, when one was moved here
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
    forDay: j['for_day'] == null ? null : _date(j['for_day']),
    subject: j['subject'] as String? ?? '',
    section: j['section'] as String? ?? '',
    time: timeText(j['start'], j['end']),
    room: j['room'] as String?,
    substitute: j['substitute'] as String?,
    classes: [for (final c in (j['classes'] as List?) ?? const []) ClassOnDay.fromJson(c as Map<String, dynamic>)],
  );

  bool get moved => ymd(forDay) != ymd(date);

  bool get isToday => ymd(date) == ymd(today);

  /// Last date that can be picked: the end of the session, or today if that is earlier.
  DateTime get lastPickable => sessionEnd.isBefore(today) ? sessionEnd : today;
}

/// One of the classes of a date.
class ClassOnDay {
  const ClassOnDay(this.forDay, this.time, this.saved);
  final DateTime forDay;
  final String time;
  final bool saved;
  factory ClassOnDay.fromJson(Map<String, dynamic> j) =>
      ClassOnDay(_date(j['for_day']), timeText(j['start'], j['end']), j['saved'] as bool);
}

class HistoryDay {
  const HistoryDay(this.date, this.takenBy, this.counts, {DateTime? forDay, this.counted = true})
    : forDay = forDay ?? date;
  final DateTime date;
  final DateTime forDay; // the class of that day, held on [date]
  final bool counted; // false = the class was cancelled or moved after its attendance was taken
  final String takenBy;
  final Counts counts;
  factory HistoryDay.fromJson(Map<String, dynamic> j) => HistoryDay(
    _date(j['date']),
    j['taken_by'] as String,
    Counts.fromJson(j['counts'] as Map<String, dynamic>),
    forDay: j['for_day'] == null ? null : _date(j['for_day']),
    counted: j['counted'] as bool? ?? true,
  );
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

/// The mark of one class. [forDay] is another date when the class was moved.
class DayMark {
  const DayMark(this.date, this.mark, {DateTime? forDay, this.onLeave = false}) : forDay = forDay ?? date;
  final DateTime date;
  final Mark mark;
  final DateTime forDay;
  final bool onLeave; // absent with an approved leave

  bool get moved => ymd(forDay) != ymd(date);
  String get code => onLeave ? '${mark.code}*' : mark.code;

  factory DayMark.fromJson(Map<String, dynamic> j) => DayMark(
    _date(j['date']),
    Mark.parse(j['status'] as String),
    forDay: j['for_day'] == null ? null : _date(j['for_day']),
    onLeave: j['on_leave'] == true,
  );
}

/// A class that does not take place on its class day.
class DayChange {
  const DayChange(this.day, this.state, [this.toDay]);
  final DateTime day;
  final String state; // moved / waits / cancelled
  final DateTime? toDay;

  factory DayChange.fromJson(Map<String, dynamic> j) =>
      DayChange(_date(j['day']), j['state'] as String, j['to_day'] == null ? null : _date(j['to_day']));

  String get text => switch (state) {
    'moved' => 'moved to ${shortDay(toDay!)}',
    'waits' => 'gets a new day later',
    _ => 'cancelled',
  };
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
    this.changes = const [],
    DateTime? joinedOn,
  }) : joinedOn = joinedOn ?? sessionStart;
  final List<DayMark> days;
  final DateTime sessionStart;
  final DateTime sessionEnd;
  final DateTime today;
  final List<int> classWeekdays; // ISO: 1 = Monday ... 7 = Sunday
  final List<DayChange> changes;
  final Map<String, String> holidays; // "2027-01-15" -> "Maghe Sankranti"
  final DateTime joinedOn; // class days before this don't count for this student

  factory DayByDay.fromJson(Map<String, dynamic> j) => DayByDay(
    [for (final d in j['days'] as List) DayMark.fromJson(d as Map<String, dynamic>)],
    sessionStart: _date(j['session_start']),
    sessionEnd: _date(j['session_end']),
    today: _date(j['today']),
    classWeekdays: [
      for (final d in (j['class_weekdays'] as List?) ?? const [1, 2, 3, 4, 5]) d as int,
    ],
    holidays: {for (final h in (j['holidays'] as List?) ?? const []) (h as Map)['date'] as String: h['name'] as String},
    changes: [for (final c in (j['changes'] as List?) ?? const []) DayChange.fromJson(c as Map<String, dynamic>)],
    joinedOn: j['joined_on'] == null ? null : _date(j['joined_on']),
  );

  /// The columns of the week table: the session's class weekdays, and others that got a class (a Saturday).
  List<int> get columns => weekColumns(classWeekdays, [
    for (final c in changes)
      if (c.toDay != null) c.toDay!.weekday,
    for (final d in days) d.date.weekday,
  ]);

  /// Every week of the session, start to end.
  List<SchoolWeek> get weeks => schoolWeeks(
    sessionStart,
    sessionEnd,
    today,
    days,
    weekdays: classWeekdays,
    columns: columns,
    holidays: holidays,
    changes: changes,
    joined: joinedOn,
  );

  /// Classes held so far that count for this student (from joining, up to today).
  int get heldSoFar => [
    for (final w in weeks)
      for (final d in w.days)
        if (!d.future) d.classes,
  ].fold(0, (a, b) => a + b);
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
    this.marks, {
    required this.inSession,
    required this.future,
    this.holiday,
    this.beforeJoining = false,
    this.usual = true,
    this.gone,
    this.comes = const [],
  });
  final DateTime date;
  final List<DayMark> marks; // empty = no attendance taken; two when a class was moved to a day that has one
  final bool inSession; // a class can be here: not outside the session, and not a free weekday
  final bool future;
  final String? holiday; // the holiday's name
  final bool beforeJoining; // before the student joined the class: not counted
  final DayChange? gone; // the class of this day was moved, cancelled, or waits for a new day
  final List<DateTime> comes; // the classes of these days take place here

  /// How many classes of this day count in this student's total.
  int get classes => !inSession || beforeJoining ? 0 : (_own ? 1 : 0) + comes.length;
  bool get _own => usual && holiday == null && gone == null;
  final bool usual; // a class weekday of the session
}

class SchoolWeek {
  const SchoolWeek(this.number, this.days);
  final int number; // 1, 2, 3...
  final List<SchoolDay> days; // one per class weekday, in the order of [columns]
}

DateTime _dayOnly(DateTime d) => DateTime(d.year, d.month, d.day);

/// The class weekdays in week order. A week starts on the first class day after a day without
/// class (Mon-Fri -> Mon..Fri; Sun-Thu -> Sun..Thu). Every day has class -> Mon..Sun.
/// [more]: other weekdays that got a class.
List<int> weekColumns(List<int> weekdays, [Iterable<int> more = const []]) {
  final set = (weekdays.isEmpty ? const [1, 2, 3, 4, 5] : weekdays).toSet();
  var first = 1;
  for (var d = 1; d <= 7; d++) {
    final before = d == 1 ? 7 : d - 1;
    if (set.contains(d) && !set.contains(before)) {
      first = d;
      break;
    }
  }
  final shown = {...set, ...more};
  return [
    for (var i = 0; i < 7; i++)
      if (shown.contains((first - 1 + i) % 7 + 1)) (first - 1 + i) % 7 + 1,
  ];
}

/// Builds every row of the student's week table, from the week the session starts in to the
/// week it ends in.
List<SchoolWeek> schoolWeeks(
  DateTime start,
  DateTime end,
  DateTime today,
  List<DayMark> marks, {
  List<int> weekdays = const [1, 2, 3, 4, 5],
  List<int>? columns,
  Map<String, String> holidays = const {},
  List<DayChange> changes = const [],
  DateTime? joined,
}) {
  final s = _dayOnly(start), e = _dayOnly(end), t = _dayOnly(today);
  final j = joined == null ? s : _dayOnly(joined);
  if (e.isBefore(s)) return const [];
  final usual = weekColumns(weekdays), shown = columns ?? usual;
  final byDay = <String, List<DayMark>>{};
  for (final m in marks) {
    (byDay[ymd(m.date)] ??= []).add(m);
  }
  // another time on the same day changes nothing here
  final gone = {
    for (final c in changes)
      if (c.toDay == null || ymd(c.toDay!) != ymd(c.day)) ymd(c.day): c,
  };
  final comes = <String, List<DateTime>>{};
  for (final c in gone.values) {
    if (c.toDay != null) (comes[ymd(c.toDay!)] ??= []).add(c.day);
  }
  // the first column's day on or before the start; DateTime(y, m, d + n) is safe across clock changes
  final back = (s.weekday - usual.first + 7) % 7;
  var weekStart = DateTime(s.year, s.month, s.day - back);
  final weeks = <SchoolWeek>[];
  while (!weekStart.isAfter(e)) {
    weeks.add(
      SchoolWeek(weeks.length + 1, [
        for (final c in shown)
          () {
            final d = DateTime(weekStart.year, weekStart.month, weekStart.day + (c - usual.first + 7) % 7);
            final key = ymd(d), here = usual.contains(c);
            return SchoolDay(
              d,
              byDay[key] ?? const [],
              usual: here,
              gone: gone[key],
              comes: comes[key] ?? const [],
              inSession: !d.isBefore(s) && !d.isAfter(e) && (here || comes.containsKey(key) || byDay.containsKey(key)),
              future: d.isAfter(t),
              holiday: holidays[key],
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

/// "10:30:00" -> "10:30"
String hm(Object? time) => time is String ? time.substring(0, 5) : '';

/// "10:30 to 11:30", empty without a time.
String timeText(Object? start, Object? end) => start == null ? '' : '${hm(start)} to ${hm(end)}';

/// "Room 204"; a name that says what it is stays as it is.
String? roomText(String? room) => room == null || !RegExp(r'^\d').hasMatch(room) ? room : 'Room $room';

const _days = ['Mon', 'Tue', 'Wed', 'Thu', 'Fri', 'Sat', 'Sun'];
const _months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];

/// "20 Jan"
String dayMonth(DateTime d) => '${d.day} ${_months[d.month - 1]}';

/// "Wed 20 Jan"
String shortDay(DateTime d) => '${_days[d.weekday - 1]} ${dayMonth(d)}';

/// "Wed 20 Jan 2027"
String niceDate(DateTime d) => '${shortDay(d)} ${d.year}';
