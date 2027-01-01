import 'package:dio/dio.dart';

import '../core/api_client.dart';
import 'assignment_repository.dart' show PickedFile;
import 'resource_models.dart';

/// Every Resources call to the server. The server decides who may see, add or remove.
class ResourceRepository {
  ResourceRepository(this._api);

  final ApiClient _api;
  Dio get _dio => _api.dio;

  Future<T> _call<T>(Future<T> Function() request) async {
    try {
      return await request();
    } on DioException catch (e) {
      throw ApiException.from(e);
    }
  }

  Future<ClassResources> forClass(int offeringId) => _call(() async {
    final r = await _dio.get<Map<String, dynamic>>('/offerings/$offeringId/resources');
    return ClassResources.fromJson(r.data!);
  });

  /// A document ([file]) or a link ([url]). [alsoIn]: my other sections of this subject.
  Future<void> add(
    int offeringId, {
    required String title,
    String description = '',
    String? url,
    PickedFile? file,
    Iterable<int> alsoIn = const [],
  }) => _call(
    () => _dio.post<void>(
      '/offerings/$offeringId/resources',
      data: FormData.fromMap({
        'title': title,
        'description': description,
        'url': ?url,
        if (file != null) 'file': MultipartFile.fromBytes(file.bytes, filename: file.name),
        'also_in': alsoIn.join(','),
      }),
      options: Options(receiveTimeout: bigFileTimeout),
    ),
  );

  Future<void> change(int id, {required String title, String description = '', String? url}) =>
      _call(() => _dio.put<void>('/resources/$id', data: {'title': title, 'description': description, 'url': url}));

  Future<void> remove(int id) => _call(() => _dio.delete<void>('/resources/$id'));

  /// I opened a link. A document counts by itself when its file is loaded.
  Future<void> opened(int id) => _call(() => _dio.post<void>('/resources/$id/opened'));

  Future<OpenedList> whoOpened(int id) =>
      _call(() async => OpenedList.fromJson((await _dio.get<Map<String, dynamic>>('/resources/$id/opened')).data!));

  /// A notification to everybody who has not opened it; once a day.
  Future<void> remind(int id) => _call(() => _dio.post<void>('/resources/$id/remind'));

  /// [emoji] null takes mine away.
  Future<void> react(int id, String? emoji) =>
      _call(() => _dio.put<void>('/resources/$id/reaction', data: {'emoji': emoji}));

  Future<Questions> questions(int id) =>
      _call(() async => Questions.fromJson((await _dio.get<Map<String, dynamic>>('/resources/$id/questions')).data!));

  Future<void> ask(int id, String body) =>
      _call(() => _dio.post<void>('/resources/$id/questions', data: {'body': body}));
  Future<void> answer(int question, String body) =>
      _call(() => _dio.post<void>('/questions/$question/answers', data: {'body': body}));
  Future<void> changePost(int post, String body) =>
      _call(() => _dio.put<void>('/questions/$post', data: {'body': body}));
  Future<void> removePost(int post) => _call(() => _dio.delete<void>('/questions/$post'));
  Future<void> markRight(int answer, bool right) =>
      _call(() => _dio.put<void>('/questions/$answer/right', data: {'right': right}));
}
