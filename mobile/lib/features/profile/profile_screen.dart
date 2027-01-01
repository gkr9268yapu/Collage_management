import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:url_launcher/url_launcher.dart';

import '../../core/config.dart';
import '../../data/models.dart';

import '../auth/auth_controller.dart';
import '../home/home_screen.dart';

/// Opens a web page in the phone's browser (tests replace it). false = it could not be opened.
final openLinkProvider = Provider<Future<bool> Function(Uri)>(
  (ref) => (uri) async {
    try {
      return await launchUrl(uri, mode: LaunchMode.externalApplication);
    } catch (_) {
      return false;
    }
  },
);

/// "Log out?" then logs out (from the profile page and the home screen's menu).
Future<void> confirmLogout(BuildContext context, WidgetRef ref) async {
  final yes = await showDialog<bool>(
    context: context,
    builder: (context) => AlertDialog(
      title: const Text('Log out?'),
      content: const Text('You will need your ID and password to log in again.'),
      actions: [
        TextButton(onPressed: () => Navigator.pop(context, false), child: const Text('Cancel')),
        FilledButton(
          key: const Key('confirm_logout'),
          onPressed: () => Navigator.pop(context, true),
          child: const Text('Log out'),
        ),
      ],
    ),
  );
  if (yes != true) return;
  await ref.read(authControllerProvider.notifier).logout();
}

/// Opens the college's privacy page in the browser, or says its address if that fails.
Future<void> openPrivacyPolicy(BuildContext context, WidgetRef ref) async {
  final opened = await ref.read(openLinkProvider)(privacyPolicyUrl);
  if (!opened && context.mounted) {
    ScaffoldMessenger.of(context)
        .showSnackBar(SnackBar(content: Text('Could not open the page. Its address: $privacyPolicyUrl')));
  }
}

/// Opened by tapping the round avatar. Shows the user's details and account options.
class ProfileScreen extends ConsumerWidget {
  const ProfileScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final auth = ref.watch(authControllerProvider);
    if (auth is! LoggedIn) return const Scaffold();
    final user = auth.user;
    final theme = Theme.of(context);

    final details = <(String, String?)>[
      ('ID', user.loginId),
      ('Email', user.email),
      ('Phone', user.phone),
      if (user.student case final s?) ...[
        ('Student number', s.studentNo),
        ('Program', s.program.label),
        ('Section', s.section?.name),
        ('Batch year', s.batchYear?.toString()),
        ('Status', studyText(s.status)),
      ],
      if (user.role == Role.staff) ('Position', user.jobTitle),
      if (user.teacher case final t?) ...[
        ('Employee number', t.employeeNo),
        ('Program', t.program?.label),
        ('Designation', t.designation),
      ],
    ];

    return Scaffold(
      appBar: AppBar(title: const Text('Profile')),
      body: ListView(
        padding: const EdgeInsets.symmetric(vertical: 24),
        children: [
          Center(child: UserAvatar(user: user, radius: 44)),
          const SizedBox(height: 12),
          Text(user.fullName, textAlign: TextAlign.center, style: theme.textTheme.headlineSmall),
          const SizedBox(height: 6),
          Center(
            child: Chip(key: const Key('role_chip'), label: Text(user.roleName)),
          ),
          if (auth.offline)
            const Padding(
              padding: EdgeInsets.all(8),
              child: Text('Offline – these details may be out of date', textAlign: TextAlign.center),
            ),
          const SizedBox(height: 12),
          for (final (label, value) in details)
            ListTile(
              dense: true,
              title: Text(label),
              subtitle: Text(value ?? '–', style: theme.textTheme.bodyLarge),
            ),
          const Divider(height: 32),
          if (user.role == Role.student)
            ListTile(
              key: const Key('my_details'),
              leading: const Icon(Icons.badge_outlined),
              title: const Text('My details'),
              subtitle: const Text('Address, emergency contacts and more'),
              enabled: !auth.offline,
              onTap: () => context.push('/profile/details'),
            ),
          if (user.role != Role.student)
            ListTile(
              key: const Key('my_work_link'),
              leading: const Icon(Icons.badge_outlined),
              title: const Text('My details'),
              subtitle: const Text('Work, address, emergency contact and more'),
              enabled: !auth.offline,
              onTap: () => context.push('/profile/work'),
            ),
          if (user.scans)
            ListTile(
              key: const Key('my_times_link'),
              leading: const Icon(Icons.schedule_outlined),
              title: const Text('My times'),
              subtitle: const Text('When you arrived and left'),
              enabled: !auth.offline,
              onTap: () => context.push('/my-times'),
            ),
          if (user.asksLeave)
            ListTile(
              key: const Key('my_leave_link'),
              leading: const Icon(Icons.beach_access_outlined),
              title: const Text('My leave'),
              subtitle: const Text('Ask for leave, and see your paid days'),
              enabled: !auth.offline,
              onTap: () => context.push('/my-leave'),
            ),
          if (user.asksLeave)
            ListTile(
              key: const Key('my_salary_link'),
              leading: const Icon(Icons.account_balance_wallet_outlined),
              title: const Text('My salary'),
              subtitle: const Text('Every month that was paid, and the slip'),
              enabled: !auth.offline,
              onTap: () => context.push('/my-salary'),
            ),
          if (user.role == Role.student)
            ListTile(
              key: const Key('my_requests_link'),
              leading: const Icon(Icons.mail_outline_rounded),
              title: const Text('Requests'),
              subtitle: const Text('Ask the college for leave'),
              enabled: !auth.offline,
              onTap: () => context.push('/requests'),
            ),
          ListTile(
            key: const Key('edit_profile'),
            leading: const Icon(Icons.edit_outlined),
            title: const Text('Edit profile'),
            subtitle: Text(
              user.role == Role.student
                  ? 'Your photo'
                  : user.emailStep
                  ? 'Photo and phone'
                  : 'Photo, email and phone',
            ),
            enabled: !auth.offline,
            onTap: () => context.push('/profile/edit'),
          ),
          ListTile(
            key: const Key('change_password'),
            leading: const Icon(Icons.password),
            title: const Text('Change password'),
            onTap: () => context.push('/profile/password'),
          ),
          ListTile(
            key: const Key('my_logins'),
            leading: const Icon(Icons.devices),
            title: const Text('Where I am logged in'),
            subtitle: Text(user.emailStep ? 'Phones, browsers and backup codes' : 'Phones and browsers'),
            enabled: !auth.offline,
            onTap: () => context.push('/profile/logins'),
          ),
          ListTile(
            key: const Key('privacy_policy'),
            leading: const Icon(Icons.privacy_tip_outlined),
            title: const Text('Privacy policy'),
            trailing: const Icon(Icons.open_in_new, size: 18),
            onTap: () => openPrivacyPolicy(context, ref),
          ),
          ListTile(
            key: const Key('logout'),
            leading: Icon(Icons.logout, color: theme.colorScheme.error),
            title: Text('Log out', style: TextStyle(color: theme.colorScheme.error)),
            onTap: () => confirmLogout(context, ref),
          ),
        ],
      ),
    );
  }
}
