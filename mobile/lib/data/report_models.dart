/// The page Reports as the server sends it (see backend/app/schemas/reports.py). Only counts, never a name.
library;

class SessionCounts {
  const SessionCounts(this.name, this.studying, this.added, this.droppedOut, this.passedOut);
  final String name;
  final int studying; // at the end of the session, only who has had a class
  final int added;
  final int droppedOut;
  final int passedOut;
}

/// [name] null: the students of the program without a section.
class SectionCounts {
  const SectionCounts(this.name, this.studying, this.added, this.droppedOut, this.passedOut);
  final String? name;
  final int studying;
  final int added;
  final int droppedOut;
  final int passedOut;

  List<int> get numbers => [studying, added, droppedOut, passedOut];
}

class ProgramCounts {
  const ProgramCounts(this.id, this.code, this.name, this.sections);
  final int id;
  final String code;
  final String name;
  final List<SectionCounts> sections;

  /// Studying, added, dropped out, passed out of the whole program.
  List<int> get numbers => [for (var i = 0; i < 4; i++) sections.fold(0, (n, s) => n + s.numbers[i])];
}

typedef PlaceCount = ({String name, int count});

class Province {
  const Province(this.name, this.kind, this.count, this.places);
  final String name;
  final String kind; // nepal / abroad (its places are countries) / unknown (not filled in)
  final int count;
  final List<PlaceCount> places; // the districts, the largest first
}

typedef Choice = ({int id, String name});

class Report {
  const Report({
    required this.sessions,
    required this.programs,
    required this.sessionId,
    required this.programId,
    required this.total,
    required this.women,
    required this.men,
    required this.other,
    required this.unknown,
    required this.onBreak,
    required this.noClass,
    required this.bySession,
    required this.provinces,
    required this.byProgram,
  });

  final List<Choice> sessions; // to choose from, the newest first
  final List<Choice> programs;
  final int? sessionId; // the chosen one; null = the college has no session yet
  final int? programId; // null = all programs
  final int total; // who studies today, whatever session is chosen
  final int women;
  final int men;
  final int other;
  final int unknown;
  final int onBreak; // not in the total
  final int noClass; // in the total, but not "added" in any session
  final List<SessionCounts> bySession; // up to five, the chosen one is the last
  final List<Province> provinces;
  final List<ProgramCounts> byProgram;

  /// Who studies now and has a province (or another country) in the permanent address.
  int get withAddress => total - provinces.where((p) => p.kind == 'unknown').fold(0, (n, p) => n + p.count);

  factory Report.fromJson(Map<String, dynamic> j) {
    List<T> list<T>(Object? from, T Function(Map<String, dynamic> x) read) => [
      for (final x in from! as List) read(x as Map<String, dynamic>),
    ];
    final s = j['studying'] as Map<String, dynamic>;
    return Report(
      sessions: list(
        j['sessions'],
        (x) => (id: x['id'] as int, name: '${x['name']}${x['running'] as bool ? ' (now)' : ''}'),
      ),
      programs: list(j['programs'], (x) => (id: x['id'] as int, name: x['code'] as String)),
      sessionId: j['session_id'] as int?,
      programId: j['program_id'] as int?,
      total: s['total'] as int,
      women: s['women'] as int,
      men: s['men'] as int,
      other: s['other'] as int,
      unknown: s['unknown'] as int,
      onBreak: s['on_break'] as int,
      noClass: s['no_class'] as int,
      bySession: list(
        j['by_session'],
        (x) => SessionCounts(
          x['name'] as String,
          x['studying'] as int,
          x['added'] as int,
          x['dropped_out'] as int,
          x['passed_out'] as int,
        ),
      ),
      provinces: list(
        j['provinces'],
        (x) => Province(
          x['name'] as String,
          x['kind'] as String,
          x['count'] as int,
          list(x['places'], (p) => (name: p['name'] as String, count: p['count'] as int)),
        ),
      ),
      byProgram: list(
        j['by_program'],
        (x) => ProgramCounts(
          x['id'] as int,
          x['code'] as String,
          x['name'] as String,
          list(
            x['sections'],
            (c) => SectionCounts(
              c['name'] as String?,
              c['studying'] as int,
              c['added'] as int,
              c['dropped_out'] as int,
              c['passed_out'] as int,
            ),
          ),
        ),
      ),
    );
  }
}
