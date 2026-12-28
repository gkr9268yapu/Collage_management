/// Requests of the student (Stage 12b): ask for something, read the answer, take a waiting request back.
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/assignment_models.dart' show niceDateTime;
import '../../data/assignment_repository.dart' show PickedFile;
import '../../data/attendance_models.dart' show niceDate;
import '../../data/request_models.dart';
import '../../data/request_repository.dart';
import '../admin/admin_common.dart';
import '../assignments/assignment_providers.dart' show attachmentAccessProvider;
import '../assignments/assignment_widgets.dart' show FileList;
import '../auth/auth_controller.dart' show apiClientProvider;
import '../office/office_common.dart' show NoteBox;

final requestRepositoryProvider = Provider<RequestRepository>((ref) => RequestRepository(ref.read(apiClientProvider)));
final myRequestsProvider = FutureProvider.autoDispose<MyRequests>((ref) => ref.read(requestRepositoryProvider).mine());
final _classesOnProvider = FutureProvider.autoDispose.family<List<DayClass>, DateTime>(
  (ref, day) => ref.read(requestRepositoryProvider).classesOn(day),
);

/// "Waiting", "Approved", ... with its colour, and "Sent late".
class RequestTags extends StatelessWidget {
  const RequestTags(this.r, {super.key, this.status = true});
  final StudentRequest r;
  final bool status; // false: only "Sent late", where all of them wait

  @override
  Widget build(BuildContext context) => Row(
    mainAxisSize: MainAxisSize.min,
    children: [
      if (r.sentLate) Tag('Sent late', color: Theme.of(context).colorScheme.outline),
      if (status)
        Tag(
          r.statusText,
          color: switch (r.status) {
            'approved' => const Color(0xFF2E7D32),
            'refused' => Theme.of(context).colorScheme.error,
            'taken_back' => Theme.of(context).colorScheme.outline,
            _ => const Color(0xFFC77700),
          },
        ),
    ],
  );
}

class MyRequestsScreen extends ConsumerWidget {
  const MyRequestsScreen({super.key});

  Future<void> _takeBack(BuildContext context, WidgetRef ref, StudentRequest r) async {
    final yes = await confirm(
      context,
      title: 'Take this request back?',
      message: '${r.kindText}, ${r.about}. The college will not look at it any more. You can send a new one.',
      yes: 'Take back',
    );
    if (!yes || !context.mounted) return;
    final done = await attempt(context, () async {
      await ref.read(requestRepositoryProvider).takeBack(r.id);
      return true;
    });
    ref.invalidate(myRequestsProvider); // also when it failed: it may be answered by now
    if (done == true && context.mounted) showMessage(context, 'Taken back');
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final value = ref.watch(myRequestsProvider);
    final kinds = value.value?.mayAsk ?? const <String>[];
    return Scaffold(
      appBar: AppBar(title: const Text('Requests')),
      floatingActionButton: kinds.isEmpty
          ? null
          : FloatingActionButton.extended(
              key: const Key('ask'),
              icon: const Icon(Icons.add),
              label: Text(kinds.length == 1 ? askNames[kinds.single]! : 'Ask the college'),
              onPressed: () => kinds.length == 1 ? _open(context, kinds.single) : _choose(context, kinds),
            ),
      body: AsyncView<MyRequests>(
        value: value,
        onRetry: () => ref.invalidate(myRequestsProvider),
        data: (d) => RefreshIndicator(
          onRefresh: () => ref.refresh(myRequestsProvider.future),
          child: ListView(
            key: const Key('my_requests'),
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 96),
            children: [
              if (d.requests.isEmpty)
                const EmptyNote(
                  'You have not asked for anything yet.\n\nHere you ask the college for something, and read the answer.',
                ),
              for (final r in d.requests) _card(context, ref, r),
            ],
          ),
        ),
      ),
    );
  }

  void _open(BuildContext context, String kind) =>
      context.push(kind == 'leave' ? '/requests/new' : '/requests/new/$kind');

  Future<void> _choose(BuildContext context, List<String> kinds) async {
    const icons = {
      'leave': Icons.event_busy_outlined,
      'section_change': Icons.swap_horiz,
      'study_break': Icons.pause_circle_outline,
      'come_back': Icons.undo,
    };
    final kind = await showModalBottomSheet<String>(
      context: context,
      showDragHandle: true,
      builder: (context) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            for (final k in kinds)
              ListTile(
                key: Key('ask_$k'),
                leading: Icon(icons[k]),
                title: Text(askNames[k]!),
                onTap: () => Navigator.pop(context, k),
              ),
            const SizedBox(height: 12),
          ],
        ),
      ),
    );
    if (kind != null && context.mounted) _open(context, kind);
  }

  /// What comes after an approval that did not change everything at once.
  static String? _next(StudentRequest r) => switch (r.kind) {
    _ when r.status != 'approved' => null,
    'section_change' when r.takesEffect == 'now' => 'Your classes changed to ${r.toSection}.',
    'section_change' => 'Until the end of the session you stay in the classes of ${r.fromSection}.',
    'study_break' when !r.started => 'It starts on ${niceDate(r.firstDay)}. From then on you can only read here.',
    _ => null,
  };

  Widget _card(BuildContext context, WidgetRef ref, StudentRequest r) {
    final text = Theme.of(context).textTheme;
    return listCard(
      context,
      Padding(
        key: Key('request_${r.id}'),
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                Expanded(child: Text(r.kindText, style: text.titleMedium)),
                RequestTags(r),
              ],
            ),
            const SizedBox(height: 4),
            Text(r.about, style: const TextStyle(fontWeight: FontWeight.w600)),
            Text(
              '${r.kind == 'leave' ? '${r.classesText}\n' : ''}'
              '${r.byOffice ? 'The college asked for this' : 'Sent'}: ${niceDateTime(r.sentAt)}',
              style: text.bodySmall,
            ),
            const SizedBox(height: 8),
            Text(r.reason),
            if (r.file != null) FileList([r.file!]),
            if (r.advice != null) ...[
              const SizedBox(height: 12),
              NoteBox(['What you should do: ${r.advice}'], key: Key('advice_${r.id}')),
            ],
            if (r.answeredAt != null) ...[
              const SizedBox(height: 12),
              NoteBox([
                'Answer of the college: ${r.answer ?? (r.status == 'approved' ? 'it is approved.' : 'no text was written.')}',
              ], warning: r.status == 'refused'),
            ],
            if (_next(r) case final next?) ...[const SizedBox(height: 8), Text(next)],
            if ((r.waiting || r.withOffice) && !r.byOffice)
              Align(
                alignment: Alignment.centerRight,
                child: TextButton(
                  key: Key('take_back_${r.id}'),
                  onPressed: () => _takeBack(context, ref, r),
                  child: const Text('Take back'),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

/// Leave for one day, several days, or some classes of one day.
class AskLeaveScreen extends ConsumerStatefulWidget {
  const AskLeaveScreen({super.key});

  @override
  ConsumerState<AskLeaveScreen> createState() => _AskLeaveScreenState();
}

class _AskLeaveScreenState extends ConsumerState<AskLeaveScreen> {
  static const _kinds = {'pdf', 'jpg', 'jpeg', 'png', 'heic'};
  static const _maxMb = 10;
  final _reason = TextEditingController();
  bool _part = false; // only some classes of one day
  DateTime? _first; // null = today
  DateTime? _last;
  final _classes = <int>{};
  PickedFile? _file;
  bool _sending = false;

  @override
  void dispose() {
    _reason.dispose();
    super.dispose();
  }

  Future<void> _pickDay(MyRequests d, DateTime now, {required bool first}) async {
    final from = first ? d.earliest : (_first ?? d.today);
    final picked = await showDatePicker(
      context: context,
      firstDate: from,
      lastDate: d.today.add(const Duration(days: 365)),
      initialDate: now,
    );
    if (picked == null || !mounted) return;
    setState(() {
      if (first) {
        _first = picked;
        _classes.clear();
        if ((_last ?? d.today).isBefore(picked)) _last = picked;
      } else {
        _last = picked;
      }
    });
  }

  Future<void> _pickFile({required bool photo}) async {
    final access = ref.read(attachmentAccessProvider);
    final f = await attempt(
      context,
      () async => photo ? await access.pickPhoto() : (await access.pickFiles()).firstOrNull,
    );
    if (f == null || !mounted) return;
    if (!_kinds.contains(f.name.split('.').last.toLowerCase())) return showMessage(context, 'Add a photo or a PDF');
    if (f.bytes.length > _maxMb * 1024 * 1024) return showMessage(context, '${f.name} is bigger than $_maxMb MB');
    setState(() => _file = f);
  }

  Future<void> _send(DateTime first, DateTime last) async {
    if (_part && _classes.isEmpty) return showMessage(context, 'Choose at least one class');
    if (_reason.text.trim().isEmpty) return showMessage(context, 'Write the reason');
    setState(() => _sending = true);
    final done = await attempt(context, () async {
      await ref
          .read(requestRepositoryProvider)
          .askLeave(
            first: first,
            last: _part ? first : last,
            reason: _reason.text.trim(),
            classes: _part ? _classes : const [],
            file: _file,
          );
      return true;
    });
    if (!mounted) return;
    setState(() => _sending = false);
    if (done != true) return;
    ref.invalidate(myRequestsProvider);
    showMessage(context, 'Sent. You get a notification with the answer');
    context.pop();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Ask for leave')),
    body: AsyncView<MyRequests>(
      value: ref.watch(myRequestsProvider),
      onRetry: () => ref.invalidate(myRequestsProvider),
      data: _form,
    ),
  );

  Widget _form(MyRequests d) {
    final first = _first ?? d.today;
    final last = _last ?? (first.isAfter(d.today) ? first : d.today);
    final classes = ref.watch(_classesOnProvider(first));
    final list = classes.value ?? const <DayClass>[];
    final late =
        first.isBefore(d.today) ||
        first == d.today && list.any((c) => c.taken && (!_part || _classes.contains(c.offeringId)));
    final small = Theme.of(context).textTheme.bodySmall;
    Widget day(String key, String label, DateTime value, {required bool isFirst}) => ListTile(
      key: Key(key),
      contentPadding: EdgeInsets.zero,
      leading: const Icon(Icons.event),
      title: Text(label),
      subtitle: Text(niceDate(value), style: Theme.of(context).textTheme.bodyLarge),
      trailing: const Icon(Icons.edit_calendar),
      onTap: _sending ? null : () => _pickDay(d, value, first: isFirst),
    );
    return ListView(
      key: const Key('leave_form'),
      padding: const EdgeInsets.all(16),
      children: [
        const Text(
          'Approved leave shows on the attendance sheet. A day you miss still counts as absent in the attendance marks.',
        ),
        const SizedBox(height: 16),
        SegmentedButton<bool>(
          key: const Key('leave_part'),
          showSelectedIcon: false,
          expandedInsets: EdgeInsets.zero,
          segments: const [
            ButtonSegment(value: false, label: Text('Whole days')),
            ButtonSegment(value: true, label: Text('Some classes')),
          ],
          selected: {_part},
          onSelectionChanged: (v) => setState(() => _part = v.single),
        ),
        const SizedBox(height: 8),
        day('leave_first', _part ? 'Day' : 'First day', first, isFirst: true),
        if (!_part) day('leave_last', 'Last day', last, isFirst: false),
        if (_part) ...[
          const SizedBox(height: 8),
          Text('Which classes?', style: Theme.of(context).textTheme.titleMedium),
          switch (classes) {
            AsyncData() when list.isEmpty => const Padding(
              padding: EdgeInsets.symmetric(vertical: 8),
              child: Text('You have no classes on this day.'),
            ),
            AsyncData() => Column(
              children: [
                for (final c in list)
                  CheckboxListTile(
                    key: Key('leave_class_${c.offeringId}'),
                    contentPadding: EdgeInsets.zero,
                    title: Text('${c.subject}, section ${c.section}'),
                    value: _classes.contains(c.offeringId),
                    onChanged: (on) => setState(() => on! ? _classes.add(c.offeringId) : _classes.remove(c.offeringId)),
                  ),
              ],
            ),
            AsyncError(:final error) => Padding(
              padding: const EdgeInsets.symmetric(vertical: 8),
              child: Text(errorText(error)),
            ),
            _ => const Padding(
              padding: EdgeInsets.all(12),
              child: Center(child: CircularProgressIndicator()),
            ),
          },
        ],
        const SizedBox(height: 12),
        TextField(
          key: const Key('leave_reason'),
          controller: _reason,
          minLines: 3,
          maxLines: 6,
          maxLength: 1000,
          textCapitalization: TextCapitalization.sentences,
          decoration: const InputDecoration(
            labelText: 'Reason',
            counterText: '',
            helperText: 'Only the college office reads it. Your teachers see only “Approved leave”.',
            helperMaxLines: 2,
          ),
        ),
        const SizedBox(height: 12),
        if (_file case final f?)
          ListTile(
            key: const Key('leave_file'),
            contentPadding: EdgeInsets.zero,
            leading: const Icon(Icons.attach_file),
            title: Text(f.name, overflow: TextOverflow.ellipsis),
            trailing: IconButton(
              tooltip: 'Remove the file',
              icon: const Icon(Icons.close),
              onPressed: _sending ? null : () => setState(() => _file = null),
            ),
          )
        else ...[
          Wrap(
            spacing: 12,
            children: [
              OutlinedButton.icon(
                key: const Key('leave_photo'),
                icon: const Icon(Icons.image_outlined),
                label: const Text('Add a photo'),
                onPressed: _sending ? null : () => _pickFile(photo: true),
              ),
              OutlinedButton.icon(
                key: const Key('leave_pdf'),
                icon: const Icon(Icons.attach_file),
                label: const Text('Add a PDF'),
                onPressed: _sending ? null : () => _pickFile(photo: false),
              ),
            ],
          ),
          Text('If you have one, for example a doctor’s note.', style: small),
        ],
        if (late) ...[
          const SizedBox(height: 16),
          const NoteBox([
            'The class has already started, so your request is marked “Sent late”. The college decides.',
          ], key: Key('leave_late')),
        ],
        const SizedBox(height: 20),
        FilledButton(
          key: const Key('leave_send'),
          onPressed: _sending ? null : () => _send(first, last),
          child: _sending
              ? const SizedBox.square(dimension: 18, child: CircularProgressIndicator(strokeWidth: 2))
              : const Text('Send'),
        ),
      ],
    );
  }
}
