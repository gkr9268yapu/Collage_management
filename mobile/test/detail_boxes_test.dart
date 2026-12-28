import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';
import 'package:mit_college/data/student_details.dart';
import 'package:mit_college/features/admin/detail_boxes.dart';

/// Province and district of an address in Nepal are chosen from the list (Stage 13).
List<DetailGroup> address({String? province, String? district, String? country}) => detailGroups([
  {
    'key': 'permanent',
    'title': 'Permanent address',
    'fields': [
      {
        'key': 'permanent_province',
        'label': 'Province',
        'kind': 'text',
        'max': 80,
        'options': ['Koshi', 'Bagmati'],
        'value': province,
        'country': 'permanent_country',
      },
      {
        'key': 'permanent_district',
        'label': 'District',
        'kind': 'text',
        'max': 80,
        'options': <String>[],
        'value': district,
        'country': 'permanent_country',
        'within': 'permanent_province',
        'districts': {
          'Koshi': ['Jhapa', 'Morang'],
          'Bagmati': ['Kathmandu'],
        },
      },
      {
        'key': 'permanent_country',
        'label': 'Country',
        'kind': 'text',
        'max': 80,
        'options': <String>[],
        'value': country,
      },
    ],
  },
]);

void main() {
  final boxes = GlobalKey<DetailBoxesState>();
  Finder f(String key) => find.byKey(Key('f_permanent_$key'));
  Future<void> show(WidgetTester tester, List<DetailGroup> groups) async {
    await tester.pumpWidget(
      MaterialApp(
        home: Scaffold(
          body: SingleChildScrollView(child: DetailBoxes(key: boxes, groups)),
        ),
      ),
    );
    await tester.tap(find.text('Permanent address'));
    await tester.pumpAndSettle();
  }

  Future<void> choose(WidgetTester tester, String box, String name) async {
    await tester.tap(f(box));
    await tester.pumpAndSettle();
    await tester.tap(find.text(name).last);
    await tester.pumpAndSettle();
  }

  testWidgets('a district is one of its province; a new province empties it', (tester) async {
    await show(tester, address());
    expect(find.text('Choose the province first'), findsOneWidget);
    await choose(tester, 'province', 'Koshi');
    await choose(tester, 'district', 'Morang');
    expect(boxes.currentState!.changes, {'permanent_province': 'Koshi', 'permanent_district': 'Morang'});
    await choose(tester, 'province', 'Bagmati');
    expect(boxes.currentState!.changes, {'permanent_province': 'Bagmati'});
    await tester.tap(f('district'));
    await tester.pumpAndSettle();
    expect(find.text('Kathmandu'), findsWidgets);
    expect(find.text('Morang'), findsNothing);
  });

  testWidgets('in another country both are typed', (tester) async {
    await show(tester, address(province: 'Koshi', district: 'Morang'));
    await tester.enterText(f('country'), 'India');
    await tester.pumpAndSettle();
    await tester.enterText(f('province'), 'Bihar');
    await tester.enterText(f('district'), 'Patna');
    expect(boxes.currentState!.changes, {
      'permanent_province': 'Bihar',
      'permanent_district': 'Patna',
      'permanent_country': 'India',
    });
  });

  testWidgets('an old name that is not in the list stays until it is changed', (tester) async {
    await show(tester, address(province: 'Province 1', district: 'Biratnagar', country: 'Nepal'));
    expect(find.text('Province 1 (not in the list)'), findsOneWidget);
    expect(find.text('Biratnagar (not in the list)'), findsOneWidget);
    expect(boxes.currentState!.changes, isEmpty);
  });
}
