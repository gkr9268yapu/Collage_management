import 'dart:typed_data';

import 'package:dio/dio.dart';

import '../core/api_client.dart';
import 'assignment_repository.dart' show PickedFile;
import 'models.dart';
import 'student_details.dart';

/// My own phone, email and photo (Stage 10d), and other people's photos.
class ProfileRepository {
  ProfileRepository(this._api);

  final ApiClient _api;
  Dio get _dio => _api.dio;

  Future<T> _call<T>(Future<T> Function() request) async {
    try {
      return await request();
    } on DioException catch (e) {
      throw ApiException.from(e);
    }
  }

  /// Only the given fields change; null clears one.
  Future<AppUser> changeContact(Map<String, String?> changes) =>
      _call(() async => AppUser.fromJson((await _dio.put<Map<String, dynamic>>('/me/contact', data: changes)).data!));

  /// Student: all that the college knows about me (only to read; the phone does not keep it).
  Future<List<DetailGroup>> myDetails() =>
      _call(() async => detailGroups((await _dio.get<List<dynamic>>('/me/details')).data));

  Future<AppUser> setPhoto(PickedFile photo) => _call(() async {
    final form = FormData.fromMap({'file': MultipartFile.fromBytes(photo.bytes, filename: photo.name)});
    return AppUser.fromJson((await _dio.put<Map<String, dynamic>>('/me/photo', data: form)).data!);
  });

  Future<AppUser> removePhoto() =>
      _call(() async => AppUser.fromJson((await _dio.delete<Map<String, dynamic>>('/me/photo')).data!));

  /// Admin: remove someone's photo.
  Future<void> removePhotoOf(int userId) => _call(() => _dio.delete<void>('/admin/users/$userId/photo'));

  /// The 512 x 512 JPG (the server checks who may see it).
  Future<Uint8List> photo(int userId, int photoId) => _call(() async {
    final r = await _dio.get<List<int>>(
      '/users/$userId/photo',
      queryParameters: {'v': photoId},
      options: Options(responseType: ResponseType.bytes),
    );
    return Uint8List.fromList(r.data!);
  });
}
