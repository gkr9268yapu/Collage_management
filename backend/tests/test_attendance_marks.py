"""The attendance -> marks calculation (no database needed)."""
from app.services.attendance_marks import MarksRule, score

COLLEGE = MarksRule(lp_weight=1, max_marks=68, late_streak=3)  # this college's rule


def test_full_attendance_is_68_marks():
    s = score(["P"] * 10, COLLEGE)
    assert (s.percent, s.marks) == (100.0, 68.0)


def test_three_lates_in_a_row_make_one_absent():
    # 7 P + 3 LP back-to-back -> 2 of the LPs count, 1 becomes absent -> 9 / 10
    s = score(["P", "LP", "LP", "LP", "P", "P", "P", "P", "P", "P"], COLLEGE)
    assert s.late_as_absent == 1
    assert (s.points, s.percent, s.marks) == (9, 90.0, 61.2)


def test_a_present_day_in_between_restarts_the_count():
    s = score(["LP", "LP", "P", "LP", "LP", "A"], COLLEGE)
    assert s.late_as_absent == 0
    assert s.points == 5


def test_six_lates_in_a_row_make_two_absents():
    s = score(["LP"] * 6, COLLEGE)
    assert (s.late_as_absent, s.points) == (2, 4)


def test_seven_lates_leave_one_over():
    assert score(["LP"] * 7, COLLEGE).late_as_absent == 2


def test_other_college_half_weight_and_no_streak_rule():
    # the Stage 1 example: 8 P + 2 LP with LP = 0.5 -> 9 / 10 x 68 = 61.2
    s = score(["P"] * 8 + ["LP"] * 2, MarksRule(lp_weight=0.5, max_marks=68, late_streak=0))
    assert s.marks == 61.2


def test_half_weight_with_streak_rule():
    # 3 LP in a row: one is absent, the other two count 0.5 each
    s = score(["LP", "LP", "LP", "P"], MarksRule(lp_weight=0.5, max_marks=68, late_streak=3))
    assert s.points == 2


def test_no_days_means_zero():
    s = score([], COLLEGE)
    assert (s.days, s.percent, s.marks) == (0, 0.0, 0.0)
