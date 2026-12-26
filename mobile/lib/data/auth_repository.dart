import 'package:flutter/foundation.dart' show TargetPlatform, defaultTargetPlatform;
import 'package:dio/dio.dart';

import '../core/api_client.dart';
import 'login_models.dart';
import 'models.dart';

/// Login-related calls to the server. Screens never use Dio directly;
/// they go through repositories like this one (the app's adapter layer).
/// 'ios' on an iPhone, otherwise 'android' (told to the server at login and for notifications).
String get platformName => defaultTargetPlatform == TargetPlatform.iOS ? 'ios' : 'android';

class AuthRepository {
  AuthRepository(this._api);

  final ApiClient _api;
  Options get _public => Options(extra: {ApiClient.noAuth: true});

  Future<T> _call<T>(Future<T> Function() request) async {
    try {
      return await request();
    } on DioException catch (e) {
      throw ApiException.from(e);
    }
  }

  /// Login with ID + password. The server decides the role from the ID.
  /// [deviceKey]: from the last login on this phone. On a new phone some people need a code too (Stage 11d).
  Future<LoginResult> login(String loginId, String password, {String? deviceKey}) => _call(() async {
    final body = await _post('/auth/login', {
      'login_id': loginId,
      'password': password,
      'device_name': platformName,
      'device_key': ?deviceKey,
    });
    return body.containsKey('ticket')
        ? LoginNeedsCode(body['device_key'] as String, CodeStep.fromJson(body))
        : _done(body);
  });

  Future<Map<String, dynamic>> _post(String path, Map<String, Object?> data) async =>
      (await _api.dio.post<Map<String, dynamic>>(path, data: data, options: _public)).data!;

  LoginDone _done(Map<String, dynamic> body) => LoginDone(
    body['device_key'] as String,
    Session(
      accessToken: body['access_token'] as String,
      refreshToken: body['refresh_token'] as String,
      expiresAt: parseUtc(body['session_expires_at'] as String),
      user: AppUser.fromJson(body['user'] as Map<String, dynamic>),
    ),
    (body['backup_codes'] as List?)?.cast<String>(),
  );

  // ---------- safe login (Stage 11d) ----------
  Future<CodeStep> setCodeEmail(String ticket, String email) =>
      _call(() async => CodeStep.fromJson(await _post('/auth/step/email', {'ticket': ticket, 'email': email})));

  Future<CodeStep> resendCode(String ticket) =>
      _call(() async => CodeStep.fromJson(await _post('/auth/step/resend', {'ticket': ticket})));

  /// The code from the email, or a backup code.
  Future<LoginDone> finishLogin(String ticket, String code, String deviceKey) => _call(
    () async => _done(await _post('/auth/step/code', {'ticket': ticket, 'code': code, 'device_key': deviceKey})),
  );

  Future<MyLogins> myLogins() =>
      _call(() async => MyLogins.fromJson((await _api.dio.get<Map<String, dynamic>>('/me/logins')).data!));

  /// That phone or browser is logged out at once.
  Future<void> removeDevice(int id) => _call(() => _api.dio.delete<Object?>('/me/logins/$id'));

  Future<List<String>> newBackupCodes(String password) => _call(() async {
    final r = await _api.dio.post<Map<String, dynamic>>('/me/backup-codes', data: {'password': password});
    return (r.data!['codes'] as List).cast<String>();
  });

  Future<CodeStep> askNewEmail(String email, String password) => _call(() async {
    final r = await _api.dio.post<Map<String, dynamic>>('/me/email', data: {'email': email, 'password': password});
    return CodeStep.fromJson(r.data!);
  });

  Future<AppUser> changeEmail(String ticket, String newCode, String? oldCode) => _call(() async {
    final r = await _api.dio.post<Map<String, dynamic>>(
      '/me/email/confirm',
      data: {'ticket': ticket, 'new_code': newCode, 'old_code': ?oldCode},
    );
    return AppUser.fromJson(r.data!);
  });

  Future<AppUser> fetchMe() => _call(() async {
    final r = await _api.dio.get<Map<String, dynamic>>('/me');
    return AppUser.fromJson(r.data!);
  });

  Future<Tokens> changePassword(String current, String newPassword) => _call(() async {
    final r = await _api.dio.put<Map<String, dynamic>>(
      '/me/password',
      data: {'current_password': current, 'new_password': newPassword},
    );
    return Tokens.fromJson(r.data!);
  });

  /// deviceToken: this phone stops getting push notifications for this user.
  Future<void> logout(String refreshToken, {String? deviceToken}) => _call(() async {
    await _api.dio.post<void>(
      '/auth/logout',
      data: {'refresh_token': refreshToken, 'device_token': ?deviceToken},
      options: _public,
    );
  });

  /// This phone gets my push notifications.
  Future<void> registerDevice(String token) => _call(() async {
    await _api.dio.post<void>('/me/devices', data: {'token': token, 'platform': platformName});
  });
}
