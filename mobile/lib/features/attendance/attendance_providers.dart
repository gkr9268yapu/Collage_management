/// Cached attendance data. Screens call ref.invalidate(...) after saving.
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../data/admin_models.dart';
import '../../data/attendance_models.dart';
import '../../data/attendance_repository.dart';
import '../auth/auth_controller.dart' show apiClientProvider;

final attendanceRepositoryProvider = Provider<AttendanceRepository>(
  (ref) => AttendanceRepository(ref.read(apiClientProvider)),
);

/// Sessions this user may see (teachers and students: current and completed), newest first.
final visibleSessionsProvider = FutureProvider<List<AcademicSession>>((ref) async {
  final list = await ref.read(attendanceRepositoryProvider).sessions();
  return list..sort((a, b) => b.startDate.compareTo(a.startDate));
});

/// Teacher: my classes. Admin: all classes. Key: session id, null = current session.
final myClassesProvider = FutureProvider.autoDispose.family<List<Offering>, int?>((ref, sessionId) async {
  final list = await ref.read(attendanceRepositoryProvider).classes(sessionId: sessionId);
  return list..sort((a, b) => a.title.compareTo(b.title));
});

final classInfoProvider = FutureProvider.autoDispose.family<Offering, int>(
  (ref, id) => ref.read(attendanceRepositoryProvider).offering(id),
);

final historyProvider = FutureProvider.autoDispose.family<List<HistoryDay>, int>(
  (ref, id) => ref.read(attendanceRepositoryProvider).history(id),
);

final summaryProvider = FutureProvider.autoDispose.family<AttendanceSummary, int>(
  (ref, id) => ref.read(attendanceRepositoryProvider).summary(id),
);

/// Student: my classes with %. Key: session id, null = current session.
final myAttendanceProvider = FutureProvider.autoDispose.family<List<MyClassAttendance>, int?>(
  (ref, sessionId) => ref.read(attendanceRepositoryProvider).mine(sessionId: sessionId),
);

final myClassProvider = FutureProvider.autoDispose.family<MyClassDetail, int>(
  (ref, id) => ref.read(attendanceRepositoryProvider).myClass(id),
);
