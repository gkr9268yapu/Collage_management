import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/grade_models.dart';
import '../admin/admin_common.dart';
import 'grade_providers.dart';

final _number = [FilteringTextInputFormatter.allow(RegExp(r'[0-9.]'))];

/// Admin: the parts of one subject's total. Attendance (68) is always first and fixed.
class SubjectPartsScreen extends ConsumerStatefulWidget {
  const SubjectPartsScreen({super.key, required this.subjectId, this.subjectName});
  final int subjectId;
  final String? subjectName;

  @override
  ConsumerState<SubjectPartsScreen> createState() => _SubjectPartsScreenState();
}

class _EditPart {
  _EditPart({this.id, String name = '', this.type = 'other', double? max})
    : name = TextEditingController(text: name),
      max = TextEditingController(text: max == null ? '' : num2(max));
  final int? id;
  final TextEditingController name;
  final TextEditingController max;
  String type;
  void dispose() {
    name.dispose();
    max.dispose();
  }
}

class _SubjectPartsScreenState extends ConsumerState<SubjectPartsScreen> {
  List<_EditPart>? _parts;
  double _attendanceMax = 68;
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final data = await attempt(context, () => ref.read(gradeRepositoryProvider).subjectParts(widget.subjectId));
    if (!mounted || data == null) return;
    setState(() {
      _attendanceMax = data.parts.first.maxMarks;
      _parts = [
        for (final p in data.parts.where((p) => !p.isAttendance))
          _EditPart(id: p.id, name: p.name, type: p.type, max: p.maxMarks),
      ];
    });
  }

  @override
  void dispose() {
    for (final p in _parts ?? const <_EditPart>[]) {
      p.dispose();
    }
    super.dispose();
  }

  double get _total =>
      _attendanceMax + (_parts ?? const <_EditPart>[]).fold(0.0, (s, p) => s + (double.tryParse(p.max.text) ?? 0));

  Future<void> _save() async {
    final parts = <Part>[];
    for (final p in _parts!) {
      final max = double.tryParse(p.max.text.trim());
      if (p.name.text.trim().isEmpty || max == null || max <= 0) {
        showMessage(context, 'Each part needs a name and max marks');
        return;
      }
      parts.add(Part(id: p.id, name: p.name.text.trim(), type: p.type, maxMarks: max, typed: false));
    }
    setState(() => _saving = true);
    final saved = await attempt(context, () => ref.read(gradeRepositoryProvider).saveParts(widget.subjectId, parts));
    if (!mounted) return;
    setState(() => _saving = false);
    if (saved == null) return;
    ref.invalidate(subjectPartsProvider(widget.subjectId));
    ref.invalidate(gradebookProvider);
    showMessage(context, 'Saved: total out of ${num2(saved.totalMax)}');
    context.pop();
  }

  @override
  Widget build(BuildContext context) {
    final parts = _parts;
    return Scaffold(
      appBar: AppBar(title: Text(widget.subjectName == null ? 'Mark parts' : 'Mark parts · ${widget.subjectName}')),
      body: parts == null
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                const Text(
                  'Total = attendance + DQ and assignment marks + these parts, in every class. '
                  'A DQ or assignment part gives those marks a fixed size.',
                ),
                const SizedBox(height: 12),
                ListTile(
                  key: const Key('part_attendance'),
                  contentPadding: EdgeInsets.zero,
                  leading: const Icon(Icons.how_to_reg),
                  title: const Text('Attendance'),
                  subtitle: const Text('Always counted (100% attendance = full marks)'),
                  trailing: Text(num2(_attendanceMax), style: const TextStyle(fontWeight: FontWeight.w700)),
                ),
                for (var i = 0; i < parts.length; i++)
                  listCard(
                    context,
                    Padding(
                      key: ObjectKey(parts[i]),
                      padding: const EdgeInsets.all(12),
                      child: Column(
                        children: [
                          Row(
                            children: [
                              Expanded(
                                child: TextField(
                                  key: Key('part_name_$i'),
                                  controller: parts[i].name,
                                  decoration: const InputDecoration(labelText: 'Name'),
                                ),
                              ),
                              const SizedBox(width: 12),
                              SizedBox(
                                width: 90,
                                child: TextField(
                                  key: Key('part_max_$i'),
                                  controller: parts[i].max,
                                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                                  inputFormatters: _number,
                                  decoration: const InputDecoration(labelText: 'Max'),
                                  onChanged: (_) => setState(() {}),
                                ),
                              ),
                              IconButton(
                                key: Key('part_remove_$i'),
                                tooltip: 'Remove',
                                icon: const Icon(Icons.delete_outline),
                                onPressed: () {
                                  final removed = parts[i];
                                  setState(() => parts.removeAt(i));
                                  WidgetsBinding.instance.addPostFrameCallback((_) => removed.dispose());
                                },
                              ),
                            ],
                          ),
                          DropdownButtonFormField<String>(
                            key: Key('part_type_$i'),
                            isExpanded: true,
                            initialValue: parts[i].type,
                            decoration: const InputDecoration(labelText: 'Marks come from'),
                            items: [
                              for (final e in Part.typeLabels.entries)
                                DropdownMenuItem(value: e.key, child: Text(e.value)),
                            ],
                            onChanged: (v) => setState(() => parts[i].type = v ?? parts[i].type),
                          ),
                        ],
                      ),
                    ),
                  ),
                Align(
                  alignment: Alignment.centerLeft,
                  child: TextButton.icon(
                    key: const Key('part_add'),
                    icon: const Icon(Icons.add),
                    label: const Text('Add part'),
                    onPressed: () => setState(
                      () => parts.add(
                        _EditPart(
                          name: parts.isEmpty ? 'DQ' : (parts.length == 1 ? 'Assignments' : 'Class activity'),
                          type: parts.isEmpty ? 'discussion' : (parts.length == 1 ? 'assignment' : 'other'),
                        ),
                      ),
                    ),
                  ),
                ),
                const Divider(height: 24),
                Text(
                  'Total out of ${num2(_total)}',
                  key: const Key('parts_total'),
                  style: Theme.of(context).textTheme.titleMedium,
                ),
                const SizedBox(height: 16),
                FilledButton(
                  key: const Key('parts_save'),
                  onPressed: _saving ? null : _save,
                  child: const Text('Save'),
                ),
              ],
            ),
    );
  }
}

/// Admin: the letter grade table (from this percent up: letter, grade point).
class GradeScaleScreen extends ConsumerStatefulWidget {
  const GradeScaleScreen({super.key});
  @override
  ConsumerState<GradeScaleScreen> createState() => _GradeScaleScreenState();
}

class _ScaleEdit {
  _ScaleEdit(ScaleRow? r)
    : letter = TextEditingController(text: r?.letter ?? ''),
      min = TextEditingController(text: r == null ? '' : num2(r.minPercent)),
      points = TextEditingController(text: r?.points.toStringAsFixed(2) ?? ''),
      about = TextEditingController(text: r?.description ?? '');
  final TextEditingController letter, min, points, about;
  void dispose() {
    for (final c in [letter, min, points, about]) {
      c.dispose();
    }
  }
}

class _GradeScaleScreenState extends ConsumerState<GradeScaleScreen> {
  List<_ScaleEdit>? _rows;
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final rows = await attempt(context, () => ref.read(gradeRepositoryProvider).scale());
    if (!mounted || rows == null) return;
    setState(() => _rows = [for (final r in rows) _ScaleEdit(r)]);
  }

  @override
  void dispose() {
    for (final r in _rows ?? const <_ScaleEdit>[]) {
      r.dispose();
    }
    super.dispose();
  }

  Future<void> _save() async {
    final rows = <ScaleRow>[];
    for (final r in _rows!) {
      final min = double.tryParse(r.min.text.trim());
      final points = double.tryParse(r.points.text.trim());
      if (r.letter.text.trim().isEmpty || min == null || points == null) {
        showMessage(context, 'Each row needs a letter, a percent and grade points');
        return;
      }
      rows.add(
        ScaleRow(letter: r.letter.text.trim(), minPercent: min, points: points, description: r.about.text.trim()),
      );
    }
    setState(() => _saving = true);
    final saved = await attempt(context, () => ref.read(gradeRepositoryProvider).saveScale(rows));
    if (!mounted) return;
    setState(() => _saving = false);
    if (saved == null) return;
    ref.invalidate(gradeScaleProvider);
    ref.invalidate(gradebookProvider);
    showMessage(context, 'Letter grades saved');
    context.pop();
  }

  @override
  Widget build(BuildContext context) {
    final rows = _rows;
    return Scaffold(
      appBar: AppBar(title: const Text('Letter grades')),
      body: rows == null
          ? const Center(child: CircularProgressIndicator())
          : ListView(
              padding: const EdgeInsets.all(16),
              children: [
                const Text('A letter is given from its percent up to the next letter. One letter must start at 0%.'),
                const SizedBox(height: 12),
                for (var i = 0; i < rows.length; i++)
                  listCard(
                    context,
                    Padding(
                      key: ObjectKey(rows[i]),
                      padding: const EdgeInsets.all(12),
                      child: Column(
                        children: [
                          Row(
                            children: [
                              SizedBox(
                                width: 64,
                                child: TextField(
                                  key: Key('scale_letter_$i'),
                                  controller: rows[i].letter,
                                  decoration: const InputDecoration(labelText: 'Letter'),
                                ),
                              ),
                              const SizedBox(width: 8),
                              Expanded(
                                child: TextField(
                                  key: Key('scale_min_$i'),
                                  controller: rows[i].min,
                                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                                  inputFormatters: _number,
                                  decoration: const InputDecoration(labelText: 'From %'),
                                ),
                              ),
                              const SizedBox(width: 8),
                              Expanded(
                                child: TextField(
                                  key: Key('scale_points_$i'),
                                  controller: rows[i].points,
                                  keyboardType: const TextInputType.numberWithOptions(decimal: true),
                                  inputFormatters: _number,
                                  decoration: const InputDecoration(labelText: 'Points'),
                                ),
                              ),
                              IconButton(
                                tooltip: 'Remove',
                                icon: const Icon(Icons.delete_outline),
                                onPressed: () {
                                  final removed = rows[i];
                                  setState(() => rows.removeAt(i));
                                  WidgetsBinding.instance.addPostFrameCallback((_) => removed.dispose());
                                },
                              ),
                            ],
                          ),
                          TextField(
                            key: Key('scale_about_$i'),
                            controller: rows[i].about,
                            decoration: const InputDecoration(labelText: 'Meaning (optional)'),
                          ),
                        ],
                      ),
                    ),
                  ),
                Align(
                  alignment: Alignment.centerLeft,
                  child: TextButton.icon(
                    key: const Key('scale_add'),
                    icon: const Icon(Icons.add),
                    label: const Text('Add letter'),
                    onPressed: () => setState(() => rows.add(_ScaleEdit(null))),
                  ),
                ),
                const SizedBox(height: 16),
                FilledButton(
                  key: const Key('scale_save'),
                  onPressed: _saving ? null : _save,
                  child: const Text('Save'),
                ),
              ],
            ),
    );
  }
}
