import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../core/config.dart';
import '../../core/theme.dart';
import '../../data/assignment_models.dart' show timeLeft;
import '../../data/home_models.dart';
import '../../data/models.dart';
import 'home_providers.dart';

/// The blue "Upcoming activities" card at the top of the home screen (Stage 10a).
///
/// Student: pages "DQs" and "Assignments" (work not handed in, soonest first) with SUBMIT.
/// Teacher: "Today's classes" with TAKE ATTENDANCE (a green tick once taken).
/// Admin:   "Attendance today" (classes not taken yet) and "Work due this week".
/// Swipe between pages. Its height follows what is in it (at most 4 rows are shown; more scroll
/// inside the page), and with nothing to show it shrinks to one line, so the tiles move up.
class UpcomingCard extends ConsumerStatefulWidget {
  const UpcomingCard({super.key, required this.role, this.clock = DateTime.now});

  final Role role;
  final DateTime Function() clock;

  @override
  ConsumerState<UpcomingCard> createState() => _UpcomingCardState();
}

/// One page of the card: a heading and rows, or a short message instead of rows.
class _Page {
  const _Page(this.key, this.heading, {this.rows = const [], this.message});
  final String key;
  final String heading;
  final List<CardRow> rows;
  final String? message;
}

/// One white row on a blue card of Home. Without a [route] it only informs.
class CardRow {
  const CardRow({
    required this.key,
    required this.title,
    required this.tag,
    required this.line,
    this.second,
    this.button,
    this.route,
    this.urgent = false,
    this.done = false,
  });
  final String key;
  final String title;
  final String tag; // small text after the title, e.g. IT101
  final String line; // e.g. "Due Date: 16 November, 11:59 PM"
  final String? second; // one more line under it
  final String? button; // SUBMIT / TAKE ATTENDANCE / OPEN / VIEW / TAKEN
  final String? route;
  final bool urgent; // due within 24 hours or late: the line is red
  final bool done; // attendance taken: a green button
}

const cardRowHeight = 62.0;
const cardRowGap = 8.0;
const _headingHeight = 26.0;
const _maxRows = 4;

class _UpcomingCardState extends ConsumerState<UpcomingCard> {
  final _pages = PageController();
  int _page = 0;

  @override
  void dispose() {
    _pages.dispose();
    super.dispose();
  }

  String get _emptyText => widget.role == Role.teacher ? 'No classes today' : 'No upcoming activity';

  CardRow _workRow(UpcomingWork w, DateTime now, {required bool student}) {
    final soon = !w.late && w.dueAt.difference(now) <= const Duration(hours: 24);
    final line = w.late
        ? 'Late · closes ${cardDate(w.endAt ?? w.dueAt)}'
        : soon
        ? 'Due in ${timeLeft(w.dueAt, now)} · ${cardDate(w.dueAt)}'
        : 'Due Date: ${cardDate(w.dueAt)}';
    return CardRow(
      key: 'work_${w.assignmentId}',
      title: w.title,
      tag: student || w.sectionName == null ? w.subjectCode : '${w.subjectCode} · ${w.sectionName}',
      line: line,
      button: student ? 'SUBMIT' : 'VIEW',
      route: '/assignments/${w.assignmentId}',
      urgent: w.late || soon,
    );
  }

  CardRow _classRow(TodayClass c, {required bool admin}) => CardRow(
    key: 'class_${c.offeringId}',
    title: c.subjectCode,
    tag: c.sectionName == null ? '' : 'Section ${c.sectionName}',
    line: c.subjectName,
    button: c.taken ? 'TAKEN' : (admin ? 'OPEN' : 'TAKE ATTENDANCE'),
    route: '/attendance/class/${c.offeringId}',
    done: c.taken,
  );

  List<_Page> _pagesFor(HomeCard card) {
    final now = widget.clock();
    switch (widget.role) {
      case Role.student:
        final dqs = [
          for (final w in card.work)
            if (w.isDq) _workRow(w, now, student: true),
        ];
        final work = [
          for (final w in card.work)
            if (!w.isDq) _workRow(w, now, student: true),
        ];
        return [
          if (dqs.isNotEmpty) _Page('dqs', 'DQs', rows: dqs),
          if (work.isNotEmpty) _Page('assignments', 'Assignments', rows: work),
        ];
      case Role.teacher:
        if (card.classesToday.isEmpty) return const [];
        return [
          _Page(
            'today',
            "Today's classes · ${card.classesTaken} of ${card.classesTotal} taken",
            rows: [for (final c in card.classesToday) _classRow(c, admin: false)],
          ),
        ];
      case Role.admin:
        return [
          if (card.classesTotal > 0)
            _Page(
              'attendance',
              'Attendance today · ${card.classesTaken} of ${card.classesTotal} classes taken',
              rows: [for (final c in card.classesToday) _classRow(c, admin: true)],
              message: card.classesToday.isEmpty ? 'All attendance taken today ✓' : null,
            ),
          if (card.work.isNotEmpty)
            _Page(
              'due_week',
              'Work due this week',
              rows: [for (final w in card.work) _workRow(w, now, student: false)],
            ),
        ];
      case Role.staff: // has no classes: Home doesn't show the card
        return const [];
    }
  }

  @override
  Widget build(BuildContext context) {
    final value = ref.watch(homeCardProvider);
    final Widget inside = switch (value) {
      AsyncData(:final value) => _content(_pagesFor(value)),
      AsyncError() => CardMessage(
        key: const Key('upcoming_error'),
        text: "Couldn't load upcoming activities",
        action: TextButton(
          onPressed: () => ref.invalidate(homeCardProvider),
          style: TextButton.styleFrom(foregroundColor: Colors.white),
          child: const Text('Try again'),
        ),
      ),
      _ => const CardMessage(key: Key('upcoming_loading'), text: 'Loading…', loading: true),
    };
    return AnimatedSize(
      duration: const Duration(milliseconds: 250),
      curve: Curves.easeOut,
      alignment: Alignment.topCenter,
      child: Container(
        key: const Key('upcoming_card'),
        width: double.infinity,
        padding: const EdgeInsets.fromLTRB(12, 12, 12, 10),
        decoration: BoxDecoration(color: cardBlue(collegeColor), borderRadius: BorderRadius.circular(18)),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.start,
          mainAxisSize: MainAxisSize.min,
          children: [
            const Padding(
              padding: EdgeInsets.only(left: 4),
              child: Text(
                'UPCOMING ACTIVITIES',
                style: TextStyle(color: Colors.white, fontSize: 18, fontWeight: FontWeight.w800),
              ),
            ),
            inside,
            const Padding(
              padding: EdgeInsets.only(left: 4, top: 4),
              child: Text(appTagline, style: TextStyle(color: Colors.white, fontSize: 12)),
            ),
          ],
        ),
      ),
    );
  }

  Widget _content(List<_Page> pages) {
    if (pages.isEmpty) return CardMessage(key: const Key('upcoming_empty'), text: _emptyText);
    if (_page >= pages.length) _page = 0; // a page went away (everything on it was done)
    // every page gets the height of the fullest one, so the card doesn't jump while swiping
    final rows = pages
        .map((p) => p.message != null && p.rows.isEmpty ? 1 : p.rows.length)
        .reduce((a, b) => a > b ? a : b);
    final shown = rows.clamp(1, _maxRows);
    final height = _headingHeight + shown * cardRowHeight + (shown - 1) * cardRowGap;
    return Column(
      mainAxisSize: MainAxisSize.min,
      children: [
        SizedBox(
          height: height,
          child: PageView(
            key: const Key('upcoming_pages'),
            controller: _pages,
            onPageChanged: (i) => setState(() => _page = i),
            children: [for (final p in pages) _PageView(page: p)],
          ),
        ),
        if (pages.length > 1)
          Padding(
            padding: const EdgeInsets.only(top: 8),
            child: Row(
              mainAxisAlignment: MainAxisAlignment.center,
              children: [
                for (var i = 0; i < pages.length; i++)
                  AnimatedContainer(
                    duration: const Duration(milliseconds: 200),
                    margin: const EdgeInsets.symmetric(horizontal: 3),
                    width: i == _page ? 22 : 8,
                    height: 8,
                    decoration: BoxDecoration(
                      color: i == _page ? Colors.white : Colors.white60,
                      borderRadius: BorderRadius.circular(4),
                    ),
                  ),
              ],
            ),
          ),
      ],
    );
  }
}

class _PageView extends StatelessWidget {
  const _PageView({required this.page});

  final _Page page;

  @override
  Widget build(BuildContext context) {
    return Column(
      key: Key('upcoming_page_${page.key}'),
      crossAxisAlignment: CrossAxisAlignment.start,
      children: [
        SizedBox(
          height: _headingHeight,
          child: Padding(
            padding: const EdgeInsets.only(left: 4),
            child: Text(
              page.heading,
              maxLines: 1,
              overflow: TextOverflow.ellipsis,
              style: const TextStyle(color: Colors.white, fontSize: 14, fontWeight: FontWeight.w700),
            ),
          ),
        ),
        Expanded(
          child: page.rows.isEmpty
              ? Align(
                  alignment: Alignment.topLeft,
                  child: Padding(
                    padding: const EdgeInsets.only(left: 4, top: 6),
                    child: Text(
                      page.message ?? '',
                      style: const TextStyle(color: Colors.white, fontSize: 15, fontWeight: FontWeight.w600),
                    ),
                  ),
                )
              : ListView.separated(
                  padding: EdgeInsets.zero,
                  itemCount: page.rows.length,
                  separatorBuilder: (_, _) => const SizedBox(height: cardRowGap),
                  itemBuilder: (_, i) => CardRowView(row: page.rows[i]),
                ),
        ),
      ],
    );
  }
}

class CardRowView extends StatelessWidget {
  const CardRowView({super.key, required this.row});

  final CardRow row;

  @override
  Widget build(BuildContext context) {
    final dark = Theme.of(context).brightness == Brightness.dark;
    final ink = dark ? Colors.white : const Color(0xFF111111);
    final error = Theme.of(context).colorScheme.error;
    final open = row.route == null ? null : () => context.push(row.route!);
    return Material(
      color: dark ? MitColors.darkTile : Colors.white,
      borderRadius: BorderRadius.circular(12),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        key: Key(row.key),
        onTap: open,
        child: SizedBox(
          height: row.second == null ? cardRowHeight : null, // the cards that swipe need one height
          child: Padding(
            padding: EdgeInsets.symmetric(horizontal: 12, vertical: row.second == null ? 0 : 10),
            child: Row(
              children: [
                Expanded(
                  child: Column(
                    mainAxisAlignment: MainAxisAlignment.center,
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text.rich(
                        TextSpan(
                          children: [
                            TextSpan(
                              text: row.title,
                              style: TextStyle(fontSize: 16, fontWeight: FontWeight.w800, color: ink),
                            ),
                            if (row.tag.isNotEmpty)
                              TextSpan(
                                text: '  ${row.tag}',
                                style: TextStyle(fontSize: 11, color: ink),
                              ),
                          ],
                        ),
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                      ),
                      const SizedBox(height: 3),
                      Text(
                        row.line,
                        maxLines: 1,
                        overflow: TextOverflow.ellipsis,
                        style: TextStyle(
                          fontSize: 12,
                          color: row.urgent ? error : ink,
                          fontWeight: row.urgent ? FontWeight.w700 : FontWeight.normal,
                        ),
                      ),
                      if (row.second != null)
                        Text(
                          row.second!,
                          maxLines: 1,
                          overflow: TextOverflow.ellipsis,
                          style: TextStyle(fontSize: 12, color: ink),
                        ),
                    ],
                  ),
                ),
                if (row.button != null) ...[
                  const SizedBox(width: 8),
                  _ActionButton(key: Key('${row.key}_button'), label: row.button!, done: row.done, onTap: open),
                ],
              ],
            ),
          ),
        ),
      ),
    );
  }
}

/// The small orange SUBMIT / TAKE ATTENDANCE button (green with a tick once attendance is taken).
class _ActionButton extends StatelessWidget {
  const _ActionButton({super.key, required this.label, required this.onTap, this.done = false});

  final String label;
  final VoidCallback? onTap;
  final bool done;

  @override
  Widget build(BuildContext context) {
    return Material(
      color: done ? MitColors.done : MitColors.actionOrange,
      borderRadius: BorderRadius.circular(8),
      child: InkWell(
        borderRadius: BorderRadius.circular(8),
        onTap: onTap,
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 5),
          child: Row(
            mainAxisSize: MainAxisSize.min,
            children: [
              if (done) ...[const Icon(Icons.check, size: 14, color: Colors.white), const SizedBox(width: 3)],
              Text(
                label,
                style: TextStyle(
                  fontSize: 11,
                  fontWeight: FontWeight.w800,
                  color: done ? Colors.white : Colors.black,
                  letterSpacing: 0.3,
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// One short line instead of rows: nothing to show, loading, or a problem.
class CardMessage extends StatelessWidget {
  const CardMessage({super.key, required this.text, this.loading = false, this.action});

  final String text;
  final bool loading;
  final Widget? action;

  @override
  Widget build(BuildContext context) {
    return Padding(
      padding: const EdgeInsets.fromLTRB(4, 10, 4, 6),
      child: Row(
        children: [
          if (loading) ...[
            const SizedBox(
              width: 16,
              height: 16,
              child: CircularProgressIndicator(strokeWidth: 2, color: Colors.white),
            ),
            const SizedBox(width: 10),
          ],
          Expanded(
            child: Text(
              text,
              style: const TextStyle(color: Colors.white, fontSize: 15, fontWeight: FontWeight.w600),
            ),
          ),
          ?action,
        ],
      ),
    );
  }
}
