/// The timetable and Class control as the server sends them (see backend/app/schemas/timetable.py).
library;

import 'admin_models.dart';
import 'attendance_models.dart';
import 'models.dart' show Brief, parseUtc;

DateTime? _date(Object? v) => v == null ? null : DateTime.parse(v as String);
List<T> _list<T>(Object? v, T Function(Map<String, dynamic>) read) => [
  for (final x in v! as List) read(x as Map<String, dynamic>),
];

/// One hour of the college's list: "Day 1" is the first class of the Day shift.
class ClassHour {
  const ClassHour({
    this.id,
    required this.shift,
    this.number = 0,
    required this.start,
    required this.end,
    this.used = 0,
  });
  final int? id; // null = a new one
  final String shift;
  final int number;
  final String start, end; // "10:30"
  final int used; // how many classes use it: they follow when the time changes

  String get name => '$shift $number, $start to $end';

  factory ClassHour.fromJson(Map<String, dynamic> j) => ClassHour(
    id: j['id'] as int,
    shift: j['shift'] as String,
    number: j['number'] as int,
    start: hm(j['start']),
    end: hm(j['end']),
    used: j['used'] as int? ?? 0,
  );
}

/// When and where a class meets. [weekday] 0 = every class day.
class ClassTime {
  const ClassTime({this.weekday = 0, this.hourId, required this.start, required this.end, this.room});
  final int weekday;
  final int? hourId;
  final String start, end;
  final String? room;

  String get text => ['$start to $end', ?roomText(room)].join(', ');

  factory ClassTime.fromJson(Map<String, dynamic> j) => ClassTime(
    weekday: j['weekday'] as int? ?? 0,
    hourId: j['hour_id'] as int?,
    start: hm(j['start']),
    end: hm(j['end']),
    room: j['room'] as String?,
  );
}

const weekdayNames = ['Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday'];

class ClassTimes {
  const ClassTimes(this.weekdays, this.usual, this.days);
  final List<int> weekdays; // the class days of the session
  final ClassTime? usual;
  final List<ClassTime> days; // single weekdays that are different

  String get text => usual == null && days.isEmpty
      ? 'No time yet'
      : [if (usual != null) usual!.text, for (final d in days) '${weekdayNames[d.weekday - 1]}: ${d.text}'].join('\n');

  factory ClassTimes.fromJson(Map<String, dynamic> j) => ClassTimes(
    (j['class_weekdays'] as List).cast<int>(),
    j['usual'] == null ? null : ClassTime.fromJson(j['usual'] as Map<String, dynamic>),
    _list(j['days'], ClassTime.fromJson),
  );
}

/// One class of one class day.
class Meeting {
  const Meeting({
    required this.offeringId,
    required this.forDay,
    required this.day,
    required this.time,
    required this.start,
    required this.room,
    required this.state,
    required this.holiday,
    required this.reason,
    required this.subject,
    required this.section,
    required this.sectionId,
    required this.over,
    required this.teachers,
    required this.substitute,
    required this.changed,
    required this.usualTime,
    required this.usualStart,
    required this.usualRoom,
    required this.saved,
    this.leave,
  });
  final int offeringId;
  final DateTime forDay; // its class day in the timetable
  final DateTime? day; // when it takes place; null = it does not
  final String time; // "10:30 to 11:30", or empty
  final String start;
  final String? room;
  final String state; // usual / holiday / cancelled / waits / moved
  final String? holiday;
  final String? reason;
  final Brief subject;
  final String section; // "BIT-N"
  final int sectionId;
  final bool over; // the session is completed
  final List<PersonBrief> teachers;
  final PersonBrief? substitute;
  final bool changed; // moved, cancelled, or given to another teacher
  final String usualTime, usualStart; // as in the timetable, before the change
  final String? usualRoom;
  final bool saved; // attendance is taken
  final String? leave; // the teacher is on leave: approved / waiting. Only in Class control

  factory Meeting.fromJson(Map<String, dynamic> j) {
    final section = j['section'] as Map<String, dynamic>;
    return Meeting(
      offeringId: j['offering_id'] as int,
      forDay: _date(j['for_day'])!,
      day: _date(j['day']),
      time: timeText(j['start'], j['end']),
      start: hm(j['start']),
      room: j['room'] as String?,
      state: j['state'] as String,
      holiday: j['holiday'] as String?,
      reason: j['reason'] as String?,
      subject: Brief.fromJson(j['subject'] as Map<String, dynamic>),
      section: '${j['program']}-${section['name']}',
      sectionId: section['id'] as int,
      over: j['session_status'] == 'completed',
      teachers: _list(j['teachers'], PersonBrief.fromJson),
      substitute: j['substitute'] == null ? null : PersonBrief.fromJson(j['substitute'] as Map<String, dynamic>),
      changed: j['change_id'] != null || j['substitute'] != null,
      usualTime: timeText(j['usual_start'], j['usual_end']),
      usualStart: hm(j['usual_start']),
      usualRoom: j['usual_room'] as String?,
      saved: j['saved'] as bool? ?? false,
      leave: j['leave'] as String?,
    );
  }

  String get key => '$offeringId:${ymd(forDay)}';
  Map<String, Object> get asked => {'offering_id': offeringId, 'for_day': ymd(forDay)};
  bool on(DateTime date) => day != null && ymd(day!) == ymd(date);
  String get teacherNames => teachers.isEmpty ? 'No teacher yet' : teachers.map((t) => t.fullName).join(', ');

  /// On its old day a class stands at its old time and in its old room.
  String timeOn(DateTime date) => on(date) ? time : usualTime;
  String startOn(DateTime date) => on(date) ? start : usualStart;
  String? roomOn(DateTime date) => roomText(on(date) ? room : usualRoom);

  /// The words for a class that is not as in the timetable, seen on [date].
  String? stateText(DateTime date) => switch (state) {
    'holiday' => holiday ?? 'Holiday',
    'cancelled' => 'Cancelled',
    'waits' => 'New day later',
    'moved' when day != null && ymd(day!) == ymd(forDay) => 'Another time or room',
    'moved' => on(date) ? 'Moved from ${shortDay(forDay)}' : 'Moved to ${shortDay(day!)}',
    _ => null,
  };
}

class ClassWithoutTime {
  const ClassWithoutTime(this.offeringId, this.subject, this.section, this.teachers);
  final int offeringId;
  final String subject;
  final String section;
  final List<PersonBrief> teachers;
  factory ClassWithoutTime.fromJson(Map<String, dynamic> j) => ClassWithoutTime(
    j['offering_id'] as int,
    (j['subject'] as Map)['name'] as String,
    '${j['program']}-${(j['section'] as Map)['name']}',
    _list(j['teachers'], PersonBrief.fromJson),
  );
}

/// Sunday to Saturday.
class WeekPage {
  const WeekPage(this.first, this.last, this.today, this.days, this.classes, this.noTime);
  final DateTime first, last, today;
  final List<({DateTime date, String? holiday})> days;
  final List<Meeting> classes;
  final List<ClassWithoutTime> noTime;

  factory WeekPage.fromJson(Map<String, dynamic> j) => WeekPage(
    _date(j['first'])!,
    _date(j['last'])!,
    _date(j['today'])!,
    _list(j['days'], (d) => (date: _date(d['date'])!, holiday: d['holiday'] as String?)),
    _list(j['classes'], Meeting.fromJson),
    _list(j['no_time'], ClassWithoutTime.fromJson),
  );

  /// The classes of a day, and those that went away from it, in the order of the time.
  List<Meeting> of(DateTime date) => [
    for (final m in classes)
      if (m.on(date) || ymd(m.forDay) == ymd(date)) m,
  ]..sort((a, b) => '${a.startOn(date)} ${a.section}'.compareTo('${b.startOn(date)} ${b.section}'));
}

class TimetableChoices {
  const TimetableChoices(this.sections, this.teachers, this.rooms, this.hours, this.startDay);
  final List<({int id, String name})> sections;
  final List<PersonBrief> teachers;
  final List<String> rooms;
  final List<ClassHour> hours;
  final DateTime startDay;
  factory TimetableChoices.fromJson(Map<String, dynamic> j) => TimetableChoices(
    _list(j['sections'], (s) => (id: s['id'] as int, name: s['name'] as String)),
    _list(j['teachers'], PersonBrief.fromJson),
    (j['rooms'] as List).cast<String>(),
    _list(j['hours'], ClassHour.fromJson),
    _date(j['start_day'])!,
  );
}

// ---------- Class control ----------
class ControlDay {
  const ControlDay(this.day, this.today, this.holiday, this.classes);
  final DateTime day, today;
  final String? holiday;
  final List<Meeting> classes;
  factory ControlDay.fromJson(Map<String, dynamic> j) =>
      ControlDay(_date(j['day'])!, _date(j['today'])!, j['holiday'] as String?, _list(j['classes'], Meeting.fromJson));
}

class FreeDay {
  const FreeDay(this.date, this.clashes, this.holiday);
  final DateTime date;
  final int clashes; // 0 = free for everybody
  final String? holiday;
  bool get free => clashes == 0 && holiday == null;
  factory FreeDay.fromJson(Map<String, dynamic> j) =>
      FreeDay(_date(j['date'])!, j['clashes'] as int, j['holiday'] as String?);
}

class FreeTeacher {
  const FreeTeacher(this.teacher, this.busy);
  final PersonBrief teacher;
  final String? busy; // what this teacher has at that time

  /// "free", "teaches ...", "asked for leave on this day"
  String get text => busy == null
      ? 'free'
      : busy!.startsWith('Asked for leave')
      ? 'asked for leave on this day'
      : 'teaches $busy';
  factory FreeTeacher.fromJson(Map<String, dynamic> j) =>
      FreeTeacher(PersonBrief.fromJson(j['teacher'] as Map<String, dynamic>), j['busy'] as String?);
}

/// What the admin should know before saving, and the message that goes out.
class DecisionCheck {
  const DecisionCheck(this.warnings, this.notes, this.message, this.messages, this.needsReason);
  final List<String> warnings, notes;
  final String? message; // null = nobody is told
  final int messages;
  final bool needsReason;
  factory DecisionCheck.fromJson(Map<String, dynamic> j) => DecisionCheck(
    (j['warnings'] as List).cast<String>(),
    (j['notes'] as List).cast<String>(),
    j['message'] as String?,
    j['messages'] as int,
    j['needs_reason'] as bool,
  );
}

class DecidedClass {
  const DecidedClass(this.changeId, this.forDay, this.subject, this.section, this.toDay, this.about, this.open);
  final int changeId;
  final DateTime forDay;
  final String subject, section;
  final DateTime? toDay;
  final String about; // the new day, time, room and teacher, or why it is not valid any more
  final bool open;

  factory DecidedClass.fromJson(Map<String, dynamic> j) {
    final to = _date(j['to_day']), time = timeText(j['start'], j['end']);
    return DecidedClass(
      j['change_id'] as int,
      _date(j['for_day'])!,
      j['subject'] as String,
      j['section'] as String,
      to,
      [
        '${shortDay(_date(j['for_day'])!)}${to == null ? '' : ' to ${shortDay(to)}'}',
        if (time.isNotEmpty) time,
        ?roomText(j['room'] as String?),
        ?(j['teacher'] as String?),
        if (j['open'] != true) 'not valid any more: ${j['end_reason'] ?? 'taken back'} (${j['ended_by']})',
      ].join(', '),
      j['open'] as bool,
    );
  }
}

class Decision {
  const Decision({
    required this.id,
    required this.kind,
    required this.day,
    required this.reason,
    required this.madeBy,
    required this.madeAt,
    required this.warned,
    required this.canTakeBack,
    required this.classes,
    required this.teacher,
  });
  final int id;
  final String kind; // move / cancel / substitute
  final DateTime day;
  final String? reason;
  final String madeBy;
  final DateTime madeAt;
  final bool warned;
  final bool canTakeBack;
  final List<DecidedClass> classes;
  final String? teacher;

  factory Decision.fromJson(Map<String, dynamic> j) => Decision(
    id: j['id'] as int,
    kind: j['kind'] as String,
    day: _date(j['day'])!,
    reason: j['reason'] as String?,
    madeBy: j['made_by'] as String,
    madeAt: parseUtc(j['made_at'] as String),
    warned: j['warned'] as bool,
    canTakeBack: j['can_take_back'] as bool,
    classes: _list(j['classes'], DecidedClass.fromJson),
    teacher: ((j['classes'] as List).firstOrNull as Map?)?['teacher'] as String?,
  );

  List<DecidedClass> get open => [
    for (final c in classes)
      if (c.open) c,
  ];

  String get label => switch (kind) {
    'move' => classes.any((c) => c.toDay != null) ? 'Moved' : 'Moved, day later',
    'cancel' => 'Cancelled',
    _ => 'Another teacher',
  };

  String get title {
    final days = {for (final c in classes) c.toDay};
    final what = classes.length == 1
        ? '${classes.first.subject}, ${classes.first.section}'
        : '${classes.length} classes';
    final to = kind == 'move' && days.length == 1 && days.first != null ? ' to ${shortDay(days.first!)}' : '';
    return '$what, ${shortDay(day)}$to${kind == 'substitute' && teacher != null ? ': $teacher' : ''}';
  }
}

/// Classes that wait for a new day: chosen later, or lost by a holiday of the session.
class Waiting {
  const Waiting(this.day, this.why, this.classes);
  final DateTime day;
  final String why;
  final List<Meeting> classes;
  factory Waiting.fromJson(Map<String, dynamic> j) => Waiting(
    _date(j['day'])!,
    j['holiday'] != null ? 'Holiday: ${j['holiday']}' : j['reason'] as String? ?? '',
    _list(j['classes'], Meeting.fromJson),
  );
}

class ControlRecord {
  const ControlRecord(this.waiting, this.decisions, this.more);
  final List<Waiting> waiting;
  final List<Decision> decisions;
  final bool more;
  factory ControlRecord.fromJson(Map<String, dynamic> j) =>
      ControlRecord(_list(j['waiting'], Waiting.fromJson), _list(j['decisions'], Decision.fromJson), j['more'] as bool);
}
