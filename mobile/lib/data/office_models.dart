/// The office pages (Stage 11): People and access, and Change history. Shapes of what the server sends.
library;

import 'models.dart';

// ---------- People and access ----------
class HeadAccess {
  const HeadAccess(this.program, this.may);
  final Brief program;
  final Set<String> may;

  factory HeadAccess.fromJson(Map<String, dynamic> j) =>
      HeadAccess(Brief.fromJson(j['program'] as Map<String, dynamic>), (j['may'] as List).cast<String>().toSet());
}

class PersonAccess {
  const PersonAccess({
    required this.id,
    required this.loginId,
    required this.fullName,
    required this.isTeacher,
    required this.jobTitle,
    required this.isActive,
    required this.levels,
    required this.rights,
    required this.head,
    required this.whyNotChange,
    required this.whyNotLogin,
    this.emailStep = false,
  });

  final int id;
  final String loginId;
  final String fullName;
  final bool isTeacher;
  final String? jobTitle;
  final bool isActive;
  final List<String> levels;
  final Set<String> rights;
  final HeadAccess? head;

  /// Why I can't change this access; null = I can.
  final String? whyNotChange;

  /// The same for a new password, and turning the login off and on.
  final String? whyNotLogin;

  /// Needs a code by email on a new device (Stage 11d).
  final bool emailStep;

  factory PersonAccess.fromJson(Map<String, dynamic> j) => PersonAccess(
    id: j['id'] as int,
    loginId: j['login_id'] as String,
    fullName: j['full_name'] as String,
    isTeacher: j['role'] == 'teacher',
    jobTitle: j['job_title'] as String?,
    isActive: j['is_active'] as bool,
    levels: (j['levels'] as List).cast<String>(),
    rights: (j['rights'] as List).cast<String>().toSet(),
    head: j['head'] == null ? null : HeadAccess.fromJson(j['head'] as Map<String, dynamic>),
    whyNotChange: j['why_not_change'] as String?,
    whyNotLogin: j['why_not_login'] as String?,
    emailStep: j['email_step'] as bool? ?? false,
  );

  /// "Front office · E-1001"
  String get about => [jobTitle ?? (isTeacher ? 'Teacher' : null), loginId].nonNulls.join(' · ');

  /// Changes when somebody saved something else for this person.
  String get stamp => '$id $levels ${rights.toList()..sort()} ${head?.program.id} ${head?.may.toList()?..sort()}';
}

class LevelChoice {
  const LevelChoice(this.key, this.name, this.whyNot);
  final String key;
  final String name;

  /// Why I can't give it; null = I can.
  final String? whyNot;

  factory LevelChoice.fromJson(Map<String, dynamic> j) =>
      LevelChoice(j['key'] as String, j['name'] as String, j['why_not'] as String?);
}

class AccessPage {
  const AccessPage({
    required this.people,
    required this.levels,
    required this.programs,
    required this.onlyManagementAnswers,
    required this.canChooseAnswers,
  });

  final List<PersonAccess> people;
  final List<LevelChoice> levels;
  final List<Brief> programs;

  /// Who answers the requests: only management, or the founder too.
  final bool onlyManagementAnswers;
  final bool canChooseAnswers;

  factory AccessPage.fromJson(Map<String, dynamic> j) => AccessPage(
    people: [for (final p in j['people'] as List) PersonAccess.fromJson(p as Map<String, dynamic>)],
    levels: [for (final l in j['levels'] as List) LevelChoice.fromJson(l as Map<String, dynamic>)],
    programs: [for (final p in j['programs'] as List) Brief.fromJson(p as Map<String, dynamic>)],
    onlyManagementAnswers: j['answered_by'] == 'management',
    canChooseAnswers: j['can_choose_answers'] as bool,
  );
}

// ---------- Change history ----------
/// The work in classes: of the teachers, and of who corrects it.
const classChangeKinds = {
  'attendance': 'Attendance',
  'marks': 'Marks',
  'work': 'Assignments and DQs',
  'resources': 'Resources',
  'notices': 'Notices',
};

/// The kinds of changes of the office, in the order of the filter.
const changeKinds = {
  'access': 'Access',
  'people': 'People',
  'programs': 'Programs, subjects, sections',
  'sessions': 'Sessions and holidays',
  'classes': 'Classes and teachers',
  'timetable': 'Timetable and class control',
  'enrollments': 'Students in classes',
  'requests': 'Requests of students',
  'leave': 'Leave of employees',
  'times': 'Arrival times',
  'salary': 'Salary',
  'calls': 'Calls of Reception',
  'applicants': 'Inquiries and applications',
  'grades': 'Mark parts and letters',
  'settings': 'Settings',
  'notices': 'Notices',
};

/// The change that reverted this one, or that this one reverts.
class ChangeLink {
  const ChangeLink(this.id, this.actorName, this.madeAt);
  final int id;
  final String actorName;
  final DateTime madeAt;

  static ChangeLink? read(Object? j) =>
      j is Map ? ChangeLink(j['id'] as int, j['actor_name'] as String, parseUtc(j['made_at'] as String)) : null;
}

class Change {
  const Change({
    required this.id,
    required this.madeAt,
    required this.actorName,
    required this.level,
    required this.title,
    required this.reason,
    required this.revertedBy,
  });

  final int id;
  final DateTime madeAt;
  final String actorName;

  /// As what the person did it: Founder, Admin ...
  final String level;
  final String title;
  final String? reason;
  final ChangeLink? revertedBy;

  factory Change.fromJson(Map<String, dynamic> j) => Change(
    id: j['id'] as int,
    madeAt: parseUtc(j['made_at'] as String),
    actorName: j['actor_name'] as String,
    level: j['level'] as String,
    title: j['title'] as String,
    reason: j['reason'] as String?,
    revertedBy: ChangeLink.read(j['reverted_by']),
  );
}

class ChangedField {
  const ChangedField(this.name, this.before, this.after);
  final String name;
  final String? before; // null: the thing is new
  final String? after; // null: the thing was deleted
}

class ChangedThing {
  const ChangedThing(this.title, this.action, this.fields);
  final String title; // "Program: BIT"
  final String action; // added / changed / deleted
  final List<ChangedField> fields;

  factory ChangedThing.fromJson(Map<String, dynamic> j) =>
      ChangedThing('${j['what']}: ${j['label']}', j['action'] as String, [
        for (final f in (j['fields'] as List).cast<Map<String, dynamic>>())
          ChangedField(f['name'] as String, f['old'] as String?, f['new'] as String?),
      ]);

  static List<ChangedThing> list(Object? j) => [
    for (final x in j! as List) ChangedThing.fromJson(x as Map<String, dynamic>),
  ];
}

class ChangeDetail {
  const ChangeDetail({
    required this.change,
    required this.reverts,
    required this.things,
    required this.total,
    required this.canRevert,
    required this.whyNot,
    required this.warnings,
    required this.also,
  });

  final Change change;
  final ChangeLink? reverts;
  final List<ChangedThing> things; // the first 100
  final int total;
  final bool canRevert;
  final String? whyNot;

  /// To read before reverting.
  final List<String> warnings;

  /// What else a revert changes.
  final List<ChangedThing> also;

  factory ChangeDetail.fromJson(Map<String, dynamic> j) => ChangeDetail(
    change: Change.fromJson(j['change'] as Map<String, dynamic>),
    reverts: ChangeLink.read(j['reverts']),
    things: ChangedThing.list(j['items']),
    total: j['items_total'] as int,
    canRevert: j['can_revert'] as bool,
    whyNot: j['why_not'] as String?,
    warnings: (j['warnings'] as List).cast<String>(),
    also: ChangedThing.list(j['also']),
  );
}
