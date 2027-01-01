/// Two cards of Home (Stage 19): notices with a date that is not over yet, and for a teacher the questions of the
/// students that no teacher has answered. Without any, nothing stands there.
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/attendance_models.dart' show dayMonth;
import '../../data/home_models.dart';
import '../../data/notification_models.dart' show agoText;
import '../auth/auth_controller.dart' show clockProvider;
import '../office/soft.dart';
import 'home_providers.dart';

const _first = 3; // so many rows stand on Home; more with a touch

class ComingUpCard extends ConsumerWidget {
  const ComingUpCard({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final rows = ref.watch(homeCardProvider).value?.comingUp ?? const <ComingUp>[];
    if (rows.isEmpty) return const SizedBox.shrink();
    final s = Soft.of(context), now = ref.watch(clockProvider)().toLocal(); // the clock is in UTC
    bool today(DateTime d) => d.year == now.year && d.month == now.month && d.day == now.day;
    return _Rows(
      key: const Key('coming_up'),
      title: 'Coming up',
      rows: [
        for (final c in rows)
          _Line(
            key: Key('coming_${c.id}'),
            start: SizedBox(
              width: 58,
              child: Text(
                today(c.day) ? 'Today' : dayMonth(c.day),
                style: s.text.copyWith(fontWeight: FontWeight.w700, color: s.dark ? s.ink : s.blue),
              ),
            ),
            text: c.text,
            under: 'For: ${c.sentTo}',
            route: '/notices',
          ),
      ],
    );
  }
}

class QuestionsCard extends ConsumerWidget {
  const QuestionsCard({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final rows = ref.watch(homeCardProvider).value?.questions ?? const <OpenQuestion>[];
    if (rows.isEmpty) return const SizedBox.shrink();
    final now = ref.watch(clockProvider)();
    return _Rows(
      key: const Key('open_questions'),
      title: 'Questions of your students',
      count: rows.length,
      rows: [
        for (final q in rows)
          _Line(
            key: Key('open_question_${q.id}'),
            text: q.body,
            under: '${q.about}. ${q.title}, ${agoText(q.createdAt, now)}',
            route: '/resources/${q.resourceId}/questions',
          ),
      ],
    );
  }
}

class _Rows extends StatefulWidget {
  const _Rows({super.key, required this.title, required this.rows, this.count});
  final String title;
  final int? count;
  final List<Widget> rows;

  @override
  State<_Rows> createState() => _RowsState();
}

class _RowsState extends State<_Rows> {
  bool _all = false;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context), rows = widget.rows;
    return Padding(
      padding: const EdgeInsets.only(bottom: 18), // the gap to what stands below, only when the card is there
      child: SoftCard(
        title: widget.title,
        count: widget.count,
        children: [
          const SizedBox(height: 6),
          for (final (i, r) in (_all ? rows : rows.take(_first)).indexed) ...[
            if (i > 0) Divider(height: 1, color: s.line),
            r,
          ],
          if (!_all && rows.length > _first)
            Align(
              alignment: Alignment.centerLeft,
              child: TextButton(
                style: TextButton.styleFrom(padding: EdgeInsets.zero),
                onPressed: () => setState(() => _all = true),
                child: Text('Show all ${rows.length}'),
              ),
            ),
        ],
      ),
    );
  }
}

class _Line extends ConsumerWidget {
  const _Line({super.key, required this.text, required this.under, required this.route, this.start});
  final Widget? start;
  final String text, under, route;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = Soft.of(context);
    return InkWell(
      borderRadius: BorderRadius.circular(12),
      onTap: () async {
        await context.push(route);
        if (context.mounted) ref.invalidate(homeCardProvider);
      },
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 12),
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            if (start != null) ...[start!, const SizedBox(width: 10)],
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(text, style: s.text, maxLines: 3, overflow: TextOverflow.ellipsis),
                  const SizedBox(height: 2),
                  Text(under, style: s.small),
                ],
              ),
            ),
            const SizedBox(width: 6),
            Icon(Icons.chevron_right, color: s.mute, size: 22),
          ],
        ),
      ),
    );
  }
}
