/// The admin checks a section change or a study break and sends it to the founder and management, or asks for one
/// for a student. The page shows what happens with every class before it is sent (Stage 12b).
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/admin_models.dart';
import '../../data/attendance_models.dart' show niceDate;
import '../../data/models.dart' show Role;
import '../../data/request_models.dart';
import '../admin/admin_common.dart';
import '../office/office_common.dart' show NoteBox;
import '../home/home_providers.dart' show approvalsBoardProvider;
import 'my_requests_screens.dart' show requestRepositoryProvider;
import 'request_widgets.dart';

final _movesProvider = FutureProvider.autoDispose.family<SectionMoves, ({int student, int section})>(
  (ref, k) => ref.read(requestRepositoryProvider).moves(k.student, k.section),
);

class SendOnScreen extends ConsumerStatefulWidget {
  const SendOnScreen({super.key, required this.studentId, required this.name, required this.kind, this.request});
  final int studentId;
  final String name;
  final String kind; // section_change / study_break
  final StudentRequest? request; // null: the admin asks for the student

  @override
  ConsumerState<SendOnScreen> createState() => _SendOnScreenState();
}

class _SendOnScreenState extends ConsumerState<SendOnScreen> {
  final _reason = TextEditingController();
  final _advice = TextEditingController();
  late int? _section = widget.request?.toSectionId;
  bool _now = false;
  String _marks = 'by_week';
  DateTime? _first;
  DateTime? _back;
  bool _busy = false;

  bool get _change => widget.kind == 'section_change';

  @override
  void dispose() {
    _reason.dispose();
    _advice.dispose();
    super.dispose();
  }

  Future<void> _pick({required bool first}) async {
    final today = DateUtils.dateOnly(DateTime.now());
    final from = first ? today.subtract(const Duration(days: 60)) : (_first ?? today).add(const Duration(days: 1));
    final now = (first ? _first : _back) ?? today;
    final day = await showDatePicker(
      context: context,
      firstDate: from,
      lastDate: today.add(const Duration(days: 3650)),
      initialDate: now.isBefore(from) ? from : now,
    );
    if (day != null) setState(() => first ? _first = day : _back = day);
  }

  Future<void> _send() async {
    if (_change && _section == null) return showMessage(context, 'Choose the new section');
    if (widget.request == null) {
      if (!_change && (_first == null || _back == null)) return showMessage(context, 'Choose both days');
      if (_reason.text.trim().isEmpty) return showMessage(context, 'Write the reason');
    }
    setState(() => _busy = true);
    final done = await attempt(context, () async {
      await ref
          .read(requestRepositoryProvider)
          .sendOn(
            requestId: widget.request?.id,
            studentId: widget.studentId,
            kind: widget.kind,
            advice: _advice.text.trim(),
            sectionId: _change ? _section : null,
            takesEffect: _change ? (_now ? 'now' : 'next_session') : null,
            marksRule: _change && _now ? _marks : null,
            reason: _reason.text.trim(),
            first: _first,
            back: _back,
          );
      return true;
    });
    if (!mounted) return;
    setState(() => _busy = false);
    if (done != true) return;
    ref.invalidate(approvalsBoardProvider);
    showMessage(context, 'Sent on. The founder or management answers');
    Navigator.pop(context, true);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(_change ? 'Section change' : 'Study break')),
    body: _change
        ? AsyncView<Person>(
            value: ref.watch(personProvider((role: Role.student, id: widget.studentId))),
            onRetry: () => ref.invalidate(personProvider((role: Role.student, id: widget.studentId))),
            data: _form,
          )
        : _form(null),
  );

  Widget _choice<T>(String title, T value, ValueChanged<T> onChanged, List<(T, String, String, String)> items) =>
      RadioGroup<T>(
        groupValue: value,
        onChanged: (v) => onChanged(v as T),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            const SizedBox(height: 16),
            Text(title, style: Theme.of(context).textTheme.titleMedium),
            for (final (v, key, name, more) in items)
              RadioListTile<T>(
                key: Key(key),
                contentPadding: EdgeInsets.zero,
                value: v,
                title: Text(name),
                subtitle: Text(more),
              ),
          ],
        ),
      );

  Widget _day(String key, String label, DateTime? value, {required bool first}) => ListTile(
    key: Key(key),
    contentPadding: EdgeInsets.zero,
    leading: const Icon(Icons.event),
    title: Text(label),
    subtitle: Text(value == null ? 'Choose a day' : niceDate(value)),
    trailing: const Icon(Icons.edit_calendar),
    onTap: () => _pick(first: first),
  );

  Widget _form(Person? p) {
    final programId = p?.program?.id;
    final sections = programId == null ? const AsyncLoading<List<Section>>() : ref.watch(sectionsProvider(programId));
    final usable = [
      for (final s in sections.value ?? const <Section>[])
        if (s.id != p?.section?.id) s,
    ];
    final section = usable.any((s) => s.id == _section) ? _section : null;
    return ListView(
      key: const Key('send_on_form'),
      padding: const EdgeInsets.all(20),
      children: [
        Text(widget.name, style: Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w700)),
        const SizedBox(height: 8),
        const Text(
          'The founder or management must agree. Nothing changes before that. You can’t agree to a request that you '
          'send on yourself.',
        ),
        const SizedBox(height: 16),
        if (_change) ...[
          if (sections.hasError)
            NoteBox([errorText(sections.error!)], warning: true)
          else if (sections.hasValue && usable.isEmpty)
            const NoteBox(['This program has no other section.'], warning: true)
          else
            DropdownButtonFormField<int>(
              key: ValueKey('new_section_${usable.length}'),
              initialValue: section,
              isExpanded: true,
              decoration: const InputDecoration(labelText: 'New section'),
              items: [for (final s in usable) DropdownMenuItem(value: s.id, child: Text(s.label))],
              onChanged: (v) => setState(() => _section = v),
            ),
          _choice<bool>('From when?', _now, (v) => setState(() => _now = v), const [
            (
              false,
              'from_next',
              'From the next session on',
              'The normal way. The student finishes this session in the old section',
            ),
            (true, 'from_now', 'Now', 'Only for an exception. The running classes change too, with the attendance'),
          ]),
          if (_now)
            _choice<String>('What happens with the marks?', _marks, (v) => setState(() => _marks = v), const [
              (
                'by_week',
                'marks_by_week',
                'Match by week',
                'Each mark goes to the same work of the same week, as a percentage',
              ),
              ('attendance_only', 'marks_typed', 'Only the attendance goes along', 'The new teacher types the marks'),
            ]),
          const SizedBox(height: 16),
          if (section != null)
            switch (ref.watch(_movesProvider((student: widget.studentId, section: section)))) {
              AsyncData(:final value) => MovesBox(value, now: _now, marksRule: _now ? _marks : null),
              AsyncError(:final error) => NoteBox([errorText(error)], warning: true),
              _ => const Center(child: CircularProgressIndicator()),
            },
        ] else if (widget.request == null) ...[
          _day('break_first', 'First day', _first, first: true),
          _day('break_back', 'Wants to come back on', _back, first: false),
        ],
        const SizedBox(height: 16),
        if (widget.request == null) ...[
          TextField(
            key: const Key('send_reason'),
            controller: _reason,
            minLines: 2,
            maxLines: 5,
            maxLength: 1000,
            textCapitalization: TextCapitalization.sentences,
            decoration: const InputDecoration(
              labelText: 'Reason',
              counterText: '',
              helperText: 'The student reads this too',
            ),
          ),
          const SizedBox(height: 12),
        ],
        TextField(
          key: const Key('send_advice'),
          controller: _advice,
          minLines: 2,
          maxLines: 5,
          maxLength: 500,
          textCapitalization: TextCapitalization.sentences,
          decoration: const InputDecoration(
            labelText: 'What should the student do? (optional)',
            counterText: '',
            helperText:
                'For example: bring a paper of your parents to the office. The student gets it as a notification.',
            helperMaxLines: 3,
          ),
        ),
        const SizedBox(height: 20),
        FilledButton(
          key: const Key('send_on_save'),
          onPressed: _busy ? null : _send,
          child: _busy
              ? const SizedBox.square(dimension: 18, child: CircularProgressIndicator(strokeWidth: 2))
              : const Text('Send on'),
        ),
      ],
    );
  }
}
