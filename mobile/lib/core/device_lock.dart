import 'package:flutter/foundation.dart' show kIsWeb;
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:local_auth/local_auth.dart';

/// yes = the owner of the phone; no = cancelled or not recognised; none = this phone has no screen lock.
enum LockAnswer { yes, no, none }

/// Asks the phone "is this your owner?": fingerprint, face, or the PIN of the screen lock.
/// The phone does it by itself; the app only hears yes or no and never sees a fingerprint or a PIN.
abstract class DeviceLock {
  Future<LockAnswer> ask();
}

class PhoneLock implements DeviceLock {
  const PhoneLock();

  @override
  Future<LockAnswer> ask() async {
    if (kIsWeb) return LockAnswer.none; // a browser has no screen lock to ask
    final phone = LocalAuthentication();
    try {
      if (!await phone.isDeviceSupported()) return LockAnswer.none;
      final yes = await phone.authenticate(
        localizedReason: 'Show that it is you, to open the college app',
        sensitiveTransaction: false, // a recognised face opens it at once, without another tap
        persistAcrossBackgrounding: true,
      );
      return yes ? LockAnswer.yes : LockAnswer.no;
    } on LocalAuthException catch (e) {
      return switch (e.code) {
        LocalAuthExceptionCode.noCredentialsSet ||
        LocalAuthExceptionCode.noBiometricsEnrolled ||
        LocalAuthExceptionCode.noBiometricHardware => LockAnswer.none,
        _ => LockAnswer.no,
      };
    } catch (_) {
      return LockAnswer.none; // the phone can't tell: the password decides
    }
  }
}

/// Tests put a fake here.
final deviceLockProvider = Provider<DeviceLock>((ref) => const PhoneLock());
