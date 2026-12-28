/// The look of the newer office pages (Reports, and the dashboard on Home): soft cards on a light blue-grey page,
/// even gaps, and bars that move gently to their new length.
library;

import 'package:material_ui/material_ui.dart';

import '../../core/config.dart';
import '../../core/theme.dart';

/// Between two cards, and from the edge of the screen.
const softGap = 16.0;

class Soft {
  Soft.of(BuildContext context)
    : dark = Theme.of(context).brightness == Brightness.dark,
      still = MediaQuery.disableAnimationsOf(context);
  final bool dark;
  final bool still; // the phone is set to "remove animations"

  Color get page => dark ? MitColors.darkPage : MitColors.homePage;
  Color get card => dark ? const Color(0xFF1E2126) : Colors.white;
  Color get ink => dark ? const Color(0xFFF2F4F8) : const Color(0xFF17202E);
  Color get mute => dark ? const Color(0xFFA6AFBD) : const Color(0xFF5B6678);
  Color get line => dark ? const Color(0xFF31363E) : const Color(0xFFE8ECF3);
  Color get track => dark ? const Color(0xFF2C313A) : const Color(0xFFEDF1F8);
  Color get blue => dark ? Color.lerp(cardBlue(collegeColor), Colors.white, 0.22)! : cardBlue(collegeColor);
  Color get paleBlue => blue.withValues(alpha: dark ? 0.42 : 0.3);

  TextStyle get heading => TextStyle(color: ink, fontSize: 17, height: 1.3, fontWeight: FontWeight.w700);
  TextStyle get text => TextStyle(color: ink, fontSize: 15, height: 1.35);
  TextStyle get small => TextStyle(color: mute, fontSize: 13, height: 1.4);

  Duration get move => still ? Duration.zero : const Duration(milliseconds: 450);
  Duration get open => still ? Duration.zero : const Duration(milliseconds: 220);
}

/// A white card with round corners. [title] and [sub] stand at the top.
class SoftCard extends StatelessWidget {
  const SoftCard({super.key, required this.children, this.title, this.sub, this.count, this.color});
  final String? title;
  final String? sub;
  final int? count; // a small number after the title
  final Color? color;
  final List<Widget> children;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    return Container(
      width: double.infinity,
      padding: const EdgeInsets.all(18),
      decoration: BoxDecoration(
        color: color ?? s.card,
        borderRadius: BorderRadius.circular(22),
        boxShadow: s.dark ? null : const [BoxShadow(color: Color(0x14223A66), blurRadius: 18, offset: Offset(0, 6))],
      ),
      child: Material(
        type: MaterialType.transparency, // so that a touch shows on the card
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            if (title != null)
              Semantics(
                header: true,
                child: Row(
                  children: [
                    Flexible(
                      child: Text(title!, style: color == null ? s.heading : s.heading.copyWith(color: Colors.white)),
                    ),
                    if ((count ?? 0) > 0) ...[const SizedBox(width: 10), CountPill(count!, onColor: color != null)],
                  ],
                ),
              ),
            if (sub != null) ...[
              const SizedBox(height: 4),
              Text(sub!, style: color == null ? s.small : s.small.copyWith(color: const Color(0xFFE3EBFB))),
            ],
            ...children,
          ],
        ),
      ),
    );
  }
}

class CountPill extends StatelessWidget {
  const CountPill(this.count, {super.key, this.onColor = false});
  final int count;
  final bool onColor;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    return Container(
      padding: const EdgeInsets.symmetric(horizontal: 10, vertical: 2),
      decoration: BoxDecoration(color: onColor ? Colors.white : s.track, borderRadius: BorderRadius.circular(20)),
      child: Text(
        '$count',
        style: TextStyle(
          color: onColor ? const Color(0xFF17202E) : s.ink,
          fontSize: 13,
          height: 1.4,
          fontWeight: FontWeight.w700,
        ),
      ),
    );
  }
}

/// A bar from the left, as long as [part] (0 to 1) of its track.
class SoftBar extends StatelessWidget {
  const SoftBar(this.part, {super.key, required this.color, this.height = 8});
  final double part;
  final Color color;
  final double height;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    return ClipRRect(
      borderRadius: BorderRadius.circular(height),
      child: Container(
        height: height,
        color: s.track,
        alignment: Alignment.centerLeft,
        child: TweenAnimationBuilder<double>(
          tween: Tween(begin: 0, end: part.clamp(0, 1)),
          duration: s.move,
          curve: Curves.easeOutCubic,
          builder: (_, v, _) => FractionallySizedBox(
            widthFactor: v,
            heightFactor: 1,
            child: DecoratedBox(
              decoration: BoxDecoration(color: color, borderRadius: BorderRadius.circular(height)),
            ),
          ),
        ),
      ),
    );
  }
}

/// A row that opens and closes what is under it.
class SoftFold extends StatelessWidget {
  const SoftFold({super.key, required this.open, required this.onTap, required this.row, required this.inside});
  final bool open;
  final VoidCallback onTap;
  final Widget row;
  final Widget inside;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        Semantics(
          button: true,
          expanded: open,
          child: InkWell(
            borderRadius: BorderRadius.circular(12),
            hoverColor: Colors.transparent,
            highlightColor: Colors.transparent,
            onTap: onTap,
            child: Padding(
              padding: const EdgeInsets.symmetric(vertical: 10),
              child: Row(
                children: [
                  Expanded(child: row),
                  const SizedBox(width: 6),
                  AnimatedRotation(
                    turns: open ? 0.5 : 0,
                    duration: s.open,
                    child: Icon(Icons.keyboard_arrow_down_rounded, size: 22, color: s.mute),
                  ),
                ],
              ),
            ),
          ),
        ),
        AnimatedSize(
          duration: s.open,
          curve: Curves.easeOutCubic,
          alignment: Alignment.topCenter,
          child: open ? inside : const SizedBox(width: double.infinity),
        ),
      ],
    );
  }
}
