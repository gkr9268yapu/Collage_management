/// Notices (Stage 19): the chat "Notices" on top of Announcement. The admin writes to everybody or to a part of the
/// college, a teacher to the own classes. Everybody else only reads. The rules are on the server.
library;

import 'dart:async';

import 'package:flutter/gestures.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/push.dart';
import '../../data/assignment_models.dart' show niceDateTime;
import '../../data/assignment_repository.dart' show PickedFile;
import '../../data/attendance_models.dart' show niceDate;
import '../../data/notice_models.dart';
import '../../data/notice_repository.dart';
import '../admin/admin_common.dart';
import '../assignments/assignment_providers.dart' show DeviceAttachmentAccess, attachmentAccessProvider;
import '../auth/auth_controller.dart';
import '../course/material_screens.dart' show Reader, ReadersList;
import '../home/home_providers.dart' show homeCardProvider;
import '../notifications/notification_providers.dart' show unreadCountProvider;
import '../profile/person_avatar.dart';
import '../profile/profile_screen.dart' show openLinkProvider;
import 'announcement_screens.dart' show ChatFileCard, ChatPhoto, UnreadBadge;

final noticeRepositoryProvider = Provider((ref) => NoticeRepository(ref.watch(apiClientProvider)));

/// The line "Notices": how many are new, the last one, and whether I may write.
final noticesChatProvider = FutureProvider.autoDispose<NoticesChat>((ref) => ref.read(noticeRepositoryProvider).chat());

final _readersProvider = FutureProvider.autoDispose.family<NoticeReaders, int>(
  (ref, id) => ref.read(noticeRepositoryProvider).people(id),
);

/// How often the open page asks for new notices. A phone with notifications doesn't wait for this.
const noticesRefreshEvery = Duration(seconds: 20);
const _maxFileMb = 10;

/// "New notice" in the top bar, only for who may write. Sent: the chat Notices opens.
class NewNoticeButton extends ConsumerWidget {
  const NewNoticeButton({super.key, this.onSent});
  final VoidCallback? onSent; // the chat Notices is open already

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    if (ref.watch(noticesChatProvider).value?.canWrite == null) return const SizedBox.shrink();
    return Padding(
      padding: const EdgeInsets.only(right: 8),
      child: TextButton.icon(
        key: const Key('new_notice'),
        icon: const Icon(Icons.add),
        label: const Text('New notice'),
        onPressed: () async {
          final sent = await context.push<bool>('/notices/new');
          if (sent != true || !context.mounted) return;
          onSent == null ? await context.push('/notices') : onSent!();
        },
      ),
    );
  }
}

/// The first line of Announcement.
class NoticesTile extends ConsumerWidget {
  const NoticesTile({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final chat = ref.watch(noticesChatProvider).value;
    return listCard(
      context,
      ListTile(
        key: const Key('notices_tile'),
        leading: const CircleAvatar(child: Icon(Icons.campaign_rounded)),
        title: const Text('Notices'),
        subtitle: Text(
          chat == null ? 'From the college and your teachers' : chat.lastText ?? 'No notices yet',
          maxLines: 2,
          overflow: TextOverflow.ellipsis,
        ),
        trailing: UnreadBadge(chat?.unread ?? 0, key: const Key('unread_notices')),
        onTap: () async {
          await context.push('/notices');
          if (context.mounted) ref.invalidate(noticesChatProvider);
        },
      ),
    );
  }
}

// ---------------------------------------------------------------------------
// The chat
// ---------------------------------------------------------------------------
class NoticesScreen extends ConsumerStatefulWidget {
  const NoticesScreen({super.key});

  @override
  ConsumerState<NoticesScreen> createState() => _NoticesScreenState();
}

class _NoticesScreenState extends ConsumerState<NoticesScreen> {
  List<Notice> _notices = []; // newest first
  final _fresh = <int>{}; // new when I came: they stay marked while I am here
  bool _loaded = false, _hasMore = false, _loadingOlder = false, _asking = false;
  Object? _error;
  Timer? _timer;
  StreamSubscription<PushMessage>? _push;
  late final AppLifecycleListener _lifecycle;

  NoticeRepository get _repo => ref.read(noticeRepositoryProvider);

  @override
  void initState() {
    super.initState();
    _refresh();
    _timer = Timer.periodic(noticesRefreshEvery, (_) {
      const away = {AppLifecycleState.hidden, AppLifecycleState.paused, AppLifecycleState.detached};
      if (!away.contains(WidgetsBinding.instance.lifecycleState)) _refresh();
    });
    _push = ref.read(pushPlatformProvider).foreground.listen((m) {
      if (const {'notice', 'class_notice'}.contains(m.data['type'])) _refresh();
    });
    _lifecycle = AppLifecycleListener(onResume: _refresh);
  }

  @override
  void dispose() {
    _timer?.cancel();
    _push?.cancel();
    _lifecycle.dispose();
    super.dispose();
  }

  /// The newest page. Older ones that were loaded already stay below it.
  Future<void> _refresh() async {
    if (_asking) return;
    _asking = true;
    try {
      final page = await _repo.page();
      if (!mounted) return;
      final end = page.notices.isEmpty ? 0 : page.notices.last.id;
      final older = page.hasMore ? _notices.where((n) => n.id < end).toList() : <Notice>[];
      setState(() {
        _error = null;
        _notices = [...page.notices, ...older];
        if (older.isEmpty) _hasMore = page.hasMore;
        _loaded = true;
      });
      _opened(page.notices);
    } catch (e) {
      if (mounted && !_loaded) setState(() => _error = e);
    } finally {
      _asking = false;
    }
  }

  Future<void> _older() async {
    setState(() => _loadingOlder = true);
    final page = await attempt(context, () => _repo.page(before: _notices.last.id));
    if (!mounted) return;
    setState(() {
      _loadingOlder = false;
      if (page == null) return;
      _notices = [..._notices, ...page.notices];
      _hasMore = page.hasMore;
    });
    if (page != null) _opened(page.notices);
  }

  /// They are on my screen: the server notes it, and the red numbers go away.
  Future<void> _opened(List<Notice> shown) async {
    final ids = [
      for (final n in shown)
        if (n.isNew) n.id,
    ];
    if (ids.isEmpty) return;
    _fresh.addAll(ids);
    try {
      await _repo.opened(ids);
      if (!mounted) return;
      ref.invalidate(unreadCountProvider);
      ref.invalidate(noticesChatProvider);
    } catch (_) {
      // they stay new on the server; the next look tries again
    }
  }

  void _changed() {
    ref.invalidate(homeCardProvider); // "Coming up"
    ref.invalidate(noticesChatProvider);
    _refresh();
  }

  Future<void> _edit(Notice n) async {
    final saved = await Navigator.of(context).push<bool>(MaterialPageRoute(builder: (_) => _ChangeNoticeScreen(n)));
    if (saved != true || !mounted) return;
    showMessage(context, 'Saved');
    _changed();
  }

  Future<void> _remove(Notice n) async {
    final yes = await confirm(
      context,
      title: 'Remove this notice?',
      message: 'It is gone for everybody, also from Home and the bell. You can get it back in the change history.',
      yes: 'Remove',
      danger: true,
    );
    if (!yes || !mounted) return;
    final done = await attempt(context, () async {
      await _repo.remove(n.id);
      return true;
    });
    if (!mounted) return;
    if (done == true) {
      setState(() => _notices = [..._notices.where((x) => x.id != n.id)]);
      showMessage(context, 'Notice removed');
    }
    _changed();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(
      title: const Text('Notices'),
      actions: [NewNoticeButton(onSent: _changed)],
    ),
    body: _error != null
        ? AsyncView<void>(
            value: AsyncError(_error!, StackTrace.empty),
            data: (_) => const SizedBox(),
            onRetry: () {
              setState(() => _error = null);
              _refresh();
            },
          )
        : !_loaded
        ? const Center(child: CircularProgressIndicator())
        : RefreshIndicator(
            onRefresh: _refresh,
            child: _notices.isEmpty
                ? ListView(key: const Key('notices'), children: const [EmptyNote('No notices yet.')])
                : ListView.builder(
                    key: const Key('notices'),
                    reverse: true, // like a chat: the newest at the bottom
                    physics: const AlwaysScrollableScrollPhysics(),
                    padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
                    itemCount: _notices.length + 1,
                    itemBuilder: (context, i) {
                      if (i < _notices.length) {
                        final n = _notices[i];
                        return _NoticeCard(
                          n,
                          fresh: _fresh.contains(n.id),
                          onEdit: () => _edit(n),
                          onRemove: () => _remove(n),
                        );
                      }
                      if (_hasMore) {
                        return Center(
                          child: TextButton(
                            key: const Key('notices_older'),
                            onPressed: _loadingOlder ? null : _older,
                            child: Text(_loadingOlder ? 'Loading…' : 'Show older notices'),
                          ),
                        );
                      }
                      return Padding(
                        padding: const EdgeInsets.only(bottom: 12),
                        child: Text(
                          'From the college and your teachers. Nobody answers here.',
                          textAlign: TextAlign.center,
                          style: Theme.of(context).textTheme.bodySmall,
                        ),
                      );
                    },
                  ),
          ),
  );
}

class _NoticeCard extends StatelessWidget {
  const _NoticeCard(this.n, {required this.fresh, required this.onEdit, required this.onRemove});
  final Notice n;
  final bool fresh;
  final VoidCallback onEdit, onRemove;

  @override
  Widget build(BuildContext context) {
    final text = Theme.of(context).textTheme, scheme = Theme.of(context).colorScheme;
    final photo = n.file != null && n.file!.mimeType.startsWith('image/') && n.file!.mimeType != 'image/heic';
    return listCard(
      context,
      Padding(
        key: Key('notice_${n.id}'),
        padding: const EdgeInsets.fromLTRB(14, 14, 14, 12),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Row(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                PersonAvatar(userId: n.writer.id, name: n.writer.fullName, photoId: n.writer.photoId),
                const SizedBox(width: 12),
                Expanded(
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Wrap(
                        crossAxisAlignment: WrapCrossAlignment.center,
                        runSpacing: 4,
                        children: [
                          Text(n.writer.fullName, style: text.titleSmall),
                          Tag(n.asAdmin ? 'Admin' : 'Teacher'),
                          if (fresh) Tag('New', color: scheme.primary),
                        ],
                      ),
                      Text('For: ${n.sentTo}', style: text.bodySmall),
                      Text(
                        '${niceDateTime(n.createdAt)}${n.changedAt == null ? '' : '. Changed ${niceDateTime(n.changedAt!)}'}',
                        style: text.bodySmall,
                      ),
                    ],
                  ),
                ),
                if (n.canChange)
                  PopupMenuButton<String>(
                    key: Key('notice_menu_${n.id}'),
                    onSelected: (v) => v == 'remove' ? onRemove() : onEdit(),
                    itemBuilder: (_) => const [
                      PopupMenuItem(value: 'change', child: Text('Change')),
                      PopupMenuItem(value: 'remove', child: Text('Remove')),
                    ],
                  ),
              ],
            ),
            if (n.eventDate != null)
              Padding(
                padding: const EdgeInsets.only(top: 12),
                child: Row(
                  children: [
                    Icon(Icons.event_rounded, size: 20, color: scheme.primary),
                    const SizedBox(width: 8),
                    Expanded(
                      child: Text(niceDate(n.eventDate!), style: const TextStyle(fontWeight: FontWeight.w700)),
                    ),
                  ],
                ),
              ),
            if (n.body.isNotEmpty) Padding(padding: const EdgeInsets.only(top: 10), child: LinkedText(n.body)),
            if (n.file != null)
              Padding(
                padding: const EdgeInsets.only(top: 10),
                child: Align(
                  alignment: Alignment.centerLeft,
                  child: photo ? ChatPhoto(n.file!) : ChatFileCard(n.file!),
                ),
              ),
            if (n.people != null)
              Align(
                alignment: Alignment.centerLeft,
                child: TextButton(
                  key: Key('notice_opened_${n.id}'),
                  style: TextButton.styleFrom(padding: const EdgeInsets.symmetric(horizontal: 4)),
                  onPressed: () => context.push('/opened/notice/${n.id}'),
                  child: Text('Opened by ${n.opened} of ${n.people}'),
                ),
              ),
          ],
        ),
      ),
    );
  }
}

/// A text whose web addresses open with a touch.
class LinkedText extends ConsumerStatefulWidget {
  const LinkedText(this.text, {super.key});
  final String text;

  @override
  ConsumerState<LinkedText> createState() => _LinkedTextState();
}

class _LinkedTextState extends ConsumerState<LinkedText> {
  static final _address = RegExp(r'https?://[^\s<>"]*[^\s<>".,;:!?)\]]');
  final _taps = <TapGestureRecognizer>[];

  void _forget() {
    for (final t in _taps) {
      t.dispose();
    }
    _taps.clear();
  }

  @override
  void dispose() {
    _forget();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    _forget();
    final text = widget.text, color = Theme.of(context).colorScheme.primary;
    final spans = <TextSpan>[];
    var at = 0;
    for (final m in _address.allMatches(text)) {
      final uri = Uri.tryParse(m[0]!);
      if (uri == null) continue;
      final tap = TapGestureRecognizer()..onTap = () => ref.read(openLinkProvider)(uri);
      _taps.add(tap);
      spans
        ..add(TextSpan(text: text.substring(at, m.start)))
        ..add(
          TextSpan(
            text: m[0],
            style: TextStyle(color: color, decoration: TextDecoration.underline),
            recognizer: tap,
          ),
        );
      at = m.end;
    }
    return Text.rich(
      TextSpan(
        children: [
          ...spans,
          TextSpan(text: text.substring(at)),
        ],
      ),
    );
  }
}

/// Who opened a notice; for who wrote it and for the admin.
class NoticeReadersScreen extends ConsumerWidget {
  const NoticeReadersScreen({super.key, required this.id});
  final int id;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    Reader reader(NoticeReader r) =>
        (person: r.person, when: r.openedAt == null ? null : niceDateTime(r.openedAt!), end: null);
    return Scaffold(
      appBar: AppBar(title: const Text('Who opened it')),
      body: RefreshIndicator(
        onRefresh: () => ref.refresh(_readersProvider(id).future),
        child: AsyncView(
          value: ref.watch(_readersProvider(id)),
          onRetry: () => ref.invalidate(_readersProvider(id)),
          data: (d) => ReadersList(notOpened: d.notOpened.map(reader).toList(), opened: d.opened.map(reader).toList()),
        ),
      ),
    );
  }
}

// ---------------------------------------------------------------------------
// Writing
// ---------------------------------------------------------------------------
const _audiences = {
  'all': 'Everybody',
  'programs': 'Programs',
  'sections': 'Sections',
  'subjects': 'Subjects',
  'classes': 'Classes',
};

class NewNoticeScreen extends ConsumerStatefulWidget {
  const NewNoticeScreen({super.key});

  @override
  ConsumerState<NewNoticeScreen> createState() => _NewNoticeScreenState();
}

class _NewNoticeScreenState extends ConsumerState<NewNoticeScreen> {
  final _body = TextEditingController();
  bool? _college; // false: a teacher, only the own classes
  NoticeChoices? _choices;
  Object? _error;
  String _audience = 'all';
  Set<int> _ids = {};
  bool _staff = false, _sending = false;
  DateTime? _date;
  PickedFile? _file;
  NoticeCount? _count;
  int _asked = 0; // only the answer to the last question counts

  NoticeRepository get _repo => ref.read(noticeRepositoryProvider);
  bool get _ready => _audience == 'all' || _ids.isNotEmpty;

  @override
  void initState() {
    super.initState();
    _load();
  }

  @override
  void dispose() {
    _body.dispose();
    super.dispose();
  }

  /// Back; after a reload of the page there is nothing behind it, then to the notices.
  void _leave() => context.canPop() ? context.pop(true) : context.go('/notices');

  Future<void> _load() async {
    setState(() => _error = null);
    try {
      final chat = await _repo.chat();
      final choices = await _repo.choices();
      if (!mounted) return;
      if (chat.canWrite == null) {
        showMessage(context, 'You cannot write notices now');
        return _leave();
      }
      setState(() {
        _college = chat.canWrite == 'college';
        _choices = choices;
        _audience = _college! ? 'all' : 'classes';
      });
      _ask();
    } catch (e) {
      if (mounted) setState(() => _error = e);
    }
  }

  /// How many get it. Asked again after every change of who gets it.
  Future<void> _ask() async {
    final nr = ++_asked;
    setState(() => _count = null);
    if (!_ready) return;
    final count = await attempt(
      context,
      () => _repo.count(_audience, _ids.toList(), withStaff: _audience == 'all' && _staff),
    );
    if (mounted && nr == _asked) setState(() => _count = count);
  }

  void _choose(void Function() change) {
    setState(change);
    _ask();
  }

  Future<void> _pick({required bool photo}) async {
    final files = ref.read(attachmentAccessProvider);
    final f = photo ? await files.pickPhoto() : (await files.pickFiles()).firstOrNull;
    if (f == null || !mounted) return;
    if (!DeviceAttachmentAccess.extensions.contains(f.name.split('.').last.toLowerCase())) {
      return showMessage(context, 'This kind of file is not allowed');
    }
    if (f.bytes.length > _maxFileMb * 1024 * 1024) {
      return showMessage(context, '${f.name} is bigger than $_maxFileMb MB');
    }
    setState(() => _file = f);
  }

  Future<void> _send() async {
    final body = _body.text.trim();
    final wrong = !_ready
        ? 'Choose who gets this notice'
        : body.isEmpty && _file == null
        ? 'Write a text, or add a file'
        : null;
    if (wrong != null) return showMessage(context, wrong);
    if (_count == null) return _ask(); // the number was not there: ask again first
    setState(() => _sending = true);
    final done = await attempt(context, () async {
      await _repo.send(
        audience: _audience,
        ids: _ids.toList(),
        withStaff: _audience == 'all' && _staff,
        body: body,
        eventDate: _date,
        file: _file,
      );
      return true;
    });
    if (!mounted) return;
    setState(() => _sending = false);
    if (done != true) return;
    ref.invalidate(homeCardProvider);
    ref.invalidate(noticesChatProvider);
    showMessage(context, 'Notice sent to ${_count!.all} ${_count!.all == 1 ? 'person' : 'people'}');
    _leave();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('New notice')),
    body: _error != null
        ? AsyncView<void>(value: AsyncError(_error!, StackTrace.empty), data: (_) => const SizedBox(), onRetry: _load)
        : _college == null
        ? const Center(child: CircularProgressIndicator())
        : _form(),
  );

  Widget _form() {
    final text = Theme.of(context).textTheme;
    final auth = ref.watch(authControllerProvider);
    final admin = auth is LoggedIn && auth.user.isAdmin;
    final list = _choices!.of[_audience] ?? const [];
    const gap = SizedBox(height: 20);
    return ListView(
      key: const Key('notice_form'),
      padding: const EdgeInsets.all(16),
      children: [
        Text('Who gets it', style: text.titleMedium),
        const SizedBox(height: 8),
        if (_college!)
          Wrap(
            spacing: 8,
            runSpacing: 4,
            children: [
              for (final MapEntry(:key, :value) in _audiences.entries)
                ChoiceChip(
                  key: Key('audience_$key'),
                  label: Text(value),
                  selected: _audience == key,
                  onSelected: _sending
                      ? null
                      : (_) => _choose(() {
                          _audience = key;
                          _ids = {};
                        }),
                ),
            ],
          ),
        if (_audience == 'all')
          CheckboxListTile(
            key: const Key('notice_staff'),
            contentPadding: EdgeInsets.zero,
            title: const Text('Also all other employees'),
            subtitle: const Text('HR, Reception, Management and the other offices'),
            value: _staff,
            onChanged: _sending ? null : (v) => _choose(() => _staff = v ?? false),
          )
        else if (list.isEmpty)
          const Padding(
            padding: EdgeInsets.symmetric(vertical: 12),
            child: Text('There is nothing to choose here in this session.'),
          )
        else if (list.length <= _few)
          for (final c in list)
            CheckboxListTile(
              key: Key('choice_${c.id}'),
              contentPadding: EdgeInsets.zero,
              title: Text(c.name),
              value: _ids.contains(c.id),
              onChanged: _sending
                  ? null
                  : (on) => _choose(() => _ids = on == true ? {..._ids, c.id} : ({..._ids}..remove(c.id))),
            )
        else
          ListTile(
            key: const Key('notice_choose'),
            contentPadding: EdgeInsets.zero,
            title: Text(_ids.isEmpty ? 'Choose ${_audiences[_audience]!.toLowerCase()}' : '${_ids.length} chosen'),
            subtitle: _ids.isEmpty
                ? null
                : Text(
                    [
                      for (final c in list)
                        if (_ids.contains(c.id)) c.name,
                    ].join(', '),
                    maxLines: 3,
                  ),
            trailing: const Icon(Icons.chevron_right),
            onTap: _sending
                ? null
                : () async {
                    final ids = await Navigator.of(context).push<Set<int>>(
                      MaterialPageRoute(
                        builder: (_) => _ChooseScreen(
                          title: _audiences[_audience]!,
                          list: list,
                          programs: _audience == 'programs' ? const [] : _choices!.of['programs']!,
                          chosen: _ids,
                        ),
                      ),
                    );
                    if (ids != null && mounted) _choose(() => _ids = ids);
                  },
          ),
        gap,
        TextField(
          key: const Key('notice_text'),
          controller: _body,
          maxLength: 4000,
          minLines: 4,
          maxLines: 12,
          textCapitalization: TextCapitalization.sentences,
          decoration: const InputDecoration(labelText: 'Text', alignLabelWithHint: true, counterText: ''),
        ),
        gap,
        if (_file != null)
          ListTile(
            key: const Key('notice_file'),
            contentPadding: EdgeInsets.zero,
            leading: const Icon(Icons.attach_file),
            title: Text(_file!.name, overflow: TextOverflow.ellipsis),
            trailing: IconButton(
              key: const Key('notice_file_clear'),
              tooltip: 'Remove the file',
              icon: const Icon(Icons.close),
              onPressed: _sending ? null : () => setState(() => _file = null),
            ),
          )
        else ...[
          Row(
            children: [
              Expanded(
                child: OutlinedButton.icon(
                  key: const Key('notice_photo'),
                  icon: const Icon(Icons.photo_outlined),
                  label: const Text('Photo'),
                  onPressed: _sending ? null : () => _pick(photo: true),
                ),
              ),
              const SizedBox(width: 12),
              Expanded(
                child: OutlinedButton.icon(
                  key: const Key('notice_pick'),
                  icon: const Icon(Icons.attach_file),
                  label: const Text('File'),
                  onPressed: _sending ? null : () => _pick(photo: false),
                ),
              ),
            ],
          ),
          const SizedBox(height: 4),
          Text('Optional, up to $_maxFileMb MB.', style: text.bodySmall),
        ],
        const SizedBox(height: 8),
        _DateTile(_date, onChanged: _sending ? null : (d) => setState(() => _date = d)),
        const SizedBox(height: 8),
        Text(
          'A notice does not cancel a class. ${admin ? 'Do that in Class control.' : 'Ask the admin for that.'}',
          key: const Key('notice_no_cancel'),
          style: text.bodyMedium,
        ),
        if (admin)
          Align(
            alignment: Alignment.centerLeft,
            child: TextButton(
              key: const Key('notice_control'),
              style: TextButton.styleFrom(padding: EdgeInsets.zero),
              onPressed: () => context.push('/office/class-control'),
              child: const Text('Open Class control'),
            ),
          ),
        gap,
        Text(
          !_ready
              ? 'Nobody is chosen yet.'
              : _count == null
              ? 'Counting…'
              : '${_count!.text} get${_count!.all == 1 || _count!.all == 0 ? 's' : ''} this notice.',
          key: const Key('notice_count'),
          style: text.titleSmall,
        ),
        const SizedBox(height: 12),
        FilledButton.icon(
          key: const Key('notice_send'),
          icon: const Icon(Icons.send),
          label: Text(_sending ? (_file == null ? 'Sending…' : 'Uploading…') : 'Send'),
          onPressed: _sending || _count?.all == 0 ? null : _send,
        ),
      ],
    );
  }
}

const _few = 8; // so many stand on the page itself; more get their own page with a search

/// Ticks for programs, sections, subjects or classes, with a search and a filter.
class _ChooseScreen extends StatefulWidget {
  const _ChooseScreen({required this.title, required this.list, required this.programs, required this.chosen});
  final String title;
  final List<NoticeChoice> list, programs;
  final Set<int> chosen;

  @override
  State<_ChooseScreen> createState() => _ChooseScreenState();
}

class _ChooseScreenState extends State<_ChooseScreen> {
  late final Set<int> _ids = {...widget.chosen};
  String _find = '';
  int? _program;

  @override
  Widget build(BuildContext context) {
    final shown = [
      for (final c in widget.list)
        if ((_program == null || c.programId == _program) && c.name.toLowerCase().contains(_find.trim().toLowerCase()))
          c,
    ];
    final all = shown.isNotEmpty && shown.every((c) => _ids.contains(c.id));
    return Scaffold(
      appBar: AppBar(title: Text(widget.title)),
      body: Column(
        children: [
          Padding(
            padding: const EdgeInsets.fromLTRB(16, 12, 16, 4),
            child: TextField(
              key: const Key('choose_find'),
              decoration: const InputDecoration(hintText: 'Find', prefixIcon: Icon(Icons.search), isDense: true),
              onChanged: (v) => setState(() => _find = v),
            ),
          ),
          if (widget.programs.length > 1)
            SingleChildScrollView(
              scrollDirection: Axis.horizontal,
              padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 4),
              child: Row(
                children: [
                  for (final p in [null, ...widget.programs])
                    Padding(
                      padding: const EdgeInsets.only(right: 8),
                      child: ChoiceChip(
                        key: Key('choose_program_${p?.id}'),
                        label: Text(p == null ? 'All programs' : p.name.split(' · ').first),
                        selected: _program == p?.id,
                        onSelected: (_) => setState(() => _program = p?.id),
                      ),
                    ),
                ],
              ),
            ),
          Expanded(
            child: ListView(
              children: [
                if (shown.isEmpty) const EmptyNote('Nothing found.'),
                if (shown.length > 1)
                  CheckboxListTile(
                    key: const Key('choose_all'),
                    title: Text('All ${shown.length}', style: const TextStyle(fontWeight: FontWeight.w700)),
                    value: all,
                    onChanged: (_) => setState(
                      () => all ? _ids.removeAll(shown.map((c) => c.id)) : _ids.addAll(shown.map((c) => c.id)),
                    ),
                  ),
                for (final c in shown)
                  CheckboxListTile(
                    key: Key('choice_${c.id}'),
                    title: Text(c.name),
                    value: _ids.contains(c.id),
                    onChanged: (on) => setState(() => on == true ? _ids.add(c.id) : _ids.remove(c.id)),
                  ),
              ],
            ),
          ),
          SafeArea(
            top: false,
            child: Padding(
              padding: const EdgeInsets.all(16),
              child: SizedBox(
                width: double.infinity,
                child: FilledButton(
                  key: const Key('choose_done'),
                  onPressed: () => Navigator.pop(context, _ids),
                  child: Text(_ids.isEmpty ? 'Done' : 'Done, ${_ids.length} chosen'),
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// The date of the event, which can be left out.
class _DateTile extends StatelessWidget {
  const _DateTile(this.date, {required this.onChanged});
  final DateTime? date;
  final ValueChanged<DateTime?>? onChanged;

  @override
  Widget build(BuildContext context) => ListTile(
    key: const Key('notice_date'),
    contentPadding: EdgeInsets.zero,
    leading: const Icon(Icons.event),
    title: Text(date == null ? 'Date of the event (optional)' : niceDate(date!)),
    subtitle: const Text('It then stands on Home until this day is over'),
    trailing: date == null
        ? const Icon(Icons.edit_calendar)
        : IconButton(
            key: const Key('notice_date_clear'),
            tooltip: 'No date',
            icon: const Icon(Icons.close),
            onPressed: onChanged == null ? null : () => onChanged!(null),
          ),
    onTap: onChanged == null
        ? null
        : () async {
            final now = DateTime.now(), today = DateTime(now.year, now.month, now.day);
            final old = date;
            final v = await showDatePicker(
              context: context,
              initialDate: old ?? today,
              firstDate: old != null && old.isBefore(today) ? old : today,
              lastDate: DateTime(now.year + 2),
            );
            if (v != null) onChanged!(v);
          },
  );
}

class _ChangeNoticeScreen extends ConsumerStatefulWidget {
  const _ChangeNoticeScreen(this.n);
  final Notice n;

  @override
  ConsumerState<_ChangeNoticeScreen> createState() => _ChangeNoticeScreenState();
}

class _ChangeNoticeScreenState extends ConsumerState<_ChangeNoticeScreen> {
  late final _body = TextEditingController(text: widget.n.body);
  late DateTime? _date = widget.n.eventDate;
  bool _saving = false;

  @override
  void dispose() {
    _body.dispose();
    super.dispose();
  }

  Future<void> _save() async {
    final body = _body.text.trim();
    if (body.isEmpty && widget.n.file == null) return showMessage(context, 'Write a text');
    setState(() => _saving = true);
    final done = await attempt(context, () async {
      await ref.read(noticeRepositoryProvider).change(widget.n.id, body, _date);
      return true;
    });
    if (!mounted) return;
    setState(() => _saving = false);
    if (done == true) Navigator.pop(context, true);
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: const Text('Change notice')),
    body: ListView(
      padding: const EdgeInsets.all(16),
      children: [
        Text('For: ${widget.n.sentTo}. It then says “changed” and counts as new again, without another notification.'),
        const SizedBox(height: 16),
        TextField(
          key: const Key('notice_text'),
          controller: _body,
          maxLength: 4000,
          minLines: 4,
          maxLines: 12,
          decoration: const InputDecoration(labelText: 'Text', alignLabelWithHint: true, counterText: ''),
        ),
        const SizedBox(height: 8),
        _DateTile(_date, onChanged: _saving ? null : (d) => setState(() => _date = d)),
        const SizedBox(height: 16),
        FilledButton(
          key: const Key('notice_save'),
          onPressed: _saving ? null : _save,
          child: Text(_saving ? 'Saving…' : 'Save'),
        ),
      ],
    ),
  );
}
