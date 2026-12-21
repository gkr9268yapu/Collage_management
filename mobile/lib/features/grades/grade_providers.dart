import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../data/grade_models.dart';
import '../../data/grade_repository.dart';
import '../../data/history_models.dart';
import '../auth/auth_controller.dart';

final gradeRepositoryProvider = Provider<GradeRepository>((ref) => GradeRepository(ref.read(apiClientProvider)));

final gradebookProvider = FutureProvider.autoDispose.family<Gradebook, int>(
  (ref, offeringId) => ref.read(gradeRepositoryProvider).gradebook(offeringId),
);

final studentGradesProvider = FutureProvider.autoDispose.family<StudentGrades, ({int offeringId, int studentId})>(
  (ref, k) => ref.read(gradeRepositoryProvider).studentGrades(k.offeringId, k.studentId),
);

final myGradesProvider = FutureProvider.autoDispose.family<List<MyGradeSummary>, int?>(
  (ref, sessionId) => ref.read(gradeRepositoryProvider).mine(sessionId: sessionId),
);

final myClassGradesProvider = FutureProvider.autoDispose.family<StudentGrades, int>(
  (ref, offeringId) => ref.read(gradeRepositoryProvider).myClass(offeringId),
);

/// null = my own; a student id = that student (admin).
final historyProvider = FutureProvider.autoDispose.family<AcademicHistory, int?>(
  (ref, studentId) => ref.read(gradeRepositoryProvider).history(studentId),
);

final subjectPartsProvider = FutureProvider.autoDispose.family<GradeParts, int>(
  (ref, subjectId) => ref.read(gradeRepositoryProvider).subjectParts(subjectId),
);

final gradeScaleProvider = FutureProvider.autoDispose<List<ScaleRow>>(
  (ref) => ref.read(gradeRepositoryProvider).scale(),
);
