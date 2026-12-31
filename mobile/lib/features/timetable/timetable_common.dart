/// Shared by the pages Timetable and Class control.
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/attendance_models.dart';
import '../../data/timetable_models.dart';
import '../admin/admin_common.dart';
import '../office/office_common.dart' show NoteBox;
import '../office/soft.dart';

/// A page with white cards on light blue-grey.
class SoftPage extends StatelessWidget {
  const SoftPage({super.key, required this.title, required this.body, this.actions, this.bottom});
  final String title;
  final Widget body;
  final List<Widget>? actions;
  final Widget? bottom;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    return Scaffold(
      backgroundColor: s.page,
      appBar: AppBar(
        backgroundColor: s.page,
        surfaceTintColor: Colors.transparent,
        scrolledUnderElevation: 0,
        title: Text(
          title,
          style: TextStyle(color: s.ink, fontWeight: FontWeight.w700),
        ),
        actions: actions,
      ),
      body: body,
      bottomNavigationBar: bottom,
    );
  }
}

/// "< 27 Dec to 2 Jan >"
class Arrows extends StatelessWidget {
  const Arrows({
    super.key,
    required this.text,
    required this.onStep,
    required this.what,
    this.onTap,
    this.back,
    this.onBack,
  });
  final String text;
  final String what; // "week" or "day"
  final ValueChanged<int> onStep;
  final VoidCallback? onTap;
  final String? back; // "This week", when another one is shown
  final VoidCallback? onBack;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    return Row(
      children: [
        IconButton(
          key: const Key('step_back'),
          tooltip: 'The $what before',
          icon: const Icon(Icons.chevron_left),
          onPressed: () => onStep(-1),
        ),
        Expanded(
          child: InkWell(
            key: const Key('step_text'),
            borderRadius: BorderRadius.circular(12),
            onTap: onTap,
            child: Padding(
              padding: const EdgeInsets.symmetric(vertical: 10),
              child: Text(text, textAlign: TextAlign.center, style: s.heading),
            ),
          ),
        ),
        IconButton(
          key: const Key('step_next'),
          tooltip: 'The $what after',
          icon: const Icon(Icons.chevron_right),
          onPressed: () => onStep(1),
        ),
        if (back != null) TextButton(key: const Key('step_today'), onPressed: onBack, child: Text(back!)),
      ],
    );
  }
}

bool _dark(BuildContext context) => Theme.of(context).brightness == Brightness.dark;
Color substituteColor(BuildContext context) => _dark(context) ? const Color(0xFF81C784) : const Color(0xFF2E7D32);

/// The colour of a changed class.
Color stateColor(BuildContext context, String state) => switch (state) {
  'cancelled' || 'waits' => Theme.of(context).colorScheme.error,
  'moved' => _dark(context) ? const Color(0xFFFFB74D) : const Color(0xFF8A5200),
  _ => Soft.of(context).mute,
};

/// Time, subject, room and people of one class, on one day.
class MeetingRow extends StatelessWidget {
  const MeetingRow(this.m, {super.key, required this.date, this.onTap, this.lead, this.showTeacher = true});
  final Meeting m;
  final DateTime date;
  final VoidCallback? onTap;
  final Widget? lead; // a tick box
  final bool showTeacher;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    final here = m.on(date), state = m.stateText(date);
    final time = m.timeOn(date).split(' to ');
    return InkWell(
      onTap: onTap,
      borderRadius: BorderRadius.circular(12),
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 10),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            ?lead,
            SizedBox(
              width: 56,
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: time.first.isEmpty
                    ? [Text('No time', style: s.small)]
                    : [
                        Text(time.first, style: s.text.copyWith(fontWeight: FontWeight.w700)),
                        Text(time.last, style: s.small),
                      ],
              ),
            ),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(
                    m.subject.name,
                    style: s.text.copyWith(
                      fontWeight: FontWeight.w700,
                      color: here ? null : s.mute,
                      decoration: here ? null : TextDecoration.lineThrough,
                    ),
                  ),
                  Text(
                    [
                      ?m.roomOn(date),
                      m.section,
                      if (showTeacher) m.teacherNames,
                      if (lead != null && m.saved) 'attendance taken',
                    ].join(' · '),
                    style: s.small,
                  ),
                  if (state != null || m.substitute != null || m.leave != null)
                    Padding(
                      padding: const EdgeInsets.only(top: 5),
                      child: Wrap(
                        spacing: 4,
                        runSpacing: 4,
                        children: [
                          if (state != null) Tag(state, color: stateColor(context, m.state)),
                          if (m.substitute != null)
                            Tag('${m.substitute!.fullName} takes it', color: substituteColor(context))
                          else if (m.leave != null)
                            Tag(
                              m.leave == 'approved' ? 'Teacher on leave' : 'Leave not confirmed',
                              color: stateColor(context, m.leave == 'approved' ? 'cancelled' : 'moved'),
                            ),
                        ],
                      ),
                    ),
                ],
              ),
            ),
            if (onTap != null && lead == null) Icon(Icons.chevron_right, color: s.mute),
          ],
        ),
      ),
    );
  }
}

/// "Please check": what the server says before something is saved anyway.
class WarningBox extends StatelessWidget {
  const WarningBox(this.warnings, {super.key});
  final List<String> warnings;

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.start,
    children: [
      const Text('Please check', style: TextStyle(fontWeight: FontWeight.w700)),
      const SizedBox(height: 6),
      NoteBox(warnings, warning: true),
    ],
  );
}

/// A time of the day, chosen on the clock. [onClear]: it may stay empty.
class TimeBox extends StatelessWidget {
  const TimeBox({super.key, required this.label, required this.value, required this.onPick, this.onClear, this.hint});
  final String label;
  final String value; // "10:30", or empty
  final ValueChanged<String> onPick;
  final VoidCallback? onClear;
  final String? hint;

  Future<void> _pick(BuildContext context) async {
    final now = value.isEmpty ? const [10, 30] : [for (final x in value.split(':')) int.parse(x)];
    final t = await showTimePicker(
      context: context,
      initialTime: TimeOfDay(hour: now[0], minute: now[1]),
      builder: (context, child) =>
          MediaQuery(data: MediaQuery.of(context).copyWith(alwaysUse24HourFormat: true), child: child!),
    );
    if (t != null) onPick('${t.hour.toString().padLeft(2, '0')}:${t.minute.toString().padLeft(2, '0')}');
  }

  @override
  Widget build(BuildContext context) => InkWell(
    onTap: () => _pick(context),
    borderRadius: BorderRadius.circular(4),
    child: InputDecorator(
      isEmpty: value.isEmpty,
      decoration: InputDecoration(
        labelText: label,
        helperText: hint,
        helperMaxLines: 2,
        suffixIcon: value.isNotEmpty && onClear != null
            ? IconButton(tooltip: 'Remove the time', icon: const Icon(Icons.close), onPressed: onClear)
            : const Icon(Icons.schedule),
      ),
      child: value.isEmpty ? null : Text(value),
    ),
  );
}

/// The room is typed; the rooms that were used before are offered.
class RoomBox extends StatelessWidget {
  const RoomBox({super.key, required this.value, required this.rooms, required this.onChanged, this.hint});
  final String value;
  final List<String> rooms;
  final ValueChanged<String> onChanged;
  final String? hint;

  @override
  Widget build(BuildContext context) => Autocomplete<String>(
    initialValue: TextEditingValue(text: value),
    optionsBuilder: (t) => rooms.where(
      (r) => r.toLowerCase().contains(t.text.trim().toLowerCase()) && r.toLowerCase() != t.text.trim().toLowerCase(),
    ),
    onSelected: onChanged,
    fieldViewBuilder: (context, text, focus, _) => TextFormField(
      controller: text,
      focusNode: focus,
      maxLength: 40,
      onChanged: onChanged,
      decoration: InputDecoration(labelText: 'Room', helperText: hint, helperMaxLines: 2, counterText: ''),
    ),
  );
}

/// Loading, a problem with "Try again", or the data. The old data stays while new is on its way.
class SoftView<T> extends ConsumerWidget {
  const SoftView({super.key, required this.provider, required this.data});
  final FutureProvider<T> provider;
  final Widget Function(T data) data;

  @override
  Widget build(BuildContext context, WidgetRef ref) =>
      AsyncView(value: ref.watch(provider), onRetry: () => ref.invalidate(provider), data: data);
}

DateTime addDays(DateTime d, int n) => DateTime(d.year, d.month, d.day + n);
String weekText(WeekPage w) => '${dayMonth(w.first)} to ${dayMonth(w.last)}';
