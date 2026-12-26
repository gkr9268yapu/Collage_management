import 'package:dio/dio.dart';

import '../core/api_client.dart';
import 'announcement_models.dart';
import 'assignment_models.dart' show Author;
import 'assignment_repository.dart' show PickedFile;

/// Every announcement call to the server. The server decides who may read, post, vote or remove.
class AnnouncementRepository {
  AnnouncementRepository(this._api);

  final ApiClient _api;
  Dio get _dio => _api.dio;

  Future<T> _call<T>(Future<T> Function() request) async {
    try {
      return await request();
    } on DioException catch (e) {
      throw ApiException.from(e);
    }
  }

  /// [sessionId] null = the current session.
  Future<List<Chat>> chats({int? sessionId}) => _call(() async {
    final r = await _dio.get<List<dynamic>>(
      '/announcements',
      queryParameters: {'academic_session': sessionId?.toString() ?? 'current'},
    );
    return [for (final c in r.data!) Chat.fromJson(c as Map<String, dynamic>)];
  });

  /// [limit]: only the newest few (the quick check for new messages); null = a full page.
  Future<MessagesPage> messages(int offeringId, {int? before, int? limit}) => _call(() async {
    final r = await _dio.get<Map<String, dynamic>>(
      '/offerings/$offeringId/messages',
      queryParameters: {'before': ?before, 'limit': ?limit},
    );
    return MessagesPage.fromJson(r.data!);
  });

  Future<ChatMessage> send(int offeringId, {String? text, PickedFile? file}) => _call(() async {
    final form = FormData.fromMap({
      if (text != null && text.isNotEmpty) 'body': text,
      if (file != null) 'file': MultipartFile.fromBytes(file.bytes, filename: file.name),
    });
    final r = await _dio.post<Map<String, dynamic>>('/offerings/$offeringId/messages', data: form);
    return ChatMessage.fromJson(r.data!);
  });

  Future<ChatMessage> createPoll(
    int offeringId, {
    required String question,
    required List<String> options,
    bool allowMultiple = false,
    DateTime? closesAt,
  }) => _call(() async {
    final r = await _dio.post<Map<String, dynamic>>(
      '/offerings/$offeringId/polls',
      data: {
        'question': question,
        'options': options,
        'allow_multiple': allowMultiple,
        if (closesAt != null) 'closes_at': closesAt.toUtc().toIso8601String(),
      },
    );
    return ChatMessage.fromJson(r.data!);
  });

  Future<ChatMessage> vote(int pollId, List<int> optionIds) => _call(() async {
    final r = await _dio.post<Map<String, dynamic>>('/polls/$pollId/vote', data: {'option_ids': optionIds});
    return ChatMessage.fromJson(r.data!);
  });

  Future<List<Voters>> voters(int pollId) => _call(() async {
    final r = await _dio.get<List<dynamic>>('/polls/$pollId/votes');
    return [
      for (final o in r.data!)
        Voters((o as Map)['text'] as String, [
          for (final s in o['students'] as List) Author.fromJson(s as Map<String, dynamic>),
        ]),
    ];
  });

  /// For everyone (the class sees "Message removed"), or only for me.
  Future<void> remove(int messageId, {bool forMe = false}) =>
      _call(() => _dio.delete<void>('/messages/$messageId', queryParameters: {if (forMe) 'for_me': true}));

  Future<void> markRead(int offeringId, int lastMessageId) =>
      _call(() => _dio.post<void>('/offerings/$offeringId/messages/read', data: {'last_message_id': lastMessageId}));
}
