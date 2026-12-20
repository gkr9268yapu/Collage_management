import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/assignment_models.dart';
import '../admin/admin_common.dart';
import '../attendance/attendance_providers.dart';
import 'assignment_providers.dart';

/// Teachers / admin: create (assignmentId null) or change an assignment or DQ.
class AssignmentFormScreen extends ConsumerStatefulWidget {
  const AssignmentFormScreen({super.key, required this.offeringId, this.assignmentId, this.week});
  final int offeringId;
  final int? assignmentId;
  final int? week;

  @override
  ConsumerState<AssignmentFormScreen> createState() => _AssignmentFormScreenState();
}

class _AssignmentFormScreenState extends ConsumerState<AssignmentFormScreen> {
  final _form = GlobalKey<FormState>();
  final _title = TextEditingController();
  final _description = TextEditingController();
  final _max = TextEditingController(text: '10');
  final List<TextEditingController> _questions = [];
  Kind _kind = Kind.assignment;
  int _week = 1;
  DateTime? _due;
  DateTime? _end; // null = due + late days (server)
  bool _endChanged = false;
  bool _published = false;
  bool _loading = false;
  bool _saving = false;

  bool get _editing => widget.assignmentId != null;

  @override
  void initState() {
    super.initState();
    _week = widget.week ?? 1;
    if (_editing) _load();
  }

  Future<void> _load() async {
    setState(() => _loading = true);
    final a = await attempt(context, () => ref.read(assignmentRepositoryProvider).get(widget.assignmentId!));
    if (!mounted) return;
    if (a != null) {
      _title.text = a.title;
      _description.text = a.description ?? '';
      _max.text = marksText(a.maxMarks);
      _kind = a.kind;
      _week = a.weekNo;
      _due = a.dueAt?.toLocal();
      _end = a.endAt?.toLocal();
      _endChanged = true; // keep the saved end date unless the teacher changes it
      _published = a.published;
      _questions.addAll(a.questions.map((q) => TextEditingController(text: q)));
    }
    setState(() => _loading = false);
  }

  @override
  void dispose() {
    for (final c in [_title, _description, _max, ..._questions]) {
      c.dispose();
    }
    super.dispose();
  }

  Future<DateTime?> _pickDateTime(DateTime? current) async {
    final now = DateTime.now();
    final start = current ?? DateTime(now.year, now.month, now.day, 23, 59);
    final date = await showDatePicker(
      context: context,
      initialDate: start,
      firstDate: DateTime(now.year - 1),
      lastDate: DateTime(now.year + 2),
    );
    if (date == null || !mounted) return null;
    final time = await showTimePicker(context: context, initialTime: TimeOfDay.fromDateTime(start));
    if (time == null) return null;
    return DateTime(date.year, date.month, date.day, time.hour, time.minute);
  }

  Future<void> _save({required bool publish}) async {
    if (!_form.currentState!.validate()) return;
    if (_due == null) {
      showMessage(context, 'Choose the due date');
      return;
    }
    final draft = AssignmentDraft(
      kind: _kind,
      weekNo: _week,
      title: _title.text.trim(),
      description: _description.text,
      maxMarks: double.parse(_max.text.trim()),
      dueAt: _due,
      endAt: _endChanged ? _end : null,
      questions: [
        for (final q in _questions)
          if (q.text.trim().isNotEmpty) q.text.trim(),
      ],
      publish: publish,
    );
    setState(() => _saving = true);
    final repo = ref.read(assignmentRepositoryProvider);
    final saved = await attempt(
      context,
      () => _editing ? repo.update(widget.assignmentId!, draft) : repo.create(widget.offeringId, draft),
    );
    if (!mounted) return;
    setState(() => _saving = false);
    if (saved == null) return;
    refreshAssignment(ref, saved);
    showMessage(context, publish ? 'Published: students can see it' : 'Saved as draft');
    if (_editing) {
      context.pop();
    } else {
      context.pushReplacement('/assignments/${saved.id}');
    }
  }

  @override
  Widget build(BuildContext context) {
    final weeks = ref.watch(classInfoProvider(widget.offeringId)).value?.weeks ?? 8;
    final rules = ref.watch(assignmentRulesProvider).value ?? const AssignmentRules();
    final endShown = _endChanged ? _end : _due?.add(Duration(days: rules.lateDays));
    return Scaffold(
      appBar: AppBar(title: Text(_editing ? 'Edit' : 'New ${_kind.label}')),
      body: _loading
          ? const Center(child: CircularProgressIndicator())
          : Form(
              key: _form,
              child: ListView(
                padding: const EdgeInsets.all(16),
                children: [
                  SegmentedButton<Kind>(
                    key: const Key('as_kind'),
                    segments: const [
                      ButtonSegment(
                        value: Kind.assignment,
                        label: Text('Assignment'),
                        icon: Icon(Icons.assignment_outlined),
                      ),
                      ButtonSegment(value: Kind.discussion, label: Text('DQ'), icon: Icon(Icons.forum_outlined)),
                    ],
                    selected: {_kind},
                    onSelectionChanged: (s) => setState(() => _kind = s.first),
                  ),
                  const SizedBox(height: 16),
                  DropdownButtonFormField<int>(
                    key: const Key('as_week'),
                    initialValue: _week.clamp(1, weeks < _week ? _week : weeks),
                    decoration: const InputDecoration(labelText: 'Week'),
                    items: [
                      for (var w = 1; w <= (weeks < _week ? _week : weeks); w++)
                        DropdownMenuItem(value: w, child: Text('Week $w')),
                    ],
                    onChanged: (v) => setState(() => _week = v ?? _week),
                  ),
                  const SizedBox(height: 12),
                  TextFormField(
                    key: const Key('as_title'),
                    controller: _title,
                    maxLength: 200,
                    decoration: const InputDecoration(labelText: 'Title'),
                    validator: (v) => (v ?? '').trim().isEmpty ? 'Write a title' : null,
                  ),
                  TextFormField(
                    key: const Key('as_description_field'),
                    controller: _description,
                    minLines: 3,
                    maxLines: 8,
                    decoration: InputDecoration(
                      labelText: _kind == Kind.discussion ? 'Discussion question / instructions' : 'Instructions',
                      alignLabelWithHint: true,
                    ),
                  ),
                  const SizedBox(height: 12),
                  TextFormField(
                    key: const Key('as_max'),
                    controller: _max,
                    keyboardType: const TextInputType.numberWithOptions(decimal: true),
                    inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'[0-9.]'))],
                    decoration: const InputDecoration(labelText: 'Full marks'),
                    validator: (v) {
                      final n = double.tryParse((v ?? '').trim());
                      return n == null || n <= 0 || n > 1000 ? 'A number from 1 to 1000' : null;
                    },
                  ),
                  const SizedBox(height: 12),
                  ListTile(
                    key: const Key('as_due'),
                    contentPadding: EdgeInsets.zero,
                    leading: const Icon(Icons.event),
                    title: const Text('Due date'),
                    subtitle: Text(_due == null ? 'Choose…' : niceDateTime(_due!)),
                    onTap: () async {
                      final picked = await _pickDateTime(_due);
                      if (picked != null) setState(() => _due = picked);
                    },
                  ),
                  ListTile(
                    key: const Key('as_end'),
                    contentPadding: EdgeInsets.zero,
                    leading: const Icon(Icons.event_busy),
                    title: const Text('Closing date (no submissions after it)'),
                    subtitle: Text(
                      endShown == null
                          ? 'Due date + ${rules.lateDays} days'
                          : '${niceDateTime(endShown)}${_endChanged ? '' : '  (due + ${rules.lateDays} days)'}',
                    ),
                    trailing: _endChanged
                        ? IconButton(
                            key: const Key('as_end_reset'),
                            tooltip: 'Use due date + ${rules.lateDays} days',
                            icon: const Icon(Icons.restart_alt),
                            onPressed: () => setState(() {
                              _endChanged = false;
                              _end = null;
                            }),
                          )
                        : null,
                    onTap: () async {
                      final picked = await _pickDateTime(endShown ?? _due);
                      if (picked != null) {
                        setState(() {
                          _end = picked;
                          _endChanged = true;
                        });
                      }
                    },
                  ),
                  Text(
                    'Late answers lose ${marksText(rules.penaltyPercent)}% of the marks given for each day after '
                    'the due date. You can remove it for a genuine reason when marking.',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                  const SizedBox(height: 16),
                  Row(
                    children: [
                      Expanded(child: Text('Questions', style: Theme.of(context).textTheme.titleMedium)),
                      TextButton.icon(
                        key: const Key('as_add_question'),
                        icon: const Icon(Icons.add),
                        label: const Text('Add question'),
                        onPressed: () => setState(() => _questions.add(TextEditingController())),
                      ),
                    ],
                  ),
                  for (var i = 0; i < _questions.length; i++)
                    Padding(
                      key: ObjectKey(_questions[i]),
                      padding: const EdgeInsets.only(bottom: 8),
                      child: TextFormField(
                        key: Key('as_q_$i'),
                        controller: _questions[i],
                        minLines: 1,
                        maxLines: 4,
                        decoration: InputDecoration(
                          labelText: 'Question ${i + 1}',
                          suffixIcon: IconButton(
                            tooltip: 'Remove',
                            icon: const Icon(Icons.close),
                            onPressed: () {
                              final removed = _questions[i];
                              setState(() => _questions.removeAt(i));
                              WidgetsBinding.instance.addPostFrameCallback((_) => removed.dispose());
                            },
                          ),
                        ),
                      ),
                    ),
                  const SizedBox(height: 24),
                  if (!_published)
                    OutlinedButton(
                      key: const Key('as_save_draft'),
                      onPressed: _saving ? null : () => _save(publish: false),
                      child: const Text('Save as draft'),
                    ),
                  const SizedBox(height: 8),
                  FilledButton(
                    key: const Key('as_publish'),
                    onPressed: _saving ? null : () => _save(publish: true),
                    child: Text(_published ? 'Save changes' : 'Publish to students'),
                  ),
                ],
              ),
            ),
    );
  }
}
