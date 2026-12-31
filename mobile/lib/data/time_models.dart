/// Arrival times by QR code (Stage 17), as the server sends them (see backend/app/schemas/staff_times.py). The times
/// of a day are the clock of the college and need no conversion; only "asked at" is UTC.
library;

import 'attendance_models.dart' show dayMonth, hm, timeText;
import 'employee_models.dart' show Who;
import 'models.dart' show parseUtc;

DateTime? _at(Object? v) => v == null ? null : DateTime.parse(v as String);
List<T> _list<T>(Object? v, T Function(Map<String, dynamic>) read) => [
  for (final x in v as List? ?? const []) read(x as Map<String, dynamic>),
];

/// "10:04"
String clock(DateTime t) => '${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}';

/// Of a person who works through the night, the next date is said: "06:00, 21 Jan". Null is a dash.
String clockOn(DateTime? t, DateTime day) => t == null
    ? '–'
    : t.year == day.year && t.month == day.month && t.day == day.day
    ? clock(t)
    : '${clock(t)}, ${dayMonth(t)}';

/// "25 min late", "1 h 5 min late"
String lateText(int minutes) =>
    minutes < 60 ? '$minutes min late' : '${minutes ~/ 60} h${minutes % 60 == 0 ? '' : ' ${minutes % 60} min'} late';

const _halves = {'day': 'On leave', 'first': 'First half on leave', 'second': 'Second half on leave'};

/// What the server says after a scan.
class ScanResult {
  ScanResult(Map<String, dynamic> j) : kind = j['kind'] as String, at = _at(j['at'])!, late = j['late'] as int?;
  final String kind; // arrived / left / again (a second scan within 2 minutes changes nothing)
  final DateTime at;
  final int? late; // minutes
}

/// "I forgot to scan."
class TimeRequest {
  TimeRequest(Map<String, dynamic> j)
    : id = j['id'] as int,
      day = _at(j['day'])!,
      arrived = _at(j['arrived'])!,
      left = _at(j['left']),
      reason = j['reason'] as String,
      status = j['status'] as String,
      askedAt = parseUtc(j['asked_at'] as String),
      answer = j['answer'] as String?;
  final int id;
  final DateTime day, arrived;
  final DateTime? left;
  final String reason;
  final String status; // waiting / done / refused / taken_back
  final DateTime askedAt;
  final String? answer;

  bool get waiting => status == 'waiting';

  /// "10:05 to 17:00"
  String get text => '${clockOn(arrived, day)}${left == null ? '' : ' to ${clockOn(left, day)}'}';
}

/// One day of one person.
class StaffDay {
  StaffDay(Map<String, dynamic> j)
    : day = _at(j['day'])!,
      state = j['state'] as String,
      arrived = _at(j['arrived']),
      left = _at(j['left']),
      starts = j['starts'] == null ? null : hm(j['starts']),
      late = j['late'] as int?,
      leave = _halves[j['leave']],
      holiday = j['holiday'] as String?,
      typedBy = j['typed_by'] as String?,
      reason = j['reason'] as String?,
      scans = [for (final x in j['scans'] as List) DateTime.parse(x as String)],
      otherPhone = j['other_phone'] as bool,
      request = j['request'] == null ? null : TimeRequest(j['request'] as Map<String, dynamic>),
      mayAsk = j['may_ask'] as bool,
      mayCorrect = j['may_correct'] as bool;
  final DateTime day;
  final String state; // here / open / missing / absent / leave / holiday / free
  final DateTime? arrived, left;
  final String? starts; // when the person had to be here; null = no late mark on this day
  final int? late; // minutes
  final String? leave; // in words
  final String? holiday;
  final String? typedBy, reason; // who corrected it, and why
  final List<DateTime> scans; // what was really scanned
  final bool otherPhone;
  final TimeRequest? request; // the last one of this day
  final bool mayAsk, mayCorrect;

  /// A free day without anything is not worth a line.
  bool get shown => state != 'free' || scans.isNotEmpty || request != null;

  /// Below the times: who wrote it and why, and what was really scanned.
  List<String> get notes => [
    if (typedBy != null)
      'Written by $typedBy: $reason'
          '${state == 'absent'
              ? ''
              : scans.isEmpty
              ? ' (no scan)'
              : ' (scanned ${scans.map((s) => clockOn(s, day)).join(', ')})'}',
    if (request?.status == 'waiting') 'Asked for ${request!.text}: ${request!.reason}',
    if (request?.status == 'refused') '${request!.text} was not confirmed: ${request!.answer}',
  ];
}

/// One month of one person. The own month also has [today]; the month of somebody else has the [phone].
class MonthTimes {
  MonthTimes(Map<String, dynamic> j)
    : month = _at(j['month'])!,
      days = _list(j['days'], StaffDay.new),
      here = (j['total'] as Map)['here'] as int,
      late = (j['total'] as Map)['late'] as int,
      lateMinutes = (j['total'] as Map)['late_minutes'] as int,
      missing = (j['total'] as Map)['missing'] as int,
      absent = (j['total'] as Map)['absent'] as int,
      leave = ((j['total'] as Map)['leave'] as num).toDouble(),
      hours = timeText(j['starts'], j['ends']),
      partTime = j['part_time'] as bool,
      allowed = j['allowed'] as int,
      since = _at(j['since']),
      today = j['today'] == null ? null : StaffDay(j['today'] as Map<String, dynamic>),
      whyNotScan = j['why_not_scan'] as String?,
      phone = (j['phone'] as Map?)?['name'] as String?,
      phoneSince = _at((j['phone'] as Map?)?['since']),
      whyNotCorrect = j['why_not_correct'] as String?;
  final DateTime month; // the first day
  final List<StaffDay> days; // the last day first
  final int here, late, lateMinutes, missing, absent;
  final double leave;
  final String hours; // "10:00 to 17:00"
  final bool partTime;
  final int allowed; // minutes late that are still on time
  final DateTime? since; // null = nobody has scanned at the college yet
  final StaffDay? today;
  final String? whyNotScan;
  final String? phone; // the usual one
  final DateTime? phoneSince;
  final String? whyNotCorrect;
}

/// Somebody on the page Today.
class TodayPerson {
  TodayPerson(Map<String, dynamic> j)
    : who = Who.fromJson(j['employee'] as Map<String, dynamic>),
      isTeacher = j['kind'] == 'teacher',
      position = j['position'] as String?,
      departmentId = j['department_id'] as int?,
      department = j['department'] as String?,
      state = j['state'] as String,
      arrived = _at(j['arrived']),
      left = _at(j['left']),
      starts = j['starts'] == null ? null : hm(j['starts']),
      late = j['late'] as int?,
      leave = _halves[j['leave']],
      otherPhone = j['other_phone'] as bool;
  final Who who;
  final bool isTeacher;
  final String? position;
  final int? departmentId;
  final String? department;
  final String state; // here / left / late (should be here by now) / not_yet / leave / free
  final DateTime? arrived, left;
  final String? starts;
  final int? late;
  final String? leave;
  final bool otherPhone;
}

typedef TodayPage = ({DateTime day, DateTime now, DateTime? since, List<TodayPerson> people});
TodayPage todayPage(Map<String, dynamic> j) =>
    (day: _at(j['day'])!, now: _at(j['now'])!, since: _at(j['since']), people: _list(j['people'], TodayPerson.new));

// ---------- the page Missing records ----------
class MissingClass {
  MissingClass(Map<String, dynamic> j)
    : offeringId = j['offering_id'] as int,
      forDay = _at(j['for_day'])!,
      day = _at(j['day'])!,
      time = timeText(j['start'], j['end']),
      subject = j['subject'] as String,
      section = j['section'] as String;
  final int offeringId;
  final DateTime forDay, day;
  final String time, subject, section;

  /// "Database, BIT-N, 10:30 to 11:30"
  String get text => ['$subject, $section', if (time.isNotEmpty) time].join(', ');
}

/// A working day of somebody without a scan.
class MissingDay {
  MissingDay(Map<String, dynamic> j)
    : who = Who.fromJson(j['employee'] as Map<String, dynamic>),
      day = _at(j['day'])!,
      starts = j['starts'] == null ? null : hm(j['starts']),
      classes = _list(j['classes'], MissingClass.new),
      mayCorrect = j['may_correct'] as bool,
      whyNot = j['why_not'] as String?;
  final Who who;
  final DateTime day;
  final String? starts;
  final List<MissingClass> classes; // whose attendance this teacher took
  final bool mayCorrect;
  final String? whyNot;
}

class WaitingTime {
  WaitingTime(Map<String, dynamic> j)
    : who = Who.fromJson(j['employee'] as Map<String, dynamic>),
      request = TimeRequest(j['request'] as Map<String, dynamic>),
      scans = [for (final x in j['scans'] as List) DateTime.parse(x as String)],
      mayCorrect = j['may_correct'] as bool,
      whyNot = j['why_not'] as String?;
  final Who who;
  final TimeRequest request;
  final List<DateTime> scans;
  final bool mayCorrect;
  final String? whyNot;
}

/// A class without attendance that was not cancelled.
class EmptyClass extends MissingClass {
  EmptyClass(super.j)
    : teachers = _list(j['teachers'], Who.fromJson),
      until = _at(j['until'])!,
      taught = switch (j['taught']) {
        final Map<String, dynamic> t =>
          '${(t['teacher'] as Map)['full_name']} taught it, confirmed by ${t['by']}: ${t['reason']}. '
              'The admin adds the attendance.',
        _ => null,
      },
      mayConfirm = j['may_confirm'] as bool,
      mayUndo = j['may_undo'] as bool,
      whyNot = j['why_not'] as String?;
  final List<Who> teachers;
  final DateTime until; // so long the teacher can still add the attendance
  final String? taught; // confirmed: in words
  final bool mayConfirm, mayUndo;
  final String? whyNot;
}

class MissingPage {
  MissingPage(Map<String, dynamic> j)
    : month = _at(j['month'])!,
      since = _at(j['since']),
      asked = _list(j['asked'], WaitingTime.new),
      noScan = _list(j['no_scan'], MissingDay.new),
      taken = _list(j['taken'], MissingDay.new),
      classes = _list(j['classes'], EmptyClass.new),
      before = j['before'] as int;
  final DateTime month;
  final DateTime? since;
  final List<WaitingTime> asked; // of every month
  final List<MissingDay> noScan;
  final List<MissingDay> taken; // attendance taken, but no scan
  final List<EmptyClass> classes;
  final int before; // how much is still open in the month before
}
