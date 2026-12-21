import 'dart:io';

import 'package:flutter_quill/flutter_quill.dart' show ChangeSource, FlutterQuillLocalizations, QuillEditor;
import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/features/rich_text/rich_answer.dart';
import 'package:mit_college/features/rich_text/rich_controller.dart';
import 'package:mit_college/features/rich_text/rich_editor.dart';
import 'package:mit_college/features/rich_text/rich_fonts.dart';
import 'package:mit_college/features/rich_text/rich_model.dart';
import 'package:mit_college/features/rich_text/word_paste.dart';

/// Shaped like what Word puts on the clipboard.
const wordHtml = '''
<html xmlns:o="urn:schemas-microsoft-com:office:office"><head><style><!--
 /* Font Definitions */ @font-face {font-family:"Cambria Math"; panose-1:2 4 5 3;}
 p.MsoNormal, li.MsoNormal {margin:0in; margin-bottom:8.0pt; line-height:normal; font-size:12.0pt;}
 p.Refs {margin-left:.5in; text-indent:-.5in; line-height:200%; font-size:12.0pt; font-family:"Times New Roman",serif;}
--></style></head><body lang=EN-US><!--StartFragment-->
<p class=MsoNormal align=center style='text-align:center'><b><span style='font-size:16.0pt'>My
 title<o:p></o:p></span></b></p>
<p class=MsoNormal>Plain <i>slanted</i> <u>line</u>&nbsp;end<o:p></o:p></p>
<p class=MsoNormal><o:p>&nbsp;</o:p></p>
<p class=MsoListParagraphCxSpFirst style='margin-left:.5in;text-indent:-.25in;mso-list:l0 level1 lfo1'><![if !supportLists]><span style='font-family:Symbol'><span style='mso-list:Ignore'>·<span style='font:7.0pt "Times New Roman"'>&nbsp;&nbsp;&nbsp; </span></span></span><![endif]>First point</p>
<p class=MsoListParagraphCxSpLast style='margin-left:1.0in;text-indent:-.25in;mso-list:l0 level2 lfo1'><span style='mso-list:Ignore'>a.<span>&nbsp; </span></span>Inner number</p>
<p class=Refs>Smith, J. (2020). <i>A book</i>. <a href="https://example.com/a"><span>https://example.com/a</span></a></p>
<!--EndFragment--></body></html>''';

const wordPieces = [
  {
    'insert': 'My title',
    'attributes': {'bold': true, 'size': 16},
  },
  {
    'insert': '\n',
    'attributes': {'align': 'center'},
  },
  {'insert': 'Plain '},
  {
    'insert': 'slanted',
    'attributes': {'italic': true},
  },
  {'insert': ' '},
  {
    'insert': 'line',
    'attributes': {'underline': true},
  },
  {'insert': ' end'},
  {'insert': '\n'},
  {'insert': '\n'},
  {'insert': 'First point'},
  {
    'insert': '\n',
    'attributes': {'list': 'bullet'},
  },
  {'insert': 'Inner number'},
  {
    'insert': '\n',
    'attributes': {'list': 'ordered', 'indent': 1},
  },
  {
    'insert': 'Smith, J. (2020). ',
    'attributes': {'font': 'Times New Roman'},
  },
  {
    'insert': 'A book',
    'attributes': {'font': 'Times New Roman', 'italic': true},
  },
  {
    'insert': '. ',
    'attributes': {'font': 'Times New Roman'},
  },
  {
    'insert': 'https://example.com/a',
    'attributes': {'font': 'Times New Roman', 'link': 'https://example.com/a'},
  },
  {
    'insert': '\n',
    'attributes': {'line-height': 2.0, 'hanging': true},
  },
];

Finder key(String k) => find.byKey(Key(k));

Future<void> show(WidgetTester tester, Widget child, {double width = 800, Brightness look = Brightness.light}) async {
  tester.view.physicalSize = Size(width, 900);
  tester.view.devicePixelRatio = 1;
  addTearDown(tester.view.reset);
  await tester.pumpWidget(
    ProviderScope(
      child: MaterialApp(
        theme: ThemeData(brightness: look),
        localizationsDelegates: FlutterQuillLocalizations.localizationsDelegates,
        home: Scaffold(
          body: ListView(padding: const EdgeInsets.all(16), children: [child]),
        ),
      ),
    ),
  );
  await tester.pumpAndSettle();
}

void main() {
  TestWidgetsFlutterBinding.ensureInitialized();
  setUpAll(() => loadFonts(fonts));

  group('Pasting', () {
    test('from Word keeps the format', () => expect(piecesFromHtml(wordHtml), wordPieces));

    test('from Google Docs', () {
      final pieces = piecesFromHtml(
        '<meta charset="utf-8"><b style="font-weight:normal;" id="docs-internal-guid-1">'
        '<p dir="ltr" style="line-height:2.4;margin-left:36pt;text-indent:-36pt;"><span style="font-size:11pt;'
        'font-family:Arial,sans-serif;font-weight:700;">Bold</span></p>'
        '<ul><li><p style="line-height:1.2"><span style="font-size:12pt;font-weight:400">One</span></p></li>'
        '<ul><li><p><span>Two</span></p></li></ul></ul></b>',
      );
      expect(pieces, [
        {
          'insert': 'Bold',
          'attributes': {'bold': true, 'size': 11, 'font': 'Arial'},
        },
        {
          'insert': '\n',
          'attributes': {'line-height': 2.0, 'hanging': true},
        },
        {'insert': 'One'},
        {
          'insert': '\n',
          'attributes': {'list': 'bullet'},
        },
        {'insert': 'Two'},
        {
          'insert': '\n',
          'attributes': {'list': 'bullet', 'indent': 1},
        },
      ]);
    });

    test('one line goes into the paragraph; tables become lines; pictures, scripts and bad links are dropped', () {
      expect(piecesFromHtml('<span>just words</span>'), [
        {'insert': 'just words'},
      ]);
      expect(
        piecesFromHtml('<table><tr><td>a</td><td>b</td></tr><tr><td><p>c</p></td></tr></table>')
            .map((p) => p['insert'])
            .join(),
        'a   b\nc',
      );
      expect(piecesFromHtml('<p>x<img src="y"><script>z</script><a href="javascript:1">w</a></p>'), [
        {'insert': 'xw'},
      ]);
      expect(piecesFromHtml('a<br>b').map((p) => p['insert']).join(), 'a\nb');
    });
  });

  test('a page made with the real Word comes in exactly as in the .docx', () {
    // the same page is read by the server as .docx: backend/tests/test_rich_answers.py
    final got = paragraphsOf(piecesFromHtml(File('test/data/word_apa.html').readAsStringSync()));
    const tnr = 'Times New Roman';
    expect(got.map((p) => (p.text.split(' ').first, p.style)).toList().map((e) => '$e'), [
      for (final e in [
        ('Impact', {'align': 'center', 'line-height': 2.0}),
        ('Technology', {'line-height': 2.0, 'first-line': true}),
        ('First', {'line-height': 2.0, 'list': 'bullet'}),
        ('Second', {'line-height': 2.0, 'list': 'bullet'}),
        ('Number', {'line-height': 2.0, 'list': 'ordered'}),
        ('Number', {'line-height': 2.0, 'list': 'ordered'}),
        ('Red', <String, dynamic>{}),
        ('H2O', {'line-height': 2.0}),
        ('A', {'line-height': 2.0}),
        ('Smith,', {'line-height': 2.0, 'hanging': true}),
      ])
        '$e',
    ]);
    expect(got[0].runs.single.style, {'bold': true, 'font': tnr});
    expect(got[6].runs.single.style, {'font': 'Calibri', 'size': 11, 'color': '#FF0000'});
    expect(got[7].runs[1].style, {'font': tnr, 'script': 'sub'});
    expect(got[8].runs.single.style, {'font': 'Calibri', 'size': 20, 'color': '#2F5496'});
    expect(got[9].runs[1].style, {'font': tnr, 'italic': true});
  });

  group('APA 7', () {
    test('a new answer starts in APA: also after going to the empty line again, and on the next paragraph', () {
      final c = RichController();
      expect((c.text, c.pieces), ('', null));
      c.quill.updateSelection(const TextSelection.collapsed(offset: 0), .local);
      expect(c.style, {'font': 'Times New Roman', 'first-line': true, 'line-height': 2.0});
      c.quill.replaceText(0, 0, 'One', const TextSelection.collapsed(offset: 3));
      c.quill.replaceText(3, 0, '\n', const TextSelection.collapsed(offset: 4));
      c.quill.replaceText(4, 0, '\n', const TextSelection.collapsed(offset: 5));
      c.quill.replaceText(5, 0, 'Two', const TextSelection.collapsed(offset: 8));
      final got = paragraphsOf(c.pieces!);
      expect(got.map((p) => p.text), ['One', '', 'Two']);
      expect(got.map((p) => p.style), everyElement({'first-line': true, 'line-height': 2.0}));
      expect(got.last.runs.single.style, {'font': 'Times New Roman'});
    });

    test('the whole answer: title, paragraphs, lists, references', () {
      final got = paragraphsOf(
        apaPieces([
          {
            'insert': 'Title',
            'attributes': {'font': 'Arial', 'size': 20, 'color': '#FF0000'},
          },
          {
            'insert': '\n',
            'attributes': {'align': 'center'},
          },
          {
            'insert': '\nMethods',
            'attributes': {'bold': true},
          },
          {'insert': '\nSome '},
          {
            'insert': 'words',
            'attributes': {'italic': true, 'size': 9},
          },
          {'insert': '\nItem'},
          {
            'insert': '\n',
            'attributes': {'list': 'bullet'},
          },
          {'insert': 'References\nSmith, J.\n'},
        ]),
      );
      expect(got.map((p) => (p.text, '${p.style}')), [
        ('Title', '${Apa.title.line}'),
        ('Methods', '${Apa.heading2.line}'),
        ('Some words', '${Apa.body.line}'),
        ('Item', '{list: bullet, line-height: 2.0}'),
        ('References', '${Apa.title.line}'),
        ('Smith, J.', '${Apa.reference.line}'),
      ]);
      expect(got[0].runs.single.style, {'bold': true, ...apaFont});
      expect(got[2].runs.last.style, {'italic': true, ...apaFont});
    });

    test('the whole Word page: its big heading and its hanging reference stay what they are', () {
      final word = piecesFromHtml(File('test/data/word_apa.html').readAsStringSync());
      final got = paragraphsOf(apaPieces(word));
      expect(got.first.style, Apa.title.line);
      expect(got[8].text, 'A Word heading');
      expect(got[8].style, Apa.heading2.line);
      expect(got[8].runs.single.style, {'bold': true, ...apaFont});
      expect(got[9].style, Apa.reference.line);
    });

    test('one paragraph becomes a heading, then a reference; undo brings back the whole answer', () async {
      final c = RichController(text: 'First\nSecond');
      c.quill.updateSelection(const TextSelection.collapsed(offset: 8), .local);
      c.apa(Apa.title);
      var got = paragraphsOf(c.pieces!);
      expect(got[0].style, isEmpty);
      expect(got[1].style, Apa.title.line);
      expect(got[1].runs.single.style, {...apaFont, 'bold': true});
      c.apa(Apa.reference);
      got = paragraphsOf(c.pieces!);
      expect((got[1].style['hanging'], got[1].style['align'], got[1].runs.single.style['bold']), (true, null, null));
      await Future<void>.delayed(const Duration(milliseconds: 600)); // undo joins quick changes
      c.apaAll();
      expect(paragraphsOf(c.pieces!)[0].style, Apa.body.line);
      expect(c.text, 'First\nSecond');
      c.quill.undo();
      expect(paragraphsOf(c.pieces!)[0].style, isEmpty);
    });
  });

  group('What is saved', () {
    test('pasted text comes back the same, without empty lines at the end', () {
      final c = RichController();
      expect(c.pasteHtml(wordHtml), isTrue);
      expect(paragraphsOf(c.pieces!).map((p) => p.style), paragraphsOf(wordPieces).map((p) => p.style));
      expect(RichController(pieces: c.pieces).pieces, c.pieces);
      expect(c.text, startsWith('My title\nPlain slanted line end\n\nFirst point\n'));
    });

    test('plain text has no format; an empty paste changes nothing', () {
      final c = RichController(text: 'Just words');
      expect((c.text, c.pieces), ('Just words', null));
      expect(c.pasteHtml('<p>&nbsp;</p>'), isFalse);
      expect(c.text, 'Just words');
    });

    test('Enter carries hanging to the next paragraph; a list replaces hanging; clear removes everything', () {
      final c = RichController(text: 'One');
      c.quill.updateSelection(const TextSelection.collapsed(offset: 3), .local);
      c.paragraph('hanging', true);
      c.quill.replaceText(3, 0, '\n', const TextSelection.collapsed(offset: 4));
      c.quill.replaceText(4, 0, 'Two', const TextSelection.collapsed(offset: 7));
      expect(paragraphsOf(c.pieces!).map((p) => p.hanging), [true, true]);
      c.quill.updateSelection(const TextSelection(baseOffset: 0, extentOffset: 7), .local);
      c.paragraph('list', 'ordered');
      c.indent(1);
      c.format('size', 18);
      expect(paragraphsOf(c.pieces!).map((p) => p.style), everyElement({'list': 'ordered', 'indent': 1}));
      c.clear();
      expect(c.pieces, null);
    });
  });

  test('numbers count per level and start again after other text', () {
    Map<String, dynamic> li(String kind, [int? indent]) => {
      'insert': '\n',
      'attributes': {'list': kind, 'indent': ?indent},
    };
    final got = paragraphsOf([
      {'insert': 'a'}, li('ordered'), {'insert': 'b'}, li('ordered', 1), {'insert': 'c'}, li('ordered', 1), //
      {'insert': 'd'}, li('ordered'), {'insert': 'e\n'}, {'insert': 'f'}, li('ordered'),
    ]);
    expect(got.map((p) => p.number), [1, 1, 2, 2, null, 1]);
    expect([listNumber(3, 0), listNumber(28, 1), listNumber(9, 2)], ['3.', 'ab.', 'ix.']);
  });

  group('Reading', () {
    testWidgets('a hanging paragraph: first line at the edge, the others moved in', (tester) async {
      await show(
        tester,
        RichAnswer([
          {'insert': 'word ' * 60},
          {
            'insert': '\n',
            'attributes': {'hanging': true},
          },
        ]),
        width: 400,
      );
      final lines = find.byType(RichText);
      expect(lines, findsNWidgets(2));
      expect(tester.getTopLeft(lines.last).dx - tester.getTopLeft(lines.first).dx, indentStep);
      expect(tester.getSize(lines.last).height, greaterThan(tester.getSize(lines.first).height * 2));
      expect(tester.takeException(), isNull);
    });

    testWidgets('small letters and coloured words, also in indented paragraphs, reading and writing', (tester) async {
      final pieces = [
        {'insert': 'H'},
        {
          'insert': '2',
          'attributes': {'script': 'sub'},
        },
        {'insert': 'O and x'},
        {
          'insert': '2Q',
          'attributes': {'script': 'super'},
        },
        {
          'insert': '\n',
          'attributes': {'first-line': true},
        },
      ];
      await show(
        tester,
        Column(
          children: [
            RichAnswer(pieces),
            RichEditor(
              controller: RichController(pieces: pieces),
              label: 'x',
            ),
          ],
        ),
      );
      expect(find.textContaining('H₂O and x²Q', findRichText: true), findsWidgets);
      expect(tester.takeException(), isNull);
      expect(wordColors({'color': '#000080'}, dark: true).$1!.computeLuminance(), greaterThan(0.2));
      expect(wordColors({'background': '#FFFF00'}, dark: true).$1, Colors.black);
    });

    testWidgets('a whole Word text shows on a small phone', (tester) async {
      await show(tester, RichAnswer(wordPieces), width: 320, look: Brightness.dark);
      expect(find.text('•', findRichText: true), findsOneWidget);
      expect(find.text('a.', findRichText: true), findsOneWidget);
      expect(tester.takeException(), isNull);
    });
  });

  group('The box', () {
    testWidgets('gets bigger with the bar, full screen shares the text, preview shows the result', (tester) async {
      final c = RichController();
      await show(tester, RichEditor(controller: c, label: 'Your answer'), width: 360);
      c.pasteHtml(wordHtml);
      await tester.pumpAndSettle();
      final before = tester.getSize(key('rich_box')).height;
      await tester.drag(key('rich_resize'), const Offset(0, 150));
      await tester.pumpAndSettle();
      expect(tester.getSize(key('rich_box')).height, greaterThan(before + 100));
      await tester.drag(key('rich_resize'), const Offset(0, -2000));
      await tester.pumpAndSettle();
      expect(tester.getSize(key('rich_box')).height, 160);

      await tester.tap(key('rich_full_screen'));
      await tester.pumpAndSettle();
      expect(key('rich_done'), findsOneWidget);
      await tester.tap(key('rich_preview'));
      await tester.pumpAndSettle();
      expect(find.byType(RichAnswer), findsOneWidget);
      await tester.tap(key('rich_done'));
      await tester.pumpAndSettle();
      expect(key('rich_done'), findsNothing);
      expect(c.text, startsWith('My title'));
      expect(tester.takeException(), isNull);
    });

    testWidgets('first-line and hanging paragraphs look right while writing', (tester) async {
      final c = RichController(
        pieces: [
          {'insert': 'word ' * 60},
          {
            'insert': '\n',
            'attributes': {'first-line': true},
          },
          {'insert': 'word ' * 60},
          {
            'insert': '\n',
            'attributes': {'hanging': true},
          },
        ],
      );
      await show(tester, RichEditor(controller: c, label: 'x'), width: 420);
      final lines = [
        for (final e in find.byWidgetPredicate((w) => '${w.runtimeType}' == 'IndentedText').evaluate())
          e.renderObject! as dynamic,
      ];
      double x(dynamic line, int letter) =>
          (line.getOffsetForCaret(TextPosition(offset: letter), const Rect.fromLTWH(0, 0, 2, 20)) as Offset).dx;
      expect(lines, hasLength(2));
      expect((x(lines[0], 0), x(lines[1], 0)), (indentStep, 0));
      for (final line in lines) {
        final height = (line as RenderBox).size.height;
        final last = (line as dynamic).getPositionForOffset(Offset(0, height - 2)) as TextPosition;
        expect(last.offset, greaterThan(100));
        expect(x(line, last.offset), line == lines[0] ? 0 : indentStep);
        // every letter is found again at the place where it is drawn
        for (var i = 0; i < 300; i += 7) {
          final at =
              (line as dynamic).getOffsetForCaret(TextPosition(offset: i), const Rect.fromLTWH(0, 0, 2, 20)) as Offset;
          expect(((line as dynamic).getPositionForOffset(at + const Offset(1, 5)) as TextPosition).offset, i);
        }
        expect(
          (line as dynamic).getBoxesForSelection(const TextSelection(baseOffset: 0, extentOffset: 300)),
          isNotEmpty,
        );
      }
      expect(tester.takeException(), isNull);
    });

    testWidgets('full screen: only the big box is awake, it keeps the keyboard while typing', (tester) async {
      final c = RichController(text: 'One');
      await show(tester, RichEditor(controller: c, label: 'x'));
      await tester.tap(key('rich_full_screen'));
      await tester.pumpAndSettle();
      final boxes = find.byType(QuillEditor, skipOffstage: false);
      final big = find.descendant(of: key('rich_full_box'), matching: find.byType(QuillEditor));
      final node = tester.widget<QuillEditor>(big).focusNode..requestFocus();
      await tester.pumpAndSettle();
      for (var i = 0; i < 3; i++) {
        c.quill.replaceText(0, 0, 'a', const TextSelection.collapsed(offset: 1));
        await tester.pump(const Duration(milliseconds: 600));
        expect(node.hasPrimaryFocus, true);
      }
      expect(boxes, findsOneWidget);
      await tester.tap(key('rich_done'));
      await tester.pumpAndSettle();
      expect(boxes, findsOneWidget);
      expect(c.text, 'aaaOne');
    });

    testWidgets('the toolbar is not drawn again for every letter, only when the format changes', (tester) async {
      final c = RichController(text: 'One two');
      await show(tester, RichEditor(controller: c, label: 'x'));
      Widget bar() => tester.widget(key('rich_toolbar'));
      c.quill.updateSelection(const TextSelection.collapsed(offset: 1), ChangeSource.local);
      await tester.pump();
      final before = bar();
      c.quill.replaceText(1, 0, 'a', const TextSelection.collapsed(offset: 2));
      await tester.pump();
      expect(bar(), same(before));
      c.toggle('bold');
      await tester.pump();
      expect(bar(), isNot(same(before)));
      expect(tester.widget<IconButton>(key('rich_bold')).isSelected, true);
    });

    testWidgets('Open Word file fills the box, and asks when there is text already', (tester) async {
      final c = RichController();
      await show(
        tester,
        RichEditor(
          controller: c,
          label: 'x',
          onOpenWord: () async => [
            {
              'insert': 'From Word',
              'attributes': {'bold': true},
            },
            {'insert': '\n'},
          ],
        ),
      );
      await tester.tap(key('rich_word'));
      await tester.pumpAndSettle();
      expect(c.text, 'From Word');
      await tester.tap(key('rich_word'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Replace'));
      await tester.pumpAndSettle();
      expect(c.text, 'From Word');
      await tester.tap(key('rich_apa'));
      await tester.pumpAndSettle();
      await tester.tap(key('apa_all'));
      await tester.pumpAndSettle();
      expect(paragraphsOf(c.pieces!).single.style['line-height'], 2.0);
      expect(tester.takeException(), isNull);
    });

    testWidgets('toolbar buttons change the chosen text', (tester) async {
      final c = RichController(text: 'Hello');
      await show(tester, RichEditor(controller: c, label: 'Your answer'), width: 1200);
      c.quill.updateSelection(const TextSelection(baseOffset: 0, extentOffset: 5), .local);
      await tester.pumpAndSettle();
      for (final b in ['rich_bold', 'rich_bullet', 'rich_center', 'rich_hanging']) {
        await tester.tap(key(b));
        await tester.pumpAndSettle();
      }
      await tester.tap(key('rich_spacing'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Double'));
      await tester.pumpAndSettle();
      await tester.tap(key('rich_font'));
      await tester.pumpAndSettle();
      await tester.tap(find.text('Georgia').last);
      await tester.pumpAndSettle();
      await tester.tap(key('rich_link'));
      await tester.pumpAndSettle();
      await tester.enterText(key('link_address'), 'nonsense');
      await tester.tap(key('link_ok'));
      await tester.pumpAndSettle();
      expect(find.textContaining('Type a web address'), findsOneWidget);
      await tester.enterText(key('link_address'), 'example.com');
      await tester.tap(key('link_ok'));
      await tester.pumpAndSettle();
      expect(c.pieces, [
        {
          'insert': 'Hello',
          'attributes': {'bold': true, 'font': 'Georgia', 'link': 'https://example.com'},
        },
        {
          'insert': '\n',
          'attributes': {'align': 'center', 'hanging': true, 'line-height': 2.0},
        },
      ]);
    });
  });
}
