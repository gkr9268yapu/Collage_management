import 'package:dio/dio.dart';

import '../core/api_client.dart';
import 'admin_models.dart';
import 'models.dart';
import 'new_student_models.dart';
import 'student_details.dart';

/// Every admin call to the server. The server checks that the caller really is
/// an admin (403 otherwise); hiding screens in the app is only for convenience.
class AdminRepository {
  AdminRepository(this._api);

  final ApiClient _api;
  Dio get _dio => _api.dio;

  Future<T> _call<T>(Future<T> Function() request) async {
    try {
      return await request();
    } on DioException catch (e) {
      throw ApiException.from(e);
    }
  }

  Future<List<Map<String, dynamic>>> _list(String path, [Map<String, dynamic>? query]) async {
    final r = await _dio.get<List<dynamic>>(path, queryParameters: query);
    return r.data!.cast<Map<String, dynamic>>();
  }

  Future<Map<String, dynamic>> _send(String method, String path, [Object? body, Map<String, dynamic>? query]) async {
    final r = await _dio.request<Object?>(
      path,
      data: body,
      queryParameters: query,
      options: Options(method: method),
    );
    final data = r.data;
    return data is Map ? data.cast<String, dynamic>() : const {}; // 204 = no body
  }

  FormData _file(PickedCsv csv) => FormData.fromMap({'file': MultipartFile.fromBytes(csv.bytes, filename: csv.name)});

  // ---------- programs, subjects, sections ----------
  Future<List<Program>> programs() =>
      _call(() async => (await _list('/admin/programs')).map(Program.fromJson).toList());
  Future<Program> saveProgram({int? id, required String code, required String name, String? totalCredits}) => _call(
    () async => Program.fromJson(
      await _send(id == null ? 'POST' : 'PUT', id == null ? '/admin/programs' : '/admin/programs/$id', {
        'code': code,
        'name': name,
        'total_credits': (totalCredits == null || totalCredits.isEmpty) ? null : totalCredits,
      }),
    ),
  );
  Future<void> deleteProgram(int id) => _call(() => _send('DELETE', '/admin/programs/$id'));

  Future<List<Subject>> subjects(int programId) =>
      _call(() async => (await _list('/admin/programs/$programId/subjects')).map(Subject.fromJson).toList());
  Future<Subject> saveSubject({
    int? id,
    required int programId,
    required String code,
    required String name,
    String? credits,
  }) => _call(() async {
    final body = {'code': code, 'name': name, 'credits': (credits == null || credits.isEmpty) ? null : credits};
    return Subject.fromJson(
      id == null
          ? await _send('POST', '/admin/subjects', {...body, 'program_id': programId})
          : await _send('PUT', '/admin/subjects/$id', body),
    );
  });
  Future<void> deleteSubject(int id) => _call(() => _send('DELETE', '/admin/subjects/$id'));

  Future<List<Section>> sections(int programId) =>
      _call(() async => (await _list('/admin/programs/$programId/sections')).map(Section.fromJson).toList());
  Future<Section> saveSection({int? id, required int programId, required String name, int? batchYear, int? seats}) =>
      _call(() async {
        final body = {'name': name, 'batch_year': batchYear, 'seats': seats};
        return Section.fromJson(
          id == null
              ? await _send('POST', '/admin/sections', {...body, 'program_id': programId})
              : await _send('PUT', '/admin/sections/$id', body),
        );
      });
  Future<void> deleteSection(int id) => _call(() => _send('DELETE', '/admin/sections/$id'));

  // ---------- academic sessions ----------
  Future<List<AcademicSession>> sessions() =>
      _call(() async => (await _list('/admin/academic-sessions')).map(AcademicSession.fromJson).toList());
  Future<AcademicSession> saveSession({
    int? id,
    required String name,
    required DateTime start,
    required DateTime end,
    required int weeks,
    List<int> weekdays = const [1, 2, 3, 4, 5],
    List<Holiday> holidays = const [],
  }) => _call(() async {
    final body = {
      'name': name,
      'start_date': ymd(start),
      'end_date': ymd(end),
      'weeks': weeks,
      'class_weekdays': weekdays,
      'holidays': [for (final h in holidays) h.toJson()],
    };
    return AcademicSession.fromJson(
      id == null
          ? await _send('POST', '/admin/academic-sessions', body)
          : await _send('PUT', '/admin/academic-sessions/$id', body),
    );
  });
  Future<AcademicSession> setSessionStatus(int id, SessionStatus status) => _call(
    () async =>
        AcademicSession.fromJson(await _send('PATCH', '/admin/academic-sessions/$id/status', {'status': status.name})),
  );
  Future<void> deleteSession(int id) => _call(() => _send('DELETE', '/admin/academic-sessions/$id'));

  /// preview: the server checks the file and counts what would change, but saves nothing.
  Future<TimetableResult> importTimetable(PickedCsv csv, {bool preview = false}) => _call(
    () async => TimetableResult.fromJson(
      await _send('POST', '/admin/timetable/import', _file(csv), preview ? {'preview': true} : null),
    ),
  );

  // ---------- classes ----------
  Future<List<Offering>> offerings({int? sessionId, int? programId}) => _call(
    () async => (await _list('/admin/offerings', {
      'academic_session_id': ?sessionId,
      'program_id': ?programId,
    })).map(Offering.fromJson).toList(),
  );
  Future<Offering> offering(int id) => _call(() async => Offering.fromJson(await _send('GET', '/offerings/$id')));
  Future<Offering> createOffering({required int subjectId, required int sectionId, required int sessionId}) => _call(
    () async => Offering.fromJson(
      await _send('POST', '/admin/offerings', {
        'subject_id': subjectId,
        'section_id': sectionId,
        'academic_session_id': sessionId,
      }),
    ),
  );

  /// "100% attendance = [marks] marks" for this class; null = back to the college setting.
  Future<Offering> setAttendanceMax(Offering o, double? marks) => _call(
    () async => Offering.fromJson(
      await _send('PUT', '/admin/offerings/${o.id}', {
        'subject_id': o.subject.id,
        'section_id': o.section.id,
        'academic_session_id': o.session.id,
        'attendance_max_marks': marks,
      }),
    ),
  );
  Future<void> deleteOffering(int id) => _call(() => _send('DELETE', '/admin/offerings/$id'));

  Future<void> assignTeacher(int offeringId, int teacherId) =>
      _call(() => _send('POST', '/admin/offerings/$offeringId/teachers', {'teacher_id': teacherId}));
  Future<void> removeTeacher(int offeringId, int teacherId) =>
      _call(() => _send('DELETE', '/admin/offerings/$offeringId/teachers/$teacherId'));

  Future<List<EnrolledStudent>> enrollments(int offeringId) => _call(
    () async => (await _list('/admin/offerings/$offeringId/enrollments')).map(EnrolledStudent.fromJson).toList(),
  );

  /// Returns how many were newly enrolled.
  Future<int> enrollWholeSection(int offeringId) => _call(
    () async => (await _send('POST', '/admin/offerings/$offeringId/enrollments/whole-section'))['enrolled'] as int,
  );
  Future<int> enrollStudents(int offeringId, List<int> studentIds) => _call(
    () async =>
        (await _send('POST', '/admin/offerings/$offeringId/enrollments', {'student_ids': studentIds}))['enrolled']
            as int,
  );
  Future<void> removeEnrollment(int offeringId, int studentId) =>
      _call(() => _send('DELETE', '/admin/offerings/$offeringId/enrollments/$studentId'));

  // ---------- students and teachers ----------
  static String _path(Role role) => role == Role.student ? '/admin/students' : '/admin/teachers';

  static const pageSize = 50;

  Future<List<Person>> people(
    Role role, {
    String? search,
    int? programId,
    int? sectionId,
    bool includeInactive = false, // teachers
    String show = 'studying', // students: also dropped_out, passed_out, login_off, all
    int offset = 0,
  }) => _call(
    () async => (await _list(_path(role), {
      if (search != null && search.isNotEmpty) 'search': search,
      'program_id': ?programId,
      'section_id': ?sectionId,
      if (role == Role.student) 'show': show else 'include_inactive': includeInactive,
      'limit': pageSize,
      'offset': offset,
    })).map((j) => Person.fromJson(j, role)).toList(),
  );

  Future<Person> person(Role role, int id) =>
      _call(() async => Person.fromJson(await _send('GET', '${_path(role)}/$id'), role));

  /// All details of a student without values, for the form of a new one.
  Future<List<DetailGroup>> emptyStudentDetails() =>
      _call(() async => [for (final j in await _list('/admin/student-details')) DetailGroup.fromJson(j)]);

  /// Creates the account; the result holds the one-time temporary password.
  Future<NewAccount> createPerson(Role role, Map<String, Object?> fields) => _call(() async {
    final body = await _send('POST', _path(role), fields);
    final p = body[role == Role.student ? 'student' : 'teacher'] as Map<String, dynamic>;
    return NewAccount(
      id: p['id'] as int,
      loginId: p['login_id'] as String,
      fullName: p['full_name'] as String,
      temporaryPassword: body['temporary_password'] as String,
      validUntil: validUntilFromJson(body),
    );
  });

  Future<Person> updatePerson(Role role, int id, Map<String, Object?> fields) =>
      _call(() async => Person.fromJson(await _send('PUT', '${_path(role)}/$id', fields), role));

  /// Marks a student as dropped out or passed out. The answer: the classes they leave.
  Future<List<String>> markStudent(int id, String status, String day, String reason, {bool preview = false}) =>
      _call(() async {
        final r = await _api.dio.post<List<dynamic>>(
          '/admin/students/status',
          queryParameters: {'preview': preview},
          data: {
            'student_ids': [id],
            'status': status,
            'on_date': day,
            'reason': reason.isEmpty ? null : reason,
          },
        );
        return [for (final s in r.data!) ...((s as Map<String, dynamic>)['classes'] as List).cast<String>()];
      });

  /// [sectionId]: only after a study break or passing out. Who dropped out goes to the page New students.
  Future<void> bringBack(int id, int? sectionId, String reason) =>
      _call(() => _send('POST', '/admin/students/$id/bring-back', {'section_id': ?sectionId, 'reason': reason}));

  // ---------- new students: accepted, or back after dropping out (Stage 14) ----------
  Future<NewStudentsPage> newStudents() =>
      _call(() async => NewStudentsPage.fromJson(await _send('GET', '/new-students')));

  /// [fullOk]: the admin saw that the section is full (the server answers 409 then) and wants it anyway.
  Future<({String section, int count, bool inClass})> chooseSection(
    List<NewStudent> students,
    int sectionId, {
    bool fullOk = false,
  }) => _call(() async {
    final body = await _send('POST', '/new-students/section', {
      'applicant_ids': [for (final s in students) ?s.applicantId],
      'student_ids': [
        for (final s in students)
          if (s.applicantId == null) ?s.studentId,
      ],
      'section_id': sectionId,
      'full_ok': fullOk,
    });
    return (
      section: body['section'] as String,
      count: (body['students'] as List).length,
      inClass: (body['classes'] as List).isNotEmpty,
    );
  });

  /// The wrong section: the student waits for a section again.
  Future<void> putBack(int studentId) => _call(() => _send('POST', '/new-students/$studentId/put-back'));

  /// A student who dropped out does not come back after all.
  Future<void> notBack(int studentId) => _call(() => _send('DELETE', '/new-students/$studentId'));

  /// "deleted", or "deactivated" when the person already has records.
  Future<String> deletePerson(Role role, int id) =>
      _call(() async => (await _send('DELETE', '${_path(role)}/$id'))['result'] as String);

  Future<TemporaryPassword> resetPassword(int userId) => _call(() async {
    final body = await _send('POST', '/admin/users/$userId/reset-password');
    return (password: body['temporary_password'] as String, validUntil: validUntilFromJson(body));
  });

  Future<void> clearEmailStep(int userId) => _call(() => _api.dio.post<void>('/admin/users/$userId/clear-email-step'));

  Future<void> setActive(int userId, bool active) =>
      _call(() => _send('PATCH', '/admin/users/$userId/active', {'is_active': active}));

  /// Checks an import file: who would be added (nothing is saved, no passwords are made).
  Future<ImportCheck> checkPeople(Role role, PickedCsv csv) => _call(
    () async => ImportCheck.fromJson(await _send('POST', '${_path(role)}/import', _file(csv), {'preview': true})),
  );

  Future<List<NewAccount>> importPeople(Role role, PickedCsv csv) => _call(() async {
    final body = await _send('POST', '${_path(role)}/import', _file(csv));
    return [for (final a in body['created'] as List) NewAccount.fromJson(a as Map<String, dynamic>)];
  });
}
