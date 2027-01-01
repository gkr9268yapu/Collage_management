/// Reports, the tab Study material: what the teachers put in, how much the students open, and open questions
/// (Stage 19). For the admin and the founder: it has names of teachers.
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/admin_models.dart' show Offering;
import '../../data/attendance_models.dart' show niceDate;
import '../../data/resource_models.dart';
import '../admin/admin_common.dart' show AsyncView;
import 'office_common.dart' show officeRepositoryProvider;
import 'soft.dart';

final materialProvider = FutureProvider.autoDispose.family<MaterialReport, int?>(
  (ref, session) => ref.read(officeRepositoryProvider).materialReport(sessionId: session),
);

final _classProvider = FutureProvider.autoDispose.family<List<ResourceNumbers>, int>(
  (ref, offeringId) => ref.read(officeRepositoryProvider).classMaterial(offeringId),
);

String _many(int n, String one) => '$n $one${n == 1 ? '' : 's'}';
String _section(Offering o) => '${o.program.code}-${o.section.name}';

List<Widget> materialCards(MaterialReport r) => [_ByWhom(r)];

class _ByWhom extends StatefulWidget {
  const _ByWhom(this.r);
  final MaterialReport r;

  @override
  State<_ByWhom> createState() => _ByWhomState();
}

class _ByWhomState extends State<_ByWhom> {
  bool _courses = false;
  int? _open;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context), r = widget.r;
    final rows = _courses ? r.subjects : r.teachers;
    return SoftCard(
      title: 'Documents and links',
      sub:
          '“Opened” is how much of everything the students could open they have opened. '
          'Touch a name to see the classes.',
      children: [
        const SizedBox(height: 14),
        SegmentedButton<bool>(
          key: const Key('material_by'),
          showSelectedIcon: false,
          segments: const [
            ButtonSegment(value: false, label: Text('By teacher')),
            ButtonSegment(value: true, label: Text('By course')),
          ],
          selected: {_courses},
          onSelectionChanged: (v) => setState(() {
            _courses = v.single;
            _open = null;
          }),
        ),
        const SizedBox(height: 8),
        if (rows.isEmpty)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 16),
            child: Text(
              r.session == null ? 'No session has started yet.' : 'No classes in this session.',
              style: s.text,
            ),
          ),
        for (final (i, g) in rows.indexed) ...[
          if (i > 0) Divider(height: 1, color: s.line),
          SoftFold(
            key: Key('material_${g.id}'),
            open: _open == g.id,
            onTap: () => setState(() => _open = _open == g.id ? null : g.id),
            row: _Numbers(g, name: g.name!),
            inside: Padding(
              padding: const EdgeInsets.only(left: 12, bottom: 8),
              child: Column(children: [for (final c in g.classes) _class(context, s, c)]),
            ),
          ),
        ],
      ],
    );
  }

  Widget _class(BuildContext context, Soft s, MaterialNumbers c) {
    final o = c.offering!;
    final some = c.documents + c.links > 0;
    return InkWell(
      key: Key('material_class_${o.id}'),
      borderRadius: BorderRadius.circular(12),
      onTap: some
          ? () => context.push('/office/reports/material/${o.id}', extra: '${o.subject.name}, ${_section(o)}')
          : null,
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 10),
        child: Row(
          children: [
            Expanded(
              child: _Numbers(
                c,
                name: _courses
                    ? [_section(o), o.teachers.map((t) => t.fullName).join(', ')].where((x) => x.isNotEmpty).join('. ')
                    : '${o.subject.name}, ${_section(o)}',
                small: true,
              ),
            ),
            const SizedBox(width: 6),
            Icon(Icons.chevron_right, size: 22, color: some ? s.mute : Colors.transparent),
          ],
        ),
      ),
    );
  }
}

/// The name, what was put in, the part that was opened, and the questions.
class _Numbers extends StatelessWidget {
  const _Numbers(this.g, {required this.name, this.small = false});
  final MaterialNumbers g;
  final String name;
  final bool small;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context), percent = g.openedPercent;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Expanded(
              child: Text(name, style: s.text.copyWith(fontWeight: small ? FontWeight.w600 : FontWeight.w700)),
            ),
            const SizedBox(width: 10),
            Text(percent == null ? '–' : '$percent%', style: s.text.copyWith(fontWeight: FontWeight.w700)),
          ],
        ),
        const SizedBox(height: 6),
        SoftBar((percent ?? 0) / 100, color: s.blue, height: 6),
        const SizedBox(height: 6),
        Text(
          [
            _many(g.documents, 'document'),
            _many(g.links, 'link'),
            _many(g.questions, 'question'),
            if (g.openQuestions > 0) '${g.openQuestions} without an answer',
          ].join(' · '),
          style: s.small,
        ),
      ],
    );
  }
}

/// One class: each document and link, and with a touch the names.
class ClassMaterialScreen extends ConsumerWidget {
  const ClassMaterialScreen({super.key, required this.offeringId, this.title});
  final int offeringId;
  final String? title;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = Soft.of(context);
    return Scaffold(
      backgroundColor: s.page,
      appBar: AppBar(
        backgroundColor: s.page,
        surfaceTintColor: Colors.transparent,
        scrolledUnderElevation: 0,
        title: Text(
          title ?? 'Study material',
          style: TextStyle(color: s.ink, fontWeight: FontWeight.w700),
        ),
      ),
      body: RefreshIndicator(
        onRefresh: () => ref.refresh(_classProvider(offeringId).future),
        child: AsyncView(
          value: ref.watch(_classProvider(offeringId)),
          onRetry: () => ref.invalidate(_classProvider(offeringId)),
          data: (rows) => ListView(
            key: const Key('class_material'),
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(softGap, 8, softGap, 28),
            children: [
              SoftCard(
                sub: 'Touch a line to see who opened it.',
                children: [
                  const SizedBox(height: 6),
                  for (final (i, r) in rows.indexed) ...[
                    if (i > 0) Divider(height: 1, color: s.line),
                    InkWell(
                      key: Key('material_resource_${r.id}'),
                      borderRadius: BorderRadius.circular(12),
                      onTap: () => context.push('/opened/resource/${r.id}'),
                      child: Padding(
                        padding: const EdgeInsets.symmetric(vertical: 12),
                        child: Row(
                          children: [
                            Icon(r.isLink ? Icons.link : Icons.description_outlined, color: s.mute),
                            const SizedBox(width: 12),
                            Expanded(
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.start,
                                children: [
                                  Text(r.title, style: s.text.copyWith(fontWeight: FontWeight.w600)),
                                  Text(
                                    [
                                      niceDate(r.addedOn),
                                      if (r.questions > 0) _many(r.questions, 'question'),
                                      if (r.openQuestions > 0) '${r.openQuestions} without an answer',
                                    ].join(' · '),
                                    style: s.small,
                                  ),
                                ],
                              ),
                            ),
                            const SizedBox(width: 10),
                            Text('${r.opened} of ${r.students}', style: s.text.copyWith(fontWeight: FontWeight.w700)),
                          ],
                        ),
                      ),
                    ),
                  ],
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}
