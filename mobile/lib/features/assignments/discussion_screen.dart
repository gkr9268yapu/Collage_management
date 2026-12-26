import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/assignment_models.dart';
import '../../data/models.dart';
import '../admin/admin_common.dart';
import '../auth/auth_controller.dart';
import '../profile/person_avatar.dart';
import '../rich_text/rich_answer.dart';
import 'assignment_providers.dart';
import 'assignment_widgets.dart';

/// A DQ as a class forum: every answer with its replies.
/// Students see it only after posting their own answer (the server checks this).
class DiscussionScreen extends ConsumerWidget {
  const DiscussionScreen({super.key, required this.assignmentId});
  final int assignmentId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final auth = ref.watch(authControllerProvider);
    final me = auth is LoggedIn ? auth.user : null;
    final assignment = ref.watch(assignmentProvider(assignmentId));
    final posts = ref.watch(discussionProvider(assignmentId));
    final a = assignment.value;
    final canReply = a != null && (me?.role != Role.student || a.open);
    return Scaffold(
      appBar: AppBar(title: Text(a?.title ?? 'Discussion')),
      body: RefreshIndicator(
        onRefresh: () => ref.refresh(discussionProvider(assignmentId).future),
        child: AsyncView(
          value: posts,
          onRetry: () => ref.invalidate(discussionProvider(assignmentId)),
          data: (list) => ListView(
            key: const Key('forum'),
            padding: const EdgeInsets.all(16),
            children: [
              if (a != null) ...[AssignmentBody(a), const Divider(height: 24)],
              if (list.isEmpty) const EmptyNote('No answers yet.'),
              for (final post in list)
                _Post(
                  post: post,
                  mine: post.student.id == me?.id,
                  staff: me?.role != Role.student,
                  myId: me?.id,
                  canReply: canReply,
                  assignment: a,
                ),
            ],
          ),
        ),
      ),
    );
  }
}

class _Post extends ConsumerWidget {
  const _Post({
    required this.post,
    required this.mine,
    required this.staff,
    required this.myId,
    required this.canReply,
    required this.assignment,
  });
  final Submission post;
  final bool mine;
  final bool staff;
  final int? myId;
  final bool canReply;
  final Assignment? assignment;

  Future<void> _reply(BuildContext context, WidgetRef ref) async {
    final text = await showDialog<String>(
      context: context,
      builder: (_) => _ReplyDialog(to: post.student.fullName),
    );
    if (text == null || text.trim().isEmpty || !context.mounted) return;
    final done = await attempt(context, () => ref.read(assignmentRepositoryProvider).reply(post.id, text.trim()));
    if (done != null) ref.invalidate(discussionProvider(post.assignmentId));
  }

  Future<void> _remove(BuildContext context, WidgetRef ref, Reply r) async {
    final back = staff
        ? 'You can get it back in the change history of the class.'
        : 'You can put it back while this DQ is open.';
    if (!await confirm(
      context,
      title: 'Remove this reply?',
      message: '${r.body}\n\n$back',
      yes: 'Remove',
      danger: true,
    )) {
      return;
    }
    if (!context.mounted) return;
    final done = await attempt(
      context,
      () => ref.read(assignmentRepositoryProvider).deleteReply(r.id).then((_) => true),
    );
    if (done == true) ref.invalidate(discussionProvider(post.assignmentId));
  }

  Future<void> _putBack(BuildContext context, WidgetRef ref, Reply r) async {
    final done = await attempt(
      context,
      () => ref.read(assignmentRepositoryProvider).restoreReply(r.id).then((_) => true),
    );
    if (done == true) ref.invalidate(discussionProvider(post.assignmentId));
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final r = post.result;
    return listCard(
      context,
      Padding(
        key: Key('post_${post.id}'),
        padding: const EdgeInsets.all(12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Row(
              children: [
                PersonAvatar(
                  userId: post.student.id,
                  name: post.student.fullName,
                  photoId: post.student.photoId,
                  radius: 16,
                ),
                const SizedBox(width: 8),
                Expanded(
                  child: Text(
                    mine ? '${post.student.fullName} (you)' : post.student.fullName,
                    style: Theme.of(context).textTheme.titleSmall,
                  ),
                ),
                if (r.lateDays > 0) StatusChip('Late', Colors.orange.shade800),
                if (staff && r.isMarked && assignment != null) ...[
                  const SizedBox(width: 4),
                  StatusChip('${marksText(r.finalMarks!)}/${marksText(assignment!.maxMarks)}', Colors.green.shade700),
                ],
              ],
            ),
            if (r.submittedAt != null) Text(niceDateTime(r.submittedAt!), style: Theme.of(context).textTheme.bodySmall),
            const SizedBox(height: 8),
            AnswerText(text: post.answerText ?? '', pieces: post.answerFormat),
            FileList(post.files),
            for (final reply in post.replies)
              ReplyTile(
                reply,
                onRemove: !reply.removed && (reply.author.id == myId || staff)
                    ? () => _remove(context, ref, reply)
                    : null,
                onPutBack: reply.removed && canReply ? () => _putBack(context, ref, reply) : null,
              ),
            Row(
              children: [
                if (canReply)
                  TextButton.icon(
                    key: Key('reply_${post.id}'),
                    icon: const Icon(Icons.reply),
                    label: const Text('Reply'),
                    onPressed: () => _reply(context, ref),
                  ),
                const Spacer(),
                if (staff)
                  TextButton(
                    key: Key('mark_post_${post.id}'),
                    onPressed: () => context.push('/submissions/${post.id}'),
                    child: const Text('Mark'),
                  ),
              ],
            ),
          ],
        ),
      ),
    );
  }
}

/// One reply, indented under the answer.
class ReplyTile extends StatelessWidget {
  const ReplyTile(this.reply, {super.key, this.onRemove, this.onPutBack});
  final Reply reply;
  final VoidCallback? onRemove;
  final VoidCallback? onPutBack; // my own reply that I removed

  @override
  Widget build(BuildContext context) {
    final who = reply.author.role == 'student'
        ? reply.author.fullName
        : '${reply.author.fullName} (${reply.author.role})';
    return Container(
      key: Key('reply_item_${reply.id}'),
      margin: const EdgeInsets.only(top: 8, left: 16),
      padding: const EdgeInsets.all(8),
      decoration: BoxDecoration(
        color: Theme.of(context).colorScheme.surfaceContainerHighest.withValues(alpha: 0.5),
        borderRadius: BorderRadius.circular(10),
      ),
      child: Row(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text('$who · ${niceDateTime(reply.createdAt)}', style: Theme.of(context).textTheme.labelSmall),
                const SizedBox(height: 2),
                if (reply.removed)
                  const Text(
                    'You removed this reply. Only you still see it.',
                    style: TextStyle(fontStyle: FontStyle.italic),
                  ),
                Text(reply.body),
              ],
            ),
          ),
          if (onPutBack != null)
            TextButton(key: Key('restore_reply_${reply.id}'), onPressed: onPutBack, child: const Text('Put back')),
          if (onRemove != null)
            IconButton(
              key: Key('remove_reply_${reply.id}'),
              visualDensity: VisualDensity.compact,
              tooltip: 'Remove',
              icon: const Icon(Icons.delete_outline, size: 18),
              onPressed: onRemove,
            ),
        ],
      ),
    );
  }
}

class _ReplyDialog extends StatefulWidget {
  const _ReplyDialog({required this.to});
  final String to;
  @override
  State<_ReplyDialog> createState() => _ReplyDialogState();
}

class _ReplyDialogState extends State<_ReplyDialog> {
  final _text = TextEditingController();
  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: Text('Reply to ${widget.to}'),
    content: TextField(
      key: const Key('reply_text'),
      controller: _text,
      autofocus: true,
      minLines: 3,
      maxLines: 8,
      maxLength: 5000,
    ),
    actions: [
      TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
      FilledButton(
        key: const Key('reply_send'),
        onPressed: () => Navigator.pop(context, _text.text),
        child: const Text('Send'),
      ),
    ],
  );
}
