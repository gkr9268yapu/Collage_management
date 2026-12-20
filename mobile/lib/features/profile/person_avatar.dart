import 'dart:typed_data';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/profile_repository.dart';
import '../admin/admin_common.dart' show showError;
import '../auth/auth_controller.dart';

final profileRepositoryProvider = Provider<ProfileRepository>((ref) => ProfileRepository(ref.read(apiClientProvider)));

/// One person's photo. The key has the photo id, so a new photo is loaded fresh; the old one is
/// forgotten when nobody shows it any more.
final photoProvider = FutureProvider.autoDispose.family<Uint8List, ({int userId, int photoId})>(
  (ref, key) async {
    final bytes = await ref.read(profileRepositoryProvider).photo(key.userId, key.photoId);
    ref.keepAlive(); // scrolling a list back and forth doesn't download it again
    return bytes;
  },
  retry: (_, _) => null, // not allowed / gone stays so: show the initials, don't ask again and again
);

/// Admin: "Remove (name)'s photo?", then removes it. true = removed.
Future<bool> confirmRemovePhoto(BuildContext context, WidgetRef ref, int userId, String name) async {
  final yes = await showDialog<bool>(
    context: context,
    builder: (dialog) => AlertDialog(
      title: Text("Remove $name's photo?"),
      content: const Text('Their initials are shown instead. They can add a new photo.'),
      actions: [
        TextButton(onPressed: () => Navigator.pop(dialog, false), child: const Text('Cancel')),
        FilledButton(
          key: const Key('confirm_admin_remove_photo'),
          onPressed: () => Navigator.pop(dialog, true),
          child: const Text('Remove'),
        ),
      ],
    ),
  );
  if (yes != true) return false;
  try {
    await ref.read(profileRepositoryProvider).removePhotoOf(userId);
    return true;
  } catch (e) {
    if (context.mounted) await showError(context, e);
    return false;
  }
}

/// The admin's "Remove photo" button under a person's picture.
class RemovePhotoButton extends ConsumerWidget {
  const RemovePhotoButton({super.key, required this.userId, required this.name, required this.onRemoved});

  final int userId;
  final String name;
  final VoidCallback onRemoved;

  @override
  Widget build(BuildContext context, WidgetRef ref) => TextButton.icon(
    key: const Key('admin_remove_photo'),
    icon: const Icon(Icons.hide_image_outlined, size: 18),
    label: const Text('Remove photo'),
    onPressed: () async {
      if (await confirmRemovePhoto(context, ref, userId, name)) onRemoved();
    },
  );
}

/// "Asha Rai" -> "AR".
String initialsOf(String name) {
  final parts = name.trim().split(RegExp(r'\s+')).where((p) => p.isNotEmpty).toList();
  if (parts.isEmpty) return '?';
  return (parts.first[0] + (parts.length > 1 ? parts.last[0] : '')).toUpperCase();
}

/// The round picture of a person: their photo, or their initials (no photo, still loading, or not
/// allowed / no internet).
class PersonAvatar extends ConsumerWidget {
  const PersonAvatar({super.key, required this.userId, required this.name, this.photoId, this.radius = 20});

  final int userId;
  final String name;
  final int? photoId;
  final double radius;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final scheme = Theme.of(context).colorScheme;
    final id = photoId;
    final bytes = id == null ? null : ref.watch(photoProvider((userId: userId, photoId: id))).value;
    return CircleAvatar(
      key: bytes == null ? null : Key('photo_$userId'),
      radius: radius,
      backgroundColor: scheme.primaryContainer,
      backgroundImage: bytes == null ? null : MemoryImage(bytes),
      child: bytes != null
          ? null
          : Text(
              initialsOf(name),
              style: TextStyle(fontSize: radius * 0.8, fontWeight: FontWeight.w600, color: scheme.onPrimaryContainer),
            ),
    );
  }
}
