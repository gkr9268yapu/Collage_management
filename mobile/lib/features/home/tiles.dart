import 'package:material_ui/material_ui.dart';

import '../../data/models.dart';

/// One feature on the home screen: a square tile, or a wide row under the tiles (Teachers).
class HomeTile {
  const HomeTile(this.key, this.label, this.icon, {required this.stage, required this.about, this.wide = false});

  final String key;
  final String label;
  final IconData icon;

  /// The build stage in which this feature arrives.
  final String stage;
  final String about;

  /// A full-width row ("Teachers  >") instead of a square tile.
  final bool wide;
}

const _attendances = HomeTile(
  'attendances',
  'Attendance',
  Icons.check_rounded,
  stage: '4',
  about: "Take or see attendance (P, LP, A), starting with today's.",
);
const _assignments = HomeTile(
  'assignments',
  'Assignments',
  Icons.description_rounded,
  stage: '5',
  about: 'Weekly assignments, discussion questions, submissions and marks.',
);
const _students = HomeTile(
  'students',
  'Students',
  Icons.local_library_rounded,
  stage: '3b',
  about: 'Add, search and import students; place them in sections.',
);
const _courseAdmin = HomeTile(
  'course',
  'Course',
  Icons.school_rounded,
  stage: '3b',
  about: 'Programs, subjects, sections, academic sessions and classes.',
);
const _course = HomeTile(
  'course',
  'Course',
  Icons.school_rounded,
  stage: '5',
  about: 'Your subjects for this session and previous ones, with marks.',
);
const _announcement = HomeTile(
  'announcement',
  'Announcement',
  Icons.chat_rounded,
  stage: '7',
  about: 'Group chat per subject and section: messages, files and polls.',
);
const _grade = HomeTile(
  'grade',
  'Grade',
  Icons.workspace_premium_rounded,
  stage: '5',
  about: 'Marks per subject: DQ, assignments, class activity, attendance (100% = 68), total and letter.',
);
const _teachers = HomeTile(
  'teachers',
  'Teachers',
  Icons.groups_rounded,
  stage: '3b',
  about: 'Add, search and import teachers; assign them to classes.',
  wide: true,
);
const _myTeachers = HomeTile(
  'teachers',
  'Teachers',
  Icons.groups_rounded,
  stage: '10c', // built: /my-teachers
  about: 'The teachers of your subjects this session, with their email; tap one to open the class chat.',
  wide: true,
);

const _timetable = HomeTile(
  'timetable',
  'Timetable',
  Icons.calendar_view_week_rounded,
  stage: '15', // built: /timetable
  about: 'When and where the classes are, with every change.',
  wide: true,
);
const _control = HomeTile(
  'control',
  'Class control',
  Icons.event_repeat_rounded,
  stage: '15', // built: /office/class-control
  about: 'Move or cancel classes, or let another teacher take them.',
  wide: true,
);
const _access = HomeTile(
  'access',
  'People and access',
  Icons.admin_panel_settings_rounded,
  stage: '11b', // built: /office/access
  about: 'Logins for the people of the college, and what each of them may do.',
  wide: true,
);
const requestsTile = HomeTile(
  'requests',
  'Requests',
  Icons.mail_rounded,
  stage: '12b', // built: /office/requests, and /requests for students
  about: 'Leave, section change and study break of students.',
  wide: true,
);
const _newStudents = HomeTile(
  'new_students',
  'New students',
  Icons.person_add_alt_1_rounded,
  stage: '14', // built: /office/new-students
  about: 'Accepted students, and students who come back: choose their section.',
  wide: true,
);
const _approvals = HomeTile(
  'approvals',
  'Approvals',
  Icons.fact_check_rounded,
  stage: '12b', // built: /office/approvals
  about: 'Section changes, study breaks, leave and salaries: agree or refuse.',
  wide: true,
);
const _employees = HomeTile(
  'employees',
  'Employees',
  Icons.badge_rounded,
  stage: '16', // built: /office/employees
  about: 'Everybody who works at the college: teachers and others.',
  wide: true,
);
const _leave = HomeTile(
  'leave',
  'Leave',
  Icons.event_available_rounded,
  stage: '16', // built: /office/leave
  about: 'Leave of employees: check it, and see who is on leave.',
  wide: true,
);
const myLeaveTile = HomeTile(
  'my_leave',
  'My leave',
  Icons.beach_access_rounded,
  stage: '16', // built: /my-leave
  about: 'Ask for leave, and see the days that are left.',
  wide: true,
);
const _scanAbout = 'Read the code on the screen at the door when you arrive and when you leave.';
const _scan = HomeTile('scan', 'Scan', Icons.qr_code_scanner_rounded, stage: '17', about: _scanAbout); // built: /scan
const _scanRow = HomeTile('scan', 'Scan', Icons.qr_code_scanner_rounded, stage: '17', about: _scanAbout, wide: true);
const myTimesTile = HomeTile(
  'my_times',
  'My times',
  Icons.schedule_rounded,
  stage: '17', // built: /my-times
  about: 'When you arrived and left, and “I forgot to scan”.',
  wide: true,
);
const mySalaryTile = HomeTile(
  'my_salary',
  'My salary',
  Icons.account_balance_wallet_rounded,
  stage: '18', // built: /my-salary
  about: 'Every month that was paid, and the slip as a PDF.',
  wide: true,
);
const _salary = HomeTile(
  'salary',
  'Salary',
  Icons.payments_rounded,
  stage: '18', // built: /office/salary
  about: 'The list of each month: open questions, sent, agreed and paid.',
  wide: true,
);
const _today = HomeTile(
  'today',
  'Today',
  Icons.how_to_reg_rounded,
  stage: '17', // built: /office/today
  about: 'Who is here, who is late, and who is on leave.',
  wide: true,
);
const _notices = HomeTile(
  'notices',
  'Notices',
  Icons.campaign_rounded,
  stage: '19', // built: /notices (students and teachers find them in Announcement)
  about: 'What the college wrote to you.',
  wide: true,
);
const _missing = HomeTile(
  'missing',
  'Missing records',
  Icons.pending_actions_rounded,
  stage: '17', // built: /office/missing
  about: 'Forgotten scans, and classes without attendance.',
  wide: true,
);
const _reports = HomeTile(
  'reports',
  'Reports',
  Icons.pie_chart_rounded,
  stage: '13', // built: /office/reports
  about: 'How many students study here, came and left, and where they come from. Only numbers.',
  wide: true,
);
const _changes = HomeTile(
  'changes',
  'Change history',
  Icons.history_rounded,
  stage: '11b', // built: /office/changes
  about: 'Who changed what and when, and a way to revert it.',
  wide: true,
);

/// Everything on this person's home screen: the features of the role, then the office pages of their levels.
List<HomeTile> tilesOf(AppUser user) => [
  ...tilesFor(user.role),
  // every day, twice: for teachers it fills the empty place in the grid, for the others it is the first row
  if (user.scans) user.role == Role.teacher ? _scan : _scanRow,
  if (user.role == Role.staff) _notices,
  if (user.seesTimetable) _timetable,
  if (user.seesControl) _control,
  if (user.isAdmin) ...[_newStudents, requestsTile],
  if (user.answersRequests || user.answersLeave || user.answersSalaries) _approvals,
  if (user.seesEmployees) _employees,
  if (user.seesTimes) ...[_today, _missing],
  if (user.seesLeave) _leave,
  if (user.seesSalaries) _salary,
  if (user.seesReports) _reports,
  if (user.givesAccess) _access,
  if (user.seesChanges) _changes,
  // the home screen of the teachers keeps its design: theirs is in the menu and in the profile
  if (user.asksLeave && user.role != Role.teacher) ...[myTimesTile, myLeaveTile, mySalaryTile],
];

/// Features per role, in the order of the home-screen design (Stage 10a). Wide rows come last.
List<HomeTile> tilesFor(Role role) => switch (role) {
  Role.admin => const [_attendances, _assignments, _grade, _courseAdmin, _announcement, _students, _teachers],
  Role.teacher => const [_attendances, _assignments, _grade, _course, _announcement],
  Role.student => const [_attendances, _assignments, _grade, _course, _announcement, _myTeachers],
  Role.staff => const [],
};

/// Square tiles per row (the same for every role in the new design).
int columnsFor(Role role) => 3;

HomeTile? findTile(AppUser user, String key) {
  for (final t in tilesOf(user)) {
    if (t.key == key) return t;
  }
  return null;
}
