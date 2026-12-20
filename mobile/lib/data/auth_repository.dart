import 'package:flutter/foundation.dart' show TargetPlatform, defaultTargetPlatform;
import 'package:dio/dio.dart';

import '../core/api_client.dart';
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
  Future<Session> login(String loginId, String password) => _call(() async {
    final r = await _api.dio.post<Map<String, dynamic>>(
      '/auth/login',
      data: {'login_id': loginId, 'password': password, 'device_name': platformName},
      options: _public,
    );
    final body = r.data!;
    final user = AppUser.fromJson(body['user'] as Map<String, dynamic>);
    return Session(
      accessToken: body['access_token'] as String,
      refreshToken: body['refresh_token'] as String,
      expiresAt: parseUtc(body['session_expires_at'] as String),
      user: user,
    );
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
