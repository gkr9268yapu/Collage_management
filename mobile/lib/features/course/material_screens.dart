/// What belongs to a document or a link (Stage 19): who opened it, the emojis, and the questions under it.
/// The rules are on the server.
library;

import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/push.dart';
import '../../data/assignment_models.dart' show Author, niceDateTime;
import '../../data/models.dart' show Role;
import '../../data/notification_models.dart' show agoText;
import '../../data/resource_models.dart';
import '../admin/admin_common.dart';
import '../assignments/class_assignments_screen.dart' show roleOf;
import '../auth/auth_controller.dart';
import '../home/home_providers.dart';
import '../profile/person_avatar.dart';
import 'resources_screens.dart' show classResourcesProvider, resourceRepositoryProvider;

final whoOpenedProvider = FutureProvider.autoDispose.family<OpenedList, int>(
  (ref, id) => ref.read(resourceRepositoryProvider).whoOpened(id),
);

final questionsProvider = FutureProvider.autoDispose.family<Questions, int>(
  (ref, id) => ref.read(resourceRepositoryProvider).questions(id),
);

String _many(int n, String one) => '$n $one${n == 1 ? '' : 's'}';

// ---------------------------------------------------------------------------
// Under a document in the list
// ---------------------------------------------------------------------------
/// The color of something that still waits: amber, not the red of a mistake.
Color _waits(BuildContext context) =>
    Theme.of(context).brightness == Brightness.dark ? const Color(0xFFF0B34D) : const Color(0xFF8A5300);

/// Who opened it, the emojis, and the questions.
class ResourceFeet extends ConsumerStatefulWidget {
  const ResourceFeet(this.r, {super.key, required this.canReact});
  final Resource r;
  final bool canReact;

  @override
  ConsumerState<ResourceFeet> createState() => _ResourceFeetState();
}

class _ResourceFeetState extends ConsumerState<ResourceFeet> {
  bool _sending = false;

  Future<void> _react(String emoji) async {
    setState(() => _sending = true);
    // the same emoji again takes it away
    await attempt(
      context,
      () => ref.read(resourceRepositoryProvider).react(widget.r.id, emoji == widget.r.mine ? null : emoji),
    );
    if (!mounted) return;
    ref.invalidate(classResourcesProvider);
    setState(() => _sending = false);
  }

  Future<void> _pick() async {
    final emoji = await showModalBottomSheet<String>(
      context: context,
      showDragHandle: true,
      builder: (context) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            for (final MapEntry(:key, :value) in emojis.entries)
              ListTile(
                key: Key('emoji_$key'),
                leading: Text(value.sign, style: const TextStyle(fontSize: 24)),
                title: Text(value.says),
                onTap: () => Navigator.pop(context, key),
              ),
          ],
        ),
      ),
    );
    if (emoji != null && mounted) await _react(emoji);
  }

  Future<void> _go(String route) async {
    await context.push(route);
    if (mounted) ref.invalidate(classResourcesProvider); // the numbers may be others now
  }

  @override
  Widget build(BuildContext context) {
    final r = widget.r;
    final scheme = Theme.of(context).colorScheme;
    final small = TextButton.styleFrom(
      padding: const EdgeInsets.symmetric(horizontal: 8),
      minimumSize: const Size(0, 40),
    );

    Widget chip(Key key, String text, String says, {bool on = false, VoidCallback? onTap}) => Semantics(
      button: onTap != null,
      selected: on,
      label: says,
      excludeSemantics: true,
      child: Material(
        color: on ? scheme.primaryContainer : scheme.surfaceContainerHighest,
        borderRadius: BorderRadius.circular(18),
        clipBehavior: Clip.antiAlias,
        child: InkWell(
          key: key,
          onTap: onTap,
          child: Padding(padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 6), child: Text(text)),
        ),
      ),
    );

    final faces = [
      for (final MapEntry(:key, :value) in emojis.entries)
        if ((r.counts[key] ?? 0) > 0)
          chip(
            Key('react_${r.id}_$key'),
            '${value.sign} ${r.counts[key]}',
            '${value.says}, ${r.counts[key]}',
            on: key == r.mine,
            onTap: widget.canReact && !_sending ? () => _react(key) : null,
          ),
      if (widget.canReact && r.mine == null)
        chip(Key('react_${r.id}'), '🙂 +', 'Give ${r.title} an emoji', onTap: _sending ? null : _pick),
    ];
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.fromLTRB(44, 0, 12, 10), // under the title, not under the icon
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Wrap(
            runSpacing: 4,
            crossAxisAlignment: WrapCrossAlignment.center,
            children: [
              if (r.iOpened ?? false)
                Padding(
                  key: Key('i_opened_${r.id}'),
                  padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 8),
                  child: Row(
                    mainAxisSize: MainAxisSize.min,
                    children: [
                      Icon(Icons.check_circle_outline, size: 18, color: scheme.primary),
                      const SizedBox(width: 6),
                      const Text('Opened'),
                    ],
                  ),
                ),
              if (r.opened != null)
                TextButton(
                  key: Key('opened_${r.id}'),
                  style: small,
                  onPressed: () => _go('/opened/resource/${r.id}'),
                  child: Text('Opened by ${r.opened} of ${r.students}'),
                ),
              TextButton.icon(
                key: Key('questions_${r.id}'),
                style: small,
                icon: const Icon(Icons.forum_outlined, size: 18),
                label: Text(r.questions == 0 ? 'Questions' : _many(r.questions, 'question')),
                onPressed: () => _go('/resources/${r.id}/questions'),
              ),
              if (r.openQuestions > 0) Tag('${r.openQuestions} without an answer', color: _waits(context)),
            ],
          ),
          if (faces.isNotEmpty)
            Padding(
              padding: const EdgeInsets.only(left: 8, top: 4),
              child: Wrap(spacing: 6, runSpacing: 6, children: faces),
            ),
        ],
      ),
    );
  }
}

// ---------------------------------------------------------------------------
// Who opened it
// ---------------------------------------------------------------------------
/// A person and when, in [ReadersList]. [end]: the emoji.
typedef Reader = ({Author person, String? when, String? end});

/// Who has not opened it yet, then who has. [under] stands below the first list: the button Remind.
class ReadersList extends StatelessWidget {
  const ReadersList({super.key, required this.notOpened, required this.opened, this.title, this.under});
  final List<Reader> notOpened, opened;
  final String? title;
  final Widget? under;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme;
    Widget row(Reader r) => ListTile(
      key: Key('reader_${r.person.id}'),
      contentPadding: EdgeInsets.zero,
      leading: PersonAvatar(userId: r.person.id, name: r.person.fullName, photoId: r.person.photoId),
      title: Text(r.person.fullName),
      subtitle: Text(r.when ?? r.person.loginId),
      trailing: r.end == null ? null : Text(r.end!, style: const TextStyle(fontSize: 20)),
    );
    List<Widget> part(String name, List<Reader> people, String nobody) => [
      Text('$name, ${people.length}', style: text.titleMedium),
      const SizedBox(height: 4),
      if (people.isEmpty) Padding(padding: const EdgeInsets.symmetric(vertical: 8), child: Text(nobody)),
      for (final p in people) row(p),
    ];
    return ListView(
      key: const Key('readers'),
      physics: const AlwaysScrollableScrollPhysics(),
      padding: const EdgeInsets.all(16),
      children: [
        if (title != null) ...[Text(title!, style: text.titleLarge), const SizedBox(height: 16)],
        ...part('Not opened yet', notOpened, 'Everybody has opened it.'),
        ?under,
        const SizedBox(height: 20),
        ...part('Opened', opened, 'Nobody yet.'),
      ],
    );
  }
}

/// The names, for the teachers of the class, the admin and the founder.
class WhoOpenedScreen extends ConsumerStatefulWidget {
  const WhoOpenedScreen({super.key, required this.id});
  final int id;

  @override
  ConsumerState<WhoOpenedScreen> createState() => _WhoOpenedScreenState();
}

class _WhoOpenedScreenState extends ConsumerState<WhoOpenedScreen> {
  bool _sending = false;

  Future<void> _remind() async {
    setState(() => _sending = true);
    final done = await attempt(context, () async {
      await ref.read(resourceRepositoryProvider).remind(widget.id);
      return true;
    });
    if (!mounted) return;
    setState(() => _sending = false);
    ref.invalidate(whoOpenedProvider(widget.id));
    if (done == true) showMessage(context, 'Reminder sent');
  }

  Reader _reader(OpenedBy x) => (
    person: x.student,
    when: x.firstAt == null
        ? null
        : 'First ${niceDateTime(x.firstAt!)}'
              '${x.lastAt == null || x.lastAt == x.firstAt ? '' : '\nLast ${niceDateTime(x.lastAt!)}'}',
    end: emojis[x.emoji]?.sign,
  );

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Who opened it')),
    body: RefreshIndicator(
      onRefresh: () => ref.refresh(whoOpenedProvider(widget.id).future),
      child: AsyncView(
        value: ref.watch(whoOpenedProvider(widget.id)),
        onRetry: () => ref.invalidate(whoOpenedProvider(widget.id)),
        data: (d) => ReadersList(
          title: d.title,
          notOpened: d.notOpened.map(_reader).toList(),
          opened: d.opened.map(_reader).toList(),
          under: d.notOpened.isEmpty || (!d.canRemind && d.remindedAt == null)
              ? null
              : Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    const SizedBox(height: 8),
                    if (d.canRemind)
                      FilledButton.tonalIcon(
                        key: const Key('remind'),
                        icon: const Icon(Icons.notifications_active_outlined),
                        label: Text(_sending ? 'Sending…' : 'Remind ${_many(d.notOpened.length, 'student')}'),
                        onPressed: _sending ? null : _remind,
                      ),
                    if (d.remindedAt != null)
                      Padding(
                        padding: const EdgeInsets.only(top: 6),
                        child: Text(
                          'Last reminder ${niceDateTime(d.remindedAt!)}.${d.canRemind ? '' : ' One reminder a day.'}',
                          key: const Key('reminded'),
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                      ),
                  ],
                ),
        ),
      ),
    ),
  );
}

// ---------------------------------------------------------------------------
// Questions
// ---------------------------------------------------------------------------
enum _Writing { answer, change }

/// Read by the whole class, with the names. Classmates and teachers answer. One text field at the bottom, like in a
/// chat: it asks, answers one question, or changes a text.
class QuestionsScreen extends ConsumerStatefulWidget {
  const QuestionsScreen({super.key, required this.resourceId});
  final int resourceId;

  @override
  ConsumerState<QuestionsScreen> createState() => _QuestionsScreenState();
}

class _QuestionsScreenState extends ConsumerState<QuestionsScreen> {
  final _text = TextEditingController();
  final _focus = FocusNode();
  ({_Writing what, Post post})? _about; // null: a new question
  bool _sending = false;
  StreamSubscription<PushMessage>? _push;

  int get _id => widget.resourceId;

  @override
  void initState() {
    super.initState();
    _push = ref.read(pushPlatformProvider).foreground.listen((m) {
      if (const {'question', 'answer'}.contains(m.data['type']) && '${m.data['resource_id']}' == '$_id') _again();
    });
  }

  @override
  void dispose() {
    _push?.cancel();
    _text.dispose();
    _focus.dispose();
    super.dispose();
  }

  void _again() {
    ref.invalidate(questionsProvider(_id));
    ref.invalidate(homeCardProvider); // the open questions of a teacher
  }

  void _write(_Writing what, Post post) {
    setState(() {
      _about = (what: what, post: post);
      _text.text = what == _Writing.change ? post.body ?? '' : '';
    });
    // the field is only on the screen after this frame when nothing was written before
    WidgetsBinding.instance.addPostFrameCallback((_) => _focus.requestFocus());
  }

  void _stop() => setState(() {
    _about = null;
    _text.clear();
  });

  Future<void> _send() async {
    final text = _text.text.trim();
    if (text.isEmpty) return;
    final repo = ref.read(resourceRepositoryProvider), about = _about;
    setState(() => _sending = true);
    final done = await attempt(context, () async {
      await switch (about?.what) {
        _Writing.answer => repo.answer(about!.post.id, text),
        _Writing.change => repo.changePost(about!.post.id, text),
        _ => repo.ask(_id, text),
      };
      return true;
    });
    if (!mounted) return;
    setState(() => _sending = false);
    _again();
    if (done != true) return; // what was typed stays
    _focus.unfocus();
    _stop();
  }

  Future<void> _remove(Post p, {required bool mine}) async {
    final yes = await confirm(
      context,
      title: 'Remove this text?',
      message: mine && roleOf(ref) == Role.student
          ? 'You cannot bring it back.'
          : 'You can get it back in the change history of the class.',
      yes: 'Remove',
      danger: true,
    );
    if (!yes || !mounted) return;
    await attempt(context, () => ref.read(resourceRepositoryProvider).removePost(p.id));
    if (!mounted) return;
    if (_about?.post.id == p.id) _stop();
    _again();
  }

  Future<void> _mark(Post p) async {
    await attempt(context, () => ref.read(resourceRepositoryProvider).markRight(p.id, !p.isRight));
    if (mounted) _again();
  }

  @override
  Widget build(BuildContext context) {
    final value = ref.watch(questionsProvider(_id));
    final d = value.value;
    return Scaffold(
      appBar: AppBar(
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('Questions'),
            if (d != null) Text(d.title, overflow: TextOverflow.ellipsis, style: Theme.of(context).textTheme.bodySmall),
          ],
        ),
      ),
      body: Column(
        children: [
          Expanded(
            child: RefreshIndicator(
              onRefresh: () => ref.refresh(questionsProvider(_id).future),
              child: AsyncView(
                value: value,
                onRetry: () => ref.invalidate(questionsProvider(_id)),
                data: (d) => ListView(
                  key: const Key('questions'),
                  physics: const AlwaysScrollableScrollPhysics(),
                  padding: const EdgeInsets.all(16),
                  children: [
                    if (d.all.isEmpty)
                      EmptyNote(d.canAsk ? 'No questions yet. Ask the first one.' : 'No questions yet.'),
                    for (final q in d.all) _question(q, d),
                  ],
                ),
              ),
            ),
          ),
          if (d != null && (d.canAsk || _about != null)) _composer(),
        ],
      ),
    );
  }

  Widget _question(Question q, Questions d) {
    final scheme = Theme.of(context).colorScheme;
    return listCard(
      context,
      Padding(
        padding: const EdgeInsets.fromLTRB(14, 14, 14, 6),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            _post(q.question, [
              q.answered ? Tag('Answered', color: scheme.primary) : Tag('Open', color: _waits(context)),
            ]),
            if (q.answers.isNotEmpty)
              Container(
                margin: const EdgeInsets.only(top: 6, left: 10),
                padding: const EdgeInsets.only(left: 14),
                decoration: BoxDecoration(
                  border: Border(left: BorderSide(color: scheme.outlineVariant, width: 2)),
                ),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    for (final a in q.answers)
                      Padding(
                        padding: const EdgeInsets.only(top: 8),
                        child: _post(a, [
                          if (a.isRight) Tag('Right answer', color: scheme.primary),
                        ], canMark: d.canMark),
                      ),
                  ],
                ),
              ),
            if (d.canAnswer)
              Align(
                alignment: Alignment.centerLeft,
                child: Padding(
                  padding: const EdgeInsets.only(left: 30), // under the text, not under the picture
                  child: TextButton.icon(
                    key: Key('answer_${q.question.id}'),
                    icon: const Icon(Icons.reply, size: 18),
                    label: const Text('Answer'),
                    onPressed: _sending ? null : () => _write(_Writing.answer, q.question),
                  ),
                ),
              )
            else
              const SizedBox(height: 8),
          ],
        ),
      ),
    );
  }

  Widget _post(Post p, List<Widget> tags, {bool canMark = false}) {
    final text = Theme.of(context).textTheme;
    if (p.removed) return const Text('This question was removed by the student who asked it.');
    final auth = ref.read(authControllerProvider);
    final mine = auth is LoggedIn && auth.user.id == p.author.id;
    return Row(
      key: Key('post_${p.id}'),
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        PersonAvatar(userId: p.author.id, name: p.author.fullName, photoId: p.author.photoId, radius: 16),
        const SizedBox(width: 10),
        Expanded(
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              Wrap(
                crossAxisAlignment: WrapCrossAlignment.center,
                runSpacing: 4,
                children: [
                  Text('${p.author.fullName}${mine ? ' (you)' : ''}', style: text.titleSmall),
                  if (p.fromTeacher) Tag(p.author.role == 'admin' ? 'Admin' : 'Teacher'),
                  ...tags,
                ],
              ),
              Text(
                '${agoText(p.createdAt, ref.read(clockProvider)())}${p.changed ? ', changed' : ''}',
                style: text.bodySmall,
              ),
              const SizedBox(height: 4),
              Text(p.body ?? ''),
            ],
          ),
        ),
        if (canMark || p.canChange || p.canRemove)
          PopupMenuButton<String>(
            key: Key('post_menu_${p.id}'),
            onSelected: (v) => switch (v) {
              'right' => _mark(p),
              'change' => _write(_Writing.change, p),
              _ => _remove(p, mine: mine),
            },
            itemBuilder: (_) => [
              if (canMark)
                PopupMenuItem(value: 'right', child: Text(p.isRight ? 'Not the right answer' : 'Mark as right')),
              if (p.canChange) const PopupMenuItem(value: 'change', child: Text('Change')),
              if (p.canRemove) const PopupMenuItem(value: 'remove', child: Text('Remove')),
            ],
          ),
      ],
    );
  }

  Widget _composer() {
    final about = _about;
    final hint = switch (about?.what) {
      _Writing.answer => 'Your answer',
      _Writing.change => 'The text',
      _ => 'Ask a question',
    };
    return Material(
      elevation: 4,
      child: SafeArea(
        top: false,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(12, 6, 8, 6),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (about != null)
                Row(
                  children: [
                    Expanded(
                      child: Text(
                        about.what == _Writing.answer ? 'Answer to ${about.post.author.fullName}' : 'Change your text',
                        key: const Key('writing_about'),
                        style: Theme.of(context).textTheme.labelLarge,
                      ),
                    ),
                    IconButton(
                      key: const Key('writing_cancel'),
                      tooltip: 'Cancel',
                      icon: const Icon(Icons.close),
                      onPressed: _sending ? null : _stop,
                    ),
                  ],
                )
              else
                Padding(
                  padding: const EdgeInsets.only(bottom: 6, top: 2),
                  child: Text('The whole class reads it with your name.', style: Theme.of(context).textTheme.bodySmall),
                ),
              Row(
                children: [
                  Expanded(
                    child: TextField(
                      key: const Key('question_text'),
                      controller: _text,
                      focusNode: _focus,
                      minLines: 1,
                      maxLines: 5,
                      maxLength: 1000,
                      textCapitalization: TextCapitalization.sentences,
                      decoration: InputDecoration(
                        hintText: hint,
                        counterText: '',
                        isDense: true,
                        border: const OutlineInputBorder(borderRadius: BorderRadius.all(Radius.circular(24))),
                      ),
                    ),
                  ),
                  const SizedBox(width: 4),
                  IconButton.filled(
                    key: const Key('question_send'),
                    tooltip: 'Send',
                    icon: _sending
                        ? const SizedBox.square(dimension: 18, child: CircularProgressIndicator(strokeWidth: 2))
                        : const Icon(Icons.send),
                    onPressed: _sending ? null : _send,
                  ),
                ],
              ),
            ],
          ),
        ),
      ),
    );
  }
}
