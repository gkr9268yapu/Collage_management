/// Reports, the tab Admission: from the first question to the login, only numbers (Stage 14). The same cards as on the
/// website, one below the other. Blue is who asked, green who enrolled.
library;

import 'package:material_ui/material_ui.dart';

import '../../data/report_models.dart';
import 'report_parts.dart';
import 'soft.dart';

const _why = {
  'other_college': 'Goes to another college',
  'too_expensive': 'Too expensive',
  'too_far': 'Too far away',
  'other': 'Another reason',
};

extension on Soft {
  Color get enrolled => dark ? const Color(0xFF4FC08A) : const Color(0xFF1D8A55);
}

String _people(int n) => '$n ${n == 1 ? 'person' : 'people'}';

List<Widget> admissionCards(AdmissionReport r) {
  if (r.bySession.isEmpty && r.noSession == 0) {
    return const [
      SoftCard(title: 'Nobody has asked yet', sub: 'The charts fill up as Inquiry and Admission work.', children: []),
    ];
  }
  return [
    _Four(r),
    _AskedAndEnrolled(r.bySession),
    _Who(r),
    _WaitingNow(r),
    _ByProgram(r),
    PlacesCard(
      key: ValueKey('from_${r.programId}_${r.sessionId}'),
      provinces: r.provinces,
      total: r.now?.asked ?? 0,
      title: 'Where they come from',
      sub: 'The permanent address of who asked. Touch a province to see its districts.',
      none: 'Nobody has asked for this session.',
      unit: _people,
      fix: 'Inquiry can fill it in.',
    ),
    _WhyNot(r),
  ];
}

/// Asked, applied, accepted, enrolled: four numbers with the sessions before.
class _Four extends StatelessWidget {
  const _Four(this.r);
  final AdmissionReport r;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context), now = r.now;
    final cards = [
      _card(s, 'Asked', Icons.forum_rounded, (x) => x.asked, now == null ? 'No session yet' : 'For ${now.name}'),
      _card(s, 'Applied', Icons.description_rounded, (x) => x.applied, _of(now?.applied, now?.asked, 'who asked')),
      _card(s, 'Accepted', Icons.task_alt_rounded, (x) => x.accepted, _of(now?.accepted, now?.applied, 'who applied')),
      _card(
        s,
        'Enrolled',
        Icons.school_rounded,
        (x) => x.enrolled,
        _of(now?.enrolled, now?.accepted, 'who was accepted'),
        color: s.enrolled,
      ),
    ];
    Widget pair(Widget a, Widget b) => IntrinsicHeight(
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Expanded(child: a),
          const SizedBox(width: softGap),
          Expanded(child: b),
        ],
      ),
    );
    return Column(
      key: const Key('four_steps'),
      children: [
        pair(cards[0], cards[1]),
        const SizedBox(height: softGap),
        pair(cards[2], cards[3]),
      ],
    );
  }

  static String _of(int? n, int? all, String who) => '${percentOf(n ?? 0, all ?? 0)} of $who';

  Widget _card(Soft s, String name, IconData icon, int Function(Steps x) of, String sub, {Color? color}) {
    final strong = color ?? s.blue, now = r.now;
    final list = r.bySession;
    final most = list.map(of).fold(1, (a, b) => a > b ? a : b);
    return SoftCard(
      key: Key('step_$name'),
      children: [
        Row(
          children: [
            Container(
              width: 32,
              height: 32,
              decoration: BoxDecoration(color: strong.withValues(alpha: 0.14), shape: BoxShape.circle),
              child: Icon(icon, size: 18, color: strong),
            ),
            const SizedBox(width: 8),
            Expanded(
              child: FittedBox(
                fit: BoxFit.scaleDown,
                alignment: Alignment.centerLeft,
                child: Text(name, style: s.heading.copyWith(fontSize: 15)),
              ),
            ),
          ],
        ),
        const SizedBox(height: 8),
        Text(
          '${now == null ? 0 : of(now)}',
          style: TextStyle(color: s.ink, fontSize: 34, height: 1.2, fontWeight: FontWeight.w700),
        ),
        if (list.length > 1) ...[
          const SizedBox(height: 6),
          Semantics(
            container: true,
            label: [for (final x in list) '${x.name}: ${of(x)}'].join(', '),
            child: ExcludeSemantics(
              child: SizedBox(
                height: 40,
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.end,
                  children: [
                    for (final (i, x) in list.indexed) ...[
                      if (i > 0) const SizedBox(width: 5),
                      Expanded(
                        child: Container(
                          height: 3 + 37 * of(x) / most,
                          decoration: BoxDecoration(
                            color: x == now ? strong : strong.withValues(alpha: s.dark ? 0.42 : 0.3),
                            borderRadius: BorderRadius.circular(4),
                          ),
                        ),
                      ),
                    ],
                  ],
                ),
              ),
            ),
          ),
        ],
        const SizedBox(height: 8),
        Text(sub, style: s.small),
      ],
    );
  }
}

/// Two lines: the numbers stand above the blue and below the green points.
class _AskedAndEnrolled extends StatelessWidget {
  const _AskedAndEnrolled(this.list);
  final List<Steps> list;

  @override
  Widget build(BuildContext context) {
    const title = 'Asked and enrolled over time';
    if (list.isEmpty) return const SoftCard(title: title, sub: 'No session has started yet.', children: []);
    final s = Soft.of(context);
    Widget key(Color color, String name) => Row(
      mainAxisSize: MainAxisSize.min,
      children: [
        Container(
          width: 10,
          height: 10,
          decoration: BoxDecoration(color: color, borderRadius: BorderRadius.circular(3)),
        ),
        const SizedBox(width: 7),
        Text(name, style: s.small),
      ],
    );
    return SoftCard(
      key: const Key('asked_enrolled'),
      title: title,
      children: [
        const SizedBox(height: 8),
        Wrap(spacing: 18, children: [key(s.blue, 'Asked'), key(s.enrolled, 'Enrolled')]),
        const SizedBox(height: 10),
        Semantics(
          container: true,
          label: [for (final x in list) '${x.name}: ${x.asked} asked, ${x.enrolled} enrolled'].join('. '),
          excludeSemantics: true,
          child: Column(
            children: [
              SizedBox(
                height: 180,
                child: TweenAnimationBuilder<double>(
                  tween: Tween(begin: 0, end: 1),
                  duration: s.move,
                  curve: Curves.easeOutCubic,
                  builder: (context, v, _) => CustomPaint(
                    size: Size.infinite,
                    painter: LinePainter(
                      [
                        (numbers: [for (final x in list) x.asked], color: s.blue, below: false),
                        (numbers: [for (final x in list) x.enrolled], color: s.enrolled, below: true),
                      ],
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
      ],
    );
  }
}

class _Who extends StatelessWidget {
  const _Who(this.r);
  final AdmissionReport r;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    final who = [
      ('Women', r.women, const Color(0xFFFFB067)),
      ('Men', r.men, s.blue),
      if (r.other > 0) ('Other', r.other, const Color(0xFF9FD8FF)),
      if (r.unknown > 0) ('Not filled in', r.unknown, s.mute.withValues(alpha: 0.45)),
    ];
    final all = who.fold(0, (n, w) => n + w.$2);
    return SoftCard(
      key: const Key('who_asked'),
      title: 'Women and men',
      sub: 'Everybody who asked: $all',
      children: [
        const SizedBox(height: 14),
        if (all > 0)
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
        const SizedBox(height: 8),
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
                Expanded(child: Text(name, style: s.text)),
                Text('$n', style: s.text.copyWith(fontWeight: FontWeight.w700)),
                SizedBox(
                  width: 50,
                  child: Text(percentOf(n, all), textAlign: TextAlign.end, style: s.small),
                ),
              ],
            ),
          ),
      ],
    );
  }
}

class _WaitingNow extends StatelessWidget {
  const _WaitingNow(this.r);
  final AdmissionReport r;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    return SoftCard(
      key: const Key('waiting_now'),
      title: 'Waiting now',
      sub: 'Who has to do the next step, all sessions',
      children: [
        const SizedBox(height: 8),
        for (final (name, who, icon, n) in [
          ('Calls for today', 'Inquiry', Icons.call_rounded, r.calls),
          ('Applications to check', 'Admission', Icons.description_rounded, r.applications),
          ('No section yet', 'Admin', Icons.groups_rounded, r.noSection),
          ('No login yet', 'Enrollment', Icons.login_rounded, r.noLogin),
        ])
          Padding(
            padding: const EdgeInsets.symmetric(vertical: 7),
            child: Row(
              children: [
                Container(
                  width: 36,
                  height: 36,
                  decoration: BoxDecoration(color: s.blue.withValues(alpha: 0.12), shape: BoxShape.circle),
                  child: Icon(icon, size: 19, color: s.blue),
                ),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text(name, style: s.text),
                      Text(who, style: s.small),
                    ],
                  ),
                ),
                Text('$n', style: s.heading.copyWith(fontSize: 19)),
              ],
            ),
          ),
      ],
    );
  }
}

/// Every program: its four numbers, and the share of who asked that enrolled.
class _ByProgram extends StatelessWidget {
  const _ByProgram(this.r);
  final AdmissionReport r;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context), list = r.byProgram;
    int sum(int Function(Steps p) of) => list.fold(0, (n, p) => n + of(p));
    return SoftCard(
      key: const Key('asked_by_program'),
      title: 'By program',
      sub: list.isEmpty ? 'No programs yet.' : 'The share is of all who asked.',
      children: [
        for (final (i, p) in list.indexed) ...[if (i > 0) Divider(height: 1, color: s.line), _row(s, p.code, p)],
        if (list.length > 1) ...[
          Divider(height: 1, color: s.line),
          _row(
            s,
            'All',
            Steps(
              0,
              '',
              '',
              sum((p) => p.asked),
              sum((p) => p.applied),
              sum((p) => p.accepted),
              sum((p) => p.enrolled),
            ),
          ),
        ],
        if (r.noSession > 0)
          Padding(
            padding: const EdgeInsets.only(top: 6),
            child: Text(
              '${r.noSession} more ${r.noSession == 1 ? 'person' : 'people'} asked without choosing a session.',
              style: s.small,
            ),
          ),
      ],
    );
  }

  Widget _row(Soft s, String name, Steps p) => Padding(
    padding: const EdgeInsets.symmetric(vertical: 12),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            Expanded(
              child: Text(name, style: s.text.copyWith(fontWeight: FontWeight.w700)),
            ),
            Text('${percentOf(p.enrolled, p.asked)} enrolled', style: s.text.copyWith(fontSize: 14)),
          ],
        ),
        const SizedBox(height: 7),
        SoftBar(p.asked == 0 ? 0 : p.enrolled / p.asked, color: s.enrolled),
        const SizedBox(height: 8),
        Row(
          children: [
            for (final (what, n) in [
              ('Asked', p.asked),
              ('Applied', p.applied),
              ('Accepted', p.accepted),
              ('Enrolled', p.enrolled),
            ])
              Expanded(
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    Text('$n', style: s.text.copyWith(fontWeight: FontWeight.w700)),
                    FittedBox(
                      fit: BoxFit.scaleDown,
                      child: Text(what, style: s.small.copyWith(fontSize: 12)),
                    ),
                  ],
                ),
              ),
          ],
        ),
      ],
    ),
  );
}

class _WhyNot extends StatelessWidget {
  const _WhyNot(this.r);
  final AdmissionReport r;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    final all = r.notComing.fold(0, (n, w) => n + w.count), asked = r.byProgram.fold(0, (n, p) => n + p.asked);
    final most = r.notComing.fold(1, (n, w) => n > w.count ? n : w.count);
    return SoftCard(
      key: const Key('why_not'),
      title: 'Why some did not come',
      sub: all == 0 ? 'Nobody said no yet.' : '$all of the $asked said no',
      children: [
        if (all > 0) const SizedBox(height: 6),
        if (all > 0)
          for (final w in r.notComing)
            Padding(
              padding: const EdgeInsets.symmetric(vertical: 7),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  Row(
                    children: [
                      Expanded(child: Text(_why[w.name] ?? w.name, style: s.text)),
                      Text('${w.count}', style: s.text.copyWith(fontWeight: FontWeight.w700)),
                      SizedBox(
                        width: 50,
                        child: Text(percentOf(w.count, all), textAlign: TextAlign.end, style: s.small),
                      ),
                    ],
                  ),
                  const SizedBox(height: 6),
                  SoftBar(w.count / most, color: s.blue),
                ],
              ),
            ),
      ],
    );
  }
}
