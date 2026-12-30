import 'dart:convert';

import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart' show kIsWeb;

import '../data/models.dart';
import 'config.dart';
import 'session_store.dart';

/// For sending or getting a big file. A phone only gives up when nothing arrives for a while, but a browser
/// counts the whole transfer, so there it needs longer (null = the usual time).
const Duration? bigFileTimeout = kIsWeb ? Duration(minutes: 10) : null;

/// A problem talking to the server, with a message we can show to the user.
class ApiException implements Exception {
  ApiException(this.message, {this.statusCode, this.isNetworkError = false, this.details = const []});

  final String message;

  /// Extra problems listed by the server, e.g. "line 45: student_no 115472 already exists".
  final List<String> details;
  final int? statusCode;

  /// true = we never reached the server (no internet, server off).
  final bool isNetworkError;

  factory ApiException.from(DioException e) {
    final response = e.response;
    if (response == null) {
      return ApiException("Can't reach the server. Check your internet connection.", isNetworkError: true);
    }
    final data = _json(response.data);
    return ApiException(
      _detail(data) ?? 'Something went wrong (${response.statusCode}).',
      statusCode: response.statusCode,
      details: _details(data),
    );
  }

  /// A file download asks for raw bytes, so an error answer arrives as bytes too: read them as JSON.
  static Object? _json(Object? data) {
    if (data is! List<int>) return data;
    try {
      return jsonDecode(utf8.decode(data));
    } on FormatException {
      return null;
    }
  }

  /// FastAPI puts the reason in "detail": a text, or a list of field problems.
  static String? _detail(Object? data) {
    if (data is! Map) return null;
    final detail = data['detail'];
    if (detail is String) return detail;
    if (detail is Map && detail['message'] is String) return detail['message'] as String;
    if (detail is List && detail.isNotEmpty && detail.first is Map) {
      final msg = (detail.first as Map)['msg'];
      if (msg is String) return msg.replaceFirst('Value error, ', '');
    }
    return null;
  }

  /// {"detail": {"message": ..., "errors": [{"line": 3, "error": "..."}, "..."]}}, or "warnings": what to read before
  /// saving anyway
  static List<String> _details(Object? data) {
    if (data is! Map) return const [];
    final detail = data['detail'];
    final list = detail is Map ? detail['errors'] ?? detail['warnings'] : null;
    if (list is! List) return const [];
    return [
      for (final e in list)
        if (e is Map) 'line ${e['line']}: ${e['error']}' else '$e',
    ];
  }

  @override
  String toString() => message;
}

/// Talks to the backend.
/// - Adds the access token to every request.
/// - When the server says 401 (token expired), refreshes the token once and retries.
/// - If the refresh is refused, the session is over: [onSessionEnded] is called.
class ApiClient {
  ApiClient({required this.store, String? baseUrl, HttpClientAdapter? adapter, this.onSessionEnded})
    : dio = _newDio(baseUrl ?? apiBaseUrl, adapter),
      _refreshDio = _newDio(baseUrl ?? apiBaseUrl, adapter) {
    dio.interceptors.add(QueuedInterceptorsWrapper(onRequest: _addToken, onError: _refreshAndRetry));
  }

  final SessionStore store;
  final Dio dio;
  final Dio _refreshDio; // separate, so a refresh never goes through the retry logic
  void Function()? onSessionEnded;

  static const noAuth = 'no_auth';
  static const _retried = 'retried';

  static Dio _newDio(String baseUrl, HttpClientAdapter? adapter) {
    final d = Dio(
      BaseOptions(
        baseUrl: '$baseUrl$apiPrefix',
        connectTimeout: const Duration(seconds: 10),
        receiveTimeout: const Duration(seconds: 20),
        contentType: 'application/json',
      ),
    );
    if (adapter != null) d.httpClientAdapter = adapter;
    return d;
  }

  Future<void> _addToken(RequestOptions options, RequestInterceptorHandler handler) async {
    if (options.extra[noAuth] != true) {
      final session = await store.read();
      if (session != null) options.headers['Authorization'] = 'Bearer ${session.accessToken}';
    }
    handler.next(options);
  }

  Future<void> _refreshAndRetry(DioException err, ErrorInterceptorHandler handler) async {
    final options = err.requestOptions;
    if (err.response?.statusCode != 401 || options.extra[noAuth] == true || options.extra[_retried] == true) {
      return handler.next(err);
    }
    final session = await store.read();
    if (session == null) return handler.next(err);

    final Tokens tokens;
    try {
      final r = await _refreshDio.post<Map<String, dynamic>>(
        '/auth/refresh',
        data: {'refresh_token': session.refreshToken},
      );
      tokens = Tokens.fromJson(r.data!);
    } on DioException catch (e) {
      if (e.response?.statusCode == 401) {
        await store.clear();
        onSessionEnded?.call();
      }
      return handler.next(err);
    }

    await store.write(session.withTokens(tokens));
    options.extra[_retried] = true;
    if (options.data case final FormData form) options.data = form.clone(); // a form can be sent only once
    options.headers['Authorization'] = 'Bearer ${tokens.accessToken}';
    try {
      handler.resolve(await _refreshDio.fetch<dynamic>(options));
    } on DioException catch (e) {
      handler.next(e);
    }
  }
}
