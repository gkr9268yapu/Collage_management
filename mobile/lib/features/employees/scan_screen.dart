/// The button Scan: read the QR code at the door when arriving and when leaving (Stage 17).
library;

import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mobile_scanner/mobile_scanner.dart';

import '../../data/time_models.dart';
import '../admin/admin_common.dart';
import '../auth/auth_controller.dart';
import '../office/office_common.dart' show NoteBox, sentence;
import '../office/soft.dart';
import '../timetable/timetable_common.dart' show SoftPage, substituteColor;
import 'leave_common.dart' show employeeRepositoryProvider;
import 'times_common.dart';

/// The picture of the camera, which gives every QR code it sees. Tests put a button here. Null = no camera here: in a
/// browser the library would load code from another company's address, so the browser version of the app has none.
final scanCameraProvider = Provider<Widget Function(ValueChanged<String> onCode)?>(
  (ref) => kIsWeb ? null : (onCode) => _Camera(onCode),
);

class _Camera extends StatefulWidget {
  const _Camera(this.onCode);
  final ValueChanged<String> onCode;

  @override
  State<_Camera> createState() => _CameraState();
}

class _CameraState extends State<_Camera> {
  final _camera = MobileScannerController(formats: const [BarcodeFormat.qrCode]);

  @override
  void dispose() {
    _camera.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => MobileScanner(
    controller: _camera,
    onDetect: (found) {
      for (final code in found.barcodes) {
        if (code.rawValue case final text? when text.isNotEmpty) return widget.onCode(text);
      }
    },
    errorBuilder: (context, error) => ColoredBox(
      color: Colors.black,
      child: Center(
        child: Padding(
          padding: const EdgeInsets.all(24),
          child: Text(
            error.errorCode == MobileScannerErrorCode.permissionDenied
                ? 'The app may not use the camera. Allow it in the settings of your phone: Apps, this app, Permissions, '
                      'Camera.'
                : 'The camera does not start. Close other apps that use it, and open this page again.',
            textAlign: TextAlign.center,
            style: const TextStyle(color: Colors.white, fontSize: 15, height: 1.4),
          ),
        ),
      ),
    ),
  );
}

class ScanScreen extends ConsumerStatefulWidget {
  const ScanScreen({super.key});

  @override
  ConsumerState<ScanScreen> createState() => _ScanScreenState();
}

class _ScanScreenState extends ConsumerState<ScanScreen> {
  ScanResult? _result;
  String? _problem;
  bool _sending = false, _other = false;

  Future<void> _found(String code) async {
    if (_sending || _result != null || _problem != null) return;
    if (!code.startsWith('MITC:')) {
      if (!_other) setState(() => _other = true);
      return;
    }
    setState(() => _sending = true);
    try {
      final r = await ref.read(employeeRepositoryProvider).scan(code);
      if (mounted) setState(() => _result = r);
    } catch (e) {
      if (mounted) setState(() => _problem = sentence(errorText(e)));
    }
    if (!mounted) return;
    setState(() => _sending = false);
    forgetTimes(ref);
  }

  void _again() => setState(() {
    _result = null;
    _problem = null;
    _other = false;
  });

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    final camera = ref.watch(scanCameraProvider);
    return SoftPage(
      title: 'Scan',
      body: ListView(
        padding: const EdgeInsets.fromLTRB(softGap, 4, softGap, softGap),
        children: [
          if (_result case final r?)
            _Answer(r)
          else if (_problem case final text?)
            SoftCard(
              key: const Key('scan_problem'),
              title: 'Not saved',
              children: [
                const SizedBox(height: 12),
                NoteBox([text], warning: true),
                const SizedBox(height: 16),
                FilledButton.icon(
                  key: const Key('scan_again'),
                  icon: const Icon(Icons.qr_code_scanner),
                  label: const Text('Scan again'),
                  onPressed: _again,
                ),
              ],
            )
          else if (camera == null)
            const NoteBox(key: Key('scan_no_camera'), [
              'The camera works only in the app on your phone, not in a browser.',
              'If you cannot scan, write your time on the page My times with “I forgot to scan”. HR confirms it.',
            ])
          else ...[
            Text(
              'Point the phone at the code on the screen at the door, when you arrive and when you leave.',
              style: s.text,
            ),
            const SizedBox(height: 14),
            AspectRatio(
              aspectRatio: 0.9,
              child: ClipRRect(
                borderRadius: BorderRadius.circular(22),
                child: Stack(
                  fit: StackFit.expand,
                  children: [
                    camera(_found),
                    IgnorePointer(
                      child: Center(
                        child: FractionallySizedBox(
                          widthFactor: 0.68,
                          child: AspectRatio(
                            aspectRatio: 1,
                            child: DecoratedBox(
                              decoration: BoxDecoration(
                                border: Border.all(color: Colors.white, width: 3),
                                borderRadius: BorderRadius.circular(24),
                              ),
                            ),
                          ),
                        ),
                      ),
                    ),
                    if (_sending)
                      const ColoredBox(
                        color: Color(0x99000000),
                        child: Center(child: CircularProgressIndicator(color: Colors.white)),
                      ),
                  ],
                ),
              ),
            ),
            if (_other) ...[
              const SizedBox(height: 14),
              const NoteBox(['This is another QR code. Use the one on the screen at the door.'], warning: true),
            ],
          ],
          const SizedBox(height: 12),
          TextButton.icon(
            key: const Key('scan_my_times'),
            icon: const Icon(Icons.schedule),
            label: const Text('My times'),
            onPressed: () => context.push('/my-times'),
          ),
        ],
      ),
    );
  }
}

/// "Good morning, Maya. Arrived 09:52"
class _Answer extends ConsumerWidget {
  const _Answer(this.r);
  final ScanResult r;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = Soft.of(context), good = substituteColor(context);
    final auth = ref.watch(authControllerProvider);
    final name = auth is LoggedIn ? auth.user.fullName.split(' ').first : '';
    final hello = switch (r.at.hour) {
      < 12 => 'Good morning',
      < 17 => 'Good afternoon',
      _ => 'Good evening',
    };
    final (title, text) = switch (r.kind) {
      'arrived' => ('$hello, $name', 'Arrived ${clock(r.at)}'),
      'left' => ('Goodbye, $name', 'Left ${clock(r.at)}'),
      _ => ('Already scanned', 'Your scan of a moment ago is saved'),
    };
    return SoftCard(
      key: const Key('scan_done'),
      children: [
        const SizedBox(height: 12),
        Icon(Icons.check_circle_rounded, size: 84, color: good),
        const SizedBox(height: 14),
        Text(title, textAlign: TextAlign.center, style: s.heading.copyWith(fontSize: 22)),
        const SizedBox(height: 4),
        Text(text, textAlign: TextAlign.center, style: s.text.copyWith(fontSize: 18)),
        if (r.kind == 'arrived' && r.late != null) ...[
          const SizedBox(height: 10),
          Center(child: Tag(lateText(r.late!), color: warnColor(context))),
        ],
        if (r.kind == 'left') ...[
          const SizedBox(height: 10),
          Text(
            'Do you come back today? Then scan again when you go home. The last scan counts.',
            textAlign: TextAlign.center,
            style: s.small,
          ),
        ],
        const SizedBox(height: 20),
        FilledButton(key: const Key('scan_ok'), onPressed: () => context.go('/'), child: const Text('Done')),
      ],
    );
  }
}
