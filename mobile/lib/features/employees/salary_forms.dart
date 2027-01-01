/// The pages to write an amount, and a line (an allowance, a deduction or tax) for one person or for many (Stage 18).
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/salary_models.dart';
import '../office/office_common.dart' show NoteBox;
import '../office/soft.dart';
import 'leave_common.dart' show employeeRepositoryProvider, many;
import 'salary_common.dart';

/// So many months back and ahead, to choose one.
List<DateTime> _monthsAround([int back = 12, int ahead = 12]) {
  final now = thisMonth();
  return [for (var i = -back; i <= ahead; i++) DateTime(now.year, now.month + i)];
}

class _MonthBox extends StatelessWidget {
  const _MonthBox({super.key, required this.label, required this.value, required this.onChanged});
  final String label;
  final DateTime value;
  final ValueChanged<DateTime>? onChanged;

  @override
  Widget build(BuildContext context) {
    final months = _monthsAround();
    return DropdownButtonFormField<DateTime>(
      isExpanded: true,
      initialValue: value,
      decoration: InputDecoration(labelText: label),
      items: [
        for (final m in {if (!months.contains(value)) value, ...months})
          DropdownMenuItem(value: m, child: Text(monthName(m))),
      ],
      onChanged: onChanged == null ? null : (v) => onChanged!(v!),
    );
  }
}

class _AmountBox extends StatelessWidget {
  const _AmountBox(this.controller, this.label, {super.key, this.enabled = true, this.zero = false});
  final TextEditingController controller;
  final String label;
  final bool enabled;
  final bool zero; // 0 is allowed

  @override
  Widget build(BuildContext context) => TextFormField(
    controller: controller,
    enabled: enabled,
    keyboardType: const TextInputType.numberWithOptions(decimal: true),
    decoration: InputDecoration(labelText: label),
    validator: (v) {
      final n = amountFrom(v ?? '');
      return n == null || (n == 0 && !zero) ? 'Write an amount, for example 1500' : null;
    },
  );
}

// =====================================================================
// The amount
// =====================================================================
/// A new amount from a month on. A part-time teacher can have another one for a subject.
class AmountFormScreen extends ConsumerStatefulWidget {
  const AmountFormScreen(this.d, {super.key});
  final EmployeeSalary d;

  @override
  ConsumerState<AmountFormScreen> createState() => _AmountFormScreenState();
}

class _Rate {
  _Rate([this.subject, double? amount])
    : amount = TextEditingController(text: amount == null ? '' : amountText(amount));
  int? subject;
  final TextEditingController amount;
}

class _AmountFormScreenState extends ConsumerState<AmountFormScreen> {
  final _form = GlobalKey<FormState>();
  DateTime _from = thisMonth();
  late final _last = switch (widget.d.terms.firstOrNull) {
    final t? when t.payKind == widget.d.payKind => t,
    _ => null,
  };
  late final _amount = TextEditingController(text: _last == null ? '' : amountText(_last!.amount));
  late final _rates = [for (final r in _last?.rates ?? const []) _Rate(r.subjectId, r.amount)];
  bool _busy = false;

  @override
  void dispose() {
    _amount.dispose();
    for (final r in _rates) {
      r.amount.dispose();
    }
    super.dispose();
  }

  Future<void> _save() async {
    if (_busy || !_form.currentState!.validate()) return;
    setState(() => _busy = true);
    final done = await runSalary(
      context,
      ref,
      () => ref.read(employeeRepositoryProvider).saveAmount(widget.d.who.id, {
        'from_month': monthKey(_from),
        'amount': amountFrom(_amount.text),
        'rates': [
          for (final r in _rates) {'subject_id': r.subject, 'amount': amountFrom(r.amount.text)},
        ],
      }),
      'Saved',
    );
    if (!mounted) return;
    setState(() => _busy = false);
    if (done) Navigator.pop(context);
  }

  @override
  Widget build(BuildContext context) {
    final d = widget.d;
    final names = {
      for (final x in d.subjects) x.id: x.name,
      for (final r in _last?.rates ?? const <({int subjectId, String subject, double amount})>[])
        r.subjectId: r.subject,
    };
    return Scaffold(
      appBar: AppBar(title: Text(d.terms.isEmpty ? 'Write the amount' : 'Write a new amount')),
      body: Form(
        key: _form,
        child: ListView(
          key: const Key('amount_form'),
          padding: const EdgeInsets.all(16),
          children: [
            Text(
              '${d.who.fullName}. ${switch (d.payKind) {
                'month' => 'The basic salary of a month, before additions, deductions and tax.',
                'class' => 'Part time: paid for each class that was taught.',
                _ => 'Part time: paid for each day worked.',
              }} The founder sees a new amount as a special case in the list of the month. 0 means: no salary here.',
            ),
            const SizedBox(height: 16),
            _MonthBox(
              key: const Key('amount_from'),
              label: 'From',
              value: _from,
              onChanged: (v) => setState(() => _from = v),
            ),
            const SizedBox(height: 12),
            _AmountBox(_amount, 'Amount in Rs for ${payPer[d.payKind]}', key: const Key('amount'), zero: true),
            if (d.payKind == 'class') ...[
              for (final (i, r) in _rates.indexed)
                Padding(
                  key: ObjectKey(r),
                  padding: const EdgeInsets.only(top: 16),
                  child: Row(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    spacing: 8,
                    children: [
                      Expanded(
                        flex: 3,
                        child: DropdownButtonFormField<int>(
                          key: Key('rate_subject_$i'),
                          isExpanded: true,
                          initialValue: r.subject,
                          decoration: const InputDecoration(labelText: 'Subject'),
                          items: [
                            for (final x in names.entries)
                              if (x.key == r.subject || !_rates.any((o) => o.subject == x.key))
                                DropdownMenuItem(
                                  value: x.key,
                                  child: Text(x.value, overflow: TextOverflow.ellipsis),
                                ),
                          ],
                          validator: (v) => v == null ? 'Choose' : null,
                          onChanged: (v) => setState(() => r.subject = v),
                        ),
                      ),
                      Expanded(flex: 2, child: _AmountBox(r.amount, 'Rs', key: Key('rate_amount_$i'), zero: true)),
                      IconButton(
                        key: Key('rate_remove_$i'),
                        tooltip: 'Remove',
                        icon: const Icon(Icons.close),
                        onPressed: () => setState(() => _rates.removeAt(i)),
                      ),
                    ],
                  ),
                ),
              Align(
                alignment: Alignment.centerLeft,
                child: TextButton.icon(
                  key: const Key('add_rate'),
                  icon: const Icon(Icons.add),
                  label: const Text('Another amount for one subject'),
                  onPressed: () => setState(() => _rates.add(_Rate())),
                ),
              ),
            ],
            const SizedBox(height: 12),
            if (d.sentUntil != null && !_from.isAfter(d.sentUntil!))
              NoteBox([
                'The salary of ${monthName(d.sentUntil!)} was sent already. Its numbers stay, and the difference comes '
                    'as a correction into the next month.',
              ], warning: true),
            const SizedBox(height: 20),
            FilledButton(key: const Key('amount_save'), onPressed: _busy ? null : _save, child: const Text('Save')),
          ],
        ),
      ),
    );
  }
}

// =====================================================================
// A line
// =====================================================================
/// A new line for [one] person or for many [people], or the change of a [line].
class LineFormScreen extends ConsumerStatefulWidget {
  const LineFormScreen({super.key, this.one, this.line, this.people = const [], this.month});
  final EmployeeSalary? one;
  final SalaryFixed? line;
  final List<SalaryPerson> people;
  final DateTime? month;

  @override
  ConsumerState<LineFormScreen> createState() => _LineFormScreenState();
}

class _LineFormScreenState extends ConsumerState<LineFormScreen> {
  final _form = GlobalKey<FormState>();
  late final _line = widget.line;
  late final _name = TextEditingController(text: _line?.name);
  late final _amount = TextEditingController(text: _line == null ? '' : amountText(_line.amount));
  late DateTime _first = _line?.first ?? widget.month ?? thisMonth();
  late String _kind = _line?.kind ?? 'add';

  /// '' = every month, 'one' = only the first month, else the last month
  late String _last = switch (_line) {
    null => widget.one == null ? 'one' : '',
    final x when x.last == null => '',
    final x when x.last == x.first => 'one',
    final x => monthKey(x.last!),
  };
  late final _chosen = {for (final p in widget.people) p.who.id};
  String _search = '';
  bool _busy = false;

  /// In a salary that was sent: only the end can change.
  bool get _locked => _line != null && !_line.mayDelete;

  @override
  void dispose() {
    _name.dispose();
    _amount.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    if (_busy || !_form.currentState!.validate()) return;
    setState(() => _busy = true);
    final repo = ref.read(employeeRepositoryProvider), x = _line;
    final last = switch (_last) {
      '' => null,
      'one' => monthKey(_first),
      final v => v,
    };
    final what = {'name': _name.text.trim(), 'amount': amountFrom(_amount.text)};
    final done = await runSalary(
      context,
      ref,
      () => x != null
          ? repo.changeLine(x.id, {if (!_locked) ...what, 'last_month': last})
          : repo.addLine({
              'user_ids': widget.one == null ? _chosen.toList() : [widget.one!.who.id],
              'kind': _kind,
              ...what,
              'first_month': monthKey(_first),
              'last_month': last,
            }),
      widget.one == null ? 'Added for ${many(_chosen.length, 'person', 'people')}' : 'Saved',
    );
    if (!mounted) return;
    setState(() => _busy = false);
    if (done) Navigator.pop(context);
  }

  @override
  Widget build(BuildContext context) {
    final x = _line, one = widget.one;
    final ends = {
      if (x?.last != null && x!.last != x.first) x.last!,
      for (final m in _monthsAround())
        if (m.isAfter(_first)) m,
    }.toList()..sort();
    final words = _search.trim().toLowerCase();
    final shown = [
      for (final p in widget.people)
        if ('${p.who.fullName} ${p.who.loginId} ${p.about}'.toLowerCase().contains(words)) p,
    ];
    return Scaffold(
      appBar: AppBar(
        title: Text(
          x != null
              ? 'Change ${x.name}'
              : one == null
              ? 'Add a line for many people'
              : 'Add a line',
        ),
      ),
      body: Form(
        key: _form,
        child: ListView(
          key: const Key('line_form'),
          padding: const EdgeInsets.all(16),
          children: [
            Text(
              _locked
                  ? 'It is in a salary that was sent, so only its end can change. For another amount, end this line and '
                        'add a new one.'
                  : one == null
                  ? 'For example a festival allowance. Everybody gets the same amount; for one person you can change or '
                        'delete it on their page.'
                  : one.who.fullName,
            ),
            const SizedBox(height: 16),
            if (x == null) ...[
              DropdownButtonFormField<String>(
                key: const Key('line_kind'),
                isExpanded: true,
                initialValue: _kind,
                decoration: const InputDecoration(labelText: 'What is it?'),
                items: [for (final k in lineKinds.entries) DropdownMenuItem(value: k.key, child: Text(k.value))],
                onChanged: (v) => _kind = v!,
              ),
              const SizedBox(height: 12),
            ],
            TextFormField(
              key: const Key('line_name'),
              controller: _name,
              enabled: !_locked,
              maxLength: 80,
              textCapitalization: TextCapitalization.sentences,
              decoration: const InputDecoration(
                labelText: 'Name',
                helperText: 'The employee reads this',
                counterText: '',
              ),
              validator: (v) => (v ?? '').trim().length < 2 ? 'Write a name' : null,
            ),
            const SizedBox(height: 12),
            _AmountBox(_amount, 'Amount in Rs', key: const Key('line_amount'), enabled: !_locked),
            const SizedBox(height: 12),
            if (x == null) ...[
              _MonthBox(
                key: const Key('line_first'),
                label: 'From',
                value: _first,
                onChanged: (v) => setState(() {
                  _first = v;
                  // an end before the new beginning makes no sense
                  if (_last.length > 3 && !DateTime.parse(_last).isAfter(v)) _last = 'one';
                }),
              ),
              const SizedBox(height: 12),
            ],
            DropdownButtonFormField<String>(
              key: ValueKey('line_last $_first'),
              isExpanded: true,
              initialValue: _last,
              decoration: const InputDecoration(labelText: 'How long?'),
              items: [
                const DropdownMenuItem(value: '', child: Text('Every month')),
                const DropdownMenuItem(value: 'one', child: Text('Only one month')),
                for (final m in ends) DropdownMenuItem(value: monthKey(m), child: Text('Until ${monthName(m)}')),
              ],
              onChanged: (v) => setState(() => _last = v!),
            ),
            if (one == null) ...[
              const SizedBox(height: 20),
              Text('People (${_chosen.length})', style: Soft.of(context).heading),
              const SizedBox(height: 8),
              TextField(
                key: const Key('line_search'),
                onChanged: (v) => setState(() => _search = v),
                decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Name, ID or position'),
              ),
              if (shown.isNotEmpty)
                CheckboxListTile(
                  key: const Key('line_everybody'),
                  contentPadding: EdgeInsets.zero,
                  controlAffinity: ListTileControlAffinity.leading,
                  title: const Text('Everybody in this list', style: TextStyle(fontWeight: FontWeight.w700)),
                  value: shown.every((p) => _chosen.contains(p.who.id)),
                  onChanged: (on) => setState(() {
                    for (final p in shown) {
                      on! ? _chosen.add(p.who.id) : _chosen.remove(p.who.id);
                    }
                  }),
                ),
              for (final p in shown)
                CheckboxListTile(
                  key: Key('line_person_${p.who.id}'),
                  contentPadding: EdgeInsets.zero,
                  controlAffinity: ListTileControlAffinity.leading,
                  title: Text(p.who.fullName),
                  subtitle: Text(p.position ?? p.who.loginId),
                  value: _chosen.contains(p.who.id),
                  onChanged: (on) => setState(() => on! ? _chosen.add(p.who.id) : _chosen.remove(p.who.id)),
                ),
            ],
            const SizedBox(height: 20),
            FilledButton(
              key: const Key('line_save'),
              onPressed: _busy || (one == null && _chosen.isEmpty) ? null : _save,
              child: Text(one == null ? 'Add for ${many(_chosen.length, 'person', 'people')}' : 'Save'),
            ),
          ],
        ),
      ),
    );
  }
}
