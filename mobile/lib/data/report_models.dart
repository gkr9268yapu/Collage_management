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

List<T> _list<T>(Object? from, T Function(Map<String, dynamic> x) read) => [
  for (final x in from! as List) read(x as Map<String, dynamic>),
];

Choice _session(Map<String, dynamic> x) =>
    (id: x['id'] as int, name: '${x['name']}${x['running'] as bool ? ' (now)' : ''}');
Choice _program(Map<String, dynamic> x) => (id: x['id'] as int, name: x['code'] as String);
Province _province(Map<String, dynamic> x) => Province(
  x['name'] as String,
  x['kind'] as String,
  x['count'] as int,
  _list(x['places'], (p) => (name: p['name'] as String, count: p['count'] as int)),
);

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
    final s = j['studying'] as Map<String, dynamic>;
    return Report(
      sessions: _list(j['sessions'], _session),
      programs: _list(j['programs'], _program),
      sessionId: j['session_id'] as int?,
      programId: j['program_id'] as int?,
      total: s['total'] as int,
      women: s['women'] as int,
      men: s['men'] as int,
      other: s['other'] as int,
      unknown: s['unknown'] as int,
      onBreak: s['on_break'] as int,
      noClass: s['no_class'] as int,
      bySession: _list(
        j['by_session'],
        (x) => SessionCounts(
          x['name'] as String,
          x['studying'] as int,
          x['added'] as int,
          x['dropped_out'] as int,
          x['passed_out'] as int,
        ),
      ),
      provinces: _list(j['provinces'], _province),
      byProgram: _list(
        j['by_program'],
        (x) => ProgramCounts(
          x['id'] as int,
          x['code'] as String,
          x['name'] as String,
          _list(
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

// ---------- the tab Admission (Stage 14) ----------
/// How far the people came. [name] is the session, or the name of the program with its [code].
class Steps {
  const Steps(this.id, this.name, this.code, this.asked, this.applied, this.accepted, this.enrolled);
  final int id;
  final String name;
  final String code;
  final int asked; // everybody
  final int applied;
  final int accepted;
  final int enrolled; // has a login

  factory Steps.fromJson(Map<String, dynamic> x) => Steps(
    x['id'] as int,
    x['name'] as String,
    x['code'] as String? ?? '',
    x['asked'] as int,
    x['applied'] as int,
    x['accepted'] as int,
    x['enrolled'] as int,
  );
}

class AdmissionReport {
  const AdmissionReport({
    required this.sessions,
    required this.programs,
    required this.sessionId,
    required this.programId,
    required this.bySession,
    required this.byProgram,
    required this.women,
    required this.men,
    required this.other,
    required this.unknown,
    required this.provinces,
    required this.notComing,
    required this.calls,
    required this.applications,
    required this.noSection,
    required this.noLogin,
    required this.noSession,
  });
  final List<Choice> sessions;
  final List<Choice> programs;
  final int? sessionId;
  final int? programId;
  final List<Steps> bySession; // up to five, the chosen one is the last
  final List<Steps> byProgram;
  final int women; // of everybody who asked for the chosen session
  final int men;
  final int other;
  final int unknown;
  final List<Province> provinces;
  final List<PlaceCount> notComing; // why, and how many
  final int calls; // what waits today, for all sessions together
  final int applications;
  final int noSection;
  final int noLogin;
  final int noSession; // people who did not say when they want to start

  /// The chosen session.
  Steps? get now => bySession.where((x) => x.id == sessionId).firstOrNull;

  factory AdmissionReport.fromJson(Map<String, dynamic> j) {
    final g = j['genders'] as Map<String, dynamic>, w = j['waiting'] as Map<String, dynamic>;
    return AdmissionReport(
      sessions: _list(j['sessions'], _session),
      programs: _list(j['programs'], _program),
      sessionId: j['session_id'] as int?,
      programId: j['program_id'] as int?,
      bySession: _list(j['by_session'], Steps.fromJson),
      byProgram: _list(j['by_program'], Steps.fromJson),
      women: g['women'] as int,
      men: g['men'] as int,
      other: g['other'] as int,
      unknown: g['unknown'] as int,
      provinces: _list(j['provinces'], _province),
      notComing: _list(j['not_coming'], (x) => (name: x['why'] as String, count: x['count'] as int)),
      calls: w['calls'] as int,
      applications: w['applications'] as int,
      noSection: w['sections'] as int,
      noLogin: w['logins'] as int,
      noSession: j['no_session'] as int,
    );
  }
}
