"""Admin: global settings."""
API = "/api/v1/admin/settings"


def _as_dict(response) -> dict:
    assert response.status_code == 200, response.text
    return {s["key"]: s["value"] for s in response.json()}


def test_defaults(client, admin_headers):
    s = _as_dict(client.get(API, headers=admin_headers))
    assert s["lp_weight"] == "1"  # LP counts as present (this college)
    assert s["late_streak_absent"] == "3"  # 3 LPs in a row = 1 absent
    assert s["late_penalty_percent"] == "10" and s["late_days"] == "3"  # late work
    assert s["attendance_max_marks"] == "68"
    assert s["session_days"] == "30"
    assert s["temp_password_days"] == "7"  # temporary passwords work 7 days
    assert s["keep_deleted_days"] == "365"  # deleted files can come back for a year
    assert s["study_break_max_days"] == "0"  # no limit
    assert (s["paid_leave_days"], s["sick_leave_days"], s["half_day_hour"]) == ("12", "0", "13")  # leave of employees
    assert (s["leave_year_month"], s["leave_year_day"]) == ("1", "1")
    assert (s["work_start"], s["work_end"], s["late_minutes"], s["scan_reminder_minutes"]) == ("10:00", "17:00", "10", "10")
    assert len(s) == 28


def test_the_work_hours_are_times(client, admin_headers):
    s = _as_dict(client.put(API, json={"work_start": "09:30", "late_minutes": 5}, headers=admin_headers))
    assert (s["work_start"], s["late_minutes"]) == ("09:30", "5")
    for value in ("9", "25:00", 9, "09:30:15", "17:00"):  # 17:00 is also the end
        assert client.put(API, json={"work_start": value}, headers=admin_headers).status_code == 422, value


def test_update_valid_values(client, admin_headers):
    s = _as_dict(client.put(API, json={"lp_weight": 0.75, "past_edit_days": "10"}, headers=admin_headers))
    assert s["lp_weight"] == "0.75" and s["past_edit_days"] == "10"


def test_invalid_values_save_nothing(client, admin_headers):
    for body in [
        {"lp_weight": 2},                        # above 1
        {"late_streak_absent": -1},
        {"past_edit_days": 7.5},                 # must be whole
        {"weeks_per_session": "abc"},
        {"made_up": 1},                          # unknown key
        {"dq_per_week_min": 4},                  # more than max (3)
        {"lp_weight": 0.2, "session_days": 0},   # one bad value -> nothing saved
        {},
    ]:
        assert client.put(API, json=body, headers=admin_headers).status_code == 422, body
    s = _as_dict(client.get(API, headers=admin_headers))
    assert s["lp_weight"] == "1" and s["dq_per_week_min"] == "2"
