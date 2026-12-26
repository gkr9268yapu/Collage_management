import 'dart:async';

import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/login_models.dart';
import '../admin/admin_common.dart' show showMessage;
import '../office/office_common.dart' show sentence;
import 'auth_controller.dart';

enum _Page { email, code, backup }

/// The second step of the login on a new phone: the code from the email, or a backup code. The first time it asks
/// for an email address when the college has none.
class CodeScreen extends ConsumerStatefulWidget {
  const CodeScreen({super.key});

  @override
  ConsumerState<CodeScreen> createState() => _CodeScreenState();
}

class _CodeScreenState extends ConsumerState<CodeScreen> {
  final _text = TextEditingController();
  _Page? _chosen; // null = what the server says
  bool _busy = false;
  String? _problem;
  Timer? _timer;
  int _wait = 0; // seconds until a new code can be sent
  CodeStep? _counted;

  @override
  void dispose() {
    _timer?.cancel();
    _text.dispose();
    super.dispose();
  }

  void _count(CodeStep step) {
    if (identical(step, _counted)) return;
    _counted = step;
    _timer?.cancel();
    _wait = step.waitSeconds;
    if (_wait <= 0) return;
    final until = DateTime.now().add(Duration(seconds: _wait));
    _timer = Timer.periodic(const Duration(seconds: 1), (t) {
      final left = until.difference(DateTime.now()).inSeconds;
      if (left <= 0) t.cancel();
      if (mounted) setState(() => _wait = left < 0 ? 0 : left);
    });
  }

  void _go(_Page page, [String text = '']) => setState(() {
    _chosen = page;
    _problem = null;
    _text.text = text;
  });

  Future<void> _run(Future<String?> Function(AuthController auth) work, {String? done}) async {
    if (_busy) return;
    setState(() {
      _busy = true;
      _problem = null;
    });
    final problem = await work(ref.read(authControllerProvider.notifier));
    if (!mounted) return; // the login is finished, or it starts again
    setState(() {
      _busy = false;
      _problem = problem;
    });
    if (problem == null && done != null) showMessage(context, done);
  }

  Future<void> _submit(_Page page) async {
    final typed = _text.text.trim();
    if (typed.isEmpty) return setState(() => _problem = 'Please fill this in');
    FocusScope.of(context).unfocus();
    if (page != _Page.email) return _run((auth) => auth.finishLogin(typed));
    await _run((auth) => auth.setCodeEmail(typed));
    if (mounted && _problem == null) _go(_Page.code);
  }

  @override
  Widget build(BuildContext context) {
    final auth = ref.watch(authControllerProvider);
    if (auth is! NeedsCode) return const Scaffold();
    final step = auth.step;
    _count(step);
    final page = _chosen ?? (step.needsEmail ? _Page.email : _Page.code);
    final theme = Theme.of(context);
    final problem = _problem ?? (page == _Page.code ? step.problem : null);
    final (title, text, label, button) = switch (page) {
      _Page.email => (
        'Confirm your email',
        'Your account can change important things, so a new device needs a code by email. '
            'Type an email address that only you can open.',
        'Email address',
        'Send the code',
      ),
      _Page.backup => (
        'Backup code',
        'Type one of the backup codes you saved at your first login. Each one works once.',
        'Backup code',
        'Log in',
      ),
      _Page.code => (
        'Check your email',
        step.problem != null
            ? 'The code goes to ${step.email}.'
            : '${step.first ? 'We confirm once that this is your address.' : 'This phone is new for your account.'} '
                  'We sent a code with 6 numbers to ${step.email}. It works for ${step.minutes} minutes.',
        'Code',
        'Log in',
      ),
    };
    return PopScope(
      canPop: false,
      onPopInvokedWithResult: (popped, _) {
        if (popped || _busy) return;
        page == _Page.code || step.needsEmail ? ref.read(authControllerProvider.notifier).leaveCode() : _go(_Page.code);
      },
      child: Scaffold(
        key: const Key('code_screen'),
        body: SafeArea(
          child: Center(
            child: SingleChildScrollView(
              padding: const EdgeInsets.all(28),
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 420),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Icon(Icons.mark_email_unread_outlined, size: 48, color: theme.colorScheme.primary),
                    const SizedBox(height: 12),
                    Text(title, textAlign: TextAlign.center, style: theme.textTheme.headlineSmall),
                    const SizedBox(height: 12),
                    Text(text, textAlign: TextAlign.center),
                    const SizedBox(height: 28),
                    TextField(
                      key: Key('step_${page.name}'),
                      controller: _text,
                      autofocus: true,
                      autocorrect: false,
                      enableSuggestions: false,
                      maxLength: page == _Page.email ? 255 : 12,
                      keyboardType: switch (page) {
                        _Page.email => TextInputType.emailAddress,
                        _Page.code => TextInputType.number,
                        _Page.backup => TextInputType.visiblePassword, // letters and numbers, no suggestions
                      },
                      autofillHints: [if (page == _Page.email) AutofillHints.email else AutofillHints.oneTimeCode],
                      textCapitalization: page == _Page.backup
                          ? TextCapitalization.characters
                          : TextCapitalization.none,
                      textAlign: page == _Page.email ? TextAlign.start : TextAlign.center,
                      style: page == _Page.email
                          ? null
                          : theme.textTheme.headlineSmall?.copyWith(letterSpacing: 4, fontWeight: FontWeight.w600),
                      onSubmitted: (_) => _submit(page),
                      decoration: InputDecoration(labelText: label, counterText: ''),
                    ),
                    if (problem != null) ...[
                      const SizedBox(height: 12),
                      Text(
                        sentence(problem),
                        key: const Key('step_problem'),
                        textAlign: TextAlign.center,
                        style: TextStyle(color: theme.colorScheme.error),
                      ),
                    ],
                    const SizedBox(height: 20),
                    FilledButton(
                      key: const Key('step_save'),
                      onPressed: _busy ? null : () => _submit(page),
                      style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(52)),
                      child: _busy
                          ? const SizedBox.square(dimension: 22, child: CircularProgressIndicator(strokeWidth: 2.5))
                          : Text(button, style: const TextStyle(fontSize: 17)),
                    ),
                    const SizedBox(height: 12),
                    if (page == _Page.code)
                      TextButton(
                        key: const Key('step_resend'),
                        onPressed: _busy || _wait > 0
                            ? null
                            : () => _run((auth) => auth.resendCode(), done: 'We sent a new code'),
                        child: Text(_wait > 0 ? 'Send a new code in $_wait s' : 'Send a new code'),
                      ),
                    if (page == _Page.code && step.mayChangeEmail)
                      TextButton(
                        key: const Key('step_other_email'),
                        onPressed: _busy ? null : () => _go(_Page.email, step.email ?? ''),
                        child: const Text('Another email address'),
                      ),
                    if (page != _Page.email && step.backup)
                      TextButton(
                        key: const Key('step_backup_switch'),
                        onPressed: _busy ? null : () => _go(page == _Page.backup ? _Page.code : _Page.backup),
                        child: Text(page == _Page.backup ? 'Use a code by email' : 'Use a backup code'),
                      ),
                    TextButton(
                      key: const Key('step_again'),
                      onPressed: _busy ? null : () => ref.read(authControllerProvider.notifier).leaveCode(),
                      child: const Text('Start again'),
                    ),
                    if (page == _Page.code)
                      Padding(
                        padding: const EdgeInsets.only(top: 12),
                        child: Text(
                          step.first
                              ? 'No email? Look in the spam folder too.'
                              : 'No email, or no backup code? The person who gave you your access can help.',
                          textAlign: TextAlign.center,
                          style: theme.textTheme.bodySmall,
                        ),
                      ),
                  ],
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}

/// Ten codes in two columns, with a Copy button.
class BackupCodesView extends StatelessWidget {
  const BackupCodesView(this.codes, {super.key});
  final List<String> codes;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      mainAxisSize: MainAxisSize.min,
      children: [
        Container(
          key: const Key('backup_codes'),
          padding: const EdgeInsets.symmetric(vertical: 14, horizontal: 8),
          decoration: BoxDecoration(
            color: theme.colorScheme.secondaryContainer,
            borderRadius: BorderRadius.circular(12),
          ),
          child: SelectionArea(
            child: Column(
              children: [
                for (var i = 0; i < codes.length; i += 2)
                  Padding(
                    padding: const EdgeInsets.symmetric(vertical: 4),
                    child: Row(
                      children: [
                        for (final c in codes.skip(i).take(2))
                          Expanded(
                            child: Text(
                              c,
                              textAlign: TextAlign.center,
                              style: TextStyle(
                                fontFamily: 'monospace',
                                fontSize: 16,
                                fontWeight: FontWeight.w600,
                                color: theme.colorScheme.onSecondaryContainer,
                              ),
                            ),
                          ),
                      ],
                    ),
                  ),
              ],
            ),
          ),
        ),
        const SizedBox(height: 4),
        Align(
          alignment: Alignment.centerLeft,
          child: TextButton.icon(
            key: const Key('copy_codes'),
            onPressed: () async {
              await Clipboard.setData(ClipboardData(text: codes.join('\n')));
              if (context.mounted) showMessage(context, 'Copied');
            },
            icon: const Icon(Icons.copy, size: 18),
            label: const Text('Copy'),
          ),
        ),
      ],
    );
  }
}

/// After the first login with a code. They are shown only here.
class BackupCodesScreen extends ConsumerWidget {
  const BackupCodesScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final auth = ref.watch(authControllerProvider);
    if (auth is! SaveCodes) return const Scaffold();
    return Scaffold(
      appBar: AppBar(title: const Text('Your backup codes'), automaticallyImplyLeading: false),
      body: SafeArea(
        child: ListView(
          padding: const EdgeInsets.all(24),
          children: [
            const Text(
              'When you can’t open your email, one of these codes lets you in. Each one works once. '
              'Write them down or keep them somewhere safe, not on this phone only.',
            ),
            const SizedBox(height: 8),
            const Text('They are shown only now.', style: TextStyle(fontWeight: FontWeight.w600)),
            const SizedBox(height: 20),
            BackupCodesView(auth.codes),
            const SizedBox(height: 20),
            FilledButton(
              key: const Key('codes_saved'),
              onPressed: () => ref.read(authControllerProvider.notifier).codesSaved(),
              style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(52)),
              child: const Text('I saved them'),
            ),
          ],
        ),
      ),
    );
  }
}
