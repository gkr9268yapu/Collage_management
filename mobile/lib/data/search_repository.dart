import 'package:dio/dio.dart';

import '../core/api_client.dart';
import 'search_models.dart';

/// GET /search and GET /me/teachers: the server decides what each role may find.
class SearchRepository {
  SearchRepository(this._api);

  final ApiClient _api;

  Future<T> _call<T>(Future<T> Function() request) async {
    try {
      return await request();
    } on DioException catch (e) {
      throw ApiException.from(e);
    }
  }

  Future<List<SearchHit>> search(String query) => _call(() async {
    final r = await _api.dio.get<Map<String, dynamic>>('/search', queryParameters: {'q': query});
    return [for (final h in r.data!['hits'] as List) SearchHit.fromJson(h as Map<String, dynamic>)];
  });

  Future<List<MyTeacher>> myTeachers() => _call(() async {
    final r = await _api.dio.get<List<dynamic>>('/me/teachers');
    return [for (final t in r.data!) MyTeacher.fromJson(t as Map<String, dynamic>)];
  });
}
