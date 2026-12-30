/// The admin: when and where a class meets, and the class hours of the college.
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/api_client.dart';
import '../../data/timetable_models.dart';
import '../admin/admin_common.dart';
import '../home/home_providers.dart';
import '../office/office_common.dart' show NoteBox;
import 'timetable_common.dart';
import 'timetable_providers.dart';

/// One time for the whole session; a single weekday can be different.
class ClassTimesScreen extends ConsumerWidget {
  const ClassTimesScreen({super.key, required this.offeringId});
  final int offeringId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final o = ref.watch(offeringProvider(offeringId)).value;
    return Scaffold(
      appBar: AppBar(
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(o?.subject.name ?? 'Time and room', overflow: TextOverflow.ellipsis),
            if (o != null)
              Text('${o.program.code}-${o.section.name}, time and room', style: Theme.of(context).textTheme.bodySmall),
          ],
        ),
      ),
      body: SoftView(
        provider: timetableChoicesProvider,
        data: (c) => SoftView(
          provider: classTimesProvider(offeringId),
          data: (t) => _TimesForm(offeringId: offeringId, times: t, choices: c),
        ),
      ),
    );
  }
}

/// What stands in the boxes of one time. [hour]: '' nothing chosen, 'own' typed, or the id of a class hour.
class _Row {
  _Row(this.weekday, [ClassTime? t])
    : hour = t == null ? '' : (t.hourId == null ? 'own' : '${t.hourId}'),
      start = t?.start ?? '',
      end = t?.end ?? '',
      room = t?.room ?? '';
  final int weekday;
  String hour, start, end, room;

  Map<String, dynamic> get body => {
    if (hour == 'own') ...{'start': start, 'end': end} else 'hour_id': int.parse(hour),
    'room': room.trim().isEmpty ? null : room.trim(),
  };
}

class _TimesForm extends ConsumerStatefulWidget {
  const _TimesForm({required this.offeringId, required this.times, required this.choices});
  final int offeringId;
  final ClassTimes times;
  final TimetableChoices choices;

  @override
  ConsumerState<_TimesForm> createState() => _TimesFormState();
}

class _TimesFormState extends ConsumerState<_TimesForm> {
  late final _usual = _Row(0, widget.times.usual);
  late final _days = [for (final d in widget.times.days) _Row(d.weekday, d)];
  List<String> _warnings = const [];
  String? _problem;
  bool _busy = false;

  void _change(VoidCallback f) => setState(() {
    f();
    _warnings = const [];
    _problem = null;
  });

  Future<void> _save() async {
    final rows = [if (_usual.hour.isNotEmpty) _usual, ..._days];
    if (_days.any((d) => d.hour.isEmpty) || rows.any((r) => r.hour == 'own' && (r.start.isEmpty || r.end.isEmpty))) {
      return setState(() => _problem = 'Choose a class hour, or write the start and the end.');
    }
    final anyway = _warnings.isNotEmpty;
    setState(() => _busy = true);
    try {
      await ref.read(timetableRepositoryProvider).saveTimes(widget.offeringId, {
        'usual': _usual.hour.isEmpty ? null : _usual.body,
        'days': [
          for (final d in _days) {'weekday': d.weekday, ...d.body},
        ],
        'anyway': anyway,
      });
      if (!mounted) return;
      ref.invalidate(homeCardProvider);
      showMessage(context, 'Time saved');
      context.pop();
      forgetTimetable(ref);
    } catch (e) {
      if (!mounted) return;
      setState(() {
        _busy = false;
        _warnings = e is ApiException && e.statusCode == 409 ? e.details : const [];
        _problem = _warnings.isEmpty ? errorText(e) : null;
      });
    }
  }

  @override
  Widget build(BuildContext context) {
    final free = [
      for (final w in widget.times.weekdays)
        if (!_days.any((d) => d.weekday == w)) w,
    ];
    final heading = Theme.of(context).textTheme.titleMedium;
    return ListView(
      key: const Key('times_form'),
      padding: const EdgeInsets.all(16),
      children: [
        Text('Every class day', style: heading),
        const SizedBox(height: 8),
        ..._boxes(_usual, optional: true),
        for (final d in _days) ...[
          Row(
            children: [
              Expanded(child: Text('Only on ${weekdayNames[d.weekday - 1]}', style: heading)),
              IconButton(
                key: Key('remove_day_${d.weekday}'),
                tooltip: 'Remove the time on ${weekdayNames[d.weekday - 1]}',
                icon: const Icon(Icons.delete_outline),
                onPressed: () => _change(() => _days.remove(d)),
              ),
            ],
          ),
          const SizedBox(height: 8),
          ..._boxes(d),
        ],
        if (free.isNotEmpty) ...[
          const Text('Another time on one weekday'),
          Wrap(
            spacing: 8,
            children: [
              for (final w in free)
                ActionChip(
                  key: Key('add_day_$w'),
                  label: Text(weekdayNames[w - 1]),
                  onPressed: () => _change(
                    () => _days
                      ..add(
                        _Row(w)
                          ..hour = _usual.hour
                          ..start = _usual.start
                          ..end = _usual.end
                          ..room = _usual.room,
                      )
                      ..sort((a, b) => a.weekday - b.weekday),
                  ),
                ),
            ],
          ),
          const SizedBox(height: 16),
        ],
        if (_warnings.isNotEmpty) ...[WarningBox(_warnings), const SizedBox(height: 16)],
        if (_problem != null) ...[
          NoteBox([_problem!], warning: true),
          const SizedBox(height: 16),
        ],
        FilledButton(
          key: const Key('save_times'),
          onPressed: _busy ? null : _save,
          child: Text(_warnings.isEmpty ? 'Save' : 'Save anyway'),
        ),
      ],
    );
  }

  List<Widget> _boxes(_Row r, {bool optional = false}) {
    final hours = widget.choices.hours;
    return [
      DropdownButtonFormField<String>(
        key: Key('hour_${r.weekday}'),
        initialValue: r.hour,
        isExpanded: true,
        decoration: const InputDecoration(labelText: 'Class hour'),
        items: [
          DropdownMenuItem(value: '', child: Text(optional ? 'No time yet' : 'Choose')),
          for (final h in hours) DropdownMenuItem(value: '${h.id}', child: Text(h.name)),
          // taken off the list, but this class still has it
          if (r.hour.isNotEmpty && r.hour != 'own' && !hours.any((h) => '${h.id}' == r.hour))
            DropdownMenuItem(value: r.hour, child: Text('${r.start} to ${r.end}')),
          const DropdownMenuItem(value: 'own', child: Text('Write the time')),
        ],
        onChanged: (v) => _change(() => r.hour = v ?? ''),
      ),
      const SizedBox(height: 12),
      if (r.hour == 'own') ...[
        Row(
          children: [
            Expanded(
              child: TimeBox(
                key: Key('start_${r.weekday}'),
                label: 'Start',
                value: r.start,
                onPick: (v) => _change(() => r.start = v),
              ),
            ),
            const SizedBox(width: 12),
            Expanded(
              child: TimeBox(
                key: Key('end_${r.weekday}'),
                label: 'End',
                value: r.end,
                onPick: (v) => _change(() => r.end = v),
              ),
            ),
          ],
        ),
        const SizedBox(height: 12),
      ],
      if (r.hour.isNotEmpty) ...[
        RoomBox(
          key: Key('room_${r.weekday}'),
          value: r.room,
          rooms: widget.choices.rooms,
          onChanged: (v) => _change(() => r.room = v),
        ),
        const SizedBox(height: 20),
      ] else
        const SizedBox(height: 8),
    ];
  }
}

/// The hours that classes can take: the 1st, 2nd ... class of each shift.
class ClassHoursScreen extends ConsumerWidget {
  const ClassHoursScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) => Scaffold(
    appBar: AppBar(title: const Text('Class hours')),
    body: SoftView(provider: classHoursProvider, data: (h) => _HoursForm(h)),
  );
}

class _HoursForm extends ConsumerStatefulWidget {
  const _HoursForm(this.saved);
  final List<ClassHour> saved;

  @override
  ConsumerState<_HoursForm> createState() => _HoursFormState();
}

class _HoursFormState extends ConsumerState<_HoursForm> {
  late final _rows = [...widget.saved];
  bool _busy = false, _changed = false;

  /// One hour in a small window. Null = cancelled.
  Future<void> _edit(int? at) async {
    final old = at == null ? null : _rows[at];
    final shift = TextEditingController(text: old?.shift ?? _rows.lastOrNull?.shift ?? 'Day');
    var start = old?.start ?? '', end = old?.end ?? '';
    final ok = await showDialog<bool>(
      context: context,
      builder: (context) => StatefulBuilder(
        builder: (context, set) => AlertDialog(
          title: Text(old == null ? 'Add a class hour' : 'Class hour'),
          scrollable: true,
          content: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              TextField(
                key: const Key('hour_shift'),
                controller: shift,
                maxLength: 40,
                onChanged: (_) => set(() {}),
                decoration: const InputDecoration(labelText: 'Shift', hintText: 'Morning, Day', counterText: ''),
              ),
              const SizedBox(height: 12),
              TimeBox(key: const Key('hour_start'), label: 'Start', value: start, onPick: (v) => set(() => start = v)),
              const SizedBox(height: 12),
              TimeBox(key: const Key('hour_end'), label: 'End', value: end, onPick: (v) => set(() => end = v)),
            ],
          ),
          actions: [
            TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
            FilledButton(
              key: const Key('hour_ok'),
              onPressed: shift.text.trim().isEmpty || start.isEmpty || end.isEmpty
                  ? null
                  : () => Navigator.pop(context, true),
              child: const Text('OK'),
            ),
          ],
        ),
      ),
    );
    if (ok != true || !mounted) return;
    final now = ClassHour(id: old?.id, shift: shift.text.trim(), start: start, end: end, used: old?.used ?? 0);
    setState(() {
      at == null ? _rows.add(now) : _rows[at] = now;
      _changed = true;
    });
  }

  Future<void> _save() async {
    setState(() => _busy = true);
    final ok = await attempt(context, () async {
      await ref.read(timetableRepositoryProvider).saveHours(_rows);
      return true;
    });
    if (!mounted) return;
    setState(() => _busy = false);
    if (ok != true) return;
    ref.invalidate(homeCardProvider);
    showMessage(context, 'Class hours saved');
    context.pop();
    forgetTimetable(ref);
  }

  @override
  Widget build(BuildContext context) => PopScope(
    canPop: !_changed || _busy,
    onPopInvokedWithResult: (done, _) async {
      if (done) return;
      final yes = await confirm(
        context,
        title: 'Discard changes?',
        message: 'The class hours are not saved.',
        yes: 'Discard',
        danger: true,
      );
      if (yes && context.mounted) {
        setState(() => _changed = false);
        Navigator.of(context).pop();
      }
    },
    child: ListView(
      key: const Key('hours_list'),
      padding: const EdgeInsets.all(16),
      children: [
        const Text(
          'For the timetable: "Day 1" is the first class of the Day shift. When a time changes here, the classes that '
          'use it follow.',
        ),
        const SizedBox(height: 12),
        for (final (i, h) in _rows.indexed)
          ListTile(
            key: Key('hour_row_$i'),
            contentPadding: EdgeInsets.zero,
            leading: const Icon(Icons.schedule),
            title: Text('${h.shift}, ${h.start} to ${h.end}'),
            subtitle: h.used == 0 ? null : Text('Used by ${h.used} ${h.used == 1 ? 'class' : 'classes'}'),
            onTap: () => _edit(i),
            trailing: IconButton(
              key: Key('hour_remove_$i'),
              tooltip: 'Remove',
              icon: const Icon(Icons.delete_outline),
              onPressed: () => setState(() {
                _rows.removeAt(i);
                _changed = true;
              }),
            ),
          ),
        const SizedBox(height: 8),
        OutlinedButton.icon(
          key: const Key('hour_add'),
          onPressed: () => _edit(null),
          icon: const Icon(Icons.add),
          label: const Text('Add a class hour'),
        ),
        const SizedBox(height: 12),
        FilledButton(
          key: const Key('save_hours'),
          onPressed: _changed && !_busy ? _save : null,
          child: const Text('Save'),
        ),
      ],
    ),
  );
}
