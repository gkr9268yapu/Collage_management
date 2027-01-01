import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../data/models.dart';
import '../data/assignment_models.dart' show FileInfo;
import '../features/files/file_viewer_screen.dart';
import '../features/admin/course_screens.dart';
import '../features/admin/people_screens.dart';
import '../features/assignments/assignment_detail_screen.dart';
import '../features/assignments/assignment_form_screen.dart';
import '../features/assignments/assignment_providers.dart';
import '../features/assignments/class_assignments_screen.dart';
import '../features/assignments/discussion_screen.dart';
import '../features/assignments/grade_screen.dart';
import '../features/assignments/hand_in_screen.dart';
import '../features/attendance/classes_screen.dart';
import '../features/attendance/history_summary_screens.dart';
import '../features/attendance/settings_screen.dart';
import '../features/attendance/sheet_screen.dart';
import '../features/attendance/student_screens.dart';
import '../features/auth/auth_controller.dart';
import '../features/course/course_screens.dart';
import '../features/course/resources_screens.dart';
import '../features/employees/employees_screens.dart';
import '../features/employees/leave_common.dart' show MyLeaveScreen;
import '../features/employees/leave_screens.dart';
import '../features/employees/scan_screen.dart';
import '../features/employees/salary_common.dart' show MySalaryScreen;
import '../features/employees/salary_screens.dart' show SalaryApprovalsScreen, SalaryScreen;
import '../features/employees/times_common.dart' show MyTimesScreen;
import '../features/employees/times_screens.dart' show MissingScreen, TodayScreen;
import '../features/grades/admin_grade_screens.dart';
import '../features/grades/class_parts_screen.dart';
import '../features/grades/grades_screens.dart';
import '../features/grades/history_screen.dart';
import '../features/grades/student_grades_view.dart';
import '../features/announcements/announcement_screens.dart';
import '../features/students/detail_cards.dart';
import '../features/students/student_detail_screen.dart';
import '../features/auth/change_password_screen.dart';
import '../features/auth/code_screens.dart';
import '../features/auth/login_screen.dart';
import '../features/auth/splash_screen.dart';
import '../features/home/coming_soon_screen.dart';
import '../features/home/home_screen.dart';
import '../features/notifications/notification_settings_screen.dart';
import '../features/profile/edit_profile_screen.dart';
import '../features/notifications/notifications_screen.dart';
import '../features/search/my_teachers_screen.dart';
import '../features/search/search_screen.dart';
import '../features/admin/new_students_screen.dart';
import '../features/announcements/notices_screens.dart';
import '../features/course/material_screens.dart';
import '../features/office/material_report.dart';
import '../features/office/access_screens.dart';
import '../features/office/changes_screens.dart';
import '../features/office/reports_screen.dart';
import '../features/requests/admin_requests_screens.dart';
import '../features/timetable/class_control_screen.dart';
import '../features/timetable/class_times_screens.dart';
import '../features/timetable/timetable_screen.dart';
import '../features/requests/ask_other_screen.dart';
import '../features/requests/my_requests_screens.dart';
import '../features/profile/logins_screen.dart';
import '../features/profile/profile_screen.dart';

/// Decides which screen is allowed, based on the login state:
/// - still reading the saved session  -> splash
/// - logged out                       -> login only
/// - a new phone, needs a code        -> the page for the code only; then the backup codes only (Stage 11d)
/// - temporary password               -> "set your password" only
/// - logged in                        -> everything except login
/// - /admin/... screens                -> admins only (the server checks this too)
/// - /office/... (People and access, Change history, Requests) -> people with that level only (a teacher has the
///   change history of a class in /attendance/class/...)
/// - /attendance/class/... (taking)    -> teachers and admin only
/// - creating/editing/marking work     -> teachers and admin only; handing in -> students only
/// - /attendance/my/... (own marks)    -> students only
/// What [redirectFor] looks at. The router re-checks only when this changes.
Object redirectInputs(AuthState? auth) => switch (auth) {
  LoggedIn(:final user) => (
    user.id,
    user.role,
    user.mustChangePassword,
    user.givesAccess,
    user.answersRequests,
    user.seesChanges,
    user.isAdmin,
    user.seesTimetable,
    user.answersLeave,
    user.isHr,
    user.seesEmployees,
    user.asksLeave,
    user.seesTimes,
    user.seesSalaries,
    user.answersSalaries,
  ),
  LoggedOut() => 'out',
  NeedsCode() => 'code',
  SaveCodes() => 'codes',
  _ => 'loading',
};

String? redirectFor(AuthState auth, String location) {
  switch (auth) {
    case AuthLoading():
      return location == '/splash' ? null : '/splash';
    case LoggedOut():
      return location == '/login' ? null : '/login';
    case NeedsCode():
      return location == '/login/code' ? null : '/login/code';
    case SaveCodes():
      return location == '/login/backup-codes' ? null : '/login/backup-codes';
    case LoggedIn(:final user):
      if (user.mustChangePassword) return location == '/set-password' ? null : '/set-password';
      const authOnly = {'/login', '/login/code', '/login/backup-codes', '/splash', '/set-password'};
      if (authOnly.contains(location)) return '/';
      if (location.startsWith('/office/access') && !user.givesAccess) return '/';
      if (location.startsWith('/office/changes') && !user.seesChanges) return '/';
      if (location.startsWith('/office/reports') && !user.seesReports) return '/';
      if (location.startsWith('/office/reports/material') && !user.isAdmin && !user.isFounder) return '/';
      if (location == '/notices/new' && user.role != Role.teacher && !user.isAdmin) return '/';
      if (location.startsWith('/opened/') && user.role == Role.student) return '/';
      if (location.startsWith('/office/requests') && !user.isAdmin) return '/';
      if (location.startsWith('/office/class-control') && !user.seesControl) return '/';
      if (location.startsWith('/timetable') && !user.seesTimetable) return '/';
      if (location.startsWith('/office/new-students') && !user.isAdmin) return '/';
      if (location.startsWith('/office/leave-approvals')) {
        if (!user.answersLeave) return '/';
      } else if (location.startsWith('/office/leave') && !user.seesLeave) {
        return '/';
      }
      if (location == '/office/employees' && !user.seesEmployees) return '/';
      if (location.startsWith('/office/employees/') && !user.opensEmployees) return '/';
      if (RegExp(r'^/office/employees/(new$|\d+/edit)').hasMatch(location) && !user.isHr) return '/';
      if (location.startsWith('/office/salary-approvals')) {
        if (!user.answersSalaries) return '/';
      } else if (location.startsWith('/office/salary') && !user.seesSalaries) {
        return '/';
      }
      if ((location == '/my-leave' || location == '/my-salary') && !user.asksLeave) return '/';
      if ((location == '/my-times' || location == '/scan') && !user.scans) return '/';
      if ((location == '/office/today' || location == '/office/missing') && !user.seesTimes) return '/';
      if (location == '/profile/work' && user.role == Role.student) return '/';
      // the tile Approvals of somebody who answers only the leave or the salaries of employees
      if (location.startsWith('/office/approvals') && !user.answersRequests) {
        if (location != '/office/approvals') return '/';
        return user.answersLeave
            ? '/office/leave-approvals'
            : (user.answersSalaries ? '/office/salary-approvals' : '/');
      }
      if (location.startsWith('/requests') && user.role != Role.student) return '/';
      if (user.role == Role.staff && location != '/' && !_officePages.any(location.startsWith)) return '/';
      if (location.startsWith('/admin') && user.role != Role.admin) return '/';
      if (RegExp('^/attendance/(class|cover)').hasMatch(location) && user.role == Role.student) return '/';
      if (location.startsWith('/attendance/my') && user.role != Role.student) return '/';
      final staffOnly =
          location.startsWith('/submissions/') ||
          location.endsWith('/edit') && location.startsWith('/assignments/') ||
          RegExp(r'^/assignments/class/\d+/new$').hasMatch(location) ||
          RegExp(r'^/resources/class/\d+/(new|edit)').hasMatch(location);
      if (staffOnly && user.role == Role.student) return '/';
      if (location.endsWith('/hand-in') && user.role != Role.student) return '/';
      if (location.startsWith('/grades/class') && user.role == Role.student) return '/';
      if (location.startsWith('/students/') && user.role == Role.student) return '/'; // staff only
      if (location == '/history' && user.role != Role.student) return '/'; // the admin opens a student's
      if (location == '/profile/details' && user.role != Role.student) return '/';
      if (location == '/my-teachers' && user.role != Role.student) return '/';
      if ((location.startsWith('/grades/my') || location.startsWith('/course/my')) && user.role != Role.student) {
        return '/';
      }
      return null;
  }
}

/// All that a person of the office can open: no classes, students or marks.
const _officePages = [
  '/office/',
  '/timetable',
  '/feature/',
  '/profile',
  '/notifications',
  '/notices',
  '/opened/',
  '/my-leave',
  '/my-times',
  '/my-salary',
  '/scan',
];

/// Tiles that have real screens for every role.
const tileRoutes = {
  'notices': '/notices',
  'timetable': '/timetable',
  'control': '/office/class-control',
  'access': '/office/access',
  'changes': '/office/changes',
  'reports': '/office/reports',
  'requests': '/office/requests',
  'new_students': '/office/new-students',
  'approvals': '/office/approvals',
  'employees': '/office/employees',
  'leave': '/office/leave',
  'my_leave': '/my-leave',
  'scan': '/scan',
  'my_times': '/my-times',
  'my_salary': '/my-salary',
  'salary': '/office/salary',
  'today': '/office/today',
  'missing': '/office/missing',
  'attendances': '/attendance',
  'assignments': '/assignments',
  'grade': '/grades',
  'course': '/course', // teachers and students (the admin's Course tile is the admin screen)
  'announcement': '/announcements',
};

/// Admin tiles that already have real screens.
const adminTileRoutes = {'students': '/admin/students', 'teachers': '/admin/teachers', 'course': '/admin/course'};

/// Pages without the bottom bar: before login, Profile, and pages for writing, where the keyboard and the
/// Save or Send button need the space. Home, Search and the bell bring their own. All others get it.
final _noBar = {
  '/',
  '/search',
  '/notifications',
  '/splash',
  '/login',
  '/login/code',
  '/login/backup-codes',
  '/set-password',
  '/profile',
  '/profile/password',
  '/profile/logins',
  '/profile/details',
  '/profile/edit',
  '/profile/work',
  '/office/employees/new',
  '/office/employees/:id/edit',
  for (final role in [Role.student, Role.teacher]) ...['${peoplePath(role)}/new', '${peoplePath(role)}/:id/edit'],
  '/assignments/class/:id/new',
  '/assignments/:id/edit',
  '/assignments/:id/hand-in',
  '/submissions/:id',
  '/announcements/chat/:id',
  '/announcements/chat/:id/poll',
  '/grades/class/:id/enter/:part',
  '/grades/class/:id/parts',
  '/resources/class/:id/new',
  '/resources/class/:id/edit/:resource',
  '/resources/:id/questions',
  '/notices/new',
  '/admin/subjects/:id/parts',
  '/admin/grade-scale',
  '/attendance/class/:id',
  '/attendance/cover/:id',
  '/admin/attendance-settings',
  '/admin/class-hours',
  '/admin/classes/:id/times',
  '/office/access/:id',
  '/requests/new',
  '/requests/new/:kind',
};

/// Light blue-grey pages with white cards.
const _soft = {
  '/office/reports',
  '/office/reports/material/:id',
  '/office/class-control',
  '/timetable',
  '/my-leave',
  '/my-times',
  '/my-salary',
  '/scan',
  '/office/salary',
  '/office/salary-approvals',
  '/office/today',
  '/office/missing',
  '/office/employees',
  '/office/employees/:id',
  '/office/leave',
  '/office/leave/:id',
  '/office/leave-approvals',
  '/office/leave-approvals/:id',
};

List<GoRoute> _withBars(List<GoRoute> routes) {
  assert(_noBar.every((path) => routes.any((r) => r.path == path)), 'a path in _noBar has no page');
  return [
    for (final r in routes)
      if (_noBar.contains(r.path))
        r
      else
        GoRoute(
          path: r.path,
          redirect: r.redirect,
          builder: (context, state) => WithNavBar(soft: _soft.contains(r.path), child: r.builder!(context, state)),
        ),
  ];
}

int _id(GoRouterState s) => int.parse(s.pathParameters['id']!);

final routerProvider = Provider<GoRouter>((ref) {
  // Tell the router to re-check redirects when something they depend on changes (logged in or out,
  // temporary password, role). Not for a new email or photo: a re-check then could undo a pop.
  final authChanged = ValueNotifier<int>(0);
  ref.listen(authControllerProvider, (before, now) {
    if (redirectInputs(before) != redirectInputs(now)) authChanged.value++;
  });
  ref.onDispose(authChanged.dispose);

  final router = GoRouter(
    initialLocation: '/',
    refreshListenable: authChanged,
    redirect: (context, state) => redirectFor(ref.read(authControllerProvider), state.matchedLocation),
    routes: _withBars([
      GoRoute(path: '/splash', builder: (_, _) => const SplashScreen()),
      GoRoute(path: '/login', builder: (_, _) => const LoginScreen()),
      GoRoute(path: '/login/code', builder: (_, _) => const CodeScreen()),
      GoRoute(path: '/login/backup-codes', builder: (_, _) => const BackupCodesScreen()),
      GoRoute(path: '/set-password', builder: (_, _) => const ChangePasswordScreen(forced: true)),
      GoRoute(path: '/', builder: (_, _) => const HomeScreen()),
      GoRoute(path: '/profile', builder: (_, _) => const ProfileScreen()),
      GoRoute(path: '/search', builder: (_, _) => const SearchScreen()),
      GoRoute(
        path: '/file/:id',
        builder: (_, s) => FileViewerScreen(
          file: FileInfo(
            int.parse(s.pathParameters['id']!),
            s.uri.queryParameters['name'] ?? 'File',
            s.uri.queryParameters['type'] ?? '',
            int.tryParse(s.uri.queryParameters['size'] ?? '') ?? 0,
          ),
        ),
      ),
      GoRoute(path: '/my-teachers', builder: (_, _) => const MyTeachersScreen()),
      GoRoute(path: '/notifications', builder: (_, _) => const NotificationsScreen()),
      GoRoute(path: '/settings/notifications', builder: (_, _) => const NotificationSettingsScreen()),
      GoRoute(path: '/profile/password', builder: (_, _) => const ChangePasswordScreen()),
      GoRoute(path: '/profile/logins', builder: (_, _) => const LoginsScreen()),
      GoRoute(path: '/profile/details', builder: (_, _) => const MyDetailsScreen()),
      GoRoute(path: '/profile/edit', builder: (_, _) => const EditProfileScreen()),
      GoRoute(path: '/profile/work', builder: (_, _) => const MyWorkScreen()),
      GoRoute(path: '/my-leave', builder: (_, _) => const MyLeaveScreen()),
      GoRoute(path: '/scan', builder: (_, _) => const ScanScreen()),
      GoRoute(
        path: '/my-times',
        builder: (_, s) => MyTimesScreen(month: DateTime.tryParse(s.uri.queryParameters['month'] ?? '')),
      ),
      GoRoute(path: '/office/today', builder: (_, _) => const TodayScreen()),
      GoRoute(
        path: '/office/missing',
        builder: (_, s) => MissingScreen(month: DateTime.tryParse(s.uri.queryParameters['month'] ?? '')),
      ),
      GoRoute(path: '/my-salary', builder: (_, _) => const MySalaryScreen()),
      GoRoute(
        path: '/office/salary',
        builder: (_, s) => SalaryScreen(
          month: DateTime.tryParse(s.uri.queryParameters['month'] ?? ''),
          show: s.uri.queryParameters['show'],
        ),
      ),
      GoRoute(path: '/office/salary-approvals', builder: (_, _) => const SalaryApprovalsScreen()),
      GoRoute(
        path: '/feature/:key',
        // tiles that are built open their real screens
        redirect: (_, state) {
          final key = state.pathParameters['key'];
          final auth = ref.read(authControllerProvider);
          final role = auth is LoggedIn ? auth.user.role : null;
          if (role == Role.student && key == 'teachers') return '/my-teachers';
          if (role == Role.student && key == 'requests') return '/requests';
          return (role == Role.admin ? adminTileRoutes[key] : null) ?? tileRoutes[key];
        },
        builder: (_, state) => ComingSoonScreen(tileKey: state.pathParameters['key']!),
      ),
      for (final role in [Role.student, Role.teacher]) ...[
        GoRoute(
          path: peoplePath(role),
          builder: (_, _) => PeopleListScreen(role: role),
        ),
        GoRoute(
          path: '${peoplePath(role)}/new',
          builder: (_, _) => PersonFormScreen(role: role),
        ),
        GoRoute(
          path: '${peoplePath(role)}/:id',
          builder: (_, s) => PersonDetailScreen(role: role, id: _id(s)),
        ),
        GoRoute(
          path: '${peoplePath(role)}/:id/edit',
          builder: (_, s) => PersonFormScreen(role: role, id: _id(s)),
        ),
      ],
      GoRoute(path: '/assignments', builder: (_, _) => const AssignmentsHomeScreen()),
      GoRoute(
        path: '/assignments/class/:id',
        builder: (_, s) => ClassAssignmentsScreen(offeringId: _id(s)),
      ),
      GoRoute(
        path: '/assignments/class/:id/new',
        builder: (_, s) =>
            AssignmentFormScreen(offeringId: _id(s), week: int.tryParse(s.uri.queryParameters['week'] ?? '')),
      ),
      GoRoute(
        path: '/assignments/:id',
        builder: (_, s) => AssignmentDetailScreen(id: _id(s)),
      ),
      GoRoute(
        path: '/assignments/:id/edit',
        builder: (_, s) => _EditAssignment(id: _id(s)),
      ),
      GoRoute(
        path: '/assignments/:id/hand-in',
        builder: (_, s) => HandInScreen(assignmentId: _id(s)),
      ),
      GoRoute(
        path: '/assignments/:id/discussion',
        builder: (_, s) => DiscussionScreen(assignmentId: _id(s)),
      ),
      GoRoute(
        path: '/submissions/:id',
        builder: (_, s) => GradeScreen(submissionId: _id(s)),
      ),
      GoRoute(
        path: '/students/:id',
        builder: (_, s) => StudentDetailScreen(studentId: _id(s)),
      ),
      GoRoute(path: '/announcements', builder: (_, _) => const AnnouncementHomeScreen()),
      GoRoute(
        path: '/announcements/subject/:id',
        builder: (_, s) =>
            SubjectChatsScreen(subjectId: _id(s), sessionId: int.tryParse(s.uri.queryParameters['session'] ?? '')),
      ),
      GoRoute(
        path: '/announcements/chat/:id',
        builder: (_, s) => ChatScreen(offeringId: _id(s)),
      ),
      GoRoute(
        path: '/announcements/chat/:id/poll',
        builder: (_, s) => NewPollScreen(offeringId: _id(s)),
      ),
      GoRoute(path: '/notices', builder: (_, _) => const NoticesScreen()),
      GoRoute(path: '/notices/new', builder: (_, _) => const NewNoticeScreen()),
      GoRoute(
        path: '/opened/notice/:id',
        builder: (_, s) => NoticeReadersScreen(id: _id(s)),
      ),
      GoRoute(
        path: '/opened/resource/:id',
        builder: (_, s) => WhoOpenedScreen(id: _id(s)),
      ),
      GoRoute(
        path: '/resources/:id/questions',
        builder: (_, s) => QuestionsScreen(resourceId: _id(s)),
      ),
      GoRoute(path: '/history', builder: (_, _) => const HistoryScreen()),
      GoRoute(
        path: '/admin/students/:id/history',
        builder: (_, s) => HistoryScreen(studentId: _id(s)),
      ),
      GoRoute(path: '/grades', builder: (_, _) => const GradeHomeScreen()),
      GoRoute(
        path: '/grades/my/:id',
        builder: (_, s) => MyClassGradesScreen(offeringId: _id(s)),
      ),
      GoRoute(
        path: '/grades/class/:id',
        builder: (_, s) => GradebookScreen(offeringId: _id(s)),
      ),
      GoRoute(
        path: '/grades/class/:id/enter/:part',
        builder: (_, s) => EnterMarksScreen(offeringId: _id(s), componentId: int.parse(s.pathParameters['part']!)),
      ),
      GoRoute(
        path: '/grades/class/:id/parts',
        builder: (_, s) => ClassPartsScreen(offeringId: _id(s)),
      ),
      GoRoute(
        path: '/grades/class/:id/student/:student',
        builder: (_, s) =>
            StaffStudentGradesScreen(offeringId: _id(s), studentId: int.parse(s.pathParameters['student']!)),
      ),
      GoRoute(path: '/course', builder: (_, _) => const CourseHomeScreen()),
      GoRoute(
        path: '/course/my/:id',
        builder: (_, s) => MyCourseScreen(offeringId: _id(s)),
      ),
      GoRoute(
        path: '/resources/class/:id',
        builder: (_, s) => ResourcesScreen(offeringId: _id(s)),
      ),
      GoRoute(
        path: '/resources/class/:id/new',
        builder: (_, s) => ResourceFormScreen(offeringId: _id(s), link: s.uri.queryParameters['kind'] == 'link'),
      ),
      GoRoute(
        path: '/resources/class/:id/edit/:resource',
        builder: (_, s) => ResourceFormScreen(offeringId: _id(s), resourceId: int.parse(s.pathParameters['resource']!)),
      ),
      GoRoute(
        path: '/admin/subjects/:id/parts',
        builder: (_, s) => SubjectPartsScreen(subjectId: _id(s), subjectName: s.uri.queryParameters['name']),
      ),
      GoRoute(path: '/admin/grade-scale', builder: (_, _) => const GradeScaleScreen()),
      GoRoute(path: '/attendance', builder: (_, _) => const AttendanceHomeScreen()),
      GoRoute(path: '/attendance/class/:id', builder: (_, s) => sheetFromRoute(_id(s), s.uri.queryParameters)),
      GoRoute(
        path: '/attendance/cover/:id',
        builder: (_, s) => sheetFromRoute(_id(s), s.uri.queryParameters, cover: true),
      ),
      GoRoute(
        path: '/attendance/class/:id/changes',
        builder: (_, s) => ChangesScreen(offeringId: _id(s)),
      ),
      GoRoute(
        path: '/attendance/class/:id/changes/:change',
        builder: (_, s) => ChangeScreen(id: int.parse(s.pathParameters['change']!), offeringId: _id(s)),
      ),
      GoRoute(
        path: '/attendance/class/:id/history',
        builder: (_, s) => AttendanceHistoryScreen(offeringId: _id(s), pick: s.uri.queryParameters['pick'] == '1'),
      ),
      GoRoute(
        path: '/attendance/class/:id/summary',
        builder: (_, s) => AttendanceSummaryScreen(offeringId: _id(s)),
      ),
      GoRoute(
        path: '/attendance/my/:id',
        builder: (_, s) => MyClassScreen(offeringId: _id(s)),
      ),
      GoRoute(path: '/admin/attendance-settings', builder: (_, _) => const AttendanceSettingsScreen()),
      GoRoute(
        path: '/timetable',
        builder: (_, s) => TimetableScreen(day: DateTime.tryParse(s.uri.queryParameters['day'] ?? '')),
      ),
      GoRoute(
        path: '/office/class-control',
        builder: (_, s) => ClassControlScreen(
          day: DateTime.tryParse(s.uri.queryParameters['day'] ?? ''),
          pick: s.uri.queryParameters['pick'],
        ),
      ),
      GoRoute(path: '/admin/class-hours', builder: (_, _) => const ClassHoursScreen()),
      GoRoute(
        path: '/admin/classes/:id/times',
        builder: (_, s) => ClassTimesScreen(offeringId: _id(s)),
      ),
      GoRoute(path: '/office/access', builder: (_, _) => const AccessScreen()),
      GoRoute(
        path: '/office/access/:id',
        builder: (_, s) => PersonAccessScreen(id: _id(s)),
      ),
      GoRoute(path: '/office/reports', builder: (_, _) => const ReportsScreen()),
      GoRoute(
        path: '/office/reports/material/:id',
        builder: (_, s) => ClassMaterialScreen(offeringId: _id(s), title: s.extra as String?),
      ),
      GoRoute(path: '/office/changes', builder: (_, _) => const ChangesScreen()),
      GoRoute(
        path: '/office/changes/:id',
        builder: (_, s) => ChangeScreen(id: _id(s)),
      ),
      GoRoute(path: '/office/requests', builder: (_, _) => const AdminRequestsScreen()),
      GoRoute(
        path: '/office/requests/:id',
        builder: (_, s) => AdminRequestScreen(id: _id(s)),
      ),
      GoRoute(path: '/office/new-students', builder: (_, _) => const NewStudentsScreen()),
      GoRoute(path: '/office/approvals', builder: (_, _) => const AdminRequestsScreen(approvals: true)),
      GoRoute(
        path: '/office/approvals/:id',
        builder: (_, s) => AdminRequestScreen(id: _id(s), approvals: true),
      ),
      GoRoute(path: '/office/employees', builder: (_, _) => const EmployeesScreen()),
      GoRoute(path: '/office/employees/new', builder: (_, _) => const EmployeeFormScreen()),
      GoRoute(
        path: '/office/employees/:id',
        builder: (_, s) => EmployeeScreen(id: _id(s), tab: s.uri.queryParameters['tab']),
      ),
      GoRoute(
        path: '/office/employees/:id/edit',
        builder: (_, s) => EmployeeFormScreen(id: _id(s)),
      ),
      GoRoute(path: '/office/leave', builder: (_, _) => const HrLeaveScreen()),
      GoRoute(
        path: '/office/leave/:id',
        builder: (_, s) => LeaveScreen(id: _id(s)),
      ),
      GoRoute(path: '/office/leave-approvals', builder: (_, _) => const LeaveApprovalsScreen()),
      GoRoute(
        path: '/office/leave-approvals/:id',
        builder: (_, s) => LeaveScreen(id: _id(s), approvals: true),
      ),
      GoRoute(path: '/requests', builder: (_, _) => const MyRequestsScreen()),
      GoRoute(path: '/requests/new', builder: (_, _) => const AskLeaveScreen()),
      GoRoute(
        path: '/requests/new/:kind',
        builder: (_, s) => AskOtherScreen(kind: s.pathParameters['kind']!),
      ),
      GoRoute(path: '/admin/course', builder: (_, _) => const CourseAdminScreen()),
      GoRoute(
        path: '/admin/programs/:id',
        builder: (_, s) => ProgramScreen(id: _id(s)),
      ),
      GoRoute(
        path: '/admin/classes/:id',
        builder: (_, s) => OfferingScreen(id: _id(s)),
      ),
    ]),
  );
  ref.onDispose(router.dispose);
  return router;
});

/// The edit form needs the class id: read it from the assignment first.
class _EditAssignment extends ConsumerWidget {
  const _EditAssignment({required this.id});
  final int id;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final a = ref.watch(assignmentProvider(id)).value;
    if (a == null) return const Scaffold(body: Center(child: CircularProgressIndicator()));
    return AssignmentFormScreen(offeringId: a.offeringId, assignmentId: id);
  }
}
