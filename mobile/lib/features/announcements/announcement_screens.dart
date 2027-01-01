import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/push.dart';
import '../../data/announcement_models.dart';
import '../../data/announcement_repository.dart';
import '../../data/assignment_models.dart' show FileInfo, niceDateTime;
import '../../data/assignment_repository.dart' show PickedFile;
import '../../data/models.dart';
import '../admin/admin_common.dart';
import '../assignments/assignment_providers.dart' show assignmentRepositoryProvider, attachmentAccessProvider;
import '../assignments/class_assignments_screen.dart' show roleOf;
import '../attendance/attendance_providers.dart' show classInfoProvider;
import '../attendance/classes_screen.dart' show SessionPicker;
import '../auth/auth_controller.dart';
import '../files/file_viewer_screen.dart' show FileKind, kindOf, openFile;
import '../profile/person_avatar.dart';
import 'notices_screens.dart' show NewNoticeButton, NoticesTile, noticesChatProvider;

final announcementRepositoryProvider = Provider((ref) => AnnouncementRepository(ref.watch(apiClientProvider)));

/// The chats I may open in a session (null = current).
final chatsProvider = FutureProvider.autoDispose.family<List<Chat>, int?>(
  (ref, sessionId) => ref.watch(announcementRepositoryProvider).chats(sessionId: sessionId),
);

/// A photo's bytes (the server checks who may see it).
final photoProvider = FutureProvider.autoDispose.family<Uint8List, int>(
  (ref, fileId) async => Uint8List.fromList(await ref.read(assignmentRepositoryProvider).download(fileId)),
);

/// The first page of a PDF in a message. It is small, so it stays in memory: scrolling doesn't load it again.
final previewProvider = FutureProvider.autoDispose.family<({Uint8List picture, int pages})?, int>((ref, fileId) async {
  final preview = await ref.read(assignmentRepositoryProvider).preview(fileId);
  ref.keepAlive();
  return preview;
});

/// How often an open chat asks the server for its newest messages. A small question (the last 10); every
/// fifth time the whole page, for votes and removed messages further up. A phone that gets notifications
/// doesn't even wait for this: the notification of a new message loads it at once.
const chatRefreshEvery = Duration(seconds: 2);
const _quickLimit = 10;

String _chatPath(int offeringId) => '/announcements/chat/$offeringId';

/// "3" in a small red circle (nothing when 0).
class UnreadBadge extends StatelessWidget {
  const UnreadBadge(this.count, {super.key});
  final int count;
  @override
  Widget build(BuildContext context) =>
      count == 0 ? const SizedBox.shrink() : Badge(key: key, label: Text(count > 99 ? '99+' : '$count'), largeSize: 22);
}

// ---------------------------------------------------------------------------
// First screen: students see their chats; teachers and admin see subjects.
// ---------------------------------------------------------------------------
class AnnouncementHomeScreen extends ConsumerStatefulWidget {
  const AnnouncementHomeScreen({super.key});
  @override
  ConsumerState<AnnouncementHomeScreen> createState() => _AnnouncementHomeScreenState();
}

class _AnnouncementHomeScreenState extends ConsumerState<AnnouncementHomeScreen> {
  int? _sessionId;

  @override
  Widget build(BuildContext context) {
    final student = roleOf(ref) == Role.student;
    final chats = ref.watch(chatsProvider(_sessionId));
    return Scaffold(
      appBar: AppBar(title: const Text('Announcement'), actions: const [NewNoticeButton()]),
      body: RefreshIndicator(
        onRefresh: () {
          ref.invalidate(noticesChatProvider);
          return ref.refresh(chatsProvider(_sessionId).future);
        },
        child: ListView(
          key: const Key('chat_home'),
          padding: const EdgeInsets.all(16),
          children: [
            const NoticesTile(),
            const SizedBox(height: 4),
            SessionPicker(value: _sessionId, onChanged: (v) => setState(() => _sessionId = v)),
            const SizedBox(height: 12),
            AsyncView(
              value: chats,
              onRetry: () => ref.invalidate(chatsProvider(_sessionId)),
              data: (list) {
                if (list.isEmpty) return const EmptyNote('No class chats in this session.');
                if (student) {
                  return Column(children: [for (final c in list) ChatTile(c, showSubject: true)]);
                }
                return Column(
                  children: [
                    for (final s in bySubject(list))
                      listCard(
                        context,
                        ListTile(
                          key: Key('chat_subject_${s.subjectId}'),
                          leading: const CircleAvatar(child: Icon(Icons.menu_book_outlined)),
                          title: Text(s.subjectName),
                          subtitle: Text(
                            '${s.chats.length} section${s.chats.length == 1 ? '' : 's'}: '
                            '${s.chats.map((c) => c.offering.section.name).join(', ')}',
                          ),
                          trailing: Row(
                            mainAxisSize: MainAxisSize.min,
                            children: [UnreadBadge(s.unread), const Icon(Icons.chevron_right)],
                          ),
                          onTap: () async {
                            await context.push(
                              '/announcements/subject/${s.subjectId}${_sessionId == null ? '' : '?session=$_sessionId'}',
                            );
                            ref.invalidate(chatsProvider(_sessionId));
                          },
                        ),
                      ),
                  ],
                );
              },
            ),
          ],
        ),
      ),
    );
  }
}

/// Teachers and admin: the sections of one subject.
class SubjectChatsScreen extends ConsumerWidget {
  const SubjectChatsScreen({super.key, required this.subjectId, this.sessionId});
  final int subjectId;
  final int? sessionId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final chats = ref.watch(chatsProvider(sessionId));
    final mine = chats.value?.where((c) => c.offering.subject.id == subjectId).toList() ?? const [];
    return Scaffold(
      appBar: AppBar(title: Text(mine.isEmpty ? 'Sections' : mine.first.offering.subject.name)),
      body: RefreshIndicator(
        onRefresh: () => ref.refresh(chatsProvider(sessionId).future),
        child: AsyncView(
          value: chats,
          onRetry: () => ref.invalidate(chatsProvider(sessionId)),
          data: (_) => ListView(
            key: const Key('chat_sections'),
            padding: const EdgeInsets.all(16),
            children: [
              if (mine.isEmpty) const EmptyNote('No sections.'),
              for (final c in mine) ChatTile(c, showSubject: false, sessionId: sessionId),
            ],
          ),
        ),
      ),
    );
  }
}

/// One class chat in a list: section (and subject), last message, unread badge.
class ChatTile extends ConsumerWidget {
  const ChatTile(this.chat, {super.key, required this.showSubject, this.sessionId});
  final Chat chat;
  final bool showSubject;
  final int? sessionId;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final o = chat.offering;
    return listCard(
      context,
      ListTile(
        key: Key('chat_${o.id}'),
        leading: CircleAvatar(child: Text(o.section.name)),
        title: Text(showSubject ? o.subject.name : 'Section ${o.section.name}'),
        subtitle: Text(chat.lastLine, maxLines: 2, overflow: TextOverflow.ellipsis),
        trailing: Row(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (!chat.canPost) const Icon(Icons.lock_outline, size: 18),
            UnreadBadge(chat.unread, key: Key('unread_${o.id}')),
          ],
        ),
        onTap: () async {
          await context.push(_chatPath(o.id));
          ref.invalidate(chatsProvider(sessionId));
          ref.invalidate(chatsProvider(null));
        },
      ),
    );
  }
}

// ---------------------------------------------------------------------------
// The chat
// ---------------------------------------------------------------------------
class ChatScreen extends ConsumerStatefulWidget {
  const ChatScreen({super.key, required this.offeringId});
  final int offeringId;
  @override
  ConsumerState<ChatScreen> createState() => _ChatScreenState();
}

class _ChatScreenState extends ConsumerState<ChatScreen> {
  final _text = TextEditingController();
  List<ChatMessage> _messages = [];
  final _gone = <int>{}; // removed for me: never shown again while an old answer still has them
  MessagesPage? _page; // the newest page (rights: can post / poll)
  bool _hasMore = false;
  bool _loadingOlder = false;
  bool _sending = false;
  Object? _error;
  PickedFile? _file; // waiting to be sent (with the text as its caption)
  bool _fileIsPhoto = false;
  int _readUpTo = 0;
  Timer? _timer;
  int _ticks = 0;
  bool _asking = false; // a slow connection: never ask twice at the same time
  final _lastAnswer = <int?, String>{}; // so nothing is drawn again when nothing changed
  StreamSubscription<PushMessage>? _push;
  late final AppLifecycleListener _lifecycle;

  AnnouncementRepository get _repo => ref.read(announcementRepositoryProvider);
  int? get _myId {
    final auth = ref.read(authControllerProvider);
    return auth is LoggedIn ? auth.user.id : null;
  }

  @override
  void initState() {
    super.initState();
    _refresh(first: true);
    _timer = Timer.periodic(chatRefreshEvery, (_) => _tick());
    _push = ref.read(pushPlatformProvider).foreground.listen((m) {
      if (m.data['type'] == 'chat' && '${m.data['offering_id']}' == '${widget.offeringId}') _refresh();
    });
    _lifecycle = AppLifecycleListener(onResume: _refresh);
  }

  @override
  void dispose() {
    _timer?.cancel();
    _push?.cancel();
    _lifecycle.dispose();
    _text.dispose();
    super.dispose();
  }

  Future<void> _tick() async {
    // not while the app is in the background (saves battery and data)
    const away = {AppLifecycleState.hidden, AppLifecycleState.paused, AppLifecycleState.detached};
    if (_asking || away.contains(WidgetsBinding.instance.lifecycleState)) return;
    _asking = true;
    _ticks++;
    await _refresh(limit: _page == null || _ticks % 5 == 0 ? null : _quickLimit);
    _asking = false;
  }

  /// Load the newest messages and merge them with what is shown (votes and removals update too).
  Future<void> _refresh({bool first = false, int? limit}) async {
    try {
      final page = await _repo.messages(widget.offeringId, limit: limit);
      if (!mounted) return;
      if (_page != null && _lastAnswer[limit] == page.raw) return;
      _lastAnswer[limit] = page.raw;
      setState(() {
        _page = page;
        _error = null;
        _messages = mergeMessages(_messages, page.messages);
        if (first) _hasMore = page.hasMore;
      });
      _markRead();
    } catch (e) {
      if (mounted && first) setState(() => _error = e);
    }
  }

  void _markRead() {
    if (_messages.isEmpty || _messages.last.id <= _readUpTo) return;
    _readUpTo = _messages.last.id;
    _repo.markRead(widget.offeringId, _readUpTo).ignore();
  }

  Future<void> _loadOlder() async {
    if (_messages.isEmpty) return;
    setState(() => _loadingOlder = true);
    final page = await attempt(context, () => _repo.messages(widget.offeringId, before: _messages.first.id));
    if (!mounted) return;
    setState(() {
      _loadingOlder = false;
      if (page != null) {
        _messages = mergeMessages(_messages, page.messages);
        _hasMore = page.hasMore;
      }
    });
  }

  Future<void> _send() async {
    final text = _text.text.trim();
    if (text.isEmpty && _file == null) return;
    setState(() => _sending = true);
    final sent = await attempt(context, () => _repo.send(widget.offeringId, text: text, file: _file));
    if (!mounted) return;
    setState(() {
      _sending = false;
      if (sent != null) {
        _text.clear();
        _file = null;
        _messages = mergeMessages(_messages, [sent]);
      }
    });
  }

  Future<void> _attach() async {
    final page = _page;
    final choice = await showModalBottomSheet<String>(
      context: context,
      builder: (context) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            ListTile(
              key: const Key('attach_photo'),
              leading: const Icon(Icons.photo_outlined),
              title: const Text('Photo'),
              onTap: () => Navigator.pop(context, 'photo'),
            ),
            ListTile(
              key: const Key('attach_file'),
              leading: const Icon(Icons.attach_file),
              title: const Text('File or study material'),
              subtitle: const Text('PDF, Word, PowerPoint, Excel, text or zip · up to 10 MB'),
              onTap: () => Navigator.pop(context, 'file'),
            ),
            if (page?.canPoll ?? false)
              ListTile(
                key: const Key('attach_poll'),
                leading: const Icon(Icons.poll_outlined),
                title: const Text('Poll'),
                onTap: () => Navigator.pop(context, 'poll'),
              ),
          ],
        ),
      ),
    );
    if (!mounted || choice == null) return;
    final files = ref.read(attachmentAccessProvider);
    if (choice == 'poll') {
      final made = await context.push<ChatMessage>('/announcements/chat/${widget.offeringId}/poll');
      if (made != null && mounted) setState(() => _messages = mergeMessages(_messages, [made]));
      return;
    }
    final picked = choice == 'photo' ? await files.pickPhoto() : (await files.pickFiles()).firstOrNull;
    if (picked == null || !mounted) return;
    if (picked.bytes.length > 10 * 1024 * 1024) {
      showMessage(context, '${picked.name} is bigger than 10 MB');
      return;
    }
    setState(() {
      _file = picked;
      _fileIsPhoto = choice == 'photo';
    });
  }

  /// Long-press on a message, like in WhatsApp: copy, remove for me, remove for everyone.
  Future<void> _menu(ChatMessage m) async {
    final text = m.removed || m.poll != null ? null : m.body;
    final choice = await showModalBottomSheet<String>(
      context: context,
      builder: (context) => SafeArea(
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            if (text != null)
              ListTile(
                key: const Key('msg_copy'),
                leading: const Icon(Icons.copy_outlined),
                title: const Text('Copy'),
                onTap: () => Navigator.pop(context, 'copy'),
              ),
            ListTile(
              key: const Key('msg_remove_me'),
              leading: const Icon(Icons.delete_outline),
              title: const Text('Remove for me'),
              subtitle: const Text('Only you no longer see it'),
              onTap: () => Navigator.pop(context, 'me'),
            ),
            if (m.canDelete && !m.removed)
              ListTile(
                key: const Key('msg_remove_all'),
                leading: const Icon(Icons.delete_forever_outlined),
                title: const Text('Remove for everyone'),
                subtitle: const Text('The class sees "Message removed" instead'),
                onTap: () => Navigator.pop(context, 'everyone'),
              ),
          ],
        ),
      ),
    );
    if (choice == null || !mounted) return;
    if (choice == 'copy') {
      await Clipboard.setData(ClipboardData(text: text!));
      if (mounted) showMessage(context, 'Copied');
      return;
    }
    final forMe = choice == 'me';
    final yes = await confirm(
      context,
      title: forMe ? 'Remove for you?' : 'Remove for everyone?',
      message: "This message can't be brought back.",
      yes: 'Remove',
      danger: true,
    );
    if (!yes || !mounted) return;
    final done = await attempt(context, () async {
      await _repo.remove(m.id, forMe: forMe);
      return true;
    });
    if (done != true || !mounted) return;
    if (forMe) {
      setState(() => _gone.add(m.id));
      ref.invalidate(chatsProvider);
    } else {
      await _refresh();
    }
  }

  void _updated(ChatMessage m) => setState(() => _messages = mergeMessages(_messages, [m]));

  @override
  Widget build(BuildContext context) {
    final info = ref.watch(classInfoProvider(widget.offeringId)).value;
    final page = _page;
    final shown = [
      for (final m in _messages.reversed)
        if (!_gone.contains(m.id)) m,
    ]; // newest at the bottom (the list is reversed)
    return Scaffold(
      appBar: AppBar(
        title: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(info?.subject.name ?? 'Class chat', overflow: TextOverflow.ellipsis),
            if (info != null) Text(info.title, style: Theme.of(context).textTheme.bodySmall),
          ],
        ),
      ),
      body: _error != null && page == null
          ? Center(
              child: Padding(
                padding: const EdgeInsets.all(24),
                child: Column(
                  mainAxisSize: MainAxisSize.min,
                  children: [
                    Text(errorText(_error!), key: const Key('chat_error'), textAlign: TextAlign.center),
                    const SizedBox(height: 12),
                    OutlinedButton(onPressed: () => _refresh(first: true), child: const Text('Try again')),
                  ],
                ),
              ),
            )
          : page == null
          ? const Center(child: CircularProgressIndicator())
          : Column(
              children: [
                Expanded(
                  child: RefreshIndicator(
                    onRefresh: _refresh,
                    child: ListView.builder(
                      key: const Key('chat_messages'),
                      reverse: true,
                      padding: const EdgeInsets.fromLTRB(12, 12, 12, 8),
                      itemCount: shown.length + 1,
                      itemBuilder: (context, i) {
                        if (i == shown.length) {
                          if (shown.isEmpty) return const EmptyNote('No messages yet. Say hello!');
                          if (!_hasMore) return const SizedBox(height: 8);
                          return Center(
                            child: TextButton(
                              key: const Key('chat_older'),
                              onPressed: _loadingOlder ? null : _loadOlder,
                              child: Text(_loadingOlder ? 'Loading…' : 'Load older messages'),
                            ),
                          );
                        }
                        final m = shown[i];
                        return MessageBubble(
                          m,
                          mine: m.sender.id == _myId,
                          onMenu: () => _menu(m),
                          onUpdated: _updated,
                        );
                      },
                    ),
                  ),
                ),
                if (page.canPost) _composer(context) else _readOnly(context, page.readOnlyReason),
              ],
            ),
    );
  }

  Widget _readOnly(BuildContext context, String? reason) => Container(
    key: const Key('chat_read_only'),
    width: double.infinity,
    color: Theme.of(context).colorScheme.surfaceContainerHighest,
    padding: const EdgeInsets.all(12),
    child: SafeArea(
      top: false,
      child: Row(
        children: [
          const Icon(Icons.lock_outline, size: 18),
          const SizedBox(width: 8),
          Expanded(child: Text(reason ?? 'This chat is read-only.')),
        ],
      ),
    ),
  );

  Widget _composer(BuildContext context) {
    final file = _file;
    return Material(
      elevation: 4,
      child: SafeArea(
        top: false,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(4, 6, 8, 6),
          child: Column(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (file != null)
                ListTile(
                  key: const Key('chat_pending_file'),
                  dense: true,
                  leading: Icon(_fileIsPhoto ? Icons.photo_outlined : Icons.attach_file),
                  title: Text(file.name, overflow: TextOverflow.ellipsis),
                  subtitle: const Text('Add a caption below (optional), then send'),
                  trailing: IconButton(
                    key: const Key('chat_pending_clear'),
                    tooltip: 'Remove',
                    icon: const Icon(Icons.close),
                    onPressed: () => setState(() => _file = null),
                  ),
                ),
              Row(
                children: [
                  IconButton(
                    key: const Key('chat_attach'),
                    tooltip: 'Photo, file or poll',
                    icon: const Icon(Icons.add_circle_outline),
                    onPressed: _sending ? null : _attach,
                  ),
                  Expanded(
                    child: TextField(
                      key: const Key('chat_text'),
                      controller: _text,
                      minLines: 1,
                      maxLines: 5,
                      maxLength: 4000,
                      textCapitalization: TextCapitalization.sentences,
                      decoration: InputDecoration(
                        hintText: file == null ? 'Message' : 'Caption (optional)',
                        counterText: '',
                        isDense: true,
                        border: const OutlineInputBorder(borderRadius: BorderRadius.all(Radius.circular(24))),
                      ),
                    ),
                  ),
                  const SizedBox(width: 4),
                  IconButton.filled(
                    key: const Key('chat_send'),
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

/// One message: my own on the right, others on the left with their name.
class MessageBubble extends ConsumerWidget {
  const MessageBubble(this.m, {super.key, required this.mine, this.onMenu, required this.onUpdated});
  final ChatMessage m;
  final bool mine;
  final VoidCallback? onMenu; // long-press
  final ValueChanged<ChatMessage> onUpdated;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final scheme = Theme.of(context).colorScheme;
    final text = Theme.of(context).textTheme;
    final staff = m.sender.role != 'student';
    Widget content;
    if (m.removed) {
      content = Text(
        m.removedBy == null || m.removedBy == m.sender.fullName
            ? 'Message removed'
            : 'Message removed by ${m.removedBy}',
        key: Key('removed_${m.id}'),
        style: const TextStyle(fontStyle: FontStyle.italic),
      );
    } else if (m.poll != null) {
      content = PollCard(m, onUpdated: onUpdated);
    } else {
      content = Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          if (m.type == 'image' && m.file != null) ChatPhoto(m.file!),
          if (m.type == 'file' && m.file != null) ChatFileCard(m.file!),
          if (m.body != null) Padding(padding: const EdgeInsets.only(top: 2), child: Text(m.body!)),
        ],
      );
    }
    final bubble = ConstrainedBox(
      constraints: BoxConstraints(maxWidth: MediaQuery.sizeOf(context).width * (mine ? 0.82 : 0.74)),
      child: GestureDetector(
        key: Key('msg_${m.id}'),
        onLongPress: onMenu,
        child: Container(
          margin: const EdgeInsets.symmetric(vertical: 4),
          padding: const EdgeInsets.fromLTRB(12, 8, 12, 6),
          decoration: BoxDecoration(
            color: mine ? scheme.primaryContainer : scheme.surfaceContainerHigh,
            borderRadius: BorderRadius.only(
              topLeft: const Radius.circular(16),
              topRight: const Radius.circular(16),
              bottomLeft: Radius.circular(mine ? 16 : 4),
              bottomRight: Radius.circular(mine ? 4 : 16),
            ),
          ),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.start,
            children: [
              if (!mine)
                Padding(
                  padding: const EdgeInsets.only(bottom: 2),
                  child: Text(
                    staff
                        ? '${m.sender.fullName} · ${m.sender.role == 'admin' ? 'Admin' : 'Teacher'}'
                        : m.sender.fullName,
                    style: text.labelMedium?.copyWith(color: staff ? scheme.primary : scheme.secondary),
                  ),
                ),
              content,
              Align(
                alignment: Alignment.centerRight,
                child: Text(niceDateTime(m.createdAt), style: text.labelSmall),
              ),
            ],
          ),
        ),
      ),
    );
    return Align(
      alignment: mine ? Alignment.centerRight : Alignment.centerLeft,
      child: mine
          ? bubble
          : Row(
              mainAxisSize: MainAxisSize.min,
              crossAxisAlignment: CrossAxisAlignment.end,
              children: [
                Padding(
                  padding: const EdgeInsets.only(bottom: 4, right: 6),
                  child: PersonAvatar(
                    userId: m.sender.id,
                    name: m.sender.fullName,
                    photoId: m.sender.photoId,
                    radius: 14,
                  ),
                ),
                Flexible(child: bubble),
              ],
            ),
    );
  }
}

/// A document in a message: the top of its first page (only a PDF has one), its kind, pages and size.
class ChatFileCard extends ConsumerWidget {
  const ChatFileCard(this.f, {super.key});
  final FileInfo f;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final scheme = Theme.of(context).colorScheme;
    final kind = kindOf(f.mimeType);
    final preview = kind == FileKind.pdf ? ref.watch(previewProvider(f.id)) : null;
    final pages = preview?.value?.pages ?? 0;
    // the place is kept while the picture loads, so the messages don't jump
    final showPage = preview != null && (preview.isLoading || preview.value != null);
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 4),
      child: SizedBox(
        width: 250,
        child: Material(
          color: scheme.surface,
          clipBehavior: Clip.antiAlias,
          shape: RoundedRectangleBorder(
            borderRadius: BorderRadius.circular(10),
            side: BorderSide(color: scheme.outlineVariant),
          ),
          child: InkWell(
            key: Key('chat_file_${f.id}'),
            onTap: () => openFile(context, f),
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (showPage)
                  Container(
                    key: Key('chat_page_${f.id}'),
                    height: 140,
                    color: Colors.white,
                    child: preview.value == null
                        ? null
                        : Image.memory(
                            preview.value!.picture,
                            fit: BoxFit.cover,
                            alignment: Alignment.topCenter,
                            excludeFromSemantics: true,
                            errorBuilder: (_, _, _) => const SizedBox.shrink(),
                          ),
                  ),
                Padding(
                  padding: const EdgeInsets.all(10),
                  child: Row(
                    children: [
                      Icon(switch (kind) {
                        FileKind.pdf => Icons.picture_as_pdf_outlined,
                        FileKind.image => Icons.image_outlined,
                        _ => Icons.description_outlined,
                      }, size: 28),
                      const SizedBox(width: 10),
                      Expanded(
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.start,
                          children: [
                            Text(f.name, maxLines: 2, overflow: TextOverflow.ellipsis),
                            Text(
                              [
                                f.kindName,
                                if (pages > 0) pages == 1 ? '1 page' : '$pages pages',
                                f.sizeText,
                              ].join(' · '),
                              style: Theme.of(context).textTheme.bodySmall,
                            ),
                          ],
                        ),
                      ),
                    ],
                  ),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class ChatPhoto extends ConsumerWidget {
  const ChatPhoto(this.f, {super.key});
  final FileInfo f;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final photo = ref.watch(photoProvider(f.id));
    return GestureDetector(
      key: Key('chat_photo_${f.id}'),
      onTap: () => openFile(context, f),
      child: ClipRRect(
        borderRadius: BorderRadius.circular(10),
        child: SizedBox(
          width: 220,
          height: 160,
          child: photo.when(
            data: (bytes) =>
                Image.memory(bytes, fit: BoxFit.cover, errorBuilder: (_, _, _) => _photoPlaceholder(context, f.name)),
            loading: () => const Center(child: CircularProgressIndicator()),
            error: (_, _) => _photoPlaceholder(context, f.name),
          ),
        ),
      ),
    );
  }

  Widget _photoPlaceholder(BuildContext context, String name) => ColoredBox(
    color: Theme.of(context).colorScheme.surfaceContainerHighest,
    child: Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          const Icon(Icons.photo_outlined),
          Text(name, overflow: TextOverflow.ellipsis),
        ],
      ),
    ),
  );
}

// ---------------------------------------------------------------------------
// Polls
// ---------------------------------------------------------------------------
class PollCard extends ConsumerStatefulWidget {
  const PollCard(this.m, {super.key, required this.onUpdated});
  final ChatMessage m;
  final ValueChanged<ChatMessage> onUpdated;
  @override
  ConsumerState<PollCard> createState() => _PollCardState();
}

class _PollCardState extends ConsumerState<PollCard> {
  Set<int>? _picked; // null = what the server says I voted
  bool _sending = false;

  Poll get poll => widget.m.poll!;

  Future<void> _vote(Set<int> ids) async {
    setState(() => _sending = true);
    final m = await attempt(
      context,
      () => ref.read(announcementRepositoryProvider).vote(poll.id, ids.toList()..sort()),
    );
    if (!mounted) return;
    setState(() {
      _sending = false;
      if (m != null) _picked = null;
    });
    if (m != null) widget.onUpdated(m);
  }

  void _tap(PollOption o) {
    if (!poll.canVote || _sending) return;
    if (!poll.allowMultiple) {
      _vote({o.id}); // one choice: tapping votes (or changes the vote)
      return;
    }
    final now = {...(_picked ?? poll.myVotes.toSet())};
    if (!now.remove(o.id)) now.add(o.id);
    setState(() => _picked = now);
  }

  Future<void> _showVoters() async {
    final list = await attempt(context, () => ref.read(announcementRepositoryProvider).voters(poll.id));
    if (list == null || !mounted) return;
    await showModalBottomSheet<void>(
      context: context,
      isScrollControlled: true,
      builder: (context) => SafeArea(
        child: ListView(
          key: const Key('poll_voters'),
          shrinkWrap: true,
          padding: const EdgeInsets.all(16),
          children: [
            Text(poll.question, style: Theme.of(context).textTheme.titleMedium),
            for (final v in list) ...[
              const SizedBox(height: 12),
              Text('${v.optionText} (${v.students.length})', style: const TextStyle(fontWeight: FontWeight.w600)),
              if (v.students.isEmpty) const Text('No votes'),
              for (final s in v.students) Text('• ${s.fullName} (${s.loginId})'),
            ],
          ],
        ),
      ),
    );
  }

  @override
  Widget build(BuildContext context) {
    final p = poll;
    final text = Theme.of(context).textTheme;
    final picked = _picked ?? p.myVotes.toSet();
    final staff = roleOf(ref) != Role.student;
    final changed = _picked != null && !_sameSet(_picked!, p.myVotes.toSet());
    return Column(
      key: Key('poll_${p.id}'),
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        Row(
          children: [
            const Icon(Icons.poll_outlined, size: 18),
            const SizedBox(width: 6),
            Expanded(child: Text(p.question, style: text.titleSmall)),
          ],
        ),
        Text(
          [
            p.allowMultiple ? 'Pick one or more' : 'Pick one',
            if (!p.isOpen) 'Closed' else if (p.closesAt != null) 'Closes ${niceDateTime(p.closesAt!)}',
            '${p.voters} voted',
          ].join(' · '),
          key: Key('poll_info_${p.id}'),
          style: text.bodySmall,
        ),
        const SizedBox(height: 6),
        for (final o in p.options)
          InkWell(
            key: Key('poll_option_${o.id}'),
            onTap: p.canVote ? () => _tap(o) : null,
            child: Padding(
              padding: const EdgeInsets.symmetric(vertical: 4),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Row(
                    children: [
                      if (p.canVote || p.myVotes.isNotEmpty)
                        Icon(
                          picked.contains(o.id)
                              ? (p.allowMultiple ? Icons.check_box : Icons.radio_button_checked)
                              : (p.allowMultiple ? Icons.check_box_outline_blank : Icons.radio_button_unchecked),
                          size: 20,
                        ),
                      const SizedBox(width: 6),
                      Expanded(child: Text(o.text)),
                      Text('${o.votes}', key: Key('poll_votes_${o.id}')),
                    ],
                  ),
                  const SizedBox(height: 3),
                  LinearProgressIndicator(value: p.share(o), minHeight: 5, borderRadius: BorderRadius.circular(3)),
                ],
              ),
            ),
          ),
        if (p.canVote && p.allowMultiple)
          Align(
            alignment: Alignment.centerRight,
            child: TextButton(
              key: Key('poll_submit_${p.id}'),
              onPressed: changed && picked.isNotEmpty && !_sending ? () => _vote(picked) : null,
              child: Text(p.myVotes.isEmpty ? 'Vote' : 'Change vote'),
            ),
          ),
        if (staff)
          Align(
            alignment: Alignment.centerRight,
            child: TextButton.icon(
              key: Key('poll_who_${p.id}'),
              onPressed: _showVoters,
              icon: const Icon(Icons.people_outline, size: 18),
              label: const Text('See who voted'),
            ),
          ),
      ],
    );
  }
}

bool _sameSet(Set<int> a, Set<int> b) => a.length == b.length && a.containsAll(b);

/// Teachers and admin: write a poll.
class NewPollScreen extends ConsumerStatefulWidget {
  const NewPollScreen({super.key, required this.offeringId});
  final int offeringId;
  @override
  ConsumerState<NewPollScreen> createState() => _NewPollScreenState();
}

class _NewPollScreenState extends ConsumerState<NewPollScreen> {
  static const maxOptions = 10;
  final _question = TextEditingController();
  final _options = [TextEditingController(), TextEditingController()];
  bool _multiple = false;
  DateTime? _closes; // local time
  bool _saving = false;
  String? _problem;

  @override
  void dispose() {
    _question.dispose();
    for (final c in _options) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _pickClosing() async {
    final now = DateTime.now();
    final day = await showDatePicker(
      context: context,
      firstDate: now,
      lastDate: now.add(const Duration(days: 365)),
      initialDate: _closes ?? now.add(const Duration(days: 1)),
    );
    if (day == null || !mounted) return;
    final time = await showTimePicker(context: context, initialTime: const TimeOfDay(hour: 17, minute: 0));
    if (time == null || !mounted) return;
    setState(() => _closes = DateTime(day.year, day.month, day.day, time.hour, time.minute));
  }

  String? _check() {
    final q = _question.text.trim();
    final opts = [for (final c in _options) c.text.trim()].where((t) => t.isNotEmpty).toList();
    if (q.isEmpty) return 'Write the question.';
    if (opts.length < 2) return 'Give at least 2 options.';
    if (opts.map((o) => o.toLowerCase()).toSet().length != opts.length) return 'Two options are the same.';
    if (_closes != null && !_closes!.isAfter(DateTime.now())) return 'The closing time must be in the future.';
    return null;
  }

  Future<void> _save() async {
    final problem = _check();
    setState(() => _problem = problem);
    if (problem != null) return;
    setState(() => _saving = true);
    final made = await attempt(
      context,
      () => ref
          .read(announcementRepositoryProvider)
          .createPoll(
            widget.offeringId,
            question: _question.text.trim(),
            options: [for (final c in _options) c.text.trim()].where((t) => t.isNotEmpty).toList(),
            allowMultiple: _multiple,
            closesAt: _closes,
          ),
    );
    if (!mounted) return;
    setState(() => _saving = false);
    if (made != null) context.pop(made);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('New poll')),
    body: ListView(
      key: const Key('poll_form'),
      padding: const EdgeInsets.all(16),
      children: [
        TextField(
          key: const Key('poll_question'),
          controller: _question,
          maxLength: 500,
          decoration: const InputDecoration(labelText: 'Question'),
        ),
        for (var i = 0; i < _options.length; i++)
          Padding(
            padding: const EdgeInsets.only(bottom: 8),
            child: TextField(
              key: Key('poll_opt_$i'),
              controller: _options[i],
              maxLength: 200,
              decoration: InputDecoration(
                labelText: 'Option ${i + 1}',
                counterText: '',
                suffixIcon: _options.length > 2
                    ? IconButton(
                        key: Key('poll_opt_remove_$i'),
                        tooltip: 'Remove option',
                        icon: const Icon(Icons.close),
                        onPressed: () => setState(() => _options.removeAt(i).dispose()),
                      )
                    : null,
              ),
            ),
          ),
        if (_options.length < maxOptions)
          Align(
            alignment: Alignment.centerLeft,
            child: TextButton.icon(
              key: const Key('poll_add_option'),
              onPressed: () => setState(() => _options.add(TextEditingController())),
              icon: const Icon(Icons.add),
              label: const Text('Add option'),
            ),
          ),
        SwitchListTile(
          key: const Key('poll_multiple'),
          contentPadding: EdgeInsets.zero,
          title: const Text('Students may pick more than one'),
          value: _multiple,
          onChanged: (v) => setState(() => _multiple = v),
        ),
        ListTile(
          key: const Key('poll_closes'),
          contentPadding: EdgeInsets.zero,
          leading: const Icon(Icons.schedule),
          title: Text(_closes == null ? 'No closing time' : 'Closes ${niceDateTime(_closes!.toUtc())}'),
          subtitle: const Text('Optional: after this, no one can vote'),
          trailing: _closes == null
              ? const Icon(Icons.edit_calendar_outlined)
              : IconButton(
                  key: const Key('poll_closes_clear'),
                  tooltip: 'No closing time',
                  icon: const Icon(Icons.close),
                  onPressed: () => setState(() => _closes = null),
                ),
          onTap: _pickClosing,
        ),
        if (_problem != null)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Text(
              _problem!,
              key: const Key('poll_problem'),
              style: TextStyle(color: Theme.of(context).colorScheme.error),
            ),
          ),
        const SizedBox(height: 16),
        FilledButton.icon(
          key: const Key('poll_send'),
          onPressed: _saving ? null : _save,
          icon: const Icon(Icons.send),
          label: const Text('Send poll'),
        ),
      ],
    ),
  );
}
