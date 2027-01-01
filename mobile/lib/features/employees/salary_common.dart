/// Salary (Stage 18): what the pages of the employee, of HR and of who agrees share, and the page My salary.
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/assignment_models.dart' show niceDateTime;
import '../../data/attendance_models.dart' show niceDate, shortDay;
import '../../data/salary_models.dart';
import '../admin/admin_common.dart';
import '../office/office_common.dart' show NoteBox, askForm;
import '../office/soft.dart';
import '../timetable/timetable_common.dart' show SoftPage, substituteColor;
import 'leave_common.dart' show FactRow, employeeRepositoryProvider;
import 'times_common.dart' show warnColor;

final mySalaryProvider = FutureProvider.autoDispose<MySalary>(
  (ref) => ref.read(employeeRepositoryProvider).mySalaries(),
);
final salariesProvider = FutureProvider.autoDispose.family<SalaryMonth, DateTime?>(
  (ref, month) => ref.read(employeeRepositoryProvider).salaries(month),
);
final salaryQuestionsProvider = FutureProvider.autoDispose.family<List<SalaryAsked>, bool>(
  (ref, answered) => ref.read(employeeRepositoryProvider).salaryQuestions(answered: answered),
);
final salaryOfProvider = FutureProvider.autoDispose.family<EmployeeSalary, int>(
  (ref, id) => ref.read(employeeRepositoryProvider).salaryOf(id),
);

/// Salaries that wait for the founder or management (false), or that they have answered (true).
final salaryApprovalsProvider = FutureProvider.autoDispose.family<List<SalaryMonth>, bool>(
  (ref, answered) => ref.read(employeeRepositoryProvider).salaryApprovals(answered: answered),
);

/// After any change of a salary: ask the server again.
void forgetSalary(WidgetRef ref) {
  ref.invalidate(mySalaryProvider);
  ref.invalidate(salariesProvider);
  ref.invalidate(salaryQuestionsProvider);
  ref.invalidate(salaryOfProvider);
  ref.invalidate(salaryApprovalsProvider);
}

/// Does it, says [done], and asks the server again, also when it failed: somebody else may have been faster.
Future<bool> runSalary(BuildContext context, WidgetRef ref, Future<void> Function() action, String done) async {
  final ok = await attempt(context, () async {
    await action();
    return true;
  });
  if (!context.mounted) return ok == true;
  forgetSalary(ref);
  if (ok == true) showMessage(context, done);
  return ok == true;
}

/// Asks for one text, and saves it. The window stays open with the server's message when it does not work.
Future<void> askSalaryText(
  BuildContext context,
  WidgetRef ref, {
  required String title,
  required String yes,
  required String label,
  required Future<void> Function(String text) onSave,
  required String done,
  String? intro,
  String? value,
  int min = 3,
}) async {
  final saved = await askForm(
    context,
    title: title,
    yes: yes,
    intro: intro,
    boxes: [(key: 'text', label: label, value: value, hint: null, min: min, max: 500, lines: 2)],
    onSave: (typed) => onSave(typed['text']!),
  );
  if (!context.mounted) return;
  forgetSalary(ref);
  if (saved) showMessage(context, done);
}

/// Saves the slip on the phone.
class SlipButton extends ConsumerStatefulWidget {
  const SlipButton(this.p, {super.key, this.mine = false});
  final SalaryPerson p;
  final bool mine;

  @override
  ConsumerState<SlipButton> createState() => _SlipButtonState();
}

class _SlipButtonState extends ConsumerState<SlipButton> {
  bool _busy = false;

  Future<void> _save() async {
    setState(() => _busy = true);
    final repo = ref.read(employeeRepositoryProvider), p = widget.p;
    final bytes = await attempt(context, () => widget.mine ? repo.mySlip(p.slipId!) : repo.slip(p.slipId!));
    if (!mounted) return;
    setState(() => _busy = false);
    if (bytes == null) return;
    final id = p.who.loginId.replaceAll(RegExp(r'[^A-Za-z0-9_-]+'), '_');
    final name = 'salary_${monthKey(p.month).substring(0, 7)}_$id.pdf';
    final saved = await ref.read(fileAccessProvider).saveBytes(name, bytes, 'application/pdf');
    if (saved && mounted) showMessage(context, 'Saved $name');
  }

  @override
  Widget build(BuildContext context) => OutlinedButton.icon(
    key: Key('slip_${widget.p.slipId}'),
    icon: _busy
        ? const SizedBox.square(dimension: 18, child: CircularProgressIndicator(strokeWidth: 2))
        : const Icon(Icons.download),
    label: const Text('Salary slip as PDF'),
    onPressed: _busy ? null : _save,
  );
}

class SalaryTag extends StatelessWidget {
  const SalaryTag(this.state, {super.key});
  final String state;

  @override
  Widget build(BuildContext context) {
    final (text, color) = switch (state) {
      'open' => ('Open question', warnColor(context)),
      'ready' => ('Ready', null),
      'asked' => ('Question for HR', Theme.of(context).colorScheme.error),
      'sent' => ('Waits for the yes', warnColor(context)),
      'agreed' => ('To pay', null),
      _ => ('Paid', substituteColor(context)),
    };
    return Transform.translate(
      offset: const Offset(-4, 0),
      child: Tag(text, color: color),
    );
  }
}

/// A text on the left and an amount on the right. The amount is never cut.
class AmountRow extends StatelessWidget {
  const AmountRow(this.text, this.amount, {super.key, this.sub, this.strong = false, this.end});
  final String text;
  final String amount;
  final String? sub;
  final bool strong;
  final Widget? end;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    final style = strong ? s.text.copyWith(fontSize: 17, fontWeight: FontWeight.w700) : s.text;
    return Padding(
      padding: const EdgeInsets.symmetric(vertical: 9),
      child: Row(
        children: [
          Expanded(
            child: Column(
              crossAxisAlignment: CrossAxisAlignment.start,
              children: [
                Text(text, style: style),
                if (sub?.isNotEmpty ?? false) Text(sub!, style: s.small),
              ],
            ),
          ),
          const SizedBox(width: 12),
          // as wide as it needs, but at most this part of the row; a very long amount gets smaller
          ConstrainedBox(
            constraints: BoxConstraints(maxWidth: MediaQuery.sizeOf(context).width * 0.5),
            child: FittedBox(
              fit: BoxFit.scaleDown,
              child: Text(
                amount,
                style: style.copyWith(
                  fontWeight: strong ? FontWeight.w700 : FontWeight.w600,
                  fontFeatures: const [FontFeature.tabularFigures()],
                ),
              ),
            ),
          ),
          ?end,
        ],
      ),
    );
  }
}

/// All lines of one month, and the total. A line with days or classes behind it opens with a tap.
class SalaryLines extends StatefulWidget {
  const SalaryLines(this.p, {super.key});
  final SalaryPerson p;

  @override
  State<SalaryLines> createState() => _SalaryLinesState();
}

class _SalaryLinesState extends State<SalaryLines> {
  final _open = <String>{};

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context), p = widget.p;
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        for (final x in p.lines) ...[
          InkWell(
            key: Key('line_${x.key}'),
            borderRadius: BorderRadius.circular(10),
            onTap: x.details.isEmpty
                ? null
                : () => setState(() => _open.contains(x.key) ? _open.remove(x.key) : _open.add(x.key)),
            child: AmountRow(
              x.name,
              money(x.amount),
              sub: [x.note, if (x.details.isNotEmpty) _open.contains(x.key) ? 'Hide' : 'Show'].nonNulls.join('. '),
            ),
          ),
          if (_open.contains(x.key))
            Container(
              margin: const EdgeInsets.only(bottom: 10),
              padding: const EdgeInsets.all(12),
              decoration: BoxDecoration(color: s.track, borderRadius: BorderRadius.circular(12)),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  for (final d in x.details)
                    Text(
                      d.day == null ? d.text : '${shortDay(d.day!)}: ${d.text}',
                      style: s.text.copyWith(fontSize: 14),
                    ),
                ],
              ),
            ),
          Divider(height: 1, color: s.line),
        ],
        AmountRow(p.state == 'paid' ? 'Paid out' : 'To pay', rs(p.total), strong: true),
        if (p.carry < 0)
          Text('${rs(-p.carry)} could not be taken from this month and goes to a later month.', style: s.small),
      ],
    );
  }
}

/// What who agrees looks at first.
List<Widget> specialBox(SalaryPerson p) => [
  if (p.special.isNotEmpty) ...[
    const SizedBox(height: softGap),
    SoftCard(
      key: const Key('special'),
      title: 'Please look at this',
      children: [const SizedBox(height: 10), NoteBox(p.special, warning: true)],
    ),
  ],
];

/// Questions and their answers. [tools]: what can be done with one.
List<Widget> questionBox(
  BuildContext context,
  SalaryPerson p, {
  String title = 'Questions',
  List<Widget> Function(SalaryQuestion q)? tools,
}) => [
  if (p.questions.isNotEmpty) ...[
    const SizedBox(height: softGap),
    SoftCard(
      title: title,
      children: [for (final q in p.questions) QuestionView(q, tools: tools?.call(q) ?? const [])],
    ),
  ],
];

class QuestionView extends StatelessWidget {
  const QuestionView(this.q, {super.key, this.tools = const []});
  final SalaryQuestion q;
  final List<Widget> tools;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    return Padding(
      padding: const EdgeInsets.only(top: 12),
      child: Column(
        crossAxisAlignment: CrossAxisAlignment.stretch,
        children: [
          Text(q.question, style: s.text),
          Text('${q.askedBy}, ${niceDateTime(q.askedAt)}', style: s.small),
          if (q.answer != null)
            Container(
              margin: const EdgeInsets.only(top: 8),
              padding: const EdgeInsets.only(left: 12),
              decoration: BoxDecoration(
                border: Border(left: BorderSide(color: s.blue, width: 3)),
              ),
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(q.answer!, style: s.text),
                  Text('${q.answeredBy}, ${niceDateTime(q.answeredAt!)}', style: s.small),
                ],
              ),
            ),
          if (tools.isNotEmpty) Wrap(alignment: WrapAlignment.end, spacing: 4, children: tools),
        ],
      ),
    );
  }
}

/// Who sent, agreed and paid.
class SalarySteps extends StatelessWidget {
  const SalarySteps(this.p, {super.key});
  final SalaryPerson p;

  @override
  Widget build(BuildContext context) => Text(
    [
      if (p.sentBy != null) 'Sent by ${p.sentBy}, ${niceDateTime(p.sentAt!)}',
      if (p.agreedBy != null) 'Agreed by ${p.agreedBy}, ${niceDateTime(p.agreedAt!)}',
      if (p.paidOn != null) 'Paid on ${niceDate(p.paidOn!)}',
    ].join('\n'),
    style: Soft.of(context).small,
  );
}

List<Widget> accountFacts(SalaryAccount a) => [
  FactRow('Bank', a.bank),
  FactRow('Name', a.name),
  FactRow('Number', a.number, strong: true),
];

// =====================================================================
// My salary
// =====================================================================
/// Every month that was paid. Everybody who works here.
class MySalaryScreen extends ConsumerWidget {
  const MySalaryScreen({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) => SoftPage(
    title: 'My salary',
    body: AsyncView<MySalary>(
      value: ref.watch(mySalaryProvider),
      onRetry: () => ref.invalidate(mySalaryProvider),
      data: (d) => RefreshIndicator(
        onRefresh: () => ref.refresh(mySalaryProvider.future),
        child: ListView(
          key: const Key('my_salary'),
          physics: const AlwaysScrollableScrollPhysics(),
          padding: const EdgeInsets.fromLTRB(softGap, 4, softGap, softGap),
          children: [
            SoftCard(
              title: 'Paid months',
              sub: d.months.isEmpty
                  ? 'No salary is marked as paid yet.'
                  : 'Only you, HR, the founder and those who agree to salaries see them.',
              children: [
                if (d.months.isNotEmpty) const SizedBox(height: 6),
                for (final (i, m) in d.months.indexed) ...[
                  if (i > 0) Divider(height: 1, color: Soft.of(context).line),
                  _MyMonth(m, first: i == 0),
                ],
              ],
            ),
            const SizedBox(height: softGap),
            SoftCard(
              key: const Key('my_account'),
              title: 'Bank account',
              sub: d.account == null
                  ? 'No bank account is written. Please tell HR.'
                  : 'Is it wrong? Tell HR: only they change it.',
              children: [if (d.account != null) ...accountFacts(d.account!)],
            ),
          ],
        ),
      ),
    ),
  );
}

class _MyMonth extends ConsumerStatefulWidget {
  const _MyMonth(this.m, {required this.first});
  final SalaryPerson m;
  final bool first;

  @override
  ConsumerState<_MyMonth> createState() => _MyMonthState();
}

class _MyMonthState extends ConsumerState<_MyMonth> {
  late bool _open = widget.first;

  @override
  Widget build(BuildContext context) {
    final m = widget.m, s = Soft.of(context), repo = ref.read(employeeRepositoryProvider);
    return SoftFold(
      key: Key('my_month_${m.slipId}'),
      open: _open,
      onTap: () => setState(() => _open = !_open),
      row: AmountRow(monthName(m.month), rs(m.total), sub: 'Paid on ${niceDate(m.paidOn!)}'),
      inside: Padding(
        padding: const EdgeInsets.only(bottom: 14),
        child: Column(
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Divider(height: 1, color: s.line),
            SalaryLines(m),
            for (final q in m.questions)
              QuestionView(
                q,
                tools: [
                  if (q.answer == null)
                    TextButton(
                      key: Key('question_back_${q.id}'),
                      onPressed: () => runSalary(context, ref, () => repo.dropQuestion(q.id), 'Taken back'),
                      child: const Text('Take back'),
                    ),
                ],
              ),
            const SizedBox(height: 12),
            SlipButton(m, mine: true),
            if (m.questions.every((q) => q.answer != null))
              TextButton(
                key: Key('ask_${m.slipId}'),
                onPressed: () => askSalaryText(
                  context,
                  ref,
                  title: 'Question about ${monthName(m.month)}',
                  yes: 'Ask',
                  label: 'Your question',
                  intro: 'HR answers here. Nobody else of the staff reads it.',
                  onSave: (text) => repo.askSalary(m.slipId!, text),
                  done: 'Asked. You get a notification with the answer',
                ),
                child: const Text('Ask HR about it'),
              ),
          ],
        ),
      ),
    );
  }
}
