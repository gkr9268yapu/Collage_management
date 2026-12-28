import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../data/home_models.dart';
import '../../data/home_repository.dart';
import '../../data/request_models.dart';
import '../auth/auth_controller.dart';
import '../requests/my_requests_screens.dart' show requestRepositoryProvider;

final homeRepositoryProvider = Provider<HomeRepository>((ref) => HomeRepository(ref.read(apiClientProvider)));

/// The "Upcoming activities" card. Forgotten (and loaded again) after handing in work, saving
/// attendance, pulling down on the home screen, or when the app comes back to the front.
final homeCardProvider = FutureProvider.autoDispose<HomeCard>((ref) => ref.read(homeRepositoryProvider).card());

/// The card with the requests that wait for the founder or management. Loaded again after an answer, sending on,
/// a revert, pulling down on Home, or when the app comes back to the front.
final approvalsBoardProvider = FutureProvider.autoDispose<ApprovalsBoard>(
  (ref) => ref.read(requestRepositoryProvider).board(),
);
