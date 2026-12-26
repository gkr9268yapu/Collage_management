/// The full details of a student (Stage 12a). The server sends them in groups with their names, so a new
/// detail needs no change here. The office fills them in, the student reads their own, a teacher gets none.
library;

class DetailField {
  const DetailField({
    required this.key,
    required this.label,
    this.kind = 'text',
    this.max = 255,
    this.options = const [],
    this.value,
  });
  final String key;
  final String label;
  final String kind; // text, phone, email, date, year, choice
  final int max; // letters
  final List<String> options; // of a choice
  final String? value; // a date is yyyy-mm-dd; null = nothing known

  factory DetailField.fromJson(Map<String, dynamic> j) => DetailField(
    key: j['key'] as String,
    label: j['label'] as String,
    kind: j['kind'] as String,
    max: j['max'] as int,
    options: [for (final o in j['options'] as List) o as String],
    value: j['value'] as String?,
  );
}

class DetailGroup {
  const DetailGroup({required this.key, required this.title, required this.fields});
  final String key;
  final String title;
  final List<DetailField> fields;

  factory DetailGroup.fromJson(Map<String, dynamic> j) => DetailGroup(
    key: j['key'] as String,
    title: j['title'] as String,
    fields: [for (final f in j['fields'] as List) DetailField.fromJson(f as Map<String, dynamic>)],
  );
}

/// null (a list of people, or a server that does not send them) = no groups.
List<DetailGroup> detailGroups(Object? json) => [
  for (final g in json as List? ?? const []) DetailGroup.fromJson(g as Map<String, dynamic>),
];
