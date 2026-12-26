import 'dart:convert';

import 'package:flutter_secure_storage/flutter_secure_storage.dart';
import 'package:shared_preferences/shared_preferences.dart';

import '../data/models.dart';

/// Where the login session is kept on the phone.
abstract class SessionStore {
  Future<Session?> read();
  Future<void> write(Session session);
  Future<void> clear();

  /// The key by which the server knows this phone (Stage 11d). It stays after a logout.
  Future<String?> readDeviceKey();
  Future<void> writeDeviceKey(String key);
}

const _deviceKey = 'device_key_v1';

/// Real store: Android's encrypted storage, so tokens are not readable by other apps.
class SecureSessionStore implements SessionStore {
  SecureSessionStore([FlutterSecureStorage? storage]) : _storage = storage ?? const FlutterSecureStorage();

  static const _key = 'session_v1';
  final FlutterSecureStorage _storage;

  @override
  Future<Session?> read() async {
    final raw = await _storage.read(key: _key);
    if (raw == null) return null;
    try {
      return Session.fromJson(jsonDecode(raw) as Map<String, dynamic>);
    } on Object {
      await clear(); // saved by an older app version or damaged: start fresh
      return null;
    }
  }

  @override
  Future<void> write(Session session) => _storage.write(key: _key, value: jsonEncode(session.toJson()));

  @override
  Future<void> clear() => _storage.delete(key: _key);

  @override
  Future<String?> readDeviceKey() => _storage.read(key: _deviceKey);

  @override
  Future<void> writeDeviceKey(String key) => _storage.write(key: _deviceKey, value: key);
}

/// The web test version only: the browser's own storage. (The secure storage needs https, which a test
/// on your Wi-Fi doesn't have.) Fine for testing; the real Android/iPhone apps use [SecureSessionStore].
class BrowserSessionStore implements SessionStore {
  BrowserSessionStore(this._prefs);

  static const _key = 'session_v1';
  final SharedPreferences _prefs;

  @override
  Future<Session?> read() async {
    final raw = _prefs.getString(_key);
    if (raw == null) return null;
    try {
      return Session.fromJson(jsonDecode(raw) as Map<String, dynamic>);
    } on Object {
      return null;
    }
  }

  @override
  Future<void> write(Session session) => _prefs.setString(_key, jsonEncode(session.toJson()));

  @override
  Future<void> clear() => _prefs.remove(_key);

  @override
  Future<String?> readDeviceKey() async => _prefs.getString(_deviceKey);

  @override
  Future<void> writeDeviceKey(String key) => _prefs.setString(_deviceKey, key);
}

/// Keeps the session in memory only. Used by tests.
class MemorySessionStore implements SessionStore {
  MemorySessionStore([this.session]);

  Session? session;
  String? deviceKey;

  @override
  Future<Session?> read() async => session;

  @override
  Future<void> write(Session s) async => session = s;

  @override
  Future<void> clear() async => session = null;

  @override
  Future<String?> readDeviceKey() async => deviceKey;

  @override
  Future<void> writeDeviceKey(String key) async => deviceKey = key;
}
