import 'dart:typed_data';

import 'package:file_picker/file_picker.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../core/api_client.dart';
import '../../data/assignment_models.dart';
import '../../data/assignment_repository.dart';
import '../auth/auth_controller.dart';
import '../home/home_providers.dart';

final assignmentRepositoryProvider = Provider<AssignmentRepository>(
  (ref) => AssignmentRepository(ref.read(apiClientProvider)),
);

final assignmentRulesProvider = FutureProvider<AssignmentRules>((ref) async {
  try {
    return await ref.read(assignmentRepositoryProvider).rules();
  } on ApiException {
    return const AssignmentRules(); // the usual plan if the settings can't be read
  }
});

/// Assignments and DQ of one class (screens call ref.invalidate after a change).
final classAssignmentsProvider = FutureProvider.autoDispose.family<List<Assignment>, int>(
  (ref, offeringId) => ref.read(assignmentRepositoryProvider).forClass(offeringId),
);

final assignmentProvider = FutureProvider.autoDispose.family<Assignment, int>(
  (ref, id) => ref.read(assignmentRepositoryProvider).get(id),
);

final rosterProvider = FutureProvider.autoDispose.family<List<RosterRow>, int>(
  (ref, assignmentId) => ref.read(assignmentRepositoryProvider).submissions(assignmentId),
);

final submissionProvider = FutureProvider.autoDispose.family<Submission, int>(
  (ref, id) => ref.read(assignmentRepositoryProvider).submission(id),
);

final mySubmissionProvider = FutureProvider.autoDispose.family<Submission?, int>(
  (ref, assignmentId) => ref.read(assignmentRepositoryProvider).mine(assignmentId),
);

final discussionProvider = FutureProvider.autoDispose.family<List<Submission>, int>(
  (ref, assignmentId) => ref.read(assignmentRepositoryProvider).discussion(assignmentId),
);

/// Forget everything cached about one assignment (after a change).

void refreshAssignment(WidgetRef ref, Assignment a) {
  ref.invalidate(homeCardProvider); // the home screen's "Upcoming activities"
  ref.invalidate(classAssignmentsProvider(a.offeringId));
  ref.invalidate(assignmentProvider(a.id));
  ref.invalidate(rosterProvider(a.id));
  ref.invalidate(mySubmissionProvider(a.id));
  ref.invalidate(discussionProvider(a.id));
  ref.invalidate(submissionProvider);
}

// ---------- files on the phone (a fake replaces this in tests) ----------
abstract class AttachmentAccess {
  /// Choose files to attach. Empty = cancelled.
  Future<List<PickedFile>> pickFiles();

  /// Choose one photo from the gallery. null = cancelled.
  Future<PickedFile?> pickPhoto();

  /// Save a downloaded file where the user chooses. false = cancelled.
  Future<bool> save(String name, List<int> bytes, String mimeType);
}

class DeviceAttachmentAccess implements AttachmentAccess {
  static const extensions = [
    'pdf',
    'doc',
    'docx',
    'ppt',
    'pptx',
    'xls',
    'xlsx',
    'txt',
    'jpg',
    'jpeg',
    'png',
    'heic',
    'zip',
  ];

  @override
  Future<List<PickedFile>> pickFiles() async {
    final files = await FilePicker.pickFiles(type: FileType.custom, allowedExtensions: extensions);
    return [for (final f in files) PickedFile(f.name, await f.readAsBytes())];
  }

  @override
  Future<PickedFile?> pickPhoto() async {
    final files = await FilePicker.pickFiles(type: FileType.image);
    return files.isEmpty ? null : PickedFile(files.first.name, await files.first.readAsBytes());
  }

  @override
  Future<bool> save(String name, List<int> bytes, String mimeType) async =>
      await FilePicker.saveFile(fileName: name, bytes: Uint8List.fromList(bytes), mimeType: mimeType) != null;
}

final attachmentAccessProvider = Provider<AttachmentAccess>((ref) => DeviceAttachmentAccess());
