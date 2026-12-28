/// The student asks for another section, a study break, or to come back from it (Stage 12b). The server checks the rules.
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/attendance_models.dart' show niceDate;
import '../../data/request_models.dart';
import '../admin/admin_common.dart';
import 'my_requests_screens.dart' show myRequestsProvider, requestRepositoryProvider;

class AskOtherScreen extends ConsumerStatefulWidget {
  const AskOtherScreen({super.key, required this.kind});
  final String kind; // section_change / study_break / come_back

  @override
  ConsumerState<AskOtherScreen> createState() => _AskOtherScreenState();
}

class _AskOtherScreenState extends ConsumerState<AskOtherScreen> {
  final _reason = TextEditingController();
  int? _section; // null = the college chooses
  DateTime? _first; // null = today
  DateTime? _back;
  bool _sending = false;

  @override
  void dispose() {
    _reason.dispose();
    super.dispose();
  }

  Future<void> _pick(MyRequests d, {required bool first}) async {
    final from = first || widget.kind == 'come_back' ? d.today : (_first ?? d.today).add(const Duration(days: 1));
    final now = (first ? _first : _back) ?? from;
    final day = await showDatePicker(
      context: context,
      firstDate: from,
      lastDate: d.today.add(Duration(days: first || widget.kind == 'come_back' ? 365 : 3650)),
      initialDate: now.isBefore(from) ? from : now,
    );
    if (day == null) return;
    setState(() {
      if (!first) {
        _back = day;
      } else {
        _first = day;
        if (_back != null && !_back!.isAfter(day)) _back = null;
      }
    });
  }

  Future<void> _send(MyRequests d) async {
    final back = _back ?? (widget.kind == 'come_back' ? d.today : null);
    if (widget.kind == 'study_break' && back == null) {
      return showMessage(context, 'Choose the day you want to come back');
    }
    final reason = _reason.text.trim();
    if (reason.isEmpty) return showMessage(context, 'Write the reason');
    setState(() => _sending = true);
    final done = await attempt(context, () async {
      final repo = ref.read(requestRepositoryProvider);
      await switch (widget.kind) {
        'section_change' => repo.askSection(_section, reason),
        'study_break' => repo.askBreak(_first ?? d.today, back!, reason),
        _ => repo.askBack(back!, reason),
      };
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
    appBar: AppBar(title: Text(askNames[widget.kind] ?? 'Ask the college')),
    body: AsyncView<MyRequests>(
      value: ref.watch(myRequestsProvider),
      onRetry: () => ref.invalidate(myRequestsProvider),
      data: _form,
    ),
  );

  Widget _form(MyRequests d) {
    Widget day(String key, String label, DateTime? value, {required bool first}) => ListTile(
      key: Key(key),
      contentPadding: EdgeInsets.zero,
      leading: const Icon(Icons.event),
      title: Text(label),
      subtitle: Text(value == null ? 'Choose a day' : niceDate(value), style: Theme.of(context).textTheme.bodyLarge),
      trailing: const Icon(Icons.edit_calendar),
      onTap: _sending ? null : () => _pick(d, first: first),
    );
    return ListView(
      key: const Key('ask_form'),
      padding: const EdgeInsets.all(16),
      children: [
        Text(switch (widget.kind) {
          'section_change' =>
            'First the college office checks it, then the founder or management answers. Normally it starts with the '
                'next session, and you finish this session in your section.',
          'study_break' =>
            'First the college office checks it and tells you what to do, then the founder or management answers. '
                'During the break you can only read here. Classes you are in now end without a grade.',
          _ => 'The college office answers. You keep your ID and your record, and the office chooses your section.',
        }),
        const SizedBox(height: 16),
        if (widget.kind == 'section_change')
          DropdownButtonFormField<int?>(
            key: const Key('ask_section'),
            initialValue: _section,
            isExpanded: true,
            decoration: const InputDecoration(labelText: 'New section'),
            items: [
              const DropdownMenuItem<int?>(value: null, child: Text('The college chooses')),
              for (final s in d.sections) DropdownMenuItem<int?>(value: s.id, child: Text('Section ${s.name}')),
            ],
            onChanged: _sending ? null : (v) => setState(() => _section = v),
          ),
        if (widget.kind == 'study_break') day('ask_first', 'First day', _first ?? d.today, first: true),
        if (widget.kind != 'section_change')
          day(
            'ask_back',
            'Day you want to come back',
            _back ?? (widget.kind == 'come_back' ? d.today : null),
            first: false,
          ),
        if (widget.kind == 'study_break' && d.maxBreakDays != null)
          Text('At most ${d.maxBreakDays} days', style: Theme.of(context).textTheme.bodySmall),
        const SizedBox(height: 12),
        TextField(
          key: const Key('ask_reason'),
          controller: _reason,
          minLines: 3,
          maxLines: 6,
          maxLength: 1000,
          textCapitalization: TextCapitalization.sentences,
          decoration: const InputDecoration(
            labelText: 'Reason',
            counterText: '',
            helperText: 'Your teachers don’t see it.',
          ),
        ),
        const SizedBox(height: 20),
        FilledButton(
          key: const Key('ask_send'),
          onPressed: _sending ? null : () => _send(d),
          child: _sending
              ? const SizedBox.square(dimension: 18, child: CircularProgressIndicator(strokeWidth: 2))
              : const Text('Send'),
        ),
      ],
    );
  }
}
