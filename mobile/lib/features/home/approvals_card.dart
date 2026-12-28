import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/config.dart';
import '../../core/theme.dart';
import '../../data/notification_models.dart' show agoText;
import '../../data/request_models.dart';
import '../auth/auth_controller.dart' show clockProvider;
import 'home_providers.dart';
import 'upcoming_card.dart' show CardMessage, CardRow, CardRowView, cardRowGap;

/// Home of the founder, and of management with this right: the requests that wait for their approval, the new ones
/// that are still with the admin, and the last answers. The names are safe here: these people open the app with
/// the lock of the phone (LockGate).
class ApprovalsCard extends ConsumerWidget {
  const ApprovalsCard({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final now = ref.watch(clockProvider)();
    return Container(
      key: const Key('approvals_card'),
      width: double.infinity,
      padding: const EdgeInsets.all(12),
      decoration: BoxDecoration(color: cardBlue(collegeColor), borderRadius: BorderRadius.circular(18)),
      child: switch (ref.watch(approvalsBoardProvider)) {
        AsyncValue(:final value?) => _content(context, value, now),
        AsyncError() => CardMessage(
          key: const Key('approvals_error'),
          text: "Couldn't load the requests",
          action: TextButton(
            onPressed: () => ref.invalidate(approvalsBoardProvider),
            style: TextButton.styleFrom(foregroundColor: Colors.white),
            child: const Text('Try again'),
          ),
        ),
        _ => const CardMessage(text: 'Loading…', loading: true),
      },
    );
  }

  Widget _content(BuildContext context, ApprovalsBoard b, DateTime now) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      _Heading('Waiting for your approval', b.waitingTotal, first: true),
      if (b.waitingTotal == 0) const _Line('Nothing waits for your approval now.'),
      ..._rows([
        for (final r in b.waiting)
          _row(r, 'Checked by ${r.checkedBy}, ${agoText(r.checkedAt!, now)}', button: 'ANSWER', opens: true),
      ]),
      if (b.waitingTotal > b.waiting.length) _more(context, 'See all ${b.waitingTotal}'),
      if (b.forOthers > 0)
        _Line(
          b.forOthers == 1
              ? '1 more request waits for somebody else. Approvals says why.'
              : '${b.forOthers} more requests wait for somebody else. Approvals says why.',
        ),
      _Heading('New, still with the admin', b.withAdminTotal),
      _Line(b.withAdminTotal == 0 ? 'No new requests.' : 'The admin checks these first. Then they come to you.'),
      ..._rows([for (final r in b.withAdmin) _row(r, 'Sent ${agoText(r.sentAt, now)}')]),
      if (b.withAdminTotal > b.withAdmin.length) _Line('And ${b.withAdminTotal - b.withAdmin.length} more.'),
      if (b.answered.isNotEmpty) ...[
        const _Heading('Answered lately', 0),
        ..._rows([
          for (final r in b.answered.take(3))
            _row(r, '${r.statusText} by ${r.answeredBy}, ${agoText(r.answeredAt!, now)}', opens: true),
        ]),
      ],
    ],
  );

  static CardRow _row(StudentRequest r, String when, {String? button, bool opens = false}) => CardRow(
    key: 'board_${r.id}',
    title: r.student!.fullName,
    tag: r.student!.about,
    line: '${r.kindText}, ${r.about}',
    second: when,
    button: button,
    route: opens ? '/office/approvals/${r.id}' : null,
  );

  static List<Widget> _rows(List<CardRow> rows) => [
    for (final r in rows)
      Padding(
        padding: const EdgeInsets.only(top: cardRowGap),
        child: CardRowView(row: r),
      ),
  ];

  static Widget _more(BuildContext context, String text) => Align(
    alignment: Alignment.centerLeft,
    child: TextButton(
      key: const Key('board_all'),
      onPressed: () => context.push('/office/approvals'),
      style: TextButton.styleFrom(foregroundColor: Colors.white),
      child: Text(text),
    ),
  );
}

class _Heading extends StatelessWidget {
  const _Heading(this.text, this.count, {this.first = false});
  final String text;
  final int count;
  final bool first;

  @override
  Widget build(BuildContext context) => Padding(
    padding: EdgeInsets.fromLTRB(4, first ? 0 : 18, 4, 0),
    child: Row(
      children: [
        Flexible(
          child: Text(
            text,
            style: const TextStyle(color: Colors.white, fontSize: 17, fontWeight: FontWeight.w800),
          ),
        ),
        if (count > 0)
          Container(
            margin: const EdgeInsets.only(left: 8),
            padding: const EdgeInsets.symmetric(horizontal: 9, vertical: 1),
            decoration: BoxDecoration(color: Colors.white, borderRadius: BorderRadius.circular(12)),
            child: Text(
              '$count',
              style: const TextStyle(color: Color(0xFF111111), fontSize: 14, fontWeight: FontWeight.w800),
            ),
          ),
      ],
    ),
  );
}

class _Line extends StatelessWidget {
  const _Line(this.text);
  final String text;

  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.fromLTRB(4, 5, 4, 0),
    child: Text(text, style: const TextStyle(color: Colors.white, fontSize: 14)),
  );
}
