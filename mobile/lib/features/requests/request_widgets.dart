/// Parts of the pages Requests and Approvals that the admin, the founder and management share (Stage 12b).
library;

import 'package:material_ui/material_ui.dart';

import '../../data/attendance_models.dart' show niceDate;
import '../../data/request_models.dart';
import '../office/office_common.dart' show NoteBox;

String _many(int n, String one) => '$n $one${n == 1 ? '' : 's'}';

/// 7.5 -> "7.5", 15.0 -> "15"
String _num(double n) {
  final two = n.toStringAsFixed(2);
  return two.replaceFirst(RegExp(r'\.?0+$'), '');
}

/// The study breaks of a student, and all their days together.
class BreaksBox extends StatelessWidget {
  const BreaksBox(this.b, {super.key});
  final StudyBreaks b;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Column(
      key: const Key('study_breaks'),
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text('Study breaks', style: text.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
        const SizedBox(height: 4),
        Text(
          b.list.isEmpty
              ? 'No study break until now.'
              : '${_many(b.list.length, 'study break')}, ${_many(b.days, 'day')} in all',
        ),
        for (final x in b.list) ...[
          const SizedBox(height: 10),
          Text(
            '${niceDate(x.first)} to ${x.ended == null ? 'now' : niceDate(x.ended!)}',
            style: const TextStyle(fontWeight: FontWeight.w600),
          ),
          Text(
            [
              _many(x.days, 'day'),
              if (x.ended != null)
                x.cameBack ? 'came back' : 'did not come back'
              else if (x.backOn != null)
                'wants to come back on ${niceDate(x.backOn!)}',
            ].join(', '),
            style: text.bodySmall,
          ),
        ],
      ],
    );
  }
}

/// What a section change does with every class, before anybody agrees.
class MovesBox extends StatelessWidget {
  const MovesBox(this.m, {super.key, required this.now, this.marksRule});
  final SectionMoves m;
  final bool now; // false: from the next session on
  final String? marksRule; // by_week / attendance_only

  List<String> _lines(SectionMove c) {
    if (!c.moves) return ['Stays in ${c.fromSection}: ${m.toSection} does not have this subject.'];
    if (c.planned) return ['Goes to ${m.toSection}. This class has not started yet.'];
    if (!now) return ['Stays in ${c.fromSection} until the session ends.'];
    final byWeek = marksRule == 'by_week';
    final typed = [
      if (!byWeek)
        for (final x in c.marks) x.what,
      ...c.toType,
    ];
    return [
      'Goes to ${m.toSection}, with ${_many(c.days, 'day')} of attendance'
          '${byWeek ? ' and ${_many(c.marks.length, 'mark')}' : ''}.',
      if (byWeek)
        for (final x in c.marks) '${x.what}: ${_num(x.old)} / ${_num(x.oldMax)} → ${_num(x.now)} / ${_num(x.nowMax)}',
      if (byWeek && c.left.isNotEmpty) 'Can’t go along: ${c.left.join('; ')}.',
      if (typed.isNotEmpty) 'The new teacher types: ${typed.join(', ')}.',
    ];
  }

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    return Column(
      key: const Key('section_moves'),
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Text('What happens with the classes', style: text.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
        if (m.classes.isEmpty) const Text('The student is in no class now. Only the section changes.'),
        for (final c in m.classes) ...[
          const SizedBox(height: 12),
          Text(c.subject, style: const TextStyle(fontWeight: FontWeight.w600)),
          Text(c.session, style: text.bodySmall),
          for (final line in _lines(c)) Padding(padding: const EdgeInsets.only(top: 3), child: Text(line)),
        ],
        if (m.also.isNotEmpty) ...[
          const SizedBox(height: 12),
          NoteBox([
            '${m.toSection} has more classes, and the student is not in them: ${m.also.join('; ')}. '
                'The admin can add the student on the page of the class.',
          ]),
        ],
      ],
    );
  }
}
