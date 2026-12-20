import 'dart:async';

import 'package:material_ui/material_ui.dart';

import '../../core/theme.dart';
import '../../core/config.dart';

/// A notification that arrives while the app is open: a card slides down from the top (like the
/// phone's own notifications). It goes away by itself after [showFor], when swiped away, when tapped
/// (then [onTap] opens its screen), when another one arrives, or when the user changes screen.
class InAppBanner {
  InAppBanner._();

  static const showFor = Duration(seconds: 4);
  static OverlayEntry? _entry;
  static GlobalKey<_BannerState>? _key;
  static Timer? _timer;

  static bool get isShowing => _entry != null;

  static void show(
    OverlayState overlay, {
    required String title,
    required String body,
    required IconData icon,
    VoidCallback? onTap,
  }) {
    _removeNow();
    final key = GlobalKey<_BannerState>();
    final entry = OverlayEntry(
      builder: (_) => _Banner(
        key: key,
        title: title,
        body: body,
        icon: icon,
        onTap: onTap == null
            ? null
            : () {
                hide();
                onTap();
              },
        onGone: _removeNow,
      ),
    );
    _entry = entry;
    _key = key;
    overlay.insert(entry);
    _timer = Timer(showFor, hide);
  }

  /// Slides it away (nothing happens when none is showing).
  static void hide() {
    _timer?.cancel();
    _timer = null;
    final state = _key?.currentState;
    if (state == null) {
      _removeNow();
    } else {
      state.close();
    }
  }

  static void _removeNow() {
    _timer?.cancel();
    _timer = null;
    _entry?.remove();
    _entry = null;
    _key = null;
  }
}

class _Banner extends StatefulWidget {
  const _Banner({
    super.key,
    required this.title,
    required this.body,
    required this.icon,
    required this.onGone,
    this.onTap,
  });

  final String title;
  final String body;
  final IconData icon;
  final VoidCallback? onTap;
  final VoidCallback onGone;

  @override
  State<_Banner> createState() => _BannerState();
}

class _BannerState extends State<_Banner> with SingleTickerProviderStateMixin {
  late final AnimationController _slide = AnimationController(
    vsync: this,
    duration: const Duration(milliseconds: 260),
    reverseDuration: const Duration(milliseconds: 200),
  )..forward();
  bool _closing = false;

  Future<void> close() async {
    if (_closing) return;
    _closing = true;
    await _slide.reverse();
    widget.onGone();
  }

  @override
  void dispose() {
    _slide.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    final theme = Theme.of(context);
    final dark = theme.brightness == Brightness.dark;
    final blue = cardBlue(collegeColor);
    return Positioned(
      top: 0,
      left: 0,
      right: 0,
      child: SafeArea(
        bottom: false,
        child: SlideTransition(
          position: Tween(
            begin: const Offset(0, -1.3),
            end: Offset.zero,
          ).animate(CurvedAnimation(parent: _slide, curve: Curves.easeOutCubic)),
          child: Dismissible(
            key: const Key('push_banner_swipe'),
            direction: DismissDirection.up,
            onDismissed: (_) => widget.onGone(),
            child: Padding(
              padding: const EdgeInsets.fromLTRB(12, 8, 12, 0),
              child: Material(
                key: const Key('push_banner'),
                color: dark ? MitColors.darkTile : Colors.white,
                elevation: 6,
                shadowColor: Colors.black45,
                borderRadius: BorderRadius.circular(18),
                clipBehavior: Clip.antiAlias,
                child: InkWell(
                  onTap: widget.onTap,
                  child: Padding(
                    padding: const EdgeInsets.fromLTRB(12, 12, 8, 12),
                    child: Row(
                      children: [
                        Container(
                          width: 40,
                          height: 40,
                          decoration: BoxDecoration(
                            shape: BoxShape.circle,
                            color: dark ? blue.withValues(alpha: 0.3) : blue.withValues(alpha: 0.12),
                          ),
                          child: Icon(widget.icon, size: 22, color: dark ? Colors.white : blue),
                        ),
                        const SizedBox(width: 12),
                        Expanded(
                          child: Column(
                            crossAxisAlignment: CrossAxisAlignment.start,
                            mainAxisSize: MainAxisSize.min,
                            children: [
                              Text(
                                widget.title,
                                maxLines: 1,
                                overflow: TextOverflow.ellipsis,
                                style: theme.textTheme.titleSmall?.copyWith(fontWeight: FontWeight.w700),
                              ),
                              if (widget.body.isNotEmpty)
                                Text(
                                  widget.body,
                                  maxLines: 2,
                                  overflow: TextOverflow.ellipsis,
                                  style: theme.textTheme.bodyMedium?.copyWith(
                                    color: theme.colorScheme.onSurfaceVariant,
                                  ),
                                ),
                            ],
                          ),
                        ),
                        if (widget.onTap != null)
                          Icon(Icons.chevron_right, color: theme.colorScheme.outline)
                        else
                          const SizedBox(width: 8),
                      ],
                    ),
                  ),
                ),
              ),
            ),
          ),
        ),
      ),
    );
  }
}
