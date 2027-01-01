/// Notices (Stage 19): the chat on top of Announcement, writing one, who opened it, and "Coming up" on Home.
library;

import 'package:dio/dio.dart';
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/core/push.dart';
import 'package:mit_college/core/router.dart';
import 'package:mit_college/data/assignment_repository.dart' show PickedFile;
import 'package:mit_college/data/models.dart';
import 'package:mit_college/data/notice_models.dart';
import 'package:mit_college/features/assignments/assignment_providers.dart';
import 'package:mit_college/features/auth/auth_controller.dart';
import 'package:mit_college/features/profile/profile_screen.dart' show openLinkProvider;

import 'announcements_test.dart' show chatJson;
import 'assignments_test.dart' show FakeAttachments, person;
import 'attendance_test.dart' show byKey;
import 'office_test.dart' show founder, saved, serverFor, tap;
import 'push_test.dart' show FakePush;
import 'support.dart';

/// Opens a page on top of Home; also for people without the square tiles.
Future<void> go(WidgetTester tester, String path) async {
  ProviderScope.containerOf(tester.element(byKey('home_list'))).read(routerProvider).push(path);
  await tester.pumpAndSettle();
}

final admin = person(1, 'admin', 'Gobinda Admin', 'admin');
final sita = person(2, 'T001', 'Sita Sharma', 'teacher');
final asha = person(3, '115472', 'Asha Rai', 'student');
final bina = person(5, '115473', 'Bina Thapa', 'student');

Map<String, dynamic> notice(
  int id, {
  String body = 'The library is closed on Friday',
  Map<String, dynamic>? writer,
  bool isNew = false,
  bool mine = false,
  String? day,
  String sentTo = 'Everybody',
  bool changed = false,
}) => {
  'id': id,
  'body': body,
  'file': null,
  'event_date': day,
  'sent_to': sentTo,
  'writer': writer ?? admin,
  'as_admin': writer == null,
  'created_at': '2027-01-02T04:00:00',
  'changed_at': changed ? '2027-01-02T05:00:00' : null,
  'is_new': isNew,
  'can_change': mine,
  'people': mine ? 84 : null,
  'opened': mine ? 61 : null,
};

Map<String, dynamic> chat({int unread = 0, String? write, String? last}) => {
  'unread': unread,
  'last_text': last,
  'last_at': last == null ? null : '2027-01-02T04:00:00',
  'can_write': write,
};

Map<String, dynamic> choice(int id, String name, [int? program]) => {'id': id, 'name': name, 'program_id': program};

FakeServer server(Session s, List<Map<String, dynamic>> notices, {bool more = false, String? write, int unread = 0}) =>
    serverFor(s)
      ..on('GET', '/academic-sessions', (_) => (200, <Object>[]))
      ..on('GET', '/announcements', (_) => (200, [chatJson(21, section: 'N')]))
      ..on('GET', '/me/home', (_) => (200, <String, dynamic>{}))
      ..on('GET', '/me/notifications/unread', (_) => (200, {'unread': 0}))
      ..on(
        'GET',
        '/notices/chat',
        (_) => (200, chat(unread: unread, write: write, last: notices.firstOrNull?['body'] as String?)),
      )
      ..on('GET', '/notices', (_) => (200, {'notices': notices, 'has_more': more, 'can_write': write}))
      ..on('POST', '/notices/opened', (_) => (204, null));

Future<void> show(WidgetTester tester, Session s, FakeServer server, {FakeAttachments? files, FakePush? push}) =>
    pumpApp(
      tester,
      saved: s,
      server: server,
      now: DateTime(2027, 1, 2, 1).toUtc(), // in the night it is still yesterday in UTC
      overrides: [
        attachmentAccessProvider.overrideWithValue(files ?? FakeAttachments()),
        if (push != null) pushPlatformProvider.overrideWithValue(push),
      ],
    );

void main() {
  final student = saved(Role.student), teacher = saved(Role.teacher), office = saved(Role.admin);
  final reception = saved(Role.staff, levels: ['reception']);

  test('who may open which page', () {
    String? to(Session s, String page) => redirectFor(LoggedIn(s), page);
    for (final s in [student, teacher, office, founder, reception]) {
      expect(to(s, '/notices'), isNull);
    }
    expect(to(teacher, '/notices/new'), isNull);
    expect(to(office, '/notices/new'), isNull);
    expect(to(saved(Role.staff, levels: ['admin']), '/notices/new'), isNull);
    for (final s in [student, founder, reception]) {
      expect(to(s, '/notices/new'), '/');
    }
    expect(to(student, '/opened/notice/1'), '/');
    expect(to(founder, '/opened/notice/1'), isNull);
  });

  test('a notification opens the notices, and the words of the count', () {
    for (final type in ['notice', 'class_notice']) {
      expect(routeForPush({'type': type, 'notice_id': '4'}, Role.student), '/notices');
    }
    expect(pageForBell('/notices'), isNull); // the page tells the server by itself what was opened
    String words(int s, int t, int o) => NoticeCount.fromJson({'students': s, 'teachers': t, 'others': o}).text;
    expect(words(84, 6, 0), '84 students and 6 teachers');
    expect(words(1, 1, 3), '1 student, 1 teacher and 3 other employees');
    expect(words(0, 0, 0), 'Nobody');
  });

  testWidgets('a student finds the notices on top, reads them, and they are no longer new', (tester) async {
    final s = server(student, [
      notice(2, isNew: true, day: '2027-01-08', changed: true),
      notice(1, body: 'Bring your laptop', writer: sita, sentTo: 'IT101, BIT-N'),
    ], unread: 1);
    await show(tester, student, s);
    await go(tester, '/announcements');
    expect(byKey('new_notice'), findsNothing);
    expect(find.descendant(of: byKey('notices_tile'), matching: find.text('1')), findsOneWidget);
    expect(tester.getTopLeft(byKey('notices_tile')).dy, lessThan(tester.getTopLeft(byKey('chat_21')).dy));
    await tap(tester, byKey('notices_tile'));

    final newest = byKey('notice_2');
    Finder inside(String text) => find.descendant(of: newest, matching: find.textContaining(text));
    expect(inside('The library is closed on Friday'), findsOneWidget);
    expect(inside('For: Everybody'), findsOneWidget);
    expect(inside('Fri 8 Jan 2027'), findsOneWidget);
    expect(inside('Changed'), findsOneWidget);
    expect(inside('New'), findsOneWidget);
    expect(inside('Admin'), findsWidgets);
    expect(find.text('For: IT101, BIT-N'), findsOneWidget);
    expect(tester.getTopLeft(newest).dy, greaterThan(tester.getTopLeft(byKey('notice_1')).dy)); // like a chat
    expect(bodyOf(s.calls('POST', '/notices/opened').single), {
      'ids': [2],
    });
    expect(byKey('notice_menu_2'), findsNothing);
    expect(find.textContaining('Opened by'), findsNothing);
  });

  testWidgets('older notices come with a touch', (tester) async {
    final s = server(student, [notice(9)], more: true);
    await show(tester, student, s);
    await go(tester, '/notices');
    s.on(
      'GET',
      '/notices',
      (_) => (
        200,
        {
          'notices': [notice(3, body: 'Old one')],
          'has_more': false,
          'can_write': null,
        },
      ),
    );
    await tap(tester, byKey('notices_older'));
    expect(s.calls('GET', '/notices').last.queryParameters['before'], 9);
    expect(find.text('Old one'), findsOneWidget);
    expect(byKey('notice_9'), findsOneWidget);
    expect(byKey('notices_older'), findsNothing);
  });

  testWidgets('a web address in a notice opens', (tester) async {
    final opened = <Uri>[];
    await pumpApp(
      tester,
      saved: student,
      server: server(student, [notice(1, body: 'https://mit.example/form.')]),
      overrides: [
        openLinkProvider.overrideWithValue((uri) async {
          opened.add(uri);
          return true;
        }),
      ],
    );
    await go(tester, '/notices');
    await tester.tapOnText(find.textRange.ofSubstring('https://mit.example/form'));
    expect(opened, [Uri.parse('https://mit.example/form')]); // without the full stop
  });

  testWidgets('a new one arrives while the page is open', (tester) async {
    final push = FakePush(), s = server(student, [notice(1)]);
    await show(tester, student, s, push: push);
    await go(tester, '/notices');
    s.on(
      'GET',
      '/notices',
      (_) => (
        200,
        {
          'notices': [notice(2, body: 'Come at 8', isNew: true), notice(1)],
          'has_more': false,
          'can_write': null,
        },
      ),
    );
    push.arrive(const PushMessage(title: 'Notice', body: 'Come at 8', data: {'type': 'notice', 'notice_id': '2'}));
    await tester.pumpAndSettle();
    expect(find.text('Come at 8'), findsOneWidget); // and no pop-up over the page
  });

  testWidgets('the admin writes to sections: the count, a file, a date', (tester) async {
    final files = FakeAttachments()..nextPhoto = const PickedFile('tour.jpg', [1, 2]);
    final s = server(office, [], write: 'college')
      ..on(
        'GET',
        '/notices/choices',
        (_) => (
          200,
          {
            'programs': [choice(1, 'BIT'), choice(2, 'BBA')],
            'sections': [choice(11, 'BIT-N', 1), choice(12, 'BBA-A', 2)],
            'subjects': <Object>[],
            'classes': [for (var i = 1; i <= 12; i++) choice(i, 'Class $i', i <= 6 ? 1 : 2)],
          },
        ),
      )
      ..on('POST', '/notices/count', (r) {
        final all = bodyOf(r)['audience'] == 'all';
        final others = bodyOf(r)['with_staff'] == true ? 4 : 0;
        return (200, {'students': all ? 84 : 20, 'teachers': all ? 6 : 1, 'others': others});
      })
      ..on('POST', '/notices', (_) => (201, notice(5)));
    await show(tester, office, s, files: files);
    await go(tester, '/announcements');
    await tap(tester, byKey('new_notice'));
    Future<void> see(String key) =>
        tester.scrollUntilVisible(byKey(key), 120, scrollable: find.byType(Scrollable).first);

    await see('notice_count');
    expect(find.text('84 students and 6 teachers get this notice.'), findsOneWidget);
    expect(byKey('notice_control'), findsOneWidget); // a notice does not cancel a class
    await tester.scrollUntilVisible(byKey('notice_staff'), -120, scrollable: find.byType(Scrollable).first);
    await tap(tester, byKey('notice_staff'));
    await see('notice_count');
    expect(find.text('84 students, 6 teachers and 4 other employees get this notice.'), findsOneWidget);

    // many classes: their own page with a search
    await tester.scrollUntilVisible(byKey('audience_classes'), -120, scrollable: find.byType(Scrollable).first);
    await tap(tester, byKey('audience_classes'));
    await tap(tester, byKey('notice_choose'));
    await tap(tester, byKey('choose_program_2'));
    await tap(tester, byKey('choose_all'));
    await tester.enterText(byKey('choose_find'), '12');
    await tester.pumpAndSettle();
    await tap(tester, byKey('choice_12'));
    await tap(tester, byKey('choose_done'));
    expect(find.text('5 chosen'), findsOneWidget);

    // another kind of people: the ticks start again
    await tap(tester, byKey('audience_sections'));
    await see('notice_send');
    expect(find.text('Nobody is chosen yet.'), findsOneWidget);
    await tap(tester, byKey('notice_send'));
    expect(find.text('Choose who gets this notice'), findsOneWidget);
    await tester.pump(const Duration(seconds: 5)); // the message goes away
    await tester.pumpAndSettle();
    await tester.scrollUntilVisible(byKey('choice_11'), -120, scrollable: find.byType(Scrollable).first);
    await tap(tester, byKey('choice_11'));
    await see('notice_send');
    expect(find.text('20 students and 1 teacher get this notice.'), findsOneWidget);
    await tap(tester, byKey('notice_send'));
    expect(find.text('Write a text, or add a file'), findsOneWidget);
    await tester.pump(const Duration(seconds: 5));
    await tester.pumpAndSettle();
    expect(s.calls('POST', '/notices'), isEmpty);

    await tester.scrollUntilVisible(byKey('notice_text'), -120, scrollable: find.byType(Scrollable).first);
    await tester.enterText(byKey('notice_text'), ' Tour on Friday ');
    await see('notice_photo');
    await tap(tester, byKey('notice_photo'));
    await see('notice_date');
    await tap(tester, byKey('notice_date'));
    await tap(tester, find.text('OK')); // today
    await see('notice_send');
    await tap(tester, byKey('notice_send'));
    final form = s.calls('POST', '/notices').single.data as FormData;
    final now = DateTime.now();
    expect(Map.fromEntries(form.fields), {
      'audience': 'sections',
      'ids': '11',
      'with_staff': 'false',
      'body': 'Tour on Friday',
      'event_date': now.toIso8601String().substring(0, 10),
    });
    expect(form.files.single.value.filename, 'tour.jpg');
    expect(find.text('Notice sent to 21 people'), findsOneWidget);
    expect(byKey('notices'), findsOneWidget); // the chat opened
  });

  testWidgets('a teacher gets only the own classes', (tester) async {
    final s = server(teacher, [], write: 'classes')
      ..on(
        'GET',
        '/notices/choices',
        (_) => (
          200,
          {
            'programs': <Object>[],
            'sections': <Object>[],
            'subjects': <Object>[],
            'classes': [choice(21, 'IT101, BIT-N', 1)],
          },
        ),
      )
      ..on('POST', '/notices/count', (_) => (200, {'students': 1, 'teachers': 0, 'others': 0}));
    await show(tester, teacher, s);
    await go(tester, '/notices');
    await tap(tester, byKey('new_notice'));
    expect(byKey('audience_all'), findsNothing);
    expect(byKey('notice_staff'), findsNothing);
    await tap(tester, byKey('choice_21'));
    expect(find.text('1 student gets this notice.'), findsOneWidget);
    expect(byKey('notice_control'), findsNothing);
    expect(find.textContaining('Ask the admin for that.'), findsOneWidget);
    expect(bodyOf(s.calls('POST', '/notices/count').single), {
      'audience': 'classes',
      'ids': [21],
      'with_staff': false,
    });
  });

  testWidgets('the writer changes and removes, and sees who opened it', (tester) async {
    final s = server(teacher, [notice(4, writer: sita, mine: true, day: '2027-01-08')], write: 'classes')
      ..on('PUT', '/notices/4', (_) => (200, notice(4)))
      ..on('DELETE', '/notices/4', (_) => (204, null))
      ..on(
        'GET',
        '/notices/4/people',
        (_) => (
          200,
          {
            'opened': [
              {'person': asha, 'opened_at': '2027-01-02T04:15:00'},
            ],
            'not_opened': [
              {'person': bina, 'opened_at': null},
            ],
          },
        ),
      );
    await show(tester, teacher, s);
    await go(tester, '/notices');
    await tap(tester, find.text('Opened by 61 of 84'));
    expect(find.text('Not opened yet, 1'), findsOneWidget);
    expect(find.text('Opened, 1'), findsOneWidget);
    expect(find.text('115473'), findsOneWidget); // the login, as there is no time
    expect(tester.getTopLeft(find.text('Bina Thapa')).dy, lessThan(tester.getTopLeft(find.text('Asha Rai')).dy));
    await tap(tester, find.byType(BackButton));

    await tap(tester, byKey('notice_menu_4'));
    await tap(tester, find.text('Change'));
    await tester.enterText(byKey('notice_text'), 'The library is open again');
    await tap(tester, byKey('notice_date_clear'));
    await tap(tester, byKey('notice_save'));
    expect(bodyOf(s.calls('PUT', '/notices/4').single), {'body': 'The library is open again', 'event_date': null});

    await tap(tester, byKey('notice_menu_4'));
    await tap(tester, find.text('Remove'));
    expect(s.calls('DELETE', '/notices/4'), isEmpty); // asks first
    s.on('GET', '/notices', (_) => (200, {'notices': <Object>[], 'has_more': false, 'can_write': 'classes'}));
    await tap(tester, byKey('confirm_yes'));
    expect(s.calls('DELETE', '/notices/4'), hasLength(1));
    expect(find.text('No notices yet.'), findsOneWidget);
  });

  testWidgets('Reception has Notices on Home, and the next dates', (tester) async {
    final s = server(reception, [notice(1)])
      ..on(
        'GET',
        '/me/home',
        (_) => (
          200,
          {
            'coming_up': [
              {'id': 1, 'text': 'Holiday for all', 'event_date': '2027-01-02', 'sent_to': 'Everybody'},
              {'id': 2, 'text': 'Tour', 'event_date': '2027-01-09', 'sent_to': 'BIT'},
            ],
          },
        ),
      );
    await show(tester, reception, s);
    Finder inCard(String text) => find.descendant(of: byKey('coming_up'), matching: find.text(text));
    expect(inCard('Today'), findsOneWidget);
    expect(inCard('9 Jan'), findsOneWidget);
    expect(inCard('For: BIT'), findsOneWidget);
    await tap(tester, byKey('coming_2'));
    expect(byKey('notice_1'), findsOneWidget);
    await tap(tester, find.byType(BackButton));
    await tap(tester, byKey('tile_notices'));
    expect(byKey('notice_1'), findsOneWidget);
    expect(byKey('new_notice'), findsNothing);
  });

  testWidgets('opened without a page behind it, New notice still closes after sending', (tester) async {
    final s = server(office, [], write: 'college')
      ..on(
        'GET',
        '/notices/choices',
        (_) => (200, {'programs': <Object>[], 'sections': <Object>[], 'subjects': <Object>[], 'classes': <Object>[]}),
      )
      ..on('POST', '/notices/count', (_) => (200, {'students': 2, 'teachers': 0, 'others': 0}))
      ..on('POST', '/notices', (_) => (201, notice(5)));
    await show(tester, office, s);
    ProviderScope.containerOf(tester.element(byKey('home_list'))).read(routerProvider).go('/notices/new');
    await tester.pumpAndSettle();
    await tester.enterText(byKey('notice_text'), 'Hello');
    await tap(tester, byKey('notice_send'));
    expect(s.calls('POST', '/notices'), hasLength(1));
    expect(byKey('notice_send'), findsNothing);
    expect(find.text('No notices yet.'), findsOneWidget);
  });

  testWidgets('without dates there is no card on Home', (tester) async {
    await show(tester, student, server(student, []));
    expect(byKey('coming_up'), findsNothing);
    expect(byKey('tile_notices'), findsNothing); // students find them in Announcement
  });
}
