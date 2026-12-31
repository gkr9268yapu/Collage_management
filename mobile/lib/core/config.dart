import 'dart:ui' show Color;

/// App settings that change per college / per build.
///
/// They come from the college's config file (colleges/<code>/college.json): build_college.ps1
/// turns it into mobile/college/defines.json and builds with --dart-define-from-file.
/// The defaults below are MIT's, so a plain `flutter run` still works while developing.
///
/// The server address defaults to the Android emulator's way of reaching this PC
/// (10.0.2.2 = "the computer the emulator runs on"). For a real phone, run e.g.:
///   flutter run --dart-define=API_BASE_URL=http://192.168.1.20:8000
const String _apiBaseDefine = String.fromEnvironment('API_BASE_URL', defaultValue: 'http://10.0.2.2:8000');

/// The server's address. 'same-origin' (the web test version, see test_web.ps1) = the address the page
/// itself came from, so it works whatever this PC's Wi-Fi address is today.
final String apiBaseUrl = _apiBaseDefine == 'same-origin' ? Uri.base.origin : _apiBaseDefine;

/// true for the web test version only (test_web.ps1): it may use plain http on your own Wi-Fi.
/// Never set for the builds given to colleges.
const bool testBuild = bool.fromEnvironment('TEST_BUILD');

/// "MIT College": the app's title.
const String collegeName = String.fromEnvironment('COLLEGE_NAME', defaultValue: 'MIT College');

/// "MIT": the big text in the header, login and splash screens.
const String collegeShortName = String.fromEnvironment('COLLEGE_SHORT_NAME', defaultValue: 'MIT');

/// The college's main colour, e.g. #1F3A6E. The whole colour scheme is made from it.
const String collegeColorHex = String.fromEnvironment('COLLEGE_COLOR', defaultValue: '#1F3A6E');

final Color collegeColor = colorFromHex(collegeColorHex);

/// '#1F3A6E' -> Color(0xFF1F3A6E). A wrong value falls back to MIT's blue.
Color colorFromHex(String hex) {
  final match = RegExp(r'^#?([0-9a-fA-F]{6})$').firstMatch(hex.trim());
  return Color(0xFF000000 | int.parse(match?.group(1) ?? '1F3A6E', radix: 16));
}

const String apiPrefix = '/api/v1';

/// The college's privacy policy: a web page on the college's own server (Play Store asks for it).
/// The college's logo for the top of the home screen is in the app (assets/college/header_logo.png),
/// put there by build_college.ps1 from college.json "header_logo". false = the short name as text.
const bool hasHeaderLogo = bool.fromEnvironment('HAS_HEADER_LOGO');
const String headerLogoAsset = 'assets/college/header_logo.png';

/// The login page: the college's full name, its motto, the campus photo and the logo for dark backgrounds, from
/// "portal" in college.json (the website's login page uses the same). Without a photo the top is a plain colour,
/// without a logo it shows the short name.
const String collegeFullName = String.fromEnvironment('COLLEGE_FULL_NAME', defaultValue: collegeName);
const String collegeMotto = String.fromEnvironment('COLLEGE_MOTTO');
const bool hasLoginPhoto = bool.fromEnvironment('HAS_LOGIN_PHOTO');
const bool hasLoginLogo = bool.fromEnvironment('HAS_LOGIN_LOGO');
const String loginPhotoAsset = 'assets/college/login_photo.jpg';
const String loginLogoAsset = 'assets/college/login_logo.png';

/// The line at the bottom of the home screen's "Upcoming activities" card.
const String appTagline = 'Manage, Track and Grow';

final Uri privacyPolicyUrl = Uri.parse('$apiBaseUrl/privacy');

/// Why this build may not talk to [baseUrl], or null if it is fine.
/// A release build (the one given to the college) must use https, so passwords, marks and chats
/// are encrypted on the way. Plain http is only allowed while developing.
String? serverAddressProblem({required String baseUrl, required bool release}) {
  if (!release || baseUrl.startsWith('https://')) return null;
  return 'This app was built with an unsafe server address ($baseUrl). '
      'Release builds need an https:// address: build with --dart-define=API_BASE_URL=https://...';
}
