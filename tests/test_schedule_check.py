import pytest
from pipeline import schedule_check as sc


def test_parse_cron_converts_utc_to_kst():
    s = sc.parse_cron("0 3 * * *", "daily")
    assert s.minute == 12 * 60 and s.days == frozenset(range(7))


def test_parse_cron_weekdays_mapped():
    s = sc.parse_cron("0 1 * * 1,3,5", "blog")
    assert s.minute == 600 and s.days == frozenset({0, 2, 4})


def test_parse_cron_midnight_shift():
    s = sc.parse_cron("30 23 * * 1", "x")
    assert s.minute == 8 * 60 + 30 and s.days == frozenset({1})


def test_parse_cron_unsupported_raises():
    with pytest.raises(ValueError) as e:
        sc.parse_cron("*/15 * * * *", "weird")
    assert "weird" in str(e.value) and "*/15" in str(e.value)


def _slot(name, hhmm, days=range(7)):
    h, m = map(int, hhmm.split(":"))
    return sc.Slot(name, h * 60 + m, frozenset(days))


def test_find_conflicts_detects_close_slots():
    c = sc.find_conflicts([_slot("a", "12:00"), _slot("b", "12:30")])
    assert len(c) == 1 and c[0][2] == 30


def test_find_conflicts_ok_at_exact_gap():
    assert sc.find_conflicts([_slot("a", "12:00"), _slot("b", "13:00")]) == []


def test_find_conflicts_week_wrap():
    c = sc.find_conflicts([_slot("a", "23:30", {6}), _slot("b", "00:10", {0})])
    assert len(c) == 1 and c[0][2] == 40


def test_find_conflicts_same_slot_not_self_conflict():
    assert sc.find_conflicts([_slot("a", "12:00")]) == []


def test_suggest_avoids_existing():
    slots = [_slot("a", "12:00"), _slot("b", "18:00")]
    first = sc.suggest(slots)[0]
    h, m = map(int, first.split(":"))
    t = h * 60 + m
    assert abs(t - 720) >= 120 and abs(t - 1080) >= 120
