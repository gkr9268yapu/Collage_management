/// The bell list and the notification switches (Stage 10b).
library;

import 'models.dart';

class AppNotification {
  const AppNotification({
    required this.id,
    required this.kind,
    required this.title,
    required this.body,
    required this.data,
    required this.createdAt,
    this.read = false,
  });

  final int id;

  /// messages / work / grades / submitted
  final String kind;
  final String title;
  final String body;

  /// Which screen to open (the same as the push notification's data).
  final Map<String, String> data;
  final DateTime createdAt;
  final bool read;

  AppNotification copyWith({bool? read}) => AppNotification(
    id: id,
    kind: kind,
    title: title,
    body: body,
    data: data,
    createdAt: createdAt,
    read: read ?? this.read,
  );

  factory AppNotification.fromJson(Map<String, dynamic> j) => AppNotification(
    id: j['id'] as int,
    kind: j['kind'] as String,
    title: j['title'] as String,
    body: j['body'] as String? ?? '',
    data: {for (final e in (j['data'] as Map? ?? const {}).entries) '${e.key}': '${e.value}'},
    createdAt: parseUtc(j['created_at'] as String),
    read: j['read'] as bool? ?? false,
  );
}

class NotificationsPage {
  const NotificationsPage({required this.items, required this.unread, required this.more});
  final List<AppNotification> items;
  final int unread;
  final bool more;

  factory NotificationsPage.fromJson(Map<String, dynamic> j) => NotificationsPage(
    items: [for (final n in j['items'] as List) AppNotification.fromJson(n as Map<String, dynamic>)],
    unread: j['unread'] as int? ?? 0,
    more: j['more'] as bool? ?? false,
  );
}

/// Which phone pop-ups the person wants. The bell list always shows everything.
class NotificationSwitches {
  const NotificationSwitches({this.messages = true, this.work = true, this.grades = true});
  final bool messages;
  final bool work;
  final bool grades;

  factory NotificationSwitches.fromJson(Map<String, dynamic> j) => NotificationSwitches(
    messages: j['messages'] as bool? ?? true,
    work: j['work'] as bool? ?? true,
    grades: j['grades'] as bool? ?? true,
  );
}

/// "just now", "5 min ago", "3 h ago", "yesterday", "4 days ago", "12 Dec".
String agoText(DateTime t, DateTime now) {
  final d = now.difference(t);
  if (d.inMinutes < 1) return 'just now';
  if (d.inMinutes < 60) return '${d.inMinutes} min ago';
  if (d.inHours < 24) return '${d.inHours} h ago';
  if (d.inDays < 2) return 'yesterday';
  if (d.inDays < 7) return '${d.inDays} days ago';
  const months = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
  final l = t.toLocal();
  return '${l.day} ${months[l.month - 1]}';
}
