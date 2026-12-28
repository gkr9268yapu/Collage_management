/// Change history (Stage 11b, classes 11c): who changed what and when, and a way to revert it.
/// The server decides who sees and who reverts what.
library;

import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/assignment_models.dart' show niceDateTime;
import '../../data/office_models.dart';
import '../../data/office_repository.dart';
import '../admin/admin_common.dart';
import '../attendance/attendance_providers.dart' show classInfoProvider;
import '../auth/auth_controller.dart';
import '../home/home_providers.dart' show approvalsBoardProvider;
import 'office_common.dart';

class ChangesScreen extends ConsumerStatefulWidget {
  const ChangesScreen({super.key, this.offeringId});

  /// Only the work in this class: opened by its teacher. null = the page of the office.
  final int? offeringId;

  @override
  ConsumerState<ChangesScreen> createState() => _ChangesScreenState();
}

class _ChangesScreenState extends ConsumerState<ChangesScreen> {
  final _search = TextEditingController();
  Timer? _debounce;
  String? _kind;
  bool _classes = false; // the founder and the admin switch between the office and the classes
  DateTimeRange? _days;

  List<Change> _items = const [];
  bool _loading = true;
  bool _hasMore = false;
  Object? _error;
  int _request = 0; // ignores answers to old searches

  /// Who sees the changes of the office and of all classes.
  bool get _both {
    final auth = ref.read(authControllerProvider);
    return widget.offeringId == null && auth is LoggedIn && (auth.user.isFounder || auth.user.isAdmin);
  }

  bool get _filtered => _search.text.trim().isNotEmpty || _kind != null || _days != null;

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

  /// The newest changes, or [more] of the older ones.
  Future<void> _load({bool more = false}) async {
    final request = ++_request;
    setState(() {
      _loading = true;
      _error = null;
    });
    try {
      final page = await ref
          .read(officeRepositoryProvider)
          .changes(
            search: _search.text.trim(),
            kind: _kind,
            first: _days?.start,
            last: _days?.end,
            area: !_both ? null : (_classes ? 'classes' : 'office'),
            offeringId: widget.offeringId,
            offset: more ? _items.length : 0,
          );
      if (!mounted || request != _request) return;
      setState(() {
        final known = {
          if (more)
            for (final c in _items) c.id,
        }; // a new change meanwhile moves the pages by one
        _items = [
          if (more) ..._items,
          for (final c in page)
            if (!known.contains(c.id)) c,
        ];
        _hasMore = page.length == OfficeRepository.pageSize;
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

  void _filter(VoidCallback set) {
    setState(() {
      set();
      _items = const [];
    });
    _load();
  }

  Future<void> _pickDays() async {
    final now = DateTime.now();
    final picked = await showDateRangePicker(
      context: context,
      firstDate: DateTime(2026),
      lastDate: DateTime(now.year, now.month, now.day),
      initialDateRange: _days,
      helpText: 'Changes from which days?',
    );
    if (picked != null && mounted) _filter(() => _days = picked);
  }

  static String _short(DateTime d) => niceDateTime(d).split(',').first.substring(4); // "26 Dec 2026"

  @override
  Widget build(BuildContext context) {
    final auth = ref.watch(authControllerProvider);
    final founder = auth is LoggedIn && auth.user.isFounder;
    final days = _days;
    final id = widget.offeringId;
    final info = id == null ? null : ref.watch(classInfoProvider(id)).value;
    final kinds = id != null || _classes ? classChangeKinds : changeKinds;
    return Scaffold(
      appBar: AppBar(
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('Change history'),
            if (info != null)
              Text(
                '${info.subject.name}, ${info.title}',
                overflow: TextOverflow.ellipsis,
                style: Theme.of(context).textTheme.bodySmall,
              ),
          ],
        ),
      ),
      body: Column(
        children: [
          if (_both)
            Padding(
              padding: const EdgeInsets.fromLTRB(16, 12, 16, 0),
              child: SegmentedButton<bool>(
                key: const Key('changes_area'),
                showSelectedIcon: false,
                expandedInsets: EdgeInsets.zero,
                segments: const [
                  ButtonSegment(value: false, label: Text('Office')),
                  ButtonSegment(value: true, label: Text('Classes')),
                ],
                selected: {_classes},
                onSelectionChanged: (v) => _filter(() {
                  _classes = v.single;
                  _kind = null;
                }),
              ),
            ),
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 0),
            child: TextField(
              key: const Key('changes_search'),
              controller: _search,
              onChanged: (_) {
                _debounce?.cancel();
                _debounce = Timer(const Duration(milliseconds: 400), () => _filter(() {}));
              },
              decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Person or thing'),
            ),
          ),
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 8),
            child: Row(
              children: [
                Expanded(
                  child: DropdownButtonFormField<String?>(
                    key: ValueKey('changes_kind${_classes ? '_classes' : ''}'),
                    initialValue: _kind,
                    isExpanded: true,
                    decoration: const InputDecoration(labelText: 'Kind'),
                    items: [
                      const DropdownMenuItem<String?>(value: null, child: Text('All')),
                      for (final MapEntry(:key, :value) in kinds.entries)
                        DropdownMenuItem<String?>(
                          value: key,
                          child: Text(value, overflow: TextOverflow.ellipsis),
                        ),
                    ],
                    onChanged: (v) => _filter(() => _kind = v),
                  ),
                ),
                const SizedBox(width: 12),
                days == null
                    ? OutlinedButton.icon(
                        key: const Key('changes_days'),
                        onPressed: _pickDays,
                        icon: const Icon(Icons.date_range),
                        label: const Text('Days'),
                      )
                    : IconButton.filledTonal(
                        key: const Key('changes_days_clear'),
                        tooltip: 'Show all days',
                        onPressed: () => _filter(() => _days = null),
                        icon: const Icon(Icons.event_busy),
                      ),
              ],
            ),
          ),
          if (days != null)
            Padding(
              padding: const EdgeInsets.only(bottom: 8),
              child: Text(
                days.start == days.end ? 'Only ${_short(days.start)}' : '${_short(days.start)} to ${_short(days.end)}',
              ),
            ),
          Expanded(child: _list(founder)),
        ],
      ),
    );
  }

  Widget _list(bool founder) {
    if (_items.isEmpty && _loading) return const Center(child: CircularProgressIndicator());
    if (_error != null) {
      return AsyncView<void>(
        value: AsyncError(_error!, StackTrace.empty),
        data: (_) => const SizedBox(),
        onRetry: _load,
      );
    }
    if (_items.isEmpty) {
      return EmptyNote(_filtered ? 'No change matches.' : 'No changes yet. Every change is written here.');
    }
    return RefreshIndicator(
      onRefresh: _load,
      child: ListView.builder(
        key: const Key('changes_list'),
        padding: const EdgeInsets.fromLTRB(16, 4, 16, 24),
        itemCount: _items.length + 2,
        itemBuilder: (context, i) {
          if (i == 0) {
            return Padding(
              padding: const EdgeInsets.only(bottom: 12),
              child: Text(
                widget.offeringId != null
                    ? 'Attendance, marks, assignments and resources of this class. Tap a change to see it, or to revert it.'
                    : founder
                    ? 'Every change in the college. Tap one to see it, or to revert it.'
                    : _both
                    ? 'What the admins changed, and the work in all classes. Tap a change to see it, or to revert it.'
                    : 'What your level changed. Tap a change to see it, or to revert it.',
              ),
            );
          }
          if (i == _items.length + 1) {
            if (!_hasMore) return const SizedBox();
            return Center(
              child: _loading
                  ? const CircularProgressIndicator()
                  : OutlinedButton(
                      key: const Key('load_more'),
                      onPressed: () => _load(more: true),
                      child: const Text('Older changes'),
                    ),
            );
          }
          final c = _items[i - 1];
          return listCard(
            context,
            ListTile(
              key: Key('change_${c.id}'),
              title: Text(c.title),
              subtitle: Text('${c.actorName}, ${c.level}\n${niceDateTime(c.madeAt)}'),
              trailing: c.revertedBy == null ? null : const Tag('Reverted'),
              onTap: () async {
                await context.push(changePath(widget.offeringId, c.id));
                if (mounted) await _load(); // it may have been reverted
              },
            ),
          );
        },
      ),
    );
  }
}

// =====================================================================
// One change
// =====================================================================
/// A teacher stays in the pages of the class; the pages of the office are only for the office.
String changePath(int? offeringId, int id) =>
    offeringId == null ? '/office/changes/$id' : '/attendance/class/$offeringId/changes/$id';

class ChangeScreen extends ConsumerWidget {
  const ChangeScreen({super.key, required this.id, this.offeringId});
  final int id;
  final int? offeringId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    // asked again each time it opens: somebody may have changed the same thing since
    final value = ref.watch(changeProvider(id));
    return Scaffold(
      appBar: AppBar(title: const Text('Change')),
      body: AsyncView<ChangeDetail>(
        value: value,
        onRetry: () => ref.invalidate(changeProvider(id)),
        data: (d) => ListView(
          key: const Key('change_page'),
          padding: const EdgeInsets.all(16),
          children: [
            Text(d.change.title, style: Theme.of(context).textTheme.titleLarge),
            const SizedBox(height: 4),
            Text('${d.change.actorName}, ${d.change.level}\n${niceDateTime(d.change.madeAt)}'),
            if (d.change.reason != null) ...[
              const SizedBox(height: 12),
              Text.rich(
                TextSpan(
                  children: [
                    const TextSpan(
                      text: 'Reason: ',
                      style: TextStyle(fontWeight: FontWeight.w700),
                    ),
                    TextSpan(text: d.change.reason),
                  ],
                ),
              ),
            ],
            if (d.reverts != null)
              _link('see_reverted', 'See the change that this reverted', () {
                context.push(changePath(offeringId, d.reverts!.id));
              }),
            const SizedBox(height: 16),
            _Things(d.things, d.total),
            ..._after(context, ref, d),
          ],
        ),
      ),
    );
  }

  static Widget _link(String key, String text, VoidCallback onTap) => Align(
    alignment: Alignment.centerLeft,
    child: TextButton(key: Key(key), onPressed: onTap, child: Text(text)),
  );

  List<Widget> _after(BuildContext context, WidgetRef ref, ChangeDetail d) {
    final theme = Theme.of(context);
    final by = d.change.revertedBy;
    if (d.canRevert) {
      return [
        const SizedBox(height: 8),
        Text('Before you revert', style: theme.textTheme.titleMedium),
        const SizedBox(height: 4),
        const Text('The old values come back at once, and everybody sees them.'),
        if (d.warnings.isNotEmpty) ...[
          const SizedBox(height: 12),
          NoteBox(d.warnings.map(sentence).toList(), warning: true),
        ],
        if (d.also.isNotEmpty) ...[
          const SizedBox(height: 16),
          Text('This changes too', style: theme.textTheme.titleMedium),
          const SizedBox(height: 8),
          _Things(d.also, d.also.length),
        ],
        const SizedBox(height: 16),
        FilledButton.icon(
          key: const Key('revert'),
          onPressed: () => _revert(context, ref, d),
          icon: const Icon(Icons.history_rounded),
          label: const Text('Revert this change'),
        ),
      ];
    }
    if (by != null) {
      return [
        NoteBox(['${by.actorName} already reverted this on ${niceDateTime(by.madeAt)}.']),
        _link('see_revert', 'See the revert', () => context.push(changePath(offeringId, by.id))),
      ];
    }
    return [
      if (d.whyNot != null) NoteBox([sentence(d.whyNot!)]),
    ];
  }

  Future<void> _revert(BuildContext context, WidgetRef ref, ChangeDetail d) async {
    final done = await askForm(
      context,
      title: 'Revert this change?',
      yes: 'Revert',
      intro: d.change.title,
      before: d.warnings.isEmpty ? null : NoteBox(d.warnings.map(sentence).toList(), warning: true),
      boxes: [
        (
          key: 'reason',
          label: 'Why?',
          value: null,
          hint: 'The reason is kept in the history',
          min: 3,
          max: 500,
          lines: 2,
        ),
      ],
      onSave: (typed) => ref.read(officeRepositoryProvider).revert(id, typed['reason']!),
    );
    if (!done || !context.mounted) return;
    forgetLists(ref);
    ref.invalidate(changeProvider);
    ref.invalidate(approvalsBoardProvider); // an answer may wait again
    showMessage(context, 'Reverted. It is a new line in the history');
  }
}

/// The old and the new values.
class _Things extends StatelessWidget {
  const _Things(this.things, this.total);
  final List<ChangedThing> things;
  final int total;

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        for (final t in things)
          listCard(
            context,
            Padding(
              padding: const EdgeInsets.all(14),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Text(t.title, style: const TextStyle(fontWeight: FontWeight.w700)),
                      ),
                      switch (t.action) {
                        'added' => const Tag('Added', color: Colors.green),
                        'deleted' => Tag('Deleted', color: scheme.error),
                        _ => const Tag('Changed'),
                      },
                    ],
                  ),
                  for (final f in t.fields) ...[
                    const SizedBox(height: 10),
                    Text(f.name, style: TextStyle(fontSize: 12, color: scheme.outline)),
                    if (t.action != 'changed')
                      Text(f.after ?? f.before ?? '')
                    else
                      Text.rich(
                        TextSpan(
                          children: [
                            TextSpan(
                              text: f.before ?? '',
                              style: TextStyle(decoration: TextDecoration.lineThrough, color: scheme.outline),
                            ),
                            const TextSpan(text: '  →  '),
                            TextSpan(
                              text: f.after ?? '',
                              style: const TextStyle(fontWeight: FontWeight.w600),
                            ),
                          ],
                        ),
                      ),
                  ],
                ],
              ),
            ),
          ),
        if (total > things.length)
          Padding(padding: const EdgeInsets.only(bottom: 12), child: Text('And ${total - things.length} more.')),
      ],
    );
  }
}
