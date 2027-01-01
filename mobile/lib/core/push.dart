import 'package:firebase_core/firebase_core.dart';
import 'package:firebase_messaging/firebase_messaging.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../data/models.dart';

/// A notification as the app sees it: the text, and `data` saying which screen it is about.
class PushMessage {
  const PushMessage({required this.title, required this.body, required this.data});
  final String title;
  final String body;
  final Map<String, dynamic> data;
}

/// The phone's push service. Firebase on a real build; [NoPushPlatform] in tests and when the
/// build has no Firebase file (then the app works the same, just without notifications).
abstract class PushPlatform {
  /// Starts the service and asks the user to allow notifications (Android 13+). false = not available.
  Future<bool> start();

  /// This phone's token, which the server sends notifications to.
  Future<String?> token();
  Stream<String> get tokenRefresh;

  /// The user tapped a notification while the app was in the background.
  Stream<PushMessage> get opened;

  /// The tap that started the app from closed, if any.
  Future<PushMessage?> initialOpen();

  /// A notification arrived while the app is open (Android doesn't show it then; the app does).
  Stream<PushMessage> get foreground;
}

class NoPushPlatform implements PushPlatform {
  const NoPushPlatform();
  @override
  Future<bool> start() async => false;
  @override
  Future<String?> token() async => null;
  @override
  Stream<String> get tokenRefresh => const Stream.empty();
  @override
  Stream<PushMessage> get opened => const Stream.empty();
  @override
  Future<PushMessage?> initialOpen() async => null;
  @override
  Stream<PushMessage> get foreground => const Stream.empty();
}

class FirebasePushPlatform implements PushPlatform {
  FirebaseMessaging get _fm => FirebaseMessaging.instance;

  static PushMessage _of(RemoteMessage m) =>
      PushMessage(title: m.notification?.title ?? '', body: m.notification?.body ?? '', data: m.data);

  @override
  Future<bool> start() async {
    try {
      await Firebase.initializeApp(); // Android: android/app/google-services.json (build_college.ps1); iPhone: ios/Runner/GoogleService-Info.plist
    } catch (_) {
      return false; // built without Firebase: no notifications
    }
    await _fm.requestPermission();
    return true;
  }

  @override
  Future<String?> token() async {
    try {
      // The classic FCM token (what the server sends to). firebase_messaging 17 marks it deprecated in
      // favour of an opt-in "installation ID" API that is new and off by default; revisit in a later stage.
      // ignore: deprecated_member_use
      return await _fm.getToken();
    } catch (_) {
      return null; // e.g. no Google Play services on this phone
    }
  }

  @override
  // ignore: deprecated_member_use
  Stream<String> get tokenRefresh => _fm.onTokenRefresh;
  @override
  Stream<PushMessage> get opened => FirebaseMessaging.onMessageOpenedApp.map(_of);
  @override
  Future<PushMessage?> initialOpen() async {
    final m = await _fm.getInitialMessage();
    return m == null ? null : _of(m);
  }

  @override
  Stream<PushMessage> get foreground => FirebaseMessaging.onMessage.map(_of);
}

/// main.dart puts the Firebase one here; tests use a fake.
final pushPlatformProvider = Provider<PushPlatform>((ref) => const NoPushPlatform());

/// This phone's current push token (sent at logout, so the server stops notifying this phone).
class DeviceTokenHolder {
  String? value;
}

final deviceTokenProvider = Provider<DeviceTokenHolder>((ref) => DeviceTokenHolder());

/// Which page the screen [path] is for the bell, and which one: the other way round of [routeForPush]. A chat tells
/// the server by itself how far it was read. Null = no notification leads here.
(String page, int? id)? pageForBell(String path) {
  if (path == '/timetable') return ('timetable', null);
  if (path == '/my-leave') return ('my_leave', null);
  if (path == '/my-times') return ('my_times', null);
  if (path == '/office/missing') return ('missing', null);
  if (path == '/my-salary') return ('my_salary', null);
  if (path == '/office/salary') return ('salary', null);
  if (path == '/office/salary-approvals') return ('salary_approvals', null);
  if (path == '/office/class-control') return ('class_control', null);
  final asked = RegExp(r'^/resources/(\d+)/questions$').firstMatch(path);
  if (asked != null) return ('questions', int.parse(asked[1]!));
  final m = RegExp(
    r'^/(assignments|grades/my|grades/class|resources/class|students|requests|office/requests|office/approvals|office/leave|office/leave-approvals|office/employees|attendance/class)(?:/(\d+))?$',
  ).firstMatch(path);
  if (m == null) return null;
  final id = int.tryParse(m[2] ?? '');
  return switch (m[1]) {
    'requests' || 'office/requests' => ('requests', id),
    'office/approvals' => ('approvals', id),
    'office/leave' => ('leave', id),
    'office/leave-approvals' => ('leave_approvals', id),
    _ when id == null => null, // a list: the thing itself is not open yet
    'assignments' => ('work', id),
    'students' => ('student', id),
    'office/employees' => ('employee', id),
    'attendance/class' => ('attendance', id),
    'resources/class' => ('resources', id),
    _ => ('grades', id),
  };
}

/// "?month=2027-01-01" of the day "2027-01-20"
String _monthOf(Object? day) => day is String && day.length == 10 ? '?month=${day.substring(0, 7)}-01' : '';

/// Which screen a notification opens (see the server's app/services/notify.py), or null.
String? routeForPush(Map<String, dynamic> data, Role role) {
  final offering = data['offering_id'], assignment = data['assignment_id'];
  return switch (data['type']) {
    'chat' when offering != null => '/announcements/chat/$offering',
    'assignment' when assignment != null => '/assignments/$assignment',
    'resource' when offering != null => '/resources/class/$offering',
    'notice' || 'class_notice' => '/notices',
    // teachers: a student asks; students: somebody answered
    'question' || 'answer' when data['resource_id'] != null => '/resources/${data['resource_id']}/questions',
    'submitted' when assignment != null => '/assignments/$assignment', // teachers: a student handed in
    'given_back' when assignment != null => '/assignments/$assignment', // students: hand in again
    'marked' when assignment != null => '/assignments/$assignment', // students: my work was marked
    'grades' when offering != null => role == Role.student ? '/grades/my/$offering' : '/grades/class/$offering',
    'request' when data['request_id'] != null => '/office/requests/${data['request_id']}', // admins: a student asks
    'approval' when data['request_id'] != null => '/office/approvals/${data['request_id']}', // founder, management
    'break_ends' when data['student_id'] != null => '/students/${data['student_id']}', // admins
    'my_request' => '/requests', // students: the college answered
    'class_change' => '/timetable?day=${data['day']}', // moved, cancelled, or another teacher
    'leave_check' when data['leave_id'] != null => '/office/leave/${data['leave_id']}', // HR: somebody asks for leave
    'leave_approval' when data['leave_id'] != null => '/office/leave-approvals/${data['leave_id']}',
    'my_leave' => '/my-leave', // employees: the leave is answered
    // employees: no scan yet, or HR wrote or answered a time
    'scan_reminder' || 'my_times' => '/my-times${_monthOf(data['day'])}',
    'time_request' || 'scan_missing' => '/office/missing', // who corrects the times
    'my_salary' => '/my-salary', // employees: it was paid, or HR answered
    'salary_approval' => '/office/salary-approvals', // founder, management
    'salary_hr' => '/office/salary${data['month'] == null ? '' : '?month=${data['month']}'}', // HR: agreed, or asked
    'salary_question' => '/office/salary?show=questions', // HR: an employee asks
    'class_taught' when offering != null => '/attendance/class/$offering?date=${data['day']}', // admins
    'leave_classes' => '/office/class-control', // admins: classes of a teacher on leave
    'teacher_left' when data['employee_id'] != null => '/office/employees/${data['employee_id']}', // admins
    _ => null,
  };
}
