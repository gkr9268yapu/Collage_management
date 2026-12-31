import 'package:flutter/services.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/config.dart';
import '../../core/theme.dart';
import '../profile/profile_screen.dart' show openPrivacyPolicy;
import 'auth_controller.dart';

/// One login page for everyone. The server finds the role from the ID.
class LoginScreen extends ConsumerStatefulWidget {
  const LoginScreen({super.key});

  @override
  ConsumerState<LoginScreen> createState() => _LoginScreenState();
}

class _LoginScreenState extends ConsumerState<LoginScreen> {
  final _form = GlobalKey<FormState>();
  final _id = TextEditingController();
  final _password = TextEditingController();
  bool _busy = false;
  bool _hidePassword = true;
  String? _error;

  @override
  void initState() {
    super.initState();
    final auth = ref.read(authControllerProvider);
    if (auth is LoggedOut) _error = auth.message; // e.g. "Your session has ended"
  }

  @override
  void dispose() {
    _id.dispose();
    _password.dispose();
    super.dispose();
  }

  Future<void> _submit() async {
    if (_busy || !_form.currentState!.validate()) return;
    FocusScope.of(context).unfocus();
    setState(() {
      _busy = true;
      _error = null;
    });
    final error = await ref.read(authControllerProvider.notifier).login(_id.text, _password.text);
    if (!mounted) return;
    setState(() {
      _busy = false;
      _error = error;
    });
    // On success the router moves to the home screen by itself.
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final colors = theme.colorScheme;
    final button = vividColor(collegeColor);
    final accent = theme.brightness == Brightness.dark ? colors.primary : button;
    return AnnotatedRegion<SystemUiOverlayStyle>(
      value: SystemUiOverlayStyle.light, // the clock and battery stand on the photo
      child: Scaffold(
        body: SingleChildScrollView(
          physics: const ClampingScrollPhysics(),
          child: Column(
            crossAxisAlignment: CrossAxisAlignment.stretch,
            children: [
              const LoginHeader(),
              SafeArea(
                top: false,
                child: Center(
                  child: ConstrainedBox(
                    constraints: const BoxConstraints(maxWidth: 468),
                    child: Padding(
                      padding: const EdgeInsets.fromLTRB(24, 6, 24, 24),
                      child: Form(
                        key: _form,
                        child: Column(
                          crossAxisAlignment: CrossAxisAlignment.stretch,
                          children: [
                            Semantics(
                              header: true,
                              child: const Text(
                                'Log In',
                                style: TextStyle(fontSize: 30, height: 1.2, fontWeight: FontWeight.w700),
                              ),
                            ),
                            const SizedBox(height: 16),
                            _Field(
                              fieldKey: const Key('login_id'),
                              label: 'Student or Staff ID',
                              icon: Icons.person_outline,
                              accent: accent,
                              controller: _id,
                              action: TextInputAction.next,
                              validator: (v) => (v ?? '').trim().isEmpty ? 'Enter your ID' : null,
                            ),
                            const SizedBox(height: 16),
                            _Field(
                              fieldKey: const Key('password'),
                              label: 'Password',
                              icon: Icons.lock_outline,
                              accent: accent,
                              controller: _password,
                              hidden: _hidePassword,
                              action: TextInputAction.done,
                              onSubmitted: (_) => _submit(),
                              validator: (v) => (v ?? '').isEmpty ? 'Enter your password' : null,
                              end: Padding(
                                padding: const EdgeInsets.only(right: 6),
                                child: TextButton(
                                  key: const Key('show_password'),
                                  style: TextButton.styleFrom(foregroundColor: accent),
                                  onPressed: () => setState(() => _hidePassword = !_hidePassword),
                                  child: Text(
                                    _hidePassword ? 'Show' : 'Hide',
                                    semanticsLabel: _hidePassword ? 'Show password' : 'Hide password',
                                    style: const TextStyle(fontWeight: FontWeight.w600),
                                  ),
                                ),
                              ),
                            ),
                            if (_error != null) ...[
                              const SizedBox(height: 16),
                              Text(
                                _error!,
                                key: const Key('login_error'),
                                style: TextStyle(color: colors.error),
                                textAlign: TextAlign.center,
                              ),
                            ],
                            const SizedBox(height: 24),
                            FilledButton(
                              key: const Key('login_button'),
                              onPressed: _busy ? null : _submit,
                              style: FilledButton.styleFrom(
                                minimumSize: const Size.fromHeight(56),
                                backgroundColor: button,
                                foregroundColor: Colors.white,
                                disabledBackgroundColor: button.withValues(alpha: 0.6),
                                disabledForegroundColor: Colors.white,
                                elevation: 5,
                                shadowColor: button.withValues(alpha: 0.5),
                                shape: const RoundedRectangleBorder(borderRadius: _corners),
                              ),
                              child: _busy
                                  ? const SizedBox.square(
                                      dimension: 22,
                                      child: CircularProgressIndicator(strokeWidth: 2.5, color: Colors.white),
                                    )
                                  : const Row(
                                      mainAxisSize: MainAxisSize.min,
                                      children: [
                                        Icon(Icons.login, size: 20),
                                        SizedBox(width: 10),
                                        Flexible(
                                          child: Text(
                                            'Log in',
                                            style: TextStyle(fontSize: 17, fontWeight: FontWeight.w600),
                                          ),
                                        ),
                                      ],
                                    ),
                            ),
                            const SizedBox(height: 22),
                            Row(
                              crossAxisAlignment: CrossAxisAlignment.start,
                              children: [
                                Icon(Icons.info_outline, size: 20, color: accent),
                                const SizedBox(width: 12),
                                const Expanded(
                                  child: Text(
                                    'Forgot your password? The college office can give you a new temporary one.',
                                    style: TextStyle(height: 1.45),
                                  ),
                                ),
                              ],
                            ),
                            const SizedBox(height: 14),
                            LayoutBuilder(
                              builder: (context, box) => Row(
                                children: [
                                  const Expanded(child: Divider()),
                                  ConstrainedBox(
                                    constraints: BoxConstraints(maxWidth: box.maxWidth), // big letters go on a new line
                                    child: TextButton(
                                      key: const Key('login_privacy'),
                                      style: TextButton.styleFrom(foregroundColor: accent),
                                      onPressed: () => openPrivacyPolicy(context, ref),
                                      child: const Text('Privacy Policy', textAlign: TextAlign.center),
                                    ),
                                  ),
                                  const Expanded(child: Divider()),
                                ],
                              ),
                            ),
                          ],
                        ),
                      ),
                    ),
                  ),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

const _corners = BorderRadius.all(Radius.circular(11));

/// A box with its name above it, as on the website's login page.
class _Field extends StatelessWidget {
  const _Field({
    required this.fieldKey,
    required this.label,
    required this.icon,
    required this.accent,
    required this.controller,
    required this.action,
    required this.validator,
    this.hidden = false,
    this.onSubmitted,
    this.end,
  });

  final Key fieldKey;
  final String label;
  final IconData icon;
  final Color accent;
  final TextEditingController controller;
  final TextInputAction action;
  final FormFieldValidator<String> validator;
  final bool hidden;
  final ValueChanged<String>? onSubmitted;
  final Widget? end;

  @override
  Widget build(BuildContext context) => Column(
    crossAxisAlignment: CrossAxisAlignment.stretch,
    children: [
      ExcludeSemantics(
        child: Text(label, style: const TextStyle(fontSize: 15, fontWeight: FontWeight.w500)),
      ),
      const SizedBox(height: 8),
      Semantics(
        label: label, // a screen reader says the name when it comes to the box
        child: TextFormField(
          key: fieldKey,
          controller: controller,
          obscureText: hidden,
          autocorrect: false,
          textInputAction: action,
          onFieldSubmitted: onSubmitted,
          validator: validator,
          autovalidateMode: AutovalidateMode.onUserInteractionIfError, // the message goes as soon as one types
          decoration: InputDecoration(
            contentPadding: const EdgeInsets.symmetric(vertical: 18),
            prefixIcon: Padding(
              padding: const EdgeInsets.only(left: 8, right: 4),
              child: Icon(icon, size: 22, color: accent),
            ),
            suffixIcon: end,
            border: const OutlineInputBorder(borderRadius: _corners),
            focusedBorder: OutlineInputBorder(
              borderRadius: _corners,
              borderSide: BorderSide(color: accent, width: 2),
            ),
          ),
        ),
      ),
    ],
  );
}

/// The top of the login page: the campus photo in the college colour, with the logo, the name and "Welcome Back!".
/// Its lower edge is the round top of the page below.
class LoginHeader extends StatelessWidget {
  const LoginHeader({
    super.key,
    this.photo = hasLoginPhoto ? const AssetImage(loginPhotoAsset) : null,
    this.logo = hasLoginLogo ? const AssetImage(loginLogoAsset) : null,
    this.fullName = collegeFullName,
    this.motto = collegeMotto,
  });

  final ImageProvider? photo, logo;
  final String fullName, motto;

  @override
  Widget build(BuildContext context) {
    final strong = vividColor(collegeColor);
    const nothing = SizedBox.shrink();
    const name = Text(
      collegeShortName,
      style: TextStyle(fontSize: 32, height: 1.1, fontWeight: FontWeight.w800, letterSpacing: 1),
    );
    return DefaultTextStyle.merge(
      style: const TextStyle(color: Colors.white),
      child: Stack(
        children: [
          Positioned.fill(child: ColoredBox(color: collegeColor)),
          if (photo != null)
            Positioned.fill(
              child: Image(
                image: photo!,
                fit: BoxFit.cover,
                excludeFromSemantics: true,
                gaplessPlayback: true,
                errorBuilder: (_, _, _) => nothing,
              ),
            ),
          Positioned.fill(
            child: DecoratedBox(
              decoration: BoxDecoration(
                gradient: LinearGradient(
                  begin: Alignment.topCenter,
                  end: Alignment.bottomCenter,
                  colors: photo == null
                      ? [strong, collegeColor]
                      : [collegeColor.withValues(alpha: 0.74), collegeColor.withValues(alpha: 0.48)],
                ),
              ),
            ),
          ),
          Positioned(
            left: 0,
            right: 0,
            bottom: -1, // no hair line between the two
            height: 27,
            child: DecoratedBox(
              decoration: BoxDecoration(
                color: Theme.of(context).scaffoldBackgroundColor,
                borderRadius: const BorderRadius.vertical(top: Radius.circular(26)),
              ),
            ),
          ),
          SafeArea(
            bottom: false,
            child: Center(
              heightFactor: 1,
              child: ConstrainedBox(
                constraints: const BoxConstraints(maxWidth: 468),
                child: SizedBox(
                  width: double.infinity,
                  child: Padding(
                    padding: const EdgeInsets.fromLTRB(24, 26, 24, 58),
                    child: Column(
                      crossAxisAlignment: CrossAxisAlignment.start,
                      children: [
                        if (logo == null)
                          name
                        else
                          Image(
                            image: logo!,
                            height: 38,
                            semanticLabel: collegeShortName,
                            errorBuilder: (_, _, _) => name,
                          ),
                        const SizedBox(height: 12),
                        Text(
                          fullName.toUpperCase(),
                          style: const TextStyle(fontSize: 14, fontWeight: FontWeight.w600, letterSpacing: 0.3),
                        ),
                        const SizedBox(height: 22),
                        Text.rich(
                          TextSpan(
                            text: 'Welcome ',
                            children: [
                              TextSpan(
                                text: 'Back!',
                                style: TextStyle(color: Colors.blue.shade100),
                              ),
                            ],
                          ),
                          style: const TextStyle(fontSize: 32, height: 1.15, fontWeight: FontWeight.w700),
                        ),
                        if (motto.isNotEmpty) ...[
                          const SizedBox(height: 8),
                          Text(motto, style: const TextStyle(fontSize: 16, fontWeight: FontWeight.w500)),
                        ],
                      ],
                    ),
                  ),
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}
