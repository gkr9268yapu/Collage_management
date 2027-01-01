/// The Resources of a class: documents (notes, slides) and links (videos, online tools).
library;

import 'admin_models.dart' show Offering;
import 'assignment_models.dart' show Author, FileInfo;
import 'attendance_models.dart' show niceDate;
import 'models.dart' show parseUtc;

DateTime? _time(Object? v) => v == null ? null : parseUtc(v as String);

List<T> _list<T>(Object? from, T Function(Map<String, dynamic> x) read) => [
  for (final x in from as List? ?? const []) read(x as Map<String, dynamic>),
];

/// The emojis a student can give a document or a link: the server's name, the picture, and what it says.
const emojis = {
  'like': (sign: '👍', says: 'I like it'),
  'heart': (sign: '❤️', says: 'I love it'),
  'idea': (sign: '💡', says: 'It gave me an idea'),
  'thanks': (sign: '🙏', says: 'Thank you'),
  'wow': (sign: '😮', says: 'Wow'),
  'think': (sign: '🤔', says: 'It makes me think'),
};

class Resource {
  const Resource({
    required this.id,
    required this.title,
    this.description,
    this.file,
    this.url,
    required this.addedOn,
    this.iOpened,
    this.opened,
    this.students,
    this.counts = const {},
    this.mine,
    this.questions = 0,
    this.openQuestions = 0,
  });
  final int id;
  final String title;
  final String? description;
  final FileInfo? file; // a document...
  final Uri? url; // ...or a link
  final DateTime addedOn;
  final bool? iOpened; // only for a student
  final int? opened; // how many students opened it; only for the teachers of the class and the admin
  final int? students; // ...of so many
  final Map<String, int> counts; // emoji -> how many gave it
  final String? mine; // my emoji
  final int questions;
  final int openQuestions; // without an answer of the teacher

  factory Resource.fromJson(Map<String, dynamic> j) => Resource(
    id: j['id'] as int,
    title: j['title'] as String,
    description: j['description'] as String?,
    file: j['file'] == null ? null : FileInfo.fromJson(j['file'] as Map<String, dynamic>),
    url: j['url'] == null ? null : Uri.parse(j['url'] as String),
    addedOn: DateTime.parse('${j['created_at']}Z').toLocal(), // the server sends UTC without "Z"
    iOpened: j['i_opened'] as bool?,
    opened: j['opened'] as int?,
    students: j['students'] as int?,
    counts: ((j['reactions'] as Map?)?['counts'] as Map? ?? const {}).cast<String, int>(),
    mine: (j['reactions'] as Map?)?['mine'] as String?,
    questions: j['questions'] as int? ?? 0,
    openQuestions: j['open_questions'] as int? ?? 0,
  );

  /// "PPTX", "PDF"
  String get fileType {
    final name = file?.name ?? '';
    return name.contains('.') ? name.split('.').last.toUpperCase() : 'File';
  }

  /// "PDF · 2.4 MB · 20 Dec 2026" or "youtube.com · 20 Dec 2026"
  String get facts => [
    if (file != null) ...[fileType, file!.sizeText] else url!.host.replaceFirst('www.', ''),
    niceDate(addedOn),
  ].join(' · ');
}

class ClassResources {
  const ClassResources({
    required this.documents,
    required this.links,
    this.canEdit = false,
    this.canReact = false,
    this.otherClasses = const [],
    this.maxFileMb = 50,
  });
  final List<Resource> documents;
  final List<Resource> links;
  final bool canEdit;
  final bool canReact; // a student, while the session runs
  final List<({int id, String section})> otherClasses; // my other sections of this subject
  final int maxFileMb;

  factory ClassResources.fromJson(Map<String, dynamic> j) {
    List<Resource> list(String key) => [for (final r in j[key] as List) Resource.fromJson(r as Map<String, dynamic>)];
    return ClassResources(
      documents: list('documents'),
      links: list('links'),
      canEdit: j['can_edit'] as bool,
      canReact: j['can_react'] as bool? ?? false,
      otherClasses: [
        for (final c in (j['other_classes'] as List).cast<Map<String, dynamic>>())
          (id: c['id'] as int, section: c['section'] as String),
      ],
      maxFileMb: j['max_file_mb'] as int,
    );
  }

  Resource? find(int id) => [...documents, ...links].where((r) => r.id == id).firstOrNull;

  /// "3 documents · 1 link"
  String get summary {
    String many(int n, String one) => '$n $one${n == 1 ? '' : 's'}';
    if (documents.isEmpty && links.isEmpty) return 'Nothing added yet';
    return [
      if (documents.isNotEmpty) many(documents.length, 'document'),
      if (links.isNotEmpty) many(links.length, 'link'),
    ].join(' · ');
  }
}

// ---------- who opened it ----------
typedef OpenedBy = ({Author student, DateTime? firstAt, DateTime? lastAt, String? emoji});

class OpenedList {
  OpenedList.fromJson(Map<String, dynamic> j)
    : title = j['title'] as String,
      opened = _list(j['opened'], _by),
      notOpened = _list(j['not_opened'], _by),
      canRemind = j['can_remind'] as bool,
      remindedAt = _time(j['reminded_at']);
  final String title;
  final List<OpenedBy> opened, notOpened;
  final bool canRemind;
  final DateTime? remindedAt;

  static OpenedBy _by(Map<String, dynamic> x) => (
    student: Author.fromJson(x['student'] as Map<String, dynamic>),
    firstAt: _time(x['first_at']),
    lastAt: _time(x['last_at']),
    emoji: x['emoji'] as String?,
  );
}

// ---------- questions under it ----------
/// A question or an answer.
class Post {
  Post.fromJson(Map<String, dynamic> j)
    : id = j['id'] as int,
      author = Author.fromJson(j['author'] as Map<String, dynamic>),
      body = j['body'] as String?,
      createdAt = parseUtc(j['created_at'] as String),
      changed = j['changed_at'] != null,
      fromTeacher = j['from_teacher'] as bool,
      isRight = j['is_right'] as bool,
      removed = j['removed'] as bool,
      canChange = j['can_change'] as bool,
      canRemove = j['can_remove'] as bool;
  final int id;
  final Author author;
  final String? body; // null: the student removed the own question, but it has answers
  final DateTime createdAt;
  final bool changed;
  final bool fromTeacher; // or from the admin
  final bool isRight, removed, canChange, canRemove;
}

class Question {
  Question.fromJson(Map<String, dynamic> j)
    : question = Post.fromJson(j['question'] as Map<String, dynamic>),
      answers = _list(j['answers'], Post.fromJson),
      answered = j['answered'] as bool;
  final Post question;
  final List<Post> answers; // the right one first, then the teacher's, then the classmates'
  final bool answered;
}

class Questions {
  Questions.fromJson(Map<String, dynamic> j)
    : title = j['title'] as String,
      all = _list(j['questions'], Question.fromJson),
      canAsk = j['can_ask'] as bool,
      canAnswer = j['can_answer'] as bool,
      canMark = j['can_mark'] as bool;
  final String title; // of the document
  final List<Question> all; // newest first
  final bool canAsk, canAnswer, canMark;
}

// ---------- Reports, Study material ----------
/// A teacher, a course, or one class ([offering]).
class MaterialNumbers {
  MaterialNumbers.fromJson(Map<String, dynamic> j)
    : id = j['id'] as int?,
      name = j['name'] as String?,
      offering = j['offering'] == null ? null : Offering.fromJson(j['offering'] as Map<String, dynamic>),
      documents = j['documents'] as int,
      links = j['links'] as int,
      openedPercent = j['opened_percent'] as int?,
      questions = j['questions'] as int,
      openQuestions = j['open_questions'] as int,
      classes = _list(j['classes'], MaterialNumbers.fromJson);
  final int? id;
  final String? name;
  final Offering? offering;
  final int documents, links, questions, openQuestions;
  final int? openedPercent; // null: nothing to open yet
  final List<MaterialNumbers> classes;
}

class MaterialReport {
  MaterialReport.fromJson(Map<String, dynamic> j)
    : sessionId = j['session_id'] as int?,
      session = j['session'] as String?,
      teachers = _list(j['teachers'], MaterialNumbers.fromJson),
      subjects = _list(j['subjects'], MaterialNumbers.fromJson);
  final int? sessionId;
  final String? session;
  final List<MaterialNumbers> teachers, subjects;
}

/// One document or link of a class, with its numbers.
class ResourceNumbers {
  ResourceNumbers.fromJson(Map<String, dynamic> j)
    : id = j['id'] as int,
      title = j['title'] as String,
      isLink = j['is_link'] as bool,
      addedOn = parseUtc(j['created_at'] as String).toLocal(),
      opened = j['opened'] as int,
      students = j['students'] as int,
      questions = j['questions'] as int,
      openQuestions = j['open_questions'] as int;
  final int id;
  final String title;
  final bool isLink;
  final DateTime addedOn;
  final int opened, students, questions, openQuestions;
}
