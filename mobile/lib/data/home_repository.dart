import 'package:dio/dio.dart';

import '../core/api_client.dart';
import 'home_models.dart';

/// The home screen's own data (the server works out what each role sees).
class HomeRepository {
  HomeRepository(this._api);

  final ApiClient _api;

  Future<HomeCard> card() async {
    try {
      return HomeCard.fromJson((await _api.dio.get<Map<String, dynamic>>('/me/home')).data!);
    } on DioException catch (e) {
      throw ApiException.from(e);
    }
  }
}
