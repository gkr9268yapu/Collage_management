/// Shared pieces for the admin screens: data providers, file access and dialogs.
library;

import 'dart:convert';

import 'package:file_picker/file_picker.dart';
import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/api_client.dart';
import '../../data/admin_models.dart';
import '../../data/admin_repository.dart';
import '../../data/assignment_models.dart' show niceDateTime;
import '../../data/models.dart';
import '../../data/new_student_models.dart';
import '../auth/auth_controller.dart';

// ---------- providers (cached lists; screens call ref.invalidate after a change) ----------
final adminRepositoryProvider = Provider<AdminRepository>((ref) => AdminRepository(ref.read(apiClientProvider)));

final programsProvider = FutureProvider<List<Program>>((ref) => ref.read(adminRepositoryProvider).programs());
final subjectsProvider = FutureProvider.family<List<Subject>, int>(
  (ref, programId) => ref.read(adminRepositoryProvider).subjects(programId),
);
final sectionsProvider = FutureProvider.family<List<Section>, int>(
  (ref, programId) => ref.read(adminRepositoryProvider).sections(programId),
);
final sessionsProvider = FutureProvider<List<AcademicSession>>((ref) async {
  final list = await ref.read(adminRepositoryProvider).sessions();
  return list..sort((a, b) => b.startDate.compareTo(a.startDate)); // newest first
});
final offeringsProvider = FutureProvider.family<List<Offering>, ({int? sessionId, int? programId})>(
  (ref, f) => ref.read(adminRepositoryProvider).offerings(sessionId: f.sessionId, programId: f.programId),
);
final offeringProvider = FutureProvider.family<Offering, int>(
  (ref, id) => ref.read(adminRepositoryProvider).offering(id),
);
final enrollmentsProvider = FutureProvider.family<List<EnrolledStudent>, int>(
  (ref, id) => ref.read(adminRepositoryProvider).enrollments(id),
);
final personProvider = FutureProvider.family<Person, ({Role role, int id})>(
  (ref, k) => ref.read(adminRepositoryProvider).person(k.role, k.id),
);

final newStudentsProvider = FutureProvider.autoDispose<NewStudentsPage>(
  (ref) => ref.read(adminRepositoryProvider).newStudents(),
);

/// Forget every cached class list (after classes, teachers or students changed).
void invalidateClasses(WidgetRef ref) {
  ref.invalidate(offeringsProvider);
  ref.invalidate(offeringProvider);
  ref.invalidate(enrollmentsProvider);
}

// ---------- files on the phone ----------
abstract class FileAccess {
  /// Lets the admin choose an import file (CSV, Excel .xlsx/.xls, .ods). null = cancelled.
  Future<PickedCsv?> pickCsv();

  /// Lets the admin choose where to save a text file. false = cancelled.
  Future<bool> saveText(String fileName, String text);

  /// The same for any other file (e.g. an Excel .xlsx). false = cancelled.
  Future<bool> saveBytes(String fileName, List<int> bytes, String mimeType);
}

class DeviceFileAccess implements FileAccess {
  @override
  Future<PickedCsv?> pickCsv() async {
    final file = await FilePicker.pickFile(
      type: FileType.custom,
      allowedExtensions: ['csv', 'xlsx', 'xls', 'ods', 'tsv', 'txt'],
    );
    if (file == null) return null;
    return PickedCsv(file.name, await file.readAsBytes());
  }

  @override
  Future<bool> saveText(String fileName, String text) => saveBytes(fileName, utf8.encode(text), 'text/csv');

  @override
  Future<bool> saveBytes(String fileName, List<int> bytes, String mimeType) async {
    final uri = await FilePicker.saveFile(fileName: fileName, bytes: Uint8List.fromList(bytes), mimeType: mimeType);
    return uri != null;
  }
}

final fileAccessProvider = Provider<FileAccess>((ref) => DeviceFileAccess());

// ---------- widgets and dialogs ----------

/// Shows loading / error (with "Try again") / the data.
class AsyncView<T> extends StatelessWidget {
  const AsyncView({super.key, required this.value, required this.data, required this.onRetry});

  final AsyncValue<T> value;
  final Widget Function(T data) data;
  final VoidCallback onRetry;

  @override
  Widget build(BuildContext context) => switch (value) {
    AsyncData(:final value) => data(value),
    AsyncError(:final error) => Center(
      child: Padding(
        padding: const EdgeInsets.all(24),
        child: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            Icon(Icons.cloud_off, size: 48, color: Theme.of(context).colorScheme.error),
            const SizedBox(height: 12),
            Text(errorText(error), textAlign: TextAlign.center),
            const SizedBox(height: 12),
            OutlinedButton(onPressed: onRetry, child: const Text('Try again')),
          ],
        ),
      ),
    ),
    _ => const Center(child: CircularProgressIndicator()),
  };
}

String errorText(Object error) => error is ApiException ? error.message : 'Something went wrong.';

class EmptyNote extends StatelessWidget {
  const EmptyNote(this.text, {super.key});
  final String text;
  @override
  Widget build(BuildContext context) => Padding(
    padding: const EdgeInsets.all(32),
    child: Text(text, textAlign: TextAlign.center, style: Theme.of(context).textTheme.bodyLarge),
  );
}

/// A short message at the bottom. A new message replaces the one showing (no waiting in line).
void showMessage(BuildContext context, String text) => ScaffoldMessenger.of(context)
  ..hideCurrentSnackBar()
  ..showSnackBar(SnackBar(content: Text(text)));

/// Shows a server problem. A list of problems (e.g. CSV lines) opens a dialog.
Future<void> showError(BuildContext context, Object error) async {
  if (error is ApiException && error.details.isNotEmpty) {
    await showDialog<void>(
      context: context,
      builder: (context) => AlertDialog(
        key: const Key('error_dialog'),
        title: Text(error.message),
        content: SizedBox(
          width: double.maxFinite,
          child: ListView(
            shrinkWrap: true,
            children: [
              for (final d in error.details)
                Padding(padding: const EdgeInsets.symmetric(vertical: 4), child: Text('• $d')),
            ],
          ),
        ),
        actions: [TextButton(onPressed: () => Navigator.pop(context), child: const Text('OK'))],
      ),
    );
  } else {
    showMessage(context, errorText(error));
  }
}

/// Runs a server action; shows the error if it fails. Returns the result or null.
Future<T?> attempt<T>(BuildContext context, Future<T> Function() action) async {
  try {
    return await action();
  } catch (e) {
    if (context.mounted) await showError(context, e);
    return null;
  }
}

Future<bool> confirm(
  BuildContext context, {
  required String title,
  required String message,
  String yes = 'Yes',
  bool danger = false,
}) async {
  final answer = await showDialog<bool>(
    context: context,
    builder: (context) => AlertDialog(
      title: Text(title),
      content: Text(message),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
        FilledButton(
          key: const Key('confirm_yes'),
          style: danger ? FilledButton.styleFrom(backgroundColor: Theme.of(context).colorScheme.error) : null,
          onPressed: () => Navigator.pop(context, true),
          child: Text(yes),
        ),
      ],
    ),
  );
  return answer == true;
}

Future<bool> confirmClearEmailStep(BuildContext context, String name) => confirm(
  context,
  title: 'Clear the email step of $name?',
  message:
      'Only when they lost their email and their backup codes. They are logged out everywhere. At the next login '
      'they type a new email address, so be sure that it is really this person who asks.',
  yes: 'Clear it',
  danger: true,
);

/// The one-time password of one new (or reset) account, with a Copy button.
Future<void> showTemporaryPassword(
  BuildContext context, {
  required String loginId,
  required String name,
  required String password,
  DateTime? validUntil,
}) {
  return showDialog<void>(
    context: context,
    barrierDismissible: false,
    builder: (context) => AlertDialog(
      key: const Key('temp_password_dialog'),
      title: const Text('Temporary password'),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          Text('$name\nLogin ID: $loginId'),
          const SizedBox(height: 16),
          SelectableText(
            password,
            key: const Key('temp_password'),
            style: const TextStyle(fontSize: 22, fontWeight: FontWeight.w700, fontFamily: 'monospace'),
          ),
          if (validUntil != null) ...[
            const SizedBox(height: 8),
            Text('Valid until ${niceDateTime(validUntil)}', key: const Key('temp_password_valid_until')),
          ],
          const SizedBox(height: 16),
          const Text(
            'It is shown only once. Give it to the person; they must choose their own password '
            'the first time they log in. After that date it stops working: tap Reset password '
            'to give a new one.',
          ),
        ],
      ),
      actions: [
        TextButton.icon(
          key: const Key('copy_password'),
          icon: const Icon(Icons.copy),
          label: const Text('Copy'),
          onPressed: () async {
            await Clipboard.setData(ClipboardData(text: password));
            if (context.mounted) showMessage(context, 'Copied');
          },
        ),
        FilledButton(onPressed: () => Navigator.pop(context), child: const Text('Done')),
      ],
    ),
  );
}

const xlsxMimeType = 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet';

/// ", valid until Fri 25 Dec 2026, 15:00" (all accounts of one import share the time).
String _validText(List<NewAccount> accounts) {
  final until = accounts.isEmpty ? null : accounts.first.validUntil;
  return until == null ? '' : ', valid until ${niceDateTime(until)}';
}

/// After an import: how many were added, and a button to save their passwords as an Excel file.
Future<void> showImportedAccounts(BuildContext context, WidgetRef ref, Role role, List<NewAccount> accounts) {
  final what = role == Role.student ? 'students' : 'teachers';
  var saved = false;
  return showDialog<void>(
    context: context,
    barrierDismissible: false,
    builder: (context) => StatefulBuilder(
      builder: (context, setState) => AlertDialog(
        key: const Key('import_done_dialog'),
        title: Text('${accounts.length} $what added'),
        content: Text(
          saved
              ? 'Passwords saved. Keep the file safe and delete it once everyone has logged in.'
              : 'Each new account has a temporary password, shown only now${_validText(accounts)}. '
                    'Save them as an Excel file to print or send to the departments.',
        ),
        actions: [
          TextButton.icon(
            key: const Key('save_passwords'),
            icon: const Icon(Icons.download),
            label: const Text('Save passwords as Excel'),
            onPressed: () async {
              final ok = await ref
                  .read(fileAccessProvider)
                  .saveBytes(
                    'new_${what}_passwords.xlsx',
                    passwordsExcel(accounts, sheetName: role == Role.student ? 'Students' : 'Teachers'),
                    xlsxMimeType,
                  );
              if (ok) setState(() => saved = true);
            },
          ),
          FilledButton(
            onPressed: () async {
              if (!saved &&
                  !await confirm(
                    context,
                    title: 'Close without saving?',
                    message: 'The temporary passwords cannot be shown again.',
                    yes: 'Close',
                  )) {
                return;
              }
              if (context.mounted) Navigator.pop(context);
            },
            child: const Text('Done'),
          ),
        ],
      ),
    ),
  );
}

// ---------- importing (students, teachers, timetable) ----------
/// Import step 1: choose a file, or paste rows copied from Excel / Google Sheets. null = cancelled.
Future<PickedCsv?> chooseImportData(BuildContext context, WidgetRef ref) async {
  final how = await showModalBottomSheet<String>(
    context: context,
    builder: (context) => SafeArea(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          ListTile(
            key: const Key('import_file'),
            leading: const Icon(Icons.upload_file),
            title: const Text('Choose a file'),
            subtitle: const Text('CSV, Excel (.xlsx, .xls) or .ods'),
            onTap: () => Navigator.pop(context, 'file'),
          ),
          ListTile(
            key: const Key('import_paste'),
            leading: const Icon(Icons.content_paste),
            title: const Text('Paste rows'),
            subtitle: const Text('Copied from Excel or Google Sheets, with the header row'),
            onTap: () => Navigator.pop(context, 'paste'),
          ),
        ],
      ),
    ),
  );
  if (!context.mounted) return null;
  if (how == 'file') return ref.read(fileAccessProvider).pickCsv();
  if (how != 'paste') return null;
  final text = await showDialog<String>(context: context, builder: (_) => const _PasteDialog());
  if (text == null || text.trim().isEmpty) return null;
  return PickedCsv('pasted.tsv', utf8.encode(text));
}

class _PasteDialog extends StatefulWidget {
  const _PasteDialog();

  @override
  State<_PasteDialog> createState() => _PasteDialogState();
}

class _PasteDialogState extends State<_PasteDialog> {
  final _text = TextEditingController();

  @override
  void dispose() {
    _text.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => AlertDialog(
    title: const Text('Paste rows'),
    content: TextField(
      key: const Key('paste_box'),
      controller: _text,
      autofocus: true,
      minLines: 6,
      maxLines: 12,
      style: const TextStyle(fontFamily: 'monospace', fontSize: 12),
      decoration: const InputDecoration(hintText: 'Select the rows in Excel (header row too), copy, and paste here'),
    ),
    actions: [
      TextButton(onPressed: () => Navigator.pop(context), child: const Text('Cancel')),
      FilledButton(
        key: const Key('paste_next'),
        onPressed: () => Navigator.pop(context, _text.text),
        child: const Text('Next'),
      ),
    ],
  );
}

/// Import step 2: show which columns were found and what will happen. true = go ahead.
Future<bool> confirmImport(
  BuildContext context, {
  required String title,
  required Map<String, String> columns,
  required List<String> lines,
  int show = 8,
}) async {
  final answer = await showDialog<bool>(
    context: context,
    builder: (context) => AlertDialog(
      key: const Key('import_preview'),
      title: Text(title),
      content: SingleChildScrollView(
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            const Text('Columns read:', style: TextStyle(fontWeight: FontWeight.w600)),
            for (final e in columns.entries) Text(e.key == e.value ? '• ${e.key}' : '• ${e.value}  →  ${e.key}'),
            const SizedBox(height: 12),
            for (final line in lines.take(show)) Text(line),
            if (lines.length > show) Text('… and ${lines.length - show} more'),
            const SizedBox(height: 12),
            const Text('Nothing is saved until you tap Import.'),
          ],
        ),
      ),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
        FilledButton(
          key: const Key('import_confirm'),
          onPressed: () => Navigator.pop(context, true),
          child: const Text('Import'),
        ),
      ],
    ),
  );
  return answer ?? false;
}

/// Explains the columns an import file needs.
Future<void> showCsvHelp(
  BuildContext context, {
  required String title,
  required String columns,
  required String notes,
}) => showDialog<void>(
  context: context,
  builder: (context) => AlertDialog(
    title: Text(title),
    content: SingleChildScrollView(
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.start,
        children: [
          const Text('Header row (our column names):'),
          const SizedBox(height: 6),
          SelectableText(columns, style: const TextStyle(fontFamily: 'monospace')),
          const SizedBox(height: 12),
          Text(notes),
        ],
      ),
    ),
    actions: [TextButton(onPressed: () => Navigator.pop(context), child: const Text('OK'))],
  ),
);

/// Dropdown of programs. [noneLabel] adds a choice with value null (e.g. "All programs").
class ProgramDropdown extends ConsumerWidget {
  const ProgramDropdown({
    super.key,
    required this.value,
    required this.onChanged,
    this.noneLabel,
    this.label = 'Program',
  });

  final int? value;
  final ValueChanged<int?> onChanged;
  final String? noneLabel;
  final String label;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final programs = ref.watch(programsProvider).value ?? const <Program>[];
    final known = programs.any((p) => p.id == value);
    return DropdownButtonFormField<int?>(
      initialValue: known ? value : null,
      isExpanded: true,
      decoration: InputDecoration(labelText: label),
      items: [
        if (noneLabel != null) DropdownMenuItem<int?>(value: null, child: Text(noneLabel!)),
        for (final p in programs)
          DropdownMenuItem<int?>(
            value: p.id,
            child: Text(p.label, overflow: TextOverflow.ellipsis),
          ),
      ],
      onChanged: onChanged,
    );
  }
}

/// Dropdown of a program's sections ("No section" = null).
class SectionDropdown extends ConsumerWidget {
  const SectionDropdown({
    super.key,
    required this.programId,
    required this.value,
    required this.onChanged,
    this.noneLabel = 'No section',
  });

  final int? programId;
  final int? value;
  final ValueChanged<int?> onChanged;
  final String noneLabel;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final sections = programId == null ? const <Section>[] : ref.watch(sectionsProvider(programId!)).value ?? const [];
    final known = sections.any((s) => s.id == value);
    return DropdownButtonFormField<int?>(
      key: ValueKey('section_for_$programId'),
      initialValue: known ? value : null,
      isExpanded: true,
      decoration: const InputDecoration(labelText: 'Section'),
      items: [
        DropdownMenuItem<int?>(value: null, child: Text(noneLabel)),
        for (final s in sections) DropdownMenuItem<int?>(value: s.id, child: Text(s.label)),
      ],
      onChanged: programId == null ? null : onChanged,
    );
  }
}

/// Small coloured label, e.g. "Deactivated".
class Tag extends StatelessWidget {
  const Tag(this.text, {super.key, this.color});
  final String text;
  final Color? color;
  @override
  Widget build(BuildContext context) {
    final c = color ?? Theme.of(context).colorScheme.secondary;
    return Container(
      margin: const EdgeInsets.only(left: 4),
      padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 2),
      decoration: BoxDecoration(color: c.withValues(alpha: 0.15), borderRadius: BorderRadius.circular(8)),
      child: Text(
        text,
        style: TextStyle(fontSize: 12, color: c, fontWeight: FontWeight.w600),
      ),
    );
  }
}

/// A card for lists: a gap below it and a thin border, so cards one under another stay apart.
/// (The app's card style has no margin or shadow because the home tiles need that.)
Widget listCard(BuildContext context, Widget child) => Card(
  margin: const EdgeInsets.only(bottom: 12),
  clipBehavior: Clip.antiAlias,
  shape: RoundedRectangleBorder(
    borderRadius: BorderRadius.circular(16),
    side: BorderSide(color: Theme.of(context).colorScheme.outlineVariant),
  ),
  child: child,
);
