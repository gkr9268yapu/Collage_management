/// Grades as the server sends them (backend/app/schemas/grades.py).
library;

import 'admin_models.dart';
import 'attendance_models.dart' show Score;

double? _num(Object? v) => v == null ? null : (v as num).toDouble();

/// 76.0 -> "76", 4.8 -> "4.8"
String num2(double v) {
  final r = double.parse(v.toStringAsFixed(2));
  return r == r.roundToDouble() ? r.toInt().toString() : r.toString();
}

/// One part of a subject's total. id null = attendance, or the DQ / assignment marks added up.
class Part {
  const Part({
    this.id,
    required this.name,
    required this.type,
    required this.maxMarks,
    required this.typed,
    this.classOnly = false,
  });
  final int? id;
  final String name;
  final String type; // attendance / assignment / discussion / exam / other
  final double maxMarks;
  final bool typed; // the teacher types the marks
  final bool classOnly; // an extra part of this class; its teacher may change it

  factory Part.fromJson(Map<String, dynamic> j) => Part(
    id: j['id'] as int?,
    name: j['name'] as String,
    type: j['type'] as String,
    maxMarks: _num(j['max_marks'])!,
    typed: j['typed'] as bool,
    classOnly: j['class_only'] as bool? ?? false,
  );

  bool get isAttendance => type == 'attendance';

  Map<String, dynamic> toJson() => {'id': id, 'name': name, 'type': type, 'max_marks': maxMarks};

  static const typeLabels = {
    'discussion': 'From DQ marks',
    'assignment': 'From assignment marks',
    'other': 'Typed by the teacher',
    'exam': 'Exam (typed by the teacher)',
  };
}

class GradeParts {
  const GradeParts(this.subjectId, this.parts, this.totalMax);
  final int subjectId;
  final List<Part> parts; // attendance first
  final double totalMax;
  factory GradeParts.fromJson(Map<String, dynamic> j) => GradeParts(j['subject_id'] as int, [
    for (final p in j['parts'] as List) Part.fromJson(p as Map<String, dynamic>),
  ], _num(j['total_max'])!);
}

class ScaleRow {
  const ScaleRow({required this.letter, required this.minPercent, required this.points, this.description});
  final String letter;
  final double minPercent;
  final double points;
  final String? description;
  factory ScaleRow.fromJson(Map<String, dynamic> j) => ScaleRow(
    letter: j['letter'] as String,
    minPercent: _num(j['min_percent'])!,
    points: _num(j['points'])!,
    description: j['description'] as String?,
  );
  Map<String, dynamic> toJson() => {
    'letter': letter,
    'min_percent': minPercent,
    'points': points,
    'description': description,
  };
}

/// One assignment or DQ in a student's grades.
class ItemMark {
  const ItemMark({
    required this.assignmentId,
    required this.isDq,
    required this.label,
    required this.weekNo,
    required this.title,
    required this.maxMarks,
    required this.marks,
    required this.status,
    required this.outsideApp,
    required this.counted,
  });
  final int assignmentId;
  final bool isDq;
  final String label; // "W1 DQ2", "Week 3"
  final int weekNo;
  final String title;
  final double maxMarks;
  final double? marks; // null = blank
  final String status;
  final bool outsideApp;
  final bool counted;

  factory ItemMark.fromJson(Map<String, dynamic> j) => ItemMark(
    assignmentId: j['assignment_id'] as int,
    isDq: j['kind'] == 'discussion',
    label: j['label'] as String,
    weekNo: j['week_no'] as int,
    title: j['title'] as String,
    maxMarks: _num(j['max_marks'])!,
    marks: _num(j['marks']),
    status: j['status'] as String,
    outsideApp: j['outside_app'] as bool,
    counted: j['counted'] as bool,
  );

  /// Never handed in and closed: counts 0. (An answer that waits for its mark is not a 0.)
  bool get missed => marks == null && counted && status == 'missing';

  /// "8 / 10", "– / 10" (blank)
  String get text => '${marks == null ? '–' : num2(marks!)} / ${num2(maxMarks)}';
}

class PartMark {
  const PartMark({
    this.componentId,
    required this.name,
    required this.type,
    required this.maxMarks,
    this.earned,
    this.note,
  });
  final int? componentId;
  final String name;
  final String type;
  final double maxMarks;
  final double? earned;
  final String? note;
  factory PartMark.fromJson(Map<String, dynamic> j) => PartMark(
    componentId: j['component_id'] as int?,
    name: j['name'] as String,
    type: j['type'] as String,
    maxMarks: _num(j['max_marks'])!,
    earned: _num(j['earned']),
    note: j['note'] as String?,
  );
}

/// The running total: the marks given until now, of everything that can be earned until now.
class SoFar {
  const SoFar(this.total, this.maxTotal);
  final double? total; // null = no marks at all yet
  final double maxTotal;
  static SoFar? fromJson(Object? j) =>
      j == null ? null : SoFar(_num((j as Map<String, dynamic>)['total']), _num(j['max_total'])!);

  /// "27 / 230"
  String get text => '${total == null ? '–' : num2(total!)} / ${num2(maxTotal)}';
}

class Grade {
  const Grade({
    required this.total,
    required this.maxTotal,
    required this.percent,
    this.letter,
    this.points,
    this.description,
  });
  final double total;
  final double maxTotal;
  final double percent;
  final String? letter;
  final double? points;
  final String? description;
  factory Grade.fromJson(Map<String, dynamic> j) => Grade(
    total: _num(j['total'])!,
    maxTotal: _num(j['max_total'])!,
    percent: _num(j['percent'])!,
    letter: j['letter'] as String?,
    points: _num(j['points']),
    description: j['description'] as String?,
  );

  /// "72.8 / 100 · 72.8% · C (2.00)"
  String get text =>
      '${num2(total)} / ${num2(maxTotal)} · ${num2(percent)}%${letter == null ? '' : ' · $letter (${points!.toStringAsFixed(2)})'}';
}

class StudentBrief {
  const StudentBrief(this.id, this.studentNo, this.fullName);
  final int id;
  final String studentNo;
  final String fullName;
  factory StudentBrief.fromJson(Map<String, dynamic> j) =>
      StudentBrief(j['id'] as int, j['student_no'] as String, j['full_name'] as String);
}

class StudentGrades {
  const StudentGrades({
    required this.offering,
    required this.student,
    required this.dqs,
    required this.assignments,
    required this.parts,
    required this.attendance,
    required this.grade,
    this.soFar,
    this.sessionEnded = false,
    this.published = false,
  });
  final Offering offering;
  final StudentBrief student;
  final List<ItemMark> dqs;
  final List<ItemMark> assignments;
  final List<PartMark> parts;
  final Score attendance;

  /// null until the session ends (students: until the grades are published too).
  final Grade? grade;
  final SoFar? soFar;
  final bool sessionEnded;
  final bool published;

  factory StudentGrades.fromJson(Map<String, dynamic> j) => StudentGrades(
    offering: Offering.fromJson(j['offering'] as Map<String, dynamic>),
    student: StudentBrief.fromJson(j['student'] as Map<String, dynamic>),
    dqs: [for (final d in j['dqs'] as List) ItemMark.fromJson(d as Map<String, dynamic>)],
    assignments: [for (final a in j['assignments'] as List) ItemMark.fromJson(a as Map<String, dynamic>)],
    parts: [for (final p in j['parts'] as List) PartMark.fromJson(p as Map<String, dynamic>)],
    attendance: Score.fromJson(j['attendance'] as Map<String, dynamic>),
    grade: _grade(j['grade']),
    soFar: SoFar.fromJson(j['so_far']),
    sessionEnded: j['session_ended'] as bool? ?? false,
    published: j['published'] as bool? ?? false,
  );

  /// Every week of the session (more if work was given in a later week).
  int get weeks => [...dqs, ...assignments].fold(offering.weeks, (m, i) => i.weekNo > m ? i.weekNo : m);

  /// The parts typed by the teacher (Class activity, exams ...).
  List<PartMark> get typedParts => parts.where((p) => p.type == 'exam' || p.type == 'other').toList();
  PartMark get attendancePart => parts.firstWhere((p) => p.type == 'attendance');
}

class GradebookRow {
  const GradebookRow(this.student, this.parts, this.grade, this.soFar, this.corrections);
  final StudentBrief student;
  final List<double?> parts;
  final Grade? grade; // null until the session ends
  final SoFar? soFar;
  final List<Correction?> corrections; // for each part
  factory GradebookRow.fromJson(Map<String, dynamic> j) => GradebookRow(
    StudentBrief.fromJson(j['student'] as Map<String, dynamic>),
    [for (final v in j['parts'] as List) _num(v)],
    _grade(j['grade']),
    SoFar.fromJson(j['so_far']),
    [for (final c in j['corrections'] as List? ?? const []) Correction.read(c)],
  );

  Correction? correction(int part) => part < corrections.length ? corrections[part] : null;
}

class Gradebook {
  const Gradebook(
    this.offering,
    this.parts,
    this.students,
    this.canEdit, {
    this.sessionEnded = false,
    this.published = false,
    this.publishedAt,
    this.canPublish = false,
  });
  final Offering offering;
  final List<Part> parts;
  final List<GradebookRow> students;
  final bool canEdit;

  /// The admin marked the session completed: attendance marks and totals are in.
  final bool sessionEnded;

  /// Students can see the final total and the letter.
  final bool published;
  final DateTime? publishedAt;
  final bool canPublish;

  factory Gradebook.fromJson(Map<String, dynamic> j) => Gradebook(
    Offering.fromJson(j['offering'] as Map<String, dynamic>),
    [for (final p in j['parts'] as List) Part.fromJson(p as Map<String, dynamic>)],
    [for (final r in j['students'] as List) GradebookRow.fromJson(r as Map<String, dynamic>)],
    j['can_edit'] as bool,
    sessionEnded: j['session_ended'] as bool? ?? false,
    published: j['published'] as bool? ?? false,
    publishedAt: j['published_at'] == null ? null : DateTime.parse(j['published_at'] as String),
    canPublish: j['can_publish'] as bool? ?? false,
  );
}

class MyGradeSummary {
  const MyGradeSummary(this.offering, this.grade, this.soFar);
  final Offering offering;
  final Grade? grade; // null until published
  final SoFar? soFar;
  factory MyGradeSummary.fromJson(Map<String, dynamic> j) => MyGradeSummary(
    Offering.fromJson(j['offering'] as Map<String, dynamic>),
    _grade(j['grade']),
    SoFar.fromJson(j['so_far']),
  );
}

Grade? _grade(Object? j) => j == null ? null : Grade.fromJson(j as Map<String, dynamic>);
