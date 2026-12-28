import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/config.dart';
import '../../core/theme.dart';
import '../../data/notification_models.dart' show agoText;
import '../../data/request_models.dart';
import '../auth/auth_controller.dart' show clockProvider;
import '../office/soft.dart';
import '../profile/person_avatar.dart';
import '../requests/my_requests_screens.dart' show RequestTags;
import 'home_providers.dart';

/// Home of the founder, and of management with this right: the requests that wait for their approval (blue), the new
/// ones that are still with the admin, and the last answers. The names are safe here: these people open the app
/// with the lock of the phone (LockGate).
class ApprovalsCard extends ConsumerWidget {
  const ApprovalsCard({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = Soft.of(context);
    final now = ref.watch(clockProvider)();
    return AnimatedSize(
      key: const Key('approvals_card'),
      duration: s.open,
      curve: Curves.easeOutCubic,
      alignment: Alignment.topCenter,
      child: switch (ref.watch(approvalsBoardProvider)) {
        AsyncValue(:final value?) => _content(context, s, value, now),
        AsyncValue(hasError: true) => SoftCard(
          // also while it tries again by itself
          key: const Key('approvals_error'),
          title: "Couldn't load the requests",
          children: [
            Align(
              alignment: Alignment.centerLeft,
              child: TextButton(
                onPressed: () => ref.invalidate(approvalsBoardProvider),
                style: TextButton.styleFrom(padding: EdgeInsets.zero),
                child: const Text('Try again'),
              ),
            ),
          ],
        ),
        _ => SoftCard(
          color: cardBlue(collegeColor),
          title: 'Waiting for your approval',
          sub: 'Loading…',
          children: const [],
        ),
      },
    );
  }

  Widget _content(BuildContext context, Soft s, ApprovalsBoard b, DateTime now) => Column(
    children: [
      SoftCard(
        color: cardBlue(collegeColor),
        title: 'Waiting for your approval',
        count: b.waitingTotal,
        sub: b.waitingTotal == 0 ? 'Nothing waits for your approval now.' : null,
        children: [
          for (final (i, r) in b.waiting.indexed)
            Padding(
              padding: EdgeInsets.only(top: i == 0 ? 14 : 10),
              child: Material(
                color: s.card,
                borderRadius: BorderRadius.circular(16),
                clipBehavior: Clip.antiAlias,
                child: _Row(
                  r,
                  'Checked by ${r.checkedBy}, ${agoText(r.checkedAt!, now)}',
                  opens: true,
                  padding: const EdgeInsets.all(14),
                  end: _AnswerButton(r.id),
                ),
              ),
            ),
          if (b.waitingTotal > b.waiting.length)
            Align(
              alignment: Alignment.centerLeft,
              child: TextButton(
                key: const Key('board_all'),
                onPressed: () => context.push('/office/approvals'),
                style: TextButton.styleFrom(foregroundColor: Colors.white),
                child: Text('See all ${b.waitingTotal}'),
              ),
            ),
          if (b.forOthers > 0)
            Padding(
              padding: const EdgeInsets.only(top: 12),
              child: Text(
                b.forOthers == 1
                    ? '1 more request waits for somebody else. Approvals says why.'
                    : '${b.forOthers} more requests wait for somebody else. Approvals says why.',
                style: s.small.copyWith(color: const Color(0xFFE3EBFB)),
              ),
            ),
        ],
      ),
      const SizedBox(height: softGap),
      SoftCard(
        title: 'New, still with the admin',
        count: b.withAdminTotal,
        sub: b.withAdminTotal == 0 ? 'No new requests.' : 'The admin checks these first. Then they come to you.',
        children: [
          ..._list(s, [for (final r in b.withAdmin) _Row(r, 'Sent ${agoText(r.sentAt, now)}')]),
          if (b.withAdminTotal > b.withAdmin.length)
            Text('And ${b.withAdminTotal - b.withAdmin.length} more.', style: s.small),
        ],
      ),
      if (b.answered.isNotEmpty) ...[
        const SizedBox(height: softGap),
        SoftCard(
          title: 'Answered lately',
          children: _list(s, [
            for (final r in b.answered.take(3))
              _Row(r, 'By ${r.answeredBy}, ${agoText(r.answeredAt!, now)}', opens: true, end: RequestTags(r)),
          ]),
        ),
      ],
    ],
  );

  static List<Widget> _list(Soft s, List<Widget> rows) => [
    if (rows.isNotEmpty) const SizedBox(height: 6),
    for (final (i, r) in rows.indexed) ...[if (i > 0) Divider(height: 1, color: s.line), r],
  ];
}

/// Who asks, for what, and when.
class _Row extends StatelessWidget {
  const _Row(
    this.r,
    this.when, {
    this.end,
    this.opens = false,
    this.padding = const EdgeInsets.symmetric(vertical: 12),
  });
  final StudentRequest r;
  final String when;
  final Widget? end;
  final bool opens; // the founder opens a request that the admin has checked
  final EdgeInsets padding;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    final who = r.student!;
    return InkWell(
      key: Key('board_${r.id}'),
      borderRadius: BorderRadius.circular(12),
      onTap: opens ? () => context.push('/office/approvals/${r.id}') : null,
      child: Padding(
        padding: padding,
        child: Row(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            PersonAvatar(userId: who.id, name: who.fullName, photoId: who.photoId, radius: 20),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(who.fullName, style: s.text.copyWith(fontSize: 15.5, fontWeight: FontWeight.w700)),
                            Text(who.about, style: s.small),
                          ],
                        ),
                      ),
                      if (end != null) ...[const SizedBox(width: 10), end!],
                    ],
                  ),
                  const SizedBox(height: 6),
                  Text('${r.kindText}, ${r.about}', style: s.text.copyWith(fontSize: 14)),
                  Text(when, style: s.small),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

class _AnswerButton extends StatelessWidget {
  const _AnswerButton(this.id);
  final int id;

  @override
  Widget build(BuildContext context) => FilledButton(
    key: Key('board_${id}_button'),
    onPressed: () => context.push('/office/approvals/$id'),
    style: FilledButton.styleFrom(
      backgroundColor: MitColors.actionOrange,
      foregroundColor: const Color(0xFF17202E),
      padding: const EdgeInsets.symmetric(horizontal: 16),
      minimumSize: const Size(0, 40),
      textStyle: const TextStyle(fontSize: 14, fontWeight: FontWeight.w700),
    ),
    child: const Text('Answer'),
  );
}
