/// Requests of students, for the admin (Stage 12b): what waits, what was answered, approve or refuse.
library;

import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/assignment_models.dart' show niceDateTime;
import '../../data/models.dart' show Role, studyText;
import '../../data/request_models.dart';
import '../../data/request_repository.dart';
import '../admin/admin_common.dart';
import '../assignments/assignment_widgets.dart' show FileList;
import '../assignments/class_assignments_screen.dart' show roleOf;
import '../office/office_common.dart' show NoteBox, askForm;
import 'my_requests_screens.dart' show RequestTags, requestRepositoryProvider;

final _requestProvider = FutureProvider.autoDispose.family<StudentRequest, int>(
  (ref, id) => ref.read(requestRepositoryProvider).one(id),
);

class AdminRequestsScreen extends ConsumerStatefulWidget {
  const AdminRequestsScreen({super.key});

  @override
  ConsumerState<AdminRequestsScreen> createState() => _AdminRequestsScreenState();
}

class _AdminRequestsScreenState extends ConsumerState<AdminRequestsScreen> {
  final _search = TextEditingController();
  Timer? _debounce;
  bool _answered = false;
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
          .forAdmin(answered: _answered, search: _search.text.trim(), offset: more ? _items.length : 0);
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
    appBar: AppBar(title: const Text('Requests')),
    body: Column(
      children: [
        Padding(
          padding: const EdgeInsets.fromLTRB(16, 12, 16, 0),
          child: SegmentedButton<bool>(
            key: const Key('requests_answered'),
            showSelectedIcon: false,
            expandedInsets: EdgeInsets.zero,
            segments: const [
              ButtonSegment(value: false, label: Text('Waiting')),
              ButtonSegment(value: true, label: Text('Answered')),
            ],
            selected: {_answered},
            onSelectionChanged: (v) => _again(() => _answered = v.single),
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
                  : _answered
                  ? 'Nothing answered yet.'
                  : 'No request is waiting.',
            ),
          for (final r in _items)
            listCard(
              context,
              ListTile(
                key: Key('request_${r.id}'),
                title: Text(r.student!.fullName),
                subtitle: Text('${r.student!.about}\n${r.kindText}, ${r.daysText}\n${r.classesText}'),
                isThreeLine: true,
                trailing: _answered || r.sentLate ? RequestTags(r, status: _answered) : null,
                onTap: () async {
                  await context.push('/office/requests/${r.id}');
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
  const AdminRequestScreen({super.key, required this.id});
  final int id;

  Future<void> _decide(BuildContext context, WidgetRef ref, StudentRequest r, {required bool approve}) async {
    final saved = await askForm(
      context,
      title: approve ? 'Approve this request?' : 'Refuse this request?',
      yes: approve ? 'Approve' : 'Refuse',
      intro: '${r.kindText} of ${r.student!.fullName}, ${r.daysText}',
      boxes: [
        (
          key: 'answer',
          label: approve ? 'Message to the student (optional)' : 'Why?',
          value: null,
          hint: approve
              ? 'Attendance is not changed. The teacher sees “Approved leave” and still marks the student.'
              : 'The student reads this',
          min: approve ? 0 : 1,
          max: 500,
          lines: 3,
        ),
      ],
      onSave: (typed) =>
          ref.read(requestRepositoryProvider).decide(r.id, approve: approve, answer: typed['answer'] ?? ''),
    );
    ref.invalidate(_requestProvider(id)); // also after Cancel: another admin may have answered
    if (saved && context.mounted) {
      showMessage(context, '${approve ? 'Approved' : 'Refused'}. ${r.student!.fullName} gets a notification');
    }
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) => Scaffold(
    appBar: AppBar(title: const Text('Request')),
    body: AsyncView<StudentRequest>(
      value: ref.watch(_requestProvider(id)),
      onRetry: () => ref.invalidate(_requestProvider(id)),
      data: (r) {
        final s = r.student!;
        Widget row(String label, String value) => ListTile(
          contentPadding: EdgeInsets.zero,
          dense: true,
          title: Text(label),
          subtitle: Text(value, style: Theme.of(context).textTheme.bodyLarge),
        );
        return ListView(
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
            listCard(
              context,
              ListTile(
                key: const Key('request_student'),
                leading: const Icon(Icons.person_outline),
                title: Text(s.fullName),
                subtitle: Text(s.about),
                // a person of the office without a class page can't open students in the app
                trailing: roleOf(ref) == Role.staff ? null : const Icon(Icons.chevron_right),
                onTap: roleOf(ref) == Role.staff ? null : () => context.push('/students/${s.id}'),
              ),
            ),
            row('Days', r.daysText),
            row('Classes', r.classesText),
            row('Reason', r.reason),
            row('Sent', niceDateTime(r.sentAt)),
            if (r.file != null) FileList([r.file!]),
            if (r.answeredAt != null)
              row(
                'Answer',
                '${r.statusText} by ${r.answeredBy ?? 'the office'}, ${niceDateTime(r.answeredAt!)}'
                    '${r.answer == null ? '' : '\n${r.answer}'}',
              ),
            if (r.sentLate) ...[
              const SizedBox(height: 8),
              const NoteBox(['Sent late: the class had already started. You decide if it is still accepted.']),
            ],
            if (s.status != 'studying') ...[
              const SizedBox(height: 8),
              NoteBox(['This student is marked as ${studyText(s.status).toLowerCase()} by now.'], warning: true),
            ],
            const SizedBox(height: 16),
            if (r.waiting) ...[
              FilledButton(
                key: const Key('request_approve'),
                onPressed: () => _decide(context, ref, r, approve: true),
                child: const Text('Approve'),
              ),
              const SizedBox(height: 8),
              OutlinedButton(
                key: const Key('request_refuse'),
                onPressed: () => _decide(context, ref, r, approve: false),
                child: const Text('Refuse'),
              ),
            ],
            if (r.answeredAt != null && r.changeId != null) ...[
              const Text('Was the answer a mistake? Revert it in the change history, then the request waits again.'),
              const SizedBox(height: 8),
              OutlinedButton.icon(
                key: const Key('request_change'),
                icon: const Icon(Icons.history),
                label: const Text('Open the change'),
                onPressed: () async {
                  await context.push('/office/changes/${r.changeId}');
                  ref.invalidate(_requestProvider(id));
                },
              ),
            ],
          ],
        );
      },
    ),
  );
}
