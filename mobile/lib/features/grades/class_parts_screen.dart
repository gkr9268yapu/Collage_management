import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/grade_models.dart';
import '../admin/admin_common.dart';
import 'grade_providers.dart';

/// Teacher / admin: the extra parts of ONE class (e.g. Class participation 10), any time.
class ClassPartsScreen extends ConsumerStatefulWidget {
  const ClassPartsScreen({super.key, required this.offeringId});
  final int offeringId;

  @override
  ConsumerState<ClassPartsScreen> createState() => _ClassPartsScreenState();
}

class _Edit {
  _Edit({this.id, String name = '', double? max})
    : name = TextEditingController(text: name),
      max = TextEditingController(text: max == null ? '' : num2(max));
  final int? id;
  final TextEditingController name;
  final TextEditingController max;
  void dispose() {
    name.dispose();
    max.dispose();
  }
}

class _ClassPartsScreenState extends ConsumerState<ClassPartsScreen> {
  Gradebook? _book; // also says which parts have marks already
  final List<_Edit> _parts = [];
  bool _saving = false;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final book = await attempt(context, () => ref.read(gradeRepositoryProvider).gradebook(widget.offeringId));
    if (!mounted || book == null) return;
    setState(() {
      _book = book;
      _parts.addAll([
        for (final p in book.parts.where((p) => p.classOnly)) _Edit(id: p.id, name: p.name, max: p.maxMarks),
      ]);
      if (_parts.isEmpty) _parts.add(_Edit());
    });
  }

  @override
  void dispose() {
    for (final p in _parts) {
      p.dispose();
    }
    super.dispose();
  }

  Future<void> _save() async {
    final parts = <Part>[];
    for (final p in _parts) {
      final max = double.tryParse(p.max.text.trim());
      if (p.name.text.trim().isEmpty || max == null || max <= 0) {
        showMessage(context, 'Each part needs a name and full marks');
        return;
      }
      parts.add(Part(id: p.id, name: p.name.text.trim(), type: 'other', maxMarks: max, typed: true, classOnly: true));
    }
    final book = _book!;
    final lost = [
      for (var i = 0; i < book.parts.length; i++)
        if (book.parts[i].classOnly &&
            !parts.any((p) => p.id == book.parts[i].id) &&
            book.students.any((s) => s.parts[i] != null))
          book.parts[i].name,
    ];
    if (lost.isNotEmpty) {
      final ok = await showDialog<bool>(
        context: context,
        builder: (d) => AlertDialog(
          title: Text('Remove ${lost.join(' and ')}?'),
          content: const Text(
            'Students already have marks for it. These marks are deleted too. You can get them back in the change history of the class.',
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(d, false), child: const Text('Cancel')),
            FilledButton(
              key: const Key('remove_part_confirm'),
              onPressed: () => Navigator.pop(d, true),
              child: const Text('Remove'),
            ),
          ],
        ),
      );
      if (ok != true || !mounted) return;
    }
    setState(() => _saving = true);
    final saved = await attempt(
      context,
      () => ref.read(gradeRepositoryProvider).saveClassParts(widget.offeringId, parts, removeMarks: lost.isNotEmpty),
    );
    if (!mounted) return;
    setState(() => _saving = false);
    if (saved == null) return;
    ref.invalidate(gradebookProvider(widget.offeringId));
    ref.invalidate(studentGradesProvider);
    showMessage(context, 'Parts saved');
    context.pop();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Extra parts')),
    body: _book == null
        ? const Center(child: CircularProgressIndicator())
        : ListView(
            padding: const EdgeInsets.all(16),
            children: [
              Text(_book!.offering.subject.name, style: Theme.of(context).textTheme.titleLarge),
              Text(
                'For example Class participation, 10 marks. It counts only in ${_book!.offering.title}. '
                'You can change it at any time; all other marks stay.',
              ),
              const SizedBox(height: 12),
              for (var i = 0; i < _parts.length; i++)
                listCard(
                  context,
                  Padding(
                    key: ObjectKey(_parts[i]),
                    padding: const EdgeInsets.all(12),
                    child: Row(
                      children: [
                        Expanded(
                          child: TextField(
                            key: Key('class_part_name_$i'),
                            controller: _parts[i].name,
                            decoration: const InputDecoration(labelText: 'Name'),
                          ),
                        ),
                        const SizedBox(width: 12),
                        SizedBox(
                          width: 90,
                          child: TextField(
                            key: Key('class_part_max_$i'),
                            controller: _parts[i].max,
                            keyboardType: const TextInputType.numberWithOptions(decimal: true),
                            inputFormatters: [FilteringTextInputFormatter.allow(RegExp(r'[0-9.]'))],
                            decoration: const InputDecoration(labelText: 'Out of'),
                          ),
                        ),
                        IconButton(
                          key: Key('class_part_remove_$i'),
                          tooltip: 'Remove',
                          icon: const Icon(Icons.delete_outline),
                          onPressed: () {
                            final removed = _parts[i];
                            setState(() => _parts.removeAt(i));
                            WidgetsBinding.instance.addPostFrameCallback((_) => removed.dispose());
                          },
                        ),
                      ],
                    ),
                  ),
                ),
              Align(
                alignment: Alignment.centerLeft,
                child: TextButton.icon(
                  key: const Key('class_part_add'),
                  icon: const Icon(Icons.add),
                  label: const Text('Add part'),
                  onPressed: () => setState(() => _parts.add(_Edit())),
                ),
              ),
              const SizedBox(height: 16),
              FilledButton(
                key: const Key('class_parts_save'),
                onPressed: _saving ? null : _save,
                child: const Text('Save'),
              ),
            ],
          ),
  );
}
