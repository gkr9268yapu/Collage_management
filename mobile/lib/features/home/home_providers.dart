import 'package:flutter_riverpod/flutter_riverpod.dart';

import '../../data/home_models.dart';
import '../../data/home_repository.dart';
import '../auth/auth_controller.dart';

final homeRepositoryProvider = Provider<HomeRepository>((ref) => HomeRepository(ref.read(apiClientProvider)));

/// The "Upcoming activities" card. Forgotten (and loaded again) after handing in work, saving
/// attendance, pulling down on the home screen, or when the app comes back to the front.
final homeCardProvider = FutureProvider.autoDispose<HomeCard>((ref) => ref.read(homeRepositoryProvider).card());
