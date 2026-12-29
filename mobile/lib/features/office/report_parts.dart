/// The pieces that both tabs of the page Reports are made of: the filters, the lines and the places.
library;

import 'package:material_ui/material_ui.dart';

import '../../data/report_models.dart';
import 'soft.dart';

/// A filter: shows what is chosen, and opens the list from below.
class ReportPill extends StatelessWidget {
  const ReportPill({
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

/// "18%"
String percentOf(int n, int all) => all == 0 ? '0%' : '${(n * 100 / all).round()}%';
String studentsText(int n) => '$n ${n == 1 ? 'student' : 'students'}';

/// One line of a chart. [below]: its numbers stand under the points, so that two lines never cross a number.
typedef ReportLine = ({List<int> numbers, Color color, bool below});

/// The lines rise from the bottom while [part] goes from 0 to 1.
class LinePainter extends CustomPainter {
  const LinePainter(this.lines, this.part, this.s, this.style);
  final List<ReportLine> lines;
  final double part;
  final Soft s;
  final TextStyle style;

  @override
  void paint(Canvas canvas, Size size) {
    const top = 28.0; // room for the highest number
    final bottom = size.height - (lines.any((l) => l.below) ? 24 : 1); // and for the lowest one
    final most = [for (final l in lines) ...l.numbers].fold(1, (a, b) => a > b ? a : b);
    final thin = Paint()..color = s.line;
    for (final y in [top, (bottom + top) / 2, bottom]) {
      canvas.drawLine(Offset(0, y), Offset(size.width, y), thin);
    }
    for (final (nr, l) in lines.indexed) {
      final wide = size.width / l.numbers.length; // the same columns as the names below
      final points = [
        for (final (i, n) in l.numbers.indexed) Offset(wide * (i + 0.5), bottom - (bottom - top) * n / most * part),
      ];
      final line = Path()..addPolygon(points, false);
      if (nr == 0) {
        final under = Path.from(line)
          ..lineTo(points.last.dx, bottom)
          ..lineTo(points.first.dx, bottom)
          ..close();
        canvas.drawPath(under, Paint()..color = l.color.withValues(alpha: 0.13));
      }
      canvas.drawPath(
        line,
        Paint()
          ..color = l.color
          ..style = PaintingStyle.stroke
          ..strokeWidth = 2.5
          ..strokeJoin = StrokeJoin.round,
      );
      for (final (i, p) in points.indexed) {
        canvas.drawCircle(p, 7, Paint()..color = s.card);
        canvas.drawCircle(p, 4.5, Paint()..color = l.color);
        final last = i == points.length - 1;
        final text = TextPainter(
          text: TextSpan(
            text: '${l.numbers[i]}',
            style: style.merge(
              TextStyle(color: s.ink, fontSize: 13, height: 1.2, fontWeight: last ? FontWeight.w700 : FontWeight.w500),
            ),
          ),
          textDirection: TextDirection.ltr,
        )..layout();
        text.paint(canvas, Offset(p.dx - text.width / 2, l.below ? p.dy + 8 : p.dy - 10 - text.height));
        text.dispose();
      }
    }
  }

  @override
  bool shouldRepaint(LinePainter old) => old.part != part || old.lines != lines || old.s.dark != s.dark;
}

/// The name of a session under its column.
class SessionLabel extends StatelessWidget {
  const SessionLabel(this.name, {super.key, required this.last});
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

/// The provinces with their students; a touch shows the districts.
class PlacesCard extends StatefulWidget {
  const PlacesCard({
    super.key,
    required this.provinces,
    required this.total,
    required this.title,
    required this.sub,
    required this.none,
    required this.unit,
    required this.fix,
  });
  final List<Province> provinces;
  final int total;
  final String title;
  final String sub;
  final String none; // when there is nobody
  final String Function(int n) unit; // "3 students"
  final String fix; // who can fill in a missing address

  @override
  State<PlacesCard> createState() => _PlacesState();
}

class _PlacesState extends State<PlacesCard> {
  String? _open;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    final all = widget.provinces;
    final some = [
      for (final p in all)
        if (p.count > 0) p,
    ];
    if (some.isEmpty) return SoftCard(title: widget.title, sub: widget.none, children: const []);
    final none = [
      for (final p in all)
        if (p.count == 0 && p.kind == 'nepal') p.name,
    ];
    final most = some.map((p) => p.count).reduce((a, b) => a > b ? a : b);
    return SoftCard(
      key: const Key('places'),
      title: widget.title,
      sub: widget.sub,
      children: [
        const SizedBox(height: 14),
        _filledIn(s, all.where((p) => p.kind == 'unknown').fold(0, (n, p) => n + p.count)),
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
                      '${widget.unit(p.count)} without a province in the permanent address. ${widget.fix}',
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

  /// How much of the addresses is written down.
  Widget _filledIn(Soft s, int missing) => Container(
    key: const Key('address_filled'),
    padding: const EdgeInsets.fromLTRB(14, 12, 14, 14),
    decoration: BoxDecoration(color: s.track.withValues(alpha: 0.55), borderRadius: BorderRadius.circular(16)),
    child: Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Row(
          children: [
            Expanded(child: Text('Address filled in', style: s.text)),
            Text(percentOf(widget.total - missing, widget.total), style: s.heading),
          ],
        ),
        const SizedBox(height: 8),
        SoftBar(widget.total == 0 ? 0 : (widget.total - missing) / widget.total, color: s.blue),
        const SizedBox(height: 8),
        Text('${widget.total - missing} of ${widget.unit(widget.total)}', style: s.small),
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
