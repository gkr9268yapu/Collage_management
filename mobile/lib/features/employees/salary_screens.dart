/// Salary for HR (the founder and management look), the approvals, and the tab Salary of one employee (Stage 18).
library;

import 'package:flutter_riverpod/flutter_riverpod.dart';
import 'package:go_router/go_router.dart';
import 'package:material_ui/material_ui.dart';

import '../../data/attendance_models.dart' show niceDate, shortDay;
import '../../data/salary_models.dart';
import '../admin/admin_common.dart';
import '../auth/auth_controller.dart';
import '../office/office_common.dart' show NoteBox, askForm, sentence;
import '../office/soft.dart';
import '../profile/person_avatar.dart';
import '../timetable/timetable_common.dart' show SoftPage;
import 'leave_common.dart' show employeeRepositoryProvider, many;
import 'leave_screens.dart' show ApprovalsSwitch;
import 'salary_common.dart';
import 'salary_forms.dart';
import 'times_common.dart' show MonthArrows;

String people(int n) => many(n, 'person', 'people');

/// Photo, name, state and amount.
class _Row extends StatelessWidget {
  const _Row(this.p, {super.key, required this.onTap, this.sub, this.chosen, this.onChosen});
  final SalaryPerson p;
  final VoidCallback onTap;
  final String? sub;
  final bool? chosen; // null = no tick box
  final ValueChanged<bool>? onChosen;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    return InkWell(
      borderRadius: BorderRadius.circular(12),
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.symmetric(vertical: 10),
        child: Row(
          children: [
            if (chosen != null)
              Checkbox(
                key: Key('tick_${p.who.id}'),
                value: chosen,
                semanticLabel: p.who.fullName,
                visualDensity: VisualDensity.compact,
                onChanged: (v) => onChosen!(v!),
              ),
            PersonAvatar(userId: p.who.id, name: p.who.fullName, photoId: p.who.photoId, radius: 20),
            const SizedBox(width: 12),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(p.who.fullName, style: s.text.copyWith(fontWeight: FontWeight.w700)),
                  Text(rs(p.total), style: s.text),
                  const SizedBox(height: 2),
                  SalaryTag(p.state),
                  if (sub != null) Text(sub!, style: s.small),
                ],
              ),
            ),
            Icon(Icons.chevron_right, color: s.mute),
          ],
        ),
      ),
    );
  }
}

// =====================================================================
// The list of one month
// =====================================================================
const _shows = {
  'all': ('All', {'open', 'asked', 'ready', 'sent', 'agreed', 'paid'}, 'Nobody is in the list of this month.'),
  'open': ('Open questions', {'open', 'asked'}, 'No open question in this month.'),
  'ready': ('Ready to send', {'ready'}, 'Nobody is ready to send now.'),
  'sent': ('Waits for the yes', {'sent'}, 'Nothing waits for an answer now.'),
  'agreed': ('To pay', {'agreed'}, 'Nobody has to be paid now.'),
  'paid': ('Paid', {'paid'}, 'Nobody is paid yet for this month.'),
};

class SalaryScreen extends ConsumerStatefulWidget {
  const SalaryScreen({super.key, this.month, this.show});
  final DateTime? month; // null = the month that is worked on now
  final String? show;

  @override
  ConsumerState<SalaryScreen> createState() => _SalaryScreenState();
}

class _SalaryScreenState extends ConsumerState<SalaryScreen> {
  late DateTime? _month = widget.month;
  late String _show = widget.show ?? 'all';
  String _search = '';
  final _out = <int>{}; // on the lists with a next step everybody is ticked; these are not

  void _change(VoidCallback change) => setState(() {
    change();
    _out.clear();
  });

  @override
  Widget build(BuildContext context) {
    final auth = ref.watch(authControllerProvider);
    final user = auth is LoggedIn ? auth.user : null;
    final works = user != null && (user.isHr || user.isFounder); // who answers questions of employees
    final provider = salariesProvider(_month);
    final value = ref.watch(provider);
    final m = value.value;
    return SoftPage(
      title: 'Salary',
      actions: [
        if (m?.mayPrepare ?? false)
          IconButton(
            key: const Key('line_for_many'),
            tooltip: 'Add a line for many',
            icon: const Icon(Icons.playlist_add),
            onPressed: () => Navigator.of(context).push(
              MaterialPageRoute<void>(
                builder: (_) => LineFormScreen(
                  month: m!.month,
                  people: [
                    for (final p in m.people)
                      if (p.who.id != user?.id) p,
                  ],
                ),
              ),
            ),
          ),
      ],
      bottom: m == null || _show == 'questions' ? null : _bar(m),
      body: AsyncView<SalaryMonth>(
        value: value,
        onRetry: () => ref.invalidate(provider),
        data: (m) => RefreshIndicator(
          onRefresh: () async {
            ref.invalidate(salaryQuestionsProvider);
            return ref.refresh(provider.future);
          },
          child: ListView(
            key: const Key('salary_list'),
            physics: const AlwaysScrollableScrollPhysics(),
            padding: const EdgeInsets.fromLTRB(softGap, 0, softGap, softGap),
            children: [
              MonthArrows(month: m.month, onMonth: (v) => _change(() => _month = v ?? thisMonth())),
              SingleChildScrollView(
                scrollDirection: Axis.horizontal,
                padding: const EdgeInsets.symmetric(vertical: 8),
                child: Row(
                  spacing: 8,
                  children: [
                    for (final MapEntry(:key, value: (label, states, _)) in _shows.entries)
                      ChoiceChip(
                        key: Key('salary_$key'),
                        label: Text('$label (${m.people.where((p) => states.contains(p.state)).length})'),
                        selected: _show == key,
                        onSelected: (_) => _change(() => _show = key),
                      ),
                    if (works)
                      ChoiceChip(
                        key: const Key('salary_questions'),
                        label: const Text('From employees'),
                        selected: _show == 'questions',
                        onSelected: (_) => _change(() => _show = 'questions'),
                      ),
                  ],
                ),
              ),
              if (_show == 'questions') const _Asked() else ..._people(m),
            ],
          ),
        ),
      ),
    );
  }

  List<SalaryPerson> _list(SalaryMonth m) {
    final words = _search.trim().toLowerCase();
    return [
      for (final p in m.people)
        if ((_shows[_show] ?? _shows['all']!).$2.contains(p.state) &&
            '${p.who.fullName} ${p.who.loginId} ${p.about}'.toLowerCase().contains(words))
          p,
    ];
  }

  /// Has a next step on this list.
  bool _may(SalaryPerson p) => switch (_show) {
    'ready' => p.maySend,
    'sent' => p.mayTakeBack,
    'agreed' => p.mayPay,
    _ => false,
  };

  List<SalaryPerson> _chosen(SalaryMonth m) => [
    for (final p in _list(m))
      if (_may(p) && !_out.contains(p.who.id)) p,
  ];

  List<Widget> _people(SalaryMonth m) {
    final list = _list(m), s = Soft.of(context);
    final (title, _, none) = _shows[_show] ?? _shows['all']!;
    return [
      if (!m.over) ...[
        NoteBox([
          '${monthName(m.month)} is not over. The numbers still change, and the list can be sent from the first day of '
              'the next month.',
        ]),
        const SizedBox(height: 10),
      ],
      TextField(
        key: const Key('salary_search'),
        onChanged: (v) => setState(() => _search = v),
        decoration: const InputDecoration(prefixIcon: Icon(Icons.search), hintText: 'Name, ID or position'),
      ),
      const SizedBox(height: 10),
      if (list.isEmpty)
        EmptyNote(_search.trim().isEmpty ? none : 'Nobody matches.')
      else
        SoftCard(
          title: title,
          sub: '${people(list.length)}, together ${rs(together(list))}',
          children: [
            const SizedBox(height: 6),
            for (final (i, p) in list.indexed) ...[
              if (i > 0) Divider(height: 1, color: s.line),
              _Row(
                key: Key('salary_person_${p.who.id}'),
                p,
                sub: p.open.isEmpty
                    ? null
                    : '${p.open.first.text}${p.open.length > 1 ? ', and ${p.open.length - 1} more' : ''}',
                chosen: _may(p) ? !_out.contains(p.who.id) : null,
                onChosen: (on) => setState(() => on ? _out.remove(p.who.id) : _out.add(p.who.id)),
                onTap: () => Navigator.of(context).push(
                  MaterialPageRoute<void>(
                    builder: (_) => SalaryPersonScreen(month: _month, id: p.who.id),
                  ),
                ),
              ),
            ],
          ],
        ),
    ];
  }

  /// The next step for everybody who is ticked.
  Widget? _bar(SalaryMonth m) {
    if (!_list(m).any(_may)) return null;
    final chosen = _chosen(m), sum = rs(together(chosen)), n = people(chosen.length);
    final repo = ref.read(employeeRepositoryProvider);
    final (key, text, action) = switch (_show) {
      'ready' => (
        'send_all',
        'Send to be agreed',
        () async {
          final yes = await confirm(
            context,
            title: 'Send the salary of $n?',
            message:
                '${monthName(m.month)}, together $sum. From now on these numbers do not change. Until the yes you can '
                'take them back.',
            yes: 'Send',
          );
          if (!yes || !mounted) return;
          await runSalary(
            context,
            ref,
            () => repo.sendSalaries(m.month, chosen),
            'Sent. Who agrees gets a notification',
          );
        },
      ),
      'sent' => (
        'take_all_back',
        'Take back',
        () async {
          final yes = await confirm(
            context,
            title: 'Take back the salary of $n?',
            message: 'Nobody has agreed yet. The numbers are calculated again, and you can send them later.',
            yes: 'Take back',
          );
          if (!yes || !mounted) return;
          await runSalary(context, ref, () => repo.takeSalariesBack(chosen), 'Taken back');
        },
      ),
      _ => ('pay_all', 'Mark as paid', () => markPaid(context, ref, chosen)),
    };
    final s = Soft.of(context);
    return SafeArea(
      child: Container(
        padding: const EdgeInsets.fromLTRB(softGap, 10, softGap, 10),
        color: s.card,
        child: Column(
          mainAxisSize: MainAxisSize.min,
          crossAxisAlignment: CrossAxisAlignment.stretch,
          children: [
            Text('$n, $sum', style: s.text, textAlign: TextAlign.center),
            const SizedBox(height: 8),
            FilledButton(key: Key(key), onPressed: chosen.isEmpty ? null : action, child: Text(text)),
          ],
        ),
      ),
    );
  }
}

/// Asks for the day, and writes that the bank has paid.
Future<void> markPaid(BuildContext context, WidgetRef ref, List<SalaryPerson> chosen) async {
  final now = DateUtils.dateOnly(DateTime.now());
  var on = now;
  final saved = await askForm(
    context,
    title: 'Mark as paid',
    yes: 'Mark as paid',
    intro:
        '${people(chosen.length)}, together ${rs(together(chosen))}. Do this after the bank has paid: the app sends no '
        'money. Each person gets a notification and sees the own salary.',
    before: StatefulBuilder(
      builder: (context, setState) => ListTile(
        key: const Key('paid_on'),
        contentPadding: EdgeInsets.zero,
        leading: const Icon(Icons.event),
        title: const Text('Paid on'),
        subtitle: Text(niceDate(on)),
        trailing: const Icon(Icons.edit_calendar),
        onTap: () async {
          final v = await showDatePicker(
            context: context,
            initialDate: on,
            firstDate: DateTime(now.year - 1, now.month, now.day),
            lastDate: now,
          );
          if (v != null) setState(() => on = v);
        },
      ),
    ),
    boxes: const [],
    onSave: (_) => ref.read(employeeRepositoryProvider).salariesPaid(chosen, on),
  );
  if (!context.mounted) return;
  forgetSalary(ref);
  if (saved) showMessage(context, 'Saved. The people get a notification');
}

/// What employees ask about their own salary.
class _Asked extends ConsumerStatefulWidget {
  const _Asked();

  @override
  ConsumerState<_Asked> createState() => _AskedState();
}

class _AskedState extends ConsumerState<_Asked> {
  bool _answered = false;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    final provider = salaryQuestionsProvider(_answered);
    return Column(
      crossAxisAlignment: CrossAxisAlignment.stretch,
      children: [
        SwitchListTile(
          key: const Key('show_answered'),
          contentPadding: EdgeInsets.zero,
          title: const Text('Show answered questions'),
          value: _answered,
          onChanged: (v) => setState(() => _answered = v),
        ),
        AsyncView<List<SalaryAsked>>(
          value: ref.watch(provider),
          onRetry: () => ref.invalidate(provider),
          data: (list) => list.isEmpty
              ? EmptyNote(_answered ? 'Nothing answered yet.' : 'No question waits for an answer.')
              : Column(
                  spacing: softGap,
                  children: [
                    for (final a in list)
                      SoftCard(
                        title: a.who.fullName,
                        sub: monthName(a.month),
                        children: [
                          QuestionView(
                            a.question,
                            tools: [
                              if (a.mayAnswer)
                                AnswerButton(a.question)
                              else
                                Text('Somebody else answers this', style: s.small),
                            ],
                          ),
                        ],
                      ),
                  ],
                ),
        ),
      ],
    );
  }
}

class AnswerButton extends ConsumerWidget {
  const AnswerButton(this.q, {super.key});
  final SalaryQuestion q;

  @override
  Widget build(BuildContext context, WidgetRef ref) => TextButton(
    key: Key('answer_${q.id}'),
    onPressed: () => askSalaryText(
      context,
      ref,
      title: 'Your answer',
      yes: 'Save',
      label: 'Answer',
      value: q.answer,
      min: 2,
      onSave: (text) => ref.read(employeeRepositoryProvider).answerSalary(q.id, text),
      done: 'Answer saved',
    ),
    child: Text(q.answer == null ? 'Answer' : 'Correct the answer'),
  );
}

// =====================================================================
// One person in one month
// =====================================================================
class SalaryPersonScreen extends ConsumerWidget {
  const SalaryPersonScreen({super.key, required this.month, required this.id});
  final DateTime? month;
  final int id;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final provider = salariesProvider(month);
    return SoftPage(
      title: 'Salary',
      body: AsyncView<SalaryMonth>(
        value: ref.watch(provider),
        onRetry: () => ref.invalidate(provider),
        data: (m) {
          final p = m.people.where((p) => p.who.id == id).firstOrNull;
          if (p == null) return const EmptyNote('This person is not in the list of this month any more.');
          return _page(context, ref, p);
        },
      ),
    );
  }

  /// Where an open question is answered.
  static (String, String)? _where(SalaryPerson p, SalaryOpen o) {
    final month = o.days.isEmpty ? '' : '?month=${monthKey(o.days.first)}';
    return switch (o.kind) {
      'no_amount' => ('Write the amount', '/office/employees/${p.who.id}?tab=salary'),
      'other_kind' => ('Write a new amount', '/office/employees/${p.who.id}?tab=salary'),
      'time_request' => ('Answer it', '/office/missing$month'),
      'scan' || 'class' => ('Missing records', '/office/missing$month'),
      'leave' => ('Open the leave', '/office/leave'),
      _ => null,
    };
  }

  Future<void> _send(BuildContext context, WidgetRef ref, SalaryPerson p) async {
    if (p.open.isNotEmpty) {
      final yes = await confirm(
        context,
        title: 'Send it with open questions?',
        message:
            '${p.open.map((x) => x.text).join('. ')}. Who agrees sees this. What changes later comes into the next '
            'month.',
        yes: 'Send anyway',
      );
      if (!yes || !context.mounted) return;
    }
    await runSalary(
      context,
      ref,
      () => ref.read(employeeRepositoryProvider).sendSalaries(p.month, [p], anyway: true),
      'Sent. Who agrees gets a notification',
    );
  }

  Widget _page(BuildContext context, WidgetRef ref, SalaryPerson p) {
    final s = Soft.of(context), repo = ref.read(employeeRepositoryProvider);
    final auth = ref.watch(authControllerProvider);
    final user = auth is LoggedIn ? auth.user : null;
    final hr = user?.isHr ?? false;
    String days(SalaryOpen o) => o.kind == 'leave' || o.days.isEmpty
        ? ''
        : ': ${o.days.take(6).map(shortDay).join(', ')}'
              '${o.days.length > 6 ? ' and ${o.days.length - 6} more' : ''}';
    return ListView(
      key: const Key('salary_person'),
      padding: const EdgeInsets.fromLTRB(softGap, 4, softGap, softGap),
      children: [
        SoftCard(
          children: [
            _Head(
              p,
              onTap: user?.seesEmployees ?? false
                  ? () => context.push('/office/employees/${p.who.id}?tab=salary')
                  : null,
            ),
            SalaryLines(p),
          ],
        ),
        if (p.open.isNotEmpty) ...[
          const SizedBox(height: softGap),
          SoftCard(
            key: const Key('open_questions'),
            title: 'Open questions',
            children: [
              for (final o in p.open)
                Padding(
                  padding: const EdgeInsets.only(top: 10),
                  child: Column(
                    crossAxisAlignment: CrossAxisAlignment.start,
                    children: [
                      Text('${o.text}${days(o)}', style: s.text),
                      if (hr)
                        if (_where(p, o) case (final text, final page))
                          TextButton(
                            key: Key('open_${o.kind}'),
                            style: TextButton.styleFrom(padding: EdgeInsets.zero),
                            onPressed: () async {
                              await context.push(page);
                              if (context.mounted) forgetSalary(ref); // it may be answered now
                            },
                            child: Text(text),
                          ),
                    ],
                  ),
                ),
            ],
          ),
        ],
        if (p.choices.isNotEmpty) ...[
          const SizedBox(height: softGap),
          SoftCard(
            title: 'Who taught these classes?',
            sub: 'They have two teachers, and the admin took the attendance.',
            children: [
              for (final c in p.choices)
                Padding(
                  padding: const EdgeInsets.only(top: 14),
                  child: DropdownButtonFormField<int>(
                    key: Key('choose_${c.offeringId}_${c.forDay.day}'),
                    isExpanded: true,
                    initialValue: c.teacherId,
                    decoration: InputDecoration(labelText: '${c.text}, ${shortDay(c.day)}'),
                    items: [for (final t in c.teachers) DropdownMenuItem(value: t.id, child: Text(t.name))],
                    onChanged: !hr ? null : (v) => runSalary(context, ref, () => repo.chooseTeacher(c, v!), 'Saved'),
                  ),
                ),
            ],
          ),
        ],
        ...specialBox(p),
        ...questionBox(
          context,
          p,
          tools: (q) => [
            if (hr && !q.ofEmployee && !p.isFixed && (p.state != 'ready' || q.answer == null)) AnswerButton(q),
          ],
        ),
        const SizedBox(height: softGap),
        SalarySteps(p),
        const SizedBox(height: 8),
        if (p.maySend && p.state != 'asked')
          FilledButton(
            key: const Key('send_one'),
            onPressed: () => _send(context, ref, p),
            child: Text(p.open.isEmpty ? 'Send to be agreed' : 'Send anyway'),
          ),
        if (p.mayPay)
          FilledButton(
            key: const Key('pay_one'),
            onPressed: () => markPaid(context, ref, [p]),
            child: const Text('Mark as paid'),
          ),
        if (p.mayTakeBack)
          OutlinedButton(
            key: const Key('take_one_back'),
            onPressed: () => runSalary(context, ref, () => repo.takeSalariesBack([p]), 'Taken back'),
            child: const Text('Take back'),
          ),
        if (p.isFixed && (hr || (user?.isFounder ?? false))) ...[const SizedBox(height: 8), SlipButton(p)],
        if (p.mayUndoPaid)
          TextButton(
            key: const Key('not_paid'),
            onPressed: () => askSalaryText(
              context,
              ref,
              title: 'It was not paid?',
              yes: 'Take back',
              label: 'Reason',
              intro:
                  'Only when it was marked by mistake. ${p.who.fullName} and the founder get a notification. Was the '
                  'money paid, but the amount is wrong? Then leave this: the difference comes into the next month.',
              onSave: (text) => repo.undoPaid(p, text),
              done: 'It is not marked as paid any more',
            ),
            child: const Text('It was not paid'),
          ),
      ],
    );
  }
}

/// Photo, name, month and state.
class _Head extends StatelessWidget {
  const _Head(this.p, {this.onTap});
  final SalaryPerson p;
  final VoidCallback? onTap;

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context);
    return InkWell(
      key: const Key('salary_head'),
      borderRadius: BorderRadius.circular(12),
      onTap: onTap,
      child: Padding(
        padding: const EdgeInsets.only(bottom: 10),
        child: Row(
          children: [
            PersonAvatar(userId: p.who.id, name: p.who.fullName, photoId: p.who.photoId, radius: 26),
            const SizedBox(width: 14),
            Expanded(
              child: Column(
                crossAxisAlignment: CrossAxisAlignment.start,
                children: [
                  Text(p.who.fullName, style: s.heading),
                  Text(p.about.isEmpty ? p.who.loginId : p.about, style: s.small),
                  Text(monthName(p.month), style: s.text),
                  const SizedBox(height: 4),
                  SalaryTag(p.state),
                ],
              ),
            ),
            if (onTap != null) Icon(Icons.chevron_right, color: s.mute),
          ],
        ),
      ),
    );
  }
}

// =====================================================================
// The founder and management
// =====================================================================
class SalaryApprovalsScreen extends ConsumerStatefulWidget {
  const SalaryApprovalsScreen({super.key});

  @override
  ConsumerState<SalaryApprovalsScreen> createState() => _SalaryApprovalsScreenState();
}

class _SalaryApprovalsScreenState extends ConsumerState<SalaryApprovalsScreen> {
  bool _answered = false;

  Future<void> _agree(SalaryMonth m, List<SalaryPerson> mine) async {
    final special = m.people.where((p) => p.special.isNotEmpty).length;
    final yes = await confirm(
      context,
      title: 'Agree to ${people(mine.length)}?',
      message:
          '${monthName(m.month)}, together ${rs(together(mine))}.'
          '${special == 0 ? '' : ' ${people(special)} with a special case: did you look at them?'}'
          ' You can take it back until it is paid.',
      yes: 'Agree',
    );
    if (!yes || !mounted) return;
    await runSalary(
      context,
      ref,
      () => ref.read(employeeRepositoryProvider).agreeSalaries(mine),
      'Agreed. HR gets a notification and can pay',
    );
  }

  @override
  Widget build(BuildContext context) {
    final s = Soft.of(context), provider = salaryApprovalsProvider(_answered);
    return SoftPage(
      title: 'Approvals',
      body: Column(
        children: [
          const ApprovalsSwitch('salary'),
          Padding(
            padding: const EdgeInsets.fromLTRB(softGap, 8, softGap, 6),
            child: SegmentedButton<bool>(
              key: const Key('salary_answered'),
              showSelectedIcon: false,
              expandedInsets: EdgeInsets.zero,
              segments: const [
                ButtonSegment(value: false, label: Text('Waiting')),
                ButtonSegment(value: true, label: Text('Answered')),
              ],
              selected: {_answered},
              onSelectionChanged: (v) => setState(() => _answered = v.single),
            ),
          ),
          Expanded(
            child: AsyncView<List<SalaryMonth>>(
              value: ref.watch(provider),
              onRetry: () => ref.invalidate(provider),
              data: (months) => RefreshIndicator(
                onRefresh: () => ref.refresh(provider.future),
                child: ListView(
                  key: const Key('salary_approvals'),
                  physics: const AlwaysScrollableScrollPhysics(),
                  padding: const EdgeInsets.fromLTRB(softGap, 4, softGap, softGap),
                  children: [
                    if (months.isEmpty)
                      EmptyNote(_answered ? 'Nothing answered yet.' : 'No salary is waiting for an answer.'),
                    for (final m in months) ...[
                      SoftCard(
                        title: monthName(m.month),
                        sub: '${people(m.people.length)}, together ${rs(together(m.people))}',
                        children: [
                          const SizedBox(height: 6),
                          for (final (i, p) in m.people.indexed) ...[
                            if (i > 0) Divider(height: 1, color: s.line),
                            _Row(
                              key: Key('approve_${p.slipId}'),
                              p,
                              sub: _answered ? 'Agreed by ${p.agreedBy}' : p.special.join('\n').ifEmpty,
                              onTap: () => Navigator.of(context).push(
                                MaterialPageRoute<void>(
                                  builder: (_) => SalaryAnswerScreen(slipId: p.slipId!, answered: _answered),
                                ),
                              ),
                            ),
                          ],
                          if (!_answered)
                            if (m.people.where((p) => p.mayAgree).toList() case final mine when mine.isNotEmpty)
                              Padding(
                                padding: const EdgeInsets.only(top: 12),
                                child: FilledButton(
                                  key: Key('agree_${monthKey(m.month)}'),
                                  onPressed: () => _agree(m, mine),
                                  child: Text(mine.length == 1 ? 'Agree to one' : 'Agree to all ${mine.length}'),
                                ),
                              ),
                        ],
                      ),
                      const SizedBox(height: softGap),
                    ],
                  ],
                ),
              ),
            ),
          ),
        ],
      ),
    );
  }
}

extension on String {
  String? get ifEmpty => isEmpty ? null : this;
}

/// One salary for who agrees.
class SalaryAnswerScreen extends ConsumerWidget {
  const SalaryAnswerScreen({super.key, required this.slipId, required this.answered});
  final int slipId;
  final bool answered;

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final provider = salaryApprovalsProvider(answered);
    final repo = ref.read(employeeRepositoryProvider);

    /// The salary is in the other list now, so this page closes.
    Future<void> run(Future<void> Function() action, String done) async {
      if (await runSalary(context, ref, action, done) && context.mounted) Navigator.pop(context);
    }

    return SoftPage(
      title: 'Salary',
      body: AsyncView<List<SalaryMonth>>(
        value: ref.watch(provider),
        onRetry: () => ref.invalidate(provider),
        data: (months) {
          final p = months.expand((m) => m.people).where((p) => p.slipId == slipId).firstOrNull;
          if (p == null) return const EmptyNote('This salary is not in the list any more.');
          return ListView(
            key: const Key('salary_answer'),
            padding: const EdgeInsets.fromLTRB(softGap, 4, softGap, softGap),
            children: [
              SoftCard(children: [_Head(p), SalaryLines(p)]),
              ...specialBox(p),
              ...questionBox(context, p),
              const SizedBox(height: softGap),
              SalarySteps(p),
              const SizedBox(height: 8),
              if (p.whyNotAgree != null) NoteBox([sentence(p.whyNotAgree!)], warning: true),
              if (p.mayAgree) ...[
                FilledButton(
                  key: const Key('agree_one'),
                  onPressed: () => run(() => repo.agreeSalaries([p]), 'Agreed. HR gets a notification and can pay'),
                  child: const Text('Agree'),
                ),
                const SizedBox(height: 8),
                OutlinedButton(
                  key: const Key('ask_hr'),
                  onPressed: () async {
                    final done = await askForm(
                      context,
                      title: 'Ask HR about this salary',
                      yes: 'Ask',
                      intro:
                          'This person is taken out of the list. HR answers, corrects it when needed, and sends it '
                          'again. The others are not stopped.',
                      boxes: [
                        (key: 'text', label: 'Your question', value: null, hint: null, min: 3, max: 500, lines: 2),
                      ],
                      onSave: (typed) => repo.askHr(p.slipId!, typed['text']!),
                    );
                    if (!context.mounted) return;
                    forgetSalary(ref);
                    if (!done) return;
                    showMessage(context, 'Asked. HR answers and sends this salary again');
                    Navigator.pop(context);
                  },
                  child: const Text('Ask HR'),
                ),
              ],
              if (p.mayUndoAgree)
                OutlinedButton(
                  key: const Key('undo_agree'),
                  onPressed: () => run(() => repo.undoAgree([p]), 'Taken back. It waits for an answer again'),
                  child: const Text('Take the answer back'),
                ),
            ],
          );
        },
      ),
    );
  }
}

/// On Home of who agrees: what waits.
class SalaryWaitingCard extends ConsumerWidget {
  const SalaryWaitingCard({super.key});

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final s = Soft.of(context);
    final value = ref.watch(salaryApprovalsProvider(false));
    final months = value.value ?? const <SalaryMonth>[];
    return SoftCard(
      key: const Key('salary_waiting'),
      title: 'Salaries',
      count: months.fold<int>(0, (n, m) => n + m.people.length),
      sub: value.hasError && !value.hasValue
          ? "Couldn't load the salaries. Pull down to try again."
          : !value.hasValue
          ? 'Loading…'
          : months.isEmpty
          ? 'No salary waits for an answer now.'
          : null,
      children: [
        for (final m in months)
          InkWell(
            key: Key('waiting_${monthKey(m.month)}'),
            borderRadius: BorderRadius.circular(12),
            onTap: () => context.push('/office/salary-approvals'),
            child: AmountRow(
              monthName(m.month),
              rs(together(m.people)),
              sub: [
                people(m.people.length),
                if (m.people.where((p) => p.special.isNotEmpty).length case final n when n > 0) '$n to look at first',
              ].join(', '),
              end: Icon(Icons.chevron_right, color: s.mute),
            ),
          ),
      ],
    );
  }
}

// =====================================================================
// The tab Salary on the page of one employee
// =====================================================================
class EmployeeSalaryTab extends ConsumerWidget {
  const EmployeeSalaryTab(this.id, {super.key});
  final int id;

  Future<void> _delete(BuildContext context, WidgetRef ref, String title, Future<void> Function() action) async {
    final yes = await confirm(
      context,
      title: title,
      message: 'HR can bring it back in the change history.',
      yes: 'Delete',
    );
    if (yes && context.mounted) await runSalary(context, ref, action, 'Deleted');
  }

  @override
  Widget build(BuildContext context, WidgetRef ref) {
    final provider = salaryOfProvider(id);
    return AsyncView<EmployeeSalary>(
      value: ref.watch(provider),
      onRetry: () => ref.invalidate(provider),
      data: (d) => _page(context, ref, d),
    );
  }

  Widget _page(BuildContext context, WidgetRef ref, EmployeeSalary d) {
    final s = Soft.of(context), repo = ref.read(employeeRepositoryProvider);
    final may = d.whyNotChange == null, now = d.now;
    void open(Widget page) => Navigator.of(context).push(MaterialPageRoute<void>(builder: (_) => page));
    Widget tools(List<Widget> list) => Wrap(alignment: WrapAlignment.end, spacing: 4, children: list);
    return ListView(
      key: const Key('employee_salary'),
      padding: const EdgeInsets.fromLTRB(softGap, 4, softGap, softGap),
      children: [
        if (!may) ...[
          NoteBox([sentence(d.whyNotChange!)]),
          const SizedBox(height: softGap),
        ],
        SoftCard(
          title: 'Amount',
          sub: now != null
              ? 'Now ${rs(now.amount)} ${payPer[now.payKind]}'
              : d.terms.isEmpty
              ? 'No amount is written yet.'
              : null,
          children: [
            if (now != null && now.payKind != d.payKind) ...[
              const SizedBox(height: 10),
              NoteBox(['This person is paid ${payPer[d.payKind]} now. Please write a new amount.'], warning: true),
            ],
            for (final (i, t) in d.terms.indexed) ...[
              if (i > 0) Divider(height: 1, color: s.line),
              AmountRow(
                'From ${monthName(t.from)}',
                rs(t.amount),
                sub: [
                  payPer[t.payKind]!,
                  for (final r in t.rates) '${r.subject}: ${money(r.amount)} a class',
                ].join('\n'),
              ),
              if (may && t.mayDelete)
                tools([
                  TextButton(
                    key: Key('delete_term_${t.id}'),
                    onPressed: () => _delete(
                      context,
                      ref,
                      'Delete the amount from ${monthName(t.from)}?',
                      () => repo.deleteAmount(id, t.id),
                    ),
                    child: const Text('Delete'),
                  ),
                ]),
            ],
            if (may)
              tools([
                TextButton(
                  key: const Key('write_amount'),
                  onPressed: () => open(AmountFormScreen(d)),
                  child: Text(d.terms.isEmpty ? 'Write the amount' : 'Write a new amount'),
                ),
              ]),
          ],
        ),
        const SizedBox(height: softGap),
        SoftCard(
          title: 'Additions, deductions and tax',
          sub: d.fixed.isEmpty ? 'Nothing. For example an allowance or the tax of every month.' : null,
          children: [
            for (final (i, x) in d.fixed.indexed) ...[
              if (i > 0) Divider(height: 1, color: s.line),
              AmountRow(
                x.name,
                '${x.kind == 'add' ? '' : '− '}${rs(x.amount)}',
                sub: '${lineKinds[x.kind]}. ${x.lasts}',
              ),
              if (may)
                tools([
                  if (x.mayDelete)
                    TextButton(
                      key: Key('delete_line_${x.id}'),
                      onPressed: () => _delete(context, ref, 'Delete ${x.name}?', () => repo.deleteLine(x.id)),
                      child: const Text('Delete'),
                    ),
                  TextButton(
                    key: Key('change_line_${x.id}'),
                    onPressed: () => open(LineFormScreen(one: d, line: x)),
                    child: const Text('Change'),
                  ),
                ]),
            ],
            if (may)
              tools([
                TextButton(
                  key: const Key('add_line'),
                  onPressed: () => open(LineFormScreen(one: d)),
                  child: const Text('Add a line'),
                ),
              ]),
          ],
        ),
        if (d.showsAccount) ...[
          const SizedBox(height: softGap),
          SoftCard(
            key: const Key('bank_account'),
            title: 'Bank account',
            sub: d.account == null ? 'Not written yet.' : null,
            children: [
              if (d.account != null) ...accountFacts(d.account!),
              if (may)
                tools([
                  if (d.account != null)
                    TextButton(
                      key: const Key('delete_account'),
                      onPressed: () => _delete(context, ref, 'Delete the bank account?', () => repo.deleteAccount(id)),
                      child: const Text('Delete'),
                    ),
                  TextButton(
                    key: const Key('change_account'),
                    onPressed: () => _account(context, ref, d),
                    child: Text(d.account == null ? 'Write it' : 'Change'),
                  ),
                ]),
            ],
          ),
        ],
        const SizedBox(height: softGap),
        SoftCard(
          title: 'Months',
          sub: d.months.isEmpty ? 'No salary was sent yet.' : null,
          children: [
            for (final (i, m) in d.months.indexed) ...[
              if (i > 0) Divider(height: 1, color: s.line),
              InkWell(
                key: Key('month_${m.slipId}'),
                borderRadius: BorderRadius.circular(12),
                onTap: () => open(_MonthScreen(m)),
                child: Row(
                  children: [
                    Expanded(
                      child: Column(
                        crossAxisAlignment: CrossAxisAlignment.start,
                        children: [
                          AmountRow(monthName(m.month), rs(m.total)),
                          SalaryTag(m.state),
                          const SizedBox(height: 10),
                        ],
                      ),
                    ),
                    Icon(Icons.chevron_right, color: s.mute),
                  ],
                ),
              ),
            ],
          ],
        ),
      ],
    );
  }

  Future<void> _account(BuildContext context, WidgetRef ref, EmployeeSalary d) async {
    final a = d.account;
    final saved = await askForm(
      context,
      title: 'Bank account',
      yes: 'Save',
      intro: 'Only HR, the founder and the person see it. The person is told about every change.',
      boxes: [
        (key: 'bank', label: 'Bank', value: a?.bank, hint: null, min: 2, max: 100, lines: 1),
        (
          key: 'account_name',
          label: 'Name of the account',
          value: a?.name ?? d.who.fullName,
          hint: null,
          min: 2,
          max: 150,
          lines: 1,
        ),
        (
          key: 'account_number',
          label: 'Account number',
          value: a?.number,
          hint: 'Please check every digit',
          min: 4,
          max: 40,
          lines: 1,
        ),
      ],
      onSave: (typed) => ref.read(employeeRepositoryProvider).saveAccount(id, typed),
    );
    if (!context.mounted) return;
    forgetSalary(ref);
    if (saved) showMessage(context, 'Saved. ${d.who.fullName} gets a notification');
  }
}

/// One month that was sent, only to read.
class _MonthScreen extends StatelessWidget {
  const _MonthScreen(this.p);
  final SalaryPerson p;

  @override
  Widget build(BuildContext context) => SoftPage(
    title: 'Salary',
    body: ListView(
      key: const Key('salary_month'),
      padding: const EdgeInsets.fromLTRB(softGap, 4, softGap, softGap),
      children: [
        SoftCard(children: [_Head(p), SalaryLines(p)]),
        ...specialBox(p),
        ...questionBox(context, p),
        const SizedBox(height: softGap),
        SalarySteps(p),
      ],
    ),
  );
}
