import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/push.dart';
import '../../data/assignment_models.dart' show FileInfo;
import '../../data/assignment_repository.dart' show PickedFile;
import '../../data/models.dart' show Role;
import '../../data/resource_models.dart';
import '../../data/resource_repository.dart';
import '../admin/admin_common.dart';
import '../assignments/assignment_providers.dart' show DeviceAttachmentAccess, attachmentAccessProvider;
import '../assignments/class_assignments_screen.dart' show roleOf;
import '../attendance/attendance_providers.dart' show classInfoProvider;
import '../auth/auth_controller.dart';
import '../files/file_viewer_screen.dart' show openFile;
import '../profile/profile_screen.dart' show openLinkProvider;
import 'material_screens.dart' show ResourceFeet;

final resourceRepositoryProvider = Provider<ResourceRepository>(
  (ref) => ResourceRepository(ref.read(apiClientProvider)),
);

final classResourcesProvider = FutureProvider.autoDispose.family<ClassResources, int>(
  (ref, offeringId) => ref.read(resourceRepositoryProvider).forClass(offeringId),
);

IconData _iconOf(FileInfo f) => switch (f.name.split('.').last.toLowerCase()) {
  'pdf' => Icons.picture_as_pdf_outlined,
  'ppt' || 'pptx' => Icons.slideshow_outlined,
  'xls' || 'xlsx' => Icons.table_chart_outlined,
  'jpg' || 'jpeg' || 'png' || 'heic' => Icons.image_outlined,
  'zip' => Icons.folder_zip_outlined,
  _ => Icons.description_outlined,
};

/// The documents and links of one class. Students open them; the class's teachers and the admin also
/// add, change and remove them.
class ResourcesScreen extends ConsumerStatefulWidget {
  const ResourcesScreen({super.key, required this.offeringId});
  final int offeringId;

  @override
  ConsumerState<ResourcesScreen> createState() => _ResourcesScreenState();
}

class _ResourcesScreenState extends ConsumerState<ResourcesScreen> {
  int get _id => widget.offeringId;
  StreamSubscription<PushMessage>? _push;

  @override
  void initState() {
    super.initState();
    // something new was added while this page is open: show it
    _push = ref.read(pushPlatformProvider).foreground.listen((m) {
      if (m.data['type'] == 'resource' && '${m.data['offering_id']}' == '$_id') {
        ref.invalidate(classResourcesProvider(_id));
      }
    });
  }

  @override
  void dispose() {
    _push?.cancel();
    super.dispose();
  }

  Future<void> _open(Resource r) async {
    final student = r.iOpened != null;
    if (r.file != null) {
      await openFile(context, r.file!); // the server counts it when the file is loaded
    } else {
      final told = student ? ref.read(resourceRepositoryProvider).opened(r.id) : null;
      told?.ignore(); // without internet the link itself says so
      final opened = await ref.read(openLinkProvider)(r.url!);
      if (!opened && mounted) showMessage(context, "This link can't be opened on this phone.");
      try {
        await told;
      } catch (_) {}
    }
    if (student && !r.iOpened! && mounted) ref.invalidate(classResourcesProvider(_id)); // shows the tick
  }

  Future<void> _remove(Resource r) async {
    final yes = await confirm(
      context,
      title: 'Remove ${r.title}?',
      message:
          'The students of this class can no longer open it. If you added it to other sections too, it stays there. '
          'You can get it back in the change history of the class.',
      yes: 'Remove',
      danger: true,
    );
    if (!yes || !mounted) return;
    final done = await attempt(context, () async {
      await ref.read(resourceRepositoryProvider).remove(r.id);
      return true;
    });
    ref.invalidate(classResourcesProvider(_id));
    if (done == true && mounted) showMessage(context, 'Removed');
  }

  @override
  Widget build(BuildContext context) {
    final info = ref.watch(classInfoProvider(_id)).value;
    final theme = Theme.of(context);

    Widget tile(Resource r, ClassResources d) => listCard(
      context,
      Column(
        children: [
          ListTile(
            key: Key('resource_${r.id}'),
            leading: Icon(r.file == null ? Icons.link : _iconOf(r.file!)),
            title: Text(r.title),
            subtitle: Text([r.facts, ?r.description].join('\n')),
            isThreeLine: r.description != null,
            trailing: d.canEdit
                ? PopupMenuButton<String>(
                    key: Key('resource_menu_${r.id}'),
                    onSelected: (v) => v == 'remove' ? _remove(r) : context.push('/resources/class/$_id/edit/${r.id}'),
                    itemBuilder: (_) => const [
                      PopupMenuItem(value: 'edit', child: Text('Change')),
                      PopupMenuItem(value: 'remove', child: Text('Remove')),
                    ],
                  )
                : Icon(r.file == null ? Icons.open_in_new : Icons.chevron_right),
            onTap: () => _open(r),
          ),
          ResourceFeet(r, canReact: d.canReact),
        ],
      ),
    );

    List<Widget> section(String title, String kind, List<Resource> items, ClassResources d) => [
      Row(
        children: [
          Expanded(child: Text(title, style: theme.textTheme.titleMedium)),
          if (d.canEdit)
            TextButton.icon(
              key: Key('add_$kind'),
              icon: const Icon(Icons.add),
              label: const Text('Add'),
              onPressed: () => context.push('/resources/class/$_id/new?kind=$kind'),
            ),
        ],
      ),
      if (items.isEmpty) EmptyNote('No ${title.toLowerCase()} yet.'),
      for (final r in items) tile(r, d),
      const SizedBox(height: 12),
    ];

    return Scaffold(
      appBar: AppBar(
        title: const Text('Resources'),
        actions: [
          if (roleOf(ref) != Role.student)
            IconButton(
              key: const Key('resource_changes'),
              tooltip: 'Change history',
              icon: const Icon(Icons.history_rounded),
              onPressed: () => context.push('/attendance/class/$_id/changes'),
            ),
        ],
      ),
      body: RefreshIndicator(
        onRefresh: () => ref.refresh(classResourcesProvider(_id).future),
        child: ListView(
          key: const Key('resources'),
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.all(16),
          children: [
            if (info != null) ...[
              Text(info.subject.name, style: theme.textTheme.titleLarge),
              Text(info.title),
              const SizedBox(height: 12),
            ],
            AsyncView(
              value: ref.watch(classResourcesProvider(_id)),
              onRetry: () => ref.invalidate(classResourcesProvider(_id)),
              data: (d) => Column(
                crossAxisAlignment: CrossAxisAlignment.stretch,
                children: [
                  if (roleOf(ref) == Role.student)
                    Padding(
                      padding: const EdgeInsets.only(bottom: 12),
                      child: Text(
                        'Your teacher sees which documents and links you have opened.',
                        key: const Key('teacher_sees'),
                        style: theme.textTheme.bodySmall,
                      ),
                    ),
                  ...section('Documents', 'document', d.documents, d),
                  ...section('Links and tools', 'link', d.links, d),
                ],
              ),
            ),
          ],
        ),
      ),
    );
  }
}

/// Teacher / admin: add a document or a link, or change one ([resourceId]).
class ResourceFormScreen extends ConsumerStatefulWidget {
  const ResourceFormScreen({super.key, required this.offeringId, this.link = false, this.resourceId});
  final int offeringId;
  final bool link;
  final int? resourceId;

  @override
  ConsumerState<ResourceFormScreen> createState() => _ResourceFormScreenState();
}

class _ResourceFormScreenState extends ConsumerState<ResourceFormScreen> {
  final _title = TextEditingController();
  final _url = TextEditingController();
  final _description = TextEditingController();
  final _alsoIn = <int>{};
  ClassResources? _class;
  Resource? _old;
  PickedFile? _file;
  String? _suggested; // the name taken from the file: a new file may replace it, a typed name stays
  bool _saving = false;

  bool get _link => _old == null ? widget.link : _old!.url != null;

  @override
  void initState() {
    super.initState();
    _load();
  }

  Future<void> _load() async {
    final d = await attempt(context, () => ref.read(resourceRepositoryProvider).forClass(widget.offeringId));
    if (!mounted) return;
    final old = widget.resourceId == null ? null : d?.find(widget.resourceId!);
    if (d == null || (widget.resourceId != null && old == null)) {
      if (d != null) showMessage(context, 'This was already removed');
      return context.pop();
    }
    setState(() {
      _class = d;
      _old = old;
      _title.text = old?.title ?? '';
      _url.text = old?.url?.toString() ?? '';
      _description.text = old?.description ?? '';
    });
  }

  @override
  void dispose() {
    _title.dispose();
    _url.dispose();
    _description.dispose();
    super.dispose();
  }

  Future<void> _pick() async {
    final files = await attempt(context, () => ref.read(attachmentAccessProvider).pickFiles());
    if (!mounted || files == null || files.isEmpty) return;
    final f = files.first;
    if (!DeviceAttachmentAccess.extensions.contains(f.name.split('.').last.toLowerCase())) {
      return showMessage(context, 'This kind of file is not allowed');
    }
    if (f.bytes.length > _class!.maxFileMb * 1024 * 1024) {
      return showMessage(context, '${f.name} is bigger than ${_class!.maxFileMb} MB');
    }
    if (files.length > 1) showMessage(context, 'One file at a time: ${f.name} was taken');
    setState(() {
      _file = f;
      if (_title.text.trim().isEmpty || _title.text == _suggested) {
        final name = f.name.replaceFirst(RegExp(r'\.[^.]+$'), '');
        _title.text = _suggested = name.length > 200 ? name.substring(0, 200) : name;
      }
    });
  }

  Future<void> _save() async {
    final title = _title.text.trim(), url = _url.text.trim();
    final missing = _old == null && !_link && _file == null
        ? 'Choose a file'
        : title.isEmpty
        ? 'Write a name'
        : _link && url.isEmpty
        ? 'Write the web address'
        : null;
    if (missing != null) return showMessage(context, missing);
    setState(() => _saving = true);
    final repo = ref.read(resourceRepositoryProvider);
    final done = await attempt(context, () async {
      if (_old != null) {
        await repo.change(_old!.id, title: title, description: _description.text.trim(), url: _link ? url : null);
      } else {
        await repo.add(
          widget.offeringId,
          title: title,
          description: _description.text.trim(),
          url: _link ? url : null,
          file: _file,
          alsoIn: _alsoIn,
        );
      }
      return true;
    });
    if (!mounted) return;
    setState(() => _saving = false);
    if (done != true) return;
    ref.invalidate(classResourcesProvider);
    showMessage(context, _old != null ? 'Saved' : (_link ? 'Link added' : 'Document added'));
    context.pop();
  }

  @override
  Widget build(BuildContext context) => Scaffold(
    appBar: AppBar(title: Text('${widget.resourceId == null ? 'Add' : 'Change'} ${_link ? 'link' : 'document'}')),
    body: _class == null
        ? const Center(child: CircularProgressIndicator())
        : ListView(
            padding: const EdgeInsets.all(16),
            children: [
              if (!_link && _old == null) ...[
                OutlinedButton.icon(
                  key: const Key('resource_pick'),
                  icon: const Icon(Icons.attach_file),
                  label: Text(_file == null ? 'Choose a file' : _file!.name, overflow: TextOverflow.ellipsis),
                  onPressed: _saving ? null : _pick,
                ),
                Padding(
                  padding: const EdgeInsets.only(top: 4, bottom: 16),
                  child: Text(
                    'PDF, PowerPoint, Word, Excel, photo, text or zip, up to ${_class!.maxFileMb} MB.',
                    style: Theme.of(context).textTheme.bodySmall,
                  ),
                ),
              ],
              TextField(
                key: const Key('resource_title'),
                controller: _title,
                maxLength: 200,
                decoration: const InputDecoration(labelText: 'Name', counterText: ''),
              ),
              const SizedBox(height: 12),
              if (_link) ...[
                TextField(
                  key: const Key('resource_url'),
                  controller: _url,
                  keyboardType: TextInputType.url,
                  autocorrect: false,
                  decoration: const InputDecoration(labelText: 'Web address', hintText: 'https://'),
                ),
                const SizedBox(height: 12),
              ],
              TextField(
                key: const Key('resource_description'),
                controller: _description,
                maxLength: 500,
                minLines: 2,
                maxLines: 5,
                decoration: const InputDecoration(labelText: 'Description (optional)', counterText: ''),
              ),
              if (_old == null && _class!.otherClasses.isNotEmpty) ...[
                const SizedBox(height: 16),
                Text('Add it to these sections too', style: Theme.of(context).textTheme.titleMedium),
                for (final c in _class!.otherClasses)
                  CheckboxListTile(
                    key: Key('also_${c.id}'),
                    contentPadding: EdgeInsets.zero,
                    title: Text('Section ${c.section}'),
                    value: _alsoIn.contains(c.id),
                    onChanged: _saving
                        ? null
                        : (on) => setState(() => on == true ? _alsoIn.add(c.id) : _alsoIn.remove(c.id)),
                  ),
              ],
              const SizedBox(height: 20),
              FilledButton(
                key: const Key('resource_save'),
                onPressed: _saving ? null : _save,
                child: Text(_saving ? (_file == null ? 'Saving…' : 'Uploading…') : (_old == null ? 'Add' : 'Save')),
              ),
            ],
          ),
  );
}
