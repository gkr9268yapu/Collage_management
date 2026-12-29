import 'dart:typed_data';

import 'package:dio/dio.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/core/push.dart';
import 'package:mit_college/data/announcement_models.dart';
import 'package:mit_college/data/assignment_repository.dart' show PickedFile;
import 'package:mit_college/data/models.dart';
import 'package:mit_college/features/assignments/assignment_providers.dart';

import 'admin_test.dart' show offering, tap;
import 'assignments_test.dart' show FakeAttachments, person;
import 'file_viewer_test.dart' show png;
import 'grades_test.dart' show go;
import 'push_test.dart' show FakePush, chatTap;
import 'support.dart';

/// it_n = offering 21 (IT101, section N). In the sample data the teacher is user 2 (Sita Sharma)
/// and the student is user 3 (Asha Rai).
Map<String, dynamic> chatJson(int id, {int unread = 0, String? section, bool canPost = true}) {
  final o = offering(id);
  if (section != null) o['section'] = {'id': id, 'name': section, 'batch_year': null};
  return {
    'offering': o,
    'unread': unread,
    'last_message': {'sender': 'Sita Sharma', 'preview': 'Exam on Friday', 'at': '2027-01-20T10:00:00'},
    'can_post': canPost,
  };
}

Map<String, dynamic> msg(
  int id, {
  Map<String, dynamic>? sender,
  String type = 'text',
  String? body = 'Hello',
  Map<String, dynamic>? file,
  Map<String, dynamic>? poll,
  bool removed = false,
  String? removedBy,
  bool canDelete = false,
}) => {
  'id': id,
  'offering_id': 21,
  'sender': sender ?? person(2, 'T001', 'Sita Sharma', 'teacher'),
  'type': type,
  'body': body,
  'file': file,
  'poll': poll,
  'created_at': '2027-01-20T10:0$id:00',
  'removed': removed,
  'removed_by': removedBy,
  'can_delete': canDelete,
};

Map<String, dynamic> pollJson({
  bool multiple = false,
  List<int> mine = const [],
  List<int> votes = const [0, 0, 0],
  bool canVote = true,
  bool open = true,
}) => {
  'id': 7,
  'question': 'Extra class on Saturday?',
  'allow_multiple': multiple,
  'closes_at': null,
  'is_open': open,
  'options': [
    {'id': 71, 'text': 'Yes', 'votes': votes[0]},
    {'id': 72, 'text': 'No', 'votes': votes[1]},
    {'id': 73, 'text': 'Maybe', 'votes': votes[2]},
  ],
  'voters': votes.fold<int>(0, (a, b) => a + b),
  'my_votes': mine,
  'can_vote': canVote,
};

Map<String, dynamic> pageJson(
  List<Map<String, dynamic>> messages, {
  bool canPost = true,
  bool canPoll = false,
  bool more = false,
  String? reason,
}) => {'messages': messages, 'has_more': more, 'can_post': canPost, 'can_poll': canPoll, 'read_only_reason': reason};

FakeServer chatServer(Role role, {Map<String, dynamic>? page}) => FakeServer()
  ..on('GET', '/me', (_) => (200, userJson(role)))
  ..on('GET', '/academic-sessions', (_) => (200, []))
  ..on('GET', '/offerings/21', (_) => (200, offering(21)))
  ..on('GET', '/offerings/21/messages', (_) => (200, page ?? pageJson([msg(1, body: 'Exam on Friday')])))
  ..on('POST', '/offerings/21/messages/read', (_) => (204, null));

Future<FakeServer> openChat(WidgetTester tester, Role role, {FakeServer? server, FakeAttachments? files}) async {
  final s = server ?? chatServer(role);
  await pumpApp(
    tester,
    server: s,
    saved: sessionFor(role),
    overrides: [attachmentAccessProvider.overrideWithValue(files ?? FakeAttachments())],
  );
  await go(tester, '/announcements/chat/21');
  return s;
}

void main() {
  group('rules in the app', () {
    test('chats are grouped by subject; new pages merge by id', () {
      final chats = [
        Chat.fromJson(chatJson(21, unread: 2, section: 'N')),
        Chat.fromJson(chatJson(22, unread: 1, section: 'M')),
      ];
      final groups = bySubject(chats);
      expect(groups.single.subjectName, 'Information Technology');
      expect(groups.single.unread, 3);
      expect(chats.first.lastLine, 'Sita Sharma: Exam on Friday');

      final a = [ChatMessage.fromJson(msg(1)), ChatMessage.fromJson(msg(2))];
      final b = [ChatMessage.fromJson(msg(2, removed: true, body: null)), ChatMessage.fromJson(msg(3))];
      final merged = mergeMessages(a, b);
      expect(merged.map((m) => m.id), [1, 2, 3]);
      expect(merged[1].removed, isTrue); // the newer copy wins
      expect(Poll.fromJson(pollJson(votes: [1, 3, 0])).share(Poll.fromJson(pollJson()).options[1]), 0);
    });
  });

  group('chat list', () {
    testWidgets('a teacher goes subject -> sections -> chat, with unread badges', (tester) async {
      final server = chatServer(
        Role.teacher,
      )..on('GET', '/announcements', (_) => (200, [chatJson(21, unread: 2, section: 'N'), chatJson(22, section: 'M')]));
      await pumpApp(tester, server: server, saved: sessionFor(Role.teacher));
      await go(tester, '/announcements');
      expect(find.text('Information Technology'), findsOneWidget);
      expect(find.text('2 sections: N, M'), findsOneWidget);
      expect(find.text('2'), findsOneWidget); // the subject's unread total

      await tap(tester, find.byKey(const Key('chat_subject_3')));
      expect(find.text('Section N'), findsOneWidget);
      expect(find.text('Section M'), findsOneWidget);
      await tap(tester, find.byKey(const Key('chat_21')));
      expect(find.text('Exam on Friday'), findsOneWidget);
      expect(bodyOf(server.calls('POST', '/offerings/21/messages/read').single), {'last_message_id': 1});
    });

    testWidgets('a student sees their chats directly', (tester) async {
      final server = chatServer(Role.student)
        ..on('GET', '/announcements', (_) => (200, [chatJson(21, unread: 4, canPost: false)]));
      await pumpApp(tester, server: server, saved: sessionFor(Role.student));
      await go(tester, '/announcements');
      expect(find.byKey(const Key('chat_21')), findsOneWidget);
      expect(find.text('4'), findsOneWidget);
      expect(find.byIcon(Icons.lock_outline), findsOneWidget); // an old (read-only) chat
      expect(server.calls('GET', '/announcements').single.queryParameters, {'academic_session': 'current'});
    });
  });

  group('chat', () {
    testWidgets('a new message shows by itself within 2 seconds, with a small question', (tester) async {
      final all = [msg(1, body: 'Exam on Friday')];
      final server = chatServer(Role.student)..on('GET', '/offerings/21/messages', (_) => (200, pageJson(all)));
      await openChat(tester, Role.student, server: server);
      all.add(msg(2, body: 'In room 4'));
      expect(find.text('In room 4'), findsNothing);
      await tester.pump(const Duration(seconds: 2));
      await tester.pump();
      expect(find.text('In room 4'), findsOneWidget);
      expect(server.calls('GET', '/offerings/21/messages').last.queryParameters, {'limit': 10});
      // every fifth time the whole page: a removed message further up
      await tester.pump(const Duration(seconds: 8));
      expect(server.calls('GET', '/offerings/21/messages').where((r) => r.queryParameters.isEmpty), hasLength(2));
    });

    testWidgets('a notification of this chat loads the message at once', (tester) async {
      final all = [msg(1, body: 'Exam on Friday')];
      final server = chatServer(Role.student)
        ..on('GET', '/offerings/21/messages', (_) => (200, pageJson(all)))
        ..on('GET', '/me/notifications/unread', (_) => (200, {'unread': 0}));
      final push = FakePush();
      await pumpApp(
        tester,
        server: server,
        saved: sessionFor(Role.student),
        overrides: [pushPlatformProvider.overrideWithValue(push)],
      );
      await go(tester, '/announcements/chat/21');
      all.add(msg(2, body: 'In room 4'));
      push.arrive(const PushMessage(title: 'IT101', body: 'x', data: {'type': 'chat', 'offering_id': '99'}));
      await tester.pump(const Duration(milliseconds: 100));
      expect(find.text('In room 4'), findsNothing); // another class
      push.arrive(chatTap);
      await tester.pump(const Duration(milliseconds: 100));
      await tester.pump();
      expect(find.text('In room 4'), findsOneWidget);
      await tester.pumpAndSettle(const Duration(seconds: 1)); // the banner of the other class goes away
    });

    testWidgets('send a message', (tester) async {
      final server = await openChat(tester, Role.student);
      server.on(
        'POST',
        '/offerings/21/messages',
        (_) => (201, msg(2, sender: person(3, '115472', 'Asha Rai'), body: 'Which chapters?')),
      );
      expect(find.text('Sita Sharma · Teacher'), findsOneWidget);
      await tester.enterText(find.byKey(const Key('chat_text')), 'Which chapters?');
      await tap(tester, find.byKey(const Key('chat_send')));
      expect(find.text('Which chapters?'), findsOneWidget);
      final sent = server.calls('POST', '/offerings/21/messages').single.data as FormData;
      expect(sent.fields.map((f) => (f.key, f.value)), [('body', 'Which chapters?')]);
      expect(tester.widget<TextField>(find.byKey(const Key('chat_text'))).controller!.text, ''); // cleared
    });

    testWidgets('a student has no poll option; staff do', (tester) async {
      await openChat(tester, Role.student);
      await tap(tester, find.byKey(const Key('chat_attach')));
      expect(find.byKey(const Key('attach_photo')), findsOneWidget);
      expect(find.byKey(const Key('attach_file')), findsOneWidget);
      expect(find.byKey(const Key('attach_poll')), findsNothing);
    });

    testWidgets('send a photo with a caption', (tester) async {
      final files = FakeAttachments()..nextPhoto = const PickedFile('board.jpg', [1, 2, 3]);
      final server = await openChat(tester, Role.teacher, files: files);
      server.on(
        'POST',
        '/offerings/21/messages',
        (_) => (
          201,
          msg(
            2,
            sender: person(2, 'T001', 'Sita Sharma', 'teacher'),
            type: 'image',
            body: 'Board',
            file: {'id': 9, 'name': 'board.jpg', 'mime_type': 'image/jpeg', 'size_bytes': 3},
          ),
        ),
      );
      server.on('GET', '/files/9', (_) => (200, [1, 2, 3]));
      await tap(tester, find.byKey(const Key('chat_attach')));
      await tap(tester, find.byKey(const Key('attach_photo')));
      expect(find.text('board.jpg'), findsOneWidget); // waiting to be sent
      await tester.enterText(find.byKey(const Key('chat_text')), 'Board');
      await tap(tester, find.byKey(const Key('chat_send')));
      expect(find.byKey(const Key('chat_pending_file')), findsNothing);
      expect(find.byKey(const Key('chat_photo_9')), findsOneWidget);
      expect(server.calls('POST', '/offerings/21/messages'), hasLength(1));
    });

    testWidgets('a document shows its first page and its facts; one without a picture shows only the facts', (
      tester,
    ) async {
      Map<String, dynamic> doc(int id, String name, String type) =>
          msg(id, type: 'file', body: null, file: {'id': 40 + id, 'name': name, 'mime_type': type, 'size_bytes': 2048});
      final server = chatServer(
        Role.teacher,
        page: pageJson([
          doc(1, 'Week 4.pdf', 'application/pdf'),
          doc(2, 'Locked.pdf', 'application/pdf'),
          doc(3, 'Essay.docx', 'application/msword'),
        ]),
      )..on('GET', '/files/41/preview', (_) => (200, Uint8List.fromList(png)));
      await openChat(tester, Role.teacher, server: server);
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('chat_page_41')), findsOneWidget);
      expect(find.byKey(const Key('chat_page_42')), findsNothing); // no picture: no empty white box
      expect(find.text('PDF · 2 KB'), findsNWidgets(2));
      expect(find.text('Word · 2 KB'), findsOneWidget);
      expect(server.calls('GET', '/files/43/preview'), isEmpty);
      expect(server.calls('GET', '/files/41'), isEmpty); // the whole file only when somebody opens it
      await tap(tester, find.byKey(const Key('chat_file_43')));
      expect(find.byKey(const Key('viewer_save')), findsOneWidget);
    });

    testWidgets('a completed session is read-only', (tester) async {
      await openChat(
        tester,
        Role.teacher,
        server: chatServer(
          Role.teacher,
          page: pageJson([msg(1)], canPost: false, reason: 'This session is completed: the chat is read-only.'),
        ),
      );
      expect(find.byKey(const Key('chat_read_only')), findsOneWidget);
      expect(find.text('This session is completed: the chat is read-only.'), findsOneWidget);
      expect(find.byKey(const Key('chat_text')), findsNothing);
    });

    testWidgets('long-press removes a message for everyone after asking', (tester) async {
      var removed = false;
      final server = chatServer(Role.teacher)
        ..on(
          'GET',
          '/offerings/21/messages',
          (_) => (
            200,
            pageJson([
              removed
                  ? msg(1, sender: person(3, '115472', 'Asha Rai'), body: null, removed: true, removedBy: 'Sita Sharma')
                  : msg(1, sender: person(3, '115472', 'Asha Rai'), body: 'spam', canDelete: true),
            ]),
          ),
        )
        ..on('DELETE', '/messages/1', (_) {
          removed = true;
          return (204, null);
        });
      await openChat(tester, Role.teacher, server: server);
      await tester.longPress(find.byKey(const Key('msg_1')));
      await tester.pumpAndSettle();
      await tap(tester, find.byKey(const Key('msg_remove_all')));
      expect(find.text('Remove for everyone?'), findsOneWidget);
      await tap(tester, find.byKey(const Key('confirm_yes')));
      expect(server.calls('DELETE', '/messages/1').single.queryParameters, isEmpty);
      expect(find.text('Message removed by Sita Sharma'), findsOneWidget);
      expect(find.text('spam'), findsNothing);
    });

    testWidgets('a student removes any message for themself, also the words "Message removed"', (tester) async {
      final server = chatServer(
        Role.student,
        page: pageJson([msg(1, body: 'From the teacher'), msg(2, body: null, removed: true)]),
      )..on('DELETE', '/messages/1', (_) => (204, null));
      server.on('DELETE', '/messages/2', (_) => (204, null));
      await openChat(tester, Role.student, server: server);
      await tester.longPress(find.text('From the teacher')); // on the words themselves
      await tester.pumpAndSettle();
      expect(find.byKey(const Key('msg_copy')), findsOneWidget);
      expect(find.byKey(const Key('msg_remove_all')), findsNothing);
      await tap(tester, find.byKey(const Key('msg_remove_me')));
      await tap(tester, find.byKey(const Key('confirm_yes')));
      expect(find.text('From the teacher'), findsNothing);
      await tester.longPress(find.byKey(const Key('msg_2')));
      await tester.pumpAndSettle();
      await tap(tester, find.byKey(const Key('msg_remove_me')));
      await tap(tester, find.byKey(const Key('confirm_yes')));
      expect(find.byKey(const Key('msg_2')), findsNothing);
      for (final id in [1, 2]) {
        expect(server.calls('DELETE', '/messages/$id').single.queryParameters, {'for_me': true});
      }
      await tester.pump(const Duration(seconds: 3)); // the next answer still has them
      expect(find.text('From the teacher'), findsNothing);
    });

    testWidgets('older messages load on request', (tester) async {
      final server = chatServer(Role.student, page: pageJson([msg(5, body: 'new')], more: true));
      server.on(
        'GET',
        '/offerings/21/messages',
        (r) => (
          200,
          '${r.queryParameters['before']}' == '5'
              ? pageJson([msg(1, body: 'old')])
              : pageJson([msg(5, body: 'new')], more: true),
        ),
      );
      await openChat(tester, Role.student, server: server);
      await tap(tester, find.byKey(const Key('chat_older')));
      expect(find.text('old'), findsOneWidget);
      expect(find.byKey(const Key('chat_older')), findsNothing);
    });
  });

  group('polls', () {
    testWidgets('a student votes with one tap and sees the counts', (tester) async {
      final server =
          chatServer(
            Role.student,
            page: pageJson([msg(1, type: 'poll', body: null, poll: pollJson())]),
          )..on(
            'POST',
            '/polls/7/vote',
            (_) => (
              200,
              msg(
                1,
                type: 'poll',
                body: null,
                poll: pollJson(mine: [72], votes: [0, 1, 0]),
              ),
            ),
          );
      await openChat(tester, Role.student, server: server);
      expect(find.text('Pick one · 0 voted'), findsOneWidget);
      expect(find.byKey(const Key('poll_who_7')), findsNothing); // students do not see who voted
      await tap(tester, find.byKey(const Key('poll_option_72')));
      expect(bodyOf(server.calls('POST', '/polls/7/vote').single), {
        'option_ids': [72],
      });
      expect(find.text('Pick one · 1 voted'), findsOneWidget);
      expect(tester.widget<Text>(find.byKey(const Key('poll_votes_72'))).data, '1');
    });

    testWidgets('multiple choice: tick several, then Vote', (tester) async {
      final server =
          chatServer(
            Role.student,
            page: pageJson([msg(1, type: 'poll', body: null, poll: pollJson(multiple: true))]),
          )..on(
            'POST',
            '/polls/7/vote',
            (_) => (
              200,
              msg(
                1,
                type: 'poll',
                body: null,
                poll: pollJson(multiple: true, mine: [71, 73], votes: [1, 0, 1]),
              ),
            ),
          );
      await openChat(tester, Role.student, server: server);
      await tap(tester, find.byKey(const Key('poll_option_71')));
      await tap(tester, find.byKey(const Key('poll_option_73')));
      expect(server.calls('POST', '/polls/7/vote'), isEmpty);
      await tap(tester, find.byKey(const Key('poll_submit_7')));
      expect(bodyOf(server.calls('POST', '/polls/7/vote').single), {
        'option_ids': [71, 73],
      });
      expect(find.text('Change vote'), findsOneWidget);
    });

    testWidgets('a teacher creates a poll and sees who voted', (tester) async {
      final server = chatServer(Role.teacher, page: pageJson([msg(1)], canPoll: true))
        ..on(
          'POST',
          '/offerings/21/polls',
          (_) => (
            201,
            msg(
              2,
              type: 'poll',
              body: null,
              poll: pollJson(canVote: false, votes: [1, 0, 0]),
            ),
          ),
        )
        ..on(
          'GET',
          '/polls/7/votes',
          (_) => (
            200,
            [
              {
                'option_id': 71,
                'text': 'Yes',
                'students': [person(3, '115472', 'Asha Rai')],
              },
              {'option_id': 72, 'text': 'No', 'students': []},
              {'option_id': 73, 'text': 'Maybe', 'students': []},
            ],
          ),
        );
      await openChat(tester, Role.teacher, server: server);
      await tap(tester, find.byKey(const Key('chat_attach')));
      await tap(tester, find.byKey(const Key('attach_poll')));

      await tap(tester, find.byKey(const Key('poll_send')));
      expect(find.text('Write the question.'), findsOneWidget); // checked before sending
      await tester.enterText(find.byKey(const Key('poll_question')), 'Extra class on Saturday?');
      await tester.enterText(find.byKey(const Key('poll_opt_0')), 'Yes');
      await tester.enterText(find.byKey(const Key('poll_opt_1')), 'yes');
      await tap(tester, find.byKey(const Key('poll_send')));
      expect(find.text('Two options are the same.'), findsOneWidget);
      await tester.enterText(find.byKey(const Key('poll_opt_1')), 'No');
      await tap(tester, find.byKey(const Key('poll_add_option')));
      await tester.enterText(find.byKey(const Key('poll_opt_2')), 'Maybe');
      await tap(tester, find.byKey(const Key('poll_multiple')));
      await tap(tester, find.byKey(const Key('poll_send')));

      expect(bodyOf(server.calls('POST', '/offerings/21/polls').single), {
        'question': 'Extra class on Saturday?',
        'options': ['Yes', 'No', 'Maybe'],
        'allow_multiple': true,
      });
      expect(find.byKey(const Key('poll_7')), findsOneWidget); // back in the chat
      await tap(tester, find.byKey(const Key('poll_who_7')));
      expect(find.text('• Asha Rai (115472)'), findsOneWidget);
    });
  });
}
