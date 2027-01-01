/// Notices (Stage 19): the chat "Notices" on top of Announcement, as the server sends it.
library;

import 'assignment_models.dart' show Author, FileInfo;
import 'models.dart' show parseUtc;

DateTime? _time(Object? v) => v == null ? null : parseUtc(v as String);

List<T> _list<T>(Object? from, T Function(Map<String, dynamic> x) read) => [
  for (final x in from as List? ?? const []) read(x as Map<String, dynamic>),
];

class Notice {
  Notice.fromJson(Map<String, dynamic> j)
    : id = j['id'] as int,
      body = j['body'] as String,
      file = j['file'] == null ? null : FileInfo.fromJson(j['file'] as Map<String, dynamic>),
      eventDate = j['event_date'] == null ? null : DateTime.parse(j['event_date'] as String),
      sentTo = j['sent_to'] as String,
      writer = Author.fromJson(j['writer'] as Map<String, dynamic>),
      asAdmin = j['as_admin'] as bool,
      createdAt = parseUtc(j['created_at'] as String),
      changedAt = _time(j['changed_at']),
      isNew = j['is_new'] as bool,
      canChange = j['can_change'] as bool,
      people = j['people'] as int?,
      opened = j['opened'] as int?;
  final int id;
  final String body;
  final FileInfo? file;
  final DateTime? eventDate; // stands on Home until this day is over
  final String sentTo; // "Everybody", "BIT-N"
  final Author writer;
  final bool asAdmin; // false: a teacher, for the own classes
  final DateTime createdAt;
  final DateTime? changedAt;
  final bool isNew; // I have not opened it yet
  final bool canChange;
  final int? people; // how many got it; only for the writer and the admin
  final int? opened;
}

class NoticesPage {
  NoticesPage.fromJson(Map<String, dynamic> j)
    : notices = _list(j['notices'], Notice.fromJson),
      hasMore = j['has_more'] as bool,
      canWrite = j['can_write'] as String?;
  final List<Notice> notices; // newest first
  final bool hasMore;
  final String? canWrite; // college (the admin), classes (a teacher), or null
}

/// The line "Notices" on top of the chats.
class NoticesChat {
  NoticesChat.fromJson(Map<String, dynamic> j)
    : unread = j['unread'] as int,
      lastText = j['last_text'] as String?,
      lastAt = _time(j['last_at']),
      canWrite = j['can_write'] as String?;
  final int unread;
  final String? lastText;
  final DateTime? lastAt;
  final String? canWrite;
}

typedef NoticeChoice = ({int id, String name, int? programId});

/// To whom I may write: programs, sections, subjects, classes. A teacher gets only classes.
class NoticeChoices {
  NoticeChoices.fromJson(Map<String, dynamic> j)
    : of = {
        for (final key in const ['programs', 'sections', 'subjects', 'classes'])
          key: _list(
            j[key],
            (c) => (id: c['id'] as int, name: c['name'] as String, programId: c['program_id'] as int?),
          ),
      };
  final Map<String, List<NoticeChoice>> of;
}

/// How many people a notice would reach.
class NoticeCount {
  NoticeCount.fromJson(Map<String, dynamic> j)
    : students = j['students'] as int,
      teachers = j['teachers'] as int,
      others = j['others'] as int;
  final int students, teachers, others;
  int get all => students + teachers + others;

  /// "84 students and 6 teachers"
  String get text {
    String many(int n, String one) => '$n $one${n == 1 ? '' : 's'}';
    final parts = [
      if (students > 0) many(students, 'student'),
      if (teachers > 0) many(teachers, 'teacher'),
      if (others > 0) many(others, 'other employee'),
    ];
    if (parts.isEmpty) return 'Nobody';
    final last = parts.removeLast();
    return parts.isEmpty ? last : '${parts.join(', ')} and $last';
  }
}

typedef NoticeReader = ({Author person, DateTime? openedAt});

class NoticeReaders {
  NoticeReaders.fromJson(Map<String, dynamic> j)
    : opened = _list(j['opened'], _reader),
      notOpened = _list(j['not_opened'], _reader);
  final List<NoticeReader> opened, notOpened;

  static NoticeReader _reader(Map<String, dynamic> x) =>
      (person: Author.fromJson(x['person'] as Map<String, dynamic>), openedAt: _time(x['opened_at']));
}
