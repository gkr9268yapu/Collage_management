import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/admin_models.dart' show ymd;
import '../../data/attendance_models.dart';
import '../../data/models.dart';
import '../../data/timetable_models.dart';
import '../admin/admin_common.dart';
import '../auth/auth_controller.dart';
import '../office/office_common.dart' show NoteBox;
import '../office/soft.dart';
import 'timetable_common.dart';
import 'timetable_providers.dart';

/// Timetable. Students and teachers: their own week. The admin, the founder and a head of program: the week of a
/// section, a teacher or a room; only the admin changes it.
class TimetableScreen extends ConsumerStatefulWidget {
  const TimetableScreen({super.key, this.day});
  final DateTime? day; // a day of the week to start with

  @override
  ConsumerState<TimetableScreen> createState() => _TimetableScreenState();
}

const _by = {'section_id': 'Section', 'teacher_id': 'Teacher', 'room': 'Room'};

class _TimetableScreenState extends ConsumerState<TimetableScreen> {
  late DateTime? _day = widget.day;
  bool _all = false; // a teacher who also sees all classes starts with the own week
  String _show = 'section_id';
  String? _id;

  @override
  Widget build(BuildContext context) {
    final auth = ref.watch(authControllerProvider);
    if (auth is! LoggedIn) return const SizedBox.shrink();
    final me = auth.user;
    final own = me.role == Role.teacher || me.role == Role.student;
    final all = me.seesAllClasses && (!own || _all);
    return SoftPage(
      title: 'Timetable',
      actions: [
        if (me.isAdmin) ...[
          IconButton(
            key: const Key('open_control'),
            tooltip: 'Class control',
            icon: const Icon(Icons.event_repeat_rounded),
            onPressed: () => context.push('/office/class-control'),
          ),
          IconButton(
            key: const Key('open_hours'),
            tooltip: 'Class hours',
            icon: const Icon(Icons.schedule),
            onPressed: () => context.push('/admin/class-hours'),
          ),
        ],
      ],
      body: Column(
        children: [
          if (own && me.seesAllClasses)
            Padding(
              padding: const EdgeInsets.fromLTRB(softGap, 0, softGap, 8),
              child: SizedBox(
                width: double.infinity,
                child: SegmentedButton<bool>(
                  key: const Key('timetable_tabs'),
                  showSelectedIcon: false,
                  segments: [
                    const ButtonSegment(value: false, label: Text('My week')),
                    ButtonSegment(
                      value: true,
                      label: Text(me.isAdmin || me.isFounder ? 'All classes' : me.headSees ?? 'All classes'),
                    ),
                  ],
                  selected: {_all},
                  onSelectionChanged: (v) => setState(() => _all = v.single),
                ),
              ),
            ),
          Expanded(
            child: all
                ? SoftView(provider: timetableChoicesProvider, data: (c) => _chooser(me, c))
                : _week((by: null, id: '', day: _day), (m, date) => _openOwn(me, m)),
          ),
        ],
      ),
    );
  }

  /// My own class: the attendance up to today, else nothing to open (a student: the own attendance).
  VoidCallback? _openOwn(AppUser me, Meeting m) {
    final mine = m.teachers.any((t) => t.id == me.id);
    final day = m.day, now = DateTime.now(), today = ymd(now);
    if (me.role == Role.student) return () => context.push('/attendance/my/${m.offeringId}');
    if (day == null || ymd(day).compareTo(today) > 0) return null;
    if (mine) return () => context.push('/attendance/class/${m.offeringId}?date=${ymd(day)}&for=${ymd(m.forDay)}');
    return ymd(day) ==
            today // a substitute: only on that day
        ? () => context.push('/attendance/cover/${m.offeringId}?for=${ymd(m.forDay)}')
        : null;
  }

  Widget _chooser(AppUser me, TimetableChoices c) {
    if (c.sections.isEmpty) return const EmptyNote('There are no classes yet. Add them on the page Course.');
    final list = switch (_show) {
      'section_id' => {for (final x in c.sections) '${x.id}': x.name},
      'teacher_id' => {for (final x in c.teachers) '${x.id}': '${x.fullName} (${x.loginId})'},
      _ => {for (final x in c.rooms) x: roomText(x)!},
    };
    final id = list.containsKey(_id) ? _id! : list.keys.firstOrNull;
    return Column(
      children: [
        Padding(
          padding: const EdgeInsets.symmetric(horizontal: softGap),
          child: Align(
            alignment: Alignment.centerLeft,
            child: Wrap(
              spacing: 8,
              children: [
                for (final e in _by.entries)
                  ChoiceChip(
                    key: Key('by_${e.key}'),
                    label: Text(e.value),
                    selected: _show == e.key,
                    onSelected: (_) => setState(() {
                      _show = e.key;
                      _id = null;
                    }),
                  ),
              ],
            ),
          ),
        ),
        if (id == null)
          Expanded(
            child: EmptyNote(_show == 'room' ? 'No room is written in the timetable yet.' : 'Nobody teaches yet.'),
          )
        else ...[
          Padding(
            padding: const EdgeInsets.fromLTRB(softGap, 8, softGap, 0),
            child: DropdownButtonFormField<String>(
              key: ValueKey('who_$_show'),
              initialValue: id,
              isExpanded: true,
              decoration: InputDecoration(labelText: _by[_show], filled: true, fillColor: Soft.of(context).card),
              items: [
                for (final e in list.entries)
                  DropdownMenuItem(
                    value: e.key,
                    child: Text(e.value, overflow: TextOverflow.ellipsis),
                  ),
              ],
              onChanged: (v) => setState(() => _id = v),
            ),
          ),
          Expanded(
            child: _week(
              (by: _show, id: id, day: _day ?? c.startDay),
              (m, date) => me.isAdmin ? () => _openClass(m) : null,
              admin: me.isAdmin,
            ),
          ),
        ],
      ],
    );
  }

  Widget _week(WeekAsk ask, VoidCallback? Function(Meeting m, DateTime date) open, {bool admin = false}) =>
      WeekList(ask, open: open, admin: admin, onDay: (d) => setState(() => _day = d));

  /// The admin touched a class: this one day, or the time of the whole session.
  Future<void> _openClass(Meeting m) async {
    final to = await showModalBottomSheet<String>(
      context: context,
      isScrollControlled: true,
      builder: (context) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            ListTile(
              title: Text('${m.subject.name}, ${m.section}'),
              subtitle: Text([niceDate(m.forDay), ?m.stateText(m.forDay), ?m.reason].join('. ')),
            ),
            if (m.over)
              const Padding(
                padding: EdgeInsets.symmetric(horizontal: 16),
                child: NoteBox(['This session is completed, so its timetable stays as it is.']),
              )
            else ...[
              ListTile(
                key: const Key('go_day'),
                leading: const Icon(Icons.event_repeat_rounded),
                title: const Text('Move or cancel this day'),
                onTap: () => Navigator.pop(
                  context,
                  '/office/class-control?day=${ymd(m.forDay)}&pick=${Uri.encodeComponent(m.key)}',
                ),
              ),
              ListTile(
                key: const Key('go_times'),
                leading: const Icon(Icons.schedule),
                title: const Text('Change the time or room'),
                subtitle: const Text('For the whole session'),
                onTap: () => Navigator.pop(context, '/admin/classes/${m.offeringId}/times'),
              ),
            ],
            ListTile(
              key: const Key('go_class'),
              leading: const Icon(Icons.school_outlined),
              title: const Text('Open the class'),
              onTap: () => Navigator.pop(context, '/admin/classes/${m.offeringId}'),
            ),
          ],
        ),
      ),
    );
    if (to != null && mounted) context.push(to);
  }
}

/// The page of an employee: the week of this teacher, only to look.
class WeekView extends StatefulWidget {
  const WeekView({super.key, required this.by, required this.id});
  final String by, id;

  @override
  State<WeekView> createState() => _WeekViewState();
}

class _WeekViewState extends State<WeekView> {
  DateTime? _day;

  @override
  Widget build(BuildContext context) =>
      WeekList((by: widget.by, id: widget.id, day: _day), open: (_, _) => null, onDay: (d) => setState(() => _day = d));
}

/// One week with its days, and arrows to the week before and after.
class WeekList extends ConsumerWidget {
  const WeekList(this.ask, {super.key, required this.open, required this.onDay, this.admin = false});
  final WeekAsk ask;
  final VoidCallback? Function(Meeting m, DateTime date) open;
  final ValueChanged<DateTime> onDay; // another week
  final bool admin;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = Soft.of(context);
    final auth = ref.watch(authControllerProvider);
    final me = auth is LoggedIn ? auth.user.id : 0;
    return SoftView(
      provider: weekProvider(ask),
      data: (w) {
        final now = !w.today.isBefore(w.first) && !w.today.isAfter(w.last);
        // the days with something on them, and today
        final days = [
          for (final d in w.days)
            if (w.of(d.date).isNotEmpty || d.holiday != null || ymd(d.date) == ymd(w.today)) d,
        ];
        return RefreshIndicator(
          onRefresh: () => ref.refresh(weekProvider(ask).future),
          child: ListView(
            key: const Key('week_list'),
            padding: const EdgeInsets.fromLTRB(softGap, 4, softGap, softGap),
            children: [
              Arrows(
                what: 'week',
                text: weekText(w),
                onStep: (n) => onDay(addDays(w.first, 7 * n)),
                back: now ? null : 'This week',
                onBack: () => onDay(w.today),
              ),
              if (w.classes.isEmpty && w.noTime.isEmpty) const EmptyNote('No classes in this week.'),
              if (w.classes.isNotEmpty)
                for (final d in days)
                  Padding(
                    padding: const EdgeInsets.only(top: softGap),
                    child: SoftCard(
                      key: Key('week_${ymd(d.date)}'),
                      title: '${ymd(d.date) == ymd(w.today) ? 'Today, ' : ''}${shortDay(d.date)}',
                      sub: d.holiday == null ? null : 'Holiday: ${d.holiday}',
                      children: [
                        for (final (i, m) in w.of(d.date).indexed) ...[
                          if (i > 0) Divider(height: 1, color: s.line),
                          MeetingRow(
                            m,
                            key: Key('meeting_${m.key}_${ymd(d.date)}'),
                            date: d.date,
                            onTap: open(m, d.date),
                            showTeacher:
                                ask.by != 'teacher_id' &&
                                !m.teachers.any(
                                  (t) => '${t.id}' == (ask.by == null ? '$me' : ask.id) && ask.by != 'section_id',
                                ),
                          ),
                        ],
                        if (w.of(d.date).isEmpty)
                          Padding(
                            padding: const EdgeInsets.only(top: 6),
                            child: Text('No classes.', style: s.small),
                          ),
                      ],
                    ),
                  ),
              if (w.noTime.isNotEmpty)
                Padding(
                  padding: const EdgeInsets.only(top: softGap),
                  child: SoftCard(
                    key: const Key('no_time'),
                    title: 'No time yet',
                    sub: admin ? null : 'The college office adds the time.',
                    children: [
                      for (final c in w.noTime)
                        ListTile(
                          key: Key('no_time_${c.offeringId}'),
                          contentPadding: EdgeInsets.zero,
                          title: Text(c.subject),
                          subtitle: Text([c.section, for (final t in c.teachers) t.fullName].join(', ')),
                          trailing: admin ? const Icon(Icons.more_time) : null,
                          onTap: admin ? () => context.push('/admin/classes/${c.offeringId}/times') : null,
                        ),
                    ],
                  ),
                ),
            ],
          ),
        );
      },
    );
  }
}
