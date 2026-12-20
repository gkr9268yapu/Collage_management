import 'package:flutter_test/flutter_test.dart';
import 'package:mit_college/data/models.dart';

import 'support.dart';

void main() {
  test('server times without a zone are read as UTC', () {
    final t = parseUtc('2027-01-14T16:54:50');
    expect(t.isUtc, isTrue);
    expect(t, DateTime.utc(2027, 1, 14, 16, 54, 50));
    expect(parseUtc('2027-01-14T16:54:50Z'), t);
    expect(parseUtc('2027-01-14T22:39:50+05:45'), t);
  });

  test('initials for the avatar', () {
    AppUser named(String n) => AppUser.fromJson(userJson(Role.student, name: n));
    expect(named('Asha Rai').initials, 'AR');
    expect(named('asha  kumari rai').initials, 'AR');
    expect(named('Gobinda').initials, 'G');
  });

  test('a session survives saving and loading (JSON)', () {
    final s = sessionFor(Role.student, expiresAt: DateTime.utc(2027, 2, 1));
    final again = Session.fromJson(s.toJson());
    expect(again.accessToken, s.accessToken);
    expect(again.expiresAt, s.expiresAt);
    expect(again.user.student!.program.label, 'BIT – Bachelor of IT');
    expect(again.user.role, Role.student);
  });

  test('a session ends exactly at its expiry time', () {
    final s = sessionFor(Role.teacher, expiresAt: DateTime.utc(2027, 2, 1));
    expect(s.isExpired(DateTime.utc(2027, 1, 31, 23, 59)), isFalse);
    expect(s.isExpired(DateTime.utc(2027, 2, 1)), isTrue);
  });
}
