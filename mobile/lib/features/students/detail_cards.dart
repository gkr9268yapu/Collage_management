import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/attendance_models.dart' show niceDate;
import '../../data/student_details.dart';
import '../admin/admin_common.dart';
import '../profile/person_avatar.dart' show profileRepositoryProvider;

/// A card with names and values. Nothing known = a dash.
class FactsCard extends StatelessWidget {
  const FactsCard(this.title, this.rows, {super.key});
  final String title;
  final List<(String label, String? value, String key)> rows;

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final quiet = TextStyle(color: theme.colorScheme.onSurfaceVariant);
    return listCard(
      context,
      Padding(
        padding: const EdgeInsets.all(16),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          children: [
            Text(title, style: theme.textTheme.titleMedium?.copyWith(fontWeight: FontWeight.w700)),
            const SizedBox(height: 4),
            for (final (i, (label, value, key)) in rows.indexed) ...[
              if (i > 0) const Divider(height: 1),
              Padding(
                padding: const EdgeInsets.symmetric(vertical: 11),
                child: Row(
                  crossAxisAlignment: CrossAxisAlignment.start,
                  children: [
                    SizedBox(width: 108, child: Text(label, style: quiet)),
                    const SizedBox(width: 8),
                    Expanded(
                      child: value == null || value.isEmpty
                          ? Text('–', style: quiet)
                          : SelectableText(value, key: Key(key)),
                    ),
                  ],
                ),
              ),
            ],
          ],
        ),
      ),
    );
  }
}

/// All details of a student: one card for each group.
List<Widget> detailCards(List<DetailGroup> groups) => [
  for (final g in groups)
    FactsCard(key: Key('details_${g.key}'), g.title, [
      for (final f in g.fields)
        (
          f.label,
          f.kind == 'date' && f.value != null ? niceDate(DateTime.parse(f.value!)) : f.value,
          'detail_${f.key}',
        ),
    ]),
];

final myDetailsProvider = FutureProvider.autoDispose((ref) => ref.watch(profileRepositoryProvider).myDetails());

/// A student reads what the college knows about them (Profile > My details).
class MyDetailsScreen extends ConsumerWidget {
  const MyDetailsScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) => Scaffold(
    appBar: AppBar(title: const Text('My details')),
    body: AsyncView<List<DetailGroup>>(
      value: ref.watch(myDetailsProvider),
      onRetry: () => ref.invalidate(myDetailsProvider),
      data: (groups) => ListView(
        key: const Key('my_details_list'),
        padding: const EdgeInsets.all(16),
        children: [
          Padding(
            padding: const EdgeInsets.only(bottom: 16),
            child: Text(
              'Only you and the college office see these. Something wrong or missing? The office can correct it.',
              style: TextStyle(color: Theme.of(context).colorScheme.onSurfaceVariant),
            ),
          ),
          ...detailCards(groups),
        ],
      ),
    ),
  );
}
