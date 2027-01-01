/// Salary (Stage 18), as the server sends it (see backend/app/schemas/salary.py). The server calculates everything.
library;

import 'admin_models.dart' show ymd;
import 'employee_models.dart' show Who;
import 'models.dart' show parseUtc;

DateTime? _date(Object? v) => v == null ? null : DateTime.parse(v as String);
DateTime? _time(Object? v) => v == null ? null : parseUtc(v as String);
double _num(Object? v) => (v as num).toDouble();
List<T> _list<T>(Object? v, T Function(Map<String, dynamic>) read) => [
  for (final x in v as List? ?? const []) read(x as Map<String, dynamic>),
];

const _months = [
  'January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', //
  'December',
];

/// "November 2026"
String monthName(DateTime m) => '${_months[m.month - 1]} ${m.year}';
DateTime thisMonth() => DateTime(DateTime.now().year, DateTime.now().month);

/// 150000 -> "1,50,000.00", as it is written in Nepal.
String money(double n) {
  final [whole, cents] = n.abs().toStringAsFixed(2).split('.');
  var rest = whole.length > 3 ? whole.substring(0, whole.length - 3) : '';
  var text = whole.substring(rest.length);
  while (rest.isNotEmpty) {
    final cut = rest.length > 2 ? rest.length - 2 : 0;
    text = '${rest.substring(cut)},$text';
    rest = rest.substring(0, cut);
  }
  return '${n < 0 && (whole != '0' || cents != '00') ? '-' : ''}$text.$cents';
}

String rs(double n) => 'Rs ${money(n)}';

/// What a person types: "1,50,000.5" -> 150000.5. Null when it is no amount.
double? amountFrom(String text) {
  final t = text.replaceAll(RegExp(r'[,\s]'), '');
  return RegExp(r'^\d{1,8}(\.\d{1,2})?$').hasMatch(t) ? double.parse(t) : null;
}

/// 40000 -> "40000", 500.5 -> "500.50": for a box where it can be changed.
String amountText(double n) => n == n.roundToDouble() ? n.toInt().toString() : n.toStringAsFixed(2);

/// The sum, to the paisa. The server compares it with its own.
double together(Iterable<SalaryPerson> people) => (people.fold(0.0, (sum, p) => sum + p.total) * 100).round() / 100;

/// One line of a salary, and the days or classes behind it.
class SalaryLine {
  SalaryLine(Map<String, dynamic> j)
    : key = j['key'] as String,
      name = j['name'] as String,
      amount = _num(j['amount']),
      note = j['note'] as String?,
      details = [for (final d in j['details'] as List) (day: _date((d as Map)['day']), text: d['text'] as String)];
  final String key, name;
  final double amount; // below 0 = taken away
  final String? note;
  final List<({DateTime? day, String text})> details;
}

/// Something that is missing for the salary of one person.
class SalaryOpen {
  SalaryOpen(Map<String, dynamic> j)
    : kind = j['kind'] as String,
      text = j['text'] as String,
      days = [for (final d in j['days'] as List) DateTime.parse(d as String)];
  final String kind; // no_amount / other_kind / asked / time_request / scan / leave / class / choose
  final String text;
  final List<DateTime> days;
}

/// A class of two teachers, whose attendance the admin took: HR says who taught it.
class SalaryChoice {
  SalaryChoice(Map<String, dynamic> j)
    : offeringId = j['offering_id'] as int,
      forDay = DateTime.parse(j['for_day'] as String),
      day = DateTime.parse(j['day'] as String),
      text = j['text'] as String,
      teacherId = j['teacher_id'] as int?,
      teachers = [for (final t in j['teachers'] as List) (id: (t as Map)['id'] as int, name: t['full_name'] as String)];
  final int offeringId;
  final DateTime forDay, day;
  final String text;
  final int? teacherId;
  final List<({int id, String name})> teachers;
}

class SalaryQuestion {
  SalaryQuestion(Map<String, dynamic> j)
    : id = j['id'] as int,
      ofEmployee = j['of_employee'] as bool,
      question = j['question'] as String,
      askedBy = j['asked_by'] as String,
      askedAt = parseUtc(j['asked_at'] as String),
      answer = j['answer'] as String?,
      answeredBy = j['answered_by'] as String?,
      answeredAt = _time(j['answered_at']);
  final int id;
  final bool ofEmployee; // or of who agrees
  final String question, askedBy;
  final DateTime askedAt;
  final String? answer, answeredBy;
  final DateTime? answeredAt;
}

/// The salary of one person in one month.
class SalaryPerson {
  SalaryPerson(Map<String, dynamic> j)
    : who = Who.fromJson(j['employee'] as Map<String, dynamic>),
      position = j['position'] as String?,
      department = j['department'] as String?,
      slipId = j['slip_id'] as int?,
      month = DateTime.parse(j['month'] as String),
      state = j['state'] as String,
      lines = _list(j['lines'], SalaryLine.new),
      total = _num(j['total']),
      carry = _num(j['carry']),
      open = _list(j['open'], SalaryOpen.new),
      special = (j['special'] as List).cast<String>(),
      choices = _list(j['choices'], SalaryChoice.new),
      questions = _list(j['questions'], SalaryQuestion.new),
      sentBy = j['sent_by'] as String?,
      sentAt = _time(j['sent_at']),
      agreedBy = j['agreed_by'] as String?,
      agreedAt = _time(j['agreed_at']),
      paidOn = _date(j['paid_on']),
      maySend = j['may_send'] as bool,
      mayTakeBack = j['may_take_back'] as bool,
      mayPay = j['may_pay'] as bool,
      mayUndoPaid = j['may_undo_paid'] as bool,
      mayAgree = j['may_agree'] as bool,
      whyNotAgree = j['why_not_agree'] as String?,
      mayUndoAgree = j['may_undo_agree'] as bool;

  final Who who;
  final String? position, department;
  final int? slipId; // null: never sent
  final DateTime month;
  final String state; // open / ready / asked / sent / agreed / paid
  final List<SalaryLine> lines;
  final double total;
  final double carry; // below 0: this part goes to a later month
  final List<SalaryOpen> open;
  final List<String> special; // who agrees looks at these first
  final List<SalaryChoice> choices;
  final List<SalaryQuestion> questions;
  final String? sentBy, agreedBy;
  final DateTime? sentAt, agreedAt, paidOn;
  final bool maySend, mayTakeBack, mayPay, mayUndoPaid, mayAgree, mayUndoAgree;
  final String? whyNotAgree;

  /// Sent: the numbers do not change any more.
  bool get isFixed => const {'sent', 'agreed', 'paid'}.contains(state);
  String get about => [position, department].nonNulls.join(', ');
}

/// The list of one month.
class SalaryMonth {
  SalaryMonth(Map<String, dynamic> j)
    : month = DateTime.parse(j['month'] as String),
      over = (j['over'] as bool?) ?? true,
      mayPrepare = (j['may_prepare'] as bool?) ?? false,
      people = _list(j['people'], SalaryPerson.new);
  final DateTime month;
  final bool over; // only then it can be sent
  final bool mayPrepare;
  final List<SalaryPerson> people;
}

/// A question of an employee about the own salary.
class SalaryAsked {
  SalaryAsked(Map<String, dynamic> j)
    : who = Who.fromJson(j['employee'] as Map<String, dynamic>),
      month = DateTime.parse(j['month'] as String),
      question = SalaryQuestion(j['question'] as Map<String, dynamic>),
      mayAnswer = j['may_answer'] as bool;
  final Who who;
  final DateTime month;
  final SalaryQuestion question;
  final bool mayAnswer;
}

/// How somebody is paid, from a month on.
class SalaryTerm {
  SalaryTerm(Map<String, dynamic> j)
    : id = j['id'] as int,
      from = DateTime.parse(j['from_month'] as String),
      payKind = j['pay_kind'] as String,
      amount = _num(j['amount']),
      mayDelete = j['may_delete'] as bool,
      rates = [
        for (final r in j['rates'] as List)
          (subjectId: (r as Map)['subject_id'] as int, subject: r['subject'] as String, amount: _num(r['amount'])),
      ];
  final int id;
  final DateTime from;
  final String payKind; // month / class / day
  final double amount;
  final bool mayDelete;
  final List<({int subjectId, String subject, double amount})> rates;
}

const payPer = {'month': 'a month', 'class': 'a class', 'day': 'a day'};

/// An allowance, a deduction or tax: for one month or for many.
class SalaryFixed {
  SalaryFixed(Map<String, dynamic> j)
    : id = j['id'] as int,
      kind = j['kind'] as String,
      name = j['name'] as String,
      amount = _num(j['amount']),
      first = DateTime.parse(j['first_month'] as String),
      last = _date(j['last_month']),
      mayDelete = j['may_delete'] as bool;
  final int id;
  final String kind; // add / deduct / tax
  final String name;
  final double amount;
  final DateTime first;
  final DateTime? last; // null = every month
  final bool mayDelete; // not when it is in a salary that was sent

  String get lasts => last == first
      ? 'Only ${monthName(first)}'
      : 'From ${monthName(first)}${last == null ? ', every month' : ' to ${monthName(last!)}'}';
}

const lineKinds = {'add': 'Addition', 'deduct': 'Deduction', 'tax': 'Tax'};

class SalaryAccount {
  SalaryAccount(Map<String, dynamic> j)
    : bank = j['bank'] as String,
      name = j['account_name'] as String,
      number = j['account_number'] as String;
  final String bank, name, number;

  static SalaryAccount? read(Object? j) => j == null ? null : SalaryAccount(j as Map<String, dynamic>);
}

/// The tab Salary of one employee.
class EmployeeSalary {
  EmployeeSalary(Map<String, dynamic> j)
    : who = Who.fromJson(j['employee'] as Map<String, dynamic>),
      payKind = j['pay_kind'] as String,
      terms = _list(j['terms'], SalaryTerm.new),
      fixed = _list(j['fixed'], SalaryFixed.new),
      account = SalaryAccount.read(j['account']),
      showsAccount = j['shows_account'] as bool,
      months = _list(j['months'], SalaryPerson.new),
      sentUntil = _date(j['sent_until']),
      subjects = [
        for (final s in j['subjects'] as List) (id: (s as Map)['id'] as int, name: '${s['name']} (${s['code']})'),
      ],
      whyNotChange = j['why_not_change'] as String?;
  final Who who;
  final String payKind; // what fits this person now
  final List<SalaryTerm> terms; // the last one first
  final List<SalaryFixed> fixed;
  final SalaryAccount? account;
  final bool showsAccount; // management does not see it
  final List<SalaryPerson> months;
  final DateTime? sentUntil; // a change up to this month gives a correction
  final List<({int id, String name})> subjects;
  final String? whyNotChange;

  /// The amount that counts this month.
  SalaryTerm? get now => terms.where((t) => !t.from.isAfter(thisMonth())).firstOrNull;
}

typedef MySalary = ({SalaryAccount? account, List<SalaryPerson> months});
MySalary mySalary(Map<String, dynamic> j) =>
    (account: SalaryAccount.read(j['account']), months: _list(j['months'], SalaryPerson.new));

/// "2026-11-01"
String monthKey(DateTime m) => ymd(DateTime(m.year, m.month));
