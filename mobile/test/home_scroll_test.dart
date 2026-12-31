/// Home stays where the finger left it, and the web page has the colour of the app's top bar.
library;

import 'dart:io';

import 'package:dio/dio.dart';
import 'package:flutter/foundation.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/core/theme.dart';
import 'package:mit_college/data/models.dart';

import 'support.dart';

/// Answers for the blue card after a moment, as over a real network.
class SlowServer extends FakeServer {
  @override
  Future<ResponseBody> fetch(RequestOptions o, Stream<Uint8List>? s, Future<void>? c) async {
    if (o.uri.path.endsWith('/me/home')) await Future<void>.delayed(const Duration(milliseconds: 300));
    return super.fetch(o, s, c);
  }
}

void main() {
  for (final platform in [TargetPlatform.iOS, TargetPlatform.android]) {
    testWidgets('scrolled to the bottom, Home stays there and loads nothing again', (tester) async {
      final server = SlowServer()
        ..on('GET', '/me', (_) => (200, userJson(Role.admin)))
        ..on(
          'GET',
          '/me/home',
          (_) => (
            200,
            {
              'classes_total': 5,
              'classes_taken': 2,
              'classes_today': [
                for (var i = 1; i <= 3; i++)
                  {
                    'offering_id': i,
                    'subject_code': 'CSE10$i',
                    'subject_name': 'Introduction to C Programming',
                    'section_name': 'N',
                    'taken': false,
                  },
              ],
              'work': <Object>[],
            },
          ),
        );
      await pumpApp(tester, saved: sessionFor(Role.admin), server: server);
      tester.view.devicePixelRatio = 1;
      tester.view.physicalSize = const Size(390, 797); // an iPhone, without the strip of the clock
      await tester.pump(const Duration(seconds: 1));
      await tester.pumpAndSettle();
      final list = find.byKey(const Key('home_list'));
      final place = Scrollable.of(tester.element(find.byKey(const Key('tile_grid')))).position;
      final length = place.maxScrollExtent;
      for (var i = 0; i < 3; i++) {
        await tester.fling(list, const Offset(0, -400), 3000); // over the end: an iPhone bounces back
        await tester.pump(const Duration(seconds: 1));
        await tester.pumpAndSettle();
        expect(place.pixels, moreOrLessEquals(length, epsilon: 1));
        expect(place.maxScrollExtent, length);
      }
      expect(server.calls('GET', '/me/home'), hasLength(1));

      await tester.fling(list, const Offset(0, 500), 3000); // and back to the top
      await tester.pumpAndSettle();
      expect(place.pixels, 0);
      await tester.fling(list, const Offset(0, 300), 1000); // pulling down loads it again
      await tester.pump(const Duration(seconds: 1));
      await tester.pumpAndSettle();
      expect(server.calls('GET', '/me/home'), hasLength(2));
    }, variant: TargetPlatformVariant.only(platform));
  }

  test('the web page has the colours of the top bar (the strip behind the clock on an iPhone)', () {
    final page = File('web/index.html').readAsStringSync();
    final dark = (MitColors.darkTile.toARGB32() & 0xFFFFFF).toRadixString(16);
    expect(page, contains("dark ? '#$dark' : '#ffffff'"));
  });
}
