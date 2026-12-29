import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';

import '../core/api_client.dart';
import 'assignment_models.dart';

/// A file chosen on the phone, ready to upload.
class PickedFile {
  const PickedFile(this.name, this.bytes);
  final String name;
  final List<int> bytes;
}

/// Every assignment / DQ call to the server. The server decides who may see or change what.
class AssignmentRepository {
  AssignmentRepository(this._api);

  final ApiClient _api;
  Dio get _dio => _api.dio;

  Future<T> _call<T>(Future<T> Function() request) async {
    try {
      return await request();
    } on DioException catch (e) {
      throw ApiException.from(e);
    }
  }

  Future<Map<String, dynamic>> _send(String method, String path, [Object? data]) async {
    final r = await _dio.request<Map<String, dynamic>>(
      path,
      data: data,
      options: Options(method: method),
    );
    return r.data ?? const {};
  }

  Future<List<Map<String, dynamic>>> _list(String path) async =>
      (await _dio.get<List<dynamic>>(path)).data!.cast<Map<String, dynamic>>();

  Future<AssignmentRules> rules() =>
      _call(() async => AssignmentRules.fromJson((await _dio.get<Map<String, dynamic>>('/assignment-rules')).data!));

  // ---------- assignments ----------
  Future<List<Assignment>> forClass(int offeringId) =>
      _call(() async => (await _list('/offerings/$offeringId/assignments')).map(Assignment.fromJson).toList());

  Future<Assignment> get(int id) => _call(() async => Assignment.fromJson(await _send('GET', '/assignments/$id')));

  Future<Assignment> create(int offeringId, AssignmentDraft draft) =>
      _call(() async => Assignment.fromJson(await _send('POST', '/offerings/$offeringId/assignments', draft.toJson())));

  Future<Assignment> update(int id, AssignmentDraft draft) =>
      _call(() async => Assignment.fromJson(await _send('PUT', '/assignments/$id', draft.toJson())));

  Future<Assignment> publish(int id, bool publish) =>
      _call(() async => Assignment.fromJson(await _send('POST', '/assignments/$id/publish', {'publish': publish})));

  Future<void> delete(int id) => _call(() => _send('DELETE', '/assignments/$id'));

  // ---------- marking ----------
  Future<List<RosterRow>> submissions(int assignmentId) =>
      _call(() async => (await _list('/assignments/$assignmentId/submissions')).map(RosterRow.fromJson).toList());

  Future<Submission> submission(int id) =>
      _call(() async => Submission.fromJson(await _send('GET', '/submissions/$id')));

  Future<Submission> grade(
    int submissionId, {
    required double marks,
    String? feedback,
    bool waive = false,
    String? waiveReason,
  }) => _call(
    () async => Submission.fromJson(
      await _send('PUT', '/submissions/$submissionId/grade', {
        'marks': marks,
        'feedback': feedback,
        'waive_penalty': waive,
        'waive_reason': waive ? waiveReason : null,
      }),
    ),
  );

  /// The student may hand in again, also after the closing date. A mark is taken away.
  Future<Submission> giveBack(int submissionId, String? note) => _call(
    () async => Submission.fromJson(await _send('POST', '/submissions/$submissionId/give-back', {'note': note})),
  );

  /// Mark a student from the class list; with no answer in the app it is a mark for work
  /// sent outside the app (no late cut).
  Future<Submission> gradeStudent(int assignmentId, int studentId, {required double marks, String? feedback}) => _call(
    () async => Submission.fromJson(
      await _send('PUT', '/assignments/$assignmentId/students/$studentId/grade', {
        'marks': marks,
        'feedback': feedback,
      }),
    ),
  );

  Future<void> clearOutsideMark(int assignmentId, int studentId) =>
      _call(() => _send('DELETE', '/assignments/$assignmentId/students/$studentId/grade'));

  // ---------- students ----------
  Future<Submission?> mine(int assignmentId) => _call(() async {
    final r = await _dio.get<Object?>('/assignments/$assignmentId/submission/mine');
    return r.data == null ? null : Submission.fromJson(r.data! as Map<String, dynamic>);
  });

  /// Hand in (or change) my answer: text, files to keep, new files.
  Future<Submission> handIn(
    int assignmentId, {
    String? text,
    List<Map<String, dynamic>>? format,
    List<int> keepFileIds = const [],
    List<PickedFile> files = const [],
  }) => _call(() async {
    final form = FormData.fromMap({
      'answer_text': text ?? '',
      if (format != null) 'answer_format': jsonEncode(format),
      'keep_file_ids': keepFileIds.join(','),
      'files': [for (final f in files) MultipartFile.fromBytes(f.bytes, filename: f.name)],
    });
    return Submission.fromJson(await _send('POST', '/assignments/$assignmentId/submission', form));
  });

  /// An earlier version takes the place of my present answer (which becomes an earlier version).
  Future<Submission> putVersionBack(int assignmentId, int versionId) => _call(
    () async =>
        Submission.fromJson(await _send('POST', '/assignments/$assignmentId/submission/versions/$versionId/restore')),
  );

  /// "Open Word file": the server reads a .docx and gives back its formatted text. Nothing is saved.
  Future<List<Map<String, dynamic>>> wordText(int assignmentId, PickedFile file) => _call(() async {
    final r = await _dio.post<List<Object?>>(
      '/assignments/$assignmentId/word-text',
      data: FormData.fromMap({'file': MultipartFile.fromBytes(file.bytes, filename: file.name)}),
    );
    return r.data!.cast<Map<String, dynamic>>();
  });

  // ---------- DQ forum ----------
  Future<List<Submission>> discussion(int assignmentId) =>
      _call(() async => (await _list('/assignments/$assignmentId/discussion')).map(Submission.fromJson).toList());

  Future<Reply> reply(int submissionId, String body) =>
      _call(() async => Reply.fromJson(await _send('POST', '/submissions/$submissionId/replies', {'body': body})));

  Future<void> deleteReply(int replyId) => _call(() => _send('DELETE', '/replies/$replyId'));

  Future<void> restoreReply(int replyId) => _call(() => _send('POST', '/replies/$replyId/restore'));

  // ---------- files ----------
  /// The picture of the first page of a PDF, and how many pages it has. Null when it has no picture.
  Future<({Uint8List picture, int pages})?> preview(int fileId) async {
    try {
      return await _call(() async {
        final r = await _dio.get<List<int>>(
          '/files/$fileId/preview',
          options: Options(responseType: ResponseType.bytes),
        );
        return (picture: Uint8List.fromList(r.data!), pages: int.tryParse(r.headers.value('x-pages') ?? '') ?? 0);
      });
    } on ApiException catch (e) {
      if (e.statusCode == 404) return null;
      rethrow;
    }
  }

  Future<List<int>> download(int fileId) => _call(() async {
    final r = await _dio.get<List<int>>(
      '/files/$fileId',
      options: Options(responseType: ResponseType.bytes, receiveTimeout: bigFileTimeout),
    );
    return r.data!;
  });
}
