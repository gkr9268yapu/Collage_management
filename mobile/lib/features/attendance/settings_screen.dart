import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/attendance_models.dart';
import '../admin/admin_common.dart';
import 'attendance_providers.dart';

final _settingsProvider = FutureProvider.autoDispose<List<AppSetting>>(
  (ref) => ref.read(attendanceRepositoryProvider).settings(),
);

/// Admin: the numbers behind attendance marks. The server checks every value again.
class AttendanceSettingsScreen extends ConsumerWidget {
  const AttendanceSettingsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final settings = ref.watch(_settingsProvider);
    return Scaffold(
      appBar: AppBar(title: const Text('Attendance settings')),
      body: AsyncView(
        value: settings,
        onRetry: () => ref.invalidate(_settingsProvider),
        data: (list) => _SettingsForm({for (final s in list) s.key: s.value}),
      ),
    );
  }
}

class _SettingsForm extends ConsumerStatefulWidget {
  const _SettingsForm(this.values);
  final Map<String, String> values;

  @override
  ConsumerState<_SettingsForm> createState() => _SettingsFormState();
}

/// (key, label, help, whole number?)
const _fields = [
  ('lp_weight', 'Late present (LP) counts as', '1 = same as present, 0.5 = half. Between 0 and 1.', false),
  ('late_streak_absent', 'LPs in a row that make 1 absent', 'Back-to-back class days. 0 = rule off.', true),
  ('attendance_max_marks', 'Marks for 100% attendance', 'Counts toward the subject total.', false),
  ('past_edit_days', 'Days teachers can still edit', 'Older days can only be changed by the admin.', true),
];

class _SettingsFormState extends ConsumerState<_SettingsForm> {
  final _form = GlobalKey<FormState>();
  late final Map<String, TextEditingController> _c = {
    for (final f in _fields) f.$1: TextEditingController(text: widget.values[f.$1] ?? ''),
  };
  bool _saving = false;

  @override
  void dispose() {
    for (final c in _c.values) {
      c.dispose();
    }
    super.dispose();
  }

  Future<void> _save() async {
    if (!_form.currentState!.validate()) return;
    final changes = <String, Object>{
      for (final f in _fields)
        if (_c[f.$1]!.text.trim() != widget.values[f.$1]) f.$1: num.parse(_c[f.$1]!.text.trim()),
    };
    if (changes.isEmpty) return showMessage(context, 'Nothing changed');
    setState(() => _saving = true);
    final saved = await attempt(context, () => ref.read(attendanceRepositoryProvider).saveSettings(changes));
    if (!mounted) return;
    setState(() => _saving = false);
    if (saved != null) {
      ref.invalidate(_settingsProvider);
      ref.invalidate(summaryProvider);
      showMessage(context, 'Settings saved');
    }
  }

  @override
  Widget build(BuildContext context) {
    return Form(
      key: _form,
      child: ListView(
        padding: const EdgeInsets.all(16),
        children: [
          const Text('These numbers decide how attendance turns into marks for every class.'),
          const SizedBox(height: 16),
          for (final (key, label, help, whole) in _fields)
            Padding(
              padding: const EdgeInsets.only(bottom: 16),
              child: TextFormField(
                key: Key('set_$key'),
                controller: _c[key],
                keyboardType: TextInputType.numberWithOptions(decimal: !whole),
                decoration: InputDecoration(labelText: label, helperText: help, helperMaxLines: 2),
                validator: (v) {
                  final n = num.tryParse(v?.trim() ?? '');
                  if (n == null || n < 0) return 'Enter a number';
                  if (whole && n != n.roundToDouble()) return 'Enter a whole number';
                  if (key == 'lp_weight' && n > 1) return 'Between 0 and 1';
                  return null;
                },
              ),
            ),
          FilledButton(key: const Key('save_settings'), onPressed: _saving ? null : _save, child: const Text('Save')),
        ],
      ),
    );
  }
}
