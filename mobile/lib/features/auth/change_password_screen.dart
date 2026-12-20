import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import 'auth_controller.dart';

const minPasswordLength = 8;

/// [forced] = the user logged in with a temporary password and must choose
/// their own before using the app.
class ChangePasswordScreen extends ConsumerStatefulWidget {
  const ChangePasswordScreen({super.key, this.forced = false});

  final bool forced;

  @override
  ConsumerState<ChangePasswordScreen> createState() => _ChangePasswordScreenState();
}

class _ChangePasswordScreenState extends ConsumerState<ChangePasswordScreen> {
  final _form = GlobalKey<FormState>();
  final _current = TextEditingController();
  final _new = TextEditingController();
  final _repeat = TextEditingController();
  bool _busy = false;
  String? _error;

  @override
  void dispose() {
    _current.dispose();
    _new.dispose();
    _repeat.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (_busy || !_form.currentState!.validate()) return;
    FocusScope.of(context).unfocus();
    setState(() {
      _busy = true;
      _error = null;
    });
    final error = await ref.read(authControllerProvider.notifier).changePassword(_current.text, _new.text);
    if (!mounted) return;
    setState(() {
      _busy = false;
      _error = error;
    });
    if (error == null && !widget.forced) {
      ScaffoldMessenger.of(context).showSnackBar(const SnackBar(content: Text('Password changed')));
      context.pop();
    }
    // forced: the router opens the home screen by itself once the change worked
  }

  String? _checkNew(String? v) {
    final value = v ?? '';
    if (value.length < minPasswordLength) return 'At least $minPasswordLength characters';
    if (value == _current.text) return 'Must be different from the current password';
    return null;
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(
        title: Text(widget.forced ? 'Set your password' : 'Change password'),
        automaticallyImplyLeading: !widget.forced,
        actions: [
          if (widget.forced)
            TextButton(
              onPressed: () => ref.read(authControllerProvider.notifier).logout(),
              child: const Text('Log out'),
            ),
        ],
      ),
      body: SafeArea(
        child: SingleChildScrollView(
          padding: const EdgeInsets.all(24),
          child: Form(
            key: _form,
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.stretch,
              children: [
                if (widget.forced) ...[
                  Text(
                    "You're using a temporary password from the college. "
                    'Choose your own password to continue.',
                    key: const Key('forced_note'),
                    style: theme.textTheme.bodyLarge,
                  ),
                  const SizedBox(height: 24),
                ],
                TextFormField(
                  key: const Key('current_password'),
                  controller: _current,
                  obscureText: true,
                  decoration: InputDecoration(labelText: widget.forced ? 'Temporary password' : 'Current password'),
                  validator: (v) => (v ?? '').isEmpty ? 'Enter your current password' : null,
                ),
                const SizedBox(height: 16),
                TextFormField(
                  key: const Key('new_password'),
                  controller: _new,
                  obscureText: true,
                  decoration: const InputDecoration(
                    labelText: 'New password',
                    helperText: 'At least $minPasswordLength characters',
                  ),
                  validator: _checkNew,
                ),
                const SizedBox(height: 16),
                TextFormField(
                  key: const Key('repeat_password'),
                  controller: _repeat,
                  obscureText: true,
                  decoration: const InputDecoration(labelText: 'Repeat new password'),
                  validator: (v) => v != _new.text ? "Passwords don't match" : null,
                  onFieldSubmitted: (_) => _submit(),
                ),
                if (_error != null) ...[
                  const SizedBox(height: 16),
                  Text(
                    _error!,
                    key: const Key('password_error'),
                    style: TextStyle(color: theme.colorScheme.error),
                  ),
                ],
                const SizedBox(height: 24),
                FilledButton(
                  key: const Key('save_password'),
                  onPressed: _busy ? null : _submit,
                  style: FilledButton.styleFrom(minimumSize: const Size.fromHeight(52)),
                  child: _busy
                      ? const SizedBox.square(dimension: 22, child: CircularProgressIndicator(strokeWidth: 2.5))
                      : const Text('Save password'),
                ),
              ],
            ),
          ),
        ),
      ),
    );
  }
}
