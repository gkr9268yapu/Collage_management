import 'package:material_ui/material_ui.dart';

import '../../core/config.dart';

/// Shown for a moment at app start while the saved session is read.
class SplashScreen extends StatelessWidget {
  const SplashScreen({super.key});

  @override
  Widget build(BuildContext context) => const Scaffold(
    body: Center(
      child: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          Text(collegeShortName, style: TextStyle(fontSize: 56, fontWeight: FontWeight.w700)),
          SizedBox(height: 24),
          CircularProgressIndicator(),
        ],
      ),
    ),
  );
}
