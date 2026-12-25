import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/device_lock.dart';
import '../home/home_screen.dart' show CollegeLogo;
import 'auth_controller.dart';

/// Away from the app for this long = it asks again. A shorter trip (copying a password into a message,
/// choosing a file) doesn't.
const lockAfter = Duration(minutes: 1);

/// Founder, management with access, and admin: the login is remembered for 30 days, but a lost phone must not
/// open their pages. So each time they open the app they show that it is them. Students and teachers never
/// see this. The page they were on waits behind the lock, with everything typed on it.
class LockGate extends ConsumerStatefulWidget {
  const LockGate({super.key, required this.child});
  final Widget child;

  @override
  ConsumerState<LockGate> createState() => _LockGateState();
}

class _LockGateState extends ConsumerState<LockGate> with WidgetsBindingObserver {
  DateTime? _left;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this); // before the pages: this one hears the Back button first
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    final now = ref.read(clockProvider)();
    switch (state) {
      case AppLifecycleState.hidden || AppLifecycleState.paused:
        _left ??= now;
      case AppLifecycleState.resumed:
        final left = _left;
        _left = null;
        // before "left": somebody turned the phone's clock back
        if (left != null && (now.isBefore(left) || now.difference(left) >= lockAfter)) {
          ref.read(provedProvider.notifier).set(false);
        }
      default:
    }
  }

  @override
  Future<bool> didPopRoute() async {
    if (!ref.read(lockedProvider)) return false;
    await SystemNavigator.pop(); // Back leaves the app; the page behind the lock stays as it is
    return true;
  }

  @override
  Widget build(BuildContext context) {
    final locked = ref.watch(lockedProvider);
    ref.listen(provedProvider, (_, proved) {
      if (proved) _left = null; // the phone's own PIN page counts as leaving the app: don't ask twice
    });
    return Stack(
      children: [
        Offstage(
          offstage: locked,
          child: ExcludeFocus(excluding: locked, child: widget.child),
        ),
        if (locked) const Positioned.fill(child: _LockScreen()),
      ],
    );
  }
}

class _LockScreen extends ConsumerStatefulWidget {
  const _LockScreen();

  @override
  ConsumerState<_LockScreen> createState() => _LockScreenState();
}

class _LockScreenState extends ConsumerState<_LockScreen> {
  final _password = TextEditingController();
  bool _asking = false;
  bool _withPassword = false; // the phone has no screen lock
  String? _problem;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addPostFrameCallback((_) => _ask());
  }

  @override
  void dispose() {
    _password.dispose();
    super.dispose();
  }

  Future<void> _ask() async {
    if (_asking || !mounted) return;
    setState(() => _asking = true);
    final proved = ref.read(provedProvider.notifier);
    final answer = await ref.read(deviceLockProvider).ask();
    if (!mounted) return; // logged out meanwhile
    if (answer == LockAnswer.yes) return proved.set(true);
    setState(() {
      _asking = false;
      _withPassword = answer == LockAnswer.none;
    });
  }

  Future<void> _tryPassword() async {
    if (_asking || _password.text.isEmpty) return;
    setState(() {
      _asking = true;
      _problem = null;
    });
    final problem = await ref.read(authControllerProvider.notifier).provePassword(_password.text);
    if (!mounted) return;
    setState(() {
      _asking = false;
      _problem = problem;
    });
  }

  @override
  Widget build(BuildContext context) {
    final auth = ref.watch(authControllerProvider);
    final theme = Theme.of(context);
    // an Overlay of its own: the text box needs one, and the one of the pages is behind the lock
    return Overlay.wrap(
      child: Scaffold(
        key: const Key('lock_screen'),
        body: SafeArea(
          child: Center(
            child: SingleChildScrollView(
              padding: const EdgeInsets.all(32),
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 360),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    Center(child: CollegeLogo(color: theme.colorScheme.onSurface, height: 56)),
                    const SizedBox(height: 32),
                    Icon(Icons.lock_outline, size: 48, color: theme.colorScheme.primary),
                    const SizedBox(height: 12),
                    Text(
                      auth is LoggedIn ? auth.user.fullName : '',
                      textAlign: TextAlign.center,
                      style: theme.textTheme.titleLarge,
                    ),
                    const SizedBox(height: 8),
                    Text(
                      _withPassword
                          ? 'This phone has no screen lock. Type your password to open the app.'
                          : 'Use your fingerprint, your face or the PIN of this phone to open the app.',
                      textAlign: TextAlign.center,
                    ),
                    const SizedBox(height: 24),
                    if (_withPassword) ...[
                      TextField(
                        key: const Key('lock_password'),
                        controller: _password,
                        obscureText: true,
                        autocorrect: false,
                        enableSuggestions: false,
                        onSubmitted: (_) => _tryPassword(),
                        decoration: InputDecoration(labelText: 'Password', errorText: _problem, errorMaxLines: 4),
                      ),
                      const SizedBox(height: 12),
                    ],
                    FilledButton.icon(
                      key: const Key('unlock'),
                      onPressed: _asking ? null : (_withPassword ? _tryPassword : _ask),
                      icon: Icon(_withPassword ? Icons.lock_open : Icons.fingerprint),
                      label: const Text('Open the app'),
                    ),
                    const SizedBox(height: 12),
                    TextButton(
                      key: const Key('lock_logout'),
                      onPressed: () => ref.read(authControllerProvider.notifier).logout(),
                      child: const Text('Log out'),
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
