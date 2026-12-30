/// Data shapes used by the admin screens (Students, Teachers, Course).
library;

import 'package:excel/excel.dart';

import 'student_details.dart';

import 'assignment_models.dart' show niceDateTime;
import 'models.dart';

int _id(Map<String, dynamic> j) => j['id'] as int;
Brief? _brief(Object? j) => j == null ? null : Brief.fromJson(j as Map<String, dynamic>);

class Program {
  const Program({required this.id, required this.code, required this.name, this.totalCredits, required this.isActive});
  final int id;
  final String code;
  final String name;
  final String? totalCredits; // credits needed to finish, as text, e.g. "120.0"
  final bool isActive;

  factory Program.fromJson(Map<String, dynamic> j) => Program(
    id: _id(j),
    code: j['code'] as String,
    name: j['name'] as String,
    totalCredits: j['total_credits'] as String?,
    isActive: j['is_active'] as bool,
  );
  String get label => '$code – $name';
}

class Subject {
  const Subject({
    required this.id,
    required this.programId,
    required this.code,
    required this.name,
    this.credits,
    required this.isActive,
  });
  final int id;
  final int programId;
  final String code;
  final String name;
  final String? credits; // the server sends a decimal as text, e.g. "3.0"
  final bool isActive;

  factory Subject.fromJson(Map<String, dynamic> j) => Subject(
    id: _id(j),
    programId: j['program_id'] as int,
    code: j['code'] as String,
    name: j['name'] as String,
    credits: j['credits']?.toString(),
    isActive: j['is_active'] as bool,
  );
  String get label => '$code – $name';
}

class Section {
  const Section({
    required this.id,
    required this.programId,
    required this.name,
    this.batchYear,
    this.seats,
    required this.isActive,
  });
  final int id;
  final int programId;
  final String name;
  final int? batchYear;
  final int? seats; // null = no limit
  final bool isActive;

  factory Section.fromJson(Map<String, dynamic> j) => Section(
    id: _id(j),
    programId: j['program_id'] as int,
    name: j['name'] as String,
    batchYear: j['batch_year'] as int?,
    seats: j['seats'] as int?,
    isActive: j['is_active'] as bool,
  );
  String get label => batchYear == null ? name : '$name ($batchYear)';
}

enum SessionStatus {
  planned,
  current,
  completed;

  static SessionStatus parse(String v) => SessionStatus.values.byName(v);
  String get label => switch (this) {
    SessionStatus.planned => 'Planned',
    SessionStatus.current => 'Current',
    SessionStatus.completed => 'Completed',
  };

  /// planned -> current -> completed
  SessionStatus? get next => switch (this) {
    SessionStatus.planned => SessionStatus.current,
    SessionStatus.current => SessionStatus.completed,
    SessionStatus.completed => null,
  };
}

/// A date without class in a session.
class Holiday {
  const Holiday(this.date, this.name);
  final DateTime date;
  final String name;
  factory Holiday.fromJson(Map<String, dynamic> j) => Holiday(DateTime.parse(j['date'] as String), j['name'] as String);
  Map<String, dynamic> toJson() => {'date': ymd(date), 'name': name};
}

/// Weekday names by ISO number (1 = Monday ... 7 = Sunday).
const weekdayShort = {1: 'Mon', 2: 'Tue', 3: 'Wed', 4: 'Thu', 5: 'Fri', 6: 'Sat', 7: 'Sun'};

/// Class days from [start] to [end] on [weekdays], minus [holidays]. The same count as the server.
int classDayCount(DateTime start, DateTime end, Iterable<int> weekdays, Iterable<DateTime> holidays) {
  final wanted = weekdays.toSet();
  final off = {for (final h in holidays) ymd(h)};
  var n = 0;
  for (
    var d = DateTime(start.year, start.month, start.day);
    !d.isAfter(end);
    d = DateTime(d.year, d.month, d.day + 1)
  ) {
    if (wanted.contains(d.weekday) && !off.contains(ymd(d))) n++;
  }
  return n;
}

class AcademicSession {
  const AcademicSession({
    required this.id,
    required this.name,
    required this.startDate,
    required this.endDate,
    required this.weeks,
    required this.status,
    this.classWeekdays = const [1, 2, 3, 4, 5],
    this.holidays = const [],
    this.classDays = 0,
  });
  final int id;
  final String name;
  final DateTime startDate;
  final DateTime endDate;
  final int weeks;
  final SessionStatus status;
  final List<int> classWeekdays; // ISO: 1 = Monday ... 7 = Sunday
  final List<Holiday> holidays;
  final int classDays; // from the server: weekdays with class from start to end, minus holidays

  factory AcademicSession.fromJson(Map<String, dynamic> j) => AcademicSession(
    id: _id(j),
    name: j['name'] as String,
    startDate: DateTime.parse(j['start_date'] as String),
    endDate: DateTime.parse(j['end_date'] as String),
    weeks: j['weeks'] as int,
    status: SessionStatus.parse(j['status'] as String),
    classWeekdays: [
      for (final d in (j['class_weekdays'] as List?) ?? const [1, 2, 3, 4, 5]) d as int,
    ],
    holidays: [for (final h in (j['holidays'] as List?) ?? const []) Holiday.fromJson(h as Map<String, dynamic>)],
    classDays: (j['class_days'] as int?) ?? 0,
  );

  /// "Mon–Fri" or "Sun, Mon, Tue"
  String get weekdaysText {
    final d = [...classWeekdays]..sort();
    final run = d.length > 2 && d.last - d.first == d.length - 1;
    return run ? '${weekdayShort[d.first]}–${weekdayShort[d.last]}' : d.map((x) => weekdayShort[x]).join(', ');
  }
}

String ymd(DateTime d) =>
    '${d.year.toString().padLeft(4, '0')}-${d.month.toString().padLeft(2, '0')}-${d.day.toString().padLeft(2, '0')}';

class PersonBrief {
  const PersonBrief({required this.id, required this.loginId, required this.fullName});
  final int id;
  final String loginId;
  final String fullName;
  factory PersonBrief.fromJson(Map<String, dynamic> j) =>
      PersonBrief(id: _id(j), loginId: j['login_id'] as String, fullName: j['full_name'] as String);
}

/// A class = one subject taught to one section during one academic session.
class Offering {
  const Offering({
    required this.id,
    required this.program,
    required this.subject,
    required this.section,
    required this.session,
    required this.sessionStatus,
    required this.teachers,
    this.weeks = 8,
    this.attendanceMaxMarks,
  });
  final int id;
  final Brief program;
  final Brief subject;
  final Brief section;
  final Brief session;
  final SessionStatus sessionStatus;
  final List<PersonBrief> teachers;
  final int weeks; // weeks in the academic session
  final double? attendanceMaxMarks; // "100% attendance = N marks"; null = the college setting (68)

  factory Offering.fromJson(Map<String, dynamic> j) {
    final s = j['academic_session'] as Map<String, dynamic>;
    return Offering(
      id: _id(j),
      program: Brief.fromJson(j['program'] as Map<String, dynamic>),
      subject: Brief.fromJson(j['subject'] as Map<String, dynamic>),
      section: Brief.fromJson(j['section'] as Map<String, dynamic>),
      session: Brief.fromJson(s),
      sessionStatus: SessionStatus.parse(s['status'] as String),
      teachers: [for (final t in j['teachers'] as List) PersonBrief.fromJson(t as Map<String, dynamic>)],
      weeks: (s['weeks'] as int?) ?? 8,
      attendanceMaxMarks: (j['attendance_max_marks'] as num?)?.toDouble(),
    );
  }

  /// "IT101 · BIT-N"
  String get title => '${subject.code} · ${program.code}-${section.name}';
}

class EnrolledStudent {
  const EnrolledStudent({
    required this.studentId,
    required this.studentNo,
    required this.fullName,
    required this.status,
  });
  final int studentId;
  final String studentNo;
  final String fullName;
  final String status; // active / dropped
  factory EnrolledStudent.fromJson(Map<String, dynamic> j) => EnrolledStudent(
    studentId: j['student_id'] as int,
    studentNo: j['student_no'] as String,
    fullName: j['full_name'] as String,
    status: j['status'] as String,
  );
}

/// A student or teacher as the admin sees them (all fields, any account state).
class Person {
  const Person({
    required this.id,
    required this.role,
    required this.loginId,
    required this.number,
    required this.fullName,
    this.email,
    this.phone,
    this.program,
    this.section,
    this.batchYear,
    this.designation,
    this.details = const [],
    required this.isActive,
    required this.mustChangePassword,
    this.photoId,
    this.emailStep = false,
    this.status = 'studying',
    this.noLogin = false,
    this.comingBack = false,
  });

  final String status; // of a student: studying / dropped_out / passed_out
  bool get studies => status == 'studying';
  final bool noLogin; // waits for Enrollment, which makes the ID and the login (Stage 14)
  final bool comingBack; // dropped out, and waits for a section on the page New students

  /// A teacher who is also an admin or HR: needs a code by email on a new device (Stage 11d).
  final bool emailStep;
  final int id;
  final Role role;
  final int? photoId;
  final String loginId;
  final String number; // student_no or employee_no
  final String fullName;
  final String? email;
  final String? phone;
  final Brief? program;
  final Brief? section;
  final int? batchYear;
  final String? designation;
  final List<DetailGroup> details; // of a student; a list of people has none
  final bool isActive;
  final bool mustChangePassword;

  factory Person.fromJson(Map<String, dynamic> j, Role role) => Person(
    id: _id(j),
    role: role,
    loginId: j['login_id'] as String,
    number: (role == Role.student ? j['student_no'] : j['employee_no']) as String,
    fullName: j['full_name'] as String,
    email: j['email'] as String?,
    phone: j['phone'] as String?,
    program: _brief(j['program']),
    section: _brief(j['section']),
    batchYear: j['batch_year'] as int?,
    designation: j['designation'] as String?,
    details: detailGroups(j['details']),
    isActive: j['is_active'] as bool,
    mustChangePassword: j['must_change_password'] as bool,
    photoId: j['photo_id'] as int?,
    emailStep: j['email_step'] as bool? ?? false,
    status: j['study_status'] as String? ?? 'studying',
    noLogin: j['no_login'] as bool? ?? false,
    comingBack: j['coming_back'] as bool? ?? false,
  );

  /// "BIT · N" for students, "BIT" for teachers.
  String get placement => [program?.code, section?.name].whereType<String>().join(' · ');
}

/// A new account and the one-time password to hand to its owner.
class NewAccount {
  const NewAccount({
    required this.id,
    required this.loginId,
    required this.fullName,
    required this.temporaryPassword,
    this.validUntil,
  });
  final int id;
  final String loginId;
  final String fullName;
  final String temporaryPassword;

  /// The temporary password stops working then (the admin resets it again after that).
  final DateTime? validUntil;
  factory NewAccount.fromJson(Map<String, dynamic> j) => NewAccount(
    id: _id(j),
    loginId: j['login_id'] as String,
    fullName: j['full_name'] as String,
    temporaryPassword: j['temporary_password'] as String,
    validUntil: validUntilFromJson(j),
  );
}

/// A new temporary password from "Reset password".
typedef TemporaryPassword = ({String password, DateTime? validUntil});

DateTime? validUntilFromJson(Map<String, dynamic> j) {
  final v = j['temporary_password_expires_at'] as String?;
  return v == null ? null : parseUtc(v);
}

class TimetableResult {
  const TimetableResult({
    required this.rows,
    required this.classesCreated,
    required this.teachersAssigned,
    required this.studentsEnrolled,
    this.timesSet = 0,
    this.warnings = const [],
    this.columns = const {},
  });
  final int rows;
  final int classesCreated;
  final int teachersAssigned;
  final int studentsEnrolled;
  final int timesSet;
  final List<String> warnings; // clashes of teachers, rooms and sections

  /// our column -> the file's column it was read from (e.g. session -> Term)
  final Map<String, String> columns;
  factory TimetableResult.fromJson(Map<String, dynamic> j) => TimetableResult(
    rows: j['rows'] as int,
    classesCreated: j['classes_created'] as int,
    teachersAssigned: j['teachers_assigned'] as int,
    studentsEnrolled: j['students_enrolled'] as int,
    timesSet: j['times_set'] as int? ?? 0,
    warnings: ((j['warnings'] as List?) ?? const []).cast<String>(),
    columns: _columns(j),
  );
}

Map<String, String> _columns(Map<String, dynamic> j) => ((j['columns'] as Map?) ?? const {}).cast<String, String>();

/// What a people import WOULD do (the server checked the file but saved nothing).
class ImportCheck {
  const ImportCheck({required this.people, required this.columns});

  /// "login ID · name" of everyone who would be added
  final List<String> people;
  final Map<String, String> columns;
  factory ImportCheck.fromJson(Map<String, dynamic> j) => ImportCheck(
    people: [
      for (final p in (j['created'] as List).cast<Map<String, dynamic>>()) '${p['login_id']} · ${p['full_name']}',
    ],
    columns: _columns(j),
  );
}

/// An import file the admin picked on the phone (CSV, Excel, .ods), or rows they pasted.
class PickedCsv {
  const PickedCsv(this.name, this.bytes);
  final String name;
  final List<int> bytes;
}

/// The Excel file (.xlsx) the admin saves after an import: one row per new account, with its
/// temporary password and the time it stops working. Sheet name: "Students" or "Teachers".
List<int> passwordsExcel(List<NewAccount> accounts, {required String sheetName}) {
  final book = Excel.createExcel();
  book.rename(book.getDefaultSheet()!, sheetName);
  final sheet = book[sheetName];
  const header = ['Name', 'Login ID', 'Temporary password', 'Valid until'];
  sheet.appendRow([for (final h in header) TextCellValue(h)]);
  for (final a in accounts) {
    sheet.appendRow([
      TextCellValue(a.fullName),
      TextCellValue(a.loginId), // as text, so an ID like 0012 keeps its zeros
      TextCellValue(a.temporaryPassword),
      TextCellValue(a.validUntil == null ? '' : niceDateTime(a.validUntil!)),
    ]);
  }
  for (var c = 0; c < header.length; c++) {
    sheet.cell(CellIndex.indexByColumnRow(columnIndex: c, rowIndex: 0)).cellStyle = CellStyle(bold: true);
    sheet.setColumnWidth(c, const [28.0, 16.0, 22.0, 26.0][c]);
  }
  return book.encode()!;
}

/// A mark or an attendance that somebody above the teacher set last (rule 1.27).
class Correction {
  const Correction(this.by, {required this.locked});
  final String by;

  /// I can't change it.
  final bool locked;

  static Correction? read(Object? j) => j is Map ? Correction(j['by'] as String, locked: j['locked'] as bool) : null;

  String get text => locked ? '$by set this, so it stays. Ask $by if it is wrong.' : 'Set by $by';
}
