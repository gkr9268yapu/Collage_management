import 'dart:async';

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/models.dart';
import '../../data/search_models.dart';
import '../../data/search_repository.dart';
import '../admin/admin_common.dart' show errorText;
import '../auth/auth_controller.dart';
import '../home/home_screen.dart' show FeatureIcon, HomeNavBar, NavTab;

final searchRepositoryProvider = Provider<SearchRepository>((ref) => SearchRepository(ref.read(apiClientProvider)));

/// The bottom bar's Search: type 2+ letters; results come grouped (Students, Classes, Assignments...).
/// The server returns only what this person may see.
class SearchScreen extends ConsumerStatefulWidget {
  const SearchScreen({super.key});

  static const wait = Duration(milliseconds: 350); // after the last key press

  @override
  ConsumerState<SearchScreen> createState() => _SearchScreenState();
}

class _SearchScreenState extends ConsumerState<SearchScreen> {
  final _text = TextEditingController();
  Timer? _timer;
  int _asked = 0; // only the answer to the latest question is shown
  List<SearchHit>? _hits;
  bool _busy = false;
  Object? _error;

  @override
  void dispose() {
    _timer?.cancel();
    _text.dispose();
    super.dispose();
  }

  void _changed(String _) {
    _timer?.cancel();
    setState(() {}); // the clear button
    _timer = Timer(SearchScreen.wait, _run);
  }

  Future<void> _run() async {
    final q = _text.text.trim();
    final ask = ++_asked;
    if (q.length < 2) {
      setState(() {
        _hits = null;
        _busy = false;
        _error = null;
      });
      return;
    }
    setState(() => _busy = true);
    try {
      final hits = await ref.read(searchRepositoryProvider).search(q);
      if (mounted && ask == _asked) {
        setState(() {
          _hits = hits;
          _error = null;
        });
      }
    } catch (e) {
      if (mounted && ask == _asked) setState(() => _error = e);
    } finally {
      if (mounted && ask == _asked) setState(() => _busy = false);
    }
  }

  String _hint(Role role) => switch (role) {
    Role.student => 'Subjects, assignments, DQs',
    Role.teacher => 'Classes, assignments, DQs, your students',
    Role.admin || Role.staff => 'Students, teachers, subjects, classes',
  };

  @override
  Widget build(BuildContext context) {
    final auth = ref.watch(authControllerProvider);
    final role = auth is LoggedIn ? auth.user.role : Role.student;
    return Scaffold(
      appBar: AppBar(
        titleSpacing: 0,
        title: TextField(
          key: const Key('search_field'),
          controller: _text,
          autofocus: true,
          textInputAction: TextInputAction.search,
          onChanged: _changed,
          onSubmitted: (_) {
            _timer?.cancel();
            _run();
          },
          decoration: InputDecoration(
            hintText: _hint(role),
            border: InputBorder.none,
            suffixIcon: _text.text.isEmpty
                ? null
                : IconButton(
                    key: const Key('search_clear'),
                    tooltip: 'Clear',
                    icon: const Icon(Icons.close),
                    onPressed: () {
                      _text.clear();
                      _changed('');
                    },
                  ),
          ),
        ),
        bottom: _busy
            ? const PreferredSize(preferredSize: Size.fromHeight(2), child: LinearProgressIndicator(minHeight: 2))
            : null,
      ),
      body: _body(context, role),
      bottomNavigationBar: const HomeNavBar(current: NavTab.search),
    );
  }

  Widget _message(BuildContext context, String key, IconData icon, String text) => Center(
    key: Key(key),
    child: Padding(
      padding: const EdgeInsets.all(32),
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Icon(icon, size: 64, color: Theme.of(context).colorScheme.outline),
          const SizedBox(height: 12),
          Text(text, textAlign: TextAlign.center),
        ],
      ),
    ),
  );

  Widget _body(BuildContext context, Role role) {
    if (_error != null) return _message(context, 'search_error', Icons.cloud_off, errorText(_error!));
    final hits = _hits;
    if (hits == null) {
      return _message(context, 'search_start', Icons.search_rounded, 'Type at least 2 letters.\n${_hint(role)}');
    }
    if (hits.isEmpty) {
      return _message(context, 'search_nothing', Icons.search_off_rounded, 'Nothing found for "${_text.text.trim()}"');
    }
    final rows = <Widget>[];
    for (final MapEntry(key: kind, value: heading) in searchGroups.entries) {
      final group = hits.where((h) => h.kind == kind).toList();
      if (group.isEmpty) continue;
      rows.add(
        Padding(
          key: Key('group_$kind'),
          padding: const EdgeInsets.fromLTRB(16, 16, 16, 4),
          child: Text(heading, style: Theme.of(context).textTheme.titleSmall),
        ),
      );
      for (final h in group) {
        final route = h.routeFor(role);
        rows.add(
          ListTile(
            key: Key('hit_${h.kind}_${h.id}'),
            leading: FeatureIcon(icon: _icon(h.kind), size: 40),
            title: Text(h.title),
            subtitle: Text(h.subtitle),
            trailing: route == null ? null : const Icon(Icons.chevron_right),
            onTap: route == null ? null : () => context.push(route),
          ),
        );
      }
    }
    return ListView(key: const Key('search_results'), children: rows);
  }

  IconData _icon(String kind) => switch (kind) {
    'student' => Icons.school_rounded,
    'teacher' => Icons.person_rounded,
    'subject' => Icons.menu_book_rounded,
    'class' => Icons.class_rounded,
    'dq' => Icons.forum_rounded,
    _ => Icons.description_rounded,
  };
}
