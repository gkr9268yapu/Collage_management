/// The blue "Upcoming activities" card on the home screen (GET /me/home, Stage 10a).
library;

import 'attendance_models.dart' show timeText;
import 'models.dart';

/// Student: work I haven't handed in. Admin: work due this week in any class.
class UpcomingWork {
  const UpcomingWork({
    required this.assignmentId,
    required this.offeringId,
    required this.subjectCode,
    required this.title,
    required this.isDq,
    required this.dueAt,
    this.sectionName,
    this.endAt,
    this.late = false,
  });

  final int assignmentId;
  final int offeringId;
  final String subjectCode;
  final String? sectionName;
  final String title;
  final bool isDq;
  final DateTime dueAt;
  final DateTime? endAt;

  /// The due date has passed; it can still be handed in until [endAt] (the late cut applies).
  final bool late;

  factory UpcomingWork.fromJson(Map<String, dynamic> j) => UpcomingWork(
    assignmentId: j['assignment_id'] as int,
    offeringId: j['offering_id'] as int,
    subjectCode: j['subject_code'] as String,
    sectionName: j['section_name'] as String?,
    title: j['title'] as String,
    isDq: j['kind'] == 'discussion',
    dueAt: parseUtc(j['due_at'] as String),
    endAt: j['end_at'] == null ? null : parseUtc(j['end_at'] as String),
    late: j['late'] as bool? ?? false,
  );
}

/// Teacher: one of my classes that meets today. Admin: a class whose attendance isn't taken yet.
class TodayClass {
  const TodayClass({
    required this.offeringId,
    required this.subjectCode,
    required this.subjectName,
    this.sectionName,
    this.taken = false,
    this.forDay,
    this.time = '',
    this.room,
    this.moved = false,
    this.teacher,
    this.substitute = false,
  });

  final int offeringId;
  final String subjectCode;
  final String subjectName;
  final String? sectionName;
  final bool taken;
  final String? forDay; // its class day, another date when the class was moved to today
  final String time; // "10:30 to 11:30", empty = not in the timetable yet
  final String? room;
  final bool moved;
  final String? teacher; // somebody else takes the class today
  final bool substitute; // ...and that is me: only this class, only today

  String get name => sectionName == null ? subjectCode : '$subjectCode · Section $sectionName';

  factory TodayClass.fromJson(Map<String, dynamic> j) => TodayClass(
    offeringId: j['offering_id'] as int,
    subjectCode: j['subject_code'] as String,
    subjectName: j['subject_name'] as String,
    sectionName: j['section_name'] as String?,
    taken: j['taken'] as bool? ?? false,
    forDay: j['for_day'] as String?,
    time: timeText(j['start'], j['end']),
    room: j['room'] as String?,
    moved: j['moved'] as bool? ?? false,
    teacher: j['teacher'] as String?,
    substitute: j['substitute'] as bool? ?? false,
  );
}

/// A notice with a date that is not over yet.
typedef ComingUp = ({int id, String text, DateTime day, String sentTo});

/// Teacher: a question under one of my documents that no teacher has answered.
class OpenQuestion {
  OpenQuestion.fromJson(Map<String, dynamic> j)
    : id = j['id'] as int,
      resourceId = j['resource_id'] as int,
      title = j['title'] as String,
      body = j['body'] as String,
      about = '${j['author']}, ${j['subject_code']}, section ${j['section_name']}',
      createdAt = parseUtc(j['created_at'] as String);
  final int id;
  final int resourceId;
  final String title; // of the document
  final String body;
  final String about; // "Asha Rai, IT101, section N"
  final DateTime createdAt;
}

class HomeCard {
  const HomeCard({
    this.work = const [],
    this.classesToday = const [],
    this.classesTotal = 0,
    this.classesTaken = 0,
    this.comingUp = const [],
    this.questions = const [],
  });

  final List<UpcomingWork> work;
  final List<TodayClass> classesToday;

  /// How many classes meet today (teacher: mine; admin: all), and how many have attendance.
  final int classesTotal;
  final int classesTaken;
  final List<ComingUp> comingUp;
  final List<OpenQuestion> questions;

  factory HomeCard.fromJson(Map<String, dynamic> j) => HomeCard(
    work: [for (final w in j['work'] as List? ?? const []) UpcomingWork.fromJson(w as Map<String, dynamic>)],
    classesToday: [
      for (final c in j['classes_today'] as List? ?? const []) TodayClass.fromJson(c as Map<String, dynamic>),
    ],
    classesTotal: j['classes_total'] as int? ?? 0,
    classesTaken: j['classes_taken'] as int? ?? 0,
    comingUp: [
      for (final c in (j['coming_up'] as List? ?? const []).cast<Map<String, dynamic>>())
        (
          id: c['id'] as int,
          text: c['text'] as String,
          day: DateTime.parse(c['event_date'] as String),
          sentTo: c['sent_to'] as String,
        ),
    ],
    questions: [for (final q in j['questions'] as List? ?? const []) OpenQuestion.fromJson(q as Map<String, dynamic>)],
  );
}

const _months = [
  'January',
  'February',
  'March',
  'April',
  'May',
  'June',
  'July',
  'August',
  'September',
  'October',
  'November',
  'December',
];

/// "16 November, 11:59 PM" in the phone's time (as in the design).
String cardDate(DateTime t) {
  final l = t.toLocal();
  final hour = l.hour % 12 == 0 ? 12 : l.hour % 12;
  final mm = l.minute.toString().padLeft(2, '0');
  return '${l.day} ${_months[l.month - 1]}, $hour:$mm ${l.hour < 12 ? 'AM' : 'PM'}';
}
