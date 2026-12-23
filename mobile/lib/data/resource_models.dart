/// The Resources of a class: documents (notes, slides) and links (videos, online tools).
library;

import 'assignment_models.dart' show FileInfo;
import 'attendance_models.dart' show niceDate;

class Resource {
  const Resource({required this.id, required this.title, this.description, this.file, this.url, required this.addedOn});
  final int id;
  final String title;
  final String? description;
  final FileInfo? file; // a document...
  final Uri? url; // ...or a link
  final DateTime addedOn;

  factory Resource.fromJson(Map<String, dynamic> j) => Resource(
    id: j['id'] as int,
    title: j['title'] as String,
    description: j['description'] as String?,
    file: j['file'] == null ? null : FileInfo.fromJson(j['file'] as Map<String, dynamic>),
    url: j['url'] == null ? null : Uri.parse(j['url'] as String),
    addedOn: DateTime.parse('${j['created_at']}Z').toLocal(), // the server sends UTC without "Z"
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
    this.otherClasses = const [],
    this.maxFileMb = 50,
  });
  final List<Resource> documents;
  final List<Resource> links;
  final bool canEdit;
  final List<({int id, String section})> otherClasses; // my other sections of this subject
  final int maxFileMb;

  factory ClassResources.fromJson(Map<String, dynamic> j) {
    List<Resource> list(String key) => [for (final r in j[key] as List) Resource.fromJson(r as Map<String, dynamic>)];
    return ClassResources(
      documents: list('documents'),
      links: list('links'),
      canEdit: j['can_edit'] as bool,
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
