/// Dropped out, passed out and bringing a student back (Stage 12a). Only for the admin;
/// the server checks everything again.
library;

import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/admin_models.dart';
import '../../data/attendance_models.dart' show niceDate;
import 'admin_common.dart';

/// Opens the page; true = saved.
Future<bool> openStatusPage(BuildContext context, Widget page) async =>
    await Navigator.of(context).push<bool>(MaterialPageRoute(builder: (_) => page)) ?? false;

/// "Mark as dropped out" and "Mark as passed out": the classes the student leaves, a date and a reason.
class LeaveScreen extends ConsumerStatefulWidget {
  const LeaveScreen({super.key, required this.student, required this.dropped});
  final Person student;
  final bool dropped;

  @override
  ConsumerState<LeaveScreen> createState() => _LeaveScreenState();
}

class _LeaveScreenState extends ConsumerState<LeaveScreen> {
  final _reason = TextEditingController();
  DateTime _day = DateUtils.dateOnly(DateTime.now());
  AsyncValue<List<String>> _classes = const AsyncLoading();
  bool _busy = false;
  String? _missing;

  String get _status => widget.dropped ? 'dropped_out' : 'passed_out';

  @override
  void initState() {
    super.initState();
    _check();
  }

  @override
  void dispose() {
    _reason.dispose();
    super.dispose();
  }

  Future<List<String>> _send({bool preview = false}) => ref
      .read(adminRepositoryProvider)
      .markStudent(widget.student.id, _status, ymd(_day), _reason.text.trim(), preview: preview);

  Future<void> _check() async {
    final now = await AsyncValue.guard(() => _send(preview: true));
    if (mounted) setState(() => _classes = now);
  }

  Future<void> _pick() async {
    final today = DateUtils.dateOnly(DateTime.now());
    final day = await showDatePicker(context: context, initialDate: _day, firstDate: DateTime(2000), lastDate: today);
    if (day != null) setState(() => _day = day);
  }

  Future<void> _save() async {
    if (widget.dropped && _reason.text.trim().isEmpty) return setState(() => _missing = 'Write a reason');
    setState(() => _busy = true);
    final done = await attempt(context, _send);
    if (!mounted) return;
    setState(() => _busy = false);
    if (done == null) return;
    showMessage(context, '${widget.student.fullName} is marked as ${widget.dropped ? 'dropped out' : 'passed out'}');
    Navigator.pop(context, true);
  }

  @override
  Widget build(BuildContext context) {
    final name = widget.student.fullName;
    final word = widget.dropped ? 'dropped out' : 'passed out';
    return Scaffold(
      appBar: AppBar(title: Text('Mark as $word')),
      body: AsyncView<List<String>>(
        value: _classes,
        onRetry: () {
          setState(() => _classes = const AsyncLoading());
          _check();
        },
        data: (classes) => _StatusForm(
          name: name,
          about: widget.dropped
              ? 'The login closes at once. Attendance, marks and work stay in the record. '
                    'Is it only a stop for some time? Then ask for a study break instead.'
              : 'The login stays, but it can only read: old classes, marks, messages and the academic history.',
          children: [
            if (classes.isNotEmpty)
              _Warning(
                widget.dropped
                    ? '$name leaves these classes, without a grade:'
                    : '$name is still in classes that are not finished. They leave them without a grade:',
                classes,
              ),
            ListTile(
              key: const Key('status_date'),
              contentPadding: EdgeInsets.zero,
              leading: const Icon(Icons.event_outlined),
              title: Text(widget.dropped ? 'Last day' : 'Date of passing out'),
              subtitle: Text(niceDate(_day)),
              trailing: const Icon(Icons.edit_outlined),
              onTap: _pick,
            ),
            const SizedBox(height: 8),
            _ReasonBox(_reason, label: widget.dropped ? 'Reason' : 'Note (if you want)', error: _missing),
            const SizedBox(height: 20),
            FilledButton(key: const Key('save_status'), onPressed: _busy ? null : _save, child: Text('Mark as $word')),
          ],
        ),
      ),
    );
  }
}

/// The student studies again with the same ID and record. After a study break or passing out the admin chooses the section
/// here; who dropped out goes to the page New students first, like a new student (3.5).
class BringBackScreen extends ConsumerStatefulWidget {
  const BringBackScreen({super.key, required this.student});
  final Person student;

  @override
  ConsumerState<BringBackScreen> createState() => _BringBackScreenState();
}

class _BringBackScreenState extends ConsumerState<BringBackScreen> {
  final _reason = TextEditingController();
  late int? _section = widget.student.section?.id;
  bool _busy = false;
  String? _missing;
  bool get _dropped => widget.student.status == 'dropped_out';

  @override
  void dispose() {
    _reason.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    final section = _dropped ? null : _section;
    if (section == null && !_dropped) return showMessage(context, 'Choose a section');
    if (_reason.text.trim().isEmpty) return setState(() => _missing = 'Write a reason');
    setState(() => _busy = true);
    final done = await attempt(context, () async {
      await ref.read(adminRepositoryProvider).bringBack(widget.student.id, section, _reason.text.trim());
      return true;
    });
    if (!mounted) return;
    setState(() => _busy = false);
    if (done == null) return;
    final name = widget.student.fullName;
    ref.invalidate(newStudentsProvider);
    showMessage(
      context,
      _dropped
          ? '$name waits on the page New students now'
          : '$name studies again. Now add them to the classes of the session',
    );
    Navigator.pop(context, true);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Bring back')),
    body: _StatusForm(
      name: widget.student.fullName,
      about:
          '${_dropped ? 'The student goes to the page New students. You choose a section there, then Enrollment opens the login. The ID and the whole record stay the same.' : 'The student studies again with the same ID and the same record, and the login opens.'} '
          'Was it only a mistake? Then revert it on the page Change history: that also puts the classes back.',
      children: [
        if (!_dropped) ...[
          SectionDropdown(
            programId: widget.student.program?.id,
            value: _section,
            noneLabel: 'Choose a section',
            onChanged: (v) => setState(() => _section = v),
          ),
          const SizedBox(height: 16),
        ],
        _ReasonBox(_reason, label: 'Reason', error: _missing),
        const SizedBox(height: 20),
        FilledButton(key: const Key('save_status'), onPressed: _busy ? null : _save, child: const Text('Bring back')),
      ],
    ),
  );
}

class _StatusForm extends StatelessWidget {
  const _StatusForm({required this.name, required this.about, required this.children});
  final String name;
  final String about;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) => ListView(
    padding: const EdgeInsets.all(20),
    children: [
      Text(name, style: Theme.of(context).textTheme.titleLarge?.copyWith(fontWeight: FontWeight.w700)),
      const SizedBox(height: 8),
      Text(about),
      const SizedBox(height: 16),
      ...children,
    ],
  );
}

class _ReasonBox extends StatelessWidget {
  const _ReasonBox(this.text, {required this.label, this.error});
  final TextEditingController text;
  final String label;
  final String? error;

  @override
  Widget build(BuildContext context) => TextField(
    key: const Key('status_reason'),
    controller: text,
    minLines: 2,
    maxLines: 5,
    inputFormatters: [LengthLimitingTextInputFormatter(500)],
    textCapitalization: TextCapitalization.sentences,
    decoration: InputDecoration(
      labelText: label,
      helperText: 'Only the office sees this, not the student and not the teachers.',
      helperMaxLines: 2,
      errorText: error,
    ),
  );
}

class _Warning extends StatelessWidget {
  const _Warning(this.text, this.classes);
  final String text;
  final List<String> classes;

  @override
  Widget build(BuildContext context) => Container(
    key: const Key('status_classes'),
    margin: const EdgeInsets.only(bottom: 12),
    padding: const EdgeInsets.all(14),
    decoration: BoxDecoration(color: Colors.orange.withValues(alpha: 0.14), borderRadius: BorderRadius.circular(12)),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Text(text, style: const TextStyle(fontWeight: FontWeight.w600)),
        for (final c in classes) Padding(padding: const EdgeInsets.only(top: 6), child: Text('• $c')),
      ],
    ),
  );
}
