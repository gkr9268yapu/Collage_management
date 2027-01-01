import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/config.dart';
import '../../core/theme.dart';
import '../../data/admin_models.dart' show SessionStatus;
import '../../data/report_models.dart';
import '../../data/resource_models.dart' show MaterialReport;
import '../admin/admin_common.dart' show AsyncView;
import '../attendance/attendance_providers.dart' show visibleSessionsProvider;
import '../auth/auth_controller.dart';
import 'admission_report.dart';
import 'material_report.dart';
import 'office_common.dart' show officeRepositoryProvider;
import 'report_parts.dart';
import 'soft.dart';

typedef _Asked = ({int? session, int? program});

final reportProvider = FutureProvider.autoDispose.family<Report, _Asked>(
  (ref, k) => ref.read(officeRepositoryProvider).report(sessionId: k.session, programId: k.program),
);

final admissionProvider = FutureProvider.autoDispose.family<AdmissionReport, _Asked>(
  (ref, k) => ref.read(officeRepositoryProvider).admissionReport(sessionId: k.session, programId: k.program),
);

/// Reports, only numbers. Students: how many study, came and left, and where they come from (Stage 13).
/// Admission: from the first question to the login (Stage 14). Study material: what the teachers put in and the
/// students open (Stage 19); it has names of teachers, so only the admin and the founder have this tab.
class ReportsScreen extends ConsumerStatefulWidget {
  const ReportsScreen({super.key});

  @override
  ConsumerState<ReportsScreen> createState() => _ReportsScreenState();
}

enum _Tab { students, admission, material }

class _ReportsScreenState extends ConsumerState<ReportsScreen> {
  _Tab _tab = _Tab.students;
  int? _program; // the same on both tabs
  int? _students, _asked, _taught; // the session of each tab: Admission also has sessions that have not started

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    final auth = ref.watch(authControllerProvider);
    final named = auth is LoggedIn && (auth.user.isAdmin || auth.user.isFounder);
    return Scaffold(
      backgroundColor: s.page,
      appBar: AppBar(
        backgroundColor: s.page,
        surfaceTintColor: Colors.transparent,
        scrolledUnderElevation: 0,
        title: Text(
          'Reports',
          style: TextStyle(color: s.ink, fontWeight: FontWeight.w700),
        ),
      ),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(softGap, 0, softGap, 10),
            child: SizedBox(
              width: double.infinity,
              child: SegmentedButton<_Tab>(
                key: const Key('report_tabs'),
                showSelectedIcon: false,
                segments: [
                  const ButtonSegment(value: _Tab.students, label: Text('Students')),
                  const ButtonSegment(value: _Tab.admission, label: Text('Admission')),
                  if (named) const ButtonSegment(value: _Tab.material, label: Text('Material')),
                ],
                selected: {_tab},
                onSelectionChanged: (v) => setState(() => _tab = v.single),
              ),
            ),
          ),
          Expanded(
            child: switch (_tab) {
              _Tab.students => _studentsTab(),
              _Tab.admission => _admissionTab(),
              _Tab.material => _materialTab(),
            },
          ),
        ],
      ),
    );
  }

  Widget _studentsTab() => _Numbers<Report>(
    key: const ValueKey('students'),
    provider: reportProvider((session: _students, program: _program)),
    choices: (r) => (sessions: r.sessions, session: _students ?? r.sessionId, programs: r.programs),
    program: _program,
    onProgram: (id) => setState(() => _program = id),
    onSession: (id) => setState(() => _students = id),
    cards: (r) => [
      _Studying(r),
      _OverTime(r),
      _Sessions(r),
      PlacesCard(
        key: ValueKey('places_${r.programId}'),
        provinces: r.provinces,
        total: r.total,
        title: 'Where students come from',
        sub: 'The permanent address of who studies now. Touch a province to see its districts.',
        none: 'Nobody studies here now.',
        unit: studentsText,
        fix: 'The admin can fill it in on the page of the student.',
      ),
      _Programs(r, key: ValueKey('programs_${r.programId}')),
    ],
  );

  Widget _admissionTab() => _Numbers<AdmissionReport>(
    key: const ValueKey('admission'),
    provider: admissionProvider((session: _asked, program: _program)),
    choices: (r) => (sessions: r.sessions, session: _asked ?? r.sessionId, programs: r.programs),
    program: _program,
    onProgram: (id) => setState(() => _program = id),
    onSession: (id) => setState(() => _asked = id),
    cards: admissionCards,
  );

  Widget _materialTab() {
    final began = [
      for (final s in ref.watch(visibleSessionsProvider).value ?? const [])
        if (s.status != SessionStatus.planned)
          (id: s.id as int, name: '${s.name}${s.status == SessionStatus.current ? ' (now)' : ''}'),
    ];
    return _Numbers<MaterialReport>(
      key: const ValueKey('material'),
      provider: materialProvider(_taught),
      choices: (r) => (sessions: began, session: _taught ?? r.sessionId, programs: const []),
      program: null,
      onProgram: (_) {},
      onSession: (id) => setState(() => _taught = id),
      cards: materialCards,
    );
  }
}

/// The filters and the cards of one tab. The last numbers stay on the screen while others are on their way.
class _Numbers<T> extends ConsumerStatefulWidget {
  const _Numbers({
    super.key,
    required this.provider,
    required this.choices,
    required this.program,
    required this.onProgram,
    required this.onSession,
    required this.cards,
  });
  final FutureProvider<T> provider;
  final ({List<Choice> sessions, int? session, List<Choice> programs}) Function(T r) choices;
  final int? program;
  final ValueChanged<int?> onProgram;
  final ValueChanged<int?> onSession;
  final List<Widget> Function(T r) cards;

  @override
  ConsumerState<_Numbers<T>> createState() => _NumbersState<T>();
}

class _NumbersState<T> extends ConsumerState<_Numbers<T>> {
  T? _last;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    final value = ref.watch(widget.provider);
    if (value case AsyncData(:final value)) _last = value;
    final r = _last;
    if (r == null || value.hasError) {
      return AsyncView<T>(
        value: value.hasError ? AsyncError(value.error!, StackTrace.empty) : value,
        data: (_) => const SizedBox(),
        onRetry: () => ref.invalidate(widget.provider),
      );
    }
    final cards = widget.cards(r);
    return Column(
      children: [
        _filters(r),
        SizedBox(
          height: 3,
          child: value.isLoading ? LinearProgressIndicator(color: s.blue, backgroundColor: Colors.transparent) : null,
        ),
        Expanded(
          child: RefreshIndicator(
            onRefresh: () => ref.refresh(widget.provider.future).then((_) {}, onError: (_) {}),
            child: ListView.separated(
              key: const Key('reports_list'),
              physics: const AlwaysScrollableScrollPhysics(),
              padding: const EdgeInsets.fromLTRB(softGap, 9, softGap, 28),
              itemCount: cards.length,
              separatorBuilder: (_, _) => const SizedBox(height: softGap),
              itemBuilder: (_, i) => cards[i],
            ),
          ),
        ),
      ],
    );
  }

  Widget _filters(T r) {
    final c = widget.choices(r);
    return Padding(
      padding: const EdgeInsets.fromLTRB(softGap, 0, softGap, 6),
      child: Row(
        children: [
          if (c.programs.isNotEmpty) ...[
            Expanded(
              flex: 5,
              child: ReportPill(
                key: const Key('choose_program'),
                label: 'Program',
                all: 'All programs',
                options: c.programs,
                chosen: widget.program,
                onChosen: widget.onProgram,
              ),
            ),
            if (c.sessions.isNotEmpty) const SizedBox(width: 10),
          ],
          if (c.sessions.isNotEmpty)
            Expanded(
              flex: 6,
              child: ReportPill(
                key: const Key('choose_session'),
                label: 'Session',
                options: c.sessions,
                chosen: c.session,
                onChosen: widget.onSession,
              ),
            ),
        ],
      ),
    );
  }
}

/// Who studies today: the blue card.
class _Studying extends StatelessWidget {
  const _Studying(this.r);
  final Report r;

  @override
  Widget build(BuildContext context) {
    const soft = Color(0xFFE3EBFB);
    final s = Soft.of(context);
    final who = [
      ('Women', r.women, const Color(0xFFFFB067)),
      ('Men', r.men, Colors.white),
      if (r.other > 0) ('Other', r.other, const Color(0xFF9FD8FF)),
      if (r.unknown > 0) ('Not filled in', r.unknown, Colors.white38),
    ];
    return SoftCard(
      key: const Key('studying_now'),
      color: cardBlue(collegeColor),
      title: 'Studying now',
      children: [
        TweenAnimationBuilder<int>(
          tween: IntTween(begin: 0, end: r.total),
          duration: s.move,
          curve: Curves.easeOutCubic,
          builder: (_, v, _) => Text(
            '$v',
            semanticsLabel: '${r.total}',
            style: const TextStyle(color: Colors.white, fontSize: 52, height: 1.2, fontWeight: FontWeight.w700),
          ),
        ),
        const SizedBox(height: 10),
        if (r.total > 0) ...[
          ExcludeSemantics(
            child: ClipRRect(
              borderRadius: BorderRadius.circular(10),
              child: Row(
                children: [
                  for (final (i, w) in who.where((w) => w.$2 > 0).indexed) ...[
                    if (i > 0) const SizedBox(width: 3),
                    Expanded(
                      flex: w.$2,
                      child: Container(height: 10, color: w.$3),
                    ),
                  ],
                ],
              ),
            ),
          ),
          const SizedBox(height: 14),
        ],
        for (final (name, n, color) in who)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 4),
            child: Row(
              children: [
                Container(
                  width: 10,
                  height: 10,
                  decoration: BoxDecoration(color: color, borderRadius: BorderRadius.circular(3)),
                ),
                const SizedBox(width: 10),
                Expanded(
                  child: Text(name, style: const TextStyle(color: Colors.white, fontSize: 15)),
                ),
                Text(
                  '$n',
                  style: const TextStyle(color: Colors.white, fontSize: 15, fontWeight: FontWeight.w700),
                ),
                SizedBox(
                  width: 50,
                  child: Text(
                    percentOf(n, r.total),
                    textAlign: TextAlign.end,
                    style: const TextStyle(color: soft, fontSize: 14),
                  ),
                ),
              ],
            ),
          ),
        if (r.onBreak > 0)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Text('${r.onBreak} more on a study break.', style: s.small.copyWith(color: soft)),
          ),
        if (r.noClass > 0)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Text(
              r.noClass == 1
                  ? '1 is not in a class yet, and is not counted as added.'
                  : '${r.noClass} are not in a class yet, and are not counted as added.',
              style: s.small.copyWith(color: soft),
            ),
          ),
      ],
    );
  }
}

/// How many studied at the end of each session: a line.
class _OverTime extends StatelessWidget {
  const _OverTime(this.r);
  final Report r;

  @override
  Widget build(BuildContext context) {
    final list = r.bySession;
    const title = 'Students over time';
    if (list.isEmpty) return const SoftCard(title: title, sub: 'No session has started yet.', children: []);
    final s = Soft.of(context);
    final n = [for (final x in list) x.studying];
    final d = n.last - (n.length > 1 ? n[n.length - 2] : n.last);
    return SoftCard(
      key: const Key('over_time'),
      title: title,
      sub: 'Studying at the end of each session${r.noClass > 0 ? ' (${r.noClass} more not in a class yet)' : ''}',
      children: [
        const SizedBox(height: 16),
        Semantics(
          container: true,
          label: [for (final x in list) '${x.name}: ${x.studying}'].join(', '),
          excludeSemantics: true,
          child: Column(
            children: [
              SizedBox(
                height: 150,
                child: TweenAnimationBuilder<double>(
                  tween: Tween(begin: 0, end: 1),
                  duration: s.move,
                  curve: Curves.easeOutCubic,
                  builder: (context, v, _) => CustomPaint(
                    size: Size.infinite,
                    painter: LinePainter(
                      [(numbers: n, color: s.blue, below: false)],
                      v,
                      s,
                      DefaultTextStyle.of(context).style,
                    ),
                  ),
                ),
              ),
              const SizedBox(height: 8),
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  for (final (i, x) in list.indexed) Expanded(child: SessionLabel(x.name, last: i == list.length - 1)),
                ],
              ),
            ],
          ),
        ),
        const SizedBox(height: 12),
        Text(
          n.length == 1
              ? 'From the second session on, a line shows the change.'
              : d == 0
              ? 'Same as the session before.'
              : '${d.abs()} ${d > 0 ? 'more' : 'fewer'} than the session before.',
          style: s.small,
        ),
      ],
    );
  }
}

/// Added, dropped out and passed out: three numbers of the chosen session. A touch shows the sessions before it.
class _Sessions extends StatefulWidget {
  const _Sessions(this.r);
  final Report r;

  @override
  State<_Sessions> createState() => _SessionsState();
}

class _SessionsState extends State<_Sessions> {
  static final _what = <(String, int Function(SessionCounts))>[
    ('Added', (x) => x.added),
    ('Dropped out', (x) => x.droppedOut),
    ('Passed out', (x) => x.passedOut),
  ];
  int _chosen = 0;

  @override
  Widget build(BuildContext context) {
    final list = widget.r.bySession;
    if (list.isEmpty) {
      return const SoftCard(title: 'Came and left', sub: 'No session has started yet.', children: []);
    }
    final s = Soft.of(context);
    final numberOf = _what[_chosen].$2;
    final most = list.map(numberOf).fold(1, (a, b) => a > b ? a : b);
    return SoftCard(
      key: const Key('came_and_left'),
      title: 'Came and left',
      sub: 'In ${list.last.name}',
      children: [
        const SizedBox(height: 14),
        IntrinsicHeight(
          child: Row(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              for (final (i, w) in _what.indexed) ...[
                if (i > 0) const SizedBox(width: 8),
                Expanded(child: _choice(s, i, w.$1, w.$2(list.last))),
              ],
            ],
          ),
        ),
        const SizedBox(height: 20),
        Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            for (final (i, x) in list.indexed)
              Expanded(child: _bar(s, x.name, numberOf(x), most, last: i == list.length - 1)),
          ],
        ),
      ],
    );
  }

  Widget _choice(Soft s, int i, String name, int n) {
    final on = i == _chosen;
    return Semantics(
      button: true,
      selected: on,
      child: AnimatedContainer(
        duration: s.open,
        decoration: BoxDecoration(color: on ? s.blue : s.track, borderRadius: BorderRadius.circular(16)),
        child: InkWell(
          key: Key('show_$i'),
          borderRadius: BorderRadius.circular(16),
          onTap: () => setState(() => _chosen = i),
          child: Padding(
            padding: const EdgeInsets.fromLTRB(12, 10, 8, 10),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(
                  '$n',
                  style: TextStyle(
                    color: on ? _onBlue(s) : s.ink,
                    fontSize: 24,
                    height: 1.2,
                    fontWeight: FontWeight.w700,
                  ),
                ),
                const SizedBox(height: 2),
                Text(name, style: s.small.copyWith(color: on ? _onBlue(s) : s.mute, height: 1.2)),
              ],
            ),
          ),
        ),
      ),
    );
  }

  static Color _onBlue(Soft s) => s.dark ? const Color(0xFF0D1422) : Colors.white;

  Widget _bar(Soft s, String name, int n, int most, {required bool last}) {
    final strong = TextStyle(color: s.ink, fontWeight: FontWeight.w700);
    return Semantics(
      container: true,
      label: '$name: $n',
      excludeSemantics: true,
      child: Column(
        children: [
          SizedBox(
            height: 132,
            child: Column(
              mainAxisAlignment: MainAxisAlignment.end,
              children: [
                Text('$n', textScaler: TextScaler.noScaling, style: s.small.merge(last ? strong : null)),
                const SizedBox(height: 4),
                TweenAnimationBuilder<double>(
                  tween: Tween(begin: 0, end: n / most),
                  duration: s.move,
                  curve: Curves.easeOutCubic,
                  builder: (_, v, _) => Container(
                    width: 26,
                    height: 104 * v,
                    decoration: BoxDecoration(
                      color: last ? s.blue : s.paleBlue,
                      borderRadius: const BorderRadius.vertical(top: Radius.circular(8)),
                    ),
                  ),
                ),
              ],
            ),
          ),
          Container(height: 1, color: s.line),
          const SizedBox(height: 8),
          SessionLabel(name, last: last),
        ],
      ),
    );
  }
}

/// Every program with its number of students; a touch shows its sections.
class _Programs extends StatefulWidget {
  const _Programs(this.r, {super.key});
  final Report r;

  @override
  State<_Programs> createState() => _ProgramsState();
}

class _ProgramsState extends State<_Programs> {
  late final _open = {if (widget.r.byProgram.length == 1) widget.r.byProgram.single.id};

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    final programs = widget.r.byProgram;
    const title = 'Programs and sections';
    if (programs.isEmpty) return const SoftCard(title: title, sub: 'No programs yet.', children: []);
    final session = widget.r.bySession.lastOrNull?.name;
    return SoftCard(
      key: const Key('programs'),
      title: title,
      sub: 'Studying is today.${session == null ? '' : ' The other numbers are of $session.'}',
      children: [
        const SizedBox(height: 6),
        for (final (i, p) in programs.indexed) ...[
          if (i > 0) Divider(height: 1, color: s.line),
          SoftFold(
            key: Key('program_${p.id}'),
            open: _open.contains(p.id),
            onTap: () => setState(() => _open.remove(p.id) || _open.add(p.id)),
            row: Row(
              children: [
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(p.code, style: s.text.copyWith(fontWeight: FontWeight.w700)),
                      Text(p.name, style: s.small),
                    ],
                  ),
                ),
                const SizedBox(width: 10),
                Text('${p.numbers.first}', style: s.heading.copyWith(fontSize: 18)),
              ],
            ),
            inside: _table(s, p),
          ),
        ],
      ],
    );
  }

  Widget _table(Soft s, ProgramCounts p) {
    TableRow row(String name, List<Object> cells, {TextStyle? style, bool line = true}) => TableRow(
      decoration: line
          ? BoxDecoration(
              border: Border(top: BorderSide(color: s.line)),
            )
          : null,
      children: [
        for (final (i, c) in [name, ...cells].indexed)
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 8, horizontal: 2),
            child: Text(
              '$c',
              textAlign: i == 0 ? TextAlign.start : TextAlign.end,
              style: style ?? s.text.copyWith(fontSize: 14),
            ),
          ),
      ],
    );
    return Container(
      margin: const EdgeInsets.only(bottom: 12),
      padding: const EdgeInsets.symmetric(horizontal: 12, vertical: 4),
      decoration: BoxDecoration(color: s.track.withValues(alpha: 0.55), borderRadius: BorderRadius.circular(14)),
      child: Table(
        columnWidths: const {0: FlexColumnWidth(1.35)},
        defaultVerticalAlignment: TableCellVerticalAlignment.middle,
        children: [
          row(
            'Section',
            const ['Study', 'Added', 'Drop out', 'Pass out'],
            style: s.small.copyWith(fontSize: 12, height: 1.2),
            line: false,
          ),
          for (final x in p.sections) row(x.name ?? 'None yet', x.numbers),
          if (p.sections.length > 1)
            row('All', p.numbers, style: s.text.copyWith(fontSize: 14, fontWeight: FontWeight.w700)),
        ],
      ),
    );
  }
}
