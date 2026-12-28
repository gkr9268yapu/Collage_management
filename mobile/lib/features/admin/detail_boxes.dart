import 'package:flutter/services.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/student_details.dart';

/// The boxes for all details of a student, in groups that open and close (in the add / edit form).
class DetailBoxes extends StatefulWidget {
  const DetailBoxes(this.groups, {super.key});
  final List<DetailGroup> groups;

  @override
  State<DetailBoxes> createState() => DetailBoxesState();
}

class DetailBoxesState extends State<DetailBoxes> {
  late final _text = <String, TextEditingController>{
    for (final g in widget.groups)
      for (final f in g.fields) f.key: TextEditingController(text: f.value ?? ''),
  };
  late final _open = {for (final g in widget.groups) g.key: ExpansibleController()};

  late final _countries = {
    for (final g in widget.groups)
      for (final f in g.fields) ?f.country,
  };

  @override
  void dispose() {
    for (final c in _text.values) {
      c.dispose();
    }
    for (final c in _open.values) {
      c.dispose();
    }
    super.dispose();
  }

  String _now(DetailField f) => _text[f.key]!.text.trim();

  /// Only what was changed; null empties a detail.
  Map<String, String?> get changes => {
    for (final g in widget.groups)
      for (final f in g.fields)
        if (_now(f) != (f.value ?? '')) f.key: _now(f).isEmpty ? null : _now(f),
  };

  /// Opens the groups with a wrong box, so it can be seen.
  void openWrong() {
    for (final g in widget.groups) {
      if (g.fields.any((f) => _wrong(f, _now(f)) != null)) _open[g.key]!.expand();
    }
  }

  static final _date = RegExp(r'^\d{4}-\d{2}-\d{2}$');

  static String? _wrong(DetailField f, String v) {
    if (v.isEmpty) return null;
    return switch (f.kind) {
      'date' => _date.hasMatch(v) && DateTime.tryParse(v) != null ? null : 'Use YYYY-MM-DD',
      'year' => (int.tryParse(v) ?? 0) >= 1900 && int.parse(v) <= 2200 ? null : 'e.g. 2026',
      'email' => v.contains('@') ? null : 'Not an email address',
      _ => null,
    };
  }

  Future<void> _pick(DetailField f) async {
    final now = DateTime.now();
    final day = await showDatePicker(
      context: context,
      initialDate: DateTime.tryParse(_now(f)) ?? now,
      firstDate: DateTime(1900),
      lastDate: DateTime(now.year + 10),
    );
    if (day != null) setState(() => _text[f.key]!.text = day.toIso8601String().substring(0, 10));
  }

  static final _nepal = RegExp(r'^(nepal|np)?$', caseSensitive: false);

  /// A province or a district in Nepal: chosen from the list, a district only after its province. Null = typed.
  Widget? _place(DetailField f) {
    if (f.country == null || !_nepal.hasMatch(_text[f.country]?.text.trim() ?? '')) return null;
    final province = f.within == null ? null : _text[f.within]?.text.trim() ?? '';
    final names = province == null ? f.options : f.districts[province] ?? const <String>[];
    final now = _now(f);
    return KeyedSubtree(
      key: Key('f_${f.key}'),
      child: DropdownButtonFormField<String>(
        key: ValueKey('$province $now'), // a new province: start again
        isExpanded: true,
        initialValue: now,
        decoration: InputDecoration(labelText: f.label),
        items: [
          DropdownMenuItem(value: '', child: Text(province == '' ? 'Choose the province first' : 'Not known')),
          for (final o in names) DropdownMenuItem(value: o, child: Text(o)),
          if (now.isNotEmpty && !names.contains(now))
            DropdownMenuItem(value: now, child: Text('$now (not in the list)')),
        ],
        onChanged: (v) => setState(() {
          _text[f.key]!.text = v ?? '';
          for (final d in widget.groups.expand((g) => g.fields)) {
            if (d.within == f.key) _text[d.key]!.text = ''; // its district is in the old province
          }
        }),
      ),
    );
  }

  Widget _box(DetailField f) {
    if (_place(f) case final box?) return box;
    if (f.kind == 'choice') {
      return DropdownButtonFormField<String>(
        key: Key('f_${f.key}'),
        isExpanded: true,
        initialValue: f.options.contains(_now(f)) ? _now(f) : '',
        decoration: InputDecoration(labelText: f.label),
        items: [
          const DropdownMenuItem(value: '', child: Text('Not known')),
          for (final o in f.options) DropdownMenuItem(value: o, child: Text(o)),
        ],
        onChanged: (v) => setState(() => _text[f.key]!.text = v ?? ''),
      );
    }
    return TextFormField(
      key: Key('f_${f.key}'),
      controller: _text[f.key],
      keyboardType: switch (f.kind) {
        'phone' => TextInputType.phone,
        'email' => TextInputType.emailAddress,
        'year' => TextInputType.number,
        _ => null,
      },
      textCapitalization: f.kind == 'text' ? TextCapitalization.words : TextCapitalization.none,
      inputFormatters: [LengthLimitingTextInputFormatter(f.max)],
      decoration: InputDecoration(
        labelText: f.label,
        hintText: f.kind == 'date' ? 'YYYY-MM-DD' : null,
        helperText: _countries.contains(f.key) ? 'Empty means Nepal' : null,
        suffixIcon: f.kind != 'date'
            ? null
            : IconButton(
                tooltip: 'Choose the date',
                icon: const Icon(Icons.calendar_month_outlined),
                onPressed: () => _pick(f),
              ),
      ),
      onChanged: (_) => setState(() {}), // "3 of 7 filled in"
      validator: (v) => _wrong(f, (v ?? '').trim()),
    );
  }

  @override
  Widget build(BuildContext context) => Column(
    children: [
      for (final g in widget.groups)
        ExpansionTile(
          key: Key('group_${g.key}'),
          controller: _open[g.key],
          maintainState: true, // so closed groups are checked and sent too
          tilePadding: EdgeInsets.zero,
          childrenPadding: const EdgeInsets.only(top: 6),
          title: Text(g.title, style: const TextStyle(fontWeight: FontWeight.w600)),
          subtitle: Text(switch (g.fields.where((f) => _now(f).isNotEmpty).length) {
            0 => 'empty',
            final n => '$n of ${g.fields.length} filled in',
          }),
          children: [for (final f in g.fields) Padding(padding: const EdgeInsets.only(bottom: 12), child: _box(f))],
        ),
    ],
  );
}
