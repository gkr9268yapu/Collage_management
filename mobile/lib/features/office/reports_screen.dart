import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/config.dart';
import '../../core/theme.dart';
import '../../data/report_models.dart';
import '../admin/admin_common.dart' show AsyncView;
import 'office_common.dart' show officeRepositoryProvider;
import 'soft.dart';

typedef _Asked = ({int? session, int? program});

final reportProvider = FutureProvider.autoDispose.family<Report, _Asked>(
  (ref, k) => ref.read(officeRepositoryProvider).report(sessionId: k.session, programId: k.program),
);

/// Reports: how many students study, came and left, and where they come from (Stage 13). Only numbers.
class ReportsScreen extends ConsumerStatefulWidget {
  const ReportsScreen({super.key});

  @override
  ConsumerState<ReportsScreen> createState() => _ReportsScreenState();
}

class _ReportsScreenState extends ConsumerState<ReportsScreen> {
  _Asked _asked = (session: null, program: null);
  Report? _last; // stays on the screen while other numbers are on their way

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    final value = ref.watch(reportProvider(_asked));
    if (value case AsyncData(:final value)) _last = value;
    final r = _last;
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
      body: r == null || value.hasError
          ? AsyncView<Report>(
              value: value.hasError ? AsyncError(value.error!, StackTrace.empty) : value,
              data: (_) => const SizedBox(),
              onRetry: () => ref.invalidate(reportProvider(_asked)),
            )
          : Column(
              children: [
                _filters(r),
                SizedBox(
                  height: 3,
                  child: value.isLoading
                      ? LinearProgressIndicator(color: s.blue, backgroundColor: Colors.transparent)
                      : null,
                ),
                Expanded(
                  child: RefreshIndicator(
                    onRefresh: () => ref.refresh(reportProvider(_asked).future).then((_) {}, onError: (_) {}),
                    child: ListView(
                      key: const Key('reports_list'),
                      physics: const AlwaysScrollableScrollPhysics(),
                      padding: const EdgeInsets.fromLTRB(softGap, 9, softGap, 28),
                      children: [
                        _Studying(r),
                        const SizedBox(height: softGap),
                        _OverTime(r),
                        const SizedBox(height: softGap),
                        _Sessions(r),
                        const SizedBox(height: softGap),
                        _Places(r, key: ValueKey('places_${r.programId}')),
                        const SizedBox(height: softGap),
                        _Programs(r, key: ValueKey('programs_${r.programId}')),
                      ],
                    ),
                  ),
                ),
              ],
            ),
    );
  }

  Widget _filters(Report r) => Padding(
    padding: const EdgeInsets.fromLTRB(softGap, 4, softGap, 6),
    child: Row(
      children: [
        Expanded(
          flex: 5,
          child: _Pill(
            key: const Key('choose_program'),
            label: 'Program',
            all: 'All programs',
            options: r.programs,
            chosen: _asked.program,
            onChosen: (id) => setState(() => _asked = (session: _asked.session, program: id)),
          ),
        ),
        if (r.sessions.isNotEmpty) ...[
          const SizedBox(width: 10),
          Expanded(
            flex: 6,
            child: _Pill(
              key: const Key('choose_session'),
              label: 'Session',
              options: r.sessions,
              chosen: _asked.session ?? r.sessionId,
              onChosen: (id) => setState(() => _asked = (session: id, program: _asked.program)),
            ),
          ),
        ],
      ],
    ),
  );
}

/// A filter: shows what is chosen, and opens the list from below.
class _Pill extends StatelessWidget {
  const _Pill({
    super.key,
    required this.label,
    required this.options,
    required this.chosen,
    required this.onChosen,
    this.all,
  });
  final String label;
  final String? all; // the choice "no filter"
  final List<Choice> options;
  final int? chosen;
  final ValueChanged<int?> onChosen;

  Future<void> _open(BuildContext context) async {
    final picked = await showModalBottomSheet<({int? id})>(
      context: context,
      showDragHandle: true,
      isScrollControlled: true,
      constraints: BoxConstraints(maxHeight: MediaQuery.sizeOf(context).height * 0.7),
      builder: (sheet) {
        final s = Soft.of(sheet);
        Widget row(int? id, String name) => ListTile(
          key: Key('choice_$id'),
          contentPadding: const EdgeInsets.symmetric(horizontal: 24),
          title: Text(name, style: s.text.copyWith(fontWeight: id == chosen ? FontWeight.w700 : null)),
          trailing: id == chosen ? Icon(Icons.check_rounded, color: s.blue) : null,
          onTap: () => Navigator.pop(sheet, (id: id)),
        );
        return SafeArea(
          child: ListView(
            shrinkWrap: true,
            padding: const EdgeInsets.only(bottom: 16),
            children: [
              Padding(
                padding: const EdgeInsets.fromLTRB(24, 0, 24, 8),
                child: Text(label, style: s.heading),
              ),
              if (all != null) row(null, all!),
              for (final o in options) row(o.id, o.name),
            ],
          ),
        );
      },
    );
    if (picked != null && picked.id != chosen) onChosen(picked.id);
  }

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    final name = options.where((o) => o.id == chosen).firstOrNull?.name ?? all ?? '';
    return Material(
      color: s.card,
      borderRadius: BorderRadius.circular(16),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: () => _open(context),
        child: Padding(
          padding: const EdgeInsets.fromLTRB(14, 8, 8, 8),
          child: Row(
            children: [
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text(label, style: s.small.copyWith(fontSize: 12, height: 1.3)),
                    SizedBox(
                      height: MediaQuery.textScalerOf(context).scale(20), // both boxes equally high
                      child: FittedBox(
                        alignment: Alignment.centerLeft,
                        fit: BoxFit.scaleDown, // a long name gets a little smaller instead of being cut
                        child: Text(
                          name.replaceFirst(' (now)', ''), // only in the list, to keep the box calm
                          style: s.text.copyWith(fontSize: 14, fontWeight: FontWeight.w700),
                        ),
                      ),
                    ),
                  ],
                ),
              ),
              Icon(Icons.expand_more_rounded, color: s.mute),
            ],
          ),
        ),
      ),
    );
  }
}

String _percent(int n, int all) => all == 0 ? '0%' : '${(n * 100 / all).round()}%';
String _students(int n) => '$n ${n == 1 ? 'student' : 'students'}';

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
                    _percent(n, r.total),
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
                    painter: _LinePainter(n, v, s, DefaultTextStyle.of(context).style),
                  ),
                ),
              ),
              const SizedBox(height: 8),
              Row(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  for (final (i, x) in list.indexed) Expanded(child: _SessionName(x.name, last: i == list.length - 1)),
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

/// The line rises from the bottom while [part] goes from 0 to 1.
class _LinePainter extends CustomPainter {
  const _LinePainter(this.numbers, this.part, this.s, this.style);
  final List<int> numbers;
  final double part;
  final Soft s;
  final TextStyle style;

  @override
  void paint(Canvas canvas, Size size) {
    const top = 28.0; // room for the highest number
    final most = numbers.fold(1, (a, b) => a > b ? a : b);
    final wide = size.width / numbers.length; // the same columns as the names below
    final points = [
      for (final (i, n) in numbers.indexed)
        Offset(wide * (i + 0.5), size.height - (size.height - top) * n / most * part - 1),
    ];
    final thin = Paint()..color = s.line;
    for (final y in [top, (size.height + top) / 2, size.height - 1]) {
      canvas.drawLine(Offset(0, y), Offset(size.width, y), thin);
    }
    final line = Path()..addPolygon(points, false);
    final under = Path.from(line)
      ..lineTo(points.last.dx, size.height - 1)
      ..lineTo(points.first.dx, size.height - 1)
      ..close();
    canvas.drawPath(under, Paint()..color = s.blue.withValues(alpha: 0.13));
    canvas.drawPath(
      line,
      Paint()
        ..color = s.blue
        ..style = PaintingStyle.stroke
        ..strokeWidth = 2.5
        ..strokeJoin = StrokeJoin.round,
    );
    for (final (i, p) in points.indexed) {
      canvas.drawCircle(p, 7, Paint()..color = s.card);
      canvas.drawCircle(p, 4.5, Paint()..color = s.blue);
      final last = i == points.length - 1;
      final text = TextPainter(
        text: TextSpan(
          text: '${numbers[i]}',
          style: style.merge(
            TextStyle(color: s.ink, fontSize: 13, height: 1.2, fontWeight: last ? FontWeight.w700 : FontWeight.w500),
          ),
        ),
        textDirection: TextDirection.ltr,
      )..layout();
      text.paint(canvas, Offset(p.dx - text.width / 2, p.dy - 10 - text.height));
      text.dispose();
    }
  }

  @override
  bool shouldRepaint(_LinePainter old) => old.part != part || old.numbers != numbers || old.s.dark != s.dark;
}

class _SessionName extends StatelessWidget {
  const _SessionName(this.name, {required this.last});
  final String name;
  final bool last;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    return Padding(
      padding: const EdgeInsets.symmetric(horizontal: 2),
      child: Text(
        name,
        textAlign: TextAlign.center,
        maxLines: 3,
        overflow: TextOverflow.ellipsis,
        style: s.small
            .copyWith(fontSize: 11.5, height: 1.25)
            .merge(last ? TextStyle(color: s.ink, fontWeight: FontWeight.w700) : null),
      ),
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
          _SessionName(name, last: last),
        ],
      ),
    );
  }
}

/// The provinces with their students; a touch shows the districts.
class _Places extends StatefulWidget {
  const _Places(this.r, {super.key});
  final Report r;

  @override
  State<_Places> createState() => _PlacesState();
}

class _PlacesState extends State<_Places> {
  String? _open;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    final r = widget.r;
    const title = 'Where students come from';
    final some = [
      for (final p in r.provinces)
        if (p.count > 0) p,
    ];
    if (some.isEmpty) return const SoftCard(title: title, sub: 'Nobody studies here now.', children: []);
    final none = [
      for (final p in r.provinces)
        if (p.count == 0 && p.kind == 'nepal') p.name,
    ];
    final most = some.map((p) => p.count).reduce((a, b) => a > b ? a : b);
    return SoftCard(
      key: const Key('places'),
      title: title,
      sub: 'The permanent address of who studies now. Touch a province to see its districts.',
      children: [
        const SizedBox(height: 14),
        _filledIn(s, r),
        const SizedBox(height: 8),
        for (final p in some)
          SoftFold(
            key: Key('province_${p.name}'),
            open: _open == p.name,
            onTap: () => setState(() => _open = _open == p.name ? null : p.name),
            row: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                _line(s, p.name, p.count, bold: true),
                const SizedBox(height: 7),
                SoftBar(p.count / most, color: s.blue),
              ],
            ),
            inside: Padding(
              padding: const EdgeInsets.fromLTRB(14, 0, 28, 10),
              child: p.kind == 'unknown'
                  ? Text(
                      '${_students(p.count)} without a province in the permanent address. '
                      'The admin can fill it in on the page of the student.',
                      style: s.small,
                    )
                  : Column(
                      children: [
                        for (final d in p.places)
                          if (d.count > 0)
                            Padding(
                              padding: const EdgeInsets.symmetric(vertical: 6),
                              child: Column(
                                crossAxisAlignment: CrossAxisAlignment.stretch,
                                children: [
                                  _line(s, d.name, d.count),
                                  const SizedBox(height: 5),
                                  SoftBar(d.count / p.count, color: s.paleBlue, height: 6),
                                ],
                              ),
                            ),
                      ],
                    ),
            ),
          ),
        if (none.isNotEmpty)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Text('Nobody from ${none.join(', ')}.', style: s.small),
          ),
      ],
    );
  }

  /// How much of the addresses the office has written down.
  Widget _filledIn(Soft s, Report r) => Container(
    key: const Key('address_filled'),
    padding: const EdgeInsets.fromLTRB(14, 12, 14, 14),
    decoration: BoxDecoration(color: s.track.withValues(alpha: 0.55), borderRadius: BorderRadius.circular(16)),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            Expanded(child: Text('Address filled in', style: s.text)),
            Text(_percent(r.withAddress, r.total), style: s.heading),
          ],
        ),
        const SizedBox(height: 8),
        SoftBar(r.withAddress / r.total, color: s.blue),
        const SizedBox(height: 8),
        Text('${r.withAddress} of ${_students(r.total)}', style: s.small),
      ],
    ),
  );

  Widget _line(Soft s, String name, int n, {bool bold = false}) => Row(
    children: [
      Expanded(
        child: Text(name, style: s.text.copyWith(fontSize: bold ? 15 : 14)),
      ),
      const SizedBox(width: 8),
      Text(
        '$n',
        style: s.text.copyWith(fontSize: bold ? 15 : 14, fontWeight: bold ? FontWeight.w700 : null),
      ),
    ],
  );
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
