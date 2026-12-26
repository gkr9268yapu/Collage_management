/// Safe login (Stage 11d): the code by email on a new device, backup codes, and "Where I am logged in".
library;

import 'models.dart';

/// The password was right, but this phone is new for the account: a code is needed.
class CodeStep {
  const CodeStep({
    required this.ticket,
    required this.first,
    required this.needsEmail,
    required this.mayChangeEmail,
    required this.email,
    required this.problem,
    required this.backup,
    required this.waitSeconds,
    required this.minutes,
  });

  /// Belongs to this one login. The server wants it with the code.
  final String ticket;

  /// The first login with a code: it also confirms the email address.
  final bool first;

  /// The college has no address yet: type one first.
  final bool needsEmail;
  final bool mayChangeEmail;

  /// Where the code went, e.g. "g•••@gmail.com".
  final String? email;

  /// Why no code was sent.
  final String? problem;

  /// This person has backup codes.
  final bool backup;
  final int waitSeconds;
  final int minutes;

  factory CodeStep.fromJson(Map<String, dynamic> j) => CodeStep(
    ticket: j['ticket'] as String,
    first: j['first'] as bool,
    needsEmail: j['needs_email'] as bool,
    mayChangeEmail: j['may_change_email'] as bool,
    email: j['email'] as String?,
    problem: j['problem'] as String?,
    backup: j['backup'] as bool,
    waitSeconds: j['wait_seconds'] as int,
    minutes: j['minutes'] as int,
  );
}

/// What a login gives: the session, or the second step.
sealed class LoginResult {
  const LoginResult(this.deviceKey);

  /// The phone keeps it and sends it with the next login, so the server knows this phone again.
  final String deviceKey;
}

class LoginDone extends LoginResult {
  const LoginDone(super.deviceKey, this.session, this.backupCodes);
  final Session session;

  /// Only after the first login with a code: shown once.
  final List<String>? backupCodes;
}

class LoginNeedsCode extends LoginResult {
  const LoginNeedsCode(super.deviceKey, this.step);
  final CodeStep step;
}

class LoginDevice {
  const LoginDevice({
    required this.id,
    required this.name,
    required this.isApp,
    required this.ip,
    required this.firstAt,
    required this.lastAt,
    required this.current,
    required this.loggedIn,
    required this.knownUntil,
  });

  final int id;
  final String name;
  final bool isApp;
  final String? ip;
  final DateTime firstAt;
  final DateTime lastAt;
  final bool current;
  final bool loggedIn;
  final DateTime? knownUntil;

  factory LoginDevice.fromJson(Map<String, dynamic> j) => LoginDevice(
    id: j['id'] as int,
    name: j['name'] as String,
    isApp: j['kind'] == 'app',
    ip: j['ip'] as String?,
    firstAt: parseUtc(j['first_at'] as String),
    lastAt: parseUtc(j['last_at'] as String),
    current: j['current'] as bool,
    loggedIn: j['logged_in'] as bool,
    knownUntil: j['known_until'] == null ? null : parseUtc(j['known_until'] as String),
  );
}

class MyLogins {
  const MyLogins({
    required this.emailStep,
    required this.email,
    required this.knownDays,
    required this.backupLeft,
    required this.devices,
  });

  final bool emailStep;
  final String? email;
  final int knownDays;
  final int backupLeft;
  final List<LoginDevice> devices;

  factory MyLogins.fromJson(Map<String, dynamic> j) => MyLogins(
    emailStep: j['email_step'] as bool,
    email: j['email'] as String?,
    knownDays: j['known_days'] as int,
    backupLeft: j['backup_left'] as int,
    devices: [for (final d in j['devices'] as List) LoginDevice.fromJson(d as Map<String, dynamic>)],
  );
}
