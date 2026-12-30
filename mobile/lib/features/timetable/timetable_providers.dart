/// Cached data of the timetable and Class control.
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../data/timetable_models.dart';
import '../../data/timetable_repository.dart';
import '../auth/auth_controller.dart' show apiClientProvider;

final timetableRepositoryProvider = Provider<TimetableRepository>(
  (ref) => TimetableRepository(ref.read(apiClientProvider)),
);

/// [by] null = my own week; else section_id, teacher_id or room.
typedef WeekAsk = ({String? by, String id, DateTime? day});

final weekProvider = FutureProvider.autoDispose.family<WeekPage, WeekAsk>((ref, ask) {
  final repo = ref.read(timetableRepositoryProvider);
  return ask.by == null ? repo.mine(ask.day) : repo.week(ask.by!, ask.id, ask.day);
});
final timetableChoicesProvider = FutureProvider.autoDispose<TimetableChoices>(
  (ref) => ref.read(timetableRepositoryProvider).choices(),
);
final classTimesProvider = FutureProvider.autoDispose.family<ClassTimes, int>(
  (ref, id) => ref.read(timetableRepositoryProvider).times(id),
);
final classHoursProvider = FutureProvider.autoDispose<List<ClassHour>>(
  (ref) => ref.read(timetableRepositoryProvider).hours(),
);
final controlDayProvider = FutureProvider.autoDispose.family<ControlDay, DateTime?>(
  (ref, day) => ref.read(timetableRepositoryProvider).control(day),
);

/// Key: only decisions before this one; null = the newest, with what waits.
final controlRecordProvider = FutureProvider.autoDispose.family<ControlRecord, int?>(
  (ref, before) => ref.read(timetableRepositoryProvider).record(before: before),
);

/// After any change of a class: ask the server again.
void forgetTimetable(WidgetRef ref) {
  ref.invalidate(weekProvider);
  ref.invalidate(timetableChoicesProvider);
  ref.invalidate(classTimesProvider);
  ref.invalidate(classHoursProvider);
  ref.invalidate(controlDayProvider);
  ref.invalidate(controlRecordProvider);
}
