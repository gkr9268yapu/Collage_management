/// Shared test helpers: a fake server, sample users and an app launcher.
library;

import 'dart:convert';
import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_riverpod/misc.dart' show Override;
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/app.dart';
import 'package:mit_college/core/device_lock.dart';
import 'package:mit_college/core/session_store.dart';
import 'package:mit_college/core/theme.dart';
import 'package:mit_college/data/models.dart';
import 'package:mit_college/features/auth/auth_controller.dart';
import 'package:shared_preferences/shared_preferences.dart';

typedef Reply = (int status, Object? body);
typedef Handler = Reply Function(RequestOptions request);

/// Pretends to be the backend. Tests say what each URL answers.
class FakeServer implements HttpClientAdapter {
  final Map<String, Handler> _routes = {};
  final List<RequestOptions> requests = [];

  /// true = behave like no internet / server switched off.
  bool offline = false;

  void on(String method, String path, Handler handler) => _routes['$method $path'] = handler;

  /// Requests made to [path] (e.g. '/me').
  List<RequestOptions> calls(String method, String path) =>
      requests.where((r) => r.method == method && _path(r) == path).toList();

  static String _path(RequestOptions r) => r.uri.path.replaceFirst('/api/v1', '');

  @override
  Future<ResponseBody> fetch(
    RequestOptions options,
    Stream<Uint8List>? requestStream,
    Future<void>? cancelFuture,
  ) async {
    requests.add(options);
    if (offline) {
      throw DioException.connectionError(requestOptions: options, reason: 'offline (fake)');
    }
    final handler = _routes['${options.method} ${_path(options)}'];
    final (status, body) = handler == null ? (404, {'detail': 'Not Found'}) : handler(options);
    if (body is Uint8List) {
      // a picture such as a profile photo
      return ResponseBody.fromBytes(
        body,
        status,
        headers: {
          Headers.contentTypeHeader: ['image/jpeg'],
        },
      );
    }
    if (body is String) {
      // a file such as a CSV export
      return ResponseBody.fromString(
        body,
        status,
        headers: {
          Headers.contentTypeHeader: ['text/csv; charset=utf-8'],
          'content-disposition': ['attachment; filename="attendance_test.csv"'],
        },
      );
    }
    return ResponseBody.fromString(
      jsonEncode(body),
      status,
      headers: {
        Headers.contentTypeHeader: [Headers.jsonContentType],
      },
    );
  }

  @override
  void close({bool force = false}) {}
}

Map<String, dynamic> bodyOf(RequestOptions r) => (r.data as Map).cast<String, dynamic>();

/// The phone's own lock. Says yes, unless a test wants something else.
class FakeLock implements DeviceLock {
  FakeLock([this.answer = LockAnswer.yes]);
  LockAnswer answer;
  int asked = 0;

  @override
  Future<LockAnswer> ask() async {
    asked++;
    return answer;
  }
}

// ---------- sample data ----------
Map<String, dynamic> userJson(Role role, {bool mustChange = false, String? name}) => {
  'id': {Role.admin: 1, Role.teacher: 2, Role.student: 3, Role.staff: 4}[role],
  'role': role.name,
  'login_id': {Role.admin: 'admin', Role.teacher: 'T001', Role.student: '115472', Role.staff: 'E-1001'}[role],
  'full_name':
      name ??
      {
        Role.admin: 'Gobinda Admin',
        Role.teacher: 'Sita Sharma',
        Role.student: 'Asha Rai',
        Role.staff: 'Hari Founder',
      }[role],
  'email': role == Role.student ? 'asha@example.com' : null,
  'phone': null,
  'must_change_password': mustChange,
  'student': role != Role.student
      ? null
      : {
          'student_no': '115472',
          'program': {'id': 1, 'code': 'BIT', 'name': 'Bachelor of IT'},
          'section': {'id': 1, 'name': 'N', 'batch_year': null},
          'batch_year': 2026,
          'date_of_birth': null,
          'guardian_name': null,
          'guardian_phone': null,
          'address': null,
        },
  'teacher': role != Role.teacher
      ? null
      : {
          'employee_no': 'T001',
          'program': {'id': 1, 'code': 'BIT', 'name': 'Bachelor of IT'},
          'designation': 'Lecturer',
        },
};

final farFuture = DateTime.utc(2099);

Map<String, dynamic> tokensJson({String access = 'access-1', String refresh = 'refresh-1', bool mustChange = false}) =>
    {
      'access_token': access,
      'refresh_token': refresh,
      'token_type': 'bearer',
      'expires_in': 3600,
      'session_expires_at': '2099-01-01T00:00:00', // the server sends UTC without "Z"
      'must_change_password': mustChange,
    };

Map<String, dynamic> loginJson(Role role, {bool mustChange = false}) => {
  ...tokensJson(mustChange: mustChange),
  'user': userJson(role, mustChange: mustChange),
  'device_key': 'phone-key-1',
};

Session sessionFor(Role role, {DateTime? expiresAt, bool mustChange = false, String access = 'access-0'}) => Session(
  accessToken: access,
  refreshToken: 'refresh-0',
  expiresAt: expiresAt ?? farFuture,
  user: AppUser.fromJson(userJson(role, mustChange: mustChange)),
);

/// Lets pending async work (microtasks, fake HTTP) finish outside widget tests.
Future<void> settle() async {
  for (var i = 0; i < 30; i++) {
    await Future<void>.delayed(Duration.zero);
  }
}

// ---------- start the whole app in a widget test ----------
class TestApp {
  TestApp(this.store, this.server, this.prefs);

  final MemorySessionStore store;
  final FakeServer server;
  final SharedPreferences prefs;
}

Future<TestApp> pumpApp(
  WidgetTester tester, {
  FakeServer? server,
  Session? saved,
  DateTime? now,
  DeviceLock? lock,
  Map<String, Object> prefs = const {},
  List<Override> overrides = const [],
}) async {
  // a phone-sized screen (411 x 891 dp)
  tester.view.physicalSize = const Size(1080, 2340);
  tester.view.devicePixelRatio = 2.625;
  addTearDown(tester.view.reset);

  SharedPreferences.setMockInitialValues(prefs);
  final sharedPrefs = await SharedPreferences.getInstance();
  final store = MemorySessionStore(saved);
  final fake = server ?? FakeServer();
  await tester.pumpWidget(
    ProviderScope(
      overrides: [
        sharedPreferencesProvider.overrideWithValue(sharedPrefs),
        sessionStoreProvider.overrideWithValue(store),
        httpAdapterProvider.overrideWithValue(fake),
        deviceLockProvider.overrideWithValue(lock ?? FakeLock()),
        if (now != null) clockProvider.overrideWithValue(() => now),
        ...overrides,
      ],
      child: const MitApp(),
    ),
  );
  await tester.pumpAndSettle();
  return TestApp(store, fake, sharedPrefs);
}

/// Keys of the home tiles, in the order they appear.
List<String> tileKeys(WidgetTester tester) => tester
    .widgetList<Card>(find.byType(Card))
    .map((c) => (c.key! as ValueKey<String>).value.replaceFirst('tile_', ''))
    .toList();

int gridColumns(WidgetTester tester) {
  final grid = tester.widget<GridView>(find.byKey(const Key('tile_grid')));
  return (grid.gridDelegate as SliverGridDelegateWithFixedCrossAxisCount).crossAxisCount;
}

/// Some of the details of a student as the server sends them, in their groups (Stage 12a).
List<Map<String, dynamic>> detailsJson({bool empty = false}) {
  Map<String, dynamic> field(String key, String label, {String? value, String kind = 'text', List<String>? options}) =>
      {
        'key': key,
        'label': label,
        'column': label,
        'kind': kind,
        'max': 80,
        'options': options ?? <String>[],
        'value': empty ? null : value,
      };
  return [
    {
      'key': 'identity',
      'title': 'Identity',
      'fields': [
        field('date_of_birth', 'Date of birth', value: '2005-05-01', kind: 'date'),
        field('gender', 'Gender', kind: 'choice', options: ['Female', 'Male', 'Other']),
        field('national_id', 'National ID number', value: '12-34'),
      ],
    },
    {
      'key': 'contact',
      'title': 'Contact',
      'fields': [
        field('phone', 'Phone', value: '9811111111', kind: 'phone'),
        field('second_email', 'Second email', kind: 'email'),
      ],
    },
    {
      'key': 'contact1',
      'title': 'Emergency contact 1',
      'fields': [field('guardian_name', 'Name', value: 'Ram Rai'), field('contact1_city', 'City')],
    },
  ];
}
