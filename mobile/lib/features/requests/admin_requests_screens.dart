/// Requests of students (Stage 12b): the pages Requests for the admin, and Approvals for the founder and
/// management. What waits, what was answered, and one request with its buttons.
library;

import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/api_client.dart' show ApiException;
import '../../data/admin_models.dart' show Person;
import '../../data/assignment_models.dart' show niceDateTime;
import '../../data/attendance_models.dart' show niceDate;
import '../../data/models.dart' show Role, studyText;
import '../../data/request_models.dart';
import '../../data/request_repository.dart';
import '../admin/admin_common.dart';
import '../assignments/assignment_widgets.dart' show FileList;
import '../assignments/class_assignments_screen.dart' show roleOf;
import '../employees/leave_screens.dart' show ApprovalsSwitch;
import '../home/home_providers.dart' show approvalsBoardProvider;
import '../office/office_common.dart' show NoteBox, askForm;
import 'my_requests_screens.dart' show RequestTags, requestRepositoryProvider;
import 'request_widgets.dart';
import 'send_on_screen.dart';

final _requestProvider = FutureProvider.autoDispose.family<StudentRequest, ({int id, bool approvals})>(
  (ref, k) => ref.read(requestRepositoryProvider).one(k.id, approvals: k.approvals),
);
final _movesOfProvider = FutureProvider.autoDispose.family<SectionMoves, int>(
  (ref, id) => ref.read(requestRepositoryProvider).movesOf(id),
);

class AdminRequestsScreen extends ConsumerStatefulWidget {
  const AdminRequestsScreen({super.key, this.approvals = false});
  final bool approvals; // the page of the founder and management

  @override
  ConsumerState<AdminRequestsScreen> createState() => _AdminRequestsScreenState();
}

class _AdminRequestsScreenState extends ConsumerState<AdminRequestsScreen> {
  final _search = TextEditingController();
  Timer? _debounce;
  String _state = 'waiting';
  List<StudentRequest> _items = const [];
  bool _loading = true;
  bool _hasMore = false;
  Object? _error;
  int _request = 0; // ignores answers to old searches

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _debounce?.cancel();
    _search.dispose();
    super.dispose();
  }

  Future<void> _load({bool more = false}) async {
    final request = ++_request;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final page = await ref
          .read(requestRepositoryProvider)
          .list(
            approvals: widget.approvals,
            state: _state,
            search: _search.text.trim(),
            offset: more ? _items.length : 0,
          );
      if (!mounted || request != _request) return;
      setState(() {
        final known = {
          if (more)
            for (final r in _items) r.id,
        };
        _items = [
          if (more) ..._items,
          for (final r in page)
            if (!known.contains(r.id)) r,
        ];
        _hasMore = page.length == RequestRepository.pageSize;
        _loading = false;
      });
    } catch (e) {
      if (!mounted || request != _request) return;
      setState(() {
        _error = e;
        _loading = false;
      });
    }
  }

  void _again(VoidCallback set) {
    setState(() {
      set();
      _items = const [];
    });
    _load();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text(widget.approvals ? 'Approvals' : 'Requests')),
    body: Column(
      children: [
        if (widget.approvals) const ApprovalsSwitch(leave: false),
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 0),
          child: SegmentedButton<String>(
            key: const Key('requests_answered'),
            showSelectedIcon: false,
            expandedInsets: EdgeInsets.zero,
            segments: [
              const ButtonSegment(value: 'waiting', label: Text('Waiting')),
              if (!widget.approvals) const ButtonSegment(value: 'with_office', label: Text('With office')),
              const ButtonSegment(value: 'answered', label: Text('Answered')),
            ],
            selected: {_state},
            onSelectionChanged: (v) => _again(() => _state = v.single),
          ),
        ),
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
          child: TextField(
            key: const Key('requests_search'),
            controller: _search,
            onChanged: (_) {
              _debounce?.cancel();
              _debounce = Timer(const Duration(milliseconds: 400), () => _again(() {}));
            },
            decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Name or student ID'),
          ),
        ),
        Expanded(child: _list()),
      ],
    ),
  );

  Widget _list() {
    if (_items.isEmpty && _loading) return const Center(child: CircularProgressIndicator());
    if (_error != null) {
      return AsyncView<void>(
        value: AsyncError(_error!, StackTrace.empty),
        data: (_) => const SizedBox(),
        onRetry: _load,
      );
    }
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView(
        key: const Key('requests_list'),
        physics: const AlwaysScrollableScrollPhysics(),
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
        children: [
          if (_items.isEmpty)
            EmptyNote(
              _search.text.trim().isNotEmpty
                  ? 'No request matches.'
                  : switch (_state) {
                      'answered' => 'Nothing answered yet.',
                      'with_office' => 'The founder and management have nothing to answer.',
                      _ => 'No request is waiting.',
                    },
            ),
          for (final r in _items)
            listCard(
              context,
              ListTile(
                key: Key('request_${r.id}'),
                title: Text(r.student!.fullName),
                subtitle: Text(
                  [
                    r.student!.about,
                    '${r.kindText}, ${r.about}',
                    if (r.kind == 'leave') r.classesText,
                    if (r.kind == 'section_change' && r.takesEffect != null) r.whenText,
                  ].join('\n'),
                ),
                isThreeLine: true,
                trailing: _state == 'answered' || r.sentLate ? RequestTags(r, status: _state == 'answered') : null,
                onTap: () async {
                  await context.push('/office/${widget.approvals ? 'approvals' : 'requests'}/${r.id}');
                  if (mounted) await _load(); // it may be answered now
                },
              ),
            ),
          if (_hasMore)
            Center(
              child: _loading
                  ? const CircularProgressIndicator()
                  : OutlinedButton(
                      key: const Key('load_more'),
                      onPressed: () => _load(more: true),
                      child: const Text('Show more'),
                    ),
            ),
        ],
      ),
    );
  }
}

class AdminRequestScreen extends ConsumerWidget {
  const AdminRequestScreen({super.key, required this.id, this.approvals = false});
  final int id;
  final bool approvals;

  void _again(WidgetRef ref) {
    ref.invalidate(_requestProvider((id: id, approvals: approvals)));
    ref.invalidate(_movesOfProvider(id));
    ref.invalidate(approvalsBoardProvider);
    ref.invalidate(personProvider); // the status, the section and the classes may be new
  }

  Future<void> _decide(BuildContext context, WidgetRef ref, StudentRequest r, {required bool approve}) async {
    final name = r.student!.fullName;
    final verb = approvals ? 'Agree' : 'Approve';
    final back = approve && r.kind == 'come_back';
    Person? person;
    int? section;
    if (back) {
      person = await attempt(context, () => ref.read(personProvider((role: Role.student, id: r.student!.id)).future));
      if (person?.program == null || !context.mounted) return;
      final sections = await attempt(context, () => ref.read(sectionsProvider(person!.program!.id).future));
      if (sections == null || !context.mounted) return;
      // the old section, when it still exists
      if (sections.any((s) => s.id == person?.section?.id)) section = person!.section!.id;
    }
    final saved = await askForm(
      context,
      title: approve ? (approvals ? 'Agree to this request?' : 'Approve this request?') : 'Refuse this request?',
      yes: approve ? verb : 'Refuse',
      intro: '${r.kindText} of $name, ${r.about}.${approve ? _what(r) : ''}',
      before: !back
          ? null
          : StatefulBuilder(
              builder: (_, setState) => SectionDropdown(
                programId: person?.program?.id,
                value: section,
                noneLabel: 'Choose a section',
                onChanged: (v) => setState(() => section = v),
              ),
            ),
      boxes: [
        (
          key: 'answer',
          label: approve ? 'Message to the student (optional)' : 'Why?',
          value: null,
          hint: !approve
              ? 'The student reads this'
              : r.kind == 'leave'
              ? 'Attendance is not changed. The teacher sees “Approved leave” and still marks the student.'
              : null,
          min: approve ? 0 : 1,
          max: 500,
          lines: 3,
        ),
      ],
      onSave: (typed) async {
        if (back && section == null) throw ApiException('Choose a section');
        await ref
            .read(requestRepositoryProvider)
            .decide(
              r.id,
              approvals: approvals,
              approve: approve,
              answer: typed['answer'] ?? '',
              sectionId: back ? section : null,
            );
      },
    );
    _again(ref); // also after Cancel: somebody else may have answered
    if (saved && context.mounted) {
      showMessage(context, '${approve ? (approvals ? 'Agreed' : 'Approved') : 'Refused'}. $name gets a notification');
    }
  }

  /// What an approval does, in a sentence. Leave has it under the text box.
  static String _what(StudentRequest r) => switch (r.kind) {
    'study_break' =>
      ' During the break the student can only read. Running classes end without a grade and stay in the history as '
          '“Study break”.',
    'section_change' when r.takesEffect == 'now' => ' The classes change at once, as shown on the page.',
    'section_change' => ' The student finishes this session in the old section.',
    'come_back' =>
      ' The student studies again at once, with the same ID and record. Then add them to the classes of the session.',
    _ => '',
  };

  Future<void> _sendOn(BuildContext context, WidgetRef ref, StudentRequest r) async {
    await Navigator.of(context).push<bool>(
      MaterialPageRoute(
        builder: (_) => SendOnScreen(studentId: r.student!.id, name: r.student!.fullName, kind: r.kind, request: r),
      ),
    );
    _again(ref);
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final key = (id: id, approvals: approvals);
    return Scaffold(
      appBar: AppBar(title: Text(approvals ? 'Approval' : 'Request')),
      body: AsyncView<StudentRequest>(
        value: ref.watch(_requestProvider(key)),
        onRetry: () => ref.invalidate(_requestProvider(key)),
        data: (r) => ListView(
          key: const Key('request_page'),
          padding: const EdgeInsets.all(16),
          children: [
            Row(
              children: [
                Expanded(child: Text(r.kindText, style: Theme.of(context).textTheme.titleLarge)),
                RequestTags(r),
              ],
            ),
            const SizedBox(height: 12),
            _student(context, ref, r.student!),
            for (final (label, value) in _facts(r))
              ListTile(
                contentPadding: EdgeInsets.zero,
                dense: true,
                title: Text(label),
                subtitle: Text(value, style: Theme.of(context).textTheme.bodyLarge),
              ),
            if (r.file != null) FileList([r.file!]),
            if (r.breaks case final b?) ...[const SizedBox(height: 16), BreaksBox(b)],
            if (approvals && r.withOffice && r.kind == 'section_change') ...[
              const SizedBox(height: 16),
              switch (ref.watch(_movesOfProvider(id))) {
                AsyncData(:final value) => MovesBox(value, now: r.takesEffect == 'now', marksRule: r.marksRule),
                AsyncError(:final error) => NoteBox([errorText(error)], warning: true),
                _ => const Center(child: CircularProgressIndicator()),
              },
            ],
            for (final (text, warning) in _notes(r)) ...[
              const SizedBox(height: 12),
              NoteBox([text], warning: warning),
            ],
            const SizedBox(height: 16),
            ..._tools(context, ref, r),
          ],
        ),
      ),
    );
  }

  Widget _student(BuildContext context, WidgetRef ref, RequestStudent s) {
    // the page of a student is for the admin and the teachers of the class
    final link = !approvals && roleOf(ref) != Role.staff;
    return listCard(
      context,
      ListTile(
        key: const Key('request_student'),
        leading: const Icon(Icons.person_outline),
        title: Text(s.fullName),
        subtitle: Text(s.about),
        trailing: link ? const Icon(Icons.chevron_right) : null,
        onTap: link ? () => context.push('/students/${s.id}') : null,
      ),
    );
  }

  static List<(String, String)> _facts(StudentRequest r) => [
    ...switch (r.kind) {
      'leave' => [('Days', r.daysText), ('Classes', r.classesText)],
      'section_change' => [
        ('From', r.fromSection ?? '–'),
        ('To', r.toSection ?? 'The student leaves it to the college'),
        if (r.takesEffect != null) ('From when', r.whenText),
        if (r.marksRule != null)
          (
            'Marks',
            r.marksRule == 'by_week'
                ? 'Go along, matched by week as a percentage'
                : 'The new teacher types them. Only the attendance goes along',
          ),
      ],
      'study_break' => [('First day', niceDate(r.firstDay)), ('Wants to come back', niceDate(r.lastDay))],
      _ => [('Wants to come back', niceDate(r.firstDay))],
    },
    ('Reason', r.reason),
    (
      r.askedBy == null ? 'Sent' : 'Asked by',
      '${r.askedBy == null ? '' : '${r.askedBy}, for the student, '}${niceDateTime(r.sentAt)}',
    ),
    if (r.checkedBy != null)
      (
        'Checked by',
        '${r.checkedBy}, ${niceDateTime(r.checkedAt!)}${r.advice == null ? '' : '\nTo the student: ${r.advice}'}',
      ),
    if (r.answeredAt != null)
      (
        'Answer',
        '${r.statusText} by ${r.answeredBy ?? 'the office'}, ${niceDateTime(r.answeredAt!)}'
            '${r.answer == null ? '' : '\n${r.answer}'}',
      ),
  ];

  List<(String, bool)> _notes(StudentRequest r) {
    final status = r.student!.status;
    return [
      if (r.sentLate) ('Sent late: the class had already started. You decide if it is still accepted.', false),
      if (!approvals && r.status != 'approved' && status != (r.kind == 'come_back' ? 'on_break' : 'studying'))
        ('The status of this student is “${studyText(status)}” by now.', true),
      if (r.status == 'taken_back') ('The student has taken this request back.', false),
      if (!approvals && r.withOffice) ('The founder or management answers this. Nothing changes before that.', false),
      if (approvals && r.waiting) ('This request is with the admin again.', false),
      if (approvals && r.withOffice && r.whyNot != null) ('${r.whyNot}.', true),
      if (r.status == 'approved' && r.kind == 'study_break' && !r.started)
        ('The break starts by itself on ${niceDate(r.firstDay)}.', false),
    ];
  }

  List<Widget> _tools(BuildContext context, WidgetRef ref, StudentRequest r) {
    final open = approvals ? r.withOffice && r.whyNot == null : r.waiting;
    // the admin reverts only their own answer, and sending on; the office reverts the answer of the office
    final own = approvals || !r.twoSteps || r.checkedBy == null;
    final why = r.changeId == null
        ? null
        : r.answeredAt != null && own
        ? 'Was the answer a mistake? Revert it in the change history, then the request waits again.'
        : !approvals && r.withOffice
        ? 'Sent on by mistake? Revert it in the change history.'
        : null;
    return [
      if (open) ...[
        if (!approvals && r.twoSteps)
          FilledButton(
            key: const Key('request_send_on'),
            onPressed: () => _sendOn(context, ref, r),
            child: const Text('Check and send on'),
          )
        else
          FilledButton(
            key: const Key('request_approve'),
            onPressed: () => _decide(context, ref, r, approve: true),
            child: Text(approvals ? 'Agree' : 'Approve'),
          ),
        const SizedBox(height: 8),
        OutlinedButton(
          key: const Key('request_refuse'),
          onPressed: () => _decide(context, ref, r, approve: false),
          child: const Text('Refuse'),
        ),
      ],
      if (why != null) ...[
        Text(why),
        const SizedBox(height: 8),
        OutlinedButton.icon(
          key: const Key('request_change'),
          icon: const Icon(Icons.history),
          label: const Text('Open the change'),
          onPressed: () async {
            await context.push('/office/changes/${r.changeId}');
            _again(ref);
          },
        ),
      ],
    ];
  }
}
