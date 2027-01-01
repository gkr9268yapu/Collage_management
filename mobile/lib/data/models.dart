/// Data shapes the app gets from the server, with JSON conversion
/// (JSON is also how a session is saved on the phone).
library;

/// The server sends times in UTC without a "Z"; DateTime.parse would read them
/// as local time, so we mark them as UTC.
DateTime parseUtc(String value) {
  final hasZone = value.endsWith('Z') || RegExp(r'[+-]\d\d:\d\d$').hasMatch(value);
  return DateTime.parse(hasZone ? value : '${value}Z').toUtc();
}

/// Does a student still study here? (Stage 12a)
const studyWords = {
  'studying': 'Studying',
  'dropped_out': 'Dropped out',
  'passed_out': 'Passed out',
  'on_break': 'Study break',
};
String studyText(String status) => studyWords[status] ?? status;

/// Why somebody on an old sheet is not in the class any more.
String leftText(String status) => status == 'studying' ? 'Left class' : studyText(status);

class Brief {
  const Brief({required this.id, required this.name, this.code});

  final int id;
  final String name;
  final String? code;

  factory Brief.fromJson(Map<String, dynamic> j) =>
      Brief(id: j['id'] as int, name: j['name'] as String, code: j['code'] as String?);

  Map<String, dynamic> toJson() => {'id': id, 'name': name, 'code': code};

  /// "BIT – Bachelor of IT", or just the name when there is no code.
  String get label => code == null ? name : '$code – $name';
}

class StudentInfo {
  const StudentInfo({
    required this.studentNo,
    required this.program,
    this.section,
    this.batchYear,
    this.status = 'studying',
  });

  final String studentNo;
  final Brief program;
  final Brief? section;
  final int? batchYear;
  final String status; // studying / dropped_out / passed_out

  factory StudentInfo.fromJson(Map<String, dynamic> j) => StudentInfo(
    studentNo: j['student_no'] as String,
    program: Brief.fromJson(j['program'] as Map<String, dynamic>),
    section: j['section'] == null ? null : Brief.fromJson(j['section'] as Map<String, dynamic>),
    batchYear: j['batch_year'] as int?,
    status: j['study_status'] as String? ?? 'studying',
  );

  Map<String, dynamic> toJson() => {
    'student_no': studentNo,
    'program': program.toJson(),
    'section': section?.toJson(),
    'batch_year': batchYear,
    'study_status': status,
  };
}

class TeacherInfo {
  const TeacherInfo({required this.employeeNo, this.program, this.designation});

  final String employeeNo;
  final Brief? program;
  final String? designation;

  factory TeacherInfo.fromJson(Map<String, dynamic> j) => TeacherInfo(
    employeeNo: j['employee_no'] as String,
    program: j['program'] == null ? null : Brief.fromJson(j['program'] as Map<String, dynamic>),
    designation: j['designation'] as String?,
  );

  Map<String, dynamic> toJson() => {
    'employee_no': employeeNo,
    'program': program?.toJson(),
    'designation': designation,
  };
}

enum Role {
  admin,
  teacher,
  student,

  /// Office people who are not admin, teacher or student: founder, management ... What they may do comes from
  /// their levels (Stage 11a).
  staff;

  static Role parse(String value) => Role.values.byName(value);

  String get label => switch (this) {
    Role.admin => 'Admin',
    Role.teacher => 'Teacher',
    Role.student => 'Student',
    Role.staff => 'Office',
  };
}

/// The names of the access levels, in short.
const levelNames = {
  'founder': 'Founder',
  'management': 'Management',
  'admin': 'Admin',
  'head': 'Head of program',
  'numbers': 'Level 1',
  'records': 'Level 2',
  'inquiry': 'Inquiry',
  'admission': 'Admission',
  'enrollment': 'Enrollment',
  'reception': 'Reception',
  'hr': 'HR',
};

class AppUser {
  const AppUser({
    required this.id,
    required this.role,
    required this.loginId,
    required this.fullName,
    this.email,
    this.phone,
    this.photoId,
    this.mustChangePassword = false,
    this.student,
    this.teacher,
    this.levels = const [],
    this.rights = const [],
    this.jobTitle,
    this.emailStep = false,
    this.head,
  });

  final int id;
  final Role role;
  final String loginId;
  final String fullName;
  final String? email;
  final String? phone;

  /// The profile photo (Stage 10d); null = show the initials.
  final int? photoId;
  final bool mustChangePassword;
  final StudentInfo? student;
  final TeacherInfo? teacher;

  /// What this person may do (Stage 11a). Only for menus and buttons: the server checks every request by itself.
  final List<String> levels;
  final List<String> rights;

  /// The position of a person in the office, e.g. "Front office".
  final String? jobTitle;

  /// Needs a code by email on a new phone, and to change the email address (Stage 11d).
  final bool emailStep;

  /// A head of program: which one, and the ticks of the founder. As the server sent it.
  final Map<String, dynamic>? head;

  /// "BIT", only for a head who may see the timetable of the whole program.
  String? get headSees =>
      head != null && (head!['may'] as List).contains('see') ? (head!['program'] as Map)['code'] as String : null;

  bool get isFounder => levels.contains('founder');
  bool get isAdmin => role == Role.admin || levels.contains('admin');

  /// The page People and access: the founder, or management with this tick.
  bool get givesAccess => isFounder || (levels.contains('management') && rights.contains('decide_access'));

  /// The page Approvals (section change, study break): the founder, or management with this tick.
  bool get answersRequests => isFounder || (levels.contains('management') && rights.contains('decide_section'));

  /// The page Change history. These are also the people who prove who they are when they open the app.
  bool get seesChanges => isAdmin || isHr || givesAccess || answersRequests || answersLeave || answersSalaries;

  /// Leave of employees on the page Approvals: the founder, or management with this tick (Stage 16).
  bool get answersLeave => isFounder || (levels.contains('management') && rights.contains('decide_leave'));
  bool get isHr => levels.contains('hr');

  /// Salaries on the page Approvals: the founder, or management with this tick (Stage 18). Not with HR, which makes
  /// the list.
  bool get answersSalaries =>
      isFounder || (!isHr && levels.contains('management') && rights.contains('decide_salaries'));

  /// The page Salary: HR works there, the founder and management with this tick look.
  bool get seesSalaries => isHr || isFounder || (levels.contains('management') && rights.contains('see_salaries'));

  /// The page Employees: HR works there, the founder and management with this tick look.
  bool get seesEmployees => isHr || isFounder || (levels.contains('management') && rights.contains('see_employees'));

  /// The page of one employee. The admin: only of teachers.
  bool get opensEmployees => seesEmployees || isAdmin;

  /// The page Leave: HR checks, the founder looks.
  bool get seesLeave => isHr || isFounder;

  /// The own page My leave: everybody who works here. The founder does not ask for leave.
  bool get asksLeave => role != Role.student && !isFounder;

  /// Scans the QR code at the door, and has the own page My times (Stage 17). The founder does not scan.
  bool get scans => asksLeave;

  /// The pages Today and Missing records: HR, the founder, and management with one of these two ticks.
  bool get seesTimes => seesEmployees || answersLeave;

  /// The page Reports in the app: the founder, the admin, and management with this tick who also have another office
  /// page here. Who only looks at numbers uses the website.
  bool get seesReports => isFounder || isAdmin || (seesChanges && rights.contains('see_reports'));

  /// The page Timetable: the own week, or the week of every section, teacher and room ([seesAllClasses]).
  bool get seesTimetable => role != Role.staff || seesAllClasses;
  bool get seesAllClasses => isAdmin || isFounder || headSees != null;

  /// The page Class control: the admin decides, the founder looks.
  bool get seesControl => isAdmin || isFounder;

  /// "Founder, Admin", or just the role.
  String get roleName {
    if (role == Role.student || role == Role.teacher) return role.label;
    final names = [for (final x in levels) levelNames[x] ?? x];
    return names.isEmpty ? (jobTitle ?? role.label) : names.join(', ');
  }

  /// Up to two capital letters for the round avatar: "Asha Rai" -> "AR".
  String get initials {
    final parts = fullName.trim().split(RegExp(r'\s+')).where((p) => p.isNotEmpty).toList();
    if (parts.isEmpty) return '?';
    final first = parts.first[0];
    final last = parts.length > 1 ? parts.last[0] : '';
    return (first + last).toUpperCase();
  }

  AppUser copyWith({bool? mustChangePassword}) => AppUser(
    id: id,
    role: role,
    loginId: loginId,
    fullName: fullName,
    email: email,
    phone: phone,
    photoId: photoId,
    mustChangePassword: mustChangePassword ?? this.mustChangePassword,
    student: student,
    teacher: teacher,
    levels: levels,
    rights: rights,
    jobTitle: jobTitle,
    emailStep: emailStep,
    head: head,
  );

  factory AppUser.fromJson(Map<String, dynamic> j) => AppUser(
    id: j['id'] as int,
    role: Role.parse(j['role'] as String),
    loginId: j['login_id'] as String,
    fullName: j['full_name'] as String,
    email: j['email'] as String?,
    phone: j['phone'] as String?,
    photoId: j['photo_id'] as int?,
    mustChangePassword: j['must_change_password'] as bool? ?? false,
    student: j['student'] == null ? null : StudentInfo.fromJson(j['student'] as Map<String, dynamic>),
    teacher: j['teacher'] == null ? null : TeacherInfo.fromJson(j['teacher'] as Map<String, dynamic>),
    levels: ((j['levels'] as List?) ?? const []).cast<String>(), // missing in a login saved by an older app
    rights: ((j['rights'] as List?) ?? const []).cast<String>(),
    jobTitle: j['job_title'] as String?,
    emailStep: j['email_step'] as bool? ?? false,
    head: j['head'] as Map<String, dynamic>?,
  );

  Map<String, dynamic> toJson() => {
    'id': id,
    'role': role.name,
    'login_id': loginId,
    'full_name': fullName,
    'email': email,
    'phone': phone,
    'photo_id': photoId,
    'must_change_password': mustChangePassword,
    'student': student?.toJson(),
    'teacher': teacher?.toJson(),
    'levels': levels,
    'rights': rights,
    'job_title': jobTitle,
    'email_step': emailStep,
    'head': head,
  };
}

/// The answer to login / refresh / password change.
class Tokens {
  const Tokens({
    required this.accessToken,
    required this.refreshToken,
    required this.sessionExpiresAt,
    required this.mustChangePassword,
  });

  final String accessToken;
  final String refreshToken;
  final DateTime sessionExpiresAt;
  final bool mustChangePassword;

  factory Tokens.fromJson(Map<String, dynamic> j) => Tokens(
    accessToken: j['access_token'] as String,
    refreshToken: j['refresh_token'] as String,
    sessionExpiresAt: parseUtc(j['session_expires_at'] as String),
    mustChangePassword: j['must_change_password'] as bool? ?? false,
  );
}

/// Everything saved on the phone after login: tokens + the user's profile.
/// Lets the app open offline until [expiresAt].
class Session {
  const Session({required this.accessToken, required this.refreshToken, required this.expiresAt, required this.user});

  final String accessToken;
  final String refreshToken;
  final DateTime expiresAt;
  final AppUser user;

  bool isExpired(DateTime nowUtc) => !nowUtc.isBefore(expiresAt);

  Session withTokens(Tokens t) => Session(
    accessToken: t.accessToken,
    refreshToken: t.refreshToken,
    expiresAt: t.sessionExpiresAt,
    user: user.copyWith(mustChangePassword: t.mustChangePassword),
  );

  Session withUser(AppUser u) =>
      Session(accessToken: accessToken, refreshToken: refreshToken, expiresAt: expiresAt, user: u);

  factory Session.fromJson(Map<String, dynamic> j) => Session(
    accessToken: j['access_token'] as String,
    refreshToken: j['refresh_token'] as String,
    expiresAt: parseUtc(j['expires_at'] as String),
    user: AppUser.fromJson(j['user'] as Map<String, dynamic>),
  );

  Map<String, dynamic> toJson() => {
    'access_token': accessToken,
    'refresh_token': refreshToken,
    'expires_at': expiresAt.toIso8601String(),
    'user': user.toJson(),
  };
}
