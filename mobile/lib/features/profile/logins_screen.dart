import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/home_models.dart' show cardDate;
import '../../data/login_models.dart';
import '../admin/admin_common.dart';
import '../auth/auth_controller.dart';
import '../auth/code_screens.dart' show BackupCodesView;
import '../office/office_common.dart' show FormBox, askForm;

final myLoginsProvider = FutureProvider.autoDispose<MyLogins>((ref) => ref.read(authRepositoryProvider).myLogins());

const FormBox _passwordBox = (
  key: 'password',
  label: 'Your password',
  value: null,
  hint: null,
  min: 1,
  max: 128,
  lines: 1,
);

/// Another email address for people who log in with a code: one code from the new address, one from the old one,
/// so a stolen password is not enough. true = changed.
Future<bool> changeEmailWithCodes(BuildContext context, WidgetRef ref) async {
  final repo = ref.read(authRepositoryProvider);
  final auth = ref.read(authControllerProvider);
  final old = auth is LoggedIn ? auth.user.email : null;
  CodeStep? sent;
  final asked = await askForm(
    context,
    title: 'Change email',
    yes: 'Send the codes',
    intro: old == null
        ? 'We send a code to the new address.'
        : 'We send one code to your old address and one to the new address.',
    boxes: [
      (key: 'email', label: 'New email address', value: null, hint: null, min: 3, max: 255, lines: 1),
      _passwordBox,
    ],
    onSave: (typed) async => sent = await repo.askNewEmail(typed['email']!, typed['password']!),
  );
  final step = sent;
  if (!asked || step == null || !context.mounted) return false;
  final done = await askForm(
    context,
    title: 'Type the codes',
    yes: 'Change email',
    intro: step.problem,
    boxes: [
      (key: 'code_new', label: 'Code sent to ${step.email}', value: null, hint: null, min: 6, max: 12, lines: 1),
      if (!step.first)
        (
          key: 'code_old',
          label: 'Code sent to your old address',
          value: null,
          hint: step.backup ? 'Can’t open $old? Type a backup code here' : old,
          min: 6,
          max: 12,
          lines: 1,
        ),
    ],
    onSave: (typed) async {
      final user = await repo.changeEmail(step.ticket, typed['code_new']!, typed['code_old']);
      await ref.read(authControllerProvider.notifier).updateUser(user);
    },
  );
  if (done && context.mounted) showMessage(context, 'Your email address is changed');
  return done;
}

/// Profile → Where I am logged in: my phones and browsers. People who need a code also find their email address
/// and backup codes here.
class LoginsScreen extends ConsumerWidget {
  const LoginsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final value = ref.watch(myLoginsProvider);
    void refresh() => ref.invalidate(myLoginsProvider);
    return Scaffold(
      appBar: AppBar(title: const Text('Where I am logged in')),
      body: AsyncView(
        value: value,
        onRetry: refresh,
        data: (l) => RefreshIndicator(
          onRefresh: () async => refresh(),
          child: ListView(
            padding: const EdgeInsets.symmetric(vertical: 12),
            children: [
              const Padding(
                padding: EdgeInsets.fromLTRB(16, 4, 16, 8),
                child: Text('You don’t know one of these? Log it out, and change your password.'),
              ),
              for (final d in l.devices) _Device(d, codes: l.emailStep, onDone: refresh),
              if (l.emailStep) ...[
                const Divider(height: 32),
                Padding(
                  padding: const EdgeInsets.fromLTRB(16, 0, 16, 4),
                  child: Text('Safe login', style: Theme.of(context).textTheme.titleMedium),
                ),
                Padding(
                  padding: const EdgeInsets.symmetric(horizontal: 16),
                  child: Text(
                    'A new device needs your password and a code by email. After that it is known for ${l.knownDays} days.',
                  ),
                ),
                ListTile(
                  key: const Key('change_email'),
                  leading: const Icon(Icons.mail_outline),
                  title: const Text('Email for the codes'),
                  subtitle: Text(l.email ?? '–'),
                  trailing: const Text('Change'),
                  onTap: () async {
                    if (await changeEmailWithCodes(context, ref)) refresh();
                  },
                ),
                ListTile(
                  key: const Key('new_backup_codes'),
                  leading: const Icon(Icons.key_outlined),
                  title: const Text('Backup codes'),
                  subtitle: Text('${l.backupLeft} left. For when you can’t open your email'),
                  trailing: const Text('New codes'),
                  onTap: () => _newCodes(context, ref, refresh),
                ),
              ],
            ],
          ),
        ),
      ),
    );
  }

  Future<void> _newCodes(BuildContext context, WidgetRef ref, void Function() refresh) async {
    List<String>? made;
    final ok = await askForm(
      context,
      title: 'New backup codes',
      yes: 'Make new codes',
      intro: 'You get ten new codes. The old ones stop working.',
      boxes: [_passwordBox],
      onSave: (typed) async => made = await ref.read(authRepositoryProvider).newBackupCodes(typed['password']!),
    );
    final codes = made;
    if (!ok || codes == null || !context.mounted) return;
    await showDialog<void>(
      context: context,
      barrierDismissible: false,
      builder: (context) => AlertDialog(
        title: const Text('Your new backup codes'),
        scrollable: true,
        content: Column(
          mainAxisSize: MainAxisSize.min,
          children: [
            const Text('The old codes don’t work any more. These are shown only now.'),
            const SizedBox(height: 16),
            BackupCodesView(codes),
          ],
        ),
        actions: [
          FilledButton(
            key: const Key('codes_saved'),
            onPressed: () => Navigator.pop(context),
            child: const Text('I saved them'),
          ),
        ],
      ),
    );
    refresh();
  }
}

class _Device extends ConsumerWidget {
  const _Device(this.d, {required this.codes, required this.onDone});
  final LoginDevice d;
  final bool codes;
  final void Function() onDone;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final scheme = Theme.of(context).colorScheme;
    final word = d.loggedIn ? 'Log out' : 'Forget';
    final state = d.current ? 'This phone' : (d.loggedIn ? null : 'Logged out');
    return ListTile(
      key: Key('device_${d.id}'),
      isThreeLine: true,
      leading: Icon(d.isApp ? Icons.smartphone : Icons.computer),
      title: Text.rich(
        TextSpan(
          text: d.name,
          children: [
            if (state != null)
              TextSpan(
                text: '  $state',
                style: TextStyle(
                  fontSize: 13,
                  fontWeight: FontWeight.w600,
                  color: d.current ? scheme.primary : scheme.outline,
                ),
              ),
          ],
        ),
      ),
      subtitle: Text(
        [
          '${d.current ? 'In use now' : 'Last used ${cardDate(d.lastAt)}'}${d.ip == null ? '' : ', address ${d.ip}'}',
          'First login ${cardDate(d.firstAt)}',
          if (d.knownUntil case final t?) 'Needs a new code after ${cardDate(t)}',
        ].join('\n'),
      ),
      trailing: d.current
          ? null
          : TextButton(
              key: Key('log_out_${d.id}'),
              onPressed: () async {
                final sure = await confirm(
                  context,
                  title: '$word ${d.name}?',
                  message: codes
                      ? 'It stops working there at once. The next login there needs a code again.'
                      : 'It stops working there at once. To log in there again, the password is needed.',
                  yes: word,
                );
                if (!sure || !context.mounted) return;
                final done = await attempt(context, () async {
                  await ref.read(authRepositoryProvider).removeDevice(d.id);
                  return true;
                });
                if (done == true && context.mounted) showMessage(context, '${d.name} is logged out');
                onDone();
              },
              child: Text(word),
            ),
    );
  }
}
