import 'dart:convert';

import 'admin_models.dart' show Offering;
import 'assignment_models.dart' show Author, FileInfo;
import 'models.dart' show parseUtc;

/// Announcements (Stage 7): class chats with text, files, photos and polls.
DateTime? _time(Object? v) => v == null ? null : parseUtc(v as String);

class Chat {
  const Chat({
    required this.offering,
    required this.unread,
    this.lastSender,
    this.lastPreview,
    this.lastAt,
    this.canPost = true,
  });
  final Offering offering;
  final int unread;
  final String? lastSender;
  final String? lastPreview;
  final DateTime? lastAt;
  final bool canPost;
  factory Chat.fromJson(Map<String, dynamic> j) {
    final last = j['last_message'] as Map<String, dynamic>?;
    return Chat(
      offering: Offering.fromJson(j['offering'] as Map<String, dynamic>),
      unread: j['unread'] as int,
      lastSender: last?['sender'] as String?,
      lastPreview: last?['preview'] as String?,
      lastAt: _time(last?['at']),
      canPost: j['can_post'] as bool? ?? true,
    );
  }

  /// "Sita Sharma: Exam on Friday"
  String get lastLine => lastPreview == null ? 'No messages yet' : '$lastSender: $lastPreview';
}

/// The chats of one subject (a teacher's or the admin's first screen: subject -> sections).
class SubjectChats {
  const SubjectChats(this.subjectId, this.subjectName, this.chats);
  final int subjectId;
  final String subjectName;
  final List<Chat> chats;
  int get unread => chats.fold(0, (sum, c) => sum + c.unread);
}

List<SubjectChats> bySubject(List<Chat> chats) {
  final groups = <int, List<Chat>>{};
  for (final c in chats) {
    groups.putIfAbsent(c.offering.subject.id, () => []).add(c);
  }
  return [for (final e in groups.entries) SubjectChats(e.key, e.value.first.offering.subject.name, e.value)];
}

class PollOption {
  const PollOption(this.id, this.text, this.votes);
  final int id;
  final String text;
  final int votes;
}

class Poll {
  const Poll({
    required this.id,
    required this.question,
    required this.allowMultiple,
    this.closesAt,
    required this.isOpen,
    required this.options,
    required this.voters,
    required this.myVotes,
    required this.canVote,
  });
  final int id;
  final String question;
  final bool allowMultiple;
  final DateTime? closesAt;
  final bool isOpen;
  final List<PollOption> options;
  final int voters;
  final List<int> myVotes;
  final bool canVote;
  factory Poll.fromJson(Map<String, dynamic> j) => Poll(
    id: j['id'] as int,
    question: j['question'] as String,
    allowMultiple: j['allow_multiple'] as bool,
    closesAt: _time(j['closes_at']),
    isOpen: j['is_open'] as bool,
    options: [
      for (final o in j['options'] as List) PollOption((o as Map)['id'] as int, o['text'] as String, o['votes'] as int),
    ],
    voters: j['voters'] as int,
    myVotes: [for (final v in j['my_votes'] as List) v as int],
    canVote: j['can_vote'] as bool,
  );

  int get totalVotes => options.fold(0, (sum, o) => sum + o.votes);

  /// Share of votes for a bar (0..1).
  double share(PollOption o) => totalVotes == 0 ? 0 : o.votes / totalVotes;
}

class ChatMessage {
  const ChatMessage({
    required this.id,
    required this.sender,
    required this.type,
    this.body,
    this.file,
    this.poll,
    required this.createdAt,
    this.removed = false,
    this.removedBy,
    this.canDelete = false,
  });
  final int id;
  final Author sender;
  final String type; // text / file / image / poll
  final String? body;
  final FileInfo? file;
  final Poll? poll;
  final DateTime createdAt;
  final bool removed;
  final String? removedBy;
  final bool canDelete;
  factory ChatMessage.fromJson(Map<String, dynamic> j) => ChatMessage(
    id: j['id'] as int,
    sender: Author.fromJson(j['sender'] as Map<String, dynamic>),
    type: j['type'] as String,
    body: j['body'] as String?,
    file: j['file'] == null ? null : FileInfo.fromJson(j['file'] as Map<String, dynamic>),
    poll: j['poll'] == null ? null : Poll.fromJson(j['poll'] as Map<String, dynamic>),
    createdAt: parseUtc(j['created_at'] as String),
    removed: j['removed'] as bool? ?? false,
    removedBy: j['removed_by'] as String?,
    canDelete: j['can_delete'] as bool? ?? false,
  );
}

class MessagesPage {
  const MessagesPage({
    required this.messages,
    required this.hasMore,
    required this.canPost,
    required this.canPoll,
    this.readOnlyReason,
    this.raw = '',
  });
  final List<ChatMessage> messages; // oldest first
  final bool hasMore;
  final bool canPost;
  final bool canPoll;
  final String? readOnlyReason;
  final String raw; // the server's answer as text: the same text = nothing changed
  factory MessagesPage.fromJson(Map<String, dynamic> j) => MessagesPage(
    messages: [for (final m in j['messages'] as List) ChatMessage.fromJson(m as Map<String, dynamic>)],
    hasMore: j['has_more'] as bool,
    canPost: j['can_post'] as bool,
    canPoll: j['can_poll'] as bool,
    readOnlyReason: j['read_only_reason'] as String?,
    raw: jsonEncode(j),
  );
}

/// Merge a fresh page into what is on screen: newer versions win (votes, removals), order by id.
List<ChatMessage> mergeMessages(List<ChatMessage> shown, List<ChatMessage> fresh) {
  final byId = {for (final m in shown) m.id: m, for (final m in fresh) m.id: m};
  return byId.values.toList()..sort((a, b) => a.id.compareTo(b.id));
}

class Voters {
  const Voters(this.optionText, this.students);
  final String optionText;
  final List<Author> students;
}
