import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/models.dart';
import '../admin/admin_common.dart' show showError;
import '../assignments/assignment_providers.dart' show attachmentAccessProvider;
import '../auth/auth_controller.dart';
import 'logins_screen.dart' show changeEmailWithCodes;
import 'person_avatar.dart';

final _emailPattern = RegExp(r'^[^@\s]+@[^@\s]+\.[^@\s]+$');
final _phonePattern = RegExp(r'^\+?[0-9][0-9 \-()]{4,28}$');

/// ☰ → Edit profile: my own photo, email and phone. Name, ID, program and section are changed by the
/// college office (they are official records); for a student also the email and phone (Stage 12a).
class EditProfileScreen extends ConsumerStatefulWidget {
  const EditProfileScreen({super.key});

  @override
  ConsumerState<EditProfileScreen> createState() => _EditProfileScreenState();
}

class _EditProfileScreenState extends ConsumerState<EditProfileScreen> {
  final _form = GlobalKey<FormState>();
  late final TextEditingController _email;
  late final TextEditingController _phone;
  bool _saving = false;
  bool _photoBusy = false;

  AppUser? get _user => switch (ref.read(authControllerProvider)) {
    LoggedIn(:final session) => session.user,
    _ => null,
  };

  @override
  void initState() {
    super.initState();
    _email = TextEditingController(text: _user?.email ?? '');
    _phone = TextEditingController(text: _user?.phone ?? '');
  }

  @override
  void dispose() {
    _email.dispose();
    _phone.dispose();
    super.dispose();
  }

  Future<void> _done(Future<AppUser> Function() change, String message) async {
    try {
      final user = await change();
      await ref.read(authControllerProvider.notifier).updateUser(user);
      if (mounted) ScaffoldMessenger.of(context).showSnackBar(SnackBar(content: Text(message)));
    } catch (e) {
      if (mounted) await showError(context, e);
      rethrow;
    }
  }

  Future<void> _pickPhoto() async {
    final picked = await ref.read(attachmentAccessProvider).pickPhoto();
    if (picked == null) return;
    setState(() => _photoBusy = true);
    try {
      await _done(() => ref.read(profileRepositoryProvider).setPhoto(picked), 'Photo saved');
    } catch (_) {
      // shown already
    } finally {
      if (mounted) setState(() => _photoBusy = false);
    }
  }

  Future<void> _removePhoto() async {
    final yes = await showDialog<bool>(
      context: context,
      builder: (context) => AlertDialog(
        title: const Text('Remove your photo?'),
        content: const Text('Your initials are shown instead.'),
        actions: [
          TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
          FilledButton(
            key: const Key('confirm_remove_photo'),
            onPressed: () => Navigator.pop(context, true),
            child: const Text('Remove'),
          ),
        ],
      ),
    );
    if (yes != true) return;
    setState(() => _photoBusy = true);
    try {
      await _done(() => ref.read(profileRepositoryProvider).removePhoto(), 'Photo removed');
    } catch (_) {
      // shown already
    } finally {
      if (mounted) setState(() => _photoBusy = false);
    }
  }

  Future<void> _save() async {
    final user = _user;
    if (user == null || !_form.currentState!.validate()) return;
    String? clean(String text) => text.trim().isEmpty ? null : text.trim();
    final changes = <String, String?>{
      if (!user.emailStep && clean(_email.text) != user.email) 'email': clean(_email.text),
      if (clean(_phone.text) != user.phone) 'phone': clean(_phone.text),
    };
    if (changes.isEmpty) {
      context.pop();
      return;
    }
    setState(() => _saving = true);
    try {
      await _done(() => ref.read(profileRepositoryProvider).changeContact(changes), 'Profile saved');
      if (mounted) context.pop();
    } catch (_) {
      // shown already
    } finally {
      if (mounted) setState(() => _saving = false);
    }
  }

  @override
  Widget build(BuildContext context) {
    final auth = ref.watch(authControllerProvider);
    if (auth is! LoggedIn) return const Scaffold();
    final user = auth.session.user;
    final theme = Theme.of(context);
    return Scaffold(
      appBar: AppBar(title: const Text('Edit profile')),
      body: Form(
        key: _form,
        child: ListView(
          padding: const EdgeInsets.all(20),
          children: [
            Center(
              child: Stack(
                alignment: Alignment.center,
                children: [
                  PersonAvatar(userId: user.id, name: user.fullName, photoId: user.photoId, radius: 56),
                  if (_photoBusy) const CircularProgressIndicator(),
                ],
              ),
            ),
            const SizedBox(height: 12),
            Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                OutlinedButton.icon(
                  key: const Key('change_photo'),
                  onPressed: _photoBusy ? null : _pickPhoto,
                  icon: const Icon(Icons.photo_camera_outlined),
                  label: Text(user.photoId == null ? 'Add photo' : 'Change photo'),
                ),
                if (user.photoId != null) ...[
                  const SizedBox(width: 8),
                  TextButton(
                    key: const Key('remove_photo'),
                    onPressed: _photoBusy ? null : _removePhoto,
                    child: const Text('Remove'),
                  ),
                ],
              ],
            ),
            Center(
              child: Text(
                'JPG or PNG, up to 5 MB. The middle square is used.',
                style: TextStyle(color: theme.colorScheme.outline, fontSize: 12),
              ),
            ),
            const SizedBox(height: 24),
            if (user.role == Role.student) ...[
              for (final (icon, name, value) in [
                (Icons.mail_outline, 'Email', user.email),
                (Icons.phone_outlined, 'Phone', user.phone),
              ])
                ListTile(
                  contentPadding: EdgeInsets.zero,
                  leading: Icon(icon),
                  title: Text(name),
                  subtitle: Text(value ?? '–'),
                ),
            ] else if (user.emailStep) // it gets the login codes, so it needs codes itself
              ListTile(
                key: const Key('edit_email_codes'),
                contentPadding: EdgeInsets.zero,
                leading: const Icon(Icons.mail_outline),
                title: Text(user.email ?? '–'),
                subtitle: const Text('To change it you need a code by email.'),
                trailing: TextButton(onPressed: () => changeEmailWithCodes(context, ref), child: const Text('Change')),
              )
            else
              TextFormField(
                key: const Key('edit_email'),
                controller: _email,
                keyboardType: TextInputType.emailAddress,
                autocorrect: false,
                decoration: const InputDecoration(labelText: 'Email', border: OutlineInputBorder()),
                validator: (v) => (v ?? '').trim().isEmpty || _emailPattern.hasMatch(v!.trim())
                    ? null
                    : 'This is not an email address',
              ),
            if (user.role != Role.student) ...[
              const SizedBox(height: 16),
              TextFormField(
                key: const Key('edit_phone'),
                controller: _phone,
                keyboardType: TextInputType.phone,
                decoration: const InputDecoration(labelText: 'Phone', border: OutlineInputBorder()),
                validator: (v) => (v ?? '').trim().isEmpty || _phonePattern.hasMatch(v!.trim())
                    ? null
                    : 'Use digits only (a + at the start is fine)',
              ),
            ],
            const SizedBox(height: 16),
            ListTile(
              contentPadding: EdgeInsets.zero,
              leading: const Icon(Icons.lock_outline),
              title: Text('${user.fullName} · ${user.loginId}'),
              subtitle: Text(
                user.role == Role.student
                    ? 'Your name, ID, email and phone are changed by the college office.'
                    : 'Your name and ID are changed by the college office.',
              ),
            ),
            if (user.role != Role.student) ...[
              const SizedBox(height: 16),
              FilledButton(
                key: const Key('save_profile'),
                onPressed: _saving ? null : _save,
                child: _saving
                    ? const SizedBox(width: 20, height: 20, child: CircularProgressIndicator(strokeWidth: 2))
                    : const Text('Save'),
              ),
            ],
          ],
        ),
      ),
    );
  }
}
