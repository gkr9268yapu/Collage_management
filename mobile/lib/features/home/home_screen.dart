import 'package:material_ui/material_ui.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';

import '../../core/config.dart';
import '../../core/theme.dart';
import '../../data/models.dart';
import '../auth/auth_controller.dart';
import '../employees/leave_common.dart' show leaveWaitingProvider;
import '../employees/leave_screens.dart' show LeaveWaitingCard;
import '../employees/salary_common.dart' show salaryApprovalsProvider;
import '../employees/salary_screens.dart' show SalaryWaitingCard;
import '../notifications/notification_providers.dart';
import '../profile/person_avatar.dart';
import 'approvals_card.dart';
import 'coming_up_card.dart';
import 'home_menu.dart';
import 'home_providers.dart';
import 'tiles.dart';
import 'upcoming_card.dart';

/// The home screen (new design, Stage 10a): header (☰ menu, logo, dark mode, avatar), the blue
/// "Upcoming activities" card, the feature tiles, and the bottom bar (Home, Search, Bell, Profile).
class HomeScreen extends ConsumerStatefulWidget {
  const HomeScreen({super.key});

  @override
  ConsumerState<HomeScreen> createState() => _HomeScreenState();
}

class _HomeScreenState extends ConsumerState<HomeScreen> with WidgetsBindingObserver {
  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
  }

  @override
  void dispose() {
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  // back from another app: work may have been published or attendance taken meanwhile
  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) {
      ref.invalidate(homeCardProvider);
      ref.invalidate(approvalsBoardProvider);
      ref.invalidate(leaveWaitingProvider);
      ref.invalidate(unreadCountProvider);
    }
  }

  @override
  Widget build(BuildContext context) {
    final auth = ref.watch(authControllerProvider);
    if (auth is! LoggedIn) return const SizedBox.shrink();
    final dark = Theme.of(context).brightness == Brightness.dark;
    final role = auth.user.role;
    final tiles = tilesOf(auth.user);
    final squares = [
      for (final t in tiles)
        if (!t.wide) t,
    ];
    final rows = [
      for (final t in tiles)
        if (t.wide) t,
    ];

    return Scaffold(
      backgroundColor: dark ? MitColors.darkPage : MitColors.homePage,
      drawer: HomeMenu(user: auth.user),
      bottomNavigationBar: const HomeNavBar(),
      body: Column(
        children: [
          MitHeader(user: auth.user),
          if (auth.offline) const _OfflineBanner(),
          Expanded(
            child: RefreshIndicator(
              onRefresh: () async {
                ref.invalidate(homeCardProvider);
                ref.invalidate(approvalsBoardProvider);
                ref.invalidate(leaveWaitingProvider);
                ref.invalidate(salaryApprovalsProvider);
                try {
                  await ref.read(homeCardProvider.future);
                  if (auth.user.answersRequests) await ref.read(approvalsBoardProvider.future);
                  if (auth.user.answersLeave) await ref.read(leaveWaitingProvider.future);
                  if (auth.user.answersSalaries) await ref.read(salaryApprovalsProvider(false).future);
                } catch (_) {
                  // the card itself shows the problem, with "Try again"
                }
              },
              // Not a ListView: that throws the cards at the top away once they are far off the screen. At the bottom
              // of the page the bounce brought them back, they loaded again (small, then big), and pushed everything
              // down: the page jumped up by itself. This page is short, so all of it stays.
              child: SingleChildScrollView(
                key: const Key('home_list'),
                physics: const AlwaysScrollableScrollPhysics(), // pulling down works on a short page too
                padding: const EdgeInsets.fromLTRB(16, 12, 16, 16),
                child: Column(
                  crossAxisAlignment: CrossAxisAlignment.stretch,
                  children: [
                    if (!auth.offline && role != Role.staff) ...[UpcomingCard(role: role), const SizedBox(height: 18)],
                    if (!auth.offline && auth.user.answersRequests) ...[
                      const ApprovalsCard(),
                      const SizedBox(height: 18),
                    ],
                    if (!auth.offline && auth.user.answersLeave) ...[
                      const LeaveWaitingCard(),
                      const SizedBox(height: 18),
                    ],
                    if (!auth.offline && auth.user.answersSalaries) ...[
                      const SalaryWaitingCard(),
                      const SizedBox(height: 18),
                    ],
                    if (!auth.offline) const ComingUpCard(), // below what waits for an answer
                    if (!auth.offline && role == Role.teacher) const QuestionsCard(),
                    if (squares.isNotEmpty)
                      GridView.count(
                        key: const Key('tile_grid'),
                        // no padding of its own: without this a grid adds the phone's status-bar height on top
                        // (the header already handles that), which left a gap under the card on real phones
                        padding: EdgeInsets.zero,
                        crossAxisCount: columnsFor(role),
                        shrinkWrap: true,
                        physics: const NeverScrollableScrollPhysics(),
                        mainAxisSpacing: 14,
                        crossAxisSpacing: 14,
                        childAspectRatio: 1.05,
                        children: [for (final tile in squares) _TileCard(tile: tile)],
                      ),
                    for (final (i, tile) in rows.indexed) ...[
                      if (i > 0 || squares.isNotEmpty) const SizedBox(height: 14),
                      _WideRow(tile: tile),
                    ],
                  ],
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

/// White top bar: ☰ menu, the college logo (or short name), light/dark switch, round avatar.
class MitHeader extends ConsumerWidget {
  const MitHeader({super.key, required this.user});

  final AppUser user;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final dark = Theme.of(context).brightness == Brightness.dark;
    final ink = dark ? Colors.white : const Color(0xFF222222);
    return Material(
      color: dark ? MitColors.darkTile : Colors.white,
      child: SafeArea(
        bottom: false,
        child: Padding(
          padding: const EdgeInsets.fromLTRB(6, 8, 14, 8),
          child: Row(
            children: [
              IconButton(
                key: const Key('menu_button'),
                tooltip: 'Menu',
                iconSize: 30,
                icon: Icon(Icons.menu, color: ink),
                onPressed: () => Scaffold.of(context).openDrawer(),
              ),
              const SizedBox(width: 4),
              Expanded(
                child: Align(
                  alignment: Alignment.centerLeft,
                  child: CollegeLogo(color: ink),
                ),
              ),
              IconButton(
                key: const Key('theme_toggle'),
                tooltip: dark ? 'Switch to light mode' : 'Switch to dark mode',
                iconSize: 30,
                icon: Icon(dark ? Icons.light_mode_outlined : Icons.dark_mode_outlined, color: ink),
                onPressed: () => ref.read(themeModeProvider.notifier).toggle(),
              ),
              const SizedBox(width: 6),
              Semantics(
                button: true,
                label: 'Profile',
                child: InkWell(
                  key: const Key('avatar'),
                  customBorder: const CircleBorder(),
                  onTap: () => context.push('/profile'),
                  child: UserAvatar(user: user, radius: 21),
                ),
              ),
            ],
          ),
        ),
      ),
    );
  }
}

/// The college's logo picture (college.json "header_logo"), or its short name in big letters.
class CollegeLogo extends StatelessWidget {
  const CollegeLogo({super.key, required this.color, this.height = 44});

  final Color color;
  final double height;

  @override
  Widget build(BuildContext context) {
    final text = FittedBox(
      // a longer short name (up to 10 letters) shrinks to fit instead of overflowing
      fit: BoxFit.scaleDown,
      child: Text(
        collegeShortName,
        key: const Key('college_name_logo'),
        style: TextStyle(fontSize: height * 0.9, fontWeight: FontWeight.w800, letterSpacing: 1, color: color),
      ),
    );
    if (!hasHeaderLogo) return text;
    return Image.asset(
      headerLogoAsset,
      key: const Key('college_logo'),
      height: height,
      fit: BoxFit.contain,
      semanticLabel: collegeName,
      errorBuilder: (_, _, _) => text,
    );
  }
}

/// Round avatar with the user's initials (photos come in part 10d).
/// The logged-in person's round picture (photo or initials).
class UserAvatar extends StatelessWidget {
  const UserAvatar({super.key, required this.user, this.radius = 20});

  final AppUser user;
  final double radius;

  @override
  Widget build(BuildContext context) =>
      PersonAvatar(userId: user.id, name: user.fullName, photoId: user.photoId, radius: radius);
}

/// The round light-blue circle with the feature's icon (tiles, wide rows and the menu).
class FeatureIcon extends StatelessWidget {
  const FeatureIcon({super.key, required this.icon, this.size = 50});

  final IconData icon;
  final double size;

  @override
  Widget build(BuildContext context) {
    final dark = Theme.of(context).brightness == Brightness.dark;
    final blue = cardBlue(collegeColor);
    return Container(
      width: size,
      height: size,
      decoration: BoxDecoration(
        shape: BoxShape.circle,
        color: dark ? blue.withValues(alpha: 0.25) : blue.withValues(alpha: 0.12),
      ),
      child: Icon(icon, size: size * 0.56, color: dark ? Colors.white : blue),
    );
  }
}

class _TileCard extends StatelessWidget {
  const _TileCard({required this.tile});

  final HomeTile tile;

  @override
  Widget build(BuildContext context) {
    final dark = Theme.of(context).brightness == Brightness.dark;
    return Card(
      key: Key('tile_${tile.key}'),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: () => context.push('/feature/${tile.key}'),
        child: Padding(
          padding: const EdgeInsets.all(8),
          child: Column(
            mainAxisAlignment: MainAxisAlignment.center,
            children: [
              const Spacer(),
              Flexible(
                flex: 6,
                child: FittedBox(child: FeatureIcon(icon: tile.icon)),
              ),
              const SizedBox(height: 8),
              FittedBox(
                fit: BoxFit.scaleDown,
                child: Text(
                  tile.label,
                  style: TextStyle(
                    fontSize: 13,
                    fontWeight: FontWeight.w700,
                    color: dark ? Colors.white : const Color(0xFF222222),
                  ),
                ),
              ),
              const Spacer(),
            ],
          ),
        ),
      ),
    );
  }
}

/// "Teachers  >" under the tiles.
class _WideRow extends StatelessWidget {
  const _WideRow({required this.tile});

  final HomeTile tile;

  @override
  Widget build(BuildContext context) {
    final dark = Theme.of(context).brightness == Brightness.dark;
    final ink = dark ? Colors.white : const Color(0xFF222222);
    return Card(
      key: Key('tile_${tile.key}'),
      clipBehavior: Clip.antiAlias,
      child: InkWell(
        onTap: () => context.push('/feature/${tile.key}'),
        child: Padding(
          padding: const EdgeInsets.symmetric(horizontal: 18, vertical: 10),
          child: Row(
            children: [
              FeatureIcon(icon: tile.icon, size: 42),
              const SizedBox(width: 14),
              Expanded(
                child: Text(
                  tile.label,
                  style: TextStyle(fontSize: 14, fontWeight: FontWeight.w700, color: ink),
                ),
              ),
              Icon(Icons.chevron_right, color: ink),
            ],
          ),
        ),
      ),
    );
  }
}

/// Where the bottom bar is shown: its own three screens, or [inside] any other page.
enum NavTab { home, search, bell, inside }

/// Any page with the bottom bar under it: the page (its own top bar and its content) gets the space above
/// the bar. While the keyboard is open the bar makes room for the text.
class WithNavBar extends StatelessWidget {
  const WithNavBar({super.key, required this.child, this.soft = false});
  final Widget child;
  final bool soft; // the page is light blue-grey like Home, so the space around the bar is too

  @override
  Widget build(BuildContext context) {
    final keyboard = MediaQuery.viewInsetsOf(context).bottom > 0;
    return ColoredBox(
      color: soft && Theme.of(context).brightness == Brightness.light
          ? MitColors.homePage
          : Theme.of(context).scaffoldBackgroundColor,
      child: Column(
        children: [
          Expanded(
            // the bar already keeps clear of the phone's own bottom edge
            child: MediaQuery.removePadding(context: context, removeBottom: !keyboard, child: child),
          ),
          if (!keyboard) const HomeNavBar(current: NavTab.inside),
        ],
      ),
    );
  }
}

/// The bottom bar: Home, Search, the bell (with the red unread number)
/// and Profile. Moving between Search and the bell replaces the screen, so Back (or a swipe) from either
/// always returns to Home (or to the page where it was tapped); Home itself clears everything above it.
class HomeNavBar extends ConsumerWidget {
  const HomeNavBar({super.key, this.current = NavTab.home});

  final NavTab current;

  static const _routes = {NavTab.search: '/search', NavTab.bell: '/notifications'};

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final count = ref.watch(unreadCountProvider).value ?? 0;
    // the search is about classes: nothing in it for a person of the office
    final searches = switch (ref.watch(authControllerProvider)) {
      LoggedIn(:final user) => user.role != Role.staff,
      _ => true,
    };
    final unread = current == NavTab.bell ? 0 : count; // open: you are looking at them
    final dark = Theme.of(context).brightness == Brightness.dark;
    final ink = dark ? Colors.white : Colors.black;

    Future<void> open(NavTab? tab) async {
      if (tab == current) return; // already here
      if (tab == null) {
        await context.push('/profile'); // no bar there: Back returns here
      } else if (tab == NavTab.home) {
        context.go('/');
        return;
      } else if (current == NavTab.home || current == NavTab.inside) {
        await context.push(_routes[tab]!);
      } else {
        context.pushReplacement(_routes[tab]!); // Search <-> bell: don't pile up screens
        return;
      }
      ref.invalidate(unreadCountProvider); // back here: things may have been read meanwhile
    }

    Widget item(String key, IconData icon, String label, NavTab? tab, {int badge = 0}) {
      final selected = tab == current;
      return Expanded(
        child: Semantics(
          button: true,
          selected: selected,
          label: badge > 0 ? '$label, $badge unread' : label,
          child: InkWell(
            key: Key(key),
            borderRadius: BorderRadius.circular(22),
            onTap: () => open(tab),
            child: Container(
              height: 48,
              margin: const EdgeInsets.symmetric(horizontal: 6),
              decoration: BoxDecoration(
                color: selected ? (dark ? Colors.white24 : const Color(0xFFBDBDBD)) : null,
                borderRadius: BorderRadius.circular(22),
              ),
              // Center: a Badge with a number fills its box and pushes the icon to the top-left
              // corner; centred, it hugs the icon, so the bell stays put whether or not a number shows
              child: Center(
                child: Badge(
                  key: badge > 0 ? Key('${key}_badge') : null,
                  isLabelVisible: badge > 0,
                  label: Text(badge > 99 ? '99+' : '$badge'),
                  child: Icon(icon, size: 30, color: ink, key: Key('${key}_icon')),
                ),
              ),
            ),
          ),
        ),
      );
    }

    // Hero: when a page opens, the bar stays where it is and only the page moves
    return Hero(
      tag: 'nav_bar',
      transitionOnUserGestures: true,
      child: Material(
        type: MaterialType.transparency,
        child: SafeArea(
          top: false,
          child: Container(
            margin: const EdgeInsets.fromLTRB(14, 4, 14, 10),
            padding: const EdgeInsets.symmetric(horizontal: 8, vertical: 6),
            decoration: BoxDecoration(
              color: dark ? MitColors.darkTile : Colors.white,
              borderRadius: BorderRadius.circular(30),
              boxShadow: const [BoxShadow(color: Color(0x22000000), blurRadius: 8, offset: Offset(0, 2))],
            ),
            child: Row(
              children: [
                item('nav_home', Icons.home_rounded, 'Home', NavTab.home),
                if (searches) item('nav_search', Icons.search_rounded, 'Search', NavTab.search),
                item('nav_bell', Icons.notifications_rounded, 'Notifications', NavTab.bell, badge: unread),
                item('nav_profile', Icons.person_rounded, 'Profile', null),
              ],
            ),
          ),
        ),
      ),
    );
  }
}

class _OfflineBanner extends StatelessWidget {
  const _OfflineBanner();

  @override
  Widget build(BuildContext context) {
    final scheme = Theme.of(context).colorScheme;
    return Container(
      key: const Key('offline_banner'),
      width: double.infinity,
      color: scheme.tertiaryContainer,
      padding: const EdgeInsets.symmetric(horizontal: 16, vertical: 8),
      child: Text(
        'Offline – showing your saved profile',
        style: TextStyle(color: scheme.onTertiaryContainer),
        textAlign: TextAlign.center,
      ),
    );
  }
}
